"""UniFi WAN connection devices, and the gateway's speed-test states.

The record is shaped exactly like a real UDM Pro's (checked field by field against a dump): `wan1` a fibre connection on
PPPoE that is up and carrying the traffic, `wan2` a spare port that is down, `wan3` a 5G backup that is up on standby;
`uplink` is the connection carrying traffic; `uptime_stats`, `last_wan_status` and `last_downtime_stats` are keyed
"WAN" / "WAN2" / "WAN3". Values are invented (a public example address, a made-up town).
"""

import copy
import json
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
PUBLIC = "81.2.69.142"
GW_MAC = "aa:00:00:00:00:10"
STATE_TYPES = {s.get("id"): s.find("ValueType").text
               for d in ET.parse(SERVER / "Devices.xml").getroot().iter("Device") if d.get("id") == "wanConnection"
               for s in d.iter("State")}

GATEWAY = {
    "type": "udm", "name": "Byrewood", "model": "UDMPRO", "mac": GW_MAC, "state": 1, "serial": "SERIAL-GW-1",
    "system-stats": {"cpu": "20", "mem": "60"},
    "wan1": {"up": True, "type": "ethernet", "name": "eth9", "ifname": "eth9", "uplink_ifname": "ppp0", "ip": PUBLIC,
             "latency": 6, "availability": 100, "speed": 10000, "max_speed": 10000, "media": "SFP+",
             "rx_rate": 66293, "tx_rate": 24304, "rx_bytes-r": 8286, "tx_bytes-r": 3038},
    "wan2": {"up": False, "type": "ethernet", "name": "eth8", "ifname": "eth8", "uplink_ifname": "eth8", "speed": 10,
             "rx_rate": 0, "tx_rate": 0},
    "wan3": {"up": True, "type": "wireless_5g", "name": "gre1", "ifname": "gre1", "uplink_ifname": "gre1", "ip": "10.194.233.10",
             "latency": 41, "availability": 100, "rx_rate": 0, "tx_rate": 0,
             "mbb": {"signal_pct": 45, "rat": "LTE", "lte_rsrp": -106}},
    "uplink": {"name": "ppp0", "comment": "WAN", "up": True, "latency": 6, "ip": PUBLIC, "speedtest_status": "Idle",
               "speedtest_lastrun": 0, "xput_down": 0.0, "xput_up": 0.0},
    "uptime_stats": {"WAN": {"availability": 100.0, "latency_average": 7, "uptime": 14719, "time_period": 14712},
                     "WAN2": {"downtime": 14751, "monitors": []},
                     "WAN3": {"availability": 100.0, "latency_average": 37, "uptime": 14457}},
    "last_wan_status": {"WAN": "online", "WAN3": "online"},
    "last_wan_interfaces": {"WAN": {"ip": PUBLIC, "alive": True}, "WAN3": {"ip": "10.194.233.10", "alive": True}},
    "last_downtime_stats": {"WAN2": 14751, "WAN3": 264},
    "speedtest-status": {"latency": 0, "rundate": 0, "runtime": 0, "status_summary": 0, "xput_download": 0.0, "xput_upload": 0.0,
                         "server": {"cc": "GB", "city": "Londonton", "lat": 51.5, "lon": -0.12, "provider": "Example"}},
    "geo_info": {"WAN": {"address": PUBLIC, "city": "Exampleton", "latitude": 54.97, "longitude": -1.61, "isp_name": "Example ISP"}},
}
NETWORKS = [{"_id": "n1", "name": "MooLAN", "purpose": "corporate"},
            {"_id": "w1", "name": "Zen", "purpose": "wan", "wan_networkgroup": "WAN"},
            {"_id": "w2", "name": "WAN2", "purpose": "wan", "wan_networkgroup": "WAN2"},
            {"_id": "w3", "name": "Sky 5G", "purpose": "wan", "wan_networkgroup": "WAN3"}]


def _gw(**changes):
    g = copy.deepcopy(GATEWAY)
    g.update(changes)
    return g


