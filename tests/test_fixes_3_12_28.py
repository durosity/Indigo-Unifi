"""Regression tests for the 3.12.28 fixes. Run: python3 -m pytest tests

Findings credited in CHANGELOG.md: Ghawken (PR #1), simons-plugins (issue #2).
"""

import os
import re
import struct
import threading
import time
import types
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

PLUGIN_DIR = Path(__file__).parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"


# ---------------------------------------------------------------- masked ping/pong
class _Sock:
    def __init__(self):
        self.sent = []

    def sendall(self, b):
        self.sent.append(bytes(b))

    def send(self, b):  # the old unmasked code path used send(); must no longer be used
        raise AssertionError("control frames must go through sendall via _send_control")


def _ws():
    return plugin.UnifiWebSocket.__new__(plugin.UnifiWebSocket)


def _unmask(frame):
    """Parse a client->server frame, return (opcode, masked_bit, payload)."""
    b1, b2 = frame[0], frame[1]
    masked, length = bool(b2 & 0x80), b2 & 0x7F
    assert length < 126
    if not masked:
        return b1 & 0x0F, False, frame[2:2 + length]
    key, body = frame[2:6], frame[6:6 + length]
    return b1 & 0x0F, True, bytes(c ^ key[i % 4] for i, c in enumerate(body))


def test_ping_is_masked():
    s = _Sock()
    _ws()._send_ping(s)
    (frame,) = s.sent
    assert frame[0] == 0x89                       # FIN + ping
    assert frame[1] & 0x80                        # MASK bit set (RFC 6455 5.1)
    assert _unmask(frame) == (0x9, True, b"")
    assert len(frame) == 6                        # header + 4-byte key, empty payload


def test_pong_is_masked_and_echoes_payload():
    s = _Sock()
    _ws()._send_pong(s, b"hello")
    (frame,) = s.sent
    assert frame[0] == 0x8A and frame[1] & 0x80
    assert _unmask(frame) == (0xA, True, b"hello")
    assert b"hello" not in frame                  # payload really is masked on the wire


def test_mask_key_is_fresh_each_frame():
    s = _Sock()
    w = _ws()
    for _ in range(8):
        w._send_ping(s)
    assert len({f[2:6] for f in s.sent}) > 1


def test_control_payload_capped_at_125_bytes():
    s = _Sock()
    _ws()._send_pong(s, b"x" * 300)
    op, masked, payload = _unmask(s.sent[0])
    assert masked and len(payload) == 125


def test_send_failures_are_swallowed():
    class Broken:
        def sendall(self, b):
            raise OSError("socket closed")
    _ws()._send_ping(Broken())
    _ws()._send_pong(Broken(), b"x")


# ---------------------------------------------------------------- dynamic list ids
def test_list_id_constants():
    assert plugin.LIST_ID_ANY == "any" and plugin.LIST_ID_NONE == "none"


def test_no_dynamic_list_returns_an_empty_id(env):
    """Indigo logs 'UI dynamic list function returned illegal ID string' for ''."""
    p, fake = env
    checked = 0
    for name in dir(plugin.Plugin):
        if not re.fullmatch(r"get\w*List", name):
            continue
        out = getattr(p, name)(filter="", valuesDict={}, typeId="", targetId=0)
        for opt_id, label in out:
            assert opt_id != "", f"{name} returned an empty option id for {label!r}"
        checked += 1
    assert checked >= 12


def test_any_choice_is_first_in_trigger_lists(env):
    p, _ = env
    for name in ("getCameraList", "getMatterNodeDeviceList", "getThreadBorderRouterDeviceList"):
        first_id, first_label = getattr(p, name)(valuesDict={})[0]
        assert first_id == plugin.LIST_ID_ANY and first_label.startswith("Any ")


# ---------------------------------------------------------------- triggers
class _Trigger:
    def __init__(self, type_id, device="", enabled=True, name="t"):
        self.pluginTypeId, self.enabled, self.name = type_id, enabled, name
        self.pluginProps = {"device": device}


def _fire(env, triggers, device_id=11):
    p, fake = env
    p._debug = False
    ran = []
    fake.triggers = types.SimpleNamespace(iter=lambda f: list(triggers))
    fake.trigger = types.SimpleNamespace(execute=lambda t: ran.append(t))
    p._fire_trigger("motionDetected", FakeDevice(device_id, "Cam", type_id="protectCamera"))
    return ran


def test_disabled_trigger_does_not_fire(env):
    on, off = _Trigger("motionDetected", enabled=True, name="on"), _Trigger("motionDetected", enabled=False, name="off")
    assert _fire(env, [off, on]) == [on]


def test_any_matches_new_and_legacy_empty_ids(env):
    legacy, new = _Trigger("motionDetected", device=""), _Trigger("motionDetected", device="any")
    assert _fire(env, [legacy, new]) == [legacy, new]


