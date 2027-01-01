"""Teleport VPN users (3.15.03).

A Teleport connection is not on the live message feed (3.15.01 proved it on a real controller) but is in the controller's system log, which the plugin reads for a
Teleport device (3.15.02 found how). These tests use entries shaped exactly like the ones a real controller returned: a connect, and a disconnect that also carries
the session length and the bytes each way. The controller notices a disconnect about 30 seconds after the client has gone; nothing here can change that.
"""

import json
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice
from test_vpn_users import _Dev, _declared

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
CLIENT_ID = "8a417cae-9ee1-4c59-aca5-4fa27a8754c1"
T0 = 1798756070435                                   # 22:27:50 on 31 Dec 2026, in milliseconds


def entry(kind, ts=T0, cid=CLIENT_ID, name="Perfection", eid=None, seconds=52, up=686572, down=4021364, ip="192.168.5.2"):
    """A system-log entry shaped like the real ones (the public server address is already hidden by the controller's own filter, and not needed)."""
    params = {"CLIENT": {"id": cid, "name": name, "not_actionable": True}, "CONSOLE_NAME": {"id": "Byrewood", "name": "Byrewood"},
              "IP": {"id": cid, "name": ip, "not_actionable": True}, "SUBNET": {"id": cid, "name": "192.168.5.1/24", "not_actionable": True},
              "NETWORK": {"id": "Teleport", "name": "Teleport", "network_purpose": "remote-user-vpn", "vpn_type": "wireguard-teleport-server"},
              "WAN_ID": {"id": "WAN", "name": "WAN1", "not_actionable": True}}
    if kind == "connected":
        return {"category": "VPN", "event": "TELEPORT_CLIENT_CONNECTED", "id": eid or f"c-{ts}-{cid[:4]}", "key": "k", "parameters": params, "timestamp": ts,
                "title_raw": "Teleport Client Connected", "type": "VPN_CLIENT_CONNECTION", "subcategory": "SYSTEM_VPN", "target": "CLIENT",
                "message_raw": "{CLIENT} has connected to the Teleport VPN. Source IP: {IP}"}
    params.update({"DURATION": {"id": str(seconds), "name": f"{seconds}s", "not_actionable": True}, "DATA_UP": {"id": str(up), "name": "670.48 KB", "not_actionable": True},
                   "DATA_DOWN": {"id": str(down), "name": "3.84 MB", "not_actionable": True}})
    return {"category": "VPN", "event": "TELEPORT_CLIENT_DISCONNECTED", "id": eid or f"d-{ts}-{cid[:4]}", "key": "k", "parameters": params, "timestamp": ts,
            "title_raw": "Teleport Client Disconnected", "type": "VPN_CLIENT_CONNECTION", "subcategory": "SYSTEM_VPN", "target": "CLIENT",
            "message_raw": "{CLIENT} has disconnected from the Teleport VPN. Time Connected: {DURATION}. Data Used: {DATA_UP} (up) / {DATA_DOWN} (down)."}


# ================================================================== reading one entry
def test_a_connect_entry_is_read_into_who_when_and_from_which_tunnel_address():
    e = plugin._teleport_entry(entry("connected"))
    assert e["kind"] == "connected" and e["name"] == "Perfection" and e["cid"] == CLIENT_ID and e["ip"] == "192.168.5.2" and e["ts"] == T0
    assert e["seconds"] is None and e["up"] is None and e["down"] is None                    # a connect has no session figures yet


def test_a_disconnect_entry_carries_the_session_length_and_the_bytes_each_way():
    e = plugin._teleport_entry(entry("disconnected", seconds=52, up=686572, down=4021364))
    assert e["kind"] == "disconnected" and (e["seconds"], e["up"], e["down"]) == (52, 686572, 4021364)


def test_any_other_entry_is_not_teleport():
    assert plugin._teleport_entry({"event": "VPN_CLIENT_CONNECTED", "category": "VPN"}) is None
    assert plugin._teleport_entry({"event": "BLOCKED_BY_FIREWALL"}) is None
    for junk in (None, "x", 7, [], {}):
        assert plugin._teleport_entry(junk) is None


