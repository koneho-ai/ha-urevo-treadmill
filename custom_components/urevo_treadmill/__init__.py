"""UREVO treadmill integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_ADDRESS, CONF_NAME, DOMAIN
from .device import UrevoTreadmill

PLATFORMS = [Platform.BINARY_SENSOR, Platform.BUTTON, Platform.NUMBER, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    device = UrevoTreadmill(
        hass, entry.data[CONF_ADDRESS], entry.data.get(CONF_NAME, "UREVO Treadmill")
    )
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = device
    await device.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        device: UrevoTreadmill = hass.data[DOMAIN].pop(entry.entry_id)
        await device.async_stop()
    return unload_ok
