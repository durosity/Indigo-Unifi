"""UniFi Network Switch (an ordinary network as an Indigo switch), the guard that stops it cutting Indigo off, and
"Convert Network Devices to Switches".

A switch for a normal network (your "VPN" VLAN, a guest network ...) pauses it in UniFi. The danger a VPN switch doesn't have:
switching off the network that Indigo or the controller is on would cut Indigo off from UniFi, with no way to switch it back
on. So the switch never turns off a network those addresses are on (or when it can't tell), refuses a WAN and anything
unrecognised, and is blocked by read-only mode; and the result is read back like every other switch.
"""

import copy
import ipaddress
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice
from test_vpn_network_control import _Controller, _NetApi

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
CONTROLLER_IP, INDIGO_IP = "10.0.1.1", "10.0.1.20"
MOOLAN = {"_id": "n-moo", "name": "MooLAN", "purpose": "corporate", "enabled": True, "ip_subnet": "10.0.1.1/24"}      # the network Indigo and the controller are on
VPNLAN = {"_id": "n-vpnlan", "name": "VPN", "purpose": "corporate", "enabled": True, "vlan": 3, "ip_subnet": "10.0.3.1/24"}   # an ordinary VLAN that happens to be called "VPN"
WORK = {"_id": "n-work", "name": "Work", "purpose": "corporate", "enabled": True, "vlan": 7, "ip_subnet": "10.0.7.1/24"}
GUEST = {"_id": "n-guest", "name": "Guests", "purpose": "guest", "enabled": True, "vlan": 20, "ip_subnet": "10.0.20.1/24"}
WAN = {"_id": "n-wan", "name": "Zen", "purpose": "wan", "enabled": True}
ODD = {"_id": "n-odd", "name": "Odd", "enabled": True, "ip_subnet": "10.0.50.1/24"}
VLAN_ONLY = {"_id": "n-vo", "name": "VLAN only", "purpose": "vlan-only", "enabled": True}
NORD = {"_id": "n-nord", "name": "NordVPN (US)", "purpose": "vpn-client", "enabled": True, "ip_subnet": "10.5.0.2/16"}
WG = {"_id": "n-wg", "name": "WireGuard-Server", "purpose": "remote-user-vpn", "enabled": True, "ip_subnet": "10.0.99.1/24"}
NOSUBNET = {"_id": "n-nosub", "name": "No subnet", "purpose": "corporate", "enabled": True}
ALL = [MOOLAN, VPNLAN, WORK, GUEST, WAN, ODD, VLAN_ONLY, NORD, WG, NOSUBNET]


def _addr(*pairs):
    return lambda controller: [(who, ipaddress.ip_address(ip)) for who, ip in pairs]


NORMAL_ADDRESSES = _addr(("the UniFi controller", CONTROLLER_IP), ("this Indigo server", INDIGO_IP))


@pytest.fixture(autouse=True)
def _read_only_off():
    plugin.set_read_only(False)
    yield
    plugin.set_read_only(False)


@pytest.fixture
def indigo_actions(monkeypatch):
    ns = types.SimpleNamespace(TurnOn="on", TurnOff="off", Toggle="toggle", Lock="lock", Unlock="unlock")
    monkeypatch.setattr(plugin.indigo, "kDeviceAction", ns, raising=False)
    return ns


def _setup(env, network_id="n-vpnlan", api=None, props=None, on=True, type_id="networkSwitch", addresses=NORMAL_ADDRESSES):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(FakeDevice(40, "Switch: VPN", props if props is not None else {"controllerId": "1", "networkId": network_id}, type_id))
    dev.onState = on
    api = api or _Controller(ALL)
    controller = {"network_api": api}
    p._get_controller_for_dev = lambda d: (1, controller)
    p.controllers = {1: controller}
    refreshed = []
    p._update_vlannetwork_states = lambda cid, nid, networks=None, counts=None: refreshed.append((cid, nid, networks))
    p._own_addresses = addresses
    p.logger.infos, p.logger.warnings, p.logger.errors = [], [], []
    return p, dev, api, refreshed


def _press(p, dev, kind):
    p.actionControlDevice(types.SimpleNamespace(deviceAction=kind, deviceId=dev.id), dev)


