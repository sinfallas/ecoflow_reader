# SPDX-License-Identifier: GPL-2.0-only
"""Verificaciones en vivo (100% solo lectura) contra un dispositivo EcoFlow real."""

from __future__ import annotations

import logging
import secrets
import time
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from ecoflow_reader import REGION_BASE_URLS, BatteryStatus, DeviceQuota, EcoFlowClient, PowerIn, PowerOut
from lab.config import LabTarget
from lab.reporting import (
    RESULT_FAIL,
    RESULT_OK,
    RESULT_SKIP,
    RESULT_WARN,
    CheckResult,
    CheckStatus,
    is_sensitive_key,
    mask_sn,
)

_CATEGORY = "live"
_CONCURRENCY_WORKERS = 3
_ANTI_OOM_BYTES_LIMIT = 32
_SOC_MIN = 0
_SOC_MAX = 100
_SWITCH_VALUES: frozenset[int] = frozenset({0, 1})
_INVALID_SN_PROBE = "LABINVALIDSN0000"

KNOWN_MODEL_ALIASES: frozenset[str] = frozenset(
    alias
    for model_cls in (BatteryStatus, PowerIn, PowerOut)
    for field in model_cls.model_fields.values()
    if (alias := field.alias) is not None
)


class _LogCapture(logging.Handler):
    """Captura registros de ecoflow_reader en memoria para auditar fugas y advertencias."""

    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)

    @property
    def messages(self) -> list[str]:
        return [record.getMessage() for record in self.records]

    @property
    def warnings(self) -> list[str]:
        return [record.getMessage() for record in self.records if record.levelno == logging.WARNING]


@contextmanager
def _capture_ecoflow_logs() -> Iterator[_LogCapture]:
    logger = logging.getLogger("ecoflow_reader")
    previous_level = logger.level
    handler = _LogCapture()
    logger.addHandler(handler)
    logger.setLevel(logging.DEBUG)
    try:
        yield handler
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000.0


def _find_leaked_secrets(messages: list[str], secrets_to_hide: tuple[str, ...]) -> bool:
    for msg in messages:
        if any(secret and secret in msg for secret in secrets_to_hide):
            return True
    return False


def _status_for(ok: bool) -> CheckStatus:
    return RESULT_OK if ok else RESULT_FAIL


def _extract_valid_quota_data(payload: Any) -> dict[str, Any] | None:
    if not isinstance(payload, dict) or payload.get("code") != "0":
        return None
    data = payload.get("data")
    if not isinstance(data, dict) or not data:
        return None
    return data


def _probe_single_region(target: LabTarget, region_url: str) -> str:
    cfg = target.make_client_config(max_retries=0, timeout=(3.05, 8.0))
    probe_cfg = type(cfg)(
        base_url=region_url,
        timeout=cfg.timeout,
        total_timeout=12.0,
        max_retries=0,
        max_response_bytes=cfg.max_response_bytes,
        allowed_hosts=cfg.allowed_hosts,
        allow_insecure_http=cfg.allow_insecure_http,
    )
    with EcoFlowClient.from_config(target.api_key, target.api_secret, probe_cfg) as client:
        payload = client.request("/iot-open/sign/device/list")
    code = str(payload.get("code")) if isinstance(payload, dict) else "error"
    return "ok" if code == "0" else f"code={code}"


def _format_probe_summary(ok_regions: list[str], results_by_region: dict[str, str]) -> tuple[CheckStatus, str]:
    if ok_regions:
        return RESULT_OK, f"Regiones activas con estas credenciales: {', '.join(ok_regions)}."
    return RESULT_WARN, f"Ninguna región devolvió code='0' ({results_by_region})."


def probe_regions(target: LabTarget) -> CheckResult:
    """Prueba qué endpoints regionales oficiales reconocen las credenciales (solo lectura)."""
    started = time.perf_counter()
    results_by_region = {name: _probe_single_region(target, url) for name, url in REGION_BASE_URLS.items()}
    ok_regions = [name for name, state in results_by_region.items() if state == "ok"]
    status, summary = _format_probe_summary(ok_regions, results_by_region)
    return CheckResult(
        check_id="LIVE-00",
        category=_CATEGORY,
        title="Sondeo de regiones oficiales (global, eu, us)",
        status=status,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"regions": results_by_region},
    )


