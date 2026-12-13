# SPDX-License-Identifier: GPL-2.0-only
"""Pruebas de contrato público, exports PEP 561 y ausencia de efectos colaterales al importar."""

from __future__ import annotations

import importlib
import logging
from pathlib import Path

import ecoflow_reader


def test_public_package_exports_and_metadata() -> None:
    """Verifica __all__, __version__ y la presencia del marcador py.typed."""
    expected = {
        "BatteryStatus",
        "DeviceQuota",
        "EcoFlowClient",
        "EcoFlowClientConfig",
        "OFFICIAL_ECOFLOW_HOSTS",
        "PowerIn",
        "PowerOut",
        "REGION_BASE_URLS",
        "__version__",
    }
    assert set(ecoflow_reader.__all__) == expected
    for symbol in ecoflow_reader.__all__:
        assert hasattr(ecoflow_reader, symbol)
    assert isinstance(ecoflow_reader.__version__, str)
    assert ecoflow_reader.__version__ != ""
    pkg_dir = Path(ecoflow_reader.__file__).parent
    assert (pkg_dir / "py.typed").is_file()


def test_package_attaches_null_handler_and_cli_import_does_not_mutate_root_logger() -> None:
    """Confirma NullHandler en librería y ausencia de logging.basicConfig al importar cli."""
    pkg_logger = logging.getLogger("ecoflow_reader")
    assert any(isinstance(handler, logging.NullHandler) for handler in pkg_logger.handlers)

    root_logger = logging.getLogger()
    handlers_before = list(root_logger.handlers)
    import ecoflow_reader.cli as cli_mod

    importlib.reload(cli_mod)
    assert root_logger.handlers == handlers_before
