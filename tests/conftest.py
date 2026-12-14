"""Shared fixtures. All TV/network access is mocked; real sockets are blocked."""

import socket
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _block_network(monkeypatch):
    def guard(*_a, **_k):
        raise RuntimeError("Network access is disabled in tests")

    monkeypatch.setattr(socket.socket, "connect", guard)
    monkeypatch.setattr(socket.socket, "connect_ex", guard)
    monkeypatch.setattr(socket, "create_connection", guard)


class FakeRemote:
    """Stand-in for androidtvremote2.AndroidTVRemote that records calls."""

    def __init__(self, apps=None, connect_exc=None):
        self.calls = []
        self._apps = list(apps or [])
        self._last_app = "com.google.android.tvlauncher"
        self.connect_exc = connect_exc
        self.disconnected = False
        self.device_info = {"manufacturer": "Fake", "model": "TV"}
        self.is_on = True
        self.volume_info = {"level": 5}
        self.pair_codes = []

    @property
    def current_app(self):
        if self._apps:
            self._last_app = self._apps.pop(0)
        return self._last_app

    async def async_connect(self):
        self.calls.append(("connect",))
        if self.connect_exc:
            raise self.connect_exc

    def send_key_command(self, key):
        if key == "BOGUS":
            raise ValueError("unknown key")
        self.calls.append(("key", key))

    def send_launch_app_command(self, target):
        self.calls.append(("launch", target))

    def send_text(self, text):
        self.calls.append(("text", text))

    def disconnect(self):
        self.disconnected = True

    async def async_generate_cert_if_missing(self):
        self.calls.append(("gen_cert",))
        return True

    async def async_get_name_and_mac(self):
        return "Fake TV", "00:11:22:33:44:55"

    async def async_start_pairing(self):
        self.calls.append(("start_pairing",))

    async def async_finish_pairing(self, code):
        from androidtvremote2 import InvalidAuth

        self.calls.append(("finish_pairing", code))
        if code != "ABC123":
            raise InvalidAuth("bad code")


@pytest.fixture
def fake_remote():
    return FakeRemote()


@pytest.fixture
def no_sleep():
    async def _sleep(_seconds):
        return None

    return _sleep