def _summarize_device_entry(entry: dict[str, Any], target_sn: str) -> dict[str, Any]:
    raw_sn = str(entry.get("sn", ""))
    return {
        "masked_sn": mask_sn(raw_sn),
        "matches_target": raw_sn == target_sn,
        "online": entry.get("online"),
        "product_name": str(entry.get("productName", "desconocido")),
    }


def _find_matching_device(devices: list[dict[str, Any]]) -> dict[str, Any] | None:
    for item in devices:
        if item["matches_target"]:
            return item
    return None


def _extract_devices_summary(raw_devices: Any, target_sn: str) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    if not isinstance(raw_devices, list):
        return [], None
    devices = [_summarize_device_entry(item, target_sn) for item in raw_devices if isinstance(item, dict)]
    return devices, _find_matching_device(devices)


def _format_device_list_outcome(
    devices: list[dict[str, Any]],
    matched: dict[str, Any] | None,
) -> tuple[CheckStatus, str]:
    if matched is not None:
        return (
            RESULT_OK,
            f"Dispositivo encontrado ({matched['product_name']}, online={matched['online']}); "
            f"{len(devices)} equipo(s) en la cuenta.",
        )
    return (
        RESULT_WARN,
        f"API respondió code='0' ({len(devices)} equipos), pero el SN configurado no figuró en la lista.",
    )


def _extract_device_list_payload(payload: Any) -> tuple[bool, Any, Any]:
    if not isinstance(payload, dict):
        return False, None, None
    return payload.get("code") == "0", payload.get("code"), payload.get("data")


def check_live_device_list(target: LabTarget) -> CheckResult:
    """Valida EcoFlowClient.request('/iot-open/sign/device/list') sin query params."""
    started = time.perf_counter()
    with _capture_ecoflow_logs() as logs, target.create_client() as client:
        payload = client.request("/iot-open/sign/device/list")
    leaked = _find_leaked_secrets(logs.messages, target.secrets_to_redact)
    valid_resp, code, raw_data = _extract_device_list_payload(payload)
    if leaked or not valid_resp:
        return CheckResult(
            check_id="LIVE-01",
            category=_CATEGORY,
            title="Listado de dispositivos (HMAC sin query params)",
            status=RESULT_FAIL,
            duration_ms=_elapsed_ms(started),
            summary=f"Fallo en /device/list (code={code!r}, secret_leaked={leaked}).",
            details={"code": code, "secret_leaked": leaked},
        )
    devices, matched = _extract_devices_summary(raw_data, target.sn)
    status, summary = _format_device_list_outcome(devices, matched)
    return CheckResult(
        check_id="LIVE-01",
        category=_CATEGORY,
        title="Listado de dispositivos (HMAC sin query params)",
        status=status,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"device_count": len(devices), "matched_device": matched, "devices": devices},
    )


def check_live_signed_request_quota(target: LabTarget) -> CheckResult:
    """Valida EcoFlowClient.request con parámetros y filtrado de valores None."""
    started = time.perf_counter()
    with _capture_ecoflow_logs() as logs, target.create_client() as client:
        payload = client.request("/iot-open/sign/device/quota/all", {"sn": target.sn, "ignored_param": None})
    leaked = _find_leaked_secrets(logs.messages, target.secrets_to_redact)
    data = _extract_valid_quota_data(payload)
    ok = not leaked and data is not None
    keys_count = len(data) if data is not None else 0
    summary = (
        f"GET /quota/all firmado OK (code='0', {keys_count} claves en data, parámetro None filtrado)."
        if ok
        else f"Fallo en request(/quota/all) (secret_leaked={leaked})."
    )
    return CheckResult(
        check_id="LIVE-02",
        category=_CATEGORY,
        title="Petición firmada request() con filtrado de params None",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"keys_count": keys_count, "secret_leaked": leaked},
    )


