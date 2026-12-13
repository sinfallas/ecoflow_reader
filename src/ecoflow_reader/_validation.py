# SPDX-License-Identifier: GPL-2.0-only
"""Configuración inmutable, validación de entradas y sanitización de logs para EcoFlow."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Collection
from dataclasses import dataclass
from typing import Any
from urllib.parse import ParseResult, urlparse

log = logging.getLogger(__name__)

OFFICIAL_ECOFLOW_HOSTS: frozenset[str] = frozenset(
    {
        "api.ecoflow.com",
        "api-e.ecoflow.com",
        "api-a.ecoflow.com",
    }
)
REGION_BASE_URLS: dict[str, str] = {
    "global": "https://api.ecoflow.com",
    "eu": "https://api-e.ecoflow.com",
    "us": "https://api-a.ecoflow.com",
}
DEFAULT_TIMEOUT: tuple[float, float] = (3.05, 10.0)
DEFAULT_TOTAL_TIMEOUT: float = 30.0
DEFAULT_MAX_RESPONSE_BYTES: int = 2 * 1024 * 1024
RETRYABLE_STATUS_CODES: frozenset[int] = frozenset({429, 502, 503, 504})

_TIMEOUT_PAIR_LEN = 2
_LOG_SNIPPET_LIMIT = 256
_SN_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_CONTROL_OR_ANSI_RE = re.compile(r"(?:\x1b\[[0-?]*[ -/]*[@-~]|[\x00-\x1f\x7f])")
_PARAM_FORBIDDEN_RE = re.compile(r"[&=\x00-\x1f\x7f]")
_QUERY_URL_RE = re.compile(r"\?[^\s'\"]*")


@dataclass(frozen=True)
class EcoFlowClientConfig:
    """Configuración inmutable de red, seguridad y resiliencia para EcoFlowClient."""

    base_url: str = "https://api.ecoflow.com"
    timeout: tuple[float, float] = DEFAULT_TIMEOUT
    total_timeout: float = DEFAULT_TOTAL_TIMEOUT
    max_retries: int = 2
    backoff_factor: float = 0.2
    max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES
    allowed_hosts: Collection[str] | None = OFFICIAL_ECOFLOW_HOSTS
    allow_insecure_http: bool = False
    trust_env: bool = True

    def __post_init__(self) -> None:
        validate_positive_pair(self.timeout, "timeout")
        validate_positive_number(self.total_timeout, "total_timeout")
        validate_non_negative_number(self.backoff_factor, "backoff_factor")
        validate_config_integers(self.max_retries, self.max_response_bytes)


def validate_positive_pair(pair: tuple[float, float], name: str) -> None:
    """Valida una tupla (connect, read) de timeouts positivos."""
    if len(pair) != _TIMEOUT_PAIR_LEN or pair[0] <= 0 or pair[1] <= 0:
        raise ValueError(f"{name} debe ser una tupla (connect, read) de números positivos.")


def validate_positive_number(value: float, name: str) -> None:
    """Valida que un número flotante sea estrictamente mayor que cero."""
    if value <= 0:
        raise ValueError(f"{name} debe ser mayor que 0.")


def validate_non_negative_number(value: float, name: str) -> None:
    """Valida que un número flotante no sea negativo."""
    if value < 0:
        raise ValueError(f"{name} no puede ser negativo.")


def validate_config_integers(max_retries: int, max_response_bytes: int) -> None:
    """Valida cotas enteras de reintentos y tamaño máximo de respuesta."""
    if max_retries < 0:
        raise ValueError("max_retries no puede ser negativo.")
    if max_response_bytes <= 0:
        raise ValueError("max_response_bytes debe ser mayor que 0.")


def sanitize_log_text(raw: str, max_len: int = _LOG_SNIPPET_LIMIT) -> str:
    """Elimina caracteres de control/ANSI, redacta query strings y trunca el texto."""
    without_query = _QUERY_URL_RE.sub("?<redacted>", raw)
    cleaned = _CONTROL_OR_ANSI_RE.sub(" ", without_query).strip()
    if len(cleaned) > max_len:
        return cleaned[:max_len] + "..."
    return cleaned


def validate_non_empty(value: str, field_name: str) -> str:
    """Asegura que el parámetro sea una cadena no vacía ni compuesta solo de espacios."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} debe ser una cadena no vacía.")
    return value.strip()


