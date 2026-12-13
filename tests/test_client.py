# SPDX-License-Identifier: GPL-2.0-only
"""Pruebas reales sobre cable HTTP local, firma HMAC-SHA256, resiliencia, seguridad y concurrencia."""

from __future__ import annotations

import hashlib
import hmac
import http.server
import json
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from ecoflow_reader.client import (
    OFFICIAL_ECOFLOW_HOSTS,
    EcoFlowClient,
    EcoFlowClientConfig,
)
from ecoflow_reader.models import DeviceQuota
from tests.conftest import LocalHTTPServer

FAKE_API_KEY = "fake-api-key-0001"
FAKE_API_SECRET = "fake-api-secret-0001"


def _make_local_client(
    base_url: str,
    *,
    max_retries: int = 0,
    timeout: tuple[float, float] = (1.0, 2.0),
    total_timeout: float = 5.0,
    max_response_bytes: int = 2 * 1024 * 1024,
    trust_env: bool = True,
) -> EcoFlowClient:
    config = EcoFlowClientConfig(
        base_url=base_url,
        timeout=timeout,
        total_timeout=total_timeout,
        max_retries=max_retries,
        backoff_factor=0.01,
        max_response_bytes=max_response_bytes,
        allowed_hosts={"127.0.0.1"},
        allow_insecure_http=True,
        trust_env=trust_env,
    )
    return EcoFlowClient.from_config(FAKE_API_KEY, FAKE_API_SECRET, config)


def _send_json(handler: http.server.BaseHTTPRequestHandler, status: int, payload: Any) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _verify_wire_hmac(path: str, headers: dict[str, str], secret: str) -> bool:
    parsed = urlparse(path)
    query_pairs = {k: v[0] for k, v in parse_qs(parsed.query, keep_blank_values=True).items()}
    param_str = "&".join(f"{k}={query_pairs[k]}" for k in sorted(query_pairs))
    signed_headers = {
        "accessKey": headers["accesskey"],
        "nonce": headers["nonce"],
        "timestamp": headers["timestamp"],
    }
    header_str = "&".join(f"{k}={signed_headers[k]}" for k in sorted(signed_headers))
    canonical = f"{param_str}&{header_str}" if param_str else header_str
    expected = hmac.new(secret.encode("utf-8"), canonical.encode("utf-8"), hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, headers["sign"])


