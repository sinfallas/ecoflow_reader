# SPDX-License-Identifier: GPL-2.0-only
"""Verificaciones de contrato público, configuración y guardias locales de ecoflow_reader."""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import ecoflow_reader
from ecoflow_reader import (
    OFFICIAL_ECOFLOW_HOSTS,
    REGION_BASE_URLS,
    BatteryStatus,
    DeviceQuota,
    EcoFlowClient,
    EcoFlowClientConfig,
    PowerIn,
    __version__,
)
from lab.config import LabTarget
from lab.reporting import RESULT_FAIL, RESULT_OK, CheckResult

_CATEGORY = "core"
_EXPECTED_EXPORTS: frozenset[str] = frozenset(
    {
        "BatteryStatus",
        "DeviceQuota",
        "EcoFlowClient",
        "EcoFlowClientConfig",
        "OFFICIAL_ECOFLOW_HOSTS",
        "PowerIn",
        "PowerOut",
        "REGION_BASE_URLS",
        "__version__",
    }
)
_EXPECTED_REGIONS: frozenset[str] = frozenset({"global", "eu", "us"})
_EXPECTED_DC_USB_SUM = 67
_EXPECTED_COERCED_SOC = 83


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000.0


def _raises_value_error(func: Callable[[], Any]) -> bool:
    try:
        func()
    except ValueError:
        return True
    return False


def check_package_exports() -> CheckResult:
    """Valida __all__, __version__, py.typed y NullHandler de la librería."""
    started = time.perf_counter()
    pkg_dir = Path(ecoflow_reader.__file__).parent
    py_typed_ok = (pkg_dir / "py.typed").is_file()
    exports_ok = set(ecoflow_reader.__all__) == _EXPECTED_EXPORTS
    null_handler_ok = any(
        isinstance(handler, logging.NullHandler) for handler in logging.getLogger("ecoflow_reader").handlers
    )
    all_ok = all((py_typed_ok, exports_ok, bool(__version__), null_handler_ok))
    summary = (
        f"v{__version__}, {len(ecoflow_reader.__all__)} exports, py.typed y NullHandler presentes."
        if all_ok
        else "Contrato público incompleto (revisar __all__, py.typed o NullHandler)."
    )
    return CheckResult(
        check_id="CORE-01",
        category=_CATEGORY,
        title="Exports públicos, versión, py.typed y NullHandler",
        status=RESULT_OK if all_ok else RESULT_FAIL,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={
            "version": __version__,
            "exports_count": len(ecoflow_reader.__all__),
            "py_typed": py_typed_ok,
            "null_handler": null_handler_ok,
        },
    )


def _region_hosts_valid() -> tuple[list[str], bool]:
    region_keys = frozenset(REGION_BASE_URLS.keys())
    parsed_hosts = frozenset(urlparse(url).hostname or "" for url in REGION_BASE_URLS.values())
    all_https = all(url.startswith("https://") for url in REGION_BASE_URLS.values())
    ok = all((region_keys == _EXPECTED_REGIONS, parsed_hosts == OFFICIAL_ECOFLOW_HOSTS, all_https))
    return sorted(region_keys), ok


def check_region_constants() -> CheckResult:
    """Valida correspondencia exacta entre REGION_BASE_URLS y OFFICIAL_ECOFLOW_HOSTS."""
    started = time.perf_counter()
    regions, ok = _region_hosts_valid()
    summary = (
        f"Regiones {regions} mapeadas a {len(OFFICIAL_ECOFLOW_HOSTS)} hosts HTTPS oficiales."
        if ok
        else "Inconsistencia detectada entre REGION_BASE_URLS y OFFICIAL_ECOFLOW_HOSTS."
    )
    return CheckResult(
        check_id="CORE-02",
        category=_CATEGORY,
        title="Constantes regionales y allowlist oficial EcoFlow",
        status=RESULT_OK if ok else RESULT_FAIL,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"regions": regions, "official_hosts": sorted(OFFICIAL_ECOFLOW_HOSTS)},
    )


def _invalid_config_cases() -> list[tuple[str, Callable[[], Any]]]:
    return [
        ("http_disallowed", lambda: EcoFlowClient("k", "s", base_url="http://api.ecoflow.com")),
        ("unknown_host", lambda: EcoFlowClient("k", "s", base_url="https://evil.example.com")),
        ("url_with_query", lambda: EcoFlowClient("k", "s", base_url="https://api.ecoflow.com?foo=bar")),
        ("zero_timeout", lambda: EcoFlowClientConfig(timeout=(0.0, 5.0))),
        ("negative_retries", lambda: EcoFlowClientConfig(max_retries=-1)),
        ("zero_max_bytes", lambda: EcoFlowClientConfig(max_response_bytes=0)),
        ("negative_backoff", lambda: EcoFlowClientConfig(backoff_factor=-0.1)),
    ]


def check_config_validation() -> CheckResult:
    """Comprueba que EcoFlowClientConfig y validate_base_url rechazan configuraciones inseguras."""
    started = time.perf_counter()
    failed_guards = [name for name, case in _invalid_config_cases() if not _raises_value_error(case)]
    ok = not failed_guards
    summary = (
        f"{len(_invalid_config_cases())}/{len(_invalid_config_cases())} guardias de configuración bloqueados."
        if ok
        else f"Guardias no bloqueados: {', '.join(failed_guards)}"
    )
    return CheckResult(
        check_id="CORE-03",
        category=_CATEGORY,
        title="Validación de EcoFlowClientConfig y seguridad base_url",
        status=RESULT_OK if ok else RESULT_FAIL,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"failed_guards": failed_guards},
    )