def _validate_url_components(parsed: ParseResult) -> str:
    host = parsed.hostname
    if not host:
        raise ValueError("base_url debe contener un host válido.")
    if any((parsed.username, parsed.password, parsed.query, parsed.fragment)):
        raise ValueError("base_url no puede contener credenciales, query ni fragmentos.")
    return host.lower()


def _validate_host_allowed(host: str, allowed_hosts: Collection[str] | None) -> None:
    if allowed_hosts is None:
        return
    normalized = {item.lower() for item in allowed_hosts}
    if host not in normalized:
        raise ValueError(f"Host no permitido en base_url: {host}")


def validate_base_url(
    base_url: str,
    allowed_hosts: Collection[str] | None,
    allow_insecure_http: bool,
) -> str:
    """Valida esquema, componentes y allowlist de host en base_url normalizada."""
    cleaned = validate_non_empty(base_url, "base_url").rstrip("/")
    parsed = urlparse(cleaned)
    allowed_schemes = ("https", "http") if allow_insecure_http else ("https",)
    if parsed.scheme not in allowed_schemes:
        raise ValueError(f"Esquema no permitido en base_url: {parsed.scheme!r}")
    host = _validate_url_components(parsed)
    _validate_host_allowed(host, allowed_hosts)
    return cleaned


def validate_path(path: str) -> str:
    """Valida que la ruta HTTP comience por '/' sin autoridad ni caracteres de control."""
    if not isinstance(path, str) or not path.startswith("/"):
        raise ValueError("path debe comenzar con '/'.")
    forbidden = (path.startswith("//"), "://" in path, bool(_CONTROL_OR_ANSI_RE.search(path)))
    if any(forbidden):
        raise ValueError("path contiene secuencias o caracteres no permitidos.")
    return path


def validate_sn(sn: str) -> str:
    """Valida el formato y longitud del número de serie del dispositivo."""
    cleaned = validate_non_empty(sn, "sn")
    if not _SN_PATTERN.match(cleaned):
        raise ValueError("sn contiene caracteres o longitud inválidos.")
    return cleaned


def _validate_param_entry(key: str, value: Any) -> tuple[str, str]:
    text_value = str(value)
    if not key or _PARAM_FORBIDDEN_RE.search(key) or _PARAM_FORBIDDEN_RE.search(text_value):
        raise ValueError(f"Parámetro de firma inválido: {key!r}")
    return key, text_value


def sanitize_params(params: dict[str, Any] | None) -> dict[str, str]:
    """Filtra claves con valor None y rechaza delimitadores no permitidos en firma."""
    if not params:
        return {}
    sanitized: dict[str, str] = {}
    for key, value in params.items():
        if value is None:
            continue
        clean_key, clean_val = _validate_param_entry(key, value)
        sanitized[clean_key] = clean_val
    return sanitized


def parse_retry_after(header_value: str | None, max_wait: float) -> float | None:
    """Interpreta Retry-After numérico acotado por el deadline máximo."""
    if not header_value:
        return None
    try:
        parsed = float(header_value.strip())
    except ValueError:
        return None
    if parsed < 0:
        return None
    return min(parsed, max_wait)


def parse_json_object(raw_bytes: bytes) -> dict[str, Any] | None:
    """Decodifica JSON verificando en tiempo de ejecución que la raíz sea un objeto dict."""
    try:
        payload = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        log.error("Respuesta JSON inválida desde la API: %s", sanitize_log_text(str(exc)))
        return None
    if not isinstance(payload, dict):
        log.error("Se esperaba un objeto JSON desde la API, se recibió: %s", type(payload).__name__)
        return None
    return payload


def extract_quota_data(response: dict[str, Any] | None) -> dict[str, Any] | None:
    """Valida el sobre lógico de EcoFlow registrando errores cuando code != '0'."""
    if response is None:
        return None
    if response.get("code") != "0":
        code = sanitize_log_text(str(response.get("code", "")))
        message = sanitize_log_text(str(response.get("message", "")))
        log.error("Error lógico de la API de EcoFlow (code=%s): %s", code, message)
        return None
    data = response.get("data")
    if not isinstance(data, dict) or not data:
        log.error("La respuesta de EcoFlow no contiene un objeto 'data' no vacío.")
        return None
    return data
