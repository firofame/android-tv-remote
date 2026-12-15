import asyncio
from unittest.mock import AsyncMock, MagicMock

import pytest
from zeroconf import ServiceStateChange

import scan_devices as sd

NAME = "Living Room._androidtvremote2._tcp.local."


def test_decode_properties_handles_none_values():
    assert sd.decode_properties({b"bt": b"AA:BB", b"flag": None, b"\xff": b"x"}) == {
        "bt": "AA:BB",
        "flag": "",
        "�": "x",
    }
    assert sd.decode_properties(None) == {}


def fake_info(addresses=("192.168.1.50",), server="tv.local.", props=None, exc=None):
    info = MagicMock()
    info.async_request = AsyncMock(side_effect=exc)
    info.parsed_addresses.return_value = list(addresses)
    info.server = server
    info.port = 6466
    info.properties = props or {b"bt": b"AA"}
    return info


async def test_resolve_service_records_device(monkeypatch, capsys):
    monkeypatch.setattr(sd, "AsyncServiceInfo", lambda *a: fake_info())
    scanner = sd.Scanner()
    dev = await scanner.resolve_service(None, sd.SERVICE_TYPE, NAME)
    assert dev == {
        "name": "tv.local",
        "ip": "192.168.1.50",
        "port": 6466,
        "properties": {"bt": "AA"},
    }
    assert scanner.discovered[NAME] == dev
    assert "192.168.1.50" in capsys.readouterr().out


async def test_resolve_service_no_address(monkeypatch):
    monkeypatch.setattr(sd, "AsyncServiceInfo", lambda *a: fake_info(addresses=()))
    scanner = sd.Scanner()
    assert await scanner.resolve_service(None, sd.SERVICE_TYPE, NAME) is None
    assert scanner.discovered == {}


async def test_resolve_service_error_is_reported(monkeypatch, capsys):
    monkeypatch.setattr(sd, "AsyncServiceInfo", lambda *a: fake_info(exc=OSError("boom")))
    scanner = sd.Scanner()
    assert await scanner.resolve_service(None, sd.SERVICE_TYPE, NAME) is None
    assert "Could not resolve" in capsys.readouterr().out


async def test_state_change_add_then_remove(monkeypatch, capsys):
    monkeypatch.setattr(sd, "AsyncServiceInfo", lambda *a: fake_info(server=None))
    scanner = sd.Scanner()
    scanner.on_service_state_change(None, sd.SERVICE_TYPE, NAME, ServiceStateChange.Added)
    await scanner.wait_pending()
    assert scanner.discovered[NAME]["name"] == NAME.rstrip(".")
    scanner.on_service_state_change(None, sd.SERVICE_TYPE, NAME, ServiceStateChange.Removed)
    assert scanner.discovered == {}
    assert "went offline" in capsys.readouterr().out
    # Removing an unknown device is a no-op
    scanner.on_service_state_change(None, sd.SERVICE_TYPE, "x", ServiceStateChange.Removed)


async def test_scan_uses_mocked_zeroconf(monkeypatch, capsys):
    azc = MagicMock()
    azc.async_close = AsyncMock()
    browser = MagicMock()
    browser.async_cancel = AsyncMock()
    monkeypatch.setattr(sd, "AsyncZeroconf", lambda **k: azc)
    monkeypatch.setattr(sd, "AsyncServiceBrowser", lambda *a, **k: browser)
    found = await sd.scan(0.01)
    assert found == {}
    browser.async_cancel.assert_awaited_once()
    azc.async_close.assert_awaited_once()
    assert "No Android TV devices found" in capsys.readouterr().out


def test_print_summary_lists_devices(capsys):
    sd.print_summary({NAME: {"name": "tv", "ip": "10.0.0.2", "port": 6466}})
    out = capsys.readouterr().out
    assert "Found 1 device" in out and "10.0.0.2" in out


@pytest.mark.parametrize("argv", [["abc"], ["0"], ["-5"], ["nan"], ["inf"]])
def test_parse_args_rejects_bad_timeout(argv):
    with pytest.raises(SystemExit):
        sd.parse_args(argv)


def test_main_exit_codes(monkeypatch):
    async def fake_scan(timeout):
        return {NAME: {}} if timeout > 5 else {}

    monkeypatch.setattr(sd, "scan", fake_scan)
    with pytest.raises(SystemExit) as e:
        sd.main(["10"])
    assert e.value.code == 0
    with pytest.raises(SystemExit) as e:
        sd.main(["1"])
    assert e.value.code == 1


def test_main_network_error(monkeypatch, capsys):
    async def fake_scan(timeout):
        raise OSError("no interface")

    monkeypatch.setattr(sd, "scan", fake_scan)
    with pytest.raises(SystemExit) as e:
        sd.main([])
    assert e.value.code == 1
    assert "Network error" in capsys.readouterr().err


async def test_resolve_service_empty_server_falls_back_to_name(monkeypatch):
    monkeypatch.setattr(sd, "AsyncServiceInfo", lambda *a: fake_info(server=""))
    scanner = sd.Scanner()
    dev = await scanner.resolve_service(None, sd.SERVICE_TYPE, NAME)
    assert dev["name"] == NAME.rstrip(".")


async def test_wait_pending_swallows_task_crashes(monkeypatch, capsys):
    def exploding_info(*_a):
        raise RuntimeError("bad service info")

    monkeypatch.setattr(sd, "AsyncServiceInfo", exploding_info)
    scanner = sd.Scanner()
    scanner.on_service_state_change(None, sd.SERVICE_TYPE, NAME, ServiceStateChange.Added)
    await scanner.wait_pending()  # must not raise
    assert scanner.discovered == {}


def test_no_real_network():
    import socket

    with pytest.raises(RuntimeError):
        socket.create_connection(("192.168.1.1", 6466))
    assert asyncio  # keep import used
