"""Sensors for the UREVO treadmill integration."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    UnitOfEnergy,
    UnitOfLength,
    UnitOfSpeed,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .device import TreadmillState, UrevoTreadmill
from .entity import UrevoEntity
from .protocol import STATUS_NAMES


@dataclass(frozen=True, kw_only=True)
class UrevoSensorDescription(SensorEntityDescription):
    value_fn: Callable[[TreadmillState], Any]


SENSORS: tuple[UrevoSensorDescription, ...] = (
    UrevoSensorDescription(
        key="status",
        translation_key="status",
        device_class=SensorDeviceClass.ENUM,
        options=[*STATUS_NAMES.values(), "unknown"],
        value_fn=lambda s: s.status,
    ),
    UrevoSensorDescription(
        key="speed",
        translation_key="speed",
        device_class=SensorDeviceClass.SPEED,
        native_unit_of_measurement=UnitOfSpeed.KILOMETERS_PER_HOUR,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        value_fn=lambda s: s.speed_kmh,
    ),
    UrevoSensorDescription(
        key="distance",
        translation_key="distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: s.distance_m,
    ),
    UrevoSensorDescription(
        key="duration",
        translation_key="duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: s.duration_s,
    ),
    UrevoSensorDescription(
        key="steps",
        translation_key="steps",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: s.steps,
    ),
    UrevoSensorDescription(
        key="calories",
        translation_key="calories",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_CALORIE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: s.calories,
    ),
    UrevoSensorDescription(
        key="daily_distance",
        translation_key="daily_distance",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.METERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: s.daily_distance_m,
    ),
    UrevoSensorDescription(
        key="daily_duration",
        translation_key="daily_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: s.daily_duration_s,
    ),
    UrevoSensorDescription(
        key="daily_steps",
        translation_key="daily_steps",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: s.daily_steps,
    ),
    UrevoSensorDescription(
        key="daily_calories",
        translation_key="daily_calories",
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_CALORIE,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda s: s.daily_calories,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device: UrevoTreadmill = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(UrevoSensor(device, description) for description in SENSORS)


class UrevoSensor(UrevoEntity, SensorEntity):
    entity_description: UrevoSensorDescription

    def __init__(self, device: UrevoTreadmill, description: UrevoSensorDescription):
        super().__init__(device, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self._device.state)
