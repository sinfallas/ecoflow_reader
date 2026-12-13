# SPDX-License-Identifier: GPL-2.0-only
"""Carga segura y validación de credenciales/configuración para el laboratorio EcoFlow."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

from ecoflow_reader.client import (
    DEFAULT_MAX_RESPONSE_BYTES,
    DEFAULT_TIMEOUT,
    DEFAULT_TOTAL_TIMEOUT,
    OFFICIAL_ECOFLOW_HOSTS,
    REGION_BASE_URLS,
    EcoFlowClient,
    EcoFlowClientConfig,
)
from lab.reporting import mask_sn

ALLOWED_ENV_KEYS: tuple[str, ...] = (
    "ECOFLOW_API_KEY",
    "ECOFLOW_API_SECRET",
    "ECOFLOW_DEVICE_SN",
    "ECOFLOW_REGION",
)
_PLACEHOLDER_MARKERS: frozenset[str] = frozenset({"", "XXXXXXXXXXXXXXXXXXX", "changeme"})
_PLACEHOLDER_PREFIXES: tuple[str, ...] = ("placeholder-", "fake-", "dummy-")
DEFAULT_REPORT_DIR = Path("lab/reports")


@dataclass(frozen=True)
class LabTarget:
    """Objetivo de pruebas con representación redactada para evitar fugas de secretos."""

    _api_key: str
    _api_secret: str
    _sn: str
    region: str
    base_url: str
    env_file: Path | None = None
    allow_insecure_http: bool = False
    allowed_hosts: frozenset[str] | None = None

    def __repr__(self) -> str:
        return f"LabTarget(region={self.region!r}, base_url={self.base_url!r}, sn={self.masked_sn!r})"

    @property
    def api_key(self) -> str:
        return self._api_key

    @property
    def api_secret(self) -> str:
        return self._api_secret

    @property
    def sn(self) -> str:
        return self._sn

    @property
    def masked_sn(self) -> str:
        return mask_sn(self._sn)

    @property
    def secrets_to_redact(self) -> tuple[str, ...]:
        """Devuelve todas las cadenas sensibles que jamás deben aparecer en logs o reportes."""
        return (self._api_key, self._api_secret, self._sn)

    def make_client_config(
        self,
        *,
        max_retries: int = 2,
        max_response_bytes: int = DEFAULT_MAX_RESPONSE_BYTES,
        timeout: tuple[float, float] = DEFAULT_TIMEOUT,
    ) -> EcoFlowClientConfig:
        """Construye una instancia inmutable EcoFlowClientConfig compatible con el objetivo."""
        hosts = self.allowed_hosts if self.allowed_hosts is not None else OFFICIAL_ECOFLOW_HOSTS
        return EcoFlowClientConfig(
            base_url=self.base_url,
            timeout=timeout,
            total_timeout=DEFAULT_TOTAL_TIMEOUT,
            max_retries=max_retries,
            max_response_bytes=max_response_bytes,
            allowed_hosts=hosts,
            allow_insecure_http=self.allow_insecure_http,
        )

    def create_client(self, *, api_secret_override: str | None = None) -> EcoFlowClient:
        """Crea un EcoFlowClient usando el constructor estándar o from_config en modo local."""
        signing_value = self._api_secret if api_secret_override is None else api_secret_override
        if self.allow_insecure_http or self.allowed_hosts is not None:
            return EcoFlowClient.from_config(self._api_key, signing_value, self.make_client_config())
        return EcoFlowClient(api_key=self._api_key, api_secret=signing_value, base_url=self.base_url)


def is_real_credential(value: str | None) -> bool:
    """Valida que una credencial no esté vacía ni corresponda a un marcador de plantilla."""
    if value is None:
        return False
    stripped = value.strip()
    if not stripped or stripped in _PLACEHOLDER_MARKERS:
        return False
    return not stripped.lower().startswith(_PLACEHOLDER_PREFIXES)


def resolve_env_file(explicit_env_file: str | None, repo_root: Path) -> Path | None:
    """Resuelve el archivo .env objetivo priorizando ruta explícita, lab/.env y .env raíz."""
    if explicit_env_file is not None:
        candidate = Path(explicit_env_file)
        if not candidate.is_file():
            raise ValueError(f"Archivo .env especificado no encontrado: {candidate}")
        return candidate
    for candidate in (repo_root / "lab" / ".env", repo_root / ".env"):
        if candidate.is_file():
            return candidate
    return None


def load_env_mapping(env_file: Path | None) -> dict[str, str]:
    """Carga selectivamente claves ECOFLOW_* sin mutar os.environ."""
    file_vals = dict(dotenv_values(env_file)) if env_file is not None else {}
    resolved: dict[str, str] = {}
    for key in ALLOWED_ENV_KEYS:
        raw_value = os.getenv(key) if key in os.environ else file_vals.get(key)
        if raw_value is not None:
            resolved[key] = raw_value.strip()
    return resolved


def resolve_region_url(region_override: str | None, env: dict[str, str]) -> tuple[str, str]:
    """Resuelve la región oficial (global, eu, us) y su endpoint HTTPS correspondiente."""
    region = (region_override or env.get("ECOFLOW_REGION") or "global").strip().lower()
    base_url = REGION_BASE_URLS.get(region)
    if base_url is None:
        valid = ", ".join(REGION_BASE_URLS.keys())
        raise ValueError(f"Región no soportada: {region!r}. Valores válidos: {valid}.")
    return region, base_url


def build_lab_target(
    *,
    env_file: str | None,
    region_override: str | None,
    repo_root: Path,
) -> LabTarget:
    """Construye y valida un LabTarget listo para ejecutar la batería del laboratorio."""
    resolved_file = resolve_env_file(env_file, repo_root)
    env = load_env_mapping(resolved_file)
    missing = [
        key
        for key in ("ECOFLOW_API_KEY", "ECOFLOW_API_SECRET", "ECOFLOW_DEVICE_SN")
        if not is_real_credential(env.get(key))
    ]
    if missing:
        joined = ", ".join(missing)
        raise ValueError(
            f"Faltan credenciales reales (o siguen como placeholder) para: {joined}. "
            "Configura lab/.env, .env en la raíz o variables de entorno ECOFLOW_*."
        )
    region, base_url = resolve_region_url(region_override, env)
    return LabTarget(
        _api_key=env["ECOFLOW_API_KEY"],
        _api_secret=env["ECOFLOW_API_SECRET"],
        _sn=env["ECOFLOW_DEVICE_SN"],
        region=region,
        base_url=base_url,
        env_file=resolved_file,
    )
