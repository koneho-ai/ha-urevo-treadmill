"""Config flow: Bluetooth discovery, pick-from-list, or manual MAC."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothServiceInfoBleak
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector

from .const import CONF_ADDRESS, CONF_NAME, DOMAIN
from .protocol import FTMS_SERVICE_UUID, SERVICE_UUID

MAC_RE = re.compile(r"^([0-9A-Fa-f]{2}[:-]){5}[0-9A-Fa-f]{2}$")


def _is_treadmill(info: BluetoothServiceInfoBleak) -> bool:
    name = (info.name or "").upper()
    uuids = {str(u).lower() for u in info.service_uuids}
    return name.startswith("URTM") or SERVICE_UUID in uuids or (
        FTMS_SERVICE_UUID in uuids and name.startswith("URTM")
    )


class UrevoTreadmillConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._discovery: BluetoothServiceInfoBleak | None = None

    async def async_step_bluetooth(
        self, discovery_info: BluetoothServiceInfoBleak
    ) -> ConfigFlowResult:
        await self.async_set_unique_id(discovery_info.address.upper())
        self._abort_if_unique_id_configured()
        self._discovery = discovery_info
        self.context["title_placeholders"] = {
            "name": discovery_info.name or discovery_info.address
        }
        return await self.async_step_bluetooth_confirm()

    async def async_step_bluetooth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        assert self._discovery is not None
        if user_input is not None:
            return self._create_entry(
                self._discovery.address, self._discovery.name or "UREVO Treadmill"
            )
        return self.async_show_form(
            step_id="bluetooth_confirm",
            description_placeholders={
                "name": self._discovery.name or self._discovery.address,
                "address": self._discovery.address,
            },
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        discovered = {
            info.address.upper(): f"{info.name or 'UREVO'} ({info.address})"
            for info in bluetooth.async_discovered_service_info(
                self.hass, connectable=True
            )
            if _is_treadmill(info)
        }
        if user_input is not None:
            address = (user_input.get(CONF_ADDRESS) or "").strip().upper()
            if not MAC_RE.match(address):
                errors[CONF_ADDRESS] = "invalid_address"
            else:
                await self.async_set_unique_id(address)
                self._abort_if_unique_id_configured()
                name = discovered.get(address, "UREVO Treadmill").rsplit(" (", 1)[0]
                return self._create_entry(address, name)
        if discovered:
            schema = vol.Schema(
                {
                    vol.Required(CONF_ADDRESS): selector.SelectSelector(
                        selector.SelectSelectorConfig(
                            options=[
                                selector.SelectOptionDict(value=addr, label=label)
                                for addr, label in discovered.items()
                            ]
                        )
                    )
                }
            )
        else:
            schema = vol.Schema({vol.Required(CONF_ADDRESS): str})
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    def _create_entry(self, address: str, name: str) -> ConfigFlowResult:
        return self.async_create_entry(
            title=name,
            data={CONF_ADDRESS: address.upper(), CONF_NAME: name},
        )
