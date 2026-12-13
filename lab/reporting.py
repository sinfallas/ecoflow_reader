# SPDX-License-Identifier: GPL-2.0-only
"""Modelos de reporte, redacción de secretos y renderizado para el laboratorio EcoFlow."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

CheckStatus = Literal["PASS", "FAIL", "WARN", "SKIP"]

RESULT_OK: CheckStatus = "PASS"
RESULT_FAIL: CheckStatus = "FAIL"
RESULT_WARN: CheckStatus = "WARN"
RESULT_SKIP: CheckStatus = "SKIP"

_SN_FULL_MASK_THRESHOLD = 4
_SN_PARTIAL_MASK_THRESHOLD = 8
_SENSITIVE_KEY_TOKENS: tuple[str, ...] = (
    "mac",
    "ssid",
    "wifi",
    "bssid",
    "ip",
    "sn",
    "token",
    "secret",
    "key",
    "pass",
    "pwd",
    "serial",
    "uid",
    "email",
    "phone",
    "lat",
    "lon",
    "gps",
)


@dataclass(frozen=True)
class CheckResult:
    """Resultado atómico de una verificación del laboratorio."""

    check_id: str
    category: str
    title: str
    status: CheckStatus
    duration_ms: float
    summary: str
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Serializa el resultado a diccionario JSON-compatible."""
        return {
            "check_id": self.check_id,
            "category": self.category,
            "title": self.title,
            "status": self.status,
            "duration_ms": round(self.duration_ms, 2),
            "summary": self.summary,
            "details": self.details,
        }


@dataclass(frozen=True)
class LabReport:
    """Informe agregado de todas las verificaciones ejecutadas en el laboratorio."""

    generated_at: str
    package_version: str
    region: str
    base_url: str
    masked_sn: str
    results: tuple[CheckResult, ...]

    def count_by_status(self, status: CheckStatus) -> int:
        """Cuenta cuántos checks finalizaron con el estado indicado."""
        return sum(1 for item in self.results if item.status == status)

    @property
    def passed_count(self) -> int:
        return self.count_by_status(RESULT_OK)

    @property
    def failed_count(self) -> int:
        return self.count_by_status(RESULT_FAIL)

    @property
    def warned_count(self) -> int:
        return self.count_by_status(RESULT_WARN)

    @property
    def skipped_count(self) -> int:
        return self.count_by_status(RESULT_SKIP)

    @property
    def verdict(self) -> Literal["GO", "NO_GO"]:
        """Devuelve GO únicamente cuando hay al menos un PASS y cero FAIL."""
        if self.failed_count == 0 and self.passed_count > 0:
            return "GO"
        return "NO_GO"

    def to_dict(self) -> dict[str, Any]:
        """Serializa el informe completo a diccionario estructurado."""
        return {
            "generated_at": self.generated_at,
            "package_version": self.package_version,
            "region": self.region,
            "base_url": self.base_url,
            "masked_sn": self.masked_sn,
            "verdict": self.verdict,
            "totals": {
                "total": len(self.results),
                "pass": self.passed_count,
                "fail": self.failed_count,
                "warn": self.warned_count,
                "skip": self.skipped_count,
            },
            "results": [item.to_dict() for item in self.results],
        }


def mask_sn(sn: str) -> str:
    """Enmascara un número de serie conservando como máximo prefijo/sufijo seguros."""
    cleaned = sn.strip()
    length = len(cleaned)
    if length <= _SN_FULL_MASK_THRESHOLD:
        return "****"
    if length <= _SN_PARTIAL_MASK_THRESHOLD:
        return f"****{cleaned[-2:]}"
    hidden_len = length - 8
    return f"{cleaned[:4]}{'*' * hidden_len}{cleaned[-4:]}"


def is_sensitive_key(key: str) -> bool:
    """Indica si el nombre de una clave sugiere datos de red, identidad o secretos."""
    lowered = key.lower()
    return any(token in lowered for token in _SENSITIVE_KEY_TOKENS)


def redact_secrets(text: str, secrets_to_hide: tuple[str, ...]) -> str:
    """Reemplaza cualquier aparición literal de secretos o SN en una cadena."""
    sanitized = text
    for secret in secrets_to_hide:
        if secret:
            sanitized = sanitized.replace(secret, "[REDACTED]")
    return sanitized


def _sanitize_dict(mapping: dict[Any, Any], secrets_to_hide: tuple[str, ...]) -> dict[str, Any]:
    return {
        redact_secrets(str(key), secrets_to_hide): sanitize_report_payload(val, secrets_to_hide)
        for key, val in mapping.items()
    }


def sanitize_report_payload(payload: Any, secrets_to_hide: tuple[str, ...]) -> Any:
    """Redacta recursivamente secretos en estructuras JSON antes de mostrarlas o persistirlas."""
    if isinstance(payload, str):
        return redact_secrets(payload, secrets_to_hide)
    if isinstance(payload, dict):
        return _sanitize_dict(payload, secrets_to_hide)
    if isinstance(payload, (list, tuple)):
        return [sanitize_report_payload(item, secrets_to_hide) for item in payload]
    return payload


def _find_check(report: LabReport, check_id: str) -> CheckResult | None:
    for item in report.results:
        if item.check_id == check_id:
            return item
    return None


def _render_telemetry_lines(report: LabReport) -> list[str]:
    model_check = _find_check(report, "LIVE-04")
    if model_check is None or not model_check.details.get("telemetry"):
        return []
    tel = model_check.details["telemetry"]
    return [
        "",
        "Telemetría real capturada:",
        f"  - Batería: {tel['battery_level']}% | Salud: {tel['battery_health']}% | "
        f"Ciclos: {tel['battery_cycles']} | Temp: {tel['battery_temp_c']}°C",
        f"  - Entrada: {tel['power_in_total_w']} W (AC: {tel['power_in_ac_w']} W, Solar: {tel['power_in_solar_w']} W)",
        f"  - Salida:  {tel['power_out_total_w']} W "
        f"(AC: {tel['power_out_ac_w']} W, DC/USB: {tel['power_out_dc_usb_w']} W)",
    ]


