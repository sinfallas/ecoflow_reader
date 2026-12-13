# SPDX-License-Identifier: GPL-2.0-only
"""Cliente HTTP firmado con HMAC-SHA256 para la API pública de EcoFlow."""

from __future__ import annotations

import hashlib
import hmac
import http.cookiejar
import logging
import secrets
import threading
import time
from dataclasses import dataclass
from types import TracebackType
from typing import Any, Literal, overload

import requests
from pydantic import ValidationError
from requests.adapters import HTTPAdapter

from ._validation import (
    DEFAULT_MAX_RESPONSE_BYTES,
    DEFAULT_TIMEOUT,
    DEFAULT_TOTAL_TIMEOUT,
    OFFICIAL_ECOFLOW_HOSTS,
    REGION_BASE_URLS,
    RETRYABLE_STATUS_CODES,
    EcoFlowClientConfig,
    extract_quota_data,
    parse_json_object,
    parse_retry_after,
    sanitize_log_text,
    sanitize_params,
    validate_base_url,
    validate_non_empty,
    validate_path,
    validate_sn,
)
from .models import DeviceQuota

log = logging.getLogger(__name__)

_HTTP_REDIRECT_MIN = 300
_HTTP_REDIRECT_MAX = 400
_CHUNK_SIZE = 8192
_ERROR_PREVIEW_BYTES = 512

__all__ = [
    "DEFAULT_MAX_RESPONSE_BYTES",
    "DEFAULT_TIMEOUT",
    "DEFAULT_TOTAL_TIMEOUT",
    "EcoFlowClient",
    "EcoFlowClientConfig",
    "OFFICIAL_ECOFLOW_HOSTS",
    "REGION_BASE_URLS",
    "RETRYABLE_STATUS_CODES",
]


class _BlockAllCookies(http.cookiejar.DefaultCookiePolicy):
    """Política que desactiva cookies para mantener sesiones HTTP sin estado."""

    def return_ok(self, cookie: Any, request: Any) -> bool:
        return False

    def set_ok(self, cookie: Any, request: Any) -> bool:
        return False


@dataclass(frozen=True)
class _AttemptOutcome:
    status: Literal["ok", "retry", "fail"]
    payload: dict[str, Any] | None = None
    retry_after: str | None = None