def _failover(g):
    """The fibre has failed and the 5G backup is carrying the traffic."""
    g["wan1"]["up"] = False
    g["uplink"] = {"name": "gre1", "comment": "WAN3", "up": True, "speedtest_status": "Idle"}
    g["last_wan_status"] = {"WAN3": "online"}
    g["last_wan_interfaces"] = {"WAN3": {"ip": "10.194.233.10", "alive": True}}
    g["uptime_stats"]["WAN"] = {"downtime": 12}
    return g


class _Wan(FakeDevice):
    def __init__(self, dev_id, name, key):
        super().__init__(dev_id, name, {"controllerId": "1", "wanKey": key}, "wanConnection")
        zero = {"Boolean": False, "Number": 0, "String": ""}
        self.states = {k: zero[t] for k, t in STATE_TYPES.items()}
        self.states["onOffState"] = False
        self.ui = {}

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]
            if "uiValue" in s:
                self.ui[s["key"]] = s["uiValue"]


class _Api:
    def __init__(self, gateway=None, networks=None):
        self.gateway = GATEWAY if gateway is None else gateway
        self.networks = NETWORKS if networks is None else networks
        self.calls = []

    def get_devices(self):
        self.calls.append("devices")
        return [{"type": "usw", "name": "Switch"}, self.gateway] if self.gateway else [{"type": "usw", "name": "Switch"}]

    def get_networks(self):
        self.calls.append("networks")
        if isinstance(self.networks, Exception):
            raise self.networks
        return self.networks

    def get_firewall_policies(self):
        return []

    def get_traffic_routes(self):
        return []

    def get_port_forwards(self):
        return []


def _setup(env, api=None, keys=("wan1", "wan2", "wan3")):
    p, fake = env
    p._debug = False
    api = api or _Api()
    devs = {}
    for i, key in enumerate(keys):
        devs[key] = fake.devices.add(_Wan(70 + i, f"WAN {key}", key))
    p.controllers = {1: {"network_api": api, "wan_devices": {k: d.id for k, d in devs.items()},
                         "firewall_policies": {}, "traffic_routes": {}, "port_forwards": {}}}
    fired = []
    p._fire_trigger = lambda trigger_id, d, predicate=None: fired.append((trigger_id, d.name))
    p.logger.infos, p.logger.errors, p.logger.warnings = [], [], []
    p.logger.debugs = []
    p.logger.debug = lambda m: p.logger.debugs.append(m)
    return p, api, devs, fired


# ================================================================== reading a record
def test_the_fibre_connection_is_online_and_carrying_the_traffic():
    v = plugin.Plugin._wan_values(GATEWAY, "wan1")
    assert (v["status"], v["online"], v["active"], v["link_up"]) == ("active", True, True, True)
    assert (v["type"], v["ifname"], v["ip"]) == ("ethernet", "ppp0", PUBLIC)
    assert (v["latency"], v["availability"], v["uptime"], v["downtime"], v["speed"]) == (6, 100.0, 14719, 0, 10000)
    assert (v["rx_mbps"], v["tx_mbps"]) == (0.07, 0.02)                                # rx_rate is bits per second


def test_the_5g_backup_is_online_but_on_standby():
    v = plugin.Plugin._wan_values(GATEWAY, "wan3")
    assert (v["status"], v["online"], v["active"]) == ("standby", True, False)
    assert (v["type"], v["ifname"], v["latency"], v["downtime"]) == ("wireless_5g", "gre1", 41, 264)


def test_the_unplugged_port_is_offline_and_says_for_how_long():
    v = plugin.Plugin._wan_values(GATEWAY, "wan2")
    assert (v["status"], v["online"], v["active"], v["link_up"]) == ("offline", False, False, False)
    assert (v["latency"], v["uptime"], v["downtime"], v["speed"]) == (0, 0, 14751, 0)


def test_after_a_failover_the_backup_is_active_and_the_fibre_offline():
    g = _failover(_gw())
    assert plugin.Plugin._wan_values(g, "wan3")["status"] == "active"
    assert plugin.Plugin._wan_values(g, "wan1")["status"] == "offline"


def test_when_the_fibre_is_reachable_but_the_backup_carries_traffic_the_fibre_is_standby():
    g = _gw()
    g["uplink"] = {"name": "gre1"}
    assert plugin.Plugin._wan_values(g, "wan1")["status"] == "standby"
    assert plugin.Plugin._wan_values(g, "wan3")["status"] == "active"