def test_missing_or_odd_fields_read_as_blank_not_as_a_failure():
    e = plugin._teleport_entry({"event": "TELEPORT_CLIENT_CONNECTED", "timestamp": "not a number", "parameters": "junk"})
    assert e["name"] == "unnamed user" and e["ts"] == 0 and e["ip"] == "" and e["id"]
    e = plugin._teleport_entry({"event": "TELEPORT_CLIENT_DISCONNECTED", "parameters": {"CLIENT": {"name": "A" * 200}, "DURATION": {"id": "soon"}, "DATA_UP": "junk"}})
    assert len(e["name"]) == 60 and e["seconds"] is None and e["up"] is None


# ================================================================== the API
class _LogApi(plugin.UnifiNetworkAPI):
    def __init__(self, replies=None, error=None):
        self.site, self.logger, self.calls = "default", None, []
        self.replies, self.error = list(replies or []), error

    def _legacy_request(self, method, path, data=None, **kw):
        self.calls.append((method, path, data))
        if self.error:
            raise self.error
        return self.replies.pop(0) if self.replies else {}


def test_the_system_log_is_asked_for_by_category_and_time_one_page_at_a_time(monkeypatch):
    monkeypatch.setattr(plugin.time, "time", lambda: 1_800_000_000.0)
    api = _LogApi([{"data": [entry("connected")], "page_number": 0, "total_page_count": 1}])
    got = api.get_system_log(categories=["VPN"], since_ms=1_799_999_000_000, page_size=50)
    method, path, body = api.calls[0]
    assert method == "POST" and path == "/proxy/network/v2/api/site/default/system-log/all"
    assert body == {"timestampFrom": 1_799_999_000_000, "timestampTo": 1_800_000_000_000, "pageNumber": 0, "pageSize": 50, "categories": ["VPN"]}
    assert len(got) == 1 and len(api.calls) == 1


def test_more_pages_are_read_up_to_a_limit_and_a_day_back_is_the_default(monkeypatch):
    monkeypatch.setattr(plugin.time, "time", lambda: 1_800_000_000.0)
    page = lambda n: {"data": [entry("connected", ts=T0 + n)], "page_number": n, "total_page_count": 9}
    api = _LogApi([page(0), page(1), page(2), page(3)])
    assert len(api.get_system_log(max_pages=3)) == 3 and [c[2]["pageNumber"] for c in api.calls] == [0, 1, 2]
    assert api.calls[0][2]["timestampFrom"] == 1_800_000_000_000 - 24 * 3600 * 1000 and "categories" not in api.calls[0][2]


def test_a_reply_that_is_not_what_was_expected_gives_no_entries_and_a_failed_request_raises():
    assert _LogApi([[1, 2], None, "x", {"data": "junk"}]).get_system_log() == []
    with pytest.raises(plugin.UnifiAPIError):
        _LogApi(error=plugin.UnifiAPIError("HTTP 500")).get_system_log()
    assert _LogApi([{"data": [entry("connected"), "junk", None]}]).get_system_log()[0]["event"] == "TELEPORT_CLIENT_CONNECTED"


def test_the_teleport_setting_is_read_directly_then_from_the_whole_list_and_a_failure_is_just_empty():
    rec = {"key": "teleport", "enabled": True, "subnet_cidr": "192.168.5.1/24"}
    assert _LogApi([{"data": [rec]}]).get_teleport_setting() == rec
    api = _LogApi()
    api.replies = [{"data": []}, {"data": [{"key": "other"}, rec]}]
    assert api.get_teleport_setting() == rec and [c[1].rsplit("/", 1)[-1] for c in api.calls] == ["teleport", "setting"]
    assert _LogApi(error=plugin.UnifiAPIError("HTTP 404")).get_teleport_setting() == {}
    assert _LogApi([None, "x"]).get_teleport_setting() == {}