def test_specific_device_and_other_events_are_filtered(env):
    mine = _Trigger("motionDetected", device="11")
    other_cam = _Trigger("motionDetected", device="12")
    other_event = _Trigger("personDetected", device="any")
    assert _fire(env, [mine, other_cam, other_event]) == [mine]


# ---------------------------------------------------------------- placeholder can't be saved
@pytest.mark.parametrize("type_id", sorted(plugin.Plugin._PICK_REQUIRED))
def test_placeholder_selection_is_refused(env, type_id):
    p, _ = env
    field_id, label = plugin.Plugin._PICK_REQUIRED[type_id]
    for bad in ("", plugin.LIST_ID_NONE):
        ok, values, errors = p.validateDeviceConfigUi({field_id: bad}, type_id, 0)
        assert ok is False and field_id in errors
    assert p.validateDeviceConfigUi({field_id: "real-id"}, type_id, 0)[0] is True


def test_matter_and_thread_types_are_covered():
    assert "matterNode" in plugin.Plugin._PICK_REQUIRED
    assert "threadBorderRouter" in plugin.Plugin._PICK_REQUIRED


def test_other_device_types_and_controller_validation_unchanged(env):
    p, _ = env
    assert p.validateDeviceConfigUi({}, "clientDevice", 0) == (True, {})
    ok, values = p.validateDeviceConfigUi({"createResult": "3 created"}, "unifiController", 0)
    assert ok and values["createResult"] == ""


# ---------------------------------------------------------------- take snapshot
def test_snapshot_uses_x_api_key_and_expands_tilde(env, tmp_path, monkeypatch):
    p, fake = env
    monkeypatch.setenv("HOME", str(tmp_path))
    fake.devices.add(FakeDevice(9, "Doorbell", type_id="protectCamera"))
    seen = {}

    class _Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b"\xff\xd8JPEG"

    class _Opener:
        def open(self, req, timeout=None):
            seen["headers"] = {k.lower(): v for k, v in req.header_items()}
            return _Resp()

    api = types.SimpleNamespace(api_key="SECRET", opener=_Opener(),
                                get_camera_snapshot_url=lambda cid: f"https://h/cameras/{cid}/snapshot")
    p._get_camera_api = lambda dev: (1, "cam1", api)
    p.actionTakeSnapshot(types.SimpleNamespace(deviceId=9, props={"savePath": "~/snap.jpg"}))
    assert seen["headers"].get("x-api-key") == "SECRET"
    assert "authorization" not in seen["headers"]
    assert (tmp_path / "snap.jpg").read_bytes() == b"\xff\xd8JPEG"


# ---------------------------------------------------------------- reboot camera
def test_reboot_uses_legacy_route_when_login_configured():
    api = plugin.UnifiProtectAPI("10.0.0.1", 443, "key", username="u", password="p")
    calls = []
    api._legacy_request = lambda method, path, *a, **k: calls.append((method, path)) or {}
    api._request = lambda *a, **k: (_ for _ in ()).throw(AssertionError("official API has no reboot endpoint"))
    api.reboot_camera("abc123")
    assert calls == [("POST", "/proxy/protect/api/cameras/abc123/reboot")]


def test_reboot_without_legacy_login_explains_itself():
    api = plugin.UnifiProtectAPI("10.0.0.1", 443, "key")
    with pytest.raises(plugin.UnifiAPIError, match="legacy login"):
        api.reboot_camera("abc123")


# ---------------------------------------------------------------- remove missing clients
class _ClientsAPI:
    def __init__(self, all_clients, clients):
        self._a, self._c = all_clients, clients

    def get_all_clients(self): return self._a
    def get_clients(self): return self._c


def _cleanup_setup(env, all_clients, clients):
    p, fake = env
    deleted = []
    fake.device.delete = lambda dev_id: deleted.append(dev_id)
    for i, mac in enumerate(("aa:aa", "bb:bb", "cc:cc")):
        fake.devices.add(FakeDevice(100 + i, f"Client {i}", {"controllerId": "1", "clientMac": mac}, "clientDevice"))
    p.controllers = {1: {"network_api": _ClientsAPI(all_clients, clients)}}
    p.deleted_clients, p.pluginPrefs = set(), {}
    return p, deleted


def test_empty_client_list_deletes_nothing(env):
    p, deleted = _cleanup_setup(env, [], [])
    p._remove_missing_clients(1)
    assert deleted == [] and p.deleted_clients == set()
    assert any("aborted" in e for e in p.logger.errors)


def test_list_with_only_blank_macs_also_aborts(env):
    p, deleted = _cleanup_setup(env, [{"mac": ""}], [{}])
    p._remove_missing_clients(1)
    assert deleted == [] and p.deleted_clients == set()


def test_normal_cleanup_still_removes_unknown_clients_only(env):
    p, deleted = _cleanup_setup(env, [{"mac": "AA:AA"}], [{"mac": "bb:bb"}])
    p._remove_missing_clients(1)
    assert deleted == [102]                       # only cc:cc is unknown
    assert p.deleted_clients == {"cc:cc"}


