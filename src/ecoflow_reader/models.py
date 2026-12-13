# SPDX-License-Identifier: GPL-2.0-only
"""Modelos Pydantic de telemetría para dispositivos EcoFlow."""

from __future__ import annotations

import logging
import math
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

log = logging.getLogger(__name__)


def _coerce_ecoflow_int(value: Any) -> Any:
    """Redondea floats finitos del firmware a int rechazando booleanos y no finitos."""
    if isinstance(value, bool):
        raise ValueError("Se esperaba un valor entero, no booleano.")
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("No se admiten valores flotantes NaN o infinitos.")
        return round(value)
    return value


def _warn_if_out_of_range(field_name: str, value: int, bounds: tuple[int, int]) -> None:
    """Emite una advertencia estructurada si la telemetría excede el rango esperado."""
    low, high = bounds
    if not (low <= value <= high):
        log.warning(
            "Telemetría fuera de rango esperado en %s: %s (esperado %s..%s)",
            field_name,
            value,
            low,
            high,
        )


CoercedInt = Annotated[int, BeforeValidator(_coerce_ecoflow_int)]


class EcoFlowBaseModel(BaseModel):
    """Clase base para los modelos de EcoFlow, permitiendo instanciación por nombre o alias."""

    model_config = ConfigDict(populate_by_name=True, revalidate_instances="never", extra="forbid")


class BatteryStatus(EcoFlowBaseModel):
    """Estado y salud de la batería."""

    level: CoercedInt = Field(default=0, alias="pd.soc", description="Nivel de batería actual en %")
    target_level: float = Field(
        default=0.0, alias="bms_bmsStatus.targetSoc", description="Nivel de carga objetivo en %"
    )
    cycles: CoercedInt = Field(default=0, alias="bms_bmsStatus.cycles", description="Número de ciclos de la batería")
    health: CoercedInt = Field(default=0, alias="bms_bmsInfo.soh", description="Estado de salud (SOH) en %")
    temp_c: CoercedInt = Field(default=0, alias="bms_bmsStatus.temp", description="Temperatura de la batería en °C")
    remain_cap_mah: CoercedInt = Field(
        default=0, alias="bms_bmsStatus.remainCap", description="Capacidad restante en mAh"
    )
    full_cap_mah: CoercedInt = Field(
        default=0, alias="bms_bmsStatus.fullCap", description="Capacidad total actual en mAh"
    )
    voltage_mv: CoercedInt = Field(default=0, alias="bms_bmsStatus.vol", description="Voltaje de la batería en mV")

    @model_validator(mode="after")
    def _audit_telemetry_ranges(self) -> BatteryStatus:
        _warn_if_out_of_range("battery.level", self.level, (0, 100))
        _warn_if_out_of_range("battery.health", self.health, (0, 100))
        return self


class PowerIn(EcoFlowBaseModel):
    """Estado de la entrada de energía (Carga)."""

    model_config = ConfigDict(populate_by_name=True, revalidate_instances="never", extra="forbid")

    total_watts: CoercedInt = Field(default=0, alias="pd.wattsInSum", description="Total de watts entrando")
    solar_watts: CoercedInt = Field(default=0, alias="mppt.inWatts", description="Watts de entrada solar/vehículo")
    ac_watts: CoercedInt = Field(default=0, alias="inv.inputWatts", description="Watts de entrada AC (Pared)")
    time_remaining_mins: CoercedInt = Field(
        default=0, alias="bms_emsStatus.chgRemainTime", description="Minutos para carga completa"
    )
    ac_in_voltage: CoercedInt = Field(default=0, alias="inv.acInVol", description="Voltaje de entrada AC (en mV)")
    ac_in_freq: CoercedInt = Field(default=0, alias="inv.acInFreq", description="Frecuencia de entrada AC (en Hz)")