# ================================================================== the device
class _FakeLogApi:
    """What the poller needs from the network API: scripted log entries and a scripted setting."""
    def __init__(self):
        self.entries, self.setting, self.error, self.log_calls, self.setting_calls = [], {"enabled": True, "subnet_cidr": "192.168.5.1/24"}, None, [], 0

    def get_system_log(self, categories=None, since_ms=None, page_size=100, max_pages=3):
        self.log_calls.append({"categories": categories, "since_ms": since_ms})
        if self.error:
            raise self.error
        return [dict(e) for e in self.entries]

    def get_teleport_setting(self):
        self.setting_calls += 1
        return self.setting


@pytest.fixture
def tele(env, monkeypatch):
    p, fake = env
    p._debug = False
    clock = {"t": 1_800_000_000.0}
    monkeypatch.setattr(plugin.time, "time", lambda: clock["t"])
    dev = fake.devices.add(_Dev(90, "VPN: Teleport", "teleportServer"))
    api = _FakeLogApi()
    p.controllers = {1: {"network_api": api, "device": FakeDevice(1, "Controller", {}, "unifiController")}}
    fired = []
    p._fire_trigger = lambda trigger_id, d, predicate=None: fired.append((trigger_id, dict(d.states)))       # the states AT the moment of firing
    p.logger.infos, p.logger.warnings = [], []
    p._setup_teleport_link(dev)

    def poll(advance=20.0):
        clock["t"] += advance
        p._poll_teleport(p.controllers[1], clock["t"])
    return types.SimpleNamespace(p=p, fake=fake, dev=dev, api=api, fired=fired, clock=clock, poll=poll, c=p.controllers[1])


def test_a_new_device_says_it_is_reading_the_log_before_the_first_read(tele):
    assert tele.dev.states["status"] == "Reading the controller's system log..." and tele.c["teleport_device"] == 90


def test_without_a_controller_or_its_network_part_the_device_says_why(env):
    p, fake = env
    dev = fake.devices.add(_Dev(90, "VPN: Teleport", "teleportServer"))
    p.controllers = {}
    p._setup_teleport_link(dev)
    assert dev.states["status"] == "Waiting for controller"
    p.controllers = {1: {"device": FakeDevice(1, "Controller", {}, "unifiController")}}
    p._setup_teleport_link(dev)
    assert dev.states["status"] == "Error: Network not enabled"


def test_the_first_read_looks_a_day_back_finds_who_is_connected_now_and_announces_nothing(tele):
    tele.api.entries = [entry("connected", ts=T0)]                                              # connected, never disconnected
    tele.poll()
    assert tele.api.log_calls[0]["categories"] == ["VPN"]
    assert tele.api.log_calls[0]["since_ms"] == int((tele.clock["t"] - plugin.TELEPORT_LOOKBACK_SEC) * 1000)
    s = tele.dev.states
    assert (s["connected"], s["connectedUsers"], s["clientCount"], s["connectedUserNames"], s["status"], s["connectionStatus"]) == (True, 1, 1, "Perfection", "connected", "connected")
    assert s["connectedSince"] and tele.fired == []
    assert any("reading the controller's system log; 1 connected now" in m for m in tele.p.logger.infos)
    assert not any(m.endswith("Perfection connected") for m in tele.p.logger.infos)             # a session that began before we looked is shown, not announced


def test_the_first_read_of_a_quiet_log_says_no_users(tele):
    tele.api.entries = [entry("connected", ts=T0, eid="a"), entry("disconnected", ts=T0 + 52000, eid="b")]
    tele.poll()
    s = tele.dev.states
    assert (s["connected"], s["connectedUsers"], s["status"]) == (False, 0, "no users") and tele.fired == []
    assert (s["lastSessionSeconds"], s["lastSessionBytesUp"], s["lastSessionBytesDown"]) == (52, 686572, 4021364)


