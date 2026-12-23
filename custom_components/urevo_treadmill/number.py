"""Target-speed number for the UREVO treadmill integration."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfSpeed
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN, MAX_SPEED_KMH, MIN_SPEED_KMH
from .device import UrevoTreadmill
from .entity import UrevoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device: UrevoTreadmill = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([UrevoTargetSpeed(device)])


class UrevoTargetSpeed(UrevoEntity, NumberEntity):
    _attr_translation_key = "target_speed"
    _attr_icon = "mdi:speedometer"
    _attr_native_min_value = MIN_SPEED_KMH
    _attr_native_max_value = MAX_SPEED_KMH
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = UnitOfSpeed.KILOMETERS_PER_HOUR
    _attr_mode = NumberMode.SLIDER

    def __init__(self, device: UrevoTreadmill) -> None:
        super().__init__(device, "target_speed")

    @property
    def native_value(self) -> float | None:
        state = self._device.state
        return state.target_speed_kmh or state.speed_kmh

    async def async_set_native_value(self, value: float) -> None:
        await self._device.async_set_speed(value)
