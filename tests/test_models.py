# SPDX-License-Identifier: GPL-2.0-only
"""Pruebas exhaustivas de los 25 alias, coerción controlada, warnings y serialización Pydantic."""

from __future__ import annotations

import json
import logging
from typing import Any

import pytest
from pydantic import ValidationError

from ecoflow_reader.models import BatteryStatus, DeviceQuota, PowerIn, PowerOut


def test_device_quota_parses_all_25_aliases_with_non_zero_values(
    mock_ecoflow_response: dict[str, Any],
) -> None:
    """Valida todos los 25 alias del modelo con valores reales distintos de cero."""
    raw_data: dict[str, Any] = mock_ecoflow_response["data"]
    quota = DeviceQuota.from_ecoflow_json(raw_data)

    # 8 campos BatteryStatus
    assert quota.battery.level == 98
    assert quota.battery.target_level == 97.73
    assert quota.battery.cycles == 183
    assert quota.battery.health == 98
    assert quota.battery.temp_c == 34
    assert quota.battery.remain_cap_mah == 19260
    assert quota.battery.full_cap_mah == 19600
    assert quota.battery.voltage_mv == 54022

    # 6 campos PowerIn
    assert quota.power_in.total_watts == 145
    assert quota.power_in.solar_watts == 44
    assert quota.power_in.ac_watts == 101
    assert quota.power_in.time_remaining_mins == 120
    assert quota.power_in.ac_in_voltage == 130020
    assert quota.power_in.ac_in_freq == 60

    # 11 campos PowerOut + propiedad dc_usb_watts
    assert quota.power_out.total_watts == 160
    assert quota.power_out.time_remaining_mins == -180
    assert quota.power_out.ac_enabled == 1
    assert quota.power_out.dc_enabled == 1
    assert quota.power_out.ac_watts == 101
    assert quota.power_out.dc_car_watts == 12
    assert quota.power_out.usb_c_1_watts == 15
    assert quota.power_out.usb_c_2_watts == 10
    assert quota.power_out.usb_a_1_watts == 5
    assert quota.power_out.usb_a_2_watts == 4
    assert quota.power_out.usb_a_qc_watts == 8
    assert quota.power_out.dc_usb_watts == 54


def test_raw_data_is_defensive_copy_and_excluded_from_serialization(
    mock_ecoflow_response: dict[str, Any],
) -> None:
    """Verifica copia defensiva de raw_data y su exclusión en model_dump/model_dump_json."""
    source = dict(mock_ecoflow_response["data"])
    quota = DeviceQuota.from_ecoflow_json(source)

    source["pd.soc"] = 1
    assert quota.raw_data["pd.soc"] == 98

    dumped = quota.model_dump()
    assert "raw_data" not in dumped
    json_dumped = json.loads(quota.model_dump_json())
    assert "raw_data" not in json_dumped
    assert json_dumped["battery"]["level"] == 98


def test_device_quota_handles_missing_data(mock_ecoflow_incomplete_response: dict[str, Any]) -> None:
    """Verifica defaults retrocompatibles en 0.2.0 cuando faltan campos."""
    quota = DeviceQuota.from_ecoflow_json(mock_ecoflow_incomplete_response["data"])
    assert quota.battery.level == 50
    assert quota.battery.temp_c == 40
    assert quota.battery.remain_cap_mah == 0
    assert quota.power_in.ac_in_voltage == 0
    assert quota.power_out.dc_usb_watts == 0


def test_models_allow_pythonic_instantiation_for_all_submodels() -> None:
    """Verifica populate_by_name=True en BatteryStatus, PowerIn, PowerOut y DeviceQuota."""
    battery = BatteryStatus(level=100, target_level=80.5, temp_c=-5, remain_cap_mah=10000)
    power_in = PowerIn(total_watts=200, solar_watts=80, ac_watts=120)
    power_out = PowerOut(total_watts=60, ac_enabled=1, dc_enabled=1, ac_watts=40, usb_c_1_watts=20)
    quota = DeviceQuota(battery=battery, power_in=power_in, power_out=power_out)

    assert quota.battery.temp_c == -5
    assert quota.power_in.solar_watts == 80
    assert quota.power_out.dc_usb_watts == 20

    # Campos desconocidos en from_ecoflow_json se preservan en raw_data, mientras kwargs erróneos fallan
    with_extra = DeviceQuota.from_ecoflow_json({"pd.soc": 80, "firmware.unknownField": "v2"})
    assert with_extra.battery.level == 80
    assert with_extra.raw_data["firmware.unknownField"] == "v2"
    with pytest.raises(ValidationError):
        PowerIn.model_validate({"unknown_typo_field": 123})


def test_coerces_finite_fractional_floats_and_rejects_corrupt_types() -> None:
    """Acepta floats finitos del firmware y lanza ValidationError real ante tipos corruptos."""
    quota = DeviceQuota.from_ecoflow_json({"pd.soc": 34.6, "mppt.inWatts": 12.4})
    assert quota.battery.level == 35
    assert quota.power_in.solar_watts == 12

    for bad_value in ("corrupt", None, True, float("nan"), float("inf")):
        with pytest.raises(ValidationError):
            DeviceQuota.from_ecoflow_json({"pd.soc": bad_value})

    with pytest.raises(TypeError):
        DeviceQuota.from_ecoflow_json(["not-a-dict"])  # type: ignore[arg-type]


def test_out_of_range_firmware_values_emit_warning_without_failing(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Valores anómalos de firmware emiten WARNING estructurado sin descartar telemetría."""
    with caplog.at_level(logging.WARNING, logger="ecoflow_reader.models"):
        quota = DeviceQuota.from_ecoflow_json(
            {
                "pd.soc": 105,
                "bms_bmsInfo.soh": -1,
                "inv.cfgAcEnabled": 2,
                "pd.dcOutState": 3,
            }
        )

    assert quota.battery.level == 105
    assert quota.battery.health == -1
    assert quota.power_out.ac_enabled == 2
    assert quota.power_out.dc_enabled == 3
    warning_msgs = [rec.message for rec in caplog.records if rec.levelno == logging.WARNING]
    assert len(warning_msgs) == 4
