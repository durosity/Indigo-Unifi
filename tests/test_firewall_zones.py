"""Firewall zone names (Internal, External, VPN ...) on network, VPN, network-switch, WAN and firewall-policy devices.

A UDM Pro's zones were seen in the UniFi app (Internal: the LANs; External: the internet lines and VPN *connections*; VPN: the VPN *servers*) and the
plugin's records already carry the ids (`firewall_zone_id` on a network, `source.zone_id` / `destination.zone_id` on a policy). What had not been seen is the
zone LIST itself, so it is read two ways (the app's own v2 `firewall/zone`, then the official Integration API), defensively, cached, and says in the Event
Log whether it worked.
"""

import copy
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice
from test_wan_connections import GATEWAY, NETWORKS, _Api as _WanApi, _setup as _wan_setup

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
Z_INT, Z_EXT, Z_VPN = "zone-internal-id", "zone-external-id", "zone-vpn-id"
# the v2 shape (as the UniFi app asks for it) and the Integration API's shape
V2_ZONES = [{"_id": Z_INT, "name": "Internal", "zone_key": "internal", "network_ids": ["net-lan", "net-work"]},
            {"_id": Z_EXT, "name": "External", "zone_key": "external", "network_ids": ["net-wan"]},
            {"_id": Z_VPN, "name": "VPN", "zone_key": "vpn", "network_ids": []}]
INTEGRATION_ZONES = {"offset": 0, "limit": 200, "count": 3, "totalCount": 3,
                     "data": [{"id": Z_INT, "name": "Internal", "networkIds": ["net-lan"], "metadata": {"origin": "SYSTEM_DEFINED"}},
                              {"id": Z_EXT, "name": "External", "networkIds": [], "metadata": {"origin": "SYSTEM_DEFINED"}}]}


# ================================================================== reading the zone list from the controller
class _NetApi(plugin.UnifiNetworkAPI):
    def __init__(self, v2=None, integration=None, sites=None):
        self.site, self.logger, self.calls = "default", None, []
        self.v2, self.integration = v2, integration
        self.sites = {"data": [{"id": "site-other", "internalReference": "other"}, {"id": "site-uuid", "internalReference": "default"}]} if sites is None else sites

    def _legacy_request(self, method, path, data=None, **kw):
        self.calls.append(("v2", path))
        if isinstance(self.v2, Exception):
            raise self.v2
        return self.v2

    def _integration_request(self, method, path, data=None, **kw):
        self.calls.append(("integration", path))
        if isinstance(self.integration, Exception):
            raise self.integration
        return self.sites if path.endswith("/sites") else self.integration


def test_a_zone_is_read_from_either_shape_and_junk_is_dropped():
    n = plugin.UnifiNetworkAPI._normalise_zone
    assert n(V2_ZONES[0]) == {"id": Z_INT, "name": "Internal", "network_ids": ["net-lan", "net-work"]}
    assert n(INTEGRATION_ZONES["data"][0]) == {"id": Z_INT, "name": "Internal", "network_ids": ["net-lan"]}
    assert n({"_id": "z", "name": "Hotspot"}) == {"id": "z", "name": "Hotspot", "network_ids": []}
    for junk in (None, "x", [], {}, {"_id": "z"}, {"name": "No id"}, {"_id": "", "name": "x"}):
        assert n(junk) is None
    assert plugin.UnifiNetworkAPI._zone_list(V2_ZONES)[2]["name"] == "VPN"
    assert [z["name"] for z in plugin.UnifiNetworkAPI._zone_list(INTEGRATION_ZONES)] == ["Internal", "External"]
    assert plugin.UnifiNetworkAPI._zone_list({"unexpected": 1}) == [] and plugin.UnifiNetworkAPI._zone_list(None) == []


def test_the_apps_own_route_is_tried_first_and_the_official_one_not_needed():
    api = _NetApi(v2=V2_ZONES)
    assert [z["name"] for z in api.get_firewall_zones()] == ["Internal", "External", "VPN"]
    assert api.calls == [("v2", "/proxy/network/v2/api/site/default/firewall/zone")]


