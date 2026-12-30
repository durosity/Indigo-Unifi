"""Instant Wi-Fi updates, VPN connection status, and the end-of-burst capture.

All three are built on messages a real controller sent while the "Capture controller messages" diagnostic was on:
`wlanconf:sync` (the complete Wi-Fi record, the moment a Wi-Fi network is switched off or on in the UniFi app),
`vpn-connection:sync` (each VPN connection's status, tunnel address, connect time and live rates), and `speed-test:update`, a burst
of messages whose last one carries the result - which the first three samples alone never showed.
"""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
VPN_STATE_TYPES = {s.get("id"): s.find("ValueType").text
                   for d in ET.parse(SERVER / "Devices.xml").getroot().iter("Device") if d.get("id") == "vpnNetwork" for s in d.iter("State")}
WLAN_STATE_TYPES = {s.get("id"): s.find("ValueType").text
                    for d in ET.parse(SERVER / "Devices.xml").getroot().iter("Device") if d.get("id") == "wlanDevice" for s in d.iter("State")}
NORD_ID, APPBOX_ID = "09a06ef9-8797-44e7-aa20-98cf59daf4dd", "e6639d0a-1304-4e09-bae8-f60287006cb8"
ASSOC = 1798648512
# The real shapes captured from a controller (the public address is already hidden in the log).
NORD_MSG = {"assoc_time": ASSOC, "local_ip": "10.5.0.2", "network_id": NORD_ID, "notes": [], "remote_ip": "(public IP)",
            "rx_rate_bps": 711, "status": "CONNECTED", "tx_rate_bps": 1391, "type": "wireguard-client"}
APPBOX_MSG = dict(NORD_MSG, network_id=APPBOX_ID, local_ip="10.44.0.2", rx_rate_bps=0, tx_rate_bps=0)
WORK_WIFI = {"_id": "w-work", "site_id": "s", "name": "Work", "enabled": False, "security": "wpapsk", "is_guest": False,
             "x_passphrase": "(redacted)", "x_iapp_key": "(redacted)", "wlan_bands": ["5g", "6g"]}


def _vpn_msg(*records):
    return {"meta": {"rc": "ok", "message": "vpn-connection:sync"}, "data": list(records)}


class _Dev(FakeDevice):
    def __init__(self, dev_id, name, type_id, props, state_types):
        super().__init__(dev_id, name, props, type_id)
        zero = {"Boolean": False, "Number": 0, "String": ""}
        self.states = {k: zero[t] for k, t in state_types.items()}
        self.states["onOffState"] = False
        self.ui = {}

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]
            if "uiValue" in s:
                self.ui[s["key"]] = s["uiValue"]


def _env(env, on=False):
    p, fake = env
    p._debug = False
    cdev = FakeDevice(1, "Controller", {"captureControllerMessages": "true"} if on else {}, "unifiController")
    nord = fake.devices.add(_Dev(50, "VPN: NordVPN (US)", "vpnNetwork", {"controllerId": "1", "networkId": NORD_ID}, VPN_STATE_TYPES))
    appbox = fake.devices.add(_Dev(51, "VPN: AppBoxes (NL)", "vpnNetwork", {"controllerId": "1", "networkId": APPBOX_ID}, VPN_STATE_TYPES))
    sensor = fake.devices.add(_Dev(52, "Network: Old read-only", "vlanNetwork", {"controllerId": "1", "networkId": "n-old"}, {"status": "String"}))
    wifi = fake.devices.add(_Dev(60, "Wi-Fi Work", "wlanDevice", {"controllerId": "1", "wlanId": "w-work"}, WLAN_STATE_TYPES))
    calls = []
    api = type("Api", (), {"get_wlans": lambda s: calls.append("wlans") or [], "get_clients": lambda s: calls.append("clients") or [],
                           "get_networks": lambda s: calls.append("networks") or []})()
    p.controllers = {1: {"device": cdev, "network_api": api, "network_devices": {}, "clients": {}, "ports": {}, "cameras": {},
                         "vlan_networks": {NORD_ID: 50, APPBOX_ID: 51, "n-old": 52}, "wlans": {"w-work": 60}}}
    p.logger.infos, p.logger.warnings, p.logger.errors, p.logger.debugs = [], [], [], []
    p.logger.debug = lambda m: p.logger.debugs.append(m)
    return p, p.controllers[1], {"nord": nord, "appbox": appbox, "sensor": sensor, "wifi": wifi}, calls


# ================================================================== instant Wi-Fi updates
def test_switching_a_wifi_network_off_in_the_unifi_app_shows_at_once_without_asking_the_controller(env):
    p, c, d, calls = _env(env)
    d["wifi"].states.update(clientCount=4, status="enabled", onOffState=True)
    p._on_network_ws(1, {"meta": {"rc": "ok", "message": "wlanconf:sync"}, "data": [WORK_WIFI]})
    w = d["wifi"]
    assert w.states["status"] == "disabled" and w.states["onOffState"] is False and w.ui["onOffState"] == "Disabled"
    assert w.states["wlanName"] == "Work" and w.states["security"] == "wpapsk"
    assert w.states["clientCount"] == 4                                                    # the count is left alone
    assert calls == []                                                                     # no request was made


