"""Write a camera's states BEFORE firing its triggers, and update networks the moment they change.

A trigger's action can read the camera's states (a condition, a script, a notification that inserts a state), so they must already say what the
trigger is for; before 3.12.53 two Protect handlers fired first and wrote afterwards. The fix must also never LOSE a trigger because a state write
failed. A structural guard stops anyone reintroducing the old order in any function. And the controller's `networkconf:sync` (the complete network
record, sent the instant a network changes - seen when the on/off switch was pressed) now updates the network devices at once, like `wlanconf:sync`.
"""

import ast
import copy
import inspect
import textwrap
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
CAM = "cam-1"


# ================================================================== a structural guard over the whole plugin
def _is_write(name):
    return name in ("_apply_device_states", "updateStatesOnServer") or (name.startswith("_update_") and name.endswith("_states")) or name.startswith("_mirror")


def _writes_after_a_fire(fn):
    """Walk a function's statements in order, following branches and returns, and list every state write that can come after a trigger has fired
    on the same path. (A branch that writes then fires then returns does not count against the code after it.)"""
    found = []

    def handle(call, fired):
        name = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, "id", "")
        if name == "_fire_trigger":
            return True
        if _is_write(name) and fired:
            found.append((fn.name, call.lineno, name))
        return fired

    def calls(node):
        return sorted((n for n in ast.walk(node) if isinstance(n, ast.Call)), key=lambda c: (c.lineno, c.col_offset))

    def run(stmts, fired):
        for st in stmts:
            if isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(st, ast.If):
                for c in calls(st.test):
                    fired = handle(c, fired)
                bf, bt = run(st.body, fired)
                of, ot = run(st.orelse, fired) if st.orelse else (fired, False)
                alive = ([bf] if not bt else []) + ([of] if not ot else [])
                if not alive:
                    return bf or of, True
                fired = any(alive)
            elif isinstance(st, (ast.For, ast.While, ast.AsyncFor)):
                for c in calls(st.iter if not isinstance(st, ast.While) else st.test):
                    fired = handle(c, fired)
                bf, _ = run(st.body, fired)
                fired = fired or bf
                if st.orelse:
                    ef, _ = run(st.orelse, fired)
                    fired = fired or ef
            elif isinstance(st, ast.Try):
                bf, bt = run(st.body, fired)
                outs = [bf] + [run(h.body, fired)[0] for h in st.handlers]
                if st.orelse:
                    of, _ = run(st.orelse, bf)
                    outs.append(of)
                fired = any(outs)
                if st.finalbody:
                    fired, _ = run(st.finalbody, fired)
            elif isinstance(st, ast.With):
                for item in st.items:
                    for c in calls(item.context_expr):
                        fired = handle(c, fired)
                fired, t = run(st.body, fired)
                if t:
                    return fired, True
            elif isinstance(st, (ast.Return, ast.Raise)):
                for c in calls(st):
                    fired = handle(c, fired)
                return fired, True
            else:
                for c in calls(st):
                    fired = handle(c, fired)
        return fired, False

    run(fn.body, False)
    return found


def test_no_function_in_the_plugin_writes_states_after_firing_a_trigger():
    tree = ast.parse((SERVER / "plugin.py").read_text())
    offenders = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef):
            offenders += _writes_after_a_fire(node)
    assert offenders == [], f"a trigger fires before these states are written: {offenders}"


def test_the_guard_itself_catches_the_old_order_and_allows_the_good_ones():
    bad = ast.parse(textwrap.dedent('''
        def handler(self, dev, result):
            for t in result.triggers:
                self._fire_trigger(t, dev)
            self._apply_device_states(dev, result.states)
    ''')).body[0]
    assert [w[2] for w in _writes_after_a_fire(bad)] == ["_apply_device_states"]
    good = ast.parse(textwrap.dedent('''
        def handler(self, dev, result, a, b):
            if a:
                self._apply_device_states(dev, [])
                self._fire_trigger("x", dev)
                return
            if b:
                self._apply_device_states(dev, [])
            self._apply_device_states(dev, result.states)
            self._mirror_to_package_camera(1, 2, [])
            self._fire_trigger("y", dev)
    ''')).body[0]
    assert _writes_after_a_fire(good) == []
    mixed = ast.parse(textwrap.dedent('''
        def handler(self, dev, a):
            if a:
                self._fire_trigger("x", dev)
            self._update_thing_states(dev)
    ''')).body[0]
    assert [w[2] for w in _writes_after_a_fire(mixed)] == ["_update_thing_states"]


# ================================================================== the official Protect events handler
class _Camera(FakeDevice):
    def __init__(self):
        super().__init__(30, "Front Camera", {}, "protectCamera")
        self.states = {"motionDetected": False, "onOffState": False, "personDetected": False, "lastMotion": ""}