# ================================================================== the switch itself
def test_pausing_an_ordinary_vlan_changes_it_reads_it_back_and_warns(env, indigo_actions):
    p, dev, api, refreshed = _setup(env)                                                   # the VLAN that happens to be called "VPN"
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [("n-vpnlan", False)]
    assert p.logger.infos == ["Switch: VPN: network 'VPN' is now disabled (the gateway can take up to about 30 seconds to apply it)"] and p.logger.errors == []
    assert any("everything connected to it will lose its connection" in m for m in p.logger.warnings)
    assert next(n for n in refreshed[-1][2] if n["_id"] == "n-vpnlan")["enabled"] is False


def test_switching_it_back_on_and_toggle(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, api=_Controller([dict(VPNLAN, enabled=False)]), on=False)
    _press(p, dev, indigo_actions.TurnOn)
    assert api.calls == [("n-vpnlan", True)] and p.logger.warnings == []
    dev.onState = True
    _press(p, dev, indigo_actions.Toggle)
    assert api.calls == [("n-vpnlan", True), ("n-vpnlan", False)]


@pytest.mark.parametrize("net", [WORK, GUEST], ids=lambda n: n["name"])
def test_other_ordinary_networks_can_be_switched_too(env, indigo_actions, net):
    p, dev, api, refreshed = _setup(env, network_id=net["_id"])
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [(net["_id"], False)]


def test_the_api_call_is_given_only_the_ordinary_purposes(env, indigo_actions):
    seen = []

    class Spy(_Controller):
        def set_network_enabled(self, network_id, enabled, allowed_purposes=None):
            seen.append(allowed_purposes)
            super().set_network_enabled(network_id, enabled, allowed_purposes)

    p, dev, api, refreshed = _setup(env, api=Spy(ALL))
    _press(p, dev, indigo_actions.TurnOff)
    assert seen == [plugin.LAN_NETWORK_PURPOSES] and plugin.LAN_NETWORK_PURPOSES == frozenset({"corporate", "guest"})


# ================================================================== never cut Indigo off
def test_the_network_the_controller_is_on_is_never_switched_off(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, network_id="n-moo")
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and p.logger.infos == []
    assert len(p.logger.errors) == 1 and "not switching off 'MooLAN'" in p.logger.errors[0]
    assert f"the UniFi controller ({CONTROLLER_IP}) is on this network" in p.logger.errors[0] and "could not switch it back on" in p.logger.errors[0]
    assert len(refreshed) == 1                                                             # Indigo's switch is put back


def test_the_network_this_indigo_server_is_on_is_never_switched_off_even_if_the_controller_is_elsewhere(env, indigo_actions):
    other = _addr(("the UniFi controller", "192.168.9.1"), ("this Indigo server", "10.0.7.20"))
    p, dev, api, refreshed = _setup(env, network_id="n-work", addresses=other)
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and "this Indigo server (10.0.7.20) is on this network" in p.logger.errors[0]


def test_a_vpn_server_that_carries_the_indigo_connection_is_protected_too(env, indigo_actions):
    over_vpn = _addr(("the UniFi controller", CONTROLLER_IP), ("this Indigo server", "10.0.99.5"))     # reaching UniFi remotely over WireGuard
    p, dev, api, refreshed = _setup(env, network_id="n-wg", type_id="vpnNetwork", addresses=over_vpn)
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and "this Indigo server (10.0.99.5) is on this network" in p.logger.errors[0]


def test_if_it_cannot_tell_which_network_it_is_on_it_does_not_switch_anything_off(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, addresses=lambda controller: [])
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and "I couldn't work out which network Indigo uses to reach UniFi" in p.logger.errors[0]


def test_switching_on_is_always_allowed_even_for_the_protected_network_or_when_it_cannot_tell(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, network_id="n-moo", api=_Controller([dict(MOOLAN, enabled=False)]), on=False)
    _press(p, dev, indigo_actions.TurnOn)
    assert api.calls == [("n-moo", True)] and p.logger.errors == []
    p, dev, api, refreshed = _setup(env, api=_Controller([dict(VPNLAN, enabled=False)]), on=False, addresses=lambda c: [])
    _press(p, dev, indigo_actions.TurnOn)
    assert api.calls == [("n-vpnlan", True)]


def test_a_network_with_no_subnet_cannot_be_the_one_in_use(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, network_id="n-nosub")
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [("n-nosub", False)]


