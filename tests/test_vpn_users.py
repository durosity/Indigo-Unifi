"""Who is connected to a VPN server, and "VPN: User Connected" / "User Disconnected".

Built from what a real controller sent while a phone connected to a WireGuard server (captured with "Capture controller messages"): a `vpn-users:sync`
record for each online user about every 30 seconds, carrying the label set in UniFi (display_name), the tunnel address, `uptime`, `assoc_time`, live rates in
bytes per second, and the server's network_id. Two things the first reading of the capture got wrong, both pinned here:
  * a disconnect IS announced - a record with status "offline", which keeps the user and network but has no assoc_time, uptime or rates;
  * `uptime` is NOT the length of a session: for WireGuard it is the time since the last key exchange and fell from 160 to 7 seconds mid-session, with the
    same assoc_time. `assoc_time` is when the session began.
"""

import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
NET = "f2daa86b-9eb5-4ad6-903c-c681c3e771f2"
KEY = "+vKSPyrc5XMcwVr3IlVYQOa29GDz0nHaiKTi9bpZxnI="
T0 = 1798671805                                      # when the captured session began (23:03:25)
ID = f"wgsrv3:{KEY}:167774210"
# One record exactly as the controller sent it (the public address was already hidden in the log).
REC = {"id": ID, "ip": "10.0.8.2", "name": KEY, "status": "online", "type": "VPN", "uptime": 9, "assoc_time": T0,
       "country_code": "GB", "display_name": "Client 1", "last_seen": T0 + 9, "network_id": NET, "remote_ip": "(public IP)", "remote_port": 53821,
       "rx_bytes": 0, "rx_bytes-r": 113674, "tx_bytes": 0, "tx_bytes-r": 894662, "usage_bytes": 0, "vpn_type": "wireguard-server"}
# ... and the "offline" record the controller sent when the phone disconnected: no assoc_time, no uptime, no rates.
OFFLINE = {"id": ID, "ip": "10.0.8.2", "name": KEY, "status": "offline", "type": "VPN", "country_code": "GB", "display_name": "Client 1", "last_seen": T0 + 191,
           "network_id": NET, "remote_ip": "(public IP)", "remote_port": 46081, "rx_bytes": 815632, "tx_bytes": 42927184, "usage_bytes": 43742816, "vpn_type": "wireguard-server"}


def _declared(type_id):
    d = next(x for x in ET.parse(SERVER / "Devices.xml").getroot().iter("Device") if x.get("id") == type_id)
    zero = {"Boolean": False, "Number": 0, "String": ""}
    states = {s.get("id"): zero[s.find("ValueType").text] for s in d.iter("State")}
    states["onOffState"] = False
    return states


class _Dev(FakeDevice):
    def __init__(self, dev_id, name, type_id):
        super().__init__(dev_id, name, {"controllerId": "1", "networkId": NET}, type_id)
        self.states = _declared(type_id)
        self.ui = {}

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]
            if "uiValue" in s:
                self.ui[s["key"]] = s["uiValue"]


@pytest.fixture
def world(env, monkeypatch):
    p, fake = env
    p._debug = False
    clock = {"t": float(T0 + 9)}                     # the moment the first captured record arrived
    monkeypatch.setattr(plugin.time, "time", lambda: clock["t"])
    dev = fake.devices.add(_Dev(70, "VPN: WireGuard-Server 2", "vpnNetwork"))
    p.controllers = {1: {"vlan_networks": {NET: 70}, "device": FakeDevice(1, "Controller", {}, "unifiController"), "network_api": object()}}
    fired = []
    p._fire_trigger = lambda trigger_id, d, predicate=None: fired.append((trigger_id, dict(d.states)))       # the states as they are AT the moment of firing
    p.logger.infos, p.logger.errors = [], []
    return types.SimpleNamespace(p=p, dev=dev, fired=fired, clock=clock, c=p.controllers[1])


def _send(w, *records):
    w.p._on_network_ws(1, {"meta": {"message": "vpn-users:sync", "rc": "ok"}, "data": list(records)})


def _kinds(w):
    return [f[0] for f in w.fired]


