"""Turn VPN Network On / Off / Toggle.

A VPN server or a VPN connection (WireGuard, NordVPN ...) can be switched on or off from Indigo. It changes the router, so:
only VPN networks (anything else is refused, in the action AND in the API call); read-only mode stops it; and the result is
read back from the controller so a change that did not happen is never reported as one.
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

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
LAN = {"_id": "n-lan", "name": "MooLAN", "purpose": "corporate", "enabled": True, "vlan_enabled": False, "ip_subnet": "10.0.1.1/24"}
GUEST = {"_id": "n-guest", "name": "Guests", "purpose": "guest", "enabled": True}
WAN = {"_id": "n-wan", "name": "Zen", "purpose": "wan", "enabled": True}
NORD = {"_id": "n-nord", "name": "NordVPN (US)", "purpose": "vpn-client", "vpn_type": "wireguard-client", "enabled": True,
        "wireguard_client_configuration_file": "[Interface]\nPrivateKey = FAKEKEY=\nAddress = 10.5.0.2/16"}
WG = {"_id": "n-wg", "name": "WireGuard-Server", "purpose": "remote-user-vpn", "vpn_type": "wireguard-server", "enabled": True}
NOPURPOSE = {"_id": "n-odd", "name": "Odd one", "enabled": True}
SITE = {"_id": "n-site", "name": "Office tunnel", "purpose": "site-vpn", "enabled": True}
ALL = [LAN, GUEST, WAN, NORD, WG, NOPURPOSE, SITE]


# ================================================================== the API call
class _NetApi(plugin.UnifiNetworkAPI):
    """The real set_network_enabled with a recording stand-in for the controller."""
    def __init__(self, networks):
        self.site, self.networks, self.puts = "default", copy.deepcopy(networks), []

    def get_networks(self):
        return copy.deepcopy(self.networks)

    def _legacy_request(self, method, path, data=None, **kw):
        plugin._check_writable(method, path)                                          # what the real one does first
        self.puts.append((method, path, copy.deepcopy(data)))
        return {}


@pytest.fixture(autouse=True)
def _read_only_off():
    plugin.set_read_only(False)
    yield
    plugin.set_read_only(False)


def test_the_api_call_sends_the_whole_record_back_with_only_enabled_changed():
    api = _NetApi(ALL)
    api.set_network_enabled("n-nord", False)
    (method, path, body), = api.puts
    assert (method, path) == ("PUT", "/proxy/network/api/s/default/rest/networkconf/n-nord")
    expected = copy.deepcopy(NORD)
    expected["enabled"] = False
    assert body == expected                                                           # every other field, including the config, is intact


def test_both_kinds_of_vpn_network_can_be_switched_both_ways():
    for net in (NORD, WG):
        for flag in (False, True):
            api = _NetApi([net])
            api.set_network_enabled(net["_id"], flag)
            assert api.puts[0][2]["enabled"] is flag


@pytest.mark.parametrize("net", [LAN, GUEST, WAN, NOPURPOSE, SITE], ids=lambda n: n["name"])
def test_the_api_refuses_anything_that_is_not_a_known_kind_of_vpn_network(net):
    api = _NetApi(ALL)
    with pytest.raises(plugin.UnifiAPIError, match="only VPN networks can be switched"):
        api.set_network_enabled(net["_id"], False)
    assert api.puts == []                                                             # nothing was sent


def test_the_api_reports_a_network_that_does_not_exist():
    api = _NetApi(ALL)
    with pytest.raises(plugin.UnifiAPIError, match="not found"):
        api.set_network_enabled("n-gone", False)
    assert api.puts == []


def test_read_only_mode_stops_the_write():
    plugin.set_read_only(True)
    api = _NetApi(ALL)
    with pytest.raises(plugin.UnifiReadOnlyError, match="Read-only mode is on"):
        api.set_network_enabled("n-nord", False)
    assert api.puts == []


# ================================================================== Indigo's own On / Off / Toggle on the relay
class _Controller:
    """A controller that applies (or deliberately does not apply) a change, and remembers what it was asked."""
    def __init__(self, networks, apply=True, fail=None, read_only=False):
        self.networks, self.apply, self.fail, self.read_only, self.calls = copy.deepcopy(networks), apply, fail, read_only, []

    def get_networks(self):
        return copy.deepcopy(self.networks)

    def set_network_enabled(self, network_id, enabled, allowed_purposes=None):
        self.calls.append((network_id, enabled))
        if self.read_only:
            raise plugin.UnifiReadOnlyError("Read-only mode is on - not sending PUT /rest/networkconf")
        if self.fail:
            raise self.fail
        net = next(n for n in self.networks if n["_id"] == network_id)
        if net.get("purpose") not in (allowed_purposes or plugin.VPN_NETWORK_PURPOSES):   # the real call refuses these too
            raise plugin.UnifiAPIError("Refusing to switch a normal network")
        if self.apply:
            net["enabled"] = enabled


@pytest.fixture
def indigo_actions(monkeypatch):
    ns = types.SimpleNamespace(TurnOn="on", TurnOff="off", Toggle="toggle", Lock="lock", Unlock="unlock")
    monkeypatch.setattr(plugin.indigo, "kDeviceAction", ns, raising=False)
    return ns


def _setup(env, network_id="n-nord", api=None, props=None, on=True):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(FakeDevice(40, "VPN: NordVPN (US)", props if props is not None else {"controllerId": "1", "networkId": network_id}, "vpnNetwork"))
    dev.onState = on
    api = api or _Controller(ALL)
    controller = {"network_api": api}
    p._get_controller_for_dev = lambda d: (1, controller)
    refreshed = []
    p._update_vlannetwork_states = lambda cid, nid, networks=None, counts=None: refreshed.append((cid, nid, networks))
    p._own_addresses = lambda c: [("the UniFi controller", ipaddress.ip_address("10.0.1.1")), ("this Indigo server", ipaddress.ip_address("10.0.1.20"))]
    p.logger.infos, p.logger.warnings, p.logger.errors = [], [], []
    return p, dev, api, refreshed


def _press(p, dev, kind):
    p.actionControlDevice(types.SimpleNamespace(deviceAction=kind, deviceId=dev.id), dev)


def test_the_on_off_buttons_are_real_relay_controls():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == "vpnNetwork")
    assert dev.get("type") == "relay" and dev.find("Name").text == "UniFi VPN Network"        # not a sensor: its controls are live
    sensor = next(d for d in root.iter("Device") if d.get("id") == "vlanNetwork")
    assert sensor.get("type") == "sensor"                                                      # the report-only one is unchanged
    sensor_states = [s.get("id") for s in sensor.iter("State")]
    assert [s.get("id") for s in dev.iter("State")] == sensor_states + ["connected", "connectionStatus", "connectedSince", "tunnelAddress", "rxKbps", "txKbps",
                                                           "connectedUsers", "connectedUserNames", "lastUserName", "lastUserEvent", "lastUserEventAt"]
    assert "onOffState" not in [s.get("id") for s in dev.iter("State")]                       # native to a relay: not redeclared


def test_turning_a_vpn_connection_off_changes_it_reads_it_back_and_refreshes_the_device(env, indigo_actions):
    p, dev, api, refreshed = _setup(env)
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [("n-nord", False)]
    assert p.logger.infos == ["VPN: NordVPN (US): VPN network 'NordVPN (US)' is now disabled (the gateway can take up to about 30 seconds to apply it)"] and p.logger.errors == []
    assert len(refreshed) == 1 and refreshed[0][1] == "n-nord"
    assert next(n for n in refreshed[0][2] if n["_id"] == "n-nord")["enabled"] is False     # the device is given the fresh list
    assert any("anything routed through it is affected" in m for m in p.logger.warnings)


def test_turning_it_back_on_needs_no_warning(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, api=_Controller([dict(NORD, enabled=False)]), on=False)
    _press(p, dev, indigo_actions.TurnOn)
    assert api.calls == [("n-nord", True)] and p.logger.warnings == []
    assert p.logger.infos == ["VPN: NordVPN (US): VPN network 'NordVPN (US)' is now enabled (the gateway can take up to about 30 seconds to apply it)"]


def test_toggle_follows_the_devices_current_state(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, on=True)
    _press(p, dev, indigo_actions.Toggle)
    dev.onState = False
    _press(p, dev, indigo_actions.Toggle)
    assert api.calls == [("n-nord", False), ("n-nord", True)]


def test_asking_for_the_state_it_already_has_sends_nothing(env, indigo_actions):
    p, dev, api, refreshed = _setup(env)
    _press(p, dev, indigo_actions.TurnOn)
    assert api.calls == [] and p.logger.infos == ["VPN: NordVPN (US): VPN network 'NordVPN (US)' is already enabled"]
    assert len(refreshed) == 1                                                        # the device is still brought up to date


def test_switching_off_a_vpn_server_warns_that_users_will_be_disconnected(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, network_id="n-wg")
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [("n-wg", False)] and any("anyone connected through it will be disconnected" in m for m in p.logger.warnings)


@pytest.mark.parametrize("net", [LAN, GUEST, WAN, NOPURPOSE, SITE], ids=lambda n: n["name"])
def test_a_normal_network_is_refused_and_nothing_is_sent(env, indigo_actions, net):
    p, dev, api, refreshed = _setup(env, network_id=net["_id"])                           # e.g. a read-only device pointed at a LAN by hand
    for kind in (indigo_actions.TurnOn, indigo_actions.TurnOff, indigo_actions.Toggle):
        _press(p, dev, kind)
    assert api.calls == []
    assert len(p.logger.errors) == 3 and all("refusing to switch it" in m and "Only VPN networks" in m for m in p.logger.errors)
    assert p.logger.infos == [] and len(refreshed) == 3                                   # Indigo's switch is put back each time


def test_read_only_mode_leaves_it_alone_says_so_without_an_error_and_puts_the_switch_back(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, api=_Controller(ALL, read_only=True))
    _press(p, dev, indigo_actions.TurnOff)
    assert p.logger.errors == [] and p.logger.infos == []
    assert any("was not changed" in m and "Read-only mode is on" in m for m in p.logger.warnings)
    assert len(refreshed) == 1                                                            # the device shows the true (unchanged) state


def test_a_change_the_controller_accepts_but_does_not_apply_is_not_reported_as_done(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, api=_Controller(ALL, apply=False))
    _press(p, dev, indigo_actions.TurnOff)
    assert p.logger.infos == []
    assert len(p.logger.errors) == 1 and "it was NOT changed" in p.logger.errors[0] and "still shows enabled" in p.logger.errors[0]
    assert len(refreshed) == 1                                                            # the device shows the truth


def test_a_controller_error_is_reported_and_nothing_claims_success(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, api=_Controller(ALL, fail=plugin.UnifiAPIError("HTTP 500: internal error")))
    _press(p, dev, indigo_actions.TurnOff)
    assert p.logger.infos == [] and any("HTTP 500" in m and "could not switch the VPN network" in m for m in p.logger.errors)
    assert len(refreshed) == 1


def test_a_network_deleted_in_unifi_is_reported(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, network_id="n-gone")
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and any("no longer exists" in m for m in p.logger.errors)


def test_a_device_with_no_network_or_no_network_connection_is_reported_and_nothing_is_sent(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, props={"controllerId": "1", "networkId": ""})
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and any("no network is selected" in m for m in p.logger.errors)
    p, dev, api, refreshed = _setup(env)
    p._get_controller_for_dev = lambda d: (1, {"device": object()})                       # a controller without the Network application
    _press(p, dev, indigo_actions.TurnOff)
    assert api.calls == [] and any("Network is not connected" in m for m in p.logger.errors)


def test_the_report_only_network_device_still_has_no_way_to_change_anything(env, indigo_actions):
    import inspect
    source = inspect.getsource(plugin.Plugin.actionControlDevice)
    assert 'type_id == "vlanNetwork"' not in source                                       # only the relay type is wired to a control
    assert "set_network_enabled" not in inspect.getsource(plugin.Plugin._update_vlannetwork_states)
    p, fake = env
    sensor = fake.devices.add(FakeDevice(41, "Network: NordVPN (US)", {"controllerId": "1", "networkId": "n-nord"}, "vlanNetwork"))
    api = _Controller(ALL)
    p._get_controller_for_dev = lambda d: (1, {"network_api": api})
    p.logger.errors = []
    p.actionControlDevice(types.SimpleNamespace(deviceAction=indigo_actions.TurnOff, deviceId=41), sensor)
    assert api.calls == []


# ================================================================== discovery, lists, linking
def _discovery(env, existing_sensor_for=None):
    p, fake = env
    p._debug = False
    p._warned_missing_folders = set()
    fake.devices.add(FakeDevice(1, "Controller", {"createFolderId": "0"}, "unifiController"))
    if existing_sensor_for:
        fake.devices.add(FakeDevice(80, f"Network: {existing_sensor_for['name']}", {"controllerId": "1", "networkId": existing_sensor_for["_id"]}, "vlanNetwork"))
    p.controllers = {1: {"network_api": types.SimpleNamespace(get_networks=lambda: copy.deepcopy(ALL))}}
    p.logger.infos, p.logger.warnings, p.logger.errors = [], [], []
    return p, fake


def test_discovery_makes_a_switch_for_each_vpn_network_and_a_report_only_device_for_the_rest(env):
    p, fake = _discovery(env)
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    by_name = {k["name"]: k for k in fake.created}
    assert set(by_name) == {"Network: MooLAN", "Network: Guests", "Network: Odd one", "Network: Office tunnel", "VPN: NordVPN (US)", "VPN: WireGuard-Server"}
    assert by_name["VPN: NordVPN (US)"]["deviceTypeId"] == "vpnNetwork" and by_name["Network: MooLAN"]["deviceTypeId"] == "vlanNetwork"
    assert by_name["VPN: NordVPN (US)"]["props"] == {"controllerId": "1", "networkId": "n-nord"}
    assert "Zen" not in " ".join(by_name)                                                 # the WAN side is still left out


def test_a_vpn_network_that_already_has_a_report_only_device_is_flagged_not_duplicated(env):
    p, fake = _discovery(env, existing_sensor_for=NORD)
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    names = [k["name"] for k in fake.created]
    assert "VPN: NordVPN (US)" not in names and "VPN: WireGuard-Server" in names          # the others are still made
    assert len(p.logger.warnings) == 1
    w = p.logger.warnings[0]
    assert "NordVPN (US)" in w and "WireGuard-Server" not in w and "delete those devices and run Discover" in w and "Convert" not in w


def test_running_discovery_again_does_not_duplicate_the_switches(env):
    p, fake = _discovery(env)
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    for n, k in enumerate(list(fake.created)):                                            # what Indigo would now hold
        fake.devices.add(FakeDevice(100 + n, k["name"], k["props"], k["deviceTypeId"]))
    first = len(fake.created)
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    assert len(fake.created) == first


def test_the_menu_lists_only_vpn_networks(env):
    p, fake = _discovery(env)
    assert p.getVpnNetworkConfList(valuesDict={"controllerId": "1"}) == [("n-nord", "NordVPN (US)"), ("n-wg", "WireGuard-Server")]
    p.controllers = {1: {}}
    assert p.getVpnNetworkConfList(valuesDict={"controllerId": "1"}) == [(plugin.LIST_ID_NONE, "(none found - pick the controller above first)")]


def test_a_new_switch_links_itself_and_shows_its_state(env):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(FakeDevice(90, "VPN: NordVPN (US)", {"controllerId": "1", "networkId": "n-nord"}, "vpnNetwork"))
    p.controllers = {1: {"network_api": _Controller(ALL), "vlan_networks": {}}}
    p._get_controller = lambda d: (1, p.controllers[1])
    shown = []
    p._update_vlannetwork_states = lambda cid, nid, networks=None, counts=None: shown.append((cid, nid))
    p._setup_vlannetwork_link(dev)
    assert p.controllers[1]["vlan_networks"] == {"n-nord": 90} and shown == [(1, "n-nord")]


def test_saving_the_switch_without_choosing_a_network_is_refused(env):
    p, fake = env
    ok, vd, errors = p.validateDeviceConfigUi({"controllerId": "1", "networkId": plugin.LIST_ID_NONE}, "vpnNetwork", 0)
    assert ok is False and "networkId" in errors


def test_the_old_separate_actions_are_gone_and_indigos_own_controls_are_the_way():
    actions = {a.get("id") for a in ET.parse(SERVER / "Actions.xml").getroot().iter("Action")}
    assert not {a for a in actions if a.startswith("vpnNetwork")}
    assert not any(hasattr(plugin.Plugin, n) for n in ("actionVpnNetworkOn", "actionVpnNetworkOff", "actionVpnNetworkToggle"))


def test_only_the_two_seen_kinds_of_vpn_are_allowed():
    assert plugin.VPN_NETWORK_PURPOSES == frozenset({"remote-user-vpn", "vpn-client"})


# ================================================================== a related hardening: an unexpected response is filtered when logged
def test_an_unexpected_firewall_response_is_filtered_before_it_is_logged():
    class _Api(plugin.UnifiNetworkAPI):
        def __init__(self):
            self.site, self.logger, self.messages = "default", types.SimpleNamespace(debug=lambda m: self.messages.append(m)), []

        def _legacy_request(self, *a, **k):
            return {"error": "bad", "x_authkey": "SECRETKEYVALUE123", "wan_ip": "81.2.69.142"}

    api = _Api()
    assert api.get_firewall_policies() == []
    assert api.messages and "SECRETKEYVALUE123" not in api.messages[0] and "81.2.69.142" not in api.messages[0]