def check_live_quota_raw(target: LabTarget) -> tuple[CheckResult, dict[str, Any] | None]:
    """Valida get_device_quota(sn, as_model=False) y retorna el sobre crudo."""
    started = time.perf_counter()
    with _capture_ecoflow_logs() as logs, target.create_client() as client:
        raw_envelope = client.get_device_quota(target.sn, as_model=False)
    leaked = _find_leaked_secrets(logs.messages, target.secrets_to_redact)
    data = _extract_valid_quota_data(raw_envelope)
    ok = not leaked and data is not None
    keys_count = len(data) if data is not None else 0
    summary = (
        f"Sobre crudo recibido (code='0', {keys_count} claves en 'data', 0 fugas en logs)."
        if ok
        else f"get_device_quota(as_model=False) devolvió respuesta inválida (secret_leaked={leaked})."
    )
    result = CheckResult(
        check_id="LIVE-03",
        category=_CATEGORY,
        title="Consulta get_device_quota(as_model=False) en vivo",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"keys_count": keys_count, "secret_leaked": leaked},
    )
    return result, raw_envelope if ok else None


def _extract_telemetry_snapshot(quota: DeviceQuota) -> dict[str, Any]:
    return {
        "battery_level": quota.battery.level,
        "battery_target_level": quota.battery.target_level,
        "battery_health": quota.battery.health,
        "battery_cycles": quota.battery.cycles,
        "battery_temp_c": quota.battery.temp_c,
        "battery_voltage_mv": quota.battery.voltage_mv,
        "battery_remain_cap_mah": quota.battery.remain_cap_mah,
        "battery_full_cap_mah": quota.battery.full_cap_mah,
        "power_in_total_w": quota.power_in.total_watts,
        "power_in_ac_w": quota.power_in.ac_watts,
        "power_in_solar_w": quota.power_in.solar_watts,
        "power_in_ac_voltage_mv": quota.power_in.ac_in_voltage,
        "power_in_ac_freq_hz": quota.power_in.ac_in_freq,
        "power_out_total_w": quota.power_out.total_watts,
        "power_out_ac_w": quota.power_out.ac_watts,
        "power_out_dc_usb_w": quota.power_out.dc_usb_watts,
        "power_out_ac_enabled": quota.power_out.ac_enabled,
        "power_out_dc_enabled": quota.power_out.dc_enabled,
    }


def _validate_battery_bounds(quota: DeviceQuota) -> list[str]:
    issues: list[str] = []
    if not (_SOC_MIN <= quota.battery.level <= _SOC_MAX):
        issues.append(f"battery.level fuera de rango: {quota.battery.level}")
    if not (_SOC_MIN <= quota.battery.health <= _SOC_MAX):
        issues.append(f"battery.health fuera de rango: {quota.battery.health}")
    return issues


def _validate_power_out_invariants(quota: DeviceQuota) -> list[str]:
    issues: list[str] = []
    if quota.power_out.ac_enabled not in _SWITCH_VALUES:
        issues.append(f"ac_enabled anómalo: {quota.power_out.ac_enabled}")
    if quota.power_out.dc_enabled not in _SWITCH_VALUES:
        issues.append(f"dc_enabled anómalo: {quota.power_out.dc_enabled}")
    expected_dc_usb = (
        quota.power_out.dc_car_watts
        + quota.power_out.usb_c_1_watts
        + quota.power_out.usb_c_2_watts
        + quota.power_out.usb_a_1_watts
        + quota.power_out.usb_a_2_watts
        + quota.power_out.usb_a_qc_watts
    )
    if quota.power_out.dc_usb_watts != expected_dc_usb:
        issues.append("dc_usb_watts no coincide con suma de puertos DC/USB")
    return issues


def _validate_quota_invariants(quota: DeviceQuota) -> list[str]:
    issues = _validate_battery_bounds(quota) + _validate_power_out_invariants(quota)
    if "raw_data" in quota.model_dump():
        issues.append("raw_data apareció en model_dump()")
    return issues