# ================================================================== what it refuses outright
@pytest.mark.parametrize("net", [WAN, ODD, VLAN_ONLY, NORD, WG], ids=lambda n: n["name"])
def test_a_wan_an_unrecognised_network_or_a_vpn_is_refused_by_the_ordinary_switch(env, indigo_actions, net):
    p, dev, api, refreshed = _setup(env, network_id=net["_id"])
    for kind in (indigo_actions.TurnOn, indigo_actions.TurnOff, indigo_actions.Toggle):
        _press(p, dev, kind)
    assert api.calls == [] and len(p.logger.errors) == 3 and all("refusing" in m for m in p.logger.errors)


def test_the_vpn_switch_still_refuses_an_ordinary_network(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, network_id="n-vpnlan", type_id="vpnNetwork")
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and "Only VPN networks can be switched on or off from Indigo" in p.logger.errors[0]


def test_read_only_mode_a_controller_that_does_not_apply_it_errors_and_a_deleted_network(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, api=_Controller(ALL, read_only=True))
    _press(p, dev, indigo_actions.TurnOff)
    assert p.logger.errors == [] and any("was not changed" in m and "Read-only mode is on" in m for m in p.logger.warnings)
    p, dev, api, refreshed = _setup(env, api=_Controller(ALL, apply=False))
    _press(p, dev, indigo_actions.TurnOff)
    assert p.logger.infos == [] and "it was NOT changed" in p.logger.errors[0]
    p, dev, api, refreshed = _setup(env, api=_Controller(ALL, fail=plugin.UnifiAPIError("HTTP 500")))
    _press(p, dev, indigo_actions.TurnOff)
    assert p.logger.infos == [] and any("HTTP 500" in m for m in p.logger.errors)
    p, dev, api, refreshed = _setup(env, network_id="n-gone")
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and any("no longer exists" in m for m in p.logger.errors)


# ================================================================== the API call's own limits
def test_the_api_call_with_ordinary_purposes_allowed_sends_the_full_record_and_still_refuses_a_wan():
    api = _NetApi(ALL)
    api.set_network_enabled("n-vpnlan", False, plugin.LAN_NETWORK_PURPOSES)
    (method, path, body), = api.puts
    assert (method, path) == ("PUT", "/proxy/network/api/s/default/rest/networkconf/n-vpnlan") and body == dict(VPNLAN, enabled=False)
    for refused in (WAN, ODD, VLAN_ONLY, NORD):
        with pytest.raises(plugin.UnifiAPIError, match="only networks of purpose corporate, guest can be switched"):
            api.set_network_enabled(refused["_id"], False, plugin.LAN_NETWORK_PURPOSES)
    assert len(api.puts) == 1


def test_by_default_the_api_call_still_refuses_an_ordinary_network():
    api = _NetApi(ALL)
    with pytest.raises(plugin.UnifiAPIError, match="only VPN networks can be switched"):
        api.set_network_enabled("n-vpnlan", False)
    assert api.puts == []


# ================================================================== working out where Indigo is
def test_the_conflict_check_ignores_unusable_subnets_and_explains_the_reason():
    p = plugin.Plugin.__new__(plugin.Plugin)
    p._own_addresses = NORMAL_ADDRESSES
    assert p._connection_conflict({}, NOSUBNET) == "" and p._connection_conflict({}, dict(WORK, ip_subnet="not a subnet")) == ""
    assert p._connection_conflict({}, WORK) == "" and p._connection_conflict({}, GUEST) == ""
    assert "the UniFi controller (10.0.1.1) is on this network" in p._connection_conflict({}, MOOLAN)


def test_the_addresses_are_the_controllers_and_the_one_this_server_uses_to_reach_it(monkeypatch):
    class FakeSocket:
        def __init__(self, *a):
            self.target = None

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def connect(self, target):
            self.target = target

        def getsockname(self):
            return (INDIGO_IP, 50000)

    monkeypatch.setattr(plugin.socket, "gethostbyname", lambda host: CONTROLLER_IP if host == "unifi.example.net" else host)
    monkeypatch.setattr(plugin.socket, "socket", FakeSocket)
    p = plugin.Plugin.__new__(plugin.Plugin)
    out = p._own_addresses({"network_api": types.SimpleNamespace(host="unifi.example.net")})
    assert out == [("the UniFi controller", ipaddress.ip_address(CONTROLLER_IP)), ("this Indigo server", ipaddress.ip_address(INDIGO_IP))]


