# 📺 Android TV Remote

A Python script to remotely control your Android/Google TV over the local network. Built with [`androidtvremote2`](https://github.com/tronikos/androidtvremote2).

## Features

- **Launcher Recovery** — Automatically tries multiple methods to open Settings or restore a broken Google TV launcher
- **Interactive Remote** — Command-line remote control with navigation, app launching, and text input

## Setup

### 1. Install dependencies

With [uv](https://docs.astral.sh/uv/) (recommended):

```bash
uv sync
```

Or with pip: `python3 -m venv .venv && .venv/bin/pip install .`

### 2. Configure

Copy the example environment file and fill in your values:

```bash
cp .env.example .env
```

Edit `.env`:

```env
TV_HOST=192.168.1.1         # Your TV's local IP address (default: 192.168.1.1)
CERT_FILE=./certs/tv_cert.pem
KEY_FILE=./certs/tv_key.pem
```

### 3. Pair with your TV

Before first use, pair with your TV. This generates the client TLS certificate
(at `CERT_FILE`/`KEY_FILE`) and asks for the code shown on the TV:

```bash
uv run python tv_remote.py pair
```

## Usage

### Scan for TV devices on your network

```bash
uv run python scan_devices.py         # scans for 10 seconds (default)
uv run python scan_devices.py 30      # scan for 30 seconds
```

This uses mDNS to discover Android TVs advertising the remote protocol. Copy the IP it finds into your `.env` file.

### Recover a broken launcher

```bash
uv run python tv_remote.py recover
```

This tries four escalating methods:

1. Sending various Settings-related key codes
2. Launching Settings/launcher via deep links
3. Opening the Play Store page for Google TV Home
4. Searching the Play Store for "Google TV Home"

### Interactive remote control

```bash
uv run python tv_remote.py interactive
# or use the shell script:
./tv_remote.sh
```

Available commands:

| Command | Action |
|---------|--------|
| `up` / `down` / `left` / `right` | D-pad navigation |
| `enter` | Select / confirm |
| `home` / `back` / `menu` | System navigation |
| `settings` | Open Settings |
| `power` | Toggle power |
| `launch <package>` | Launch an app by package name or URL |
| `text <message>` | Send text input to the TV |
| `key <KEYCODE>` | Send a raw Android keycode |
| `info` | Show device info, power and volume |
| `help` | Show the command list |
| `quit` | Exit |

Anything else is sent as a raw keycode (e.g. `volume_up`, `mute`); unknown keycodes are reported instead of crashing.

### Exit codes

`0` success · `2` config error (missing certs) · `3` connection failure/timeout · `4` auth/pairing needed.
`scan_devices.py` exits `1` when no devices are found.

## Development

```bash
uv sync
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

Tests use a fake remote and mocked zeroconf; real network sockets are blocked, so they never touch a TV.

## License

MIT