def check_live_quota_model(target: LabTarget) -> tuple[CheckResult, DeviceQuota | None]:
    """Valida get_device_quota(sn, as_model=True), invariantes de modelo y telemetría real."""
    started = time.perf_counter()
    with _capture_ecoflow_logs() as logs, target.create_client() as client:
        quota = client.get_device_quota(target.sn, as_model=True)
    leaked = _find_leaked_secrets(logs.messages, target.secrets_to_redact)
    if leaked or not isinstance(quota, DeviceQuota):
        return (
            CheckResult(
                check_id="LIVE-04",
                category=_CATEGORY,
                title="Parseo DeviceQuota (as_model=True) e invariantes",
                status=RESULT_FAIL,
                duration_ms=_elapsed_ms(started),
                summary=f"No se pudo construir DeviceQuota desde el equipo real (secret_leaked={leaked}).",
                details={"secret_leaked": leaked},
            ),
            None,
        )
    issues = _validate_quota_invariants(quota)
    snapshot = _extract_telemetry_snapshot(quota)
    ok = not issues
    summary = (
        f"DeviceQuota válido: batería {quota.battery.level}% (SOH {quota.battery.health}%), "
        f"in={quota.power_in.total_watts}W, out={quota.power_out.total_watts}W."
        if ok
        else f"Invariantes incumplidos: {'; '.join(issues)}"
    )
    return (
        CheckResult(
            check_id="LIVE-04",
            category=_CATEGORY,
            title="Parseo DeviceQuota (as_model=True) e invariantes",
            status=RESULT_OK if ok else RESULT_FAIL,
            duration_ms=_elapsed_ms(started),
            summary=summary,
            details={"telemetry": snapshot, "model_warnings": logs.warnings, "issues": issues},
        ),
        quota,
    )


def _group_unmapped_prefixes(unmapped_keys: list[str]) -> dict[str, int]:
    prefixes = [key.split(".", maxsplit=1)[0] if "." in key else "root" for key in unmapped_keys]
    return dict(sorted(Counter(prefixes).items()))


def _verify_defensive_copy(raw_data: dict[str, Any]) -> bool:
    copy_check = dict(raw_data)
    quota_copy = DeviceQuota.from_ecoflow_json(copy_check)
    copy_check["_lab_probe"] = "mutated"
    return "_lab_probe" not in quota_copy.raw_data


def _collect_safe_unmapped(raw_data: dict[str, Any]) -> tuple[list[str], list[str]]:
    unmapped = sorted(key for key in raw_data if key not in KNOWN_MODEL_ALIASES)
    sample = [key for key in unmapped if not is_sensitive_key(key)][:25]
    return unmapped, sample


def check_schema_alias_coverage(raw_data: dict[str, Any] | None) -> CheckResult:
    """Audita los 25 alias de models.py frente al diccionario real 'data' del EcoFlow."""
    started = time.perf_counter()
    if not raw_data:
        return CheckResult(
            check_id="LIVE-05",
            category=_CATEGORY,
            title="Auditoría de cobertura de esquema (25 alias vs real)",
            status=RESULT_SKIP,
            duration_ms=_elapsed_ms(started),
            summary="Omitido porque LIVE-03/LIVE-04 no obtuvo 'data' válido.",
        )
    matched = sorted(KNOWN_MODEL_ALIASES.intersection(raw_data.keys()))
    missing = sorted(KNOWN_MODEL_ALIASES.difference(raw_data.keys()))
    unmapped, safe_unmapped_sample = _collect_safe_unmapped(raw_data)
    ok = all((bool(matched), _verify_defensive_copy(raw_data)))
    summary = (
        f"{len(matched)}/{len(KNOWN_MODEL_ALIASES)} alias presentes en el equipo; "
        f"{len(unmapped)} claves extra en 'data' (copia defensiva OK)."
        if ok
        else "Ningún alias conocido coincidió con el payload real o falló copia defensiva."
    )
    return CheckResult(
        check_id="LIVE-05",
        category=_CATEGORY,
        title="Auditoría de cobertura de esquema (25 alias vs real)",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={
            "matched_count": len(matched),
            "total_known_aliases": len(KNOWN_MODEL_ALIASES),
            "matched_aliases": matched,
            "missing_aliases": missing,
            "total_raw_keys": len(raw_data),
            "unmapped_keys_count": len(unmapped),
            "unmapped_by_prefix": _group_unmapped_prefixes(unmapped),
            "unmapped_sample_keys": safe_unmapped_sample,
        },
    )


