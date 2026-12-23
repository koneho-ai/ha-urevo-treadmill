"""UREVO SpaceWalk proprietary BLE protocol (service FFF0).

Pure protocol code with no Home Assistant dependencies, ported from the
owner's treadspan project (python/PROTOCOL.md / python/urevo.py), which
derived it from packet captures of the official app.

Metric console (URTM022, live-validated 2026-12-23): speed byte is
0.1 km/h, distance is 1 m per unit (55 units at 1.2 km/h for ~176 s),
and the checksum is sum(bytes[1:17]) XOR 0x5A -- the STX byte is not
included, contrary to earlier captures from the imperial console.
"""

from __future__ import annotations

from dataclasses import dataclass

SERVICE_UUID = "0000fff0-0000-1000-8000-00805f9b34fb"
DATA_CHAR_UUID = "0000fff1-0000-1000-8000-00805f9b34fb"  # notify
CONTROL_CHAR_UUID = "0000fff2-0000-1000-8000-00805f9b34fb"  # write
FTMS_SERVICE_UUID = "00001826-0000-1000-8000-00805f9b34fb"

STATUS_NAMES = {
    0x00: "standby",
    0x01: "starting",
    0x02: "ramping",
    0x03: "running",
    0x04: "pausing",
    0x06: "off",
    0x0A: "paused",
}
# Statuses that mean a session is alive / the belt is (about to be) moving.
ACTIVE_STATUSES = {0x01, 0x02, 0x03, 0x04}
SESSION_STATUSES = ACTIVE_STATUSES | {0x0A}


def checksum(body: bytes) -> int:
    """Checksum over the frame body (opcode through last argument)."""
    return (sum(body) & 0xFF) ^ 0x5A


# Control frames (STX ... ETX), verbatim from captures.
CMD_ARM_STREAM = bytes.fromhex("02510b03")
CMD_START_COLD = bytes.fromhex("025301000000000000000e03")
CMD_PAUSE = bytes.fromhex("02530a0703")
CMD_RESUME = bytes.fromhex("0253090603")
CMD_END_FROM_PAUSED = bytes.fromhex("0253030c03")


def cmd_set_speed(speed_kmh: float) -> bytes:
    """Set target speed frame; SS is speed in 0.1 km/h on metric consoles."""
    ss = max(0, min(255, round(speed_kmh * 10)))
    body = bytes([0x53, 0x02, ss, 0x00])
    return bytes([0x02]) + body + bytes([checksum(body), 0x03])


@dataclass
class TreadmillFrame:
    """Parsed FFF1 notification. Fields are None when the frame is short."""

    status: int
    speed_kmh: float | None = None
    duration_s: int | None = None
    calories: int | None = None
    distance_m: float | None = None
    steps: int | None = None

    @property
    def status_name(self) -> str:
        return STATUS_NAMES.get(self.status, "unknown")


def parse_frame(data: bytes) -> TreadmillFrame | None:
    """Parse an FFF1 notification, or return None if it is not data.

    19-byte frames carry the full metric set. Short 02 51 frames during
    transitions carry only status/speed. Echoes (02 53 ...) and query
    replies (02 50 / 02 40) are not data frames.
    """
    if len(data) < 4 or data[0] != 0x02 or data[1] != 0x51:
        return None
    frame = TreadmillFrame(status=data[2], speed_kmh=data[3] / 10.0)
    if len(data) >= 19:
        # Checksum is sum(bytes[1:17]) XOR 0x5A (STX excluded; verified
        # against live URTM022 frames 2026-12-23).
        if data[17] != ((sum(data[1:17]) & 0xFF) ^ 0x5A) or data[18] != 0x03:
            return None
        frame.duration_s = data[5] | (data[6] << 8)
        frame.calories = data[7]
        frame.distance_m = float(data[9] | (data[10] << 8))  # 1 m per unit
        frame.steps = data[11] | (data[12] << 8)
    return frame
