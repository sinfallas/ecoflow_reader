# SPDX-License-Identifier: GPL-2.0-only
"""Pruebas reales del CLI: E2E sobre HTTP local, subproceso real, aislamiento .env y bordes."""

from __future__ import annotations

import http.server
import json
import logging
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from ecoflow_reader import __version__
from ecoflow_reader.cli import _load_cli_env, main, run_cli
from ecoflow_reader.client import REGION_BASE_URLS, EcoFlowClient, EcoFlowClientConfig
from tests.conftest import LocalHTTPServer

FAKE_API_KEY = "fake-cli-key-0001"
FAKE_API_SECRET = "fake-cli-secret-0001"
FAKE_SN = "R331ZAB123456"


def _send_json(handler: http.server.BaseHTTPRequestHandler, status: int, payload: Any) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _wire_factory(local_url: str, captured_urls: list[str] | None = None) -> Any:
    def _factory(api_key: str, api_secret: str, base_url: str) -> EcoFlowClient:
        if captured_urls is not None:
            captured_urls.append(base_url)
        cfg = EcoFlowClientConfig(
            base_url=local_url,
            max_retries=0,
            allowed_hosts={"127.0.0.1"},
            allow_insecure_http=True,
        )
        return EcoFlowClient.from_config(api_key, api_secret, cfg)

    return _factory


def _set_valid_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ECOFLOW_API_KEY", FAKE_API_KEY)
    monkeypatch.setenv("ECOFLOW_API_SECRET", FAKE_API_SECRET)
    monkeypatch.setenv("ECOFLOW_DEVICE_SN", FAKE_SN)