def test_with_every_connection_down_none_is_active():
    g = _gw()
    for k in ("wan1", "wan3"):
        g[k]["up"] = False
    g["last_wan_status"], g["last_wan_interfaces"] = {}, {}
    assert [plugin.Plugin._wan_values(g, k)["status"] for k in ("wan1", "wan2", "wan3")] == ["offline"] * 3


def test_a_link_that_is_up_but_cannot_reach_the_internet_is_offline_not_standby():
    g = _gw()
    g["last_wan_status"] = {"WAN": "offline", "WAN3": "online"}
    v = plugin.Plugin._wan_values(g, "wan1")
    assert (v["link_up"], v["online"], v["status"], v["active"]) == (True, False, "offline", False)


def test_the_interface_list_is_used_when_there_is_no_status_entry():
    g = _gw()
    g["last_wan_status"] = {}
    assert plugin.Plugin._wan_values(g, "wan1")["online"] is True                       # alive in last_wan_interfaces


def test_an_older_controller_that_reports_neither_falls_back_to_the_link_state():
    g = _gw()
    g["last_wan_status"], g["last_wan_interfaces"] = {}, {}
    assert plugin.Plugin._wan_values(g, "wan1")["online"] is True and plugin.Plugin._wan_values(g, "wan2")["online"] is False


def test_rates_fall_back_to_bytes_per_second_and_junk_reads_as_zero():
    g = _gw()
    del g["wan1"]["rx_rate"], g["wan1"]["tx_rate"]
    v = plugin.Plugin._wan_values(g, "wan1")
    assert (v["rx_mbps"], v["tx_mbps"]) == (0.07, 0.02)                                 # 8286 and 3038 bytes/s, x 8
    g["wan1"].update(latency="x", rx_bytes_r=None)
    g["wan1"]["rx_bytes-r"] = None
    assert plugin.Plugin._wan_values(g, "wan1")["latency"] == 0 and plugin.Plugin._wan_values(g, "wan1")["rx_mbps"] == 0.0


def test_a_connection_with_hardly_any_fields_does_not_fail():
    v = plugin.Plugin._wan_values({"wan1": {}}, "wan1")
    assert (v["status"], v["latency"], v["ip"], v["name"]) == ("offline", 0, "", "WAN")


def test_connections_are_found_in_order_and_other_keys_are_ignored():
    g = {"wan2": {}, "wan10": {}, "wan1": {}, "wan3": {}, "wan4": "nope", "wanx": {}, "uplink": {}}
    assert plugin.Plugin._wan_keys(g) == ["wan1", "wan2", "wan3", "wan10"]
    assert [plugin.Plugin._wan_group(k) for k in ("wan1", "wan2", "wan3")] == ["WAN", "WAN2", "WAN3"]


# ================================================================== the names you gave the connections
def test_the_connections_take_the_names_from_the_network_list(env):
    p, api, devs, fired = _setup(env)
    names = p._wan_friendly_names(p.controllers[1], api)
    assert names == {"WAN": "Zen", "WAN2": "WAN2", "WAN3": "Sky 5G"}
    assert plugin.Plugin._wan_values(GATEWAY, "wan1", names)["name"] == "Zen"
    assert plugin.Plugin._wan_values(GATEWAY, "wan3", names)["name"] == "Sky 5G"


def test_the_names_are_kept_for_a_while_then_read_again(env, monkeypatch):
    p, api, devs, fired = _setup(env)
    p._wan_friendly_names(p.controllers[1], api)
    p._wan_friendly_names(p.controllers[1], api)
    assert api.calls.count("networks") == 1
    real = plugin.time.time()
    monkeypatch.setattr(plugin.time, "time", lambda: real + plugin.WAN_NAMES_TTL_SEC + 1)
    p._wan_friendly_names(p.controllers[1], api)
    assert api.calls.count("networks") == 2


