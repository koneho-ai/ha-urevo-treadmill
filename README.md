# UREVO Treadmill for Home Assistant

Local Bluetooth integration for the UREVO SpaceWalk (E1L) treadmill,
speaking the proprietary FFF0 protocol the official app uses. Metric
console assumed (URTM022: speed in 0.1 km/h, distance 0.01 km/unit —
distance unit still to be validated against the console display).

The integration connects through Home Assistant's Bluetooth stack, so
an ESPHome Bluetooth proxy (e.g.
[koneho-ai/esp32-bt-proxy](https://github.com/koneho-ai/esp32-bt-proxy))
or a local adapter in range of the mill is required. The mill accepts
one BLE central at a time: the phone app must be disconnected while
Home Assistant is connected.

## Setup

Power the mill on. Home Assistant should discover it automatically
(advertised name `URTM…`); otherwise add the integration manually and
pick it from the discovered list or enter its MAC address.

## Entities

Sensors: status, speed, session distance / duration / steps /
calories, and daily distance / duration / steps / calories (accumulated
in Home Assistant, reset at local midnight).

Binary sensors: connected, mill on, session active.

Controls: Start, Pause, Resume, End session buttons and a target-speed
number (0.6–6.0 km/h). Setting a speed from standby/paused starts or
resumes the belt first.

## Notes

- Auto-connects when the mill advertises and stays connected; idle
  disconnect is a planned refinement.
- Protocol derived from packet captures in the owner's treadspan
  project; see `custom_components/urevo_treadmill/protocol.py`.
- Not affiliated with UREVO. A treadmill is a motorised belt: test
  commands with nobody on it first.
