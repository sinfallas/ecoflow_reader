# SPDX-License-Identifier: GPL-2.0-only
"""Pruebas unitarias offline del laboratorio contra un servidor HTTP local (127.0.0.1)."""

from __future__ import annotations

import hashlib
import hmac
import http.server
import json
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from lab.checks_live import KNOWN_MODEL_ALIASES, LiveRunOptions
from lab.config import LabTarget, build_lab_target, is_real_credential
from lab.reporting import (
    RESULT_FAIL,
    RESULT_OK,
    CheckResult,
    LabReport,
    is_sensitive_key,
    mask_sn,
    redact_secrets,
    render_console_summary,
    write_report_files,
)
from lab.run_lab import execute_lab_suite, run_lab_cli

TEST_API_KEY = "fake-lab-access-key-0001"
TEST_API_SECRET = "fake-lab-secret-key-0001"
TEST_DEVICE_SN = "R331ZAB987654321"


def _full_sample_data() -> dict[str, Any]:
    return {
        "pd.soc": 84.4,
        "bms_bmsStatus.targetSoc": 90.0,
        "bms_bmsStatus.cycles": 12,
        "bms_bmsInfo.soh": 99,
        "bms_bmsStatus.temp": 26,
        "bms_bmsStatus.remainCap": 42000,
        "bms_bmsStatus.fullCap": 50000,
        "bms_bmsStatus.vol": 51200,
        "pd.wattsInSum": 150,
        "mppt.inWatts": 50,
        "inv.inputWatts": 100,
        "bms_emsStatus.chgRemainTime": 45,
        "inv.acInVol": 120500,
        "inv.acInFreq": 60,
        "pd.wattsOutSum": 95,
        "pd.remainTime": -180,
        "inv.cfgAcEnabled": 1,
        "pd.dcOutState": 1,
        "inv.outputWatts": 60,
        "mppt.carOutWatts": 10,
        "pd.typec1Watts": 8,
        "pd.typec2Watts": 6,
        "pd.usb1Watts": 5,
        "pd.usb2Watts": 4,
        "pd.qcUsb1Watts": 2,
        "pd.wifiRssi": -48,
        "bms_kitInfo.watts": 0,
        "inv.fanState": 1,
    }


def _verify_signature(path: str, headers: dict[str, str], secret: str) -> bool:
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


def _send_json(handler: http.server.BaseHTTPRequestHandler, status: int, payload: Any) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _route_local_ecoflow_request(handler: http.server.BaseHTTPRequestHandler) -> None:
    headers = {k.lower(): v for k, v in handler.headers.items()}
    if not _verify_signature(handler.path, headers, TEST_API_SECRET):
        _send_json(handler, 200, {"code": "8524", "message": "signature error"})
        return
    parsed = urlparse(handler.path)
    if parsed.path == "/iot-open/sign/device/list":
        _send_json(
            handler,
            200,
            {
                "code": "0",
                "message": "Success",
                "data": [{"sn": TEST_DEVICE_SN, "productName": "DELTA 2", "online": 1}],
            },
        )
        return
    if parsed.path == "/iot-open/sign/device/quota/all":
        sn = parse_qs(parsed.query).get("sn", [""])[0]
        if sn != TEST_DEVICE_SN:
            _send_json(handler, 200, {"code": "8521", "message": "device not found"})
            return
        _send_json(handler, 200, {"code": "0", "message": "Success", "data": _full_sample_data()})
        return
    _send_json(handler, 404, {"code": "404", "message": "not found"})


@pytest.fixture
def fake_ecoflow_server() -> Iterator[str]:
    """Levanta un emulador EcoFlow HTTP en 127.0.0.1 compatible con --network none."""

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            _route_local_ecoflow_request(self)

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    port = server.server_port
    try:
        yield f"http://127.0.0.1:{port}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_credential_validation_and_redaction() -> None:
    """Valida rechazo de placeholders, enmascarado de SN y redacción de secretos."""
    assert not is_real_credential(None)
    assert not is_real_credential("")
    assert not is_real_credential("XXXXXXXXXXXXXXXXXXX")
    assert not is_real_credential("placeholder-ecoflow-access-key")
    assert is_real_credential("live-key-01")

    assert mask_sn("1234") == "****"
    assert mask_sn("123456") == "****56"
    assert mask_sn(TEST_DEVICE_SN) == "R331********4321"
    assert is_sensitive_key("pd.wifiRssi")
    assert not is_sensitive_key("pd.soc")
    assert redact_secrets(f"key={TEST_API_KEY}", (TEST_API_KEY,)) == "key=[REDACTED]"


