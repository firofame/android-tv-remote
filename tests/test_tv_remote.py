import pytest
from androidtvremote2 import CannotConnect, ConnectionClosed, InvalidAuth
from conftest import FakeRemote

import tv_remote as tr


def inputs(*lines):
    it = iter(lines)

    def _input(_prompt=""):
        try:
            return next(it)
        except StopIteration:
            raise EOFError from None

    return _input


# --- config -----------------------------------------------------------------


def test_load_config_defaults():
    cfg = tr.load_config({})
    assert cfg == tr.Config("", "./certs/tv_cert.pem", "./certs/tv_key.pem")


def test_unset_tv_host_is_a_config_error(tmp_path):
    (tmp_path / "c").write_text("x")
    (tmp_path / "k").write_text("x")
    cfg = tr.load_config({"CERT_FILE": str(tmp_path / "c"), "KEY_FILE": str(tmp_path / "k")})
    problems = tr.validate_config(cfg)
    assert len(problems) == 1 and "TV_HOST" in problems[0]


def test_load_config_from_env():
    cfg = tr.load_config({"TV_HOST": " 10.0.0.5 ", "CERT_FILE": "c", "KEY_FILE": "k"})
    assert cfg == tr.Config("10.0.0.5", "c", "k")


def test_validate_config_reports_missing(tmp_path):
    problems = tr.validate_config(tr.Config("", str(tmp_path / "c"), str(tmp_path / "k")))
    assert len(problems) == 3
    assert "TV_HOST" in problems[0]


def test_validate_config_ok(tmp_path):
    (tmp_path / "c").write_text("x")
    (tmp_path / "k").write_text("x")
    assert tr.validate_config(tr.Config("1.2.3.4", str(tmp_path / "c"), str(tmp_path / "k"))) == []


def test_validate_config_pair_skips_certs(tmp_path):
    assert tr.validate_config(tr.Config("1.2.3.4", "nope", "nope"), need_certs=False) == []


# --- connect ----------------------------------------------------------------


async def test_connect_success(capsys):
    assert await tr.connect(FakeRemote()) == tr.EXIT_OK
    assert "Connected" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("exc", "code"),
    [
        (InvalidAuth("x"), tr.EXIT_AUTH),
        (CannotConnect("x"), tr.EXIT_CONNECT),
        (ConnectionClosed("x"), tr.EXIT_CONNECT),
        (OSError("unreachable"), tr.EXIT_CONNECT),
    ],
)
async def test_connect_errors(exc, code):
    assert await tr.connect(FakeRemote(connect_exc=exc)) == code


async def test_connect_timeout(capsys):
    class Slow(FakeRemote):
        async def async_connect(self):
            import asyncio

            await asyncio.sleep(10)

    assert await tr.connect(Slow(), timeout=0.01) == tr.EXIT_CONNECT
    assert "Timed out" in capsys.readouterr().out


# --- recover ----------------------------------------------------------------


async def test_recover_stops_on_settings_key(no_sleep):
    remote = FakeRemote(apps=["launcher", "com.android.tv.settings"])
    assert await tr.run_recover(remote, sleep=no_sleep) is True
    assert remote.calls == [("key", "SETTINGS"), ("key", "MENU")]


async def test_recover_handles_none_current_app(no_sleep):
    remote = FakeRemote()
    remote._last_app = None  # library returns None when not connected
    assert await tr.run_recover(remote, sleep=no_sleep) is False


async def test_recover_success_via_launch(no_sleep):
    remote = FakeRemote(
        apps=["x"] * len(tr.RECOVER_KEYS) + ["com.google.android.apps.tv.launcherx"]
    )
    assert await tr.run_recover(remote, sleep=no_sleep) is True
    assert remote.calls[-1] == ("launch", tr.RECOVER_LAUNCH_TARGETS[0])


async def test_recover_runs_all_methods(no_sleep):
    remote = FakeRemote()
    assert await tr.run_recover(remote, sleep=no_sleep) is False
    assert ("text", "Google TV Home") in remote.calls
    assert ("launch", tr.LAUNCHER_URL) in remote.calls
    assert remote.calls[-1] == ("key", "DPAD_CENTER")


# --- interactive ------------------------------------------------------------