@pytest.mark.parametrize("v2", [RuntimeError("HTTP 404"), [], {"nonsense": True}, "html"], ids=["error", "empty", "odd", "string"])
def test_when_the_first_route_gives_nothing_the_official_api_is_used_for_the_right_site(v2):
    api = _NetApi(v2=v2, integration=INTEGRATION_ZONES)
    assert [z["name"] for z in api.get_firewall_zones()] == ["Internal", "External"]
    assert api.calls[-1] == ("integration", "/proxy/network/integration/v1/sites/site-uuid/firewall/zones?limit=200")      # the site called "default", not just the first


def test_the_first_site_is_used_if_none_is_called_default():
    api = _NetApi(v2=[], integration=INTEGRATION_ZONES, sites={"data": [{"id": "only-site", "internalReference": "x"}]})
    api.get_firewall_zones()
    assert api.calls[-1][1].startswith("/proxy/network/integration/v1/sites/only-site/")


def test_if_neither_route_works_the_answer_is_nothing_never_an_error():
    for api in (_NetApi(v2=RuntimeError("a"), integration=RuntimeError("b")), _NetApi(v2=[], integration={"data": []}),
                _NetApi(v2=[], integration=[], sites={"data": []}), _NetApi(v2=[], integration=plugin.UnifiAuthError("no key"), sites=plugin.UnifiAuthError("no key"))):
        assert api.get_firewall_zones() == []


# ================================================================== the plugin's cached list and lookup
class _ZApi:
    def __init__(self, zones=None, fail=False):
        self.zones = [plugin.UnifiNetworkAPI._normalise_zone(z) for z in V2_ZONES] if zones is None else zones
        self.fail, self.zone_calls = fail, 0

    def get_firewall_zones(self):
        self.zone_calls += 1
        if self.fail:
            raise RuntimeError("HTTP 404")
        return copy.deepcopy(self.zones)


@pytest.fixture
def clock(monkeypatch):
    t = {"now": 1_800_000_000.0}
    monkeypatch.setattr(plugin.time, "time", lambda: t["now"])
    return t


def _p(env, api):
    p, fake = env
    p._debug = False
    p.controllers = {1: {"network_api": api}}
    p.logger.infos, p.logger.debugs = [], []
    p.logger.debug = lambda m: p.logger.debugs.append(m)
    return p, p.controllers[1]


def test_the_zone_list_is_read_once_and_kept_then_read_again_after_ten_minutes(env, clock):
    api = _ZApi()
    p, c = _p(env, api)
    for _ in range(5):
        p._zones(c)
    assert api.zone_calls == 1 and p.logger.infos == ["Firewall zones: Internal, External, VPN"]
    clock["now"] += plugin.ZONES_TTL_SEC
    p._zones(c)
    assert api.zone_calls == 2 and len(p.logger.infos) == 1                              # same list: nothing new to say
    api.zones = api.zones[:2]
    clock["now"] += plugin.ZONES_TTL_SEC
    p._zones(c)
    assert p.logger.infos[-1] == "Firewall zones: Internal, External"                    # the list changed: say so


def test_if_the_zones_cannot_be_read_it_says_so_once_and_retries_less_often(env, clock):
    api = _ZApi(fail=True)
    p, c = _p(env, api)
    for _ in range(4):
        assert p._zone_name(c, Z_INT) == ""
    assert api.zone_calls == 1 and p.logger.infos == ["Firewall zone names are not available from this controller (it did not return a zone list), so the zone states stay blank"]
    clock["now"] += plugin.ZONES_RETRY_SEC - 1
    p._zones(c)
    assert api.zone_calls == 1
    clock["now"] += 1
    p._zones(c)
    assert api.zone_calls == 2 and len(p.logger.infos) == 1                              # retried at five minutes; not said again
    api.fail = False
    clock["now"] += plugin.ZONES_RETRY_SEC
    assert p._zone_name(c, Z_INT) == "Internal" and p.logger.infos[-1] == "Firewall zones: Internal, External, VPN"


