# SPDX-License-Identifier: GPL-2.0-only
"""Interfaz de línea de comandos para consultar dispositivos EcoFlow."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

from dotenv import dotenv_values

from ecoflow_reader import __version__
from ecoflow_reader.client import REGION_BASE_URLS, EcoFlowClient
from ecoflow_reader.models import DeviceQuota

log = logging.getLogger(__name__)

ALLOWED_ENV_KEYS: tuple[str, ...] = (
    "ECOFLOW_API_KEY",
    "ECOFLOW_API_SECRET",
    "ECOFLOW_DEVICE_SN",
    "ECOFLOW_REGION",
)
SENTINEL_TIME_MINS: int = 5938

ClientFactory = Callable[[str, str, str], EcoFlowClient]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="CLI para consultar telemetría de dispositivos vía la API de EcoFlow")
    parser.add_argument(
        "--raw",
        action="store_true",
        help="Devuelve el payload JSON original y sin parsear de EcoFlow (Ideal para debugging)",
    )
    parser.add_argument(
        "--region",
        choices=tuple(REGION_BASE_URLS.keys()),
        default=None,
        help="Región de endpoint oficial EcoFlow (global, eu, us). Sobrescribe ECOFLOW_REGION.",
    )
    parser.add_argument(
        "--env-file",
        default=None,
        help="Ruta opcional a un archivo .env específico (por defecto usa ./.env sin búsqueda ascendente).",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    return parser


def _read_env_file(env_file: str | None) -> dict[str, str | None]:
    candidate = Path(env_file) if env_file is not None else Path.cwd() / ".env"
    if not candidate.is_file():
        return {}
    return dict(dotenv_values(candidate))


def _load_cli_env(env_file: str | None) -> dict[str, str]:
    """Lee selectivamente claves ECOFLOW_* sin mutar os.environ ni subir directorios."""
    file_values = _read_env_file(env_file)
    resolved: dict[str, str] = {}
    for key in ALLOWED_ENV_KEYS:
        raw_value = os.getenv(key) if key in os.environ else file_values.get(key)
        if raw_value is not None:
            resolved[key] = raw_value
    return resolved


def _resolve_credentials(env: dict[str, str]) -> tuple[str, str, str] | None:
    key = env.get("ECOFLOW_API_KEY", "").strip()
    secret = env.get("ECOFLOW_API_SECRET", "").strip()
    sn = env.get("ECOFLOW_DEVICE_SN", "").strip()
    if not all((key, secret, sn)):
        log.error("Faltan credenciales válidas. Verifica ECOFLOW_API_KEY, ECOFLOW_API_SECRET y ECOFLOW_DEVICE_SN.")
        return None
    return key, secret, sn


def _resolve_base_url(region_arg: str | None, env: dict[str, str]) -> str | None:
    region = (region_arg or env.get("ECOFLOW_REGION") or "global").strip().lower()
    base_url = REGION_BASE_URLS.get(region)
    if base_url is None:
        log.error("Región no soportada en ECOFLOW_REGION: %r (valores válidos: global, eu, us).", region)
        return None
    return base_url


def _is_valid_eta(minutes: int) -> bool:
    return 0 < abs(minutes) < SENTINEL_TIME_MINS


def _render_battery(quota: DeviceQuota) -> None:
    print("=== ESTADO DEL EQUIPO ECOFLOW ===")
    print(f"Batería: {quota.battery.level}% (Salud: {quota.battery.health}%)")
    print(f"Capacidad: {quota.battery.remain_cap_mah} / {quota.battery.full_cap_mah} mAh")
    print(f"Temperatura: {quota.battery.temp_c}°C")


def _render_power_in(quota: DeviceQuota) -> None:
    print("\n--- ENTRADA DE ENERGÍA ---")
    print(f"Total Entrando: {quota.power_in.total_watts} W")
    if quota.power_in.ac_in_voltage > 0:
        volts_in = quota.power_in.ac_in_voltage / 1000
        print(f"  - AC Pared: {quota.power_in.ac_watts} W ({volts_in:.1f}V @ {quota.power_in.ac_in_freq}Hz)")
    else:
        print(f"  - AC Pared: {quota.power_in.ac_watts} W")
    print(f"  - Solar/Coche: {quota.power_in.solar_watts} W")
    is_net_charging = quota.power_in.total_watts > quota.power_out.total_watts
    if is_net_charging and _is_valid_eta(quota.power_in.time_remaining_mins):
        print(f"Tiempo estimado para carga completa: {quota.power_in.time_remaining_mins} min")


def _render_power_out(quota: DeviceQuota) -> None:
    print("\n--- SALIDA DE ENERGÍA ---")
    print(f"Total Saliendo: {quota.power_out.total_watts} W")
    ac_status = "ENCENDIDO" if quota.power_out.ac_enabled else "APAGADO"
    dc_status = "ENCENDIDO" if quota.power_out.dc_enabled else "APAGADO"
    print(f"  - Enchufes AC [{ac_status}]: {quota.power_out.ac_watts} W")
    print(f"  - Puertos DC/USB [{dc_status}]: {quota.power_out.dc_usb_watts} W")
    is_net_discharging = quota.power_out.total_watts > quota.power_in.total_watts
    if is_net_discharging and _is_valid_eta(quota.power_out.time_remaining_mins):
        print(f"Tiempo estimado de batería restante: {abs(quota.power_out.time_remaining_mins)} min")


def _execute_query(client: EcoFlowClient, sn: str, raw: bool) -> int:
    if raw:
        raw_data = client.get_device_quota(sn=sn, as_model=False)
        if raw_data is None:
            log.error("No se pudo obtener el JSON original del equipo.")
            return 1
        print(json.dumps(raw_data, indent=2))
        return 0
    quota = client.get_device_quota(sn=sn, as_model=True)
    if quota is None:
        log.error("No se pudo obtener la información del equipo.")
        return 1
    _render_battery(quota)
    _render_power_in(quota)
    _render_power_out(quota)
    return 0


def _default_client_factory(api_key: str, api_secret: str, base_url: str) -> EcoFlowClient:
    return EcoFlowClient(api_key=api_key, api_secret=api_secret, base_url=base_url)


def run_cli(
    argv: Sequence[str] | None = None,
    client_factory: ClientFactory | None = None,
) -> int:
    """Ejecuta el CLI y devuelve el código de salida (0 éxito, 1 error)."""
    args = _build_parser().parse_args(argv)
    env = _load_cli_env(args.env_file)
    creds = _resolve_credentials(env)
    base_url = _resolve_base_url(args.region, env)
    if creds is None or base_url is None:
        return 1
    factory = client_factory or _default_client_factory
    key, secret, sn = creds
    try:
        with factory(key, secret, base_url) as client:
            return _execute_query(client, sn, args.raw)
    except ValueError as exc:
        log.error("Parámetros inválidos: %s", exc)
        return 1


def main() -> None:
    """Punto de entrada principal de ecoflow-cli."""
    logging.basicConfig(level=logging.ERROR, format="%(levelname)s: %(message)s")
    exit_code = run_cli()
    if exit_code != 0:
        sys.exit(exit_code)


if __name__ == "__main__":
    main()
