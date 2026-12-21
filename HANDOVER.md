# Handover

Python CLI (androidtvremote2) to control a Google TV and recover a broken launcher.

## Decisions (why)

- `TV_HOST` is required rather than auto-picked, to avoid controlling the wrong TV; `scan_devices.py` finds it.
- The remote is always disconnected in `finally`, so a crash never leaves a stuck session.

## Rejected options

- None recorded yet. Add them here as they come up.
