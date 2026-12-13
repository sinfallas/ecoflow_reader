# SPDX-License-Identifier: GPL-2.0-only
"""Pruebas de integración viva contra la API real de EcoFlow (aisladas bajo marca integration)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pytest
from dotenv import dotenv_values

from ecoflow_reader.client import REGION_BASE_URLS, EcoFlowClient
from ecoflow_reader.models import BatteryStatus, DeviceQuota, PowerIn, PowerOut

_PLACEHOLDER_MARKERS = frozenset({"", "XXXXXXXXXXXXXXXXXXX", "changeme"})
_PLACEHOLDER_PREFIXES = ("placeholder-", "fake-", "dummy-")
_KNOWN_ALIASES: frozenset[str] = frozenset(
    alias
    for model_cls in (BatteryStatus, PowerIn, PowerOut)
    for field in model_cls.model_fields.values()
    if (alias := field.alias) is not None
)


@dataclass(frozen=True)
class _LiveSessionTarget:
    """Contenedor redactado para evitar fugas de secretos en tracebacks de pytest."""

    _key: str
    _sec: str
    _sn: str
    base_url: str

    def __repr__(self) -> str:
        return f"_LiveSessionTarget(base_url={self.base_url!r})"

    def query_raw_quota(self) -> dict[str, object] | None:
        with EcoFlowClient(api_key=self._key, api_secret=self._sec, base_url=self.base_url) as client:
            return client.get_device_quota(sn=self._sn, as_model=False)


def _is_real_credential(value: str | None) -> bool:
    if value is None:
        return False
    stripped = value.strip()
    if not stripped or stripped in _PLACEHOLDER_MARKERS:
        return False
    return not stripped.lower().startswith(_PLACEHOLDER_PREFIXES)


@pytest.fixture
def live_target() -> _LiveSessionTarget:
    """Carga credenciales reales solo al ejecutar pytest -m integration sin contaminar unit tests."""
    env_path = Path.cwd() / ".env"
    file_vals = dotenv_values(env_path) if env_path.is_file() else {}
    key = os.getenv("ECOFLOW_API_KEY") or file_vals.get("ECOFLOW_API_KEY")
    secret = os.getenv("ECOFLOW_API_SECRET") or file_vals.get("ECOFLOW_API_SECRET")
    sn = os.getenv("ECOFLOW_DEVICE_SN") or file_vals.get("ECOFLOW_DEVICE_SN")
    region = (os.getenv("ECOFLOW_REGION") or file_vals.get("ECOFLOW_REGION") or "global").strip().lower()
    if not all(_is_real_credential(val) for val in (key, secret, sn)):
        pytest.skip("Se requieren credenciales reales (no placeholders) en .env o entorno para integración.")
    assert key is not None and secret is not None and sn is not None
    base_url = REGION_BASE_URLS.get(region, REGION_BASE_URLS["global"])
    return _LiveSessionTarget(_key=key.strip(), _sec=secret.strip(), _sn=sn.strip(), base_url=base_url)


@pytest.mark.integration
def test_live_api_connection(live_target: _LiveSessionTarget) -> None:
    """Conecta con la API real de EcoFlow y valida estructura y mapeo sobre una misma respuesta."""
    raw_response = live_target.query_raw_quota()

    assert raw_response is not None
    assert isinstance(raw_response, dict)
    assert raw_response.get("code") == "0", f"La API devolvió un error: {raw_response.get('message')}"
    data = raw_response.get("data")
    assert isinstance(data, dict) and bool(data), "La API devolvió 'data' vacío o inválido."

    matched_aliases = _KNOWN_ALIASES.intersection(data.keys())
    assert matched_aliases, "Ninguno de los 25 alias conocidos apareció en 'data' (posible cambio de esquema)."

    quota = DeviceQuota.from_ecoflow_json(data)
    assert isinstance(quota, DeviceQuota)
    if "pd.soc" in data:
        assert 0 <= quota.battery.level <= 100
    if "bms_bmsInfo.soh" in data:
        assert 0 <= quota.battery.health <= 100
