"""Discover Networks / VLANs and a network that already has a switch (3.15.04).

Discovery makes a report-only "Network:" device for each ordinary network. A "UniFi Network Switch" is only ever made by hand (never by surprise), so running discovery put a
second, read-only device beside the switch the user already had for the same network. Found while testing Teleport. It now skips a network that has a switch.
"""

import copy
import types

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
from conftest import FakeDevice
from test_network_switch import GUEST, NORD, VPNLAN, WG, WORK


def _run(env, networks, existing=()):
    p, fake = env
    p._debug = False
    p._warned_missing_folders = set()
    p.logger.infos = []
    fake.devices.add(FakeDevice(1, "Controller", {"createFolderId": "0"}, "unifiController"))
    for dev_id, name, type_id, network_id in existing:
        fake.devices.add(FakeDevice(dev_id, name, {"controllerId": "1", "networkId": network_id}, type_id))
    p.controllers = {1: {"network_api": types.SimpleNamespace(get_networks=lambda: copy.deepcopy(networks))}}
    p.createVlanNetworkDevices({"controllerId": "1"}, "unifiController", 1)
    return p, fake, {k["name"]: k["deviceTypeId"] for k in fake.created}


def test_a_network_that_already_has_a_switch_gets_no_read_only_copy(env):
    p, fake, made = _run(env, [VPNLAN, WORK, GUEST], existing=[(40, "Switch: Work", "networkSwitch", "n-work")])
    assert made == {"Network: VPN": "vlanNetwork", "Network: Guests": "vlanNetwork"}
    assert any("1 network(s) already have a switch device and were not given a read-only one: Work." in m for m in p.logger.infos)
    assert any("2 new device(s) created, 3 total" in m for m in p.logger.infos)


def test_a_switch_for_a_different_network_suppresses_nothing(env):
    p, fake, made = _run(env, [VPNLAN, WORK], existing=[(40, "Switch: Somewhere else", "networkSwitch", "n-other")])
    assert made == {"Network: VPN": "vlanNetwork", "Network: Work": "vlanNetwork"}
    assert not any("already have a switch" in m for m in p.logger.infos)


def test_several_switched_networks_are_all_skipped_and_named(env):
    p, fake, made = _run(env, [VPNLAN, WORK, GUEST], existing=[(40, "Switch: Work", "networkSwitch", "n-work"), (41, "Switch: VPN", "networkSwitch", "n-vpnlan")])
    assert made == {"Network: Guests": "vlanNetwork"}
    assert any("2 network(s) already have a switch device and were not given a read-only one: VPN, Work." in m for m in p.logger.infos)


def test_a_network_with_no_switch_is_made_exactly_as_before_and_so_are_vpn_networks(env):
    p, fake, made = _run(env, [WORK, NORD, WG])
    assert made == {"Network: Work": "vlanNetwork", "VPN: NordVPN (US)": "vpnNetwork", "VPN: WireGuard-Server": "vpnNetwork"}
    assert not any("already have a switch" in m for m in p.logger.infos)


def test_a_read_only_device_that_already_exists_is_still_left_alone_not_duplicated(env):
    p, fake, made = _run(env, [WORK, GUEST], existing=[(50, "Network: Work", "vlanNetwork", "n-work")])
    assert made == {"Network: Guests": "vlanNetwork"}


def test_nothing_is_ever_deleted_or_converted(env):
    p, fake, made = _run(env, [WORK], existing=[(40, "Switch: Work", "networkSwitch", "n-work"), (50, "Network: Work", "vlanNetwork", "n-work")])
    assert made == {} and {d.id for d in fake.devices.iter()} == {1, 40, 50}                   # the switch and the old read-only device are both untouched


def test_a_vpn_network_is_not_affected_by_a_switch_with_its_id(env):
    p, fake, made = _run(env, [NORD], existing=[(40, "Switch: odd", "networkSwitch", "n-nord")])
    assert made == {"VPN: NordVPN (US)": "vpnNetwork"}                                          # the rule is for ordinary networks only