def test_and_switching_it_back_on_shows_just_as_fast(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, {"meta": {"message": "wlanconf:sync"}, "data": [WORK_WIFI]})
    p._on_network_ws(1, {"meta": {"message": "wlanconf:sync"}, "data": [dict(WORK_WIFI, enabled=True)]})
    assert d["wifi"].states["status"] == "enabled" and d["wifi"].ui["onOffState"] == "Enabled"


def test_other_wifi_networks_and_junk_in_the_message_are_ignored(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, {"meta": {"message": "wlanconf:sync"}, "data": [dict(WORK_WIFI, _id="someone-elses"), "junk", None, {"no": "id"}]})
    p._on_network_ws(1, {"meta": {"message": "wlanconf:sync"}, "data": "nonsense"})
    p._on_network_ws(1, {"meta": {"message": "wlanconf:sync"}})
    assert d["wifi"].states["status"] == "" and calls == [] and p.logger.errors == []


def test_these_two_messages_are_used_so_they_are_no_longer_captured_as_unknown(env):
    p, c, d, calls = _env(env, on=True)
    p._on_network_ws(1, {"meta": {"message": "wlanconf:sync"}, "data": [WORK_WIFI]})
    p._on_network_ws(1, _vpn_msg(NORD_MSG))
    assert [m for m in p.logger.infos if "[Message capture]" in m] == []


# ================================================================== VPN connection status
def test_a_connected_vpn_connection_shows_its_status_rates_tunnel_and_connect_time(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, _vpn_msg(NORD_MSG))
    n = d["nord"].states
    assert (n["connected"], n["connectionStatus"], n["tunnelAddress"]) == (True, "connected", "10.5.0.2")
    assert (n["rxKbps"], n["txKbps"]) == (0.7, 1.4)
    assert n["connectedSince"] == plugin.Plugin._sensor_time(ASSOC) and len(n["connectedSince"]) == 19
    assert d["appbox"].states["connected"] is False                                        # a different connection is untouched


def test_two_connections_in_one_message_each_update_their_own_device(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, _vpn_msg(NORD_MSG, APPBOX_MSG))
    assert d["nord"].states["tunnelAddress"] == "10.5.0.2" and d["appbox"].states["tunnelAddress"] == "10.44.0.2"
    assert d["nord"].states["rxKbps"] == 0.7 and d["appbox"].states["rxKbps"] == 0.0


def test_anything_other_than_connected_reads_as_not_connected_with_the_controllers_own_word(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, _vpn_msg(NORD_MSG))
    p._on_network_ws(1, _vpn_msg(dict(NORD_MSG, status="CONNECTING")))
    n = d["nord"].states
    assert n["connected"] is False and n["connectionStatus"] == "connecting" and n["connectedSince"] == ""
    p._on_network_ws(1, _vpn_msg(dict(NORD_MSG, status="DISCONNECTED", rx_rate_bps=0, tx_rate_bps=0)))
    assert n["connected"] is False and n["connectionStatus"] == "disconnected" and n["rxKbps"] == 0.0


def test_a_connection_message_for_an_unknown_network_a_report_only_device_or_junk_is_ignored(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, _vpn_msg(dict(NORD_MSG, network_id="not-ours"), dict(NORD_MSG, network_id="n-old"), "junk", None,
                                 dict(NORD_MSG, network_id=None)))
    p._on_network_ws(1, {"meta": {"message": "vpn-connection:sync"}, "data": "nonsense"})
    assert d["nord"].states["connected"] is False and d["sensor"].states["status"] == "" and p.logger.errors == []


def test_a_message_missing_fields_does_not_fail(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, _vpn_msg({"network_id": NORD_ID, "status": "CONNECTED", "rx_rate_bps": "x", "tx_rate_bps": None}))
    n = d["nord"].states
    assert n["connected"] is True and (n["rxKbps"], n["txKbps"]) == (0.0, 0.0) and n["connectedSince"] == "" and n["tunnelAddress"] == ""


def test_switching_a_vpn_network_off_marks_it_not_connected_even_after_a_connected_message(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, _vpn_msg(NORD_MSG))
    assert d["nord"].states["connected"] is True
    off = [{"_id": NORD_ID, "name": "NordVPN (US)", "purpose": "vpn-client", "enabled": False, "ip_subnet": "10.5.0.2/16"}]
    p._update_vlannetwork_states(1, NORD_ID, off, {"by_id": {}, "by_name": {}})
    n = d["nord"].states
    assert (n["connected"], n["connectionStatus"], n["rxKbps"], n["txKbps"]) == (False, "disabled", 0.0, 0.0) and n["status"] == "disabled"