# ---------------------------------------------------------------- XML / packaging
@pytest.mark.parametrize("fname,tag", [("Actions.xml", "Action"), ("Events.xml", "Event"), ("Devices.xml", "Device")])
def test_no_duplicate_field_ids_in_any_config_ui(fname, tag):
    """Indigo refuses to open a ConfigUI that declares the same field id twice
    (this broke the Enable RTSP Streaming action's dialog entirely)."""
    for el in ET.parse(PLUGIN_DIR / fname).getroot().findall(tag):
        cfg = el.find("ConfigUI")
        if cfg is None:
            continue
        ids = [f.get("id") for f in cfg.iter("Field") if f.get("id")]
        dups = [k for k, n in Counter(ids).items() if n > 1]
        assert not dups, f"{fname}: {tag} {el.get('id')!r} repeats field id(s) {dups}"


def test_rtsp_action_has_a_single_package_checkbox():
    for a in ET.parse(PLUGIN_DIR / "Actions.xml").getroot().findall("Action"):
        if a.get("id") == "enableRtspStreaming":
            assert [f.get("id") for f in a.find("ConfigUI").iter("Field")].count("enablePackage") == 1


def test_cryptography_is_capped_only_on_intel_macs():
    lines = [l.strip() for l in (PLUGIN_DIR / "requirements.txt").read_text().splitlines()
             if l.strip() and not l.startswith("#")]
    crypto = [l for l in lines if l.startswith("cryptography")]
    assert len(crypto) == 1
    assert "<49" in crypto[0] and 'sys_platform == "darwin"' in crypto[0] and 'platform_machine == "x86_64"' in crypto[0]
    assert "paramiko>=3.0.0" in lines


# ---------------------------------------------------------------- UNAS SSH must not hang
class _Chan:
    def __init__(self, finishes):
        self.status_event = threading.Event()
        if finishes:
            self.status_event.set()
        self.closed = False

    def recv_exit_status(self):
        return 0

    def close(self):
        self.closed = True


class _Stream:
    def __init__(self, chan, data=b""):
        self.channel, self._d = chan, data

    def read(self):
        return self._d


class _Client:
    def __init__(self, chan):
        self.chan, self.closed = chan, False

    def exec_command(self, command, timeout=None):
        return None, _Stream(self.chan, b"ok"), _Stream(self.chan, b"")

    def close(self):
        self.closed = True


def _ssh(chan):
    ssh = plugin.UnifiDriveSSH.__new__(plugin.UnifiDriveSSH)
    ssh.debug, ssh.logger = False, None
    client = _Client(chan)
    ssh._client = client
    ssh._connect = lambda: client
    return ssh, client


def test_hung_ssh_command_times_out_instead_of_blocking_forever():
    chan = _Chan(finishes=False)
    ssh, client = _ssh(chan)
    t0 = time.time()
    with pytest.raises(plugin.UnifiSSHError, match="timed out after"):
        ssh.run("systemctl status fan", timeout=0.2)
    assert time.time() - t0 < 2
    assert chan.closed and client.closed and ssh._client is None   # wedged connection dropped


def test_ssh_command_that_finishes_still_returns_normally():
    ssh, _ = _ssh(_Chan(finishes=True))
    assert ssh.run("true", timeout=5) == (0, "ok", "")


# ---------------------------------------------------------------- momentary-unlock auto-relock
def _relock_setup(env, door_state, opened):
    p, fake = env
    dev = fake.devices.add(FakeDevice(50, "Front Door", type_id="accessDoor"))
    dev.states = {"doorState": door_state}
    locked = []
    api = types.SimpleNamespace(set_door_lock_rule=lambda door_id, rule: locked.append((door_id, rule)))
    pending = {"d1": {"unlocked_at": 100.0, "opened": opened}}
    p.controllers = {1: {"door_relock_pending": pending, "access_api": api, "doors": {"d1": 50}}}
    p._update_door_states = lambda *a: None
    return p, pending, locked


def test_door_opened_then_shut_is_recognised_when_access_says_close(env):
    p, pending, locked = _relock_setup(env, "close", opened=True)
    p._check_door_relocks(1, now=103.0)      # well inside the 10s window
    assert pending == {} and locked == []     # tracking stopped; no redundant lock_now


def test_closed_spelling_still_works(env):
    p, pending, locked = _relock_setup(env, "closed", opened=True)
    p._check_door_relocks(1, now=103.0)
    assert pending == {} and locked == []


def test_open_door_keeps_waiting_and_is_remembered_as_opened(env):
    p, pending, locked = _relock_setup(env, "open", opened=False)
    p._check_door_relocks(1, now=150.0)      # long past the timeout, but it's open
    assert pending["d1"]["opened"] is True and locked == []


def test_door_never_opened_is_relocked_after_the_timeout(env):
    p, pending, locked = _relock_setup(env, "close", opened=False)
    p._check_door_relocks(1, now=111.0)
    assert locked == [("d1", "lock_now")] and pending == {}