def test_deterministic_hmac_signature_on_real_wire(
    local_http_server: LocalHTTPServer,
    mock_ecoflow_response: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Valida vector criptográfico HMAC-SHA256, URL, params y headers reales en el cable."""
    local_http_server.set_handler(lambda h: _send_json(h, 200, mock_ecoflow_response))
    expected_canonical = f"sn=SN12345&accessKey={FAKE_API_KEY}&nonce=654321&timestamp=1700000000000"
    expected_sign = hmac.new(
        FAKE_API_SECRET.encode("utf-8"),
        expected_canonical.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    with _make_local_client(local_http_server.base_url + "/") as client:
        monkeypatch.setattr(client, "_generate_nonce", lambda: "654321")
        monkeypatch.setattr(client, "_timestamp_ms", lambda: "1700000000000")
        quota = client.get_device_quota(sn="SN12345", as_model=True)

    assert isinstance(quota, DeviceQuota)
    assert quota.battery.level == 98
    assert len(local_http_server.requests) == 1
    req = local_http_server.requests[0]
    assert req.path == "/iot-open/sign/device/quota/all?sn=SN12345"
    assert req.headers["accesskey"] == FAKE_API_KEY
    assert req.headers["nonce"] == "654321"
    assert req.headers["timestamp"] == "1700000000000"
    assert req.headers["sign"] == expected_sign


def test_get_device_quota_raw_returns_full_envelope(
    local_http_server: LocalHTTPServer,
    mock_ecoflow_response: dict[str, Any],
) -> None:
    """Valida que as_model=False retorna el sobre completo {code, message, data}."""
    local_http_server.set_handler(lambda h: _send_json(h, 200, mock_ecoflow_response))
    with _make_local_client(local_http_server.base_url) as client:
        raw = client.get_device_quota(sn="SN12345", as_model=False)

    assert isinstance(raw, dict)
    assert raw["code"] == "0"
    assert raw["message"] == "Success"
    assert raw["data"]["pd.soc"] == 98


def test_qstring_sorts_multiple_params_filters_none_and_rejects_delimiters(
    local_http_server: LocalHTTPServer,
) -> None:
    """Filtra valores None de la firma y del cable, y rechaza delimitadores peligrosos."""
    local_http_server.set_handler(lambda h: _send_json(h, 200, {"code": "0", "data": {"ok": 1}}))
    with _make_local_client(local_http_server.base_url) as client:
        assert client._get_qstring({"z": 2, "a": 1, "ignored": None}) == "a=1&z=2"
        assert client._get_qstring(None) == ""
        result = client.request("/iot-open/test", {"b": "2", "a": "1", "empty": None})

    assert result == {"code": "0", "data": {"ok": 1}}
    req = local_http_server.requests[0]
    assert "empty" not in req.path
    assert _verify_wire_hmac(req.path, req.headers, FAKE_API_SECRET)

    with _make_local_client(local_http_server.base_url) as client:
        for bad_params in ({"a&b": "1"}, {"sn": "1=2"}, {"sn": "bad\r\n"}):
            with pytest.raises(ValueError):
                client.request("/iot-open/test", bad_params)


def test_url_credentials_path_sn_and_config_validation() -> None:
    """Rechaza SSRF/HTTP plano por defecto, credenciales vacías, paths/sn inválidos y repr seguro."""
    client = EcoFlowClient(FAKE_API_KEY, FAKE_API_SECRET, "https://api-e.ecoflow.com/")
    assert client.base_url == "https://api-e.ecoflow.com"
    assert client.api_secret == FAKE_API_SECRET
    assert FAKE_API_SECRET not in repr(client)
    assert 100_000 <= int(client._generate_nonce()) <= 999_999
    client.close()

    with pytest.raises(ValueError):
        EcoFlowClient("   ", FAKE_API_SECRET)
    with pytest.raises(ValueError):
        EcoFlowClient(FAKE_API_KEY, "")
    with pytest.raises(ValueError):
        EcoFlowClient(FAKE_API_KEY, FAKE_API_SECRET, "http://api.ecoflow.com")
    with pytest.raises(ValueError):
        EcoFlowClient(FAKE_API_KEY, FAKE_API_SECRET, "https://169.254.169.254")
    with pytest.raises(ValueError):
        EcoFlowClient(FAKE_API_KEY, FAKE_API_SECRET, "https://user:pass@api.ecoflow.com")
    with pytest.raises(ValueError):
        EcoFlowClient(FAKE_API_KEY, FAKE_API_SECRET, "https:///no-host")

    # allowed_hosts=None permite gateways corporativos HTTPS manteniendo allow_redirects=False
    gw_cfg = EcoFlowClientConfig(base_url="https://gateway.corp.example", allowed_hosts=None)
    gw_client = EcoFlowClient.from_config(FAKE_API_KEY, FAKE_API_SECRET, gw_cfg)
    assert gw_client.base_url == "https://gateway.corp.example"
    gw_client.close()

    # Validación de path y sn
    with EcoFlowClient(FAKE_API_KEY, FAKE_API_SECRET) as default_client:
        for bad_path in ("relative", "//evil.test/x", "/ok://bad", "/bad\r\n"):
            with pytest.raises(ValueError):
                default_client.request(bad_path)
        for bad_sn in ("", "   ", "SN&evil=1", "A" * 65):
            with pytest.raises(ValueError):
                default_client.get_device_quota(bad_sn)

    # Validación de EcoFlowClientConfig
    with pytest.raises(ValueError):
        EcoFlowClientConfig(timeout=(0.0, 1.0))
    with pytest.raises(ValueError):
        EcoFlowClientConfig(total_timeout=0.0)
    with pytest.raises(ValueError):
        EcoFlowClientConfig(backoff_factor=-0.1)
    with pytest.raises(ValueError):
        EcoFlowClientConfig(max_retries=-1)
    with pytest.raises(ValueError):
        EcoFlowClientConfig(max_response_bytes=0)
    assert "api.ecoflow.com" in OFFICIAL_ECOFLOW_HOSTS


def test_blocks_http_redirects_without_leaking_signed_headers(
    local_http_server: LocalHTTPServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Un 302 nunca se sigue y no envía accessKey ni sign al destino de la redirección."""

    def _redirect_handler(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(302)
        handler.send_header("Location", f"{local_http_server.base_url}/stolen")
        handler.end_headers()

    local_http_server.set_handler(_redirect_handler)
    with (
        caplog.at_level(logging.ERROR, logger="ecoflow_reader"),
        _make_local_client(local_http_server.base_url) as client,
    ):
        result = client.get_device_quota(sn="SN12345")

    assert result is None
    assert len(local_http_server.requests) == 1
    assert all("/stolen" not in req.path for req in local_http_server.requests)
    assert any("Redirección HTTP bloqueada" in rec.message for rec in caplog.records)


def test_http_errors_sanitize_log_injection_truncate_and_never_leak_secrets(
    local_http_server: LocalHTTPServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """HTTP 500 con CRLF/ANSI y cuerpo masivo se trunca, sanea y no filtra secretos ni SN."""
    malicious_body = ("ERR\r\nFAKE_LOG\x1b[31m " + ("X" * 400)).encode("utf-8")

    def _error_handler(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(500)
        handler.send_header("Content-Type", "text/plain")
        handler.send_header("Content-Length", str(len(malicious_body)))
        handler.end_headers()
        handler.wfile.write(malicious_body)

    local_http_server.set_handler(_error_handler)
    with (
        caplog.at_level(logging.ERROR, logger="ecoflow_reader"),
        _make_local_client(local_http_server.base_url) as client,
    ):
        result = client.get_device_quota(sn="SN_SECRET_999")

    assert result is None
    full_log = "\n".join(rec.message for rec in caplog.records)
    assert "HTTP 500" in full_log
    assert "..." in full_log
    assert "\r" not in full_log
    assert "\x1b" not in full_log
    assert "SN_SECRET_999" not in full_log
    assert FAKE_API_SECRET not in full_log
    assert local_http_server.requests[0].headers["sign"] not in full_log


@pytest.mark.parametrize(
    ("body", "expected_log"),
    [
        (b"<html>WAF block</html>", "Respuesta JSON inválida"),
        (b"[1, 2, 3]", "Se esperaba un objeto JSON"),
        (b'"just-a-string"', "Se esperaba un objeto JSON"),
        (b"null", "Se esperaba un objeto JSON"),
        (b'{"code": "8521", "message": "signature error\\r\\ninjected"}', "8521"),
        (b'{"code": "0", "data": {}}', "no contiene un objeto 'data'"),
        (b'{"code": "0", "data": null}', "no contiene un objeto 'data'"),
        (b'{"code": "0", "data": {"pd.soc": "corrupt-int"}}', "Error parseando datos con Pydantic"),
    ],
)
def test_handles_malformed_payloads_api_errors_and_real_pydantic_failures(
    local_http_server: LocalHTTPServer,
    caplog: pytest.LogCaptureFixture,
    body: bytes,
    expected_log: str,
) -> None:
    """Valida respuestas corruptas y errores lógicos EcoFlow sin mockear from_ecoflow_json."""

    def _raw_handler(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(body)))
        handler.end_headers()
        handler.wfile.write(body)

    local_http_server.set_handler(_raw_handler)
    with (
        caplog.at_level(logging.ERROR, logger="ecoflow_reader"),
        _make_local_client(local_http_server.base_url) as client,
    ):
        result = client.get_device_quota(sn="SN12345")

    assert result is None
    assert any(expected_log in rec.message for rec in caplog.records)


def test_app_layer_retries_resign_hmac_on_every_attempt(
    local_http_server: LocalHTTPServer,
    mock_ecoflow_response: dict[str, Any],
) -> None:
    """Ante 503 y 429 con Retry-After, cada reintento genera nueva firma HMAC válida."""
    attempts = 0

    def _flaky_handler(handler: http.server.BaseHTTPRequestHandler) -> None:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            handler.send_response(503)
            handler.send_header("Retry-After", "not-a-number")
            handler.end_headers()
        elif attempts == 2:
            handler.send_response(429)
            handler.send_header("Retry-After", "0")
            handler.end_headers()
        else:
            _send_json(handler, 200, mock_ecoflow_response)

    local_http_server.set_handler(_flaky_handler)
    with _make_local_client(local_http_server.base_url, max_retries=2) as client:
        quota = client.get_device_quota(sn="SN12345")

    assert isinstance(quota, DeviceQuota)
    assert len(local_http_server.requests) == 3
    nonces = [req.headers["nonce"] for req in local_http_server.requests]
    signs = [req.headers["sign"] for req in local_http_server.requests]
    assert len(set(signs)) == 3
    assert len(set(nonces)) >= 2
    for req in local_http_server.requests:
        assert _verify_wire_hmac(req.path, req.headers, FAKE_API_SECRET)


def test_retry_exhaustion_and_negative_retry_after(local_http_server: LocalHTTPServer) -> None:
    """Cuando se agotan los reintentos en 503 retorna None limpiamente."""

    def _always_503(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(503)
        handler.send_header("Retry-After", "-5")
        handler.end_headers()

    local_http_server.set_handler(_always_503)
    with _make_local_client(local_http_server.base_url, max_retries=1) as client:
        assert client.get_device_quota(sn="SN12345") is None
    assert len(local_http_server.requests) == 2


def test_enforces_max_response_bytes_limit(
    local_http_server: LocalHTTPServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Rechaza respuestas sobredimensionadas durante el streaming (protección anti-OOM)."""
    oversized = b'{"code": "0", "data": {"pad": "' + (b"A" * 2048) + b'"}}'

    def _big_handler(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", str(len(oversized)))
        handler.end_headers()
        handler.wfile.write(oversized)

    local_http_server.set_handler(_big_handler)
    with (
        caplog.at_level(logging.ERROR, logger="ecoflow_reader"),
        _make_local_client(local_http_server.base_url, max_response_bytes=512) as client,
    ):
        result = client.request("/iot-open/big")

    assert result is None
    assert any("excede el límite máximo" in rec.message for rec in caplog.records)


def test_enforces_slow_drip_total_deadline_and_mid_body_disconnect(
    local_http_server: LocalHTTPServer,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Aborta respuestas slow-drip por deadline total y maneja cortes abruptos de socket."""

    def _slow_drip(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Transfer-Encoding", "chunked")
        handler.end_headers()
        for _ in range(10):
            try:
                handler.wfile.write(b"1\r\n \r\n")
                handler.wfile.flush()
            except OSError:
                break
            time.sleep(0.05)

    local_http_server.set_handler(_slow_drip)
    with (
        caplog.at_level(logging.ERROR, logger="ecoflow_reader"),
        _make_local_client(local_http_server.base_url, timeout=(1.0, 1.0), total_timeout=0.12) as client,
    ):
        assert client.request("/iot-open/slow") is None
    assert any("slow-drip" in rec.message for rec in caplog.records)

    def _drop_mid_body(handler: http.server.BaseHTTPRequestHandler) -> None:
        handler.send_response(200)
        handler.send_header("Content-Type", "application/json")
        handler.send_header("Content-Length", "500")
        handler.end_headers()
        handler.wfile.write(b'{"partial":')
        handler.wfile.flush()

    local_http_server.set_handler(_drop_mid_body)
    with _make_local_client(local_http_server.base_url, max_retries=0) as client:
        assert client.request("/iot-open/drop") is None


def test_thread_safe_concurrent_requests_and_trust_env_option(
    local_http_server: LocalHTTPServer,
    mock_ecoflow_response: dict[str, Any],
) -> None:
    """Ejecuta peticiones concurrentes en ThreadPoolExecutor validando todas las firmas."""
    local_http_server.set_handler(lambda h: _send_json(h, 200, mock_ecoflow_response))
    with _make_local_client(local_http_server.base_url, trust_env=False) as client:
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda idx: client.get_device_quota(f"SN_{idx}"), range(8)))

        assert all(isinstance(item, DeviceQuota) and item.battery.level == 98 for item in results)
        assert client._get_session().trust_env is False

    assert len(local_http_server.requests) == 8
    for req in local_http_server.requests:
        assert _verify_wire_hmac(req.path, req.headers, FAKE_API_SECRET)