def test_when_the_names_cannot_be_read_the_plain_labels_are_used_and_old_names_kept(env, monkeypatch):
    p, api, devs, fired = _setup(env, _Api(networks=RuntimeError("HTTP 500")))
    assert p._wan_friendly_names(p.controllers[1], api) == {}
    assert plugin.Plugin._wan_values(GATEWAY, "wan3", {})["name"] == "WAN3"
    p2, api2, _, _ = _setup(env)
    p2._wan_friendly_names(p2.controllers[1], api2)
    api2.networks = RuntimeError("HTTP 500")
    real = plugin.time.time()
    monkeypatch.setattr(plugin.time, "time", lambda: real + plugin.WAN_NAMES_TTL_SEC + 1)
    assert p2._wan_friendly_names(p2.controllers[1], api2)["WAN"] == "Zen"             # an outage doesn't lose the names


# ================================================================== the devices
def test_each_device_shows_its_own_connection(env):
    p, api, devs, fired = _setup(env)
    for key in devs:
        p._update_wan_states(1, key)
    a, b, c = devs["wan1"].states, devs["wan2"].states, devs["wan3"].states
    assert (a["wanName"], a["status"], a["isActive"], a["online"], a["linkUp"]) == ("Zen", "active", True, True, True)
    assert (a["publicIp"], a["latencyMs"], a["availabilityPercent"], a["uptimeSeconds"], a["interfaceName"]) == (PUBLIC, 6, 100.0, 14719, "ppp0")
    assert (a["rxMbps"], a["txMbps"], a["linkSpeedMbps"], a["wanType"]) == (0.07, 0.02, 10000, "ethernet")
    assert (b["status"], b["online"], b["linkUp"], b["downtimeSeconds"]) == ("offline", False, False, 14751)
    assert (c["wanName"], c["status"], c["isActive"], c["latencyMs"], c["wanType"]) == ("Sky 5G", "standby", False, 41, "wireless_5g")
    # what Indigo's device list shows is the role; the on/off value stays "internet reachable"
    assert devs["wan1"].states["onOffState"] is True and devs["wan1"].ui["onOffState"] == "Active"
    assert devs["wan2"].states["onOffState"] is False and devs["wan2"].ui["onOffState"] == "Offline"
    assert devs["wan3"].states["onOffState"] is True and devs["wan3"].ui["onOffState"] == "Standby"


def test_the_device_list_text_follows_a_failover_and_back(env):
    p, api, devs, fired = _setup(env)
    shown = lambda: [devs[k].ui["onOffState"] for k in ("wan1", "wan2", "wan3")]
    for key in devs:
        p._update_wan_states(1, key)
    assert shown() == ["Active", "Offline", "Standby"]
    failed_over = _failover(_gw())
    for key in devs:
        p._update_wan_states(1, key, failed_over)
    assert shown() == ["Offline", "Offline", "Active"]
    assert devs["wan3"].states["onOffState"] is True and devs["wan1"].states["onOffState"] is False
    for key in devs:
        p._update_wan_states(1, key, _gw())
    assert shown() == ["Active", "Offline", "Standby"]


def test_the_first_reading_after_a_start_fires_nothing(env):
    p, api, devs, fired = _setup(env)
    for key in devs:
        p._update_wan_states(1, key)
    assert fired == []


def test_a_failover_fires_went_offline_and_became_active(env):
    p, api, devs, fired = _setup(env)
    for key in devs:
        p._update_wan_states(1, key)
    api.gateway = _failover(_gw())
    for key in devs:
        p._update_wan_states(1, key, api.gateway)
    assert sorted(fired) == [("wanBecameActive", "WAN wan3"), ("wanWentOffline", "WAN wan1")]


def test_the_return_of_the_fibre_fires_came_online_and_became_active_and_the_backup_returns_to_standby(env):
    p, api, devs, fired = _setup(env)
    api.gateway = _failover(_gw())
    for key in devs:
        p._update_wan_states(1, key, api.gateway)
    fired.clear()
    for key in devs:
        p._update_wan_states(1, key, _gw())
    assert sorted(fired) == [("wanBecameActive", "WAN wan1"), ("wanCameOnline", "WAN wan1")]
    assert devs["wan3"].states["status"] == "standby"


def test_nothing_fires_while_nothing_changes(env):
    p, api, devs, fired = _setup(env)
    for _ in range(3):
        for key in devs:
            p._update_wan_states(1, key)
    assert fired == []