def check_live_from_config_and_session(target: LabTarget) -> CheckResult:
    """Valida EcoFlowClient.from_config, reutilización sin cookies y recreación tras close()."""
    started = time.perf_counter()
    cfg = target.make_client_config(max_retries=1, timeout=(3.05, 10.0))
    with _capture_ecoflow_logs() as logs:
        client = EcoFlowClient.from_config(target.api_key, target.api_secret, cfg)
        reads = (
            client.get_device_quota(target.sn, as_model=True),
            client.get_device_quota(target.sn, as_model=True),
        )
        cookies_empty = len(client._get_session().cookies) == 0
        client.close()
        third = client.get_device_quota(target.sn, as_model=True)
        client.close()
    leaked = _find_leaked_secrets(logs.messages, target.secrets_to_redact)
    all_quotas_ok = all(isinstance(item, DeviceQuota) for item in (*reads, third))
    ok = all((not leaked, cookies_empty, all_quotas_ok))
    summary = (
        "from_config OK: 2 lecturas en sesión reutilizada (0 cookies) + 1 lectura tras close()."
        if ok
        else f"Fallo en from_config/sesión (cookies_empty={cookies_empty}, secret_leaked={leaked})."
    )
    return CheckResult(
        check_id="LIVE-06",
        category=_CATEGORY,
        title="from_config(), sesión sin cookies y recreación tras close()",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"cookies_empty": cookies_empty, "secret_leaked": leaked},
    )


def _run_concurrent_reads(client: EcoFlowClient, sn: str) -> list[DeviceQuota | None]:
    with ThreadPoolExecutor(max_workers=_CONCURRENCY_WORKERS) as pool:
        futures = [pool.submit(client.get_device_quota, sn, True) for _ in range(_CONCURRENCY_WORKERS)]
        return [future.result() for future in futures]


def check_live_concurrency(target: LabTarget) -> CheckResult:
    """Valida concurrencia thread-safe compartiendo un EcoFlowClient entre 3 hilos."""
    started = time.perf_counter()
    with _capture_ecoflow_logs() as logs, target.create_client() as client:
        quotas = _run_concurrent_reads(client, target.sn)
    leaked = _find_leaked_secrets(logs.messages, target.secrets_to_redact)
    success_count = sum(isinstance(item, DeviceQuota) for item in quotas)
    ok = all((not leaked, success_count == _CONCURRENCY_WORKERS))
    summary = (
        f"{success_count}/{_CONCURRENCY_WORKERS} lecturas concurrentes exitosas sin condiciones de carrera."
        if ok
        else f"Solo {success_count}/{_CONCURRENCY_WORKERS} lecturas concurrentes exitosas (secret_leaked={leaked})."
    )
    return CheckResult(
        check_id="LIVE-07",
        category=_CATEGORY,
        title="Concurrencia thread-safe (3 hilos simultáneos en vivo)",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"workers": _CONCURRENCY_WORKERS, "success_count": success_count, "secret_leaked": leaked},
    )


def check_live_invalid_sn(target: LabTarget) -> CheckResult:
    """Valida manejo seguro ante SN inexistente en vivo (retorna None sin fuga en logs)."""
    started = time.perf_counter()
    cfg = target.make_client_config(max_retries=0)
    with _capture_ecoflow_logs() as logs, EcoFlowClient.from_config(target.api_key, target.api_secret, cfg) as client:
        quota = client.get_device_quota(_INVALID_SN_PROBE, as_model=True)
    leaked = _find_leaked_secrets(logs.messages, target.secrets_to_redact)
    ok = quota is None and not leaked and bool(logs.records)
    summary = (
        "SN inexistente manejado con retorno None, error sanitizado y 0 fugas de credenciales."
        if ok
        else f"Respuesta inesperada para SN inexistente (quota={quota is not None}, leaked={leaked})."
    )
    return CheckResult(
        check_id="LIVE-08",
        category="live-negative",
        title="Error lógico real: SN inexistente y sanitización de logs",
        status=RESULT_OK if ok else RESULT_FAIL,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"log_records": len(logs.records), "secret_leaked": leaked},
    )


