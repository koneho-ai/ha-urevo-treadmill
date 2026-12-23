"""Base entity for the UREVO treadmill integration."""

from __future__ import annotations

from homeassistant.helpers.device_registry import CONNECTION_BLUETOOTH, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN
from .device import UrevoTreadmill


class UrevoEntity(Entity):
    """Entity tied to one treadmill; updates are pushed by the device."""

    _attr_has_entity_name = True

    def __init__(self, device: UrevoTreadmill, key: str) -> None:
        self._device = device
        self._attr_unique_id = f"{device.address}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.address)},
            connections={(CONNECTION_BLUETOOTH, device.address)},
            name=device.name,
            manufacturer="UREVO",
            model="SpaceWalk",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._device.add_listener(self.async_write_ha_state))