def test_a_new_connect_is_announced_with_the_states_already_written(tele):
    tele.poll()
    tele.api.entries = [entry("connected", ts=T0)]
    tele.poll()
    assert [f[0] for f in tele.fired] == ["vpnUserConnected"]
    seen = tele.fired[0][1]
    assert seen["connectedUsers"] == 1 and seen["connectedUserNames"] == "Perfection" and seen["lastUserName"] == "Perfection" and seen["lastUserEvent"] == "connected"
    assert any(m == "VPN: Teleport: Perfection connected" for m in tele.p.logger.infos)


def test_a_disconnect_is_announced_with_the_session_figures_already_written(tele):
    tele.poll()
    tele.api.entries = [entry("connected", ts=T0)]
    tele.poll()
    tele.api.entries = [entry("disconnected", ts=T0 + 52000)]
    tele.poll()
    assert [f[0] for f in tele.fired] == ["vpnUserConnected", "vpnUserDisconnected"]
    seen = tele.fired[1][1]
    assert seen["connectedUsers"] == 0 and seen["lastUserEvent"] == "disconnected" and seen["lastSessionSeconds"] == 52 and seen["lastSessionBytesUp"] == 686572
    assert tele.dev.states["status"] == "no users" and tele.dev.states["connected"] is False


def test_a_read_that_overlaps_the_last_one_does_not_announce_anything_twice(tele):
    tele.poll()
    tele.api.entries = [entry("connected", ts=T0)]
    tele.poll()
    for _ in range(3):
        tele.poll()                                                                              # the same entry comes back each time
    assert len(tele.fired) == 1
    assert tele.api.log_calls[-1]["since_ms"] == T0 - 60000                                      # later reads start a minute before the newest entry seen


def test_entries_arrive_newest_first_but_are_applied_oldest_first(tele):
    tele.poll()
    tele.api.entries = [entry("disconnected", ts=T0 + 52000), entry("connected", ts=T0)]         # as the controller returns them
    tele.poll()
    assert [f[0] for f in tele.fired] == ["vpnUserConnected", "vpnUserDisconnected"] and tele.dev.states["connectedUsers"] == 0


def test_two_people_and_one_leaving(tele):
    other = "11111111-2222-3333-4444-555555555555"
    tele.poll()
    tele.api.entries = [entry("connected", ts=T0), entry("connected", ts=T0 + 1000, cid=other, name="Claire's iPad")]
    tele.poll()
    assert tele.dev.states["connectedUsers"] == 2 and tele.dev.states["connectedUserNames"] == "Claire's iPad, Perfection"
    tele.api.entries = [entry("disconnected", ts=T0 + 60000)]
    tele.poll()
    assert tele.dev.states["connectedUsers"] == 1 and tele.dev.states["connectedUserNames"] == "Claire's iPad" and tele.dev.states["connected"] is True


def test_a_connect_for_someone_already_connected_is_not_announced_again(tele):
    tele.poll()
    tele.api.entries = [entry("connected", ts=T0, eid="a")]
    tele.poll()
    tele.api.entries = [entry("connected", ts=T0 + 5000, eid="b")]                               # the same person, no disconnect between
    tele.poll()
    assert [f[0] for f in tele.fired] == ["vpnUserConnected"]


def test_a_disconnect_whose_connect_was_never_seen_is_still_announced_when_live(tele):
    tele.poll()
    tele.api.entries = [entry("disconnected", ts=T0 + 52000)]
    tele.poll()
    assert [f[0] for f in tele.fired] == ["vpnUserDisconnected"]


def test_it_reads_the_log_at_most_every_twenty_seconds(tele):
    tele.poll()
    n = len(tele.api.log_calls)
    tele.poll(advance=5)
    tele.poll(advance=5)
    assert len(tele.api.log_calls) == n
    tele.poll(advance=11)
    assert len(tele.api.log_calls) == n + 1


def test_the_setting_is_read_on_the_first_read_then_every_ten_minutes_and_shown(tele):
    tele.poll()
    assert tele.api.setting_calls == 1 and tele.dev.states["enabled"] is True and tele.dev.states["subnet"] == "192.168.5.1/24"
    for _ in range(5):
        tele.poll()
    assert tele.api.setting_calls == 1
    tele.poll(advance=plugin.TELEPORT_SETTING_TTL_SEC)
    assert tele.api.setting_calls == 2