def test_build_lab_target_precedence_and_error_handling(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifica prioridad lab/.env > .env raíz, validación de región y repr seguro."""
    for key in ("ECOFLOW_API_KEY", "ECOFLOW_API_SECRET", "ECOFLOW_DEVICE_SN", "ECOFLOW_REGION"):
        monkeypatch.delenv(key, raising=False)

    root_env = tmp_path / ".env"
    root_env.write_text(
        'ECOFLOW_API_KEY="live-key-01"\n'
        'ECOFLOW_API_SECRET="live-sec-01"\n'
        f'ECOFLOW_DEVICE_SN="{TEST_DEVICE_SN}"\n'
        'ECOFLOW_REGION="eu"\n',
        encoding="utf-8",
    )
    target = build_lab_target(env_file=None, region_override=None, repo_root=tmp_path)
    assert target.region == "eu"
    assert target.base_url == "https://api-e.ecoflow.com"
    assert "live-key-01" not in repr(target)
    assert "live-sec-01" not in repr(target)
    assert TEST_DEVICE_SN not in repr(target)

    with pytest.raises(ValueError, match="Región no soportada"):
        build_lab_target(env_file=None, region_override="mars", repo_root=tmp_path)

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    assert run_lab_cli(["--no-report"], repo_root=empty_dir) == 1


def test_full_lab_suite_e2e_against_local_http_emulator(fake_ecoflow_server: str, tmp_path: Path) -> None:
    """Ejecuta toda la batería core + live + negative + cli sobre HTTP local y verifica 0 fugas."""
    target = LabTarget(
        _api_key=TEST_API_KEY,
        _api_secret=TEST_API_SECRET,
        _sn=TEST_DEVICE_SN,
        region="global",
        base_url=fake_ecoflow_server,
        allow_insecure_http=True,
        allowed_hosts=frozenset({"127.0.0.1"}),
    )
    report = execute_lab_suite(
        target,
        live_options=LiveRunOptions(probe_all_regions=False, skip_negative=False),
        include_cli=True,
    )
    assert report.verdict == "GO"
    assert report.failed_count == 0
    assert report.passed_count == 19

    schema_check = next(item for item in report.results if item.check_id == "LIVE-05")
    assert schema_check.details["matched_count"] == len(KNOWN_MODEL_ALIASES)
    assert "pd.wifiRssi" not in schema_check.details["unmapped_sample_keys"]

    console_text = render_console_summary(report)
    assert "VEREDICTO PRE-PUBLICACIÓN: GO" in console_text

    json_path, md_path = write_report_files(report, tmp_path / "reports", target.secrets_to_redact)
    json_content = json_path.read_text(encoding="utf-8")
    md_content = md_path.read_text(encoding="utf-8")
    for secret in target.secrets_to_redact:
        assert secret not in json_content
        assert secret not in md_content
        assert secret not in console_text


def test_report_verdict_no_go_when_any_check_fails() -> None:
    """Garantiza que cualquier FAIL produce veredicto NO_GO."""
    report = LabReport(
        generated_at="2026-12-13T16:00:00Z",
        package_version="0.2.0",
        region="global",
        base_url="https://api.ecoflow.com",
        masked_sn="R331********4321",
        results=(
            CheckResult("CORE-01", "core", "ok", RESULT_OK, 1.0, "ok"),
            CheckResult("LIVE-01", "live", "fail", RESULT_FAIL, 2.0, "boom"),
        ),
    )
    assert report.verdict == "NO_GO"
    assert report.failed_count == 1