def test_an_error_is_shown_in_status_and_does_not_look_like_an_outage(env):
    p, api, devs, fired = _setup(env, _Api(gateway=False))
    api.gateway = None
    p._update_wan_states(1, "wan1")
    assert devs["wan1"].states["status"] == "Error: Gateway not found" and fired == []
    api.gateway = _gw()
    del api.gateway["wan3"]
    p._update_wan_states(1, "wan3")
    assert devs["wan3"].states["status"] == "Error: wan3 is not reported by the gateway"
    api.get_devices = lambda: (_ for _ in ()).throw(RuntimeError("HTTP 503"))
    p._update_wan_states(1, "wan1")
    assert devs["wan1"].states["status"] == "Error: HTTP 503" and fired == []


def test_a_device_links_itself_and_fills_in_at_start(env):
    p, fake = env
    p._debug = False
    api = _Api()
    dev = fake.devices.add(_Wan(90, "New WAN", "wan3"))
    p.controllers = {1: {"network_api": api, "wan_devices": {}}}
    p._get_controller = lambda d: (1, p.controllers[1])
    p._fire_trigger = lambda *a, **k: None
    p._setup_wan_link(dev)
    assert p.controllers[1]["wan_devices"] == {"wan3": 90} and dev.states["wanName"] == "Sky 5G"


@pytest.mark.parametrize("props,controller,message", [({"wanKey": "wan1"}, None, "Waiting for controller"),
                                                      ({"wanKey": ""}, {"network_api": object()}, "Error: No WAN connection selected"),
                                                      ({"wanKey": "wan1"}, {"device": object()}, "Error: Network not enabled")])
def test_linking_explains_why_it_cannot(env, props, controller, message):
    p, fake = env
    dev = _Wan(91, "N", "wan1")
    dev.pluginProps = dict(props)
    written = []
    p._apply_device_states = lambda d, states: written.append({s["key"]: s["value"] for s in states})
    p._get_controller = lambda d: (1, controller)
    p._setup_wan_link(dev)
    assert written[-1] == {"status": message}


# ================================================================== the shared refresh and failover events
def test_one_request_for_the_gateway_and_names_read_once_however_many_devices(env):
    p, api, devs, fired = _setup(env)
    p._refresh_policy_devices(1, now=1000.0)
    assert api.calls.count("devices") == 1 and api.calls.count("networks") == 1
    assert {d.states["wanName"] for d in devs.values()} == {"Zen", "WAN2", "Sky 5G"}
    p._refresh_policy_devices(1, now=1000.0 + plugin.POLICY_REFRESH_SEC + 1)
    assert api.calls.count("devices") == 2 and api.calls.count("networks") == 1         # names are kept


def test_no_wan_devices_means_no_requests(env):
    p, api, devs, fired = _setup(env, keys=())
    p._refresh_policy_devices(1, now=1000.0)
    assert api.calls == []


def test_a_failover_event_schedules_an_immediate_refresh_a_moment_later(env, monkeypatch):
    p, api, devs, fired = _setup(env)
    made = []

    class _Timer:
        def __init__(self, delay, fn, args=()):
            made.append((delay, fn, args))
            self.daemon = False

        def start(self):
            pass

    monkeypatch.setattr(plugin.threading, "Timer", _Timer)
    cdev = FakeDevice(1, "Controller", {}, "unifiController")
    p.controllers[1].update({"network_devices": {}, "clients": {}, "device": cdev})
    p._apply_device_states = lambda d, states: None
    p._parse_network_event(1, {"key": "EVT_GW_WANTransition", "msg": "WAN failover"})
    assert [(m[0], m[1].__name__) for m in made] == [(plugin.WAN_REFRESH_DELAY_SEC, "_refresh_wan_now")]
    p._parse_network_event(1, {"key": "EVT_AP_Restarted", "msg": "x"})
    assert len(made) == 1                                                               # other events don't


def test_the_scheduled_refresh_updates_every_wan_device_and_fires_the_triggers(env):
    p, api, devs, fired = _setup(env)
    for key in devs:
        p._update_wan_states(1, key)
    api.gateway = _failover(_gw())
    p._refresh_wan_now(1)
    assert devs["wan3"].states["status"] == "active" and ("wanBecameActive", "WAN wan3") in fired