def test_an_unreadable_setting_is_not_an_error_and_leaves_enabled_alone(tele):
    tele.api.setting = {}
    tele.poll()
    assert tele.dev.states["status"] == "no users" and tele.dev.states["enabled"] is False        # never written, so the declared default stands


def test_a_failed_read_is_shown_warned_once_kept_and_recovered_from(tele):
    tele.poll()
    tele.api.entries = [entry("connected", ts=T0)]
    tele.poll()
    tele.api.error = plugin.UnifiAPIError("Legacy API HTTP 500: boom")
    tele.poll()
    tele.poll()
    assert tele.dev.states["status"].startswith("Error: ") and "HTTP 500" in tele.dev.states["status"]
    assert len([m for m in tele.p.logger.warnings if "could not read the controller's system log" in m]) == 1      # once, not every 20 seconds
    assert tele.dev.states["connectedUsers"] == 1                                                 # what was known is kept
    tele.api.error = None
    tele.poll()
    assert tele.dev.states["status"] == "connected" and len(tele.fired) == 1


def test_a_different_failure_is_warned_about_separately(tele):
    tele.api.error = plugin.UnifiAPIError("HTTP 500")
    tele.poll()
    tele.api.error = plugin.UnifiAPIError("HTTP 403")
    tele.poll()
    assert len(tele.p.logger.warnings) == 2


def test_with_no_teleport_device_or_a_deleted_one_the_log_is_never_read(tele):
    tele.c.pop("teleport_device")
    tele.poll()
    assert tele.api.log_calls == []
    tele.c["teleport_device"] = 999                                                              # a device that no longer exists
    tele.poll()
    assert tele.api.log_calls == []


def test_polling_never_raises(tele):
    tele.c["teleport"] = None
    tele.p._poll_teleport(tele.c, 5000.0)
    tele.c["teleport_device"] = 90
    tele.p._poll_teleport({"teleport_device": 90, "teleport": {}}, 5000.0)                       # a broken state dictionary


def test_restarting_the_device_starts_the_reading_again(tele):
    tele.api.entries = [entry("connected", ts=T0)]
    tele.poll()
    tele.p._setup_teleport_link(tele.dev)
    assert tele.c["teleport"]["ready"] is False and tele.c["teleport"]["users"] == {}
    tele.poll()
    assert tele.dev.states["connectedUsers"] == 1 and tele.fired == []                           # found again silently, not announced as new


# ================================================================== making the device, and choosing it in a trigger
def test_discovery_makes_the_device_once_when_teleport_is_switched_on(env):
    p, fake = env
    p._debug = False
    api = _FakeLogApi()
    controller = {"network_api": api}
    p.logger.infos = []
    p._discover_teleport(1, controller, {}, 0)
    assert [c["name"] for c in fake.created] == ["VPN: Teleport"] and fake.created[0]["deviceTypeId"] == "teleportServer"
    assert fake.created[0]["props"]["controllerId"] == "1"
    fake.devices.add(FakeDevice(5001, "VPN: Teleport", {"controllerId": "1"}, "teleportServer"))
    p._discover_teleport(1, controller, {}, 0)
    assert len(fake.created) == 1                                                                # not twice


def test_discovery_makes_nothing_when_teleport_is_off_and_says_how_to_add_one_when_the_setting_cannot_be_read(env):
    p, fake = env
    p.logger.infos = []
    api = _FakeLogApi()
    api.setting = {"enabled": False}
    p._discover_teleport(1, {"network_api": api}, {}, 0)
    assert fake.created == [] and p.logger.infos == []
    api.setting = {}
    p._discover_teleport(1, {"network_api": api}, {}, 0)
    assert fake.created == [] and any("add a device by hand" in m for m in p.logger.infos)


