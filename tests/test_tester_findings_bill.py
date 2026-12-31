"""Two things a tester (Bill, on a UCG Fiber) found when trying 3.12.52.

1. "Gateway: Speed Test Completed" did not fire for the first speed test he ran, with the trigger set to "Any device"; it did for the second, set to the
   gateway. The matching was never the problem (empty / "any" / the device's own id all match): the trigger only fired when an EARLIER result had been seen
   to compare with, and a gateway that has never run a test has nothing to re-send. A test the plugin WATCHES run is new by definition.
2. A WireGuard server's `clientCount` stayed 0 while a phone was connected, because VPN users are not in the ordinary client list. For a VPN server the
   count is now the VPN users connected.
These tests use the plugin's real trigger matching (earlier speed-test tests replaced it with a stub, which is how this went unnoticed).
"""

import types

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice
from test_speed_test import GW_MAC, RUNDATE, _Gateway, _msg
from test_vpn_users import NET, OFFLINE, REC, T0, _Dev, _declared, _send, world  # noqa: F401  (a fixture)


class _Trigger:
    def __init__(self, name, props, enabled=True, type_id="gatewaySpeedTestCompleted"):
        self.name, self.pluginProps, self.enabled, self.pluginTypeId = name, props, enabled, type_id


@pytest.fixture
def speed(env, monkeypatch):
    p, fake = env
    p._debug = False
    gw = fake.devices.add(_Gateway())
    fake.devices.add(FakeDevice(6, "• Network - Another gateway", {"deviceMac": "aa:bb:cc:dd:ee:06"}, "networkDevice"))
    p.controllers = {1: {"network_devices": {GW_MAC: 5}, "device": FakeDevice(1, "Controller", {}, "unifiController")}}
    triggers, executed = [], []
    monkeypatch.setattr(plugin.indigo, "triggers", types.SimpleNamespace(iter=lambda f: list(triggers)), raising=False)
    monkeypatch.setattr(plugin.indigo, "trigger", types.SimpleNamespace(execute=lambda t: executed.append(t.name)), raising=False)
    p.logger.infos = []
    return types.SimpleNamespace(p=p, gw=gw, triggers=triggers, executed=executed, c=p.controllers[1])


def _send_speed(s, message):
    s.p._on_network_ws(1, message)


RUNNING, DONE = _msg(1), _msg(2)


# ================================================================== the speed-test trigger
@pytest.mark.parametrize("props", [{"device": plugin.LIST_ID_ANY}, {"device": ""}, {}, {"device": "5"}, {"deviceId": "5"}],
                         ids=["any", "empty (older saves)", "no field", "this gateway", "legacy field name"])
def test_the_very_first_test_fires_the_trigger_however_it_is_set(speed, props):
    s = speed                                           # Bill's case: this gateway has never run a test, so there is no earlier result to compare with
    s.triggers.append(_Trigger("Speed done", props))
    _send_speed(s, RUNNING)
    _send_speed(s, DONE)
    assert s.executed == ["Speed done"]


def test_the_controllers_re_sends_of_that_result_do_not_fire_it_again(speed):
    s = speed
    s.triggers.append(_Trigger("Speed done", {"device": plugin.LIST_ID_ANY}))
    _send_speed(s, RUNNING)
    for _ in range(5):
        _send_speed(s, DONE)
    assert s.executed == ["Speed done"]


def test_a_second_test_fires_it_again(speed):
    s = speed
    s.triggers.append(_Trigger("Speed done", {"device": plugin.LIST_ID_ANY}))
    _send_speed(s, RUNNING)
    _send_speed(s, DONE)
    _send_speed(s, RUNNING)
    _send_speed(s, _msg(2, rundate=RUNDATE + 300, xput_download=900.0))
    assert s.executed == ["Speed done", "Speed done"]


def test_the_old_result_seen_when_the_plugin_starts_still_does_not_fire(speed):
    s = speed                                           # the controller re-sends the last result; nothing was watched running
    s.triggers.append(_Trigger("Speed done", {"device": plugin.LIST_ID_ANY}))
    for _ in range(3):
        _send_speed(s, DONE)
    assert s.executed == []
    _send_speed(s, RUNNING)
    _send_speed(s, _msg(2, rundate=RUNDATE + 300))
    assert s.executed == ["Speed done"]


