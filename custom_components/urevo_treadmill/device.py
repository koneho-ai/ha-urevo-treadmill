"""BLE connection management for one UREVO treadmill.

Talks through Home Assistant's Bluetooth stack, so the connection is
routed via whichever adapter or ESPHome Bluetooth proxy hears the mill.
Auto-connects when the mill advertises and stays connected. A held
connection keeps the mill awake, so the user can release it (Connect /
Release buttons): while released, advertisements do not reconnect and
commands fail until Connect is pressed.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
import logging
import time

from bleak import BleakClient
from bleak_retry_connector import (
    BleakClientWithServiceCache,
    close_stale_connections_by_address,
    establish_connection,
)

from homeassistant.components import bluetooth
from homeassistant.components.bluetooth import BluetoothCallbackMatcher
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import DOMAIN, MAX_SPEED_KMH, MIN_SPEED_KMH
from .protocol import (
    ACTIVE_STATUSES,
    CMD_ARM_STREAM,
    CMD_END_FROM_PAUSED,
    CMD_PAUSE,
    CMD_RESUME,
    CMD_START_COLD,
    CONTROL_CHAR_UUID,
    DATA_CHAR_UUID,
    SESSION_STATUSES,
    TreadmillFrame,
    cmd_set_speed,
    parse_frame,
)

_LOGGER = logging.getLogger(__name__)
RECONNECT_DELAY = 30.0
CONNECT_TIMEOUT = 20.0


@dataclass
class TreadmillState:
    connected: bool = False
    status: str = "unknown"
    status_byte: int | None = None
    speed_kmh: float | None = None
    target_speed_kmh: float | None = None
    duration_s: int | None = None
    distance_m: float | None = None
    steps: int | None = None
    calories: int | None = None
    # Daily totals, accumulated from session-counter deltas.
    daily_date: str = ""
    daily_distance_m: float = 0.0
    daily_duration_s: int = 0
    daily_steps: int = 0
    daily_calories: int = 0
    last_frame_at: float = field(default=0.0)

    @property
    def mill_on(self) -> bool:
        return self.status_byte in ACTIVE_STATUSES

    @property
    def session_active(self) -> bool:
        return self.status_byte in SESSION_STATUSES


class UrevoTreadmill:
    """Owns the BLE connection and the latest treadmill state."""

    def __init__(self, hass: HomeAssistant, address: str, name: str) -> None:
        self.hass = hass
        self.address = address.upper()
        self.name = name
        self.state = TreadmillState()
        self._client: BleakClient | None = None
        self._connect_lock = asyncio.Lock()
        self._listeners: set[Callable[[], None]] = set()
        self._unregister_callback: Callable[[], None] | None = None
        self._reconnect_task: asyncio.Task | None = None
        self._intended_state = "unknown"
        self._released = False
        self._prev_counters: dict[str, float] = {}
        self._store: Store = Store(
            hass, 1, f"{DOMAIN}.{self.address.replace(':', '').lower()}.daily"
        )
        self._save_handle: asyncio.TimerHandle | None = None

    # -- lifecycle ------------------------------------------------------

    async def async_start(self) -> None:
        await self._async_load_daily()
        self._unregister_callback = bluetooth.async_register_callback(
            self.hass,
            self._advertisement_callback,
            BluetoothCallbackMatcher(address=self.address, connectable=True),
            bluetooth.BluetoothScanningMode.ACTIVE,
        )
        if bluetooth.async_ble_device_from_address(
            self.hass, self.address, connectable=True
        ):
            self.hass.async_create_task(self._async_connect())

    async def async_stop(self) -> None:
        if self._unregister_callback:
            self._unregister_callback()
            self._unregister_callback = None
        if self._reconnect_task:
            self._reconnect_task.cancel()
            self._reconnect_task = None
        await self._async_disconnect()

    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.add(listener)

        def _remove() -> None:
            self._listeners.discard(listener)

        return _remove

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    # -- connection -----------------------------------------------------

    @callback
    def _advertisement_callback(self, service_info, change) -> None:
        if (
            not self._released
            and not self.state.connected
            and not self._connect_lock.locked()
        ):
            self.hass.async_create_task(self._async_connect())

    async def _async_connect(self) -> None:
        async with self._connect_lock:
            if self._client and self._client.is_connected:
                return
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            )
            if ble_device is None:
                _LOGGER.debug("%s not seen by any connectable adapter", self.address)
                return
            try:
                await close_stale_connections_by_address(self.address)
                client = await establish_connection(
                    BleakClientWithServiceCache,
                    ble_device,
                    self.name,
                    disconnected_callback=self._on_disconnect,
                    ble_device_callback=lambda: bluetooth.async_ble_device_from_address(
                        self.hass, self.address, connectable=True
                    ),
                    timeout=CONNECT_TIMEOUT,
                )
                await client.start_notify(DATA_CHAR_UUID, self._on_notify)
                await client.write_gatt_char(
                    CONTROL_CHAR_UUID, CMD_ARM_STREAM, response=False
                )
            except Exception as err:  # noqa: BLE001 - reconnect handles it
                _LOGGER.warning("Failed to connect to %s: %s", self.address, err)
                self._schedule_reconnect()
                return
            self._client = client
            self.state.connected = True
            _LOGGER.info("Connected to treadmill %s", self.address)
            self._notify()

    async def _async_disconnect(self) -> None:
        client, self._client = self._client, None
        self.state.connected = False
        if client and client.is_connected:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
        self._notify()

    @callback
    def _on_disconnect(self, _client: BleakClient) -> None:
        self._client = None
        self.state.connected = False
        self._intended_state = "unknown"
        _LOGGER.info("Treadmill %s disconnected", self.address)
        self._notify()
        if not self._released:
            self._schedule_reconnect()

    def _schedule_reconnect(self) -> None:
        if self._reconnect_task and not self._reconnect_task.done():
            return

        async def _later() -> None:
            await asyncio.sleep(RECONNECT_DELAY)
            if self._released:
                return
            # Only retry if an adapter/proxy can currently hear the mill.
            if bluetooth.async_ble_device_from_address(
                self.hass, self.address, connectable=True
            ):
                await self._async_connect()

        self._reconnect_task = self.hass.async_create_task(_later())

    async def async_connect(self) -> None:
        """Connect (button): clears a previous release."""
        self._released = False
        await self._async_connect()

    async def async_release(self) -> None:
        """Release (button): disconnect and stay disconnected.

        A held BLE connection keeps the mill out of power saving, so
        releasing lets it sleep and frees it for the phone app. No
        auto-reconnect from advertisements until Connect is pressed.
        """
        self._released = True
        if self._reconnect_task:
            self._reconnect_task.cancel()
            self._reconnect_task = None
        await self._async_disconnect()

    async def async_toggle_connection(self) -> None:
        """Toggle: release if connected/connecting, connect if released."""
        if self.state.connected or not self._released:
            await self.async_release()
        else:
            await self.async_connect()

    async def _async_ensure_connected(self) -> BleakClient:
        if self._released:
            raise ConnectionError(
                "Treadmill connection is released; press Connect first"
            )
        if self._client and self._client.is_connected:
            return self._client
        await self._async_connect()
        if not (self._client and self._client.is_connected):
            raise ConnectionError(
                f"Treadmill {self.address} is not reachable via Bluetooth"
            )
        return self._client

    # -- data -----------------------------------------------------------

    @callback
    def _on_notify(self, _sender, data: bytearray) -> None:
        _LOGGER.debug("FFF1 notification: %s", bytes(data).hex(" "))
        frame = parse_frame(bytes(data))
        if frame is None:
            _LOGGER.debug("Unparsed FFF1 frame (%d bytes)", len(data))
            return
        self._apply_frame(frame)
        self._notify()

    def _apply_frame(self, frame: TreadmillFrame) -> None:
        state = self.state
        state.status = frame.status_name
        state.status_byte = frame.status
        state.last_frame_at = time.monotonic()
        if frame.speed_kmh is not None:
            state.speed_kmh = frame.speed_kmh
        if frame.duration_s is None:
            return  # short frame: status/speed only
        state.duration_s = frame.duration_s
        state.distance_m = frame.distance_m
        state.steps = frame.steps
        state.calories = frame.calories
        self._accumulate_daily(frame)

    def _accumulate_daily(self, frame: TreadmillFrame) -> None:
        today = dt_util.now().date().isoformat()
        state = self.state
        if state.daily_date != today:
            state.daily_date = today
            state.daily_distance_m = 0.0
            state.daily_duration_s = 0
            state.daily_steps = 0
            state.daily_calories = 0
            self._prev_counters = {}
        counters = {
            "distance_m": frame.distance_m or 0.0,
            "duration_s": float(frame.duration_s or 0),
            "steps": float(frame.steps or 0),
            "calories": float(frame.calories or 0),
        }
        changed = False
        for key, value in counters.items():
            prev = self._prev_counters.get(key)
            if prev is not None:
                # Counter reset (new session) counts from zero.
                delta = value - prev if value >= prev else value
                if delta > 0:
                    changed = True
                    if key == "distance_m":
                        state.daily_distance_m += delta
                    elif key == "duration_s":
                        state.daily_duration_s += int(delta)
                    elif key == "steps":
                        state.daily_steps += int(delta)
                    elif key == "calories":
                        state.daily_calories += int(delta)
            self._prev_counters[key] = value
        if changed:
            self._schedule_save()

    async def _async_load_daily(self) -> None:
        data = await self._store.async_load()
        today = dt_util.now().date().isoformat()
        self.state.daily_date = today
        if data and data.get("date") == today:
            self.state.daily_distance_m = data.get("distance_m", 0.0)
            self.state.daily_duration_s = data.get("duration_s", 0)
            self.state.daily_steps = data.get("steps", 0)
            self.state.daily_calories = data.get("calories", 0)

    def _schedule_save(self) -> None:
        if self._save_handle:
            self._save_handle.cancel()
        self._save_handle = self.hass.loop.call_later(
            30.0, lambda: self.hass.async_create_task(self._async_save_daily())
        )

    async def _async_save_daily(self) -> None:
        state = self.state
        await self._store.async_save(
            {
                "date": state.daily_date,
                "distance_m": state.daily_distance_m,
                "duration_s": state.daily_duration_s,
                "steps": state.daily_steps,
                "calories": state.daily_calories,
            }
        )

    # -- commands ---------------------------------------------------------

    async def _async_write(self, payload: bytes) -> None:
        client = await self._async_ensure_connected()
        await client.write_gatt_char(CONTROL_CHAR_UUID, payload, response=False)

    async def async_start_belt(self) -> None:
        """Start from cold, or resume if a session is paused."""
        if self.state.status_byte == 0x0A or self._intended_state == "paused":
            await self.async_resume()
            return
        await self._async_write(CMD_START_COLD)
        self._intended_state = "running"

    async def async_toggle_start_pause(self) -> None:
        """Pause if running/ramping, resume if paused, start if idle."""
        if self.state.status_byte == 0x0A or self._intended_state == "paused":
            await self.async_resume()
        elif self.state.status_byte in ACTIVE_STATUSES:
            await self.async_pause()
        else:
            await self.async_start_belt()

    async def async_pause(self) -> None:
        await self._async_write(CMD_PAUSE)
        self._intended_state = "paused"

    async def async_resume(self) -> None:
        await self._async_write(CMD_RESUME)
        self._intended_state = "running"

    async def async_end_session(self) -> None:
        """End the session: pause first if running, then end-from-paused."""
        if self.state.status_byte in ACTIVE_STATUSES:
            await self.async_pause()
            # Give the belt time to reach PAUSED before ending.
            for _ in range(20):
                await asyncio.sleep(0.5)
                if self.state.status_byte == 0x0A:
                    break
        await self._async_write(CMD_END_FROM_PAUSED)
        self._intended_state = "unknown"

    async def async_set_speed(self, speed_kmh: float) -> None:
        speed = max(MIN_SPEED_KMH, min(MAX_SPEED_KMH, speed_kmh))
        # Set-speed alone is a no-op from standby/paused: start/resume first.
        if self.state.status_byte == 0x0A or self._intended_state == "paused":
            await self.async_resume()
            await asyncio.sleep(0.2)
        elif self.state.status_byte not in SESSION_STATUSES:
            await self.async_start_belt()
            await asyncio.sleep(0.2)
        await self._async_write(cmd_set_speed(speed))
        self.state.target_speed_kmh = speed
        self._notify()
