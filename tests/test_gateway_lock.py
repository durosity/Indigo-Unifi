"""The plugin never disables a gateway.

Turning a network device Off in Indigo (or Toggle, or the Disable action) sets its `disabled`
flag on the controller. For a gateway - the router - that is never wanted, and a disabled
gateway is drawn greyed out in UniFi Network. It happened on a live system and went unnoticed
for weeks, so the plugin now refuses, whichever way it is asked, and warns if the controller
ever shows a gateway as disabled. Turning it On (enabling) is always allowed.
"""

import types

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

MAC = "74:ac:b9:a8:bd:ab"


class _Api:
    def __init__(self, dev_type):
        self.record = {"_id": "abc123", "type": dev_type, "mac": MAC}
        self.disable_calls = []

    def get_device(self, mac):
        return self.record

    def disable_device(self, device_id, disabled=True):
        self.disable_calls.append((device_id, disabled))


@pytest.fixture
def indigo_actions(monkeypatch):
    ns = types.SimpleNamespace(TurnOn="on", TurnOff="off", Toggle="toggle", Lock="lock", Unlock="unlock")
    monkeypatch.setattr(plugin.indigo, "kDeviceAction", ns, raising=False)
    return ns


def _setup(env, dev_type, currently_disabled=False):
    p, fake = env
    p._debug = False
    api = _Api(dev_type)
    dev = fake.devices.add(FakeDevice(11, "• Network - UDMP", {"deviceMac": MAC}, "networkDevice"))
    dev.deviceTypeId, dev.onState = "networkDevice", not currently_disabled
    dev.states = {"disabled": currently_disabled}
    p.controllers = {1: {"network_api": api}}
    p._get_controller_for_dev = lambda d: (1, p.controllers[1])
    refreshed = []
    p._update_netdev_states = lambda cid, mac: refreshed.append(mac)
    p.logger.warnings, p.logger.infos, p.logger.errors = [], [], []
    return p, dev, api, refreshed


def _act(p, dev, kind):
    p.actionControlDevice(types.SimpleNamespace(deviceAction=kind, deviceId=dev.id), dev)


# ------------------------------------------------------------------ Indigo on / off / toggle
@pytest.mark.parametrize("gateway_type", ["udm", "ugw", "uxg", "ucg", "UDM"])
def test_turning_a_gateway_off_is_refused(env, indigo_actions, gateway_type):
    p, dev, api, refreshed = _setup(env, gateway_type)
    _act(p, dev, indigo_actions.TurnOff)
    assert api.disable_calls == []                              # nothing was sent to the controller
    assert len(p.logger.warnings) == 1 and "refusing to disable a gateway" in p.logger.warnings[0]
    assert refreshed == [MAC]                                   # Indigo's display is put back to the real state


def test_toggling_a_running_gateway_is_refused(env, indigo_actions):
    p, dev, api, _ = _setup(env, "udm")
    _act(p, dev, indigo_actions.Toggle)                         # device is on, so toggle means "off"
    assert api.disable_calls == [] and p.logger.warnings


def test_turning_a_gateway_on_still_enables_it(env, indigo_actions):
    p, dev, api, refreshed = _setup(env, "udm", currently_disabled=True)
    _act(p, dev, indigo_actions.TurnOn)
    assert api.disable_calls == [("abc123", False)]             # disabled=False -> enabled
    assert p.logger.infos == ["• Network - UDMP: Enabled"] and p.logger.warnings == []


def test_toggling_a_disabled_gateway_enables_it(env, indigo_actions):
    p, dev, api, _ = _setup(env, "udm", currently_disabled=True)
    _act(p, dev, indigo_actions.Toggle)                         # device is off, so toggle means "on"
    assert api.disable_calls == [("abc123", False)]


@pytest.mark.parametrize("other_type", ["uap", "usw", "umbb"])
def test_other_devices_can_still_be_turned_off(env, indigo_actions, other_type):
    p, dev, api, _ = _setup(env, other_type)
    _act(p, dev, indigo_actions.TurnOff)
    assert api.disable_calls == [("abc123", True)]
    assert p.logger.warnings == []


# ------------------------------------------------------------------ the explicit actions
def test_the_disable_action_is_refused_on_a_gateway(env):
    p, dev, api, refreshed = _setup(env, "udm")
    p.actionDisableDevice(types.SimpleNamespace(deviceId=dev.id))
    assert api.disable_calls == [] and p.logger.warnings and refreshed == [MAC]


def test_the_toggle_action_cannot_disable_a_gateway_but_can_enable_one(env):
    p, dev, api, _ = _setup(env, "udm")                         # enabled
    p.actionToggleDevice(types.SimpleNamespace(deviceId=dev.id))
    assert api.disable_calls == []
    p2, dev2, api2, _ = _setup(env, "udm", currently_disabled=True)
    p2.actionToggleDevice(types.SimpleNamespace(deviceId=dev2.id))
    assert api2.disable_calls == [("abc123", False)]


def test_the_enable_action_works_on_a_gateway(env):
    p, dev, api, _ = _setup(env, "udm", currently_disabled=True)
    p.actionEnableDevice(types.SimpleNamespace(deviceId=dev.id))
    assert api.disable_calls == [("abc123", False)]


def test_the_disable_action_still_works_on_a_switch(env):
    p, dev, api, _ = _setup(env, "usw")
    p.actionDisableDevice(types.SimpleNamespace(deviceId=dev.id))
    assert api.disable_calls == [("abc123", True)] and p.logger.warnings == []


# ------------------------------------------------------------------ noticing it from the controller
class _AllStates(dict):
    def __contains__(self, k):
        return True


def _refresh(p, dev_type, disabled):
    p._apply_netdev_state(1, MAC, {"mac": MAC, "type": dev_type, "name": "Byrewood", "state": 1,
                                   "disabled": disabled, "model": "UDMPRO"})


def _netdev(env):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(FakeDevice(5, "• Network - UDMP", {"deviceMac": MAC}, "networkDevice"))
    dev.states = _AllStates()
    dev.updateStatesOnServer = lambda changed: None
    p.controllers = {1: {"network_devices": {MAC: 5}}}
    p._fire_trigger = lambda *a, **k: None
    p.logger.warnings, p.logger.infos = [], []
    return p


def test_a_gateway_the_controller_shows_as_disabled_is_warned_about_once(env):
    p = _netdev(env)
    for _ in range(4):                                          # four refresh cycles
        _refresh(p, "udm", True)
    assert len(p.logger.warnings) == 1
    assert "marked as DISABLED" in p.logger.warnings[0] and "Turn this Indigo device On" in p.logger.warnings[0]


def test_it_says_so_when_the_gateway_is_enabled_again_and_warns_again_if_it_recurs(env):
    p = _netdev(env)
    _refresh(p, "udm", True)
    _refresh(p, "udm", False)
    assert p.logger.infos == ["• Network - UDMP: this gateway is enabled again"]
    _refresh(p, "udm", True)
    assert len(p.logger.warnings) == 2


def test_a_healthy_gateway_and_other_disabled_devices_are_not_warned_about(env):
    p = _netdev(env)
    _refresh(p, "udm", False)
    _refresh(p, "uap", True)                                    # a disabled access point is its owner's business
    _refresh(p, "usw", True)
    assert p.logger.warnings == [] and p.logger.infos == []
