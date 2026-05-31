# 📺 Android TV Remote

A Python script to remotely control your Android/Google TV over the local network. Built with [`androidtvremote2`](https://github.com/tronikos/androidtvremote2).

## Features

- **Launcher Recovery** — Automatically tries multiple methods to open Settings or restore a broken Google TV launcher
- **Interactive Remote** — Command-line remote control with navigation, app launching, and text input

## Setup

### 1. Install dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure

Copy the example environment file and fill in your values:

```bash
cp .env.example .env
```

Edit `.env`:

```env
TV_HOST=192.168.1.100       # Your TV's local IP address
CERT_FILE=./certs/tv_cert.pem
KEY_FILE=./certs/tv_key.pem
```

### 3. Pair with your TV

Before first use, you need to pair with your TV to generate TLS certificates. Follow the [androidtvremote2 pairing instructions](https://github.com/tronikos/androidtvremote2#pairing) to generate your `.pem` files, then place them in the `certs/` directory (or wherever your `.env` points to).

## Usage

### Scan for TV devices on your network

```bash
python3 scan_devices.py         # scans for 10 seconds (default)
python3 scan_devices.py 30      # scan for 30 seconds
```

This uses mDNS to discover Android TVs advertising the remote protocol. Copy the IP it finds into your `.env` file.

### Recover a broken launcher

```bash
python3 tv_remote.py recover
```

This tries four escalating methods:

1. Sending various Settings-related key codes
2. Launching Settings/launcher via deep links
3. Opening the Play Store page for Google TV Home
4. Searching the Play Store for "Google TV Home"

### Interactive remote control

```bash
python3 tv_remote.py interactive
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
| `quit` | Exit |

## License

MIT