# ================================================================== a user connects
def test_a_new_connection_shows_who_since_when_and_how_fast_and_fires_the_trigger_once(world):
    w = world
    _send(w, REC)
    s = w.dev.states
    assert (s["connected"], s["connectionStatus"], s["connectedUsers"], s["connectedUserNames"]) == (True, "connected", 1, "Client 1")
    assert s["connectedSince"] == plugin.Plugin._sensor_time(T0) and len(s["connectedSince"]) == 19
    assert (s["rxKbps"], s["txKbps"]) == (909.4, 7157.3)                                   # bytes per second -> kbit/s, seen from the gateway
    assert (s["lastUserName"], s["lastUserEvent"]) == ("Client 1", "connected") and len(s["lastUserEventAt"]) == 19
    assert _kinds(w) == ["vpnUserConnected"]
    assert w.fired[0][1]["lastUserName"] == "Client 1" and w.fired[0][1]["connectedUsers"] == 1       # written BEFORE the trigger fired
    assert any("Client 1 connected" in m for m in w.p.logger.infos)


def test_the_real_session_carrying_on_including_the_uptime_reset_fires_nothing_more(world):
    w = world                                          # uptimes exactly as captured: 9, 40, 100, 130, 160, then 7 and 37 - one session throughout
    for uptime, advance in ((9, 0), (40, 30), (100, 31), (130, 39), (160, 27), (7, 31), (37, 31)):
        w.clock["t"] += advance
        _send(w, dict(REC, uptime=uptime, last_seen=int(w.clock["t"]), **{"rx_bytes-r": 73, "tx_bytes-r": 73}))
    assert _kinds(w) == ["vpnUserConnected"]                                               # the fall from 160 to 7 was a key exchange, not a reconnect
    assert w.dev.states["connectedUsers"] == 1 and (w.dev.states["rxKbps"], w.dev.states["txKbps"]) == (0.6, 0.6)


def test_someone_already_connected_when_the_plugin_starts_is_shown_but_not_announced(world):
    w = world
    w.clock["t"] = T0 + 5000                                                              # first seen long after their session began
    _send(w, dict(REC, uptime=4000))
    assert w.dev.states["connectedUsers"] == 1 and w.dev.states["connected"] is True and w.fired == []
    assert w.dev.states["lastUserName"] == "" and not any("connected" in m for m in w.p.logger.infos)


def test_a_restart_just_after_a_key_exchange_does_not_fake_a_new_connection(world):
    w = world                                            # the case the first design got wrong: uptime is only a few seconds, but the session is old
    w.clock["t"] = T0 + 900
    _send(w, dict(REC, uptime=7, last_seen=T0 + 900))
    assert w.dev.states["connectedUsers"] == 1 and w.fired == []


def test_a_record_with_no_start_time_is_shown_but_never_announced(world):
    w = world
    _send(w, {k: v for k, v in REC.items() if k != "assoc_time"})
    assert w.dev.states["connectedUsers"] == 1 and w.fired == []


def test_the_label_never_falls_back_to_the_long_key(world):
    w = world
    _send(w, {k: v for k, v in REC.items() if k != "display_name"})
    assert w.dev.states["connectedUserNames"] == "user at 10.0.8.2"
    everything = " ".join(str(v) for v in w.dev.states.values()) + " ".join(w.p.logger.infos) + str(w.fired)
    assert KEY not in everything and "(public IP)" not in everything and "53821" not in everything


# ================================================================== a user leaves
def test_the_offline_record_the_controller_sends_disconnects_the_user_at_once(world):
    w = world
    _send(w, REC)
    w.clock["t"] += 31
    _send(w, OFFLINE)
    s = w.dev.states
    assert _kinds(w) == ["vpnUserConnected", "vpnUserDisconnected"]
    assert (s["connected"], s["connectionStatus"], s["connectedUsers"], s["connectedUserNames"]) == (False, "no users", 0, "")
    assert (s["rxKbps"], s["txKbps"], s["lastUserName"], s["lastUserEvent"]) == (0.0, 0.0, "Client 1", "disconnected")
    assert w.fired[1][1]["connectedUsers"] == 0 and w.fired[1][1]["lastUserEvent"] == "disconnected"      # the states were written before the trigger fired
    assert any("Client 1 disconnected" in m for m in w.p.logger.infos)


