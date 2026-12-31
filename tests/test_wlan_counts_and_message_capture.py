"""Client counts on Wi-Fi (WLAN) devices, and the opt-in "Capture controller messages" diagnostic.

WLAN devices used to be refreshed only when they started or were switched from Indigo, and showed no client counts. They now
join the shared once-a-minute refresh, which asks the controller for the active clients once however many VLAN and Wi-Fi
devices there are. The capture logs samples of controller messages and events the plugin does not act on yet, so a feature
(VPN connections, speed tests ...) can be built on what the controller really sends rather than a guess.
"""

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
WLAN_STATES = {s.get("id"): s.find("ValueType").text
               for d in ET.parse(SERVER / "Devices.xml").getroot().iter("Device") if d.get("id") == "wlanDevice"
               for s in d.iter("State")}

ILLUMINATE = {"_id": "w-ill", "name": "Illuminate", "enabled": True, "security": "wpapsk", "is_guest": False}
GUESTWIFI = {"_id": "w-guest", "name": "Guest WiFi", "enabled": False, "security": "open", "is_guest": True}
TWIN = {"_id": "w-twin", "name": "Illuminate", "enabled": True, "security": "wpapsk"}              # a second network broadcasting the same name
WLANS = [ILLUMINATE, GUESTWIFI]
CLIENTS = [{"mac": "a4:00:00:00:00:01", "essid": "Illuminate"}, {"mac": "a4:00:00:00:00:02", "essid": "Illuminate", "is_wired": False},
           {"mac": "a4:00:00:00:00:03", "essid": "Guest WiFi"}, {"mac": "a4:00:00:00:00:04", "is_wired": True},
           {"mac": "a4:00:00:00:00:05", "essid": "Illuminate", "is_wired": True}, {"mac": "a4:00:00:00:00:06"}, "junk", None]


class _Wlan(FakeDevice):
    def __init__(self, dev_id, name, wlan_id):
        super().__init__(dev_id, name, {"controllerId": "1", "wlanId": wlan_id}, "wlanDevice")
        zero = {"Boolean": False, "Number": 0, "String": ""}
        self.states = {k: zero[t] for k, t in WLAN_STATES.items()}
        self.states["onOffState"] = False
        self.ui = {}

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]
            if "uiValue" in s:
                self.ui[s["key"]] = s["uiValue"]


class _Api:
    def __init__(self, wlans=None, clients=None, clients_fail=False):
        self.wlans = WLANS if wlans is None else wlans
        self.clients = CLIENTS if clients is None else clients
        self.clients_fail, self.calls = clients_fail, []

    def get_wlans(self):
        self.calls.append("wlans")
        return self.wlans

    def get_clients(self):
        self.calls.append("clients")
        if self.clients_fail:
            raise RuntimeError("HTTP 500")
        return self.clients

    def get_networks(self):
        self.calls.append("networks")
        return []

    def get_firewall_policies(self):
        return []

    def get_traffic_routes(self):
        return []

    def get_port_forwards(self):
        return []


def _setup(env, api=None, wlan_ids=("w-ill", "w-guest"), extra_controller=None):
    p, fake = env
    p._debug = False
    api = api or _Api()
    devs = {w: fake.devices.add(_Wlan(80 + i, f"Wi-Fi {w}", w)) for i, w in enumerate(wlan_ids)}
    p.controllers = {1: {"network_api": api, "wlans": {w: d.id for w, d in devs.items()}, "firewall_policies": {}, "traffic_routes": {},
                         "port_forwards": {}, "vlan_networks": {}, "wan_devices": {}, **(extra_controller or {})}}
    p.logger.infos, p.logger.warnings, p.logger.errors, p.logger.debugs = [], [], [], []
    p.logger.debug = lambda m: p.logger.debugs.append(m)
    return p, api, devs


# ================================================================== client counts on Wi-Fi devices
def test_counts_are_per_wifi_name_and_ignore_wired_clients_and_junk():
    assert plugin.Plugin._wlan_client_counts(_Api()) == {"Illuminate": 2, "Guest WiFi": 1}


def test_a_failed_client_request_means_no_counts_and_not_zeros():
    assert plugin.Plugin._wlan_client_counts(_Api(clients_fail=True)) is None
    assert plugin.Plugin._wlan_client_counts(_Api(clients="nonsense")) == {}