def test_watching_a_test_run_does_not_forget_an_existing_baseline(speed):
    s = speed
    s.triggers.append(_Trigger("Speed done", {"device": plugin.LIST_ID_ANY}))
    _send_speed(s, DONE)
    _send_speed(s, RUNNING)
    assert s.c["speedtest_rundate"][GW_MAC] == RUNDATE                                  # not reset to 0 by the running message
    _send_speed(s, DONE)                                                                # a re-send of the old result mid-way: still nothing
    assert s.executed == []


def test_only_the_triggers_for_this_gateway_or_for_any_fire_and_never_a_disabled_one(speed):
    s = speed
    s.triggers += [_Trigger("any", {"device": plugin.LIST_ID_ANY}), _Trigger("this", {"device": "5"}), _Trigger("other gateway", {"device": "6"}),
                   _Trigger("disabled", {"device": plugin.LIST_ID_ANY}, enabled=False), _Trigger("another kind", {"device": plugin.LIST_ID_ANY}, type_id="wanWentOffline")]
    _send_speed(s, RUNNING)
    _send_speed(s, DONE)
    assert sorted(s.executed) == ["any", "this"]


def test_the_trigger_fires_after_the_states_show_the_new_result(speed):
    s = speed
    seen = []
    s.triggers.append(_Trigger("Speed done", {"device": plugin.LIST_ID_ANY}))
    plugin.indigo.trigger.execute = lambda t: seen.append((s.gw.states["speedTestDownloadMbps"], s.gw.states["speedTestStatus"]))
    _send_speed(s, RUNNING)
    _send_speed(s, DONE)
    assert seen == [(1466.0, "Idle")]                                                   # the action would read the NEW numbers


# ================================================================== a VPN server's count is its VPN users
def test_a_vpn_servers_client_count_is_the_users_connected(world):
    w = world
    _send(w, REC)
    assert w.dev.states["clientCount"] == 1 and w.dev.states["connectedUsers"] == 1
    w.clock["t"] += 31
    _send(w, OFFLINE)
    assert w.dev.states["clientCount"] == 0


def test_the_routine_refresh_keeps_the_vpn_users_as_the_count(world):
    w = world                                            # the refresh used to count ordinary clients, which a VPN user is not, and so wrote 0
    _send(w, REC)
    server = [{"_id": NET, "name": "WireGuard-Server 2", "purpose": "remote-user-vpn", "enabled": True, "vpn_type": "wireguard-server", "ip_subnet": "10.0.8.1/24"}]
    w.p._update_vlannetwork_states(1, NET, server, {"by_id": {NET: 0}, "by_name": {}})
    assert w.dev.states["clientCount"] == 1
    w.p._update_vlannetwork_states(1, NET, [dict(server[0], enabled=False)], {"by_id": {}, "by_name": {}})
    assert w.dev.states["clientCount"] == 0                                              # switched off: no one is connected


def test_a_vpn_connection_and_an_ordinary_network_still_count_ordinary_clients(world, env):
    w = world
    p, fake = env
    p._debug = False
    client = fake.devices.add(_Dev(80, "VPN: NordVPN (US)", "vpnNetwork"))
    lan = fake.devices.add(_Dev(81, "Switch: Work", "networkSwitch"))
    w.c["vlan_networks"].update({"n-nord": 80, "n-work": 81})
    nord = {"_id": "n-nord", "name": "NordVPN (US)", "purpose": "vpn-client", "enabled": True, "vpn_type": "wireguard-client", "ip_subnet": "10.5.0.2/16"}
    work = {"_id": "n-work", "name": "Work", "purpose": "corporate", "enabled": True, "vlan": 7, "vlan_enabled": True, "ip_subnet": "10.0.7.1/24"}
    counts = {"by_id": {"n-nord": 3, "n-work": 4}, "by_name": {}}
    p._update_vlannetwork_states(1, "n-nord", [nord], counts)
    p._update_vlannetwork_states(1, "n-work", [work], counts)
    assert client.states["clientCount"] == 3 and lan.states["clientCount"] == 4