def test_a_failed_read_after_a_good_one_keeps_the_good_list_and_stays_quiet(env, clock):
    api = _ZApi()
    p, c = _p(env, api)
    assert p._zone_name(c, Z_EXT) == "External"
    api.fail = True
    clock["now"] += plugin.ZONES_TTL_SEC
    assert p._zone_name(c, Z_EXT) == "External" and len(p.logger.infos) == 1


def test_a_zone_is_named_by_its_id_or_failing_that_by_a_network_it_contains(env, clock):
    p, c = _p(env, _ZApi())
    assert p._zone_name(c, Z_VPN) == "VPN" and p._zone_name(c, None, "net-wan") == "External"
    assert p._zone_name(c, "unknown-id", "net-work") == "Internal"                        # an id the list doesn't know: the network still tells us
    assert p._zone_name(c, "unknown-id", "unknown-net") == "" and p._zone_name(c) == ""
    assert p._zones({})["by_id"] == {} and p._zones({"network_api": None})["ok"] is False


# ================================================================== on the devices
class _Dev(FakeDevice):
    def __init__(self, dev_id, name, type_id, network_id):
        super().__init__(dev_id, name, {"controllerId": "1", "networkId": network_id}, type_id)
        root = ET.parse(SERVER / "Devices.xml").getroot()
        d = next(x for x in root.iter("Device") if x.get("id") == type_id)
        zero = {"Boolean": False, "Number": 0, "String": ""}
        self.states = {s.get("id"): zero[s.find("ValueType").text] for s in d.iter("State")}
        self.states["onOffState"] = False

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]


LAN = {"_id": "net-lan", "name": "MooLAN", "purpose": "corporate", "enabled": True, "vlan_enabled": False, "ip_subnet": "10.0.1.1/24", "firewall_zone_id": Z_INT}
NORD = {"_id": "net-nord", "name": "NordVPN (US)", "purpose": "vpn-client", "enabled": True, "vpn_type": "wireguard-client", "ip_subnet": "10.5.0.2/16", "firewall_zone_id": Z_EXT}
SERVER_NET = {"_id": "net-wgs", "name": "WireGuard-Server", "purpose": "remote-user-vpn", "enabled": True, "vpn_type": "wireguard-server", "ip_subnet": "10.0.8.1/24", "firewall_zone_id": Z_VPN}


@pytest.mark.parametrize("type_id", ["vlanNetwork", "networkSwitch", "vpnNetwork"])
def test_every_kind_of_network_device_shows_its_zone(env, clock, type_id):
    p, fake = env
    p._debug = False
    for net, expected in ((LAN, "Internal"), (NORD, "External"), (SERVER_NET, "VPN")):
        dev = fake.devices.add(_Dev(10 + len(fake.devices._devices), f"{type_id} {net['name']}", type_id, net["_id"]))
        p.controllers = {1: {"network_api": _ZApi(), "vlan_networks": {net["_id"]: dev.id}}}
        p._update_vlannetwork_states(1, net["_id"], [net], {"by_id": {}, "by_name": {}})
        assert dev.states["zoneName"] == expected, (type_id, net["name"])


def test_a_network_whose_zone_id_is_missing_is_found_through_the_zone_that_lists_it(env, clock):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(_Dev(30, "Network: Work", "vlanNetwork", "net-work"))
    p.controllers = {1: {"network_api": _ZApi(), "vlan_networks": {"net-work": 30}}}
    net = {"_id": "net-work", "name": "Work", "purpose": "corporate", "enabled": True, "ip_subnet": "10.0.7.1/24"}               # no firewall_zone_id
    p._update_vlannetwork_states(1, "net-work", [net], {"by_id": {}, "by_name": {}})
    assert dev.states["zoneName"] == "Internal"


def test_with_no_zone_list_the_zone_reads_blank_and_everything_else_still_works(env, clock):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(_Dev(31, "Network: MooLAN", "vlanNetwork", "net-lan"))
    p.controllers = {1: {"network_api": _ZApi(fail=True), "vlan_networks": {"net-lan": 31}}}
    p._update_vlannetwork_states(1, "net-lan", [LAN], {"by_id": {}, "by_name": {}})
    assert dev.states["zoneName"] == "" and dev.states["networkName"] == "MooLAN" and dev.states["status"] == "enabled"


