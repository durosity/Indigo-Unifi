"""UniFi Network (VLAN) devices: one read-only device per network, with client counts.

Requested for VLANs including the VPN networks (issue #11). The records are modelled on a real controller's Networks
page - the default LAN (VLAN 1, no tag), VLANs 3, 4, 5, 7 and 9, each /24 with a DHCP server - plus a guest network,
a WireGuard VPN (whose record carries a private key) and the WAN side. Key names are the documented `networkconf` ones.
"""

import inspect
import json
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"

LAN = {"_id": "net-lan", "name": "MooLAN", "purpose": "corporate", "vlan_enabled": False, "ip_subnet": "10.0.1.1/24",
       "enabled": True, "dhcpd_enabled": True, "dhcpd_start": "10.0.1.6", "dhcpd_stop": "10.0.1.254", "networkgroup": "LAN"}
VINTAGE = {"_id": "net-vintage", "name": "Vintage", "purpose": "corporate", "vlan_enabled": True, "vlan": 9,
           "ip_subnet": "10.0.9.1/24", "enabled": True, "dhcpd_enabled": True, "dhcpd_start": "10.0.9.100", "dhcpd_stop": "10.0.9.248"}
IDIOT = {"_id": "net-idiot", "name": "IdIOT", "purpose": "corporate", "vlan_enabled": True, "vlan": "4",
         "ip_subnet": "10.0.4.1/24", "enabled": False, "dhcpd_enabled": False}
GUEST = {"_id": "net-guest", "name": "Guests", "purpose": "guest", "vlan_enabled": True, "vlan": 20, "ip_subnet": "10.0.20.1/24", "enabled": True}
WIREGUARD = {"_id": "net-wg", "name": "WireGuard VPN", "purpose": "remote-user-vpn", "vpn_type": "wireguard-server",
             "ip_subnet": "10.0.6.1/24", "enabled": True, "x_wireguard_private_key": "PRIVKEY-SECRET", "wireguard_client_preshared_key": "PSK-SECRET"}
WAN = {"_id": "net-wan", "name": "Zen", "purpose": "wan", "wan_type": "dhcp", "wan_networkgroup": "WAN"}
NETWORKS = [LAN, VINTAGE, IDIOT, GUEST, WIREGUARD, WAN]
CLIENTS = [{"mac": "a4:00:00:00:00:01", "network_id": "net-lan", "network": "MooLAN"}, {"mac": "a4:00:00:00:00:02", "network_id": "net-lan", "network": "MooLAN"},
           {"mac": "a4:00:00:00:00:03", "network_id": "net-vintage", "network": "Vintage"}, {"mac": "a4:00:00:00:00:04", "network": "Guests"},
           "junk", None]


class _Api:
    def __init__(self, networks=None, clients=None, clients_fail=False):
        self.networks = NETWORKS if networks is None else networks
        self.clients = CLIENTS if clients is None else clients
        self.clients_fail, self.calls = clients_fail, []

    def get_networks(self):
        self.calls.append("networks")
        return self.networks

    def get_clients(self):
        self.calls.append("clients")
        if self.clients_fail:
            raise RuntimeError("HTTP 500")
        return self.clients

    def get_firewall_policies(self):
        return []

    def get_traffic_routes(self):
        return []

    def get_port_forwards(self):
        return []


def _setup(env, api=None, registered=("net-lan",)):
    p, fake = env
    p._debug = False
    api = api or _Api()
    ids = {}
    for i, nid in enumerate(registered):
        dev = fake.devices.add(FakeDevice(60 + i, f"Network {nid}", {"controllerId": "1", "networkId": nid}, "vlanNetwork"))
        dev.states = {}
        ids[nid] = 60 + i
    fake.devices.add(FakeDevice(1, "Controller", {}, "unifiController"))
    p.controllers = {1: {"network_api": api, "vlan_networks": ids, "firewall_policies": {}, "traffic_routes": {}, "port_forwards": {}}}
    applied = []
    p._apply_device_states = lambda dev, states: applied.append((dev.id, {s["key"]: s["value"] for s in states}, states))
    p.logger.debugs = []
    p.logger.debug = lambda msg: p.logger.debugs.append(msg)
    return p, api, applied


# ------------------------------------------------------------------ reading a record
def test_the_default_lan_is_vlan_1_with_its_subnet_gateway_and_dhcp_range():
    v = plugin.Plugin._vlan_network_values(LAN)
    assert (v["name"], v["vlan_id"], v["purpose"], v["subnet"], v["gateway"]) == ("MooLAN", 1, "corporate", "10.0.1.0/24", "10.0.1.1")
    assert (v["dhcp"], v["range"], v["enabled"], v["guest"], v["vpn"]) == (True, "10.0.1.6 - 10.0.1.254", True, False, "")