@pytest.mark.parametrize(("cmd", "key"), list(tr.KEY_ALIASES.items()))
def test_handle_command_aliases(cmd, key):
    remote = FakeRemote()
    assert tr.handle_command(remote, cmd.upper()) is True
    assert remote.calls == [("key", key)]


def test_handle_command_preserves_case_for_launch_and_text():
    remote = FakeRemote()
    tr.handle_command(remote, "launch https://Example.com/Path")
    tr.handle_command(remote, "TEXT Hello World")
    assert remote.calls == [("launch", "https://Example.com/Path"), ("text", "Hello World")]


def test_handle_command_raw_key_and_fallback():
    remote = FakeRemote()
    tr.handle_command(remote, "key volume_up")
    tr.handle_command(remote, "mute")
    assert remote.calls == [("key", "VOLUME_UP"), ("key", "MUTE")]


def test_handle_command_invalid_key_does_not_crash(capsys):
    remote = FakeRemote()
    assert tr.handle_command(remote, "bogus") is False
    assert "Invalid command" in capsys.readouterr().out


@pytest.mark.parametrize("cmd", ["launch", "text", "key"])
def test_handle_command_missing_argument(cmd, capsys):
    remote = FakeRemote()
    assert tr.handle_command(remote, cmd) is False
    assert remote.calls == []
    assert "Usage" in capsys.readouterr().out


@pytest.mark.parametrize("cmd", ["quit", "q", "EXIT"])
def test_handle_command_quit(cmd):
    assert tr.handle_command(FakeRemote(), cmd) is None


def test_handle_command_info_and_help(capsys):
    remote = FakeRemote()
    assert tr.handle_command(remote, "info") is False
    assert tr.handle_command(remote, "help") is False
    assert tr.handle_command(remote, "   ") is False
    out = capsys.readouterr().out
    assert "Fake" in out and "launch <pkg_or_url>" in out
    assert remote.calls == []


async def test_run_interactive_loop(no_sleep):
    remote = FakeRemote()
    await tr.run_interactive(remote, inputs("up", "", "enter", "quit", "down"), no_sleep)
    assert remote.calls == [("key", "DPAD_UP"), ("key", "DPAD_CENTER")]


async def test_run_interactive_eof(no_sleep):
    remote = FakeRemote()
    await tr.run_interactive(remote, inputs("home"), no_sleep)
    assert remote.calls == [("key", "HOME")]


async def test_run_interactive_stops_on_connection_closed(no_sleep):
    class Closed(FakeRemote):
        def send_key_command(self, key):
            raise ConnectionClosed("gone")

    remote = Closed()
    await tr.run_interactive(remote, inputs("home", "up"), no_sleep)


# --- pairing ----------------------------------------------------------------


async def test_pair_retries_wrong_code(tmp_path):
    cfg = tr.Config("1.2.3.4", str(tmp_path / "certs/c.pem"), str(tmp_path / "certs/k.pem"))
    remote = FakeRemote()
    assert await tr.run_pair(remote, cfg, inputs("bad", " ABC123 ")) == tr.EXIT_OK
    assert (tmp_path / "certs").is_dir()
    assert remote.calls == [
        ("gen_cert",),
        ("start_pairing",),
        ("finish_pairing", "bad"),
        ("start_pairing",),
        ("finish_pairing", "ABC123"),
    ]


async def test_pair_cancelled(tmp_path):
    cfg = tr.Config("1.2.3.4", str(tmp_path / "c"), str(tmp_path / "k"))
    assert await tr.run_pair(FakeRemote(), cfg, inputs()) == tr.EXIT_AUTH


async def test_pair_connection_error(tmp_path):
    class Down(FakeRemote):
        async def async_get_name_and_mac(self):
            raise CannotConnect("no route")

    cfg = tr.Config("1.2.3.4", str(tmp_path / "c"), str(tmp_path / "k"))
    assert await tr.run_pair(Down(), cfg, inputs()) == tr.EXIT_CONNECT


# --- main -------------------------------------------------------------------


@pytest.fixture
def good_config(tmp_path):
    (tmp_path / "c").write_text("x")
    (tmp_path / "k").write_text("x")
    return tr.Config("1.2.3.4", str(tmp_path / "c"), str(tmp_path / "k"))