def _env(env, apply_fails=False, mirror_fails=False):
    p, fake = env
    p._debug = False
    cam = fake.devices.add(_Camera())
    controller = {"cameras": {CAM: 30}, "device": FakeDevice(1, "Controller", {}, "unifiController")}
    p.controllers = {1: controller}
    log = []

    def apply(dev, states):
        log.append("states")
        if apply_fails:
            raise RuntimeError("Indigo refused the write")
        for s in states:
            dev.states[s["key"]] = s["value"]

    def mirror(*a, **k):
        log.append("mirror")
        if mirror_fails:
            raise RuntimeError("mirror failed")

    p._apply_device_states = apply
    p._mirror_event_states_to_package_camera = mirror
    p._mirror_to_package_camera = mirror
    p._fire_trigger = lambda trigger_id, d, predicate=None: log.append(("fire", trigger_id, dict(d.states)))
    return p, controller, cam, log


def _smart(event_id="z1", types=("person",)):
    return {"type": "add", "item": {"type": "smartDetectZone", "id": event_id, "device": CAM, "start": 1798570000000, "end": None,
                                    "smartDetectTypes": list(types)}}


def test_the_states_are_already_written_when_a_detection_trigger_fires(env):
    p, controller, cam, log = _env(env)
    p._on_protect_events_ws(1, _smart())
    kinds = [e if isinstance(e, str) else "fire" for e in log]
    assert kinds == ["states", "mirror", "fire"]
    fire = log[-1]
    assert fire[1] == "personDetected" and fire[2]["personDetected"] is True                 # the action would read the NEW value


def test_a_failed_state_write_still_fires_the_trigger(env):
    p, controller, cam, log = _env(env, apply_fails=True)
    p._on_protect_events_ws(1, _smart())
    assert [e for e in log if not isinstance(e, str)] and log[-1][1] == "personDetected"


def test_a_failed_mirror_to_the_package_camera_still_fires_the_trigger(env):
    p, controller, cam, log = _env(env, mirror_fails=True)
    p._on_protect_events_ws(1, _smart())
    assert log[-1][0] == "fire" and log[-1][2]["personDetected"] is True


def test_a_doorbell_ring_still_sets_its_clearing_timer_after_the_states_and_trigger(env, monkeypatch):
    p, controller, cam, log = _env(env)
    made = []

    class _Timer:
        def __init__(self, delay, fn, args=()):
            self.delay, self.fn, self.args, self.daemon = delay, fn, args, False
            made.append(self)

        def start(self):
            log.append("timer")

        def cancel(self):
            pass

    monkeypatch.setattr(plugin.threading, "Timer", _Timer)
    p._on_protect_events_ws(1, {"type": "add", "item": {"type": "ring", "id": "r1", "device": CAM, "start": 1798570000000, "end": None}})
    kinds = [e if isinstance(e, str) else "fire" for e in log]
    assert kinds[:1] == ["states"] and "fire" in kinds and kinds[-1] == "timer" and len(made) == 1 and made[0].delay == 5.0


# ================================================================== the fast motion path
def _motion_frame(monkeypatch, event_id="m1", end=None):
    monkeypatch.setattr(plugin, "_decode_protect_private_frame",
                        lambda raw: ({"modelKey": "event"}, {"type": "motion", "camera": CAM, "id": event_id, "start": 1798570000000, "end": end}))


def test_motion_states_are_written_before_the_motion_trigger_fires(env, monkeypatch):
    p, controller, cam, log = _env(env)
    _motion_frame(monkeypatch)
    p._on_protect_private_ws(1, b"frame")
    kinds = [e if isinstance(e, str) else "fire" for e in log]
    assert kinds == ["states", "mirror", "fire"]
    fire = log[-1]
    assert fire[1] == "motionDetected" and fire[2]["motionDetected"] is True and fire[2]["onOffState"] is True and fire[2]["lastMotion"]


def test_a_failed_write_still_fires_the_motion_trigger(env, monkeypatch):
    p, controller, cam, log = _env(env, apply_fails=True)
    _motion_frame(monkeypatch)
    p._on_protect_private_ws(1, b"frame")
    assert log[-1][0] == "fire" and log[-1][1] == "motionDetected"


def test_motion_still_fires_once_per_occurrence_and_not_when_it_ends_or_repeats(env, monkeypatch):
    p, controller, cam, log = _env(env)
    _motion_frame(monkeypatch)
    p._on_protect_private_ws(1, b"frame")
    p._on_protect_private_ws(1, b"frame")                                                  # a repeat of the same event id
    _motion_frame(monkeypatch, end=1798570009000)
    p._on_protect_private_ws(1, b"frame")                                                  # the end
    fires = [e for e in log if not isinstance(e, str)]
    assert len(fires) == 1 and cam.states["motionDetected"] is False


