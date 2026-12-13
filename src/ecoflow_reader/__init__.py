# SPDX-License-Identifier: GPL-2.0-only
"""Librería en Python para interactuar con la API pública de EcoFlow."""

from __future__ import annotations

import logging
from importlib.metadata import PackageNotFoundError, version

from .client import OFFICIAL_ECOFLOW_HOSTS, REGION_BASE_URLS, EcoFlowClient, EcoFlowClientConfig
from .models import BatteryStatus, DeviceQuota, PowerIn, PowerOut

logging.getLogger(__name__).addHandler(logging.NullHandler())


def _resolve_version() -> str:
    """Obtiene la versión instalada del paquete con respaldo determinista."""
    try:
        return version("ecoflow-reader")
    except PackageNotFoundError:
        return "0.1.8"


__version__ = _resolve_version()

__all__ = [
    "BatteryStatus",
    "DeviceQuota",
    "EcoFlowClient",
    "EcoFlowClientConfig",
    "OFFICIAL_ECOFLOW_HOSTS",
    "PowerIn",
    "PowerOut",
    "REGION_BASE_URLS",
    "__version__",
]
