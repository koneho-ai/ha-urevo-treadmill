"""Buttons for the UREVO treadmill integration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .device import UrevoTreadmill
from .entity import UrevoEntity

BUTTONS: tuple[tuple[str, str, Callable[[UrevoTreadmill], Awaitable[None]]], ...] = (
    ("start", "mdi:play", lambda d: d.async_start_belt()),
    ("pause", "mdi:pause", lambda d: d.async_pause()),
    ("resume", "mdi:play-pause", lambda d: d.async_resume()),
    ("end_session", "mdi:stop", lambda d: d.async_end_session()),
    ("start_pause", "mdi:play-pause", lambda d: d.async_toggle_start_pause()),
    ("connect", "mdi:bluetooth-connect", lambda d: d.async_connect()),
    ("release", "mdi:bluetooth-off", lambda d: d.async_release()),
    ("toggle_connection", "mdi:bluetooth", lambda d: d.async_toggle_connection()),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    device: UrevoTreadmill = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        UrevoButton(device, key, icon, action) for key, icon, action in BUTTONS
    )


class UrevoButton(UrevoEntity, ButtonEntity):
    def __init__(
        self,
        device: UrevoTreadmill,
        key: str,
        icon: str,
        action: Callable[[UrevoTreadmill], Awaitable[None]],
    ) -> None:
        super().__init__(device, key)
        self._attr_translation_key = key
        self._attr_icon = icon
        self._action = action

    async def async_press(self) -> None:
        await self._action(self._device)