def test_a_wifi_device_shows_its_clients_and_keeps_every_state_it_had(env):
    p, api, devs = _setup(env)
    p._update_wlan_states(1, "w-ill", WLANS, {"Illuminate": 2, "Guest WiFi": 1})
    d = devs["w-ill"]
    assert d.states["clientCount"] == 2 and d.states["wlanName"] == "Illuminate" and d.states["security"] == "wpapsk"
    assert d.states["isGuest"] is False and d.states["status"] == "enabled" and d.states["onOffState"] is True and d.ui["onOffState"] == "Enabled"
    p._update_wlan_states(1, "w-guest", WLANS, {"Illuminate": 2, "Guest WiFi": 1})
    g = devs["w-guest"]
    assert g.states["clientCount"] == 1 and g.states["isGuest"] is True and g.ui["onOffState"] == "Disabled"


def test_a_wifi_name_nobody_is_on_reads_zero(env):
    p, api, devs = _setup(env)
    p._update_wlan_states(1, "w-guest", WLANS, {"Illuminate": 2})
    assert devs["w-guest"].states["clientCount"] == 0


def test_two_networks_with_the_same_wifi_name_each_show_the_total_for_that_name(env):
    p, api, devs = _setup(env, _Api(wlans=[ILLUMINATE, TWIN]), wlan_ids=("w-ill", "w-twin"))
    p._refresh_policy_devices(1, now=1000.0)
    assert devs["w-ill"].states["clientCount"] == 2 and devs["w-twin"].states["clientCount"] == 2


def test_without_counts_the_client_count_is_left_alone(env):
    p, api, devs = _setup(env)
    devs["w-ill"].states["clientCount"] = 7
    p._update_wlan_states(1, "w-ill", WLANS, None)
    assert devs["w-ill"].states["clientCount"] == 7 and devs["w-ill"].states["status"] == "enabled"


def test_starting_a_device_fetches_the_list_itself_but_does_not_ask_for_clients(env):
    p, api, devs = _setup(env)
    p._update_wlan_states(1, "w-ill")
    assert api.calls == ["wlans"] and devs["w-ill"].states["wlanName"] == "Illuminate"


def test_a_deleted_wifi_network_or_a_failing_controller_is_reported(env):
    p, api, devs = _setup(env, _Api(wlans=[GUESTWIFI]))
    p._update_wlan_states(1, "w-ill")
    assert devs["w-ill"].states["status"] == "Error: WLAN not found (deleted?)"
    api.get_wlans = lambda: (_ for _ in ()).throw(RuntimeError("HTTP 503"))
    p._update_wlan_states(1, "w-ill")
    assert devs["w-ill"].states["status"] == "Error: HTTP 503"


# ================================================================== the shared refresh
def test_the_refresh_updates_every_wifi_device_with_one_request_for_wifi_and_one_for_clients(env):
    p, api, devs = _setup(env)
    p._refresh_policy_devices(1, now=1000.0)
    assert api.calls == ["wlans", "clients"]
    assert devs["w-ill"].states["clientCount"] == 2 and devs["w-guest"].states["clientCount"] == 1


def test_clients_are_asked_for_once_even_when_vlan_and_wifi_devices_both_want_them(env):
    p, api, devs = _setup(env, extra_controller={"vlan_networks": {"n1": 99}})
    fake_vlan = FakeDevice(99, "Network: MooLAN", {"controllerId": "1", "networkId": "n1"}, "vlanNetwork")
    plugin.indigo.devices.add(fake_vlan)
    fake_vlan.states = {}
    p._apply_device_states = lambda d, states: None
    p._refresh_policy_devices(1, now=1000.0)
    assert api.calls.count("clients") == 1 and api.calls.count("wlans") == 1


def test_a_wifi_network_switched_off_in_the_unifi_app_shows_up_at_the_next_refresh(env):
    p, api, devs = _setup(env)
    p._refresh_policy_devices(1, now=1000.0)
    assert devs["w-ill"].states["status"] == "enabled"
    api.wlans = [dict(ILLUMINATE, enabled=False), GUESTWIFI]
    p._refresh_policy_devices(1, now=1000.0 + plugin.POLICY_REFRESH_SEC + 1)
    assert devs["w-ill"].states["status"] == "disabled" and devs["w-ill"].ui["onOffState"] == "Disabled"