def _is_api_secret_readonly(client: EcoFlowClient) -> bool:
    dynamic_client: Any = client
    try:
        dynamic_client.api_secret = client.base_url
    except AttributeError:
        return True
    return False


def _invalid_input_cases(client: EcoFlowClient) -> list[tuple[str, Callable[[], Any]]]:
    return [
        ("empty_key", lambda: EcoFlowClient("   ", "secret")),
        ("path_without_slash", lambda: client.request("iot-open/sign/device/list")),
        ("path_protocol_relative", lambda: client.request("//evil.example/api")),
        ("path_with_newline", lambda: client.request("/iot-open/sign\nInjected")),
        ("invalid_sn_chars", lambda: client.get_device_quota("BAD SN!@#")),
        ("param_with_ampersand", lambda: client.request("/iot-open/sign/device/list", {"a&b": "1"})),
    ]


def _collect_failed_input_guards(client: EcoFlowClient) -> list[str]:
    return [name for name, fn in _invalid_input_cases(client) if not _raises_value_error(fn)]


def check_client_guards_and_lifecycle(target: LabTarget) -> CheckResult:
    """Valida redacción de __repr__, api_secret solo lectura, entradas inválidas y context manager."""
    started = time.perf_counter()
    with target.create_client() as client:
        repr_text = repr(client)
        repr_safe = all(secret not in repr_text for secret in target.secrets_to_redact)
        readonly_ok = _is_api_secret_readonly(client)
        failed_cases = _collect_failed_input_guards(client)
    client.close()
    ok = all((repr_safe, readonly_ok, not failed_cases))
    summary = (
        "__repr__ redactado, api_secret inmutable, context manager/close() y 6 validaciones de entrada OK."
        if ok
        else f"Fallo en guardias de EcoFlowClient (repr_safe={repr_safe}, readonly={readonly_ok}, {failed_cases})."
    )
    return CheckResult(
        check_id="CORE-04",
        category=_CATEGORY,
        title="Guardias de seguridad y ciclo de vida de EcoFlowClient",
        status=RESULT_OK if ok else RESULT_FAIL,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={"repr": repr_text, "readonly_secret": readonly_ok, "failed_cases": failed_cases},
    )


def _check_coercion_rejections() -> list[str]:
    failures: list[str] = []
    if not _raises_value_error(lambda: BatteryStatus(**{"pd.soc": True})):
        failures.append("bool_not_rejected")
    if not _raises_value_error(lambda: BatteryStatus(**{"pd.soc": math.nan})):
        failures.append("nan_not_rejected")
    if not _raises_value_error(lambda: PowerIn(**{"unexpected_field": 1})):
        failures.append("extra_forbid_broken")
    return failures


def check_model_contract_offline() -> CheckResult:
    """Valida coerción CoercedInt, extra='forbid', dc_usb_watts y copia defensiva de raw_data."""
    started = time.perf_counter()
    source: dict[str, Any] = {
        "pd.soc": 82.6,
        "mppt.carOutWatts": 20,
        "pd.typec1Watts": 15,
        "pd.typec2Watts": 12,
        "pd.usb1Watts": 8,
        "pd.usb2Watts": 7,
        "pd.qcUsb1Watts": 5,
        "custom.extra": "kept-in-raw",
    }
    quota = DeviceQuota.from_ecoflow_json(source)
    source["custom.extra"] = "mutated"
    coercion_failures = _check_coercion_rejections()
    defensive_ok = quota.raw_data.get("custom.extra") == "kept-in-raw"
    excluded_ok = "raw_data" not in quota.model_dump()
    values_ok = all(
        (quota.battery.level == _EXPECTED_COERCED_SOC, quota.power_out.dc_usb_watts == _EXPECTED_DC_USB_SUM)
    )
    ok = all((defensive_ok, excluded_ok, values_ok, not coercion_failures))
    summary = (
        "CoercedInt, extra='forbid', PowerOut.dc_usb_watts y copia defensiva raw_data verificados."
        if ok
        else f"Fallo en contrato de modelos: {coercion_failures}"
    )
    return CheckResult(
        check_id="CORE-05",
        category=_CATEGORY,
        title="Contrato Pydantic v2 (DeviceQuota, CoercedInt, dc_usb_watts)",
        status=RESULT_OK if ok else RESULT_FAIL,
        duration_ms=_elapsed_ms(started),
        summary=summary,
        details={
            "coerced_soc": quota.battery.level,
            "dc_usb_watts": quota.power_out.dc_usb_watts,
            "raw_data_defensive_copy": defensive_ok,
            "raw_data_excluded_from_dump": excluded_ok,
            "coercion_failures": coercion_failures,
        },
    )


def run_core_checks(target: LabTarget) -> list[CheckResult]:
    """Ejecuta todas las verificaciones de contrato local de la librería."""
    return [
        check_package_exports(),
        check_region_constants(),
        check_config_validation(),
        check_client_guards_and_lifecycle(target),
        check_model_contract_offline(),
    ]
