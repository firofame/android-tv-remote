"""
Android TV Device Scanner
Discovers Android TV devices on the local network using mDNS (Zeroconf).
"""

import asyncio
import signal
import sys
from zeroconf import IPVersion, ServiceStateChange
from zeroconf.asyncio import AsyncServiceBrowser, AsyncServiceInfo, AsyncZeroconf

# Android TV Remote protocol v2 service type
SERVICE_TYPE = "_androidtvremote2._tcp.local."

discovered = {}


def on_service_state_change(
    zeroconf, service_type, name, state_change: ServiceStateChange
):
    """Callback when a service is found or removed."""
    if state_change == ServiceStateChange.Added:
        asyncio.ensure_future(resolve_service(zeroconf, service_type, name))
    elif state_change == ServiceStateChange.Removed:
        if name in discovered:
            print(f"  ✗ Device went offline: {discovered[name]['name']}")
            del discovered[name]


async def resolve_service(zeroconf, service_type, name):
    """Resolve a discovered service to get IP and port info."""
    info = AsyncServiceInfo(service_type, name)
    await info.async_request(zeroconf, 3000)

    if info.parsed_addresses():
        ip = info.parsed_addresses()[0]
        port = info.port
        device_name = info.server.rstrip(".")
        properties = {}
        if info.properties:
            properties = {
                k.decode("utf-8", errors="replace"): v.decode("utf-8", errors="replace")
                for k, v in info.properties.items()
            }

        discovered[name] = {
            "name": device_name,
            "ip": ip,
            "port": port,
            "properties": properties,
        }

        print(f"\n  ✓ Found device:")
        print(f"    Name : {device_name}")
        print(f"    IP   : {ip}")
        print(f"    Port : {port}")
        if properties:
            for k, v in properties.items():
                print(f"    {k:5}: {v}")


async def scan(timeout: int = 10):
    """Scan for Android TV devices on the network."""
    print(f"🔍 Scanning for Android TV devices ({timeout}s)...\n")

    azc = AsyncZeroconf(ip_version=IPVersion.V4Only)
    browser = AsyncServiceBrowser(
        azc.zeroconf, SERVICE_TYPE, handlers=[on_service_state_change]
    )

    # Wait for the scan duration
    await asyncio.sleep(timeout)

    await browser.async_cancel()
    await azc.async_close()

    # Summary
    print("\n" + "=" * 50)
    if discovered:
        print(f"📺 Found {len(discovered)} device(s):\n")
        for i, (_, dev) in enumerate(discovered.items(), 1):
            print(f"  {i}. {dev['name']}")
            print(f"     IP: {dev['ip']}  Port: {dev['port']}")
        print(f"\nSet TV_HOST in your .env to the IP above to connect.")
    else:
        print("❌ No Android TV devices found.")
        print("   Make sure your TV is on and connected to the same network.")
    print("=" * 50)

    return discovered


def main():
    timeout = 10
    if len(sys.argv) > 1:
        try:
            timeout = int(sys.argv[1])
        except ValueError:
            print(f"Usage: {sys.argv[0]} [timeout_seconds]")
            sys.exit(1)

    asyncio.run(scan(timeout))


if __name__ == "__main__":
    main()