def test_the_routine_refresh_does_not_overwrite_a_connected_vpn(env):
    p, c, d, calls = _env(env)
    p._on_network_ws(1, _vpn_msg(NORD_MSG))
    on = [{"_id": NORD_ID, "name": "NordVPN (US)", "purpose": "vpn-client", "enabled": True, "ip_subnet": "10.5.0.2/16"}]
    p._update_vlannetwork_states(1, NORD_ID, on, {"by_id": {}, "by_name": {}})
    assert d["nord"].states["connected"] is True and d["nord"].states["tunnelAddress"] == "10.5.0.2"


def test_the_new_states_are_declared_only_on_the_switch_and_the_rates_stay_out_of_the_sql_logger():
    for k, t in {"connected": "Boolean", "connectionStatus": "String", "connectedSince": "String", "tunnelAddress": "String",
                 "rxKbps": "Number", "txKbps": "Number"}.items():
        assert VPN_STATE_TYPES[k] == t
    assert plugin.SQL_IGNORE["vpnNetwork"] == "rxKbps,txKbps"
    root = ET.parse(SERVER / "Devices.xml").getroot()
    assert "connected" not in [s.get("id") for d in root.iter("Device") if d.get("id") == "vlanNetwork" for s in d.iter("State")]


# ================================================================== the end of a burst is captured too
def _burst(p, n):
    for i in range(n):
        p._on_network_ws(1, {"meta": {"message": "dpiapp:sync"}, "data": [{"seq": i, "xput_download": 0.0 if i < n - 1 else 934.2}]})


def _lines(p):
    return [m for m in p.logger.infos if m.startswith("[Message capture]")]


def test_the_last_message_of_a_burst_is_logged_once_the_burst_goes_quiet(env, monkeypatch):
    p, c, d, calls = _env(env, on=True)
    t0 = plugin.time.time()
    _burst(p, 13)
    assert len(_lines(p)) == 3 + 1                                                         # 3 samples, and the "seen 10 times" line
    p._flush_message_capture(c, t0 + 1)                                                    # still arriving: nothing yet
    assert len(_lines(p)) == 4
    p._flush_message_capture(c, t0 + plugin.MESSAGE_CAPTURE_QUIET_SEC + 1)
    last = _lines(p)[-1]
    assert "dpiapp:sync (latest of 13 so far)" in last and json.loads(last.split("): ", 1)[1])["data"][0]["xput_download"] == 934.2
    p._flush_message_capture(c, t0 + 999)
    assert len(_lines(p)) == 5                                                             # not repeated while nothing new arrives


def test_a_later_burst_is_captured_again_up_to_a_limit_and_a_slow_trickle_cannot_flood(env):
    p, c, d, calls = _env(env, on=True)
    _burst(p, 5)
    for k in range(40):
        _burst(p, 1)
        p._flush_message_capture(c, plugin.time.time() + 1000 + k)
    flushed = [m for m in _lines(p) if "latest of" in m]
    assert len(flushed) == plugin.MESSAGE_CAPTURE_MAX_FLUSHES


def test_nothing_is_flushed_with_the_capture_off_or_when_there_is_nothing_pending(env):
    p, c, d, calls = _env(env, on=False)
    _burst(p, 8)
    p._flush_message_capture(c, 10 ** 12)
    assert _lines(p) == []
    p, c, d, calls = _env(env, on=True)
    p._flush_message_capture(c, 10 ** 12)
    p._flush_message_capture(None, 10 ** 12)
    assert _lines(p) == []


def test_a_message_within_the_first_samples_is_not_logged_twice(env):
    p, c, d, calls = _env(env, on=True)
    _burst(p, 3)
    p._flush_message_capture(c, 10 ** 12)
    assert len(_lines(p)) == 3 and all("latest of" not in m for m in _lines(p))


def test_the_flushed_message_has_its_secrets_hidden(env):
    p, c, d, calls = _env(env, on=True)
    for i in range(4):
        p._on_network_ws(1, {"meta": {"message": "dpiapp:sync"}, "data": [{"n": i, "x_authkey": "SECRETKEY123456", "city": "Exampleton"}]})
    p._flush_message_capture(c, 10 ** 12)
    last = _lines(p)[-1]
    assert "latest of 4" in last and "SECRETKEY123456" not in last and "Exampleton" not in last


def test_the_polling_tick_flushes(env):
    p, fake = env
    calls = []
    p._maybe_retry_services = lambda *a, **k: None
    p._refresh_policy_devices = lambda *a, **k: None
    p._check_event_feed_health = lambda cid: None
    p._maybe_resync_rtsp = lambda cid, now: None
    p._flush_message_capture = lambda controller, now: calls.append(now)
    p.controllers = {1: {"stats_interval_sec": 0, "sanity_interval_sec": 0, "last_stats_at": 0, "last_sanity_at": 0}}
    p._poll_controller(1, 4321.0)
    assert calls == [4321.0]