def test_a_tagged_vlan_keeps_its_own_id_even_when_the_controller_sends_it_as_text():
    assert plugin.Plugin._vlan_network_values(VINTAGE)["vlan_id"] == 9
    assert plugin.Plugin._vlan_network_values(IDIOT)["vlan_id"] == 4
    assert plugin.Plugin._vlan_network_values(GUEST)["vlan_id"] == 20 and plugin.Plugin._vlan_network_values(GUEST)["guest"] is True


def test_a_vpn_network_has_no_vlan_and_reports_its_type():
    v = plugin.Plugin._vlan_network_values(WIREGUARD)
    assert (v["vlan_id"], v["purpose"], v["vpn"], v["subnet"]) == (0, "remote-user-vpn", "wireguard-server", "10.0.6.0/24")


def test_a_disabled_network_without_dhcp_reads_that_way():
    v = plugin.Plugin._vlan_network_values(IDIOT)
    assert (v["enabled"], v["dhcp"], v["range"]) == (False, False, "")


@pytest.mark.parametrize("record", [{}, {"name": None}, {"vlan": None, "ip_subnet": None}, {"vlan": "abc", "ip_subnet": "not a subnet"},
                                    {"vlan": "", "dhcpd_start": "10.0.0.2"}])
def test_odd_or_missing_fields_never_fail_the_read(record):
    v = plugin.Plugin._vlan_network_values(record)
    assert v["name"] == "Unknown" and v["vlan_id"] == 0 and v["enabled"] is True and v["range"] == ""


def test_an_unparseable_subnet_is_kept_as_given():
    v = plugin.Plugin._vlan_network_values({"ip_subnet": "not a subnet"})
    assert (v["subnet"], v["gateway"]) == ("not a subnet", "")


# ------------------------------------------------------------------ clients per network
def test_clients_are_counted_by_network_id_with_a_fallback_to_the_name():
    c = plugin.Plugin._network_client_counts(_Api())
    assert c["by_id"] == {"net-lan": 2, "net-vintage": 1} and c["by_name"] == {"Guests": 1}


def test_a_failed_client_request_gives_no_counts_instead_of_zeros():
    assert plugin.Plugin._network_client_counts(_Api(clients_fail=True)) is None
    assert plugin.Plugin._network_client_counts(_Api(clients="not a list")) == {"by_id": {}, "by_name": {}}


# ------------------------------------------------------------------ updating a device
def test_every_state_comes_from_the_record_and_the_client_list(env):
    p, api, applied = _setup(env, registered=("net-vintage",))
    p._update_vlannetwork_states(1, "net-vintage")
    s = applied[-1][1]
    assert (s["networkName"], s["vlanId"], s["purpose"], s["subnet"], s["gatewayAddress"]) == ("Vintage", 9, "corporate", "10.0.9.0/24", "10.0.9.1")
    assert (s["dhcpEnabled"], s["dhcpRange"], s["isGuest"], s["vpnType"]) == (True, "10.0.9.100 - 10.0.9.248", False, "")
    assert s["status"] == "enabled" and s["onOffState"] is True and s["clientCount"] == 1


def test_the_on_off_state_says_enabled_or_disabled(env):
    p, api, applied = _setup(env, registered=("net-idiot",))
    p._update_vlannetwork_states(1, "net-idiot")
    states = applied[-1][2]
    onoff = next(s for s in states if s["key"] == "onOffState")
    assert onoff["value"] is False and onoff["uiValue"] == "Disabled" and applied[-1][1]["status"] == "disabled"


def test_a_guest_network_counts_its_clients_by_name_when_they_carry_no_id(env):
    p, api, applied = _setup(env, registered=("net-guest",))
    p._update_vlannetwork_states(1, "net-guest")
    assert applied[-1][1]["clientCount"] == 1 and applied[-1][1]["isGuest"] is True


def test_lists_passed_in_mean_no_requests(env):
    p, api, applied = _setup(env, registered=("net-lan",))
    p._update_vlannetwork_states(1, "net-lan", NETWORKS, {"by_id": {"net-lan": 7}, "by_name": {}})
    assert api.calls == [] and applied[-1][1]["clientCount"] == 7


def test_without_counts_the_client_count_is_left_alone(env):
    p, api, applied = _setup(env, _Api(clients_fail=True), registered=("net-lan",))
    p._update_vlannetwork_states(1, "net-lan")
    assert "clientCount" not in applied[-1][1] and applied[-1][1]["networkName"] == "MooLAN"


