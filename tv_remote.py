"""
TV Launcher Recovery Script
Tries multiple methods to either open Settings or restore the launcher,
and offers an interactive command-line remote.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

from androidtvremote2 import (
    AndroidTVRemote,
    CannotConnect,
    ConnectionClosed,
    InvalidAuth,
)
from dotenv import load_dotenv

_LOGGER = logging.getLogger(__name__)

CLIENT_NAME = "TV Repair Tool"
CONNECT_TIMEOUT = 15.0
LAUNCHER_URL = "https://play.google.com/store/apps/details?id=com.google.android.apps.tv.launcherx"

RECOVER_KEYS = [
    "SETTINGS",
    "MENU",
    "TV_INPUT",
    "GUIDE",
    "INFO",
    "CHANNEL_UP",
    "CHANNEL_DOWN",
    "CAPTIONS",
    "SYSTEM_NAVIGATION_UP",
    "NOTIFICATION",
]
RECOVER_LAUNCH_TARGETS = [
    "com.android.tv.settings",
    "com.android.settings",
    LAUNCHER_URL,
]

# Interactive command -> Android key code
KEY_ALIASES = {
    "settings": "SETTINGS",
    "home": "HOME",
    "back": "BACK",
    "menu": "MENU",
    "up": "DPAD_UP",
    "down": "DPAD_DOWN",
    "left": "DPAD_LEFT",
    "right": "DPAD_RIGHT",
    "enter": "DPAD_CENTER",
    "power": "POWER",
}

EXIT_OK = 0
EXIT_CONFIG = 2
EXIT_CONNECT = 3
EXIT_AUTH = 4

Sleep = Callable[[float], Awaitable[None]]
InputFn = Callable[[str], str]


@dataclass(frozen=True)
class Config:
    host: str
    cert_file: str
    key_file: str


def load_config(env: dict[str, str] | None = None) -> Config:
    """Read configuration from the environment (and .env if present)."""
    if env is None:
        load_dotenv()
        env = dict(os.environ)
    return Config(
        host=env.get("TV_HOST", "").strip(),
        cert_file=(env.get("CERT_FILE") or "").strip() or "./certs/tv_cert.pem",
        key_file=(env.get("KEY_FILE") or "").strip() or "./certs/tv_key.pem",
    )


def validate_config(config: Config, *, need_certs: bool = True) -> list[str]:
    """Return a list of human-readable configuration problems."""
    problems = []
    if not config.host:
        problems.append("TV_HOST is not set (copy .env.example to .env and set your TV's IP).")
    if need_certs:
        for label, path in (("CERT_FILE", config.cert_file), ("KEY_FILE", config.key_file)):
            if not Path(path).is_file():
                problems.append(f"{label} not found: {path} (run `tv_remote.py pair` first).")
    return problems


def make_remote(config: Config) -> AndroidTVRemote:
    return AndroidTVRemote(CLIENT_NAME, config.cert_file, config.key_file, config.host)


def _app_matches(app: str | None, *needles: str) -> bool:
    app = (app or "").lower()
    return any(n in app for n in needles)


def safe_send(action: Callable[..., None], *args: str) -> bool:
    """Call a remote send_* method, reporting errors instead of crashing."""
    try:
        action(*args)
    except ValueError as e:
        print(f"  !! Invalid command {args!r}: {e}")
        return False
    except ConnectionClosed as e:
        print(f"  !! Connection closed: {e}")
        raise
    except (CannotConnect, OSError, RuntimeError) as e:
        # A dying transport can surface as any of these on write; treat it as
        # a lost connection instead of crashing with a traceback.
        print(f"  !! Connection lost: {e or type(e).__name__}")
        raise
    return True


async def connect(remote: AndroidTVRemote, timeout: float = CONNECT_TIMEOUT) -> int:
    """Connect to the TV. Returns an exit code (EXIT_OK on success)."""
    try:
        await asyncio.wait_for(remote.async_connect(), timeout)
    except InvalidAuth:
        print(">>> Auth failed. Re-pair with: python3 tv_remote.py pair")
        return EXIT_AUTH
    except TimeoutError:
        print(f">>> Timed out after {timeout:g}s connecting to the TV.")
        return EXIT_CONNECT
    except (CannotConnect, ConnectionClosed, OSError) as e:
        print(f">>> Cannot connect: {e or type(e).__name__}")
        return EXIT_CONNECT
    print(">>> Connected to TV!")
    print(f">>> Device info: {remote.device_info}")
    print(f">>> TV is on: {remote.is_on}")
    print(f">>> Current app: {remote.current_app}")
    return EXIT_OK


async def run_recover(remote: AndroidTVRemote, sleep: Sleep = asyncio.sleep) -> bool:
    """Try escalating methods to open Settings or restore the launcher.

    Returns True if Settings/launcher was confirmed open.
    """
    print("\n=== METHOD 1: Try various Settings key codes ===")
    for key in RECOVER_KEYS:
        safe_send(remote.send_key_command, key)
        await sleep(1.5)
        app = remote.current_app
        print(f"  Key {key} -> current app: {app}")
        if _app_matches(app, "settings"):
            print(f"  >>> SUCCESS! Settings opened with key: {key}")
            return True

    # Go back to a clean state
    safe_send(remote.send_key_command, "HOME")
    await sleep(1)

    print("\n=== METHOD 2: Try launching settings via deep link URLs ===")
    for url in RECOVER_LAUNCH_TARGETS:
        safe_send(remote.send_launch_app_command, url)
        await sleep(2)
        app = remote.current_app
        print(f"  Launch '{url}' -> current app: {app}")
        if _app_matches(app, "settings", "launcherx"):
            print(f"  >>> SUCCESS! Opened: {app}")
            return True

    print("\n=== METHOD 3: Open Play Store page for the TV Launcher ===")
    safe_send(remote.send_launch_app_command, LAUNCHER_URL)
    await sleep(3)
    print(f"  Current app: {remote.current_app}")

    print("\n=== METHOD 4: Try re-enabling launcher via Play Store search ===")
    safe_send(remote.send_key_command, "HOME")
    await sleep(1.5)
    print(f"  After HOME: {remote.current_app}")

    print("  Sending search text for 'Google TV Home'...")
    # Press up a few times to reach the search bar
    for _ in range(5):
        safe_send(remote.send_key_command, "DPAD_UP")
        await sleep(0.3)
    safe_send(remote.send_key_command, "DPAD_CENTER")  # Select search
    await sleep(1)
    safe_send(remote.send_text, "Google TV Home")
    await sleep(1)
    safe_send(remote.send_key_command, "DPAD_CENTER")  # Confirm search
    await sleep(2)
    print(f"  After search: {remote.current_app}")
    return False


INTERACTIVE_HELP = """
>>> Interactive mode. Type commands (case preserved for launch):
    settings / home / back / menu
    up / down / left / right / enter
    power / info
    launch <pkg_or_url>  (case preserved)
    text <message>       (send text input)
    key <KEYCODE>        (send raw keycode)
    help / quit"""


def handle_command(remote: AndroidTVRemote, raw: str) -> bool | None:
    """Execute one interactive command.

    Returns None to quit, True if something was sent to the TV, False otherwise.
    """
    raw = raw.strip()
    if not raw:
        return False
    parts = raw.split(None, 1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""  # preserve case of argument

    if cmd in ("quit", "q", "exit"):
        return None
    if cmd in ("help", "?"):
        print(INTERACTIVE_HELP)
        return False
    if cmd == "info":
        print(f"    device: {remote.device_info}")
        print(f"    on: {remote.is_on}  volume: {remote.volume_info}")
        return False
    if cmd in KEY_ALIASES:
        if arg:
            print(f"  !! '{cmd}' takes no argument (try 'key <KEYCODE>' for raw keycodes)")
            return False
        return safe_send(remote.send_key_command, KEY_ALIASES[cmd])
    if cmd == "launch" and arg:
        print(f">>> Launching: {arg}")
        return safe_send(remote.send_launch_app_command, arg)
    if cmd == "text" and arg:
        print(f">>> Sending text: {arg}")
        return safe_send(remote.send_text, arg)
    if cmd == "key" and arg:
        print(f">>> Sending key: {arg}")
        return safe_send(remote.send_key_command, arg.upper())
    if cmd in ("launch", "text", "key"):
        print(f"  !! Usage: {cmd} <argument>")
        return False
    # Fall back to treating the input as a raw keycode (e.g. VOLUME_UP)
    return safe_send(remote.send_key_command, raw.upper())


async def run_interactive(
    remote: AndroidTVRemote,
    input_fn: InputFn = input,
    sleep: Sleep = asyncio.sleep,
) -> None:
    print(INTERACTIVE_HELP)
    while True:
        try:
            raw = await asyncio.to_thread(input_fn, "\n> ")
        except (EOFError, KeyboardInterrupt):
            break
        try:
            result = handle_command(remote, raw)
        except ConnectionClosed:
            break
        if result is None:
            break
        if result:
            await sleep(0.5)
            print(f"    [current app: {remote.current_app}]")


async def run_pair(remote: AndroidTVRemote, config: Config, input_fn: InputFn = input) -> int:
    """Generate client certs if needed and pair with the TV using the on-screen code."""
    for path in (config.cert_file, config.key_file):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    if await remote.async_generate_cert_if_missing():
        print(">>> Generated new client certificate.")
    try:
        name, mac = await remote.async_get_name_and_mac()
        print(f">>> Pairing with {name} ({mac})")
        await remote.async_start_pairing()
        while True:
            code = (await asyncio.to_thread(input_fn, "Enter the code shown on the TV: ")).strip()
            try:
                await remote.async_finish_pairing(code)
                break
            except (InvalidAuth, ValueError) as e:
                print(f">>> Pairing code rejected ({e or 'wrong code'}). A new code will be shown.")
                await remote.async_start_pairing()
    except (CannotConnect, ConnectionClosed, OSError) as e:
        print(f">>> Pairing failed: {e or type(e).__name__}")
        return EXIT_CONNECT
    except (EOFError, KeyboardInterrupt):
        print("\n>>> Pairing cancelled.")
        return EXIT_AUTH
    print(">>> Paired successfully!")
    return EXIT_OK


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Android TV remote & launcher recovery.")
    parser.add_argument(
        "mode",
        nargs="?",
        default="recover",
        choices=["recover", "interactive", "pair"],
        help="what to do (default: recover)",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    return parser.parse_args(argv)


async def async_main(
    argv: list[str] | None = None,
    config: Config | None = None,
    remote_factory: Callable[[Config], AndroidTVRemote] = make_remote,
) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.WARNING)
    config = config or load_config()

    problems = validate_config(config, need_certs=args.mode != "pair")
    if problems:
        for p in problems:
            print(f">>> Config error: {p}", file=sys.stderr)
        return EXIT_CONFIG

    remote = remote_factory(config)
    try:
        if args.mode == "pair":
            return await run_pair(remote, config)

        code = await connect(remote)
        if code != EXIT_OK:
            return code
        try:
            if args.mode == "recover":
                await run_recover(remote)
            else:
                await run_interactive(remote)
        except (CannotConnect, ConnectionClosed, OSError, RuntimeError):
            print(">>> Lost connection to the TV.")
            return EXIT_CONNECT
        print(">>> Disconnected.")
        return EXIT_OK
    finally:
        # Also on failed/timed-out connects and pairing, so no half-open socket is left.
        remote.disconnect()


def main() -> None:
    try:
        sys.exit(asyncio.run(async_main()))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
