"""
Android TV Device Scanner
Discovers Android TV devices on the local network using mDNS (Zeroconf).
"""

from __future__ import annotations

import argparse
import asyncio
import math
import sys

from zeroconf import IPVersion, ServiceStateChange
from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

# Android TV Remote protocol v2 service type
SERVICE_TYPE = "_androidtvremote2._tcp.local."
RESOLVE_TIMEOUT_MS = 3000


def decode_properties(raw: dict[bytes, bytes | None] | None) -> dict[str, str]:
    """Decode mDNS TXT record properties; values may be None."""
    if not raw:
        return {}
    return {
        k.decode("utf-8", errors="replace"): (v or b"").decode("utf-8", errors="replace")
        for k, v in raw.items()
    }


class Scanner:
    """Collects Android TV devices announced via mDNS."""

    def __init__(self) -> None:
        self.discovered: dict[str, dict] = {}
        self._tasks: set[asyncio.Task] = set()

    def on_service_state_change(
        self, zeroconf, service_type: str, name: str, state_change: ServiceStateChange
    ) -> None:
        """Callback when a service is found or removed."""
        if state_change == ServiceStateChange.Added:
            task = asyncio.ensure_future(self.resolve_service(zeroconf, service_type, name))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)
        elif state_change == ServiceStateChange.Removed:
            dev = self.discovered.pop(name, None)
            if dev:
                print(f"  ✗ Device went offline: {dev['name']}")

    async def resolve_service(self, zeroconf, service_type: str, name: str) -> dict | None:
        """Resolve a discovered service to get IP and port info."""
        info = AsyncServiceInfo(service_type, name)
        try:
            await info.async_request(zeroconf, RESOLVE_TIMEOUT_MS)
        except Exception as e:  # noqa: BLE001 - never let one bad device kill the scan
            print(f"  ! Could not resolve {name}: {e}")
            return None

        addresses = info.parsed_addresses()
        if not addresses:
            return None

        device = {
            "name": (info.server or name).rstrip("."),
            "ip": addresses[0],
            "port": info.port,
            "properties": decode_properties(info.properties),
        }
        self.discovered[name] = device

        print("\n  ✓ Found device:")
        print(f"    Name : {device['name']}")
        print(f"    IP   : {device['ip']}")
        print(f"    Port : {device['port']}")
        for k, v in device["properties"].items():
            print(f"    {k:5}: {v}")
        return device

    async def wait_pending(self) -> None:
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)


def print_summary(discovered: dict[str, dict]) -> None:
    print("\n" + "=" * 50)
    if discovered:
        print(f"📺 Found {len(discovered)} device(s):\n")
        for i, dev in enumerate(discovered.values(), 1):
            print(f"  {i}. {dev['name']}")
            print(f"     IP: {dev['ip']}  Port: {dev['port']}")
        print("\nSet TV_HOST in your .env to the IP above to connect.")
    else:
        print("❌ No Android TV devices found.")
        print("   Make sure your TV is on and connected to the same network.")
    print("=" * 50)


async def scan(timeout: float = 10) -> dict[str, dict]:
    """Scan for Android TV devices on the network."""
    print(f"🔍 Scanning for Android TV devices ({timeout:g}s)...\n")

    scanner = Scanner()
    azc = AsyncZeroconf(ip_version=IPVersion.V4Only)
    browser = AsyncServiceBrowser(
        azc.zeroconf, SERVICE_TYPE, handlers=[scanner.on_service_state_change]
    )
    try:
        await asyncio.sleep(timeout)
        await scanner.wait_pending()
    finally:
        await browser.async_cancel()
        await azc.async_close()

    print_summary(scanner.discovered)
    return scanner.discovered


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Discover Android TVs via mDNS.")
    parser.add_argument(
        "timeout", nargs="?", type=float, default=10, help="scan duration in seconds (default 10)"
    )
    args = parser.parse_args(argv)
    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("timeout must be a positive finite number")
    return args


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    try:
        found = asyncio.run(scan(args.timeout))
    except KeyboardInterrupt:
        sys.exit(130)
    except OSError as e:
        print(f"❌ Network error while scanning: {e}", file=sys.stderr)
        sys.exit(1)
    sys.exit(0 if found else 1)


if __name__ == "__main__":
    main()