def test_the_captured_sequence_online_offline_new_session_offline(world):
    w = world                                            # 23:03:34 online ... 23:07:14 offline, 23:07:45 online (new session), 23:08:05 offline
    _send(w, REC)
    w.clock["t"] += 200
    _send(w, OFFLINE)
    w.clock["t"] += 31
    _send(w, dict(REC, assoc_time=T0 + 248, uptime=3, last_seen=T0 + 251))
    assert w.dev.states["connectedUsers"] == 1 and w.dev.states["connectedSince"] == plugin.Plugin._sensor_time(T0 + 248)
    w.clock["t"] += 20
    _send(w, OFFLINE)
    assert _kinds(w) == ["vpnUserConnected", "vpnUserDisconnected", "vpnUserConnected", "vpnUserDisconnected"]
    assert w.dev.states["connectedUsers"] == 0


def test_an_offline_record_for_someone_we_never_saw_online_is_ignored(world):
    w = world                                            # e.g. the plugin started after they had already gone
    _send(w, OFFLINE)
    assert w.fired == [] and w.dev.states["connectedUsers"] == 0 and w.dev.states["lastUserName"] == ""


def test_a_new_session_with_no_offline_record_before_it_is_a_disconnect_then_a_connect(world):
    w = world                                            # if the offline record were ever missed, the new start time still tells us
    _send(w, REC)
    w.clock["t"] += 100
    _send(w, dict(REC, assoc_time=T0 + 109, uptime=5, last_seen=T0 + 114))
    assert _kinds(w) == ["vpnUserConnected", "vpnUserDisconnected", "vpnUserConnected"]
    assert w.dev.states["connectedUsers"] == 1 and w.dev.states["connectedSince"] == plugin.Plugin._sensor_time(T0 + 109)


def test_a_user_who_just_goes_quiet_is_still_caught_as_a_safety_net(world):
    w = world
    _send(w, REC)
    w.clock["t"] += plugin.VPN_USER_STALE_SEC - 1
    w.p._expire_vpn_users(w.c, w.clock["t"])
    assert _kinds(w) == ["vpnUserConnected"] and w.dev.states["connected"] is True       # still within the allowance
    w.clock["t"] += 1
    w.p._expire_vpn_users(w.c, w.clock["t"])
    assert _kinds(w) == ["vpnUserConnected", "vpnUserDisconnected"] and w.dev.states["connectedUsers"] == 0
    w.clock["t"] += 500
    w.p._expire_vpn_users(w.c, w.clock["t"])
    assert len(w.fired) == 2                                                                 # announced once


def test_an_offline_record_followed_by_silence_is_announced_once_not_twice(world):
    w = world
    _send(w, REC)
    _send(w, OFFLINE)
    w.clock["t"] += 1000
    w.p._expire_vpn_users(w.c, w.clock["t"])
    assert _kinds(w) == ["vpnUserConnected", "vpnUserDisconnected"]


def test_the_polling_tick_runs_the_safety_net(env):
    p, fake = env
    calls = []
    p._maybe_retry_services = lambda *a, **k: None
    p._refresh_policy_devices = lambda *a, **k: None
    p._check_event_feed_health = lambda cid: None
    p._maybe_resync_rtsp = lambda cid, now: None
    p._flush_message_capture = lambda controller, now: None
    p._expire_vpn_users = lambda controller, now: calls.append(now)
    p.controllers = {1: {"stats_interval_sec": 0, "sanity_interval_sec": 0, "last_stats_at": 0, "last_sanity_at": 0}}
    p._poll_controller(1, 5555.0)
    assert calls == [5555.0]


