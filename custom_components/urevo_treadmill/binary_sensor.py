"""Binary sensors for the UREVO treadmill integration."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .device import UrevoTreadmill
from .entity import UrevoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device: UrevoTreadmill = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            UrevoConnectedBinarySensor(device),
            UrevoMillOnBinarySensor(device),
            UrevoSessionBinarySensor(device),
        ]
    )


class UrevoConnectedBinarySensor(UrevoEntity, BinarySensorEntity):
    _attr_translation_key = "connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, device: UrevoTreadmill) -> None:
        super().__init__(device, "connected")

    @property
    def is_on(self) -> bool:
        return self._device.state.connected


class UrevoMillOnBinarySensor(UrevoEntity, BinarySensorEntity):
    _attr_translation_key = "mill_on"
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, device: UrevoTreadmill) -> None:
        super().__init__(device, "mill_on")

    @property
    def is_on(self) -> bool:
        return self._device.state.mill_on


class UrevoSessionBinarySensor(UrevoEntity, BinarySensorEntity):
    _attr_translation_key = "session_active"

    def __init__(self, device: UrevoTreadmill) -> None:
        super().__init__(device, "session_active")

    @property
    def is_on(self) -> bool:
        return self._device.state.session_active