def test_a_failed_client_request_does_not_stop_the_wifi_refresh(env):
    p, api, devs = _setup(env, _Api(clients_fail=True))
    devs["w-ill"].states["clientCount"] = 5
    p._refresh_policy_devices(1, now=1000.0)
    assert devs["w-ill"].states["clientCount"] == 5 and devs["w-ill"].states["wlanName"] == "Illuminate"


def test_with_no_wifi_devices_nothing_is_requested(env):
    p, api, devs = _setup(env, wlan_ids=())
    p._refresh_policy_devices(1, now=1000.0)
    assert api.calls == []


def test_the_client_count_state_is_declared_and_the_old_states_are_kept():
    assert WLAN_STATES["clientCount"] == "Number"
    assert {"wlanName", "security", "isGuest", "status"} <= set(WLAN_STATES)


# ================================================================== capture controller messages
def _capture_env(env, on=True):
    p, fake = env
    p._debug = False
    cdev = FakeDevice(1, "Controller", {"captureControllerMessages": "true"} if on else {}, "unifiController")
    p.controllers = {1: {"device": cdev, "network_devices": {}, "clients": {}, "ports": {}, "cameras": {}}}
    p.logger.infos, p.logger.warnings, p.logger.errors, p.logger.debugs = [], [], [], []
    p.logger.debug = lambda m: p.logger.debugs.append(m)
    return p


def _msg(kind, data=None, **extra):
    return {"meta": {"rc": "ok", "message": kind}, "data": data if data is not None else [{"x": 1}], **extra}


def _captured(p):
    return [m for m in p.logger.infos if m.startswith("[Message capture]")]


def test_nothing_is_captured_unless_it_is_switched_on(env):
    p = _capture_env(env, on=False)
    p._on_network_ws(1, _msg("dpiapp:sync"))
    p._parse_network_event(1, {"key": "EVT_SOMETHING_NEW", "msg": "x"})
    assert _captured(p) == []


def test_a_few_samples_of_each_unrecognised_message_are_logged_then_it_goes_quiet_with_milestones(env):
    p = _capture_env(env)
    for i in range(100):
        p._on_network_ws(1, _msg("vpn:connect", [{"n": i}]))
    lines = _captured(p)
    assert [m.split(":")[0] for m in lines[:3]] == ["[Message capture] vpn", "[Message capture] vpn", "[Message capture] vpn"]
    assert "(sample 1 of 3)" in lines[0] and "(sample 3 of 3)" in lines[2]
    assert lines[3] == "[Message capture] vpn:connect: seen 10 times" and lines[4] == "[Message capture] vpn:connect: seen 100 times"
    assert len(lines) == 5
    assert json.loads(lines[0].split("): ", 1)[1])["data"] == [{"n": 0}]


def test_each_kind_of_message_is_counted_separately(env):
    p = _capture_env(env)
    for kind in ("vpn:connect", "firewallrule:sync", "dpiapp:sync", "vpn:connect"):
        p._on_network_ws(1, _msg(kind))
    assert [m.split(" (sample")[0] for m in _captured(p)] == ["[Message capture] vpn:connect", "[Message capture] firewallrule:sync",
                                                              "[Message capture] dpiapp:sync", "[Message capture] vpn:connect"]


@pytest.mark.parametrize("handled", sorted(plugin.NETWORK_WS_HANDLED))
def test_a_message_the_plugin_already_uses_is_never_captured(env, handled):
    p = _capture_env(env)
    p._apply_netdev_state = lambda *a, **k: None
    p._update_client_states = lambda *a, **k: None
    p._parse_network_event = lambda *a, **k: None
    p._on_network_ws(1, _msg(handled, []))
    assert _captured(p) == []


def test_the_handled_list_is_exactly_what_the_handler_acts_on():
    """If a message type is ever handled (or dropped) in _on_network_ws, NETWORK_WS_HANDLED must change with it, or the capture
    would log a message the plugin already uses, or miss one it no longer does."""
    import ast
    import inspect
    import textwrap
    tree = ast.parse(textwrap.dedent(inspect.getsource(plugin.Plugin._on_network_ws)))
    handled = set()
    for node in ast.walk(tree):
        if (isinstance(node, ast.Compare) and isinstance(node.left, ast.Name) and node.left.id == "msg_type"
                and len(node.ops) == 1 and isinstance(node.ops[0], ast.In) and isinstance(node.comparators[0], ast.Tuple)):
            handled |= {e.value for e in node.comparators[0].elts if isinstance(e, ast.Constant)}
    assert handled == set(plugin.NETWORK_WS_HANDLED) and len(handled) == 14