def _render_schema_lines(report: LabReport) -> list[str]:
    schema_check = _find_check(report, "LIVE-05")
    if schema_check is None or "matched_count" not in schema_check.details:
        return []
    details = schema_check.details
    return [
        "",
        "Cobertura de esquema EcoFlow (models.py vs dispositivo real):",
        f"  - Alias mapeados presentes: {details['matched_count']}/{details['total_known_aliases']}",
        f"  - Claves totales en data:   {details['total_raw_keys']} (no mapeadas: {details['unmapped_keys_count']})",
    ]


def render_console_summary(report: LabReport) -> str:
    """Formatea un resumen legible y compacto para terminal."""
    lines = [
        "======================================================================",
        f"  LABORATORIO PRE-PUBLICACIÓN — ecoflow-reader v{report.package_version}",
        "======================================================================",
        f"  Fecha (UTC): {report.generated_at}",
        f"  Región:      {report.region} ({report.base_url})",
        f"  Dispositivo: {report.masked_sn} (operaciones 100% solo lectura)",
        "----------------------------------------------------------------------",
    ]
    for item in report.results:
        badge = f"[{item.status}]"
        lines.append(f"  {badge} {item.check_id:<8} | {item.duration_ms:>7.1f} ms | {item.title}")
        lines.append(f"           -> {item.summary}")
    lines.extend(_render_telemetry_lines(report))
    lines.extend(_render_schema_lines(report))
    lines.extend(
        [
            "----------------------------------------------------------------------",
            f"  Totales: {report.passed_count} PASS | {report.warned_count} WARN | "
            f"{report.failed_count} FAIL | {report.skipped_count} SKIP",
            f"  VEREDICTO PRE-PUBLICACIÓN: {report.verdict}",
            "======================================================================",
        ]
    )
    return "\n".join(lines)


def _format_optional_md_lists(details: dict[str, Any]) -> list[str]:
    extra: list[str] = []
    missing = details.get("missing_aliases", [])
    if missing:
        missing_str = ", ".join(f"`{alias}`" for alias in missing)
        extra.append(f"- **Alias ausentes (valor `default=0` en este modelo/firmware):** {missing_str}")
    prefixes = details.get("unmapped_by_prefix", {})
    if prefixes:
        prefix_str = ", ".join(f"`{k}` ({v})" for k, v in sorted(prefixes.items()))
        extra.append(f"- **Claves no modeladas por prefijo:** {prefix_str}")
    return extra


def _render_md_schema_section(report: LabReport) -> list[str]:
    schema_check = _find_check(report, "LIVE-05")
    if schema_check is None or "matched_count" not in schema_check.details:
        return []
    details = schema_check.details
    lines = [
        "",
        "## Auditoría de Esquema Real vs `models.py` (25 alias)",
        "",
        f"- **Alias presentes en el equipo:** `{details['matched_count']}/{details['total_known_aliases']}`",
        f"- **Claves totales en `data`:** `{details['total_raw_keys']}`",
        f"- **Claves adicionales no modeladas:** `{details['unmapped_keys_count']}`",
    ]
    lines.extend(_format_optional_md_lists(details))
    return lines


def render_markdown_report(report: LabReport) -> str:
    """Genera un informe Markdown sanitizado apto para revisión pre-publicación."""
    lines = [
        f"# Informe de Laboratorio Pre-Publicación — `ecoflow-reader` v{report.package_version}",
        "",
        f"- **Fecha (UTC):** `{report.generated_at}`",
        f"- **Región / Endpoint:** `{report.region}` (`{report.base_url}`)",
        f"- **Dispositivo (SN redactado):** `{report.masked_sn}`",
        f"- **Veredicto:** **{report.verdict}** "
        f"(`{report.passed_count}` PASS, `{report.warned_count}` WARN, "
        f"`{report.failed_count}` FAIL, `{report.skipped_count}` SKIP)",
        "",
        "## Resultados por Verificación",
        "",
        "| ID | Categoría | Estado | Duración | Descripción | Resumen |",
        "| :--- | :--- | :--- | ---: | :--- | :--- |",
    ]
    for item in report.results:
        summary_cell = item.summary.replace("|", "\\|").replace("\n", " ")
        lines.append(
            f"| `{item.check_id}` | {item.category} | `{item.status}` | "
            f"{item.duration_ms:.1f} ms | {item.title} | {summary_cell} |"
        )
    lines.extend(_render_md_schema_section(report))
    lines.append("")
    return "\n".join(lines)


def write_report_files(
    report: LabReport,
    output_dir: Path,
    secrets_to_hide: tuple[str, ...],
) -> tuple[Path, Path]:
    """Persiste los informes JSON y Markdown aplicando redacción defensiva de secretos."""
    output_dir.mkdir(parents=True, exist_ok=True)
    json_path = output_dir / "pre_release_report.json"
    md_path = output_dir / "pre_release_report.md"

    sanitized_dict = sanitize_report_payload(report.to_dict(), secrets_to_hide)
    json_text = json.dumps(sanitized_dict, indent=2, ensure_ascii=False) + "\n"
    md_text = redact_secrets(render_markdown_report(report), secrets_to_hide)

    json_path.write_text(json_text, encoding="utf-8")
    md_path.write_text(md_text, encoding="utf-8")
    return json_path, md_path