def test_a_deleted_network_or_a_failing_controller_is_reported_in_status(env):
    p, api, applied = _setup(env, _Api(networks=[LAN]), registered=("net-vintage",))
    p._update_vlannetwork_states(1, "net-vintage")
    assert applied[-1][1] == {"status": "Error: Network not found (deleted?)"}
    api.get_networks = lambda: (_ for _ in ()).throw(RuntimeError("HTTP 503"))
    p._update_vlannetwork_states(1, "net-vintage")
    assert applied[-1][1] == {"status": "Error: HTTP 503"}


# ------------------------------------------------------------------ linking
def test_a_device_links_itself_and_fills_its_states_at_start(env):
    p, api, applied = _setup(env, registered=())
    dev = FakeDevice(70, "New network", {"controllerId": "1", "networkId": "net-lan"}, "vlanNetwork")
    p._get_controller = lambda d: (1, p.controllers[1])
    import indigo
    indigo.devices.add(dev)
    dev.states = {}
    p._setup_vlannetwork_link(dev)
    assert p.controllers[1]["vlan_networks"] == {"net-lan": 70} and applied[-1][1]["networkName"] == "MooLAN"


@pytest.mark.parametrize("props,controller,message", [({"networkId": "net-lan"}, None, "Waiting for controller"),
                                                      ({"networkId": ""}, {"network_api": object()}, "Error: No network selected"),
                                                      ({"networkId": "net-lan"}, {"device": object()}, "Error: Network not enabled")])
def test_linking_explains_why_it_cannot(env, props, controller, message):
    p, api, applied = _setup(env, registered=())
    dev = FakeDevice(71, "N", props, "vlanNetwork")
    p._get_controller = lambda d: (1, controller)
    p._setup_vlannetwork_link(dev)
    assert applied[-1][1] == {"status": message}


# ------------------------------------------------------------------ the shared periodic refresh
def test_one_request_per_kind_however_many_network_devices_there_are(env):
    p, api, applied = _setup(env, registered=("net-lan", "net-vintage", "net-guest"))
    p._refresh_policy_devices(1, now=1000.0)
    assert sorted(api.calls) == ["clients", "networks"]
    assert sorted(a[0] for a in applied) == [60, 61, 62]
    assert {a[1]["networkName"]: a[1]["clientCount"] for a in applied} == {"MooLAN": 2, "Vintage": 1, "Guests": 1}


def test_the_refresh_waits_for_its_interval_and_a_failed_client_list_does_not_stop_it(env):
    p, api, applied = _setup(env, _Api(clients_fail=True), registered=("net-lan",))
    p._refresh_policy_devices(1, now=1000.0)
    assert len(applied) == 1 and "clientCount" not in applied[0][1]
    n = len(api.calls)
    p._refresh_policy_devices(1, now=1000.0 + plugin.POLICY_REFRESH_SEC - 1)
    assert len(api.calls) == n


def test_other_kinds_still_refresh_the_same_way_as_before(env):
    p, api, applied = _setup(env, registered=())
    api.get_traffic_routes = lambda: [{"_id": "rt1", "description": "VPN", "enabled": True}]
    p.controllers[1]["traffic_routes"] = {"rt1": 40}
    import indigo
    dev = indigo.devices.add(FakeDevice(40, "Route", {}, "trafficRoute"))
    dev.states = {}
    p._refresh_policy_devices(1, now=1000.0)
    assert applied and applied[-1][1]["routeDescription"] == "VPN"


# ------------------------------------------------------------------ the dialog's list and discovery
def test_the_list_offers_every_network_but_not_the_wan_side(env):
    p, api, applied = _setup(env)
    out = p.getNetworkConfList(valuesDict={"controllerId": "1"})
    assert [label for _, label in out] == ["MooLAN (VLAN 1)", "Vintage (VLAN 9)", "IdIOT (VLAN 4)", "Guests (VLAN 20)", "WireGuard VPN"]
    assert "net-wan" not in [v for v, _ in out]


def test_the_list_says_what_to_do_when_there_is_nothing(env):
    p, api, applied = _setup(env, _Api(networks=[]))
    assert p.getNetworkConfList(valuesDict={"controllerId": "1"}) == [(plugin.LIST_ID_NONE, "(none found - pick the controller above first)")]


def _discovery(env):
    p, api, applied = _setup(env, registered=())
    made = []
    p._create_or_skip = lambda name, type_id, props, folder=0: made.append((name, type_id, props)) or types.SimpleNamespace(name=name)
    p._folder_for = lambda vd, cid: 0
    return p, made


def test_discovery_creates_a_device_for_every_network_except_the_wan(env):
    p, made = _discovery(env)
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    assert [m[0] for m in made] == ["Network: MooLAN", "Network: Vintage", "Network: IdIOT", "Network: Guests", "VPN: WireGuard VPN"]
    assert [m[1] for m in made] == ["vlanNetwork"] * 4 + ["vpnNetwork"]                   # a VPN network is a switch, the rest report only
    assert made[0][2] == {"controllerId": "1", "networkId": "net-lan"}
    assert any("5 new device(s) created, 5 total" in m for m in p.logger.infos)