# ================================================================== networks update the instant they change
def _declared(type_id):
    root = ET.parse(SERVER / "Devices.xml").getroot()
    d = next(x for x in root.iter("Device") if x.get("id") == type_id)
    zero = {"Boolean": False, "Number": 0, "String": ""}
    states = {s.get("id"): zero[s.find("ValueType").text] for s in d.iter("State")}
    states["onOffState"] = False
    return states


class _NetDev(FakeDevice):
    def __init__(self, dev_id, name, type_id, network_id):
        super().__init__(dev_id, name, {"controllerId": "1", "networkId": network_id}, type_id)
        self.states = _declared(type_id)
        self.ui = {}

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]
            if "uiValue" in s:
                self.ui[s["key"]] = s["uiValue"]


WORK = {"_id": "n-work", "name": "Work", "purpose": "corporate", "enabled": True, "vlan": 7, "vlan_enabled": True, "ip_subnet": "10.0.7.1/24"}
NORD = {"_id": "n-nord", "name": "NordVPN (US)", "purpose": "vpn-client", "enabled": True, "vpn_type": "wireguard-client", "ip_subnet": "10.5.0.2/16"}


def _net_env(env):
    p, fake = env
    p._debug = False
    devs = {"view": fake.devices.add(_NetDev(60, "Network: Work", "vlanNetwork", "n-work")),
            "switch": fake.devices.add(_NetDev(61, "Switch: Work", "networkSwitch", "n-work")),
            "vpn": fake.devices.add(_NetDev(62, "VPN: NordVPN (US)", "vpnNetwork", "n-nord"))}
    calls = []
    api = types.SimpleNamespace(get_clients=lambda: calls.append("clients") or [], get_networks=lambda: calls.append("networks") or [])
    p.controllers = {1: {"network_api": api, "vlan_networks": {"n-work": 61, "n-nord": 62}, "device": FakeDevice(1, "Controller", {}, "unifiController")}}
    p.logger.errors = []
    return p, devs, calls


def _sync(*records):
    return {"meta": {"rc": "ok", "message": "networkconf:sync"}, "data": list(records)}


def test_switching_a_network_off_shows_on_its_devices_at_once_without_a_request(env):
    p, devs, calls = _net_env(env)
    p._on_network_ws(1, _sync(dict(WORK, enabled=False)))
    s = devs["switch"]
    assert s.states["status"] == "disabled" and s.states["onOffState"] is False and s.ui["onOffState"] == "Disabled"
    assert s.states["networkName"] == "Work" and s.states["vlanId"] == 7
    assert calls == ["clients"]                                                             # the network came from the message; only the client counts were asked for


def test_and_back_on_again(env):
    p, devs, calls = _net_env(env)
    p._on_network_ws(1, _sync(dict(WORK, enabled=False)))
    p._on_network_ws(1, _sync(WORK))
    assert devs["switch"].states["status"] == "enabled" and devs["switch"].ui["onOffState"] == "Enabled"


def test_a_vpn_network_switched_off_reads_not_connected_straight_away(env):
    p, devs, calls = _net_env(env)
    devs["vpn"].states.update(connected=True, connectionStatus="connected", rxKbps=0.7)
    p._on_network_ws(1, _sync(dict(NORD, enabled=False)))
    v = devs["vpn"].states
    assert (v["status"], v["connected"], v["connectionStatus"], v["rxKbps"]) == ("disabled", False, "disabled", 0.0)


def test_unknown_networks_and_junk_in_the_message_are_ignored(env):
    p, devs, calls = _net_env(env)
    p._on_network_ws(1, _sync(dict(WORK, _id="someone-elses", enabled=False), "junk", None, {"no": "id"}))
    p._on_network_ws(1, {"meta": {"message": "networkconf:sync"}, "data": "nonsense"})
    p._on_network_ws(1, {"meta": {"message": "networkconf:sync"}})
    assert devs["switch"].states["status"] == "" and devs["view"].states["status"] == "" and calls == [] and p.logger.errors == []                # nothing is asked for


def test_every_device_of_that_network_is_updated(env):
    p, devs, calls = _net_env(env)
    p.controllers[1]["vlan_networks"]["n-work"] = 61                                        # one id is held per network
    p._on_network_ws(1, _sync(dict(WORK, name="Work Renamed")))
    assert devs["switch"].states["networkName"] == "Work Renamed"


def test_networkconf_sync_is_a_used_message_and_no_longer_captured_as_unknown(env):
    p, devs, calls = _net_env(env)
    p.controllers[1]["device"] = FakeDevice(1, "Controller", {"captureControllerMessages": "true"}, "unifiController")
    p.logger.infos = []
    p._on_network_ws(1, _sync(WORK))
    assert "networkconf:sync" in plugin.NETWORK_WS_HANDLED and [m for m in p.logger.infos if "[Message capture]" in m] == []
