# SPDX-License-Identifier: GPL-2.0-only
"""Fixtures compartidas y servidor HTTP local real para pruebas sin sobre-mocking."""

from __future__ import annotations

import http.server
import threading
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from typing import Any

import pytest

_ENV_KEYS_TO_CLEAR = (
    "ECOFLOW_API_KEY",
    "ECOFLOW_API_SECRET",
    "ECOFLOW_DEVICE_SN",
    "ECOFLOW_REGION",
    "UV_PUBLISH_TOKEN",
)

HandlerFunc = Callable[[http.server.BaseHTTPRequestHandler], None]


@dataclass
class RecordedRequest:
    """Registro exacto de una petición recibida en el cable por el servidor local."""

    method: str
    path: str
    headers: dict[str, str]


@dataclass
class LocalHTTPServer:
    """Servidor HTTP local multi-hilo en 127.0.0.1 para pruebas de transporte reales."""

    base_url: str
    requests: list[RecordedRequest] = field(default_factory=list)
    _handler: HandlerFunc | None = None

    def set_handler(self, handler: HandlerFunc) -> None:
        self._handler = handler


@pytest.fixture(autouse=True)
def _isolate_unit_env(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """Aísla variables sensibles del entorno local durante pruebas unitarias."""
    if request.node.get_closest_marker("integration") is not None:
        return
    for key in _ENV_KEYS_TO_CLEAR:
        monkeypatch.delenv(key, raising=False)


@pytest.fixture
def local_http_server() -> Iterator[LocalHTTPServer]:
    """Levanta un ThreadingHTTPServer efímero en loopback (compatible con --network none)."""
    state = LocalHTTPServer(base_url="")

    class _Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            state.requests.append(
                RecordedRequest(
                    method="GET",
                    path=self.path,
                    headers={k.lower(): v for k, v in self.headers.items()},
                )
            )
            if state._handler is not None:
                state._handler(self)
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"code": "0", "data": {"pd.soc": 50}}')

        def log_message(self, format: str, *args: Any) -> None:
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    port = server.server_address[1]
    state.base_url = f"http://127.0.0.1:{port}"
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2.0)


@pytest.fixture
def mock_ecoflow_response() -> dict[str, Any]:
    """Respuesta completa y físicamente coherente con los 25 alias poblados en valores no-cero."""
    return {
        "code": "0",
        "message": "Success",
        "data": {
            "pd.soc": 98,
            "bms_bmsStatus.targetSoc": 97.73,
            "bms_bmsStatus.cycles": 183,
            "bms_bmsInfo.soh": 98,
            "bms_bmsStatus.temp": 34,
            "bms_bmsStatus.remainCap": 19260,
            "bms_bmsStatus.fullCap": 19600,
            "bms_bmsStatus.vol": 54022,
            "pd.wattsInSum": 145,
            "mppt.inWatts": 44,
            "inv.inputWatts": 101,
            "inv.acInVol": 130020,
            "inv.acInFreq": 60,
            "bms_emsStatus.chgRemainTime": 120,
            "pd.wattsOutSum": 160,
            "inv.outputWatts": 101,
            "mppt.carOutWatts": 12,
            "inv.cfgAcEnabled": 1,
            "pd.dcOutState": 1,
            "pd.typec1Watts": 15,
            "pd.typec2Watts": 10,
            "pd.usb1Watts": 5,
            "pd.usb2Watts": 4,
            "pd.qcUsb1Watts": 8,
            "pd.remainTime": -180,
        },
    }


@pytest.fixture
def mock_ecoflow_incomplete_response() -> dict[str, Any]:
    """Simula una respuesta donde el equipo omitió parte de la telemetría."""
    return {
        "code": "0",
        "message": "Success",
        "data": {
            "pd.soc": 50,
            "bms_bmsStatus.temp": 40,
        },
    }