def test_what_is_logged_has_addresses_keys_and_places_hidden(env):
    p = _capture_env(env)
    p._on_network_ws(1, _msg("vpn:connect", [{"x_authkey": "SECRETKEY123456", "remote_ip": "81.2.69.142", "city": "Exampleton",
                                              "lan_ip": "10.0.99.5", "user": "mike"}]))
    text = _captured(p)[0]
    for secret in ("SECRETKEY123456", "81.2.69.142", "Exampleton"):
        assert secret not in text, secret
    assert "10.0.99.5" in text and '"user": "mike"' in text


def test_a_very_long_message_is_cut_and_says_so(env):
    p = _capture_env(env)
    p._on_network_ws(1, _msg("dpiapp:sync", [{"blob": "y" * 20000}]))
    text = _captured(p)[0]
    assert "... (cut: " in text and len(text) < plugin.MESSAGE_CAPTURE_CHARS + 300


def test_a_message_with_no_type_is_labelled_not_lost(env):
    p = _capture_env(env)
    p._on_network_ws(1, {"data": [{"x": 1}]})
    assert _captured(p)[0].startswith("[Message capture] (no message type) (sample 1 of 3)")


def test_unrecognised_event_keys_are_captured_as_events_and_known_ones_are_not(env):
    p = _capture_env(env)
    p._parse_network_event(1, {"key": "EVT_VPN_Connected", "msg": "User connected to WireGuard-Server", "user": "mike"})
    p._parse_network_event(1, {"key": "EVT_WU_Connected", "msg": "ordinary", "user": "a4:00:00:00:00:09"})
    lines = _captured(p)
    assert len(lines) == 1 and lines[0].startswith("[Message capture] event:EVT_VPN_Connected (sample 1 of 3)") and "WireGuard-Server" in lines[0]


def test_the_debug_line_for_an_unrecognised_event_is_still_written_when_debug_is_on(env):
    p = _capture_env(env, on=False)
    p._debug = True
    p._parse_network_event(1, {"key": "EVT_VPN_Connected", "msg": "hello"})
    assert any("Unrecognised UniFi event key: EVT_VPN_Connected" in m for m in p.logger.debugs)


def test_a_capture_that_fails_never_disturbs_normal_handling(env, monkeypatch):
    p = _capture_env(env)
    seen = []
    p.controllers[1]["network_devices"] = {"aa:bb:cc:dd:ee:ff": 5}
    p._apply_netdev_state = lambda cid, mac, d: seen.append(mac)

    def boom(payload):
        raise RuntimeError("cannot serialise")

    monkeypatch.setattr(plugin, "redact_payload", boom)
    p._on_network_ws(1, _msg("vpn:connect"))                                           # the capture fails ...
    p._on_network_ws(1, _msg("device:update", [{"mac": "AA:BB:CC:DD:EE:FF"}]))        # ... and the next real message is still handled
    assert seen == ["aa:bb:cc:dd:ee:ff"] and _captured(p) == []


def test_a_message_that_is_handled_is_still_handled_with_capture_on(env):
    p = _capture_env(env)
    seen = []
    p.controllers[1]["network_devices"] = {"aa:bb:cc:dd:ee:ff": 5}
    p._apply_netdev_state = lambda cid, mac, d: seen.append(mac)
    p._on_network_ws(1, _msg("device:sync", [{"mac": "aa:bb:cc:dd:ee:ff"}]))
    assert seen == ["aa:bb:cc:dd:ee:ff"] and _captured(p) == []


def test_the_capture_setting_is_a_controller_tick_box_that_defaults_to_off():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    ctrl = next(d for d in root.iter("Device") if d.get("id") == "unifiController")
    field = next(f for f in ctrl.iter("Field") if f.get("id") == "captureControllerMessages")
    assert (field.get("type"), field.get("defaultValue"), field.get("visibleBindingId")) == ("checkbox", "false", "enableNetwork")
    unas = next(d for d in root.iter("Device") if d.get("id") == "unifiDriveController")
    assert not any(f.get("id") == "captureControllerMessages" for f in unas.iter("Field"))