def test_a_failed_scheduled_refresh_is_harmless(env):
    p, api, devs, fired = _setup(env)
    api.get_devices = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
    p._refresh_wan_now(1)
    p.controllers = {}
    p._refresh_wan_now(1)


# ================================================================== discovery, lists, dump
def _discovery(env):
    p, api, devs, fired = _setup(env, keys=())
    made = []
    p._create_or_skip = lambda name, type_id, props, folder=0: made.append((name, type_id, props)) or types.SimpleNamespace(name=name)
    p._folder_for = lambda vd, cid: 0
    return p, api, made


def test_discovery_creates_a_device_per_connection_named_as_you_named_them(env):
    p, api, made = _discovery(env)
    p.createWanDevices({"controllerId": "1"}, "unifiController", 1)
    assert [m[0] for m in made] == ["WAN: Zen", "WAN: WAN2", "WAN: Sky 5G"]
    assert all(m[1] == "wanConnection" for m in made) and made[2][2] == {"controllerId": "1", "wanKey": "wan3"}
    assert any("3 new device(s) created, 3 total" in m for m in p.logger.infos)


def test_discovery_does_not_duplicate_and_reports_problems(env):
    p, fake = env
    p._debug = False
    p._warned_missing_folders = set()
    fake.devices.add(FakeDevice(1, "Controller", {"createFolderId": "0"}, "unifiController"))
    fake.devices.add(FakeDevice(80, "WAN: Zen", {"controllerId": "1", "wanKey": "wan1"}, "wanConnection"))
    p.controllers = {1: {"network_api": _Api()}}
    p.logger.infos, p.logger.errors = [], []
    p.createWanDevices({"controllerId": "1"}, "unifiController", 1)
    assert [k["name"] for k in fake.created] == ["WAN: WAN2", "WAN: Sky 5G"]
    p.controllers = {1: {}}
    p.createWanDevices({"controllerId": "1"}, "unifiController", 1)
    p.controllers = {1: {"network_api": _Api(gateway=False)}}
    p.controllers[1]["network_api"].gateway = None
    p.createWanDevices({"controllerId": "1"}, "unifiController", 1)
    assert any("Network not connected" in m for m in p.logger.errors) and any("no gateway found" in m for m in p.logger.errors)


def test_the_menu_action_and_the_lists(env):
    p, api, made = _discovery(env)
    p.menuDiscoverWans(types.SimpleNamespace(props={"controllerId": "1"}))
    assert len(made) == 3
    assert [label for _, label in p.getWanList(valuesDict={"controllerId": "1"})] == ["Zen (wan1)", "WAN2 (wan2)", "Sky 5G (wan3)"]
    api.gateway = None
    assert p.getWanList(valuesDict={"controllerId": "1"}) == [(plugin.LIST_ID_NONE, "(none found - pick the controller above first)")]


def test_the_trigger_list_has_an_any_option_and_every_wan_device(env):
    p, api, devs, fired = _setup(env)
    out = p.getWanDeviceList()
    assert out[0] == (plugin.LIST_ID_ANY, "Any WAN Connection") and len(out) == 1 + len(list(plugin.indigo.devices.iter("self.wanConnection")))


def test_the_dump_shows_the_connection_and_hides_addresses_and_places(env):
    p, api, devs, fired = _setup(env)
    p.dumpWanPayload({"controllerId": "1", "wanKey": "wan1"}, "wanConnection", 70)
    text = "\n".join(p.logger.infos)
    assert "Raw WAN data from the gateway" in text and "ppp0" in text and "uptime_stats" in text and "active_uplink" in text
    for secret in (PUBLIC, "Londonton", "51.5"):
        assert secret not in text, secret
    p.dumpWanPayload({"controllerId": "1", "wanKey": plugin.LIST_ID_NONE}, "wanConnection", 70)
    p.dumpWanPayload({"controllerId": "1", "wanKey": "wan9"}, "wanConnection", 70)
    assert any("pick one first" in m for m in p.logger.warnings) and any("wan9 is not reported" in m for m in p.logger.errors)