class EcoFlowClient:
    """Cliente thread-safe y endurecido para consultar la API pública de EcoFlow."""

    def __init__(self, api_key: str, api_secret: str, base_url: str = "https://api.ecoflow.com") -> None:
        self._configure(api_key, api_secret, EcoFlowClientConfig(base_url=base_url))

    @classmethod
    def from_config(cls, api_key: str, api_secret: str, config: EcoFlowClientConfig) -> EcoFlowClient:
        """Instancia el cliente con configuración explícita de red, timeouts y seguridad."""
        instance = cls.__new__(cls)
        instance._configure(api_key, api_secret, config)
        return instance

    def _configure(self, api_key: str, api_secret: str, config: EcoFlowClientConfig) -> None:
        self.api_key = validate_non_empty(api_key, "api_key")
        self._api_secret = validate_non_empty(api_secret, "api_secret")
        self._config = config
        self.base_url = validate_base_url(
            config.base_url,
            config.allowed_hosts,
            config.allow_insecure_http,
        )
        self._local = threading.local()
        self._sessions: list[requests.Session] = []
        self._sessions_lock = threading.Lock()

    @property
    def api_secret(self) -> str:
        """Devuelve el secreto configurado (encapsulado como solo lectura)."""
        return self._api_secret

    def __repr__(self) -> str:
        return f"EcoFlowClient(base_url={self.base_url!r})"

    def __enter__(self) -> EcoFlowClient:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        """Cierra todas las sesiones HTTP creadas por los hilos del cliente."""
        with self._sessions_lock:
            sessions = list(self._sessions)
            self._sessions.clear()
        for session in sessions:
            session.close()
        self._local = threading.local()

    def _get_session(self) -> requests.Session:
        session: requests.Session | None = getattr(self._local, "session", None)
        if session is not None:
            return session
        session = requests.Session()
        session.trust_env = self._config.trust_env
        session.cookies.set_policy(_BlockAllCookies())
        adapter = HTTPAdapter(pool_connections=10, pool_maxsize=10)
        session.mount("https://", adapter)
        session.mount("http://", adapter)
        self._local.session = session
        with self._sessions_lock:
            self._sessions.append(session)
        return session

    def _generate_nonce(self) -> str:
        return str(secrets.randbelow(900_000) + 100_000)

    def _timestamp_ms(self) -> str:
        return str(int(time.time() * 1000))

    def _sleep(self, seconds: float) -> None:
        time.sleep(seconds)

    def _hmac_sha256(self, data: str) -> str:
        return hmac.new(self._api_secret.encode("utf-8"), data.encode("utf-8"), hashlib.sha256).hexdigest()

    def _get_qstring(self, params: dict[str, Any] | None) -> str:
        clean_params = sanitize_params(params)
        if not clean_params:
            return ""
        return "&".join(f"{key}={clean_params[key]}" for key in sorted(clean_params.keys()))

    def _build_signed_headers(self, clean_params: dict[str, str]) -> dict[str, str]:
        headers = {
            "accessKey": self.api_key,
            "nonce": self._generate_nonce(),
            "timestamp": self._timestamp_ms(),
        }
        param_str = self._get_qstring(clean_params)
        header_str = self._get_qstring(headers)
        sign_str = f"{param_str}&{header_str}" if param_str else header_str
        headers["sign"] = self._hmac_sha256(sign_str)
        return headers

    def _compute_backoff(self, attempt: int, retry_after: str | None) -> float:
        explicit = parse_retry_after(retry_after, self._config.total_timeout)
        if explicit is not None:
            return explicit
        jitter = secrets.randbelow(100) / 1000.0
        return float(self._config.backoff_factor * (2**attempt) + jitter)

    def _read_bounded_bytes(self, response: requests.Response, deadline: float) -> bytes | None:
        buffer = bytearray()
        for chunk in response.iter_content(chunk_size=_CHUNK_SIZE):
            if time.monotonic() > deadline:
                log.error("Tiempo máximo total de lectura excedido (slow-drip timeout).")
                return None
            if not chunk:
                continue
            buffer.extend(chunk)
            if len(buffer) > self._config.max_response_bytes:
                log.error(
                    "Respuesta HTTP excede el límite máximo permitido de %s bytes.",
                    self._config.max_response_bytes,
                )
                return None
        return bytes(buffer)

    def _read_error_preview(self, response: requests.Response) -> str:
        chunks = bytearray()
        for chunk in response.iter_content(chunk_size=_ERROR_PREVIEW_BYTES):
            if not chunk:
                continue
            remaining = _ERROR_PREVIEW_BYTES - len(chunks)
            chunks.extend(chunk[:remaining])
            if len(chunks) >= _ERROR_PREVIEW_BYTES:
                break
        return sanitize_log_text(chunks.decode("utf-8", errors="replace"))

    def _read_success_outcome(self, response: requests.Response, deadline: float) -> _AttemptOutcome:
        raw_bytes = self._read_bounded_bytes(response, deadline)
        if raw_bytes is None:
            return _AttemptOutcome("fail")
        payload = parse_json_object(raw_bytes)
        return _AttemptOutcome("ok" if payload is not None else "fail", payload=payload)

    def _process_response(self, response: requests.Response, deadline: float) -> _AttemptOutcome:
        status_code = response.status_code
        if _HTTP_REDIRECT_MIN <= status_code < _HTTP_REDIRECT_MAX:
            log.error("Redirección HTTP bloqueada (status=%s) para proteger cabeceras firmadas.", status_code)
            return _AttemptOutcome("fail")
        if status_code in RETRYABLE_STATUS_CODES:
            log.warning("Respuesta transitoria HTTP %s desde EcoFlow; reintentando si hay margen.", status_code)
            return _AttemptOutcome("retry", retry_after=response.headers.get("Retry-After"))
        if status_code >= _HTTP_REDIRECT_MAX:
            preview = self._read_error_preview(response)
            log.error("Error HTTP %s desde la API de EcoFlow: %s", status_code, preview)
            return _AttemptOutcome("fail")
        return self._read_success_outcome(response, deadline)

    def _log_request_exception(self, exc: requests.exceptions.RequestException) -> None:
        log.error("Error en la petición a la API: %s", sanitize_log_text(str(exc)))

    def _execute_attempt(self, url: str, clean_params: dict[str, str], deadline: float) -> _AttemptOutcome:
        headers = self._build_signed_headers(clean_params)
        session = self._get_session()
        try:
            with session.get(
                url,
                headers=headers,
                params=clean_params,
                timeout=self._config.timeout,
                allow_redirects=False,
                stream=True,
            ) as response:
                return self._process_response(response, deadline)
        except requests.exceptions.RequestException as exc:
            self._log_request_exception(exc)
            return _AttemptOutcome("retry")

    def request(self, path: str, params: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """Ejecuta una petición GET firmada con HMAC-SHA256 y reintentos en capa de aplicación."""
        clean_path = validate_path(path)
        clean_params = sanitize_params(params)
        url = f"{self.base_url}{clean_path}"
        deadline = time.monotonic() + self._config.total_timeout

        for attempt in range(self._config.max_retries + 1):
            outcome = self._execute_attempt(url, clean_params, deadline)
            if outcome.status != "retry":
                return outcome.payload
            if attempt >= self._config.max_retries or time.monotonic() >= deadline:
                return None
            remaining = max(0.0, deadline - time.monotonic())
            wait_seconds = min(self._compute_backoff(attempt, outcome.retry_after), remaining)
            self._sleep(wait_seconds)
        return None  # pragma: no cover

    @overload
    def get_device_quota(self, sn: str, as_model: Literal[True] = True) -> DeviceQuota | None: ...

    @overload
    def get_device_quota(self, sn: str, as_model: Literal[False]) -> dict[str, Any] | None: ...

    def get_device_quota(self, sn: str, as_model: bool = True) -> DeviceQuota | dict[str, Any] | None:
        """Consulta la cuota completa del dispositivo como modelo DeviceQuota o dict crudo."""
        clean_sn = validate_sn(sn)
        response = self.request("/iot-open/sign/device/quota/all", {"sn": clean_sn})
        data = extract_quota_data(response)
        if data is None:
            return None
        if not as_model:
            return response
        try:
            return DeviceQuota.from_ecoflow_json(data)
        except (ValidationError, TypeError) as exc:
            log.error("Error parseando datos con Pydantic: %s", sanitize_log_text(str(exc)))
            return None