# ================================================================== several users, and what is left alone
def test_several_users_are_counted_named_and_their_rates_added(world):
    w = world
    bob = dict(REC, id="wgsrv3:other:1", ip="10.0.8.3", display_name="Bob", assoc_time=T0 + 5, **{"rx_bytes-r": 1000, "tx_bytes-r": 2000})
    _send(w, dict(REC, display_name="Alice", **{"rx_bytes-r": 1000, "tx_bytes-r": 1000}), bob)
    s = w.dev.states
    assert (s["connectedUsers"], s["connectedUserNames"]) == (2, "Alice, Bob") and (s["rxKbps"], s["txKbps"]) == (16.0, 24.0)
    assert _kinds(w) == ["vpnUserConnected", "vpnUserConnected"]
    _send(w, {k: v for k, v in dict(bob, status="offline").items() if k not in ("assoc_time", "uptime", "rx_bytes-r", "tx_bytes-r")})
    assert w.dev.states["connectedUsers"] == 1 and w.dev.states["connectedUserNames"] == "Alice" and w.fired[-1][0] == "vpnUserDisconnected"


def test_other_networks_report_only_devices_and_junk_are_ignored(world, env):
    w = world
    p, fake = env
    fake.devices.add(_Dev(71, "Network: old report-only", "vlanNetwork"))
    w.c["vlan_networks"]["n-old"] = 71
    _send(w, dict(REC, network_id="not-ours"), dict(REC, network_id="n-old"), "junk", None, {"no": "id"}, dict(REC, id=None), dict(REC, network_id=None))
    p._on_network_ws(1, {"meta": {"message": "vpn-users:sync"}, "data": "nonsense"})
    p._on_network_ws(1, {"meta": {"message": "vpn-users:sync"}})
    assert w.fired == [] and w.dev.states["connectedUsers"] == 0 and w.p.logger.errors == []


def test_the_routine_refresh_does_not_wipe_the_users_but_switching_the_server_off_does(world):
    w = world
    _send(w, REC)
    on = [{"_id": NET, "name": "WireGuard-Server 2", "purpose": "remote-user-vpn", "enabled": True, "vpn_type": "wireguard-server", "ip_subnet": "10.0.8.1/24"}]
    w.p._update_vlannetwork_states(1, NET, on, {"by_id": {}, "by_name": {}})
    assert w.dev.states["connectedUsers"] == 1 and w.dev.states["connected"] is True
    off = [dict(on[0], enabled=False)]
    w.p._update_vlannetwork_states(1, NET, off, {"by_id": {}, "by_name": {}})
    s = w.dev.states
    assert (s["connected"], s["connectedUsers"], s["connectedUserNames"], s["connectionStatus"]) == (False, 0, "", "disabled")


def test_the_message_is_a_used_one_so_it_is_not_captured_as_unknown(world):
    w = world
    w.c["device"] = FakeDevice(1, "Controller", {"captureControllerMessages": "true"}, "unifiController")
    _send(w, REC)
    assert "vpn-users:sync" in plugin.NETWORK_WS_HANDLED and [m for m in w.p.logger.infos if "[Message capture]" in m] == []


# ================================================================== declared
def test_the_states_triggers_and_menu_are_declared(world):
    st = _declared("vpnNetwork")
    for k, t in {"connectedUsers": 0, "connectedUserNames": "", "lastUserName": "", "lastUserEvent": "", "lastUserEventAt": ""}.items():
        assert st[k] == t
    events = {e.get("id"): e for e in ET.parse(SERVER / "Events.xml").getroot().iter("Event")}
    for event_id, name in (("vpnUserConnected", "VPN: User Connected"), ("vpnUserDisconnected", "VPN: User Disconnected")):
        assert events[event_id].find("Name").text == name and events[event_id].find(".//List").get("method") == "getVpnDeviceList"
    assert len({e.find("Name").text for e in events.values()}) == len(events)
    assert world.p.getVpnDeviceList() == [(plugin.LIST_ID_ANY, "Any VPN"), ("70", "VPN: WireGuard-Server 2")]
    assert plugin.VPN_USER_STALE_SEC == 80 and plugin.VPN_USER_NEW_MAX_AGE_SEC == 90 and not hasattr(plugin, "VPN_USER_NEW_MAX_UPTIME_SEC")