def test_cli_missing_and_blank_credentials_return_exit_1(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Credenciales faltantes o vacías abortan con código 1 y mensaje en log."""
    monkeypatch.chdir(tmp_path)
    with caplog.at_level(logging.ERROR, logger="ecoflow_reader.cli"):
        assert run_cli([]) == 1
    assert any("Faltan credenciales válidas" in rec.message for rec in caplog.records)

    monkeypatch.setenv("ECOFLOW_API_KEY", "   ")
    monkeypatch.setenv("ECOFLOW_API_SECRET", FAKE_API_SECRET)
    monkeypatch.setenv("ECOFLOW_DEVICE_SN", FAKE_SN)
    assert run_cli([]) == 1


def test_cli_normal_output_e2e_over_local_http_server(
    local_http_server: LocalHTTPServer,
    mock_ecoflow_response: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Valida panel completo usando suma explícita de puertos DC/USB y descarga neta."""
    _set_valid_env(monkeypatch, tmp_path)
    local_http_server.set_handler(lambda h: _send_json(h, 200, mock_ecoflow_response))
    seen_regions: list[str] = []

    code = run_cli(["--region", "eu"], client_factory=_wire_factory(local_http_server.base_url, seen_regions))

    assert code == 0
    assert seen_regions == [REGION_BASE_URLS["eu"]]
    out = capsys.readouterr().out
    assert "=== ESTADO DEL EQUIPO ECOFLOW ===" in out
    assert "Batería: 98% (Salud: 98%)" in out
    assert "Capacidad: 19260 / 19600 mAh" in out
    assert "Temperatura: 34°C" in out
    assert "Total Entrando: 145 W" in out
    assert "AC Pared: 101 W (130.0V @ 60Hz)" in out
    assert "Solar/Coche: 44 W" in out
    assert "Enchufes AC [ENCENDIDO]: 101 W" in out
    assert "Puertos DC/USB [ENCENDIDO]: 54 W" in out
    assert "Tiempo estimado de batería restante: 180 min" in out
    assert "Tiempo estimado para carga completa" not in out


def test_cli_filters_sentinels_and_handles_edge_telemetry_states(
    local_http_server: LocalHTTPServer,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Cubre AC voltage=0, carga neta, temperatura negativa y filtrado de centinelas 5939/-5938."""
    _set_valid_env(monkeypatch, tmp_path)
    charging_payload = {
        "code": "0",
        "message": "Success",
        "data": {
            "pd.soc": 42,
            "bms_bmsInfo.soh": 99,
            "bms_bmsStatus.temp": -5,
            "pd.wattsInSum": 200,
            "inv.acInVol": 0,
            "bms_emsStatus.chgRemainTime": 90,
            "pd.wattsOutSum": 50,
            "inv.cfgAcEnabled": 0,
            "pd.dcOutState": 0,
            "pd.remainTime": -5938,
        },
    }
    local_http_server.set_handler(lambda h: _send_json(h, 200, charging_payload))
    assert run_cli([], client_factory=_wire_factory(local_http_server.base_url)) == 0
    out = capsys.readouterr().out
    assert "Temperatura: -5°C" in out
    assert "AC Pared: 0 W\n" in out
    assert "Enchufes AC [APAGADO]: 0 W" in out
    assert "Puertos DC/USB [APAGADO]: 0 W" in out
    assert "Tiempo estimado para carga completa: 90 min" in out
    assert "Tiempo estimado de batería restante" not in out

    sentinel_payload = {
        "code": "0",
        "message": "Success",
        "data": {
            "pd.soc": 100,
            "pd.wattsInSum": 120,
            "bms_emsStatus.chgRemainTime": 5939,
            "pd.wattsOutSum": 10,
            "pd.remainTime": -5938,
        },
    }
    local_http_server.set_handler(lambda h: _send_json(h, 200, sentinel_payload))
    assert run_cli([], client_factory=_wire_factory(local_http_server.base_url)) == 0
    out_sentinel = capsys.readouterr().out
    assert "5939" not in out_sentinel
    assert "5938" not in out_sentinel


def test_cli_raw_output_preserves_full_envelope_over_wire(
    local_http_server: LocalHTTPServer,
    mock_ecoflow_response: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verifica que --raw devuelve JSON parseable con el envelope completo {code, message, data}."""
    _set_valid_env(monkeypatch, tmp_path)
    local_http_server.set_handler(lambda h: _send_json(h, 200, mock_ecoflow_response))

    code = run_cli(["--raw"], client_factory=_wire_factory(local_http_server.base_url))

    assert code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["code"] == "0"
    assert parsed["message"] == "Success"
    assert parsed["data"]["pd.soc"] == 98


def test_cli_api_failures_return_exit_1_with_empty_stdout_in_both_modes(
    local_http_server: LocalHTTPServer,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Fallos en modo normal y --raw retornan exit 1, stdout vacío y log ERROR."""
    _set_valid_env(monkeypatch, tmp_path)
    local_http_server.set_handler(lambda h: _send_json(h, 500, {"error": "boom"}))

    with caplog.at_level(logging.ERROR, logger="ecoflow_reader.cli"):
        assert run_cli([], client_factory=_wire_factory(local_http_server.base_url)) == 1
        assert capsys.readouterr().out == ""
        assert run_cli(["--raw"], client_factory=_wire_factory(local_http_server.base_url)) == 1
        assert capsys.readouterr().out == ""

    assert len(caplog.records) >= 2


def test_cli_invalid_region_and_invalid_sn_return_exit_1(
    local_http_server: LocalHTTPServer,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Rechaza ECOFLOW_REGION desconocida o SN con caracteres no permitidos."""
    _set_valid_env(monkeypatch, tmp_path)
    monkeypatch.setenv("ECOFLOW_REGION", "mars")
    with caplog.at_level(logging.ERROR, logger="ecoflow_reader.cli"):
        assert run_cli([]) == 1
    assert any("Región no soportada" in rec.message for rec in caplog.records)

    monkeypatch.setenv("ECOFLOW_REGION", "us")
    monkeypatch.setenv("ECOFLOW_DEVICE_SN", "BAD&SN=1")
    with caplog.at_level(logging.ERROR, logger="ecoflow_reader.cli"):
        assert run_cli([], client_factory=_wire_factory(local_http_server.base_url)) == 1
    assert any("Parámetros inválidos" in rec.message for rec in caplog.records)


def test_selective_dotenv_ignores_hostile_vars_and_parent_directories(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """dotenv_values solo lee ECOFLOW_* del archivo objetivo sin subir ni mutar os.environ."""
    parent_env = tmp_path / ".env"
    parent_env.write_text(
        "ECOFLOW_API_KEY=fake-parent-key-0001\nECOFLOW_API_SECRET=fake-parent-secret-0001\nECOFLOW_DEVICE_SN=PARENT\n",
        encoding="utf-8",
    )
    child_dir = tmp_path / "subdir"
    child_dir.mkdir()
    monkeypatch.chdir(child_dir)
    assert _load_cli_env(None) == {}

    hostile_env = child_dir / ".env"
    hostile_env.write_text(
        "\n".join(
            [
                "ECOFLOW_API_KEY=fake-local-key-0001",
                "ECOFLOW_API_SECRET=fake-local-secret-0001",
                "ECOFLOW_DEVICE_SN=LOCAL123",
                "ECOFLOW_REGION=eu",
                "HTTPS_PROXY=http://127.0.0.1:9999",
                "REQUESTS_CA_BUNDLE=/tmp/evil-ca.pem",
                "UV_PUBLISH_TOKEN=placeholder-publish-token-0001",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    loaded = _load_cli_env(str(hostile_env))
    assert loaded == {
        "ECOFLOW_API_KEY": "fake-local-key-0001",
        "ECOFLOW_API_SECRET": "fake-local-secret-0001",
        "ECOFLOW_DEVICE_SN": "LOCAL123",
        "ECOFLOW_REGION": "eu",
    }
    assert "HTTPS_PROXY" not in os.environ
    assert "REQUESTS_CA_BUNDLE" not in os.environ
    assert "UV_PUBLISH_TOKEN" not in os.environ


def test_cli_main_exits_nonzero_on_failure(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """Invocar main() sin credenciales produce SystemExit(1)."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["ecoflow-cli"])
    with pytest.raises(SystemExit) as exc_info:
        main()
    assert exc_info.value.code == 1


def test_cli_subprocess_help_version_bad_flag_and_hostile_env_isolation(tmp_path: Path) -> None:
    """Verifica ejecución real por subproceso: --help, --version, flag inválido y .env hostil."""
    clean_env = {"PATH": os.environ.get("PATH", ""), "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}

    res_help = subprocess.run(
        [sys.executable, "-m", "ecoflow_reader.cli", "--help"],
        cwd=tmp_path,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_help.returncode == 0
    assert "--region" in res_help.stdout
    assert "--raw" in res_help.stdout

    res_ver = subprocess.run(
        [sys.executable, "-m", "ecoflow_reader.cli", "--version"],
        cwd=tmp_path,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_ver.returncode == 0
    assert __version__ in res_ver.stdout

    res_bad = subprocess.run(
        [sys.executable, "-m", "ecoflow_reader.cli", "--unknown-flag"],
        cwd=tmp_path,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_bad.returncode == 2

    (tmp_path / ".env").write_text("HTTPS_PROXY=http://127.0.0.1:9999\n", encoding="utf-8")
    res_missing = subprocess.run(
        [sys.executable, "-m", "ecoflow_reader.cli"],
        cwd=tmp_path,
        env=clean_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res_missing.returncode == 1
    assert res_missing.stdout == ""
    assert "Faltan credenciales válidas" in res_missing.stderr