def test_addresses_that_cannot_be_found_are_simply_missing(monkeypatch):
    def boom(*a, **k):
        raise OSError("no network")

    monkeypatch.setattr(plugin.socket, "gethostbyname", boom)
    monkeypatch.setattr(plugin.socket, "socket", boom)
    p = plugin.Plugin.__new__(plugin.Plugin)
    assert p._own_addresses({"network_api": types.SimpleNamespace(host="unifi.example.net")}) == []
    assert p._own_addresses({}) == []


# ================================================================== the New Device menu, linking, validation
def test_the_menu_offers_only_ordinary_networks_and_leaves_out_the_protected_one(env):
    p, dev, api, refreshed = _setup(env)
    out = p.getSwitchableNetworkConfList(valuesDict={"controllerId": "1"})
    assert [label for _, label in out] == ["VPN (VLAN 3)", "Work (VLAN 7)", "Guests (VLAN 20)", "No subnet (VLAN 1)"]
    p, dev, api, refreshed = _setup(env, addresses=lambda c: [])                          # nothing can be ruled out: only networks with no subnet remain
    assert [v for v, _ in p.getSwitchableNetworkConfList(valuesDict={"controllerId": "1"})] == ["n-nosub"]


def test_a_new_ordinary_switch_links_itself_and_must_have_a_network(env):
    p, dev, api, refreshed = _setup(env)
    p.controllers[1]["vlan_networks"] = {}
    p._get_controller = lambda d: (1, p.controllers[1])
    p._update_vlannetwork_states = lambda *a, **k: None
    p._setup_vlannetwork_link(dev)
    assert p.controllers[1]["vlan_networks"] == {"n-vpnlan": 40}
    ok, vd, errors = p.validateDeviceConfigUi({"controllerId": "1", "networkId": plugin.LIST_ID_NONE}, "networkSwitch", 0)
    assert ok is False and "networkId" in errors


def test_discovery_still_makes_report_only_devices_for_ordinary_networks(env):
    p, fake = env
    p._debug = False
    p._warned_missing_folders = set()
    fake.devices.add(FakeDevice(1, "Controller", {"createFolderId": "0"}, "unifiController"))
    p.controllers = {1: {"network_api": types.SimpleNamespace(get_networks=lambda: copy.deepcopy([VPNLAN, WORK, NORD]))}}
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    by_name = {k["name"]: k["deviceTypeId"] for k in fake.created}
    assert by_name == {"Network: VPN": "vlanNetwork", "Network: Work": "vlanNetwork", "VPN: NordVPN (US)": "vpnNetwork"}      # never a switch by surprise


# ================================================================== declared
def test_the_new_device_is_declared_and_there_is_no_conversion_action():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    ids = {d.get("id"): d for d in root.iter("Device")}
    sw = ids["networkSwitch"]
    assert sw.get("type") == "relay" and sw.find("Name").text == "UniFi Network Switch"
    assert [s.get("id") for s in sw.iter("State")] == [s.get("id") for s in ids["vlanNetwork"].iter("State")]
    fields = {f.get("id"): f for f in sw.iter("Field")}
    assert fields["networkId"].find("List").get("method") == "getSwitchableNetworkConfList"
    assert ids["vlanNetwork"].get("type") == "sensor" and ids["vpnNetwork"].get("type") == "relay"
    # The action that replaced read-only devices with switches existed only to migrate devices made by a few pre-releases, and it
    # is the one thing that deleted devices: it was removed, and must stay removed.
    actions = {a.get("id"): a.find("Name").text for a in ET.parse(SERVER / "Actions.xml").getroot().iter("Action")}
    assert "menuConvertNetworkDevices" not in actions and "Convert Network Devices to Switches" not in actions.values()
    assert len(actions.values()) == len(set(actions.values()))
    for name in ("convertNetworkDevices", "menuConvertNetworkDevices", "getConvertibleNetworkList", "_conversion_candidates"):
        assert not hasattr(plugin.Plugin, name), name
    assert "indigo.device.delete" not in "".join(__import__("inspect").getsource(getattr(plugin.Plugin, n)) for n in
                                                 ("createVlanNetworkDevices", "_switch_network", "getSwitchableNetworkConfList"))