class PowerOut(EcoFlowBaseModel):
    """Estado de la salida de energía (Descarga)."""

    total_watts: CoercedInt = Field(default=0, alias="pd.wattsOutSum", description="Total de watts saliendo")
    time_remaining_mins: CoercedInt = Field(
        default=0, alias="pd.remainTime", description="Minutos de batería restante (negativo)"
    )
    ac_enabled: CoercedInt = Field(
        default=0, alias="inv.cfgAcEnabled", description="Estado de los enchufes AC (1=Encendido, 0=Apagado)"
    )
    dc_enabled: CoercedInt = Field(
        default=0, alias="pd.dcOutState", description="Estado de los puertos DC/USB (1=Encendido, 0=Apagado)"
    )
    ac_watts: CoercedInt = Field(default=0, alias="inv.outputWatts", description="Watts de salida AC")
    dc_car_watts: CoercedInt = Field(
        default=0, alias="mppt.carOutWatts", description="Watts de salida por el puerto de coche"
    )
    usb_c_1_watts: CoercedInt = Field(default=0, alias="pd.typec1Watts", description="Watts en puerto USB-C 1")
    usb_c_2_watts: CoercedInt = Field(default=0, alias="pd.typec2Watts", description="Watts en puerto USB-C 2")
    usb_a_1_watts: CoercedInt = Field(default=0, alias="pd.usb1Watts", description="Watts en puerto USB-A 1")
    usb_a_2_watts: CoercedInt = Field(default=0, alias="pd.usb2Watts", description="Watts en puerto USB-A 2")
    usb_a_qc_watts: CoercedInt = Field(
        default=0, alias="pd.qcUsb1Watts", description="Watts en puerto USB-A QuickCharge"
    )

    @property
    def dc_usb_watts(self) -> int:
        """Suma explícita de potencia en puertos DC (coche) y USB modelados."""
        return (
            self.dc_car_watts
            + self.usb_c_1_watts
            + self.usb_c_2_watts
            + self.usb_a_1_watts
            + self.usb_a_2_watts
            + self.usb_a_qc_watts
        )

    @model_validator(mode="after")
    def _audit_switch_ranges(self) -> PowerOut:
        _warn_if_out_of_range("power_out.ac_enabled", self.ac_enabled, (0, 1))
        _warn_if_out_of_range("power_out.dc_enabled", self.dc_enabled, (0, 1))
        return self


def _accepted_keys(model_cls: type[EcoFlowBaseModel]) -> frozenset[str]:
    keys = set(model_cls.model_fields.keys())
    keys.update(field.alias for field in model_cls.model_fields.values() if field.alias is not None)
    return frozenset(keys)


def _extract_model_fields(model_cls: type[EcoFlowBaseModel], data_dict: dict[str, Any]) -> dict[str, Any]:
    allowed = _accepted_keys(model_cls)
    return {key: data_dict[key] for key in data_dict.keys() & allowed}


class DeviceQuota(EcoFlowBaseModel):
    """Modelo principal que agrupa toda la información relevante del dispositivo."""

    battery: BatteryStatus
    power_in: PowerIn
    power_out: PowerOut
    raw_data: dict[str, Any] = Field(
        default_factory=dict,
        exclude=True,
        description="Copia defensiva del diccionario 'data' de EcoFlow",
    )

    @classmethod
    def from_ecoflow_json(cls, data_dict: dict[str, Any]) -> DeviceQuota:
        """Construye el modelo a partir del diccionario 'data' del JSON de EcoFlow."""
        if not isinstance(data_dict, dict):
            raise TypeError("data_dict debe ser un diccionario.")
        return cls.model_construct(
            battery=BatteryStatus(**_extract_model_fields(BatteryStatus, data_dict)),
            power_in=PowerIn(**_extract_model_fields(PowerIn, data_dict)),
            power_out=PowerOut(**_extract_model_fields(PowerOut, data_dict)),
            raw_data=dict(data_dict),
        )
