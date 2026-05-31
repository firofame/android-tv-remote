"""
TV Launcher Recovery Script
Tries multiple methods to either open Settings or restore the launcher.
"""

import asyncio
import logging
import os
import sys

from dotenv import load_dotenv
from androidtvremote2 import (
    AndroidTVRemote,
    CannotConnect,
    ConnectionClosed,
    InvalidAuth,
)

load_dotenv()
logging.basicConfig(level=logging.INFO)
_LOGGER = logging.getLogger(__name__)

TV_HOST = os.environ.get("TV_HOST", "192.168.1.1")
CERT_FILE = os.environ.get("CERT_FILE", "./certs/tv_cert.pem")
KEY_FILE = os.environ.get("KEY_FILE", "./certs/tv_key.pem")


async def main() -> None:
    mode = sys.argv[1] if len(sys.argv) > 1 else "recover"

    remote = AndroidTVRemote(
        "TV Repair Tool",
        CERT_FILE,
        KEY_FILE,
        TV_HOST,
    )

    # Connect (certs already exist from previous pairing)
    try:
        await remote.async_connect()
        print(f">>> Connected to TV!")
        print(f">>> Device info: {remote.device_info}")
        print(f">>> TV is on: {remote.is_on}")
        print(f">>> Current app: {remote.current_app}")
    except InvalidAuth:
        print(">>> Auth failed. Need to re-pair. Run the pairing script first.")
        return
    except (CannotConnect, ConnectionClosed) as e:
        print(f">>> Cannot connect: {e}")
        return

    if mode == "recover":
        print("\n=== METHOD 1: Try various Settings key codes ===")
        for key in ["SETTINGS", "MENU", "TV_INPUT", "GUIDE", "INFO",
                     "CHANNEL_UP", "CHANNEL_DOWN", "CAPTIONS",
                     "SYSTEM_NAVIGATION_UP", "NOTIFICATION"]:
            remote.send_key_command(key)
            await asyncio.sleep(1.5)
            app = remote.current_app
            print(f"  Key {key} -> current app: {app}")
            if "settings" in app.lower() or "com.android.tv.settings" in app:
                print(f"  >>> SUCCESS! Settings opened with key: {key}")
                remote.disconnect()
                return

        # Go back to a clean state
        remote.send_key_command("HOME")
        await asyncio.sleep(1)

        print("\n=== METHOD 2: Try launching settings via deep link URLs ===")
        urls = [
            "com.android.tv.settings",
            "com.android.settings",
            "https://play.google.com/store/apps/details?id=com.google.android.apps.tv.launcherx",
        ]
        for url in urls:
            remote.send_launch_app_command(url)
            await asyncio.sleep(2)
            app = remote.current_app
            print(f"  Launch '{url}' -> current app: {app}")
            if "settings" in app.lower() or "launcherx" in app.lower():
                print(f"  >>> SUCCESS! Opened: {app}")
                remote.disconnect()
                return

        print("\n=== METHOD 3: Open Play Store page for the TV Launcher ===")
        # This should open the Play Store page for the Google TV launcher
        remote.send_launch_app_command(
            "https://play.google.com/store/apps/details?id=com.google.android.apps.tv.launcherx"
        )
        await asyncio.sleep(3)
        print(f"  Current app: {remote.current_app}")

        print("\n=== METHOD 4: Try re-enabling launcher via Play Store search ===")
        # Press HOME to go to Play Store
        remote.send_key_command("HOME")
        await asyncio.sleep(1.5)
        print(f"  After HOME: {remote.current_app}")

        # In Play Store, try to use search
        # Send text to search for the launcher
        print("  Sending search text for 'Google TV Home'...")
        # First press up a few times to reach the search bar
        for _ in range(5):
            remote.send_key_command("DPAD_UP")
            await asyncio.sleep(0.3)
        remote.send_key_command("DPAD_CENTER")  # Select search
        await asyncio.sleep(1)
        remote.send_text("Google TV Home")
        await asyncio.sleep(1)
        remote.send_key_command("DPAD_CENTER")  # Confirm search
        await asyncio.sleep(2)
        print(f"  After search: {remote.current_app}")

    elif mode == "interactive":
        print("\n>>> Interactive mode. Type commands (case preserved for launch):")
        print("    settings / home / back / menu")
        print("    up / down / left / right / enter")
        print("    power / info")
        print("    launch <pkg_or_url>  (case preserved)")
        print("    text <message>       (send text input)")
        print("    key <KEYCODE>        (send raw keycode)")
        print("    quit")

        while True:
            try:
                raw = input("\n> ").strip()
            except (EOFError, KeyboardInterrupt):
                break

            if not raw:
                continue

            cmd = raw.split()[0].lower()
            arg = raw[len(cmd):].strip()  # preserve case of argument

            if cmd == "quit" or cmd == "q":
                break
            elif cmd == "settings":
                remote.send_key_command("SETTINGS")
            elif cmd == "home":
                remote.send_key_command("HOME")
            elif cmd == "back":
                remote.send_key_command("BACK")
            elif cmd == "menu":
                remote.send_key_command("MENU")
            elif cmd == "up":
                remote.send_key_command("DPAD_UP")
            elif cmd == "down":
                remote.send_key_command("DPAD_DOWN")
            elif cmd == "left":
                remote.send_key_command("DPAD_LEFT")
            elif cmd == "right":
                remote.send_key_command("DPAD_RIGHT")
            elif cmd == "enter":
                remote.send_key_command("DPAD_CENTER")
            elif cmd == "power":
                remote.send_key_command("POWER")
            elif cmd == "launch" and arg:
                print(f">>> Launching: {arg}")
                remote.send_launch_app_command(arg)
            elif cmd == "text" and arg:
                print(f">>> Sending text: {arg}")
                remote.send_text(arg)
            elif cmd == "key" and arg:
                print(f">>> Sending key: {arg}")
                remote.send_key_command(arg)
            elif cmd == "info":
                pass
            else:
                remote.send_key_command(raw.upper())

            await asyncio.sleep(0.5)
            print(f"    [current app: {remote.current_app}]")

    remote.disconnect()
    print(">>> Disconnected.")


if __name__ == "__main__":
    asyncio.run(main())
