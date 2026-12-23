"""Protocol tests; run with plain pytest, no Home Assistant needed."""

import importlib.util
from pathlib import Path
import sys

spec = importlib.util.spec_from_file_location(
    "protocol",
    Path(__file__).parent.parent
    / "custom_components"
    / "urevo_treadmill"
    / "protocol.py",
)
protocol = importlib.util.module_from_spec(spec)
sys.modules["protocol"] = protocol
spec.loader.exec_module(protocol)


def make_frame(status=0x03, speed=30, duration=600, calories=10, distance=50, steps=1000):
    body = bytearray(17)
    body[0] = 0x02
    body[1] = 0x51
    body[2] = status
    body[3] = speed
    body[5:7] = duration.to_bytes(2, "little")
    body[7] = calories
    body[9:11] = distance.to_bytes(2, "little")
    body[11:13] = steps.to_bytes(2, "little")
    ck = (sum(body[1:]) & 0xFF) ^ 0x5A  # STX excluded (live URTM022)
    return bytes(body) + bytes([ck, 0x03])


def test_parse_full_frame():
    frame = protocol.parse_frame(make_frame())
    assert frame.status_name == "running"
    assert frame.speed_kmh == 3.0
    assert frame.duration_s == 600
    assert frame.calories == 10
    assert frame.distance_m == 50.0  # 1 m/unit
    assert frame.steps == 1000


def test_parse_short_frame():
    frame = protocol.parse_frame(bytes.fromhex("025100000903"))
    assert frame.status_name == "standby"
    assert frame.speed_kmh == 0.0
    assert frame.steps is None


def test_reject_echo_and_bad_checksum():
    assert protocol.parse_frame(bytes.fromhex("02530a0703")) is None
    bad = bytearray(make_frame())
    bad[17] ^= 0xFF
    assert protocol.parse_frame(bytes(bad)) is None


def test_set_speed_frames_match_captures():
    # Verified examples from PROTOCOL.md (SS -> CK).
    assert protocol.cmd_set_speed(0.6) == bytes.fromhex("02530206000103")
    assert protocol.cmd_set_speed(0.8) == bytes.fromhex("02530208000703")
    assert protocol.cmd_set_speed(0.9) == bytes.fromhex("02530209000403")


def test_parse_live_urtm022_frame():
    # Captured live 2026-12-23: running, 1.2 km/h, 176 s, 6 kcal, 55 m.
    frame = protocol.parse_frame(
        bytes.fromhex("0251030c00b0000600370000000004000e0503")
    )
    assert frame.status_name == "running"
    assert frame.speed_kmh == 1.2
    assert frame.duration_s == 176
    assert frame.calories == 6
    assert frame.distance_m == 55.0