async def test_main_config_error(capsys):
    code = await tr.async_main(["recover"], config=tr.Config("", "missing", "missing"))
    assert code == tr.EXIT_CONFIG
    assert "Config error" in capsys.readouterr().err


async def test_main_recover_disconnects(good_config, monkeypatch):
    remote = FakeRemote(apps=["com.android.tv.settings"])
    code = await tr.async_main(["recover"], config=good_config, remote_factory=lambda c: remote)
    assert code == tr.EXIT_OK
    assert remote.disconnected


async def test_main_connect_failure(good_config):
    remote = FakeRemote(connect_exc=CannotConnect("nope"))
    code = await tr.async_main([], config=good_config, remote_factory=lambda c: remote)
    assert code == tr.EXIT_CONNECT
    assert remote.disconnected


async def test_main_lost_connection(good_config, monkeypatch):
    async def boom(remote):
        raise ConnectionClosed("lost")

    monkeypatch.setattr(tr, "run_recover", boom)
    remote = FakeRemote()
    code = await tr.async_main(["recover"], config=good_config, remote_factory=lambda c: remote)
    assert code == tr.EXIT_CONNECT
    assert remote.disconnected


def test_parse_args_rejects_unknown_mode():
    with pytest.raises(SystemExit):
        tr.parse_args(["dance"])


async def test_make_remote_uses_config(good_config):
    remote = tr.make_remote(good_config)
    assert remote.host == "1.2.3.4"
    remote.disconnect()


def test_load_config_strips_cert_paths_and_blank_falls_back():
    cfg = tr.load_config({"CERT_FILE": "  c.pem  ", "KEY_FILE": "   "})
    assert cfg.cert_file == "c.pem"
    assert cfg.key_file == "./certs/tv_key.pem"


def test_validate_config_rejects_directory_as_cert(tmp_path):
    problems = tr.validate_config(
        tr.Config("1.2.3.4", str(tmp_path), str(tmp_path / "k")), need_certs=True
    )
    assert any("CERT_FILE not found" in p for p in problems)


def test_handle_command_alias_with_argument_is_rejected(capsys):
    remote = FakeRemote()
    assert tr.handle_command(remote, "settings foo") is False
    assert remote.calls == []
    assert "takes no argument" in capsys.readouterr().out


def test_handle_command_extra_whitespace_between_cmd_and_arg():
    remote = FakeRemote()
    assert tr.handle_command(remote, "key   dpAd_center") is True
    assert tr.handle_command(remote, "launch    com.example.App") is True
    assert remote.calls == [("key", "DPAD_CENTER"), ("launch", "com.example.App")]


def test_safe_send_reraises_connection_errors():
    def broken(*_args):
        raise OSError("transport closed")

    with pytest.raises(OSError, match="transport closed"):
        tr.safe_send(broken, "HOME")


async def test_main_send_connection_error_exits_connect(good_config):
    class Broken(FakeRemote):
        def send_key_command(self, key):
            raise OSError("write failed")

    remote = Broken()
    code = await tr.async_main(["recover"], config=good_config, remote_factory=lambda c: remote)
    assert code == tr.EXIT_CONNECT
    assert remote.disconnected


async def test_pair_value_error_code_is_retried(tmp_path):
    class Flaky(FakeRemote):
        async def async_finish_pairing(self, code):
            self.calls.append(("finish_pairing", code))
            if code != "ABC123":
                raise ValueError("bad code")

    cfg = tr.Config("1.2.3.4", str(tmp_path / "c"), str(tmp_path / "k"))
    remote = Flaky()
    assert await tr.run_pair(remote, cfg, inputs("nope", "ABC123")) == tr.EXIT_OK
    assert remote.calls.count(("start_pairing",)) == 2


async def test_pair_eof_after_wrong_code_cancels(tmp_path):
    cfg = tr.Config("1.2.3.4", str(tmp_path / "c"), str(tmp_path / "k"))
    assert await tr.run_pair(FakeRemote(), cfg, inputs("bad")) == tr.EXIT_AUTH


def test_parse_args_defaults_and_verbose():
    args = tr.parse_args([])
    assert args.mode == "recover" and args.verbose is False
    assert tr.parse_args(["-v", "pair"]).verbose is True