def check_live_invalid_secret(target: LabTarget) -> CheckResult:
    """Valida rechazo real de firma HMAC con secreto efímero inválido y 0 fugas en logs."""
    started = time.perf_counter()
    wrong_secret = secrets.token_hex(16)
    cfg = target.make_client_config(max_retries=0)
    with _capture_ecoflow_logs() as logs, EcoFlowClient.from_config(target.api_key, wrong_secret, cfg) as client:
        quota = client.get_device_quota(target.sn, as_model=True)
    all_secrets = (*target.secrets_to_redact, wrong_secret)
    leaked = _find_leaked_secrets(logs.messages, all_secrets)
    ok = quota is None and not leaked
    summary = (
        "Firma HMAC inválida rechazada por EcoFlow con retorno None y 0 fugas en logs."
        if ok
        else f"Fallo en prueba de secreto inválido (quota={quota is not None}, leaked={leaked})."
    )
    return CheckResult(
        check_id="LIVE-09",
        category="live-negative",
        title="Seguridad real: rechazo de firma HMAC inválida",
        status=RESULT_OK if ok else RESULT_FAIL,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"log_records": len(logs.records), "secret_leaked": leaked},
    )


def check_live_anti_oom_limit(target: LabTarget) -> CheckResult:
    """Valida corte anti-OOM (max_response_bytes=32) contra la respuesta real de EcoFlow."""
    started = time.perf_counter()
    cfg = target.make_client_config(max_retries=0, max_response_bytes=_ANTI_OOM_BYTES_LIMIT)
    with _capture_ecoflow_logs() as logs, EcoFlowClient.from_config(target.api_key, target.api_secret, cfg) as client:
        quota = client.get_device_quota(target.sn, as_model=True)
    leaked = _find_leaked_secrets(logs.messages, target.secrets_to_redact)
    oom_logged = any("límite máximo permitido" in msg for msg in logs.messages)
    ok = all((quota is None, oom_logged, not leaked))
    summary = (
        f"Corte anti-OOM ({_ANTI_OOM_BYTES_LIMIT} bytes) activado sobre respuesta real sin fugas."
        if ok
        else f"El límite anti-OOM no se activó como se esperaba (oom_logged={oom_logged}, leaked={leaked})."
    )
    return CheckResult(
        check_id="LIVE-10",
        category="live-negative",
        title="Protección anti-OOM (max_response_bytes=32) en vivo",
        status=_status_for(ok),
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"limit_bytes": _ANTI_OOM_BYTES_LIMIT, "oom_logged": oom_logged, "secret_leaked": leaked},
    )


def _select_schema_raw_data(raw_envelope: dict[str, Any] | None, quota: DeviceQuota | None) -> dict[str, Any] | None:
    if isinstance(raw_envelope, dict):
        data = raw_envelope.get("data")
        if isinstance(data, dict):
            return data
    return quota.raw_data if quota is not None else None


@dataclass(frozen=True)
class LiveRunOptions:
    """Opciones de ejecución para la batería en vivo."""

    probe_all_regions: bool = False
    skip_negative: bool = False


def run_live_checks(target: LabTarget, options: LiveRunOptions | None = None) -> list[CheckResult]:
    """Ejecuta todas las verificaciones en vivo (100% solo lectura) contra el equipo real."""
    opts = options or LiveRunOptions()
    results: list[CheckResult] = [probe_regions(target)] if opts.probe_all_regions else []
    raw_res, raw_envelope = check_live_quota_raw(target)
    model_res, quota = check_live_quota_model(target)
    results.extend(
        [
            check_live_device_list(target),
            check_live_signed_request_quota(target),
            raw_res,
            model_res,
            check_schema_alias_coverage(_select_schema_raw_data(raw_envelope, quota)),
            check_live_from_config_and_session(target),
            check_live_concurrency(target),
        ]
    )
    if not opts.skip_negative:
        results.extend(
            [
                check_live_invalid_sn(target),
                check_live_invalid_secret(target),
                check_live_anti_oom_limit(target),
            ]
        )
    return results