# ================================================================== the gateway's speed test
def _netdev(env, payload):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(FakeDevice(5, "• Network - UDMP", {}, "networkDevice"))
    dev.states = {}
    p.controllers = {1: {"network_devices": {GW_MAC: 5}}}
    raw = []
    p._apply_device_states = lambda d, states: raw.append(list(states))
    p._fire_trigger = lambda *a, **k: None
    p._apply_netdev_state(1, GW_MAC, payload)
    return {s["key"]: s["value"] for s in raw[-1]}


def test_a_gateway_with_no_speed_test_yet_reads_zero_and_blank(env):
    s = _netdev(env, GATEWAY)
    assert (s["speedTestDownloadMbps"], s["speedTestUploadMbps"], s["speedTestPingMs"], s["speedTestLastRun"], s["speedTestStatus"]) == (0.0, 0.0, 0, "", "Idle")


def test_a_finished_speed_test_is_reported(env):
    g = _gw()
    g["speedtest-status"].update(xput_download=934.26, xput_upload=98.74, latency=7.4, rundate=1798570000)
    g["uplink"]["speedtest_status"] = "Idle"
    s = _netdev(env, g)
    assert (s["speedTestDownloadMbps"], s["speedTestUploadMbps"], s["speedTestPingMs"]) == (934.3, 98.7, 7)
    assert s["speedTestLastRun"] == plugin.Plugin._sensor_time(1798570000) and len(s["speedTestLastRun"]) == 19


def test_only_a_gateway_gets_speed_test_states(env):
    s = _netdev(env, {"type": "usw", "name": "Switch", "mac": GW_MAC, "state": 1, "port_table": [], "system-stats": {}})
    assert not any(k.startswith("speedTest") for k in s)


def test_junk_in_the_speed_test_does_not_fail(env):
    g = _gw()
    g["speedtest-status"] = "nonsense"
    g["uplink"] = None
    s = _netdev(env, g)
    assert s["speedTestDownloadMbps"] == 0.0 and s["speedTestStatus"] == ""


# ================================================================== declared
def test_the_device_the_action_and_the_triggers_are_declared():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == "wanConnection")
    assert dev.get("type") == "sensor" and dev.find("Name").text == "UniFi WAN Connection"
    assert set(STATE_TYPES) == {"wanName", "wanType", "interfaceName", "status", "linkUp", "online", "isActive", "publicIp", "latencyMs",
                                "availabilityPercent", "uptimeSeconds", "downtimeSeconds", "rxMbps", "txMbps", "linkSpeedMbps", "zoneName"}
    fields = {f.get("id"): f for f in dev.iter("Field")}
    assert fields["wanKey"].find("List").get("method") == "getWanList"
    assert fields["dumpPayloadButton"].find("CallbackMethod").text == "dumpWanPayload"
    nd = next(d for d in root.iter("Device") if d.get("id") == "networkDevice")
    assert {"speedTestDownloadMbps", "speedTestUploadMbps", "speedTestPingMs", "speedTestLastRun", "speedTestStatus"} <= {s.get("id") for s in nd.iter("State")}
    events = {e.get("id"): e for e in ET.parse(SERVER / "Events.xml").getroot().iter("Event")}
    for event_id, name in (("wanWentOffline", "WAN: Went Offline"), ("wanCameOnline", "WAN: Came Online"), ("wanBecameActive", "WAN: Became Active (Failover)")):
        assert events[event_id].find("Name").text == name and events[event_id].find(".//List").get("method") == "getWanDeviceList"
    actions = {a.get("id"): a for a in ET.parse(SERVER / "Actions.xml").getroot().iter("Action")}
    assert actions["menuDiscoverWans"].find("Name").text == "Discover WAN Connections" and hasattr(plugin.Plugin, "menuDiscoverWans")


def test_the_rate_states_stay_out_of_the_sql_logger_by_default(env):
    p, fake = env
    dev = types.SimpleNamespace(deviceTypeId="wanConnection", name="WAN", sharedProps={}, replaced=[])
    dev.replaceSharedPropsOnServer = lambda props: dev.replaced.append(dict(props))
    p._set_sql_ignore(dev)
    assert dev.replaced and dev.replaced[0]["sqlLoggerIgnoreStates"] == "rxMbps,txMbps"