def test_each_controller_gets_its_own_teleport_device(env):
    p, fake = env
    fake.devices.add(FakeDevice(5001, "VPN: Teleport", {"controllerId": "1"}, "teleportServer"))
    assert p._create_or_skip("VPN: Teleport", "teleportServer", {"controllerId": "1"}) is None
    assert p._create_or_skip("VPN: Teleport 2", "teleportServer", {"controllerId": "2"}) is not None


def test_the_vpn_triggers_offer_teleport_devices_beside_the_vpn_servers(env):
    p, fake = env
    fake.devices.add(_Dev(70, "VPN: WireGuard-Server 2", "vpnNetwork"))
    fake.devices.add(_Dev(90, "VPN: Teleport", "teleportServer"))
    fake.devices.add(_Dev(91, "Network: Work", "vlanNetwork"))
    assert p.getVpnDeviceList() == [(plugin.LIST_ID_ANY, "Any VPN"), ("70", "VPN: WireGuard-Server 2"), ("90", "VPN: Teleport")]


# ================================================================== declared, hooked in, and read-only mode
def test_the_device_is_declared_and_everything_the_plugin_writes_is_a_declared_state(tele):
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == "teleportServer")
    declared = {s.get("id") for s in dev.iter("State")}
    assert dev.get("type") == "sensor" and dev.find("Name").text == "UniFi Teleport VPN" and dev.find("UiDisplayStateId").text in declared
    assert "UiDisplayStateId" not in {k for d in root.iter("Device") for k in d.attrib}          # always a child element, never an attribute
    tele.api.entries = [entry("connected", ts=T0, eid="a"), entry("disconnected", ts=T0 + 52000, eid="b"), entry("connected", ts=T0 + 90000, eid="c")]
    tele.poll()
    written = set(tele.dev.states) - {"onOffState"}
    assert written <= declared and {"status", "connectedUsers", "lastSessionSeconds", "enabled", "subnet"} <= written


def test_the_poller_runs_from_the_same_tick_as_the_other_per_controller_work():
    import ast
    tree = ast.parse((SERVER / "plugin.py").read_text())
    for fn in ast.walk(tree):
        if isinstance(fn, ast.FunctionDef):
            called = {n.func.attr for n in ast.walk(fn) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)}
            if "_poll_teleport" in called:
                assert "_flush_message_capture" in called and "_expire_vpn_users" in called
                return
    pytest.fail("nothing calls _poll_teleport")


def test_the_device_is_set_up_when_it_starts_in_both_places(tmp_path):
    source = (SERVER / "plugin.py").read_text()
    assert source.count("self._setup_teleport_link(dev)") == 2 and source.count("def _setup_teleport_link") == 1             # the start-up path and the re-link path


@pytest.mark.parametrize("method,path,allowed", [
    ("POST", "/proxy/network/v2/api/site/default/system-log/all", True),
    ("POST", "/proxy/network/v2/api/site/default/system-log/count", True),
    ("POST", "/proxy/network/v2/api/site/default/system-log/all?x=1", True),
    ("POST", "/proxy/network/api/s/default/cmd/devmgr", False),
    ("PUT", "/proxy/network/v2/api/site/default/system-log/all", False),
    ("DELETE", "/proxy/network/v2/api/site/default/system-log/all", False),
    ("POST", "/proxy/network/v2/api/site/default/system-log/all/extra", False),
    ("POST", "/proxy/network/v2/api/site/default/firewall-policies", False),
    ("GET", "/proxy/network/api/s/default/cmd/devmgr", True),
])
def test_read_only_mode_lets_through_only_the_two_system_log_questions_and_reads(monkeypatch, method, path, allowed):
    monkeypatch.setitem(plugin._READ_ONLY, "enabled", True)
    if allowed:
        plugin._check_writable(method, path)
    else:
        with pytest.raises(plugin.UnifiReadOnlyError):
            plugin._check_writable(method, path)


def test_with_read_only_mode_off_nothing_is_blocked(monkeypatch):
    monkeypatch.setitem(plugin._READ_ONLY, "enabled", False)
    plugin._check_writable("POST", "/proxy/network/api/s/default/cmd/devmgr")
