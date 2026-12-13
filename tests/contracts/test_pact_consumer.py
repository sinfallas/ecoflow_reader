# SPDX-License-Identifier: GPL-2.0-only
"""Contrato consumidor Pact V4 Zero-Infra para la API pública de EcoFlow."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def build_ecoflow_pact_contract() -> dict[str, Any]:
    """Genera un contrato Pact V4 determinista del endpoint de cuotas de EcoFlow."""
    return {
        "consumer": {"name": "ecoflow-reader"},
        "provider": {"name": "ecoflow-open-api"},
        "interactions": [
            {
                "description": "consulta firmada HMAC-SHA256 de cuotas del dispositivo",
                "request": {
                    "method": "GET",
                    "path": "/iot-open/sign/device/quota/all",
                    "query": {"sn": ["R331ZAB123456"]},
                    "headers": {
                        "accessKey": "fake-access-key-0001",
                        "nonce": "123456",
                        "timestamp": "1700000000000",
                        "sign": "fake-hmac-sha256-digest-0001",
                    },
                },
                "response": {
                    "status": 200,
                    "headers": {"Content-Type": "application/json"},
                    "body": {
                        "code": "0",
                        "message": "Success",
                        "data": {"pd.soc": 98, "pd.wattsInSum": 145, "pd.wattsOutSum": 160},
                    },
                },
            }
        ],
        "metadata": {"pactSpecification": {"version": "4.0"}},
    }


def test_emit_ecoflow_consumer_pact(tmp_path: Path) -> None:
    """Emite contrato Pact V4 JSON determinista sin levantar infraestructura externa."""
    out_dir = Path(os.environ.get("PACT_OUTPUT_DIR", str(tmp_path)))
    out_dir.mkdir(parents=True, exist_ok=True)
    pact_file = out_dir / "ecoflow-reader-ecoflow-open-api.json"
    pact_file.write_text(
        json.dumps(build_ecoflow_pact_contract(), indent=2) + "\n",
        encoding="utf-8",
    )
    loaded = json.loads(pact_file.read_text(encoding="utf-8"))
    assert loaded["metadata"]["pactSpecification"]["version"] == "4.0"
    assert loaded["consumer"]["name"] == "ecoflow-reader"
    assert loaded["interactions"][0]["request"]["path"] == "/iot-open/sign/device/quota/all"
