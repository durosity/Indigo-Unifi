"""Doorbell de-duplication, the clear timer, and Package Camera mirroring of
event states. Run: python3 -m pytest tests"""

import threading
import types

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin


class Cam:
    def __init__(self, dev_id, name):
        self.id, self.name, self.deviceTypeId, self.pluginProps = dev_id, name, "protectCamera", {}
        self.states = {"doorbellRinging": False, "lastDoorbellRing": ""}

    def updateStatesOnServer(self, changes):
        for c in changes:
            self.states[c["key"]] = c["value"]


class Timer:
    made = []

    def __init__(self, sec, fn, args=()):
        self.fn, self.args, self.cancelled, self.daemon = fn, args, False, False
        Timer.made.append(self)

    def start(self):
        pass

    def cancel(self):
        self.cancelled = True

    def fire(self):
        self.fn(*self.args)


def _setup(env, monkeypatch):
    p, fake = env
    p._debug = False
    cam = fake.devices.add(Cam(10, "Doorbell"))
    pkg = fake.devices.add(Cam(11, "Doorbell Package"))
    p.controllers = {1: {"cameras": {"C1": cam.id}, "package_cameras": {str(cam.id): pkg.id}}}
    rings = []
    p._fire_trigger = lambda tid, dev: rings.append(tid)
    p._mirror_states = lambda dev_id, states: fake.devices[dev_id].updateStatesOnServer(states) if dev_id else None
    Timer.made = []
    monkeypatch.setattr(plugin.threading, "Timer", Timer)
    return p, cam, pkg, rings


def _ring(p, event_id, kind="add"):
    p._on_protect_events_ws(1, {"type": kind, "item": {"type": "ring", "id": event_id, "device": "C1"}})


def test_one_press_rings_once(env, monkeypatch):
    p, cam, pkg, rings = _setup(env, monkeypatch)
    _ring(p, "E1")
    _ring(p, "E1", "update")                     # same press, follow-up message
    assert rings == ["doorbellRing"]
    assert cam.states["doorbellRinging"] is True and pkg.states["doorbellRinging"] is True


def test_second_press_restarts_clear_timer(env, monkeypatch):
    p, cam, pkg, rings = _setup(env, monkeypatch)
    clock = [1_800_000_000.0]
    monkeypatch.setattr(plugin.time, "time", lambda: clock[0])
    _ring(p, "E1")
    clock[0] += 10.0                                                                     # a genuine second press, some seconds later
    _ring(p, "E2")
    assert rings == ["doorbellRing", "doorbellRing"]
    first, second = Timer.made
    assert first.cancelled and not second.cancelled
    second.fire()
    assert cam.states["doorbellRinging"] is False
    assert pkg.states["doorbellRinging"] is False   # the clear reaches the package camera too