def test_discovery_does_not_duplicate_devices_that_exist(env):
    p, fake = env
    p._debug = False
    p._warned_missing_folders = set()
    fake.devices.add(FakeDevice(1, "Controller", {"createFolderId": "0"}, "unifiController"))
    existing = fake.devices.add(FakeDevice(80, "Network: MooLAN", {"controllerId": "1", "networkId": "net-lan"}, "vlanNetwork"))
    p.controllers = {1: {"network_api": _Api()}}
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    assert [k["name"] for k in fake.created] == ["Network: Vintage", "Network: IdIOT", "Network: Guests", "VPN: WireGuard VPN"]
    assert all(k["props"]["networkId"] in ("net-vintage", "net-idiot", "net-guest", "net-wg") for k in fake.created)


def test_discovery_says_so_when_the_network_application_is_not_connected(env):
    p, fake = env
    p.controllers = {1: {}}
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    assert any("Cannot discover networks" in m for m in p.logger.errors)


def test_the_menu_action_discovers_networks(env):
    p, made = _discovery(env)
    p.menuDiscoverVlanNetworks(types.SimpleNamespace(props={"controllerId": "1"}))
    assert len(made) == 5


# ------------------------------------------------------------------ the dump button
def test_the_dump_hides_a_vpn_networks_keys_but_keeps_what_diagnosis_needs(env):
    p, api, applied = _setup(env)
    p.dumpVlanNetworkPayload({"controllerId": "1", "networkId": "net-wg"}, "vlanNetwork", 60)
    text = "\n".join(p.logger.infos)
    assert "Raw network payload" in text and "wireguard-server" in text and "10.0.6.1/24" in text
    assert "PRIVKEY-SECRET" not in text and "PSK-SECRET" not in text and "(redacted)" in text


def test_the_dump_asks_for_a_network_when_none_is_picked_and_reports_a_missing_one(env):
    p, api, applied = _setup(env)
    p.dumpVlanNetworkPayload({"controllerId": "1", "networkId": plugin.LIST_ID_NONE}, "vlanNetwork", 60)
    assert any("pick one first" in m for m in p.logger.warnings)
    p.dumpVlanNetworkPayload({"controllerId": "1", "networkId": "zzz"}, "vlanNetwork", 60)
    assert any("Network not found" in m for m in p.logger.errors)


# ------------------------------------------------------------------ saving the dialog
def test_saving_without_a_network_is_refused_with_a_clear_message(env):
    p, api, applied = _setup(env)
    ok, vd, errors = p.validateDeviceConfigUi({"controllerId": "1", "networkId": plugin.LIST_ID_NONE}, "vlanNetwork", 0)
    assert ok is False and "networkId" in errors
    assert p.validateDeviceConfigUi({"controllerId": "1", "networkId": "net-lan"}, "vlanNetwork", 0)[0] is True


# ------------------------------------------------------------------ read-only, and declared
def test_the_device_can_not_change_a_network():
    source = inspect.getsource(plugin.Plugin._update_vlannetwork_states) + inspect.getsource(plugin.Plugin.createVlanNetworkDevices)
    assert "set_" not in source and "_legacy_request" not in source and "put" not in source.lower().replace("input", "")
    assert "vlanNetwork" not in inspect.getsource(plugin.Plugin.actionControlDevice)       # no on/off command is ever mapped to it


def test_the_device_and_action_are_declared():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == "vlanNetwork")
    assert dev.get("type") == "sensor" and dev.find("Name").text == "UniFi Network (VLAN)"
    states = {s.get("id"): s.find("ValueType").text for s in dev.iter("State")}
    assert states == {"networkName": "String", "purpose": "String", "vlanId": "Number", "subnet": "String", "gatewayAddress": "String",
                      "dhcpEnabled": "Boolean", "dhcpRange": "String", "isGuest": "Boolean", "vpnType": "String", "clientCount": "Number", "status": "String", "zoneName": "String"}
    fields = {f.get("id"): f for f in dev.iter("Field")}
    assert fields["networkId"].find("List").get("method") == "getNetworkConfList"
    assert fields["dumpPayloadButton"].find("CallbackMethod").text == "dumpVlanNetworkPayload"
    actions = {a.get("id"): a for a in ET.parse(SERVER / "Actions.xml").getroot().iter("Action")}
    assert actions["menuDiscoverVlanNetworks"].find("Name").text == "Discover Networks / VLANs (wired and VPN)"
    assert hasattr(plugin.Plugin, actions["menuDiscoverVlanNetworks"].find("CallbackMethod").text)