POLICY = {"_id": "pol-1", "name": "Block Internet", "enabled": True, "action": "BLOCK", "index": 10000, "hits": 5, "protocol": "all",
          "source": {"zone_id": Z_INT, "matching_target": "CLIENT", "client_macs": ["a", "b"]}, "destination": {"zone_id": Z_EXT, "matching_target": "ANY"}}


def test_a_firewall_policy_shows_its_source_and_destination_zones(env, clock):
    p, fake = env
    p._debug = False
    fake.devices.add(FakeDevice(21, "Block Internet", {"policyId": "pol-1"}, "firewallPolicy"))
    api = _ZApi()
    api.get_firewall_policies = lambda: [copy.deepcopy(POLICY)]
    p.controllers = {1: {"network_api": api, "firewall_policies": {"pol-1": 21}}}
    applied = []
    p._apply_device_states = lambda dev, states: applied.append({s["key"]: s["value"] for s in states})
    p._update_firewallpolicy_states(1, "pol-1")
    assert applied[-1]["sourceZone"] == "Internal" and applied[-1]["destinationZone"] == "External" and applied[-1]["sourceCount"] == 2
    p.controllers[1]["network_api"] = _ZApi(fail=True)
    p.controllers[1].pop("zones")
    p.controllers[1]["network_api"].get_firewall_policies = lambda: [copy.deepcopy(POLICY)]
    p._update_firewallpolicy_states(1, "pol-1")
    assert applied[-1]["sourceZone"] == "" and applied[-1]["destinationZone"] == "" and applied[-1]["policyName"] == "Block Internet"


def test_a_policy_with_no_zone_in_it_is_not_an_error(env, clock):
    p, fake = env
    p._debug = False
    fake.devices.add(FakeDevice(21, "Block Internet", {"policyId": "pol-1"}, "firewallPolicy"))
    api = _ZApi()
    api.get_firewall_policies = lambda: [{k: v for k, v in POLICY.items() if k not in ("source", "destination")}]
    p.controllers = {1: {"network_api": api, "firewall_policies": {"pol-1": 21}}}
    applied = []
    p._apply_device_states = lambda dev, states: applied.append({s["key"]: s["value"] for s in states})
    p._update_firewallpolicy_states(1, "pol-1")
    assert applied[-1]["sourceZone"] == "" and applied[-1]["destinationZone"] == ""


def test_a_wan_connection_shows_the_zone_of_its_network(env, clock):
    nets = copy.deepcopy(NETWORKS)
    for n in nets:
        if n.get("purpose") == "wan":
            n["firewall_zone_id"] = Z_EXT
    api = _WanApi(networks=nets)
    api.get_firewall_zones = lambda: [plugin.UnifiNetworkAPI._normalise_zone(z) for z in V2_ZONES]
    p, api, devs, fired = _wan_setup(env, api)
    p._update_wan_states(1, "wan1")
    assert devs["wan1"].states["zoneName"] == "External" and devs["wan3"].states["zoneName"] == ""        # wan3 not refreshed yet
    p._update_wan_states(1, "wan3")
    assert devs["wan1"].states["zoneName"] == "External" and devs["wan3"].states["zoneName"] == "External"
    assert p.controllers[1]["wan_zone_ids"]


def test_the_zone_states_are_declared_and_the_device_lists_stay_consistent():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    ids = {d.get("id"): [s.get("id") for s in d.iter("State")] for d in root.iter("Device")}
    for t in ("vlanNetwork", "networkSwitch", "vpnNetwork", "wanConnection"):
        assert ids[t].count("zoneName") == 1, t
    assert "sourceZone" in ids["firewallPolicy"] and "destinationZone" in ids["firewallPolicy"]
    assert ids["networkSwitch"] == ids["vlanNetwork"] and ids["vpnNetwork"][:len(ids["vlanNetwork"])] == ids["vlanNetwork"]
    assert plugin.ZONES_TTL_SEC == 600 and plugin.ZONES_RETRY_SEC == 300
