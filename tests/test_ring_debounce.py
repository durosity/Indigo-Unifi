"""One press of a doorbell is one ring - even when Protect reports it as two events.

Seen on a real doorbell (the Protect log at 14:27:36-37): ONE press produced two ring events with different ids, started about 0.3 s apart and
reported 0.907 s apart, so the trigger fired twice. The plugin already ignored repeat messages for the SAME event id; it could not catch two different
ids. A second ring on the same camera within RING_DEBOUNCE_SEC of the last one acted on is now the same press: no states, no trigger, no timer.
A genuine second press seconds later still counts.
"""

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
import protect_events as pe
from test_protect_camera_fixes import Timer, _ring, _setup

NOW = "2026-12-31 14:27:36"


def ring(event_id):
    return {"type": "ring", "id": event_id, "start": 1798570000000, "end": None}


class Door:
    """A doorbell's controller dictionary and states, applying what interpret_event decides, as the plugin does."""
    def __init__(self, cam="door"):
        self.controller, self.states, self.cam, self.fired = {}, {}, cam, []

    def press(self, event_id, at):
        r = pe.interpret_event(self.controller, self.cam, ring(event_id), self.states, NOW, now_ts=at)
        self.fired += r.triggers
        for s in r.states:
            self.states[s["key"]] = s["value"]
        return r


def test_the_captured_double_one_press_two_events_fires_once():
    d = Door()
    first = d.press("evt-a", 0.0)                          # reported at 14:27:36.467
    second = d.press("evt-b", 0.907)                       # a different id, reported 0.907 s later (14:27:37.374)
    assert first.doorbell_ring and first.triggers == ["doorbellRing"]
    assert second.ring_ignored and not second.doorbell_ring and second.triggers == [] and second.states == []
    assert d.fired == ["doorbellRing"]


def test_a_genuine_second_press_a_few_seconds_later_still_counts():
    d = Door()
    d.press("evt-a", 0.0)
    assert d.press("evt-b", pe.RING_DEBOUNCE_SEC - 0.001).ring_ignored                   # just inside the window: the same press
    assert d.press("evt-c", pe.RING_DEBOUNCE_SEC).doorbell_ring                          # at the window: a new press
    assert d.fired == ["doorbellRing", "doorbellRing"]


def test_the_window_runs_from_the_last_ring_acted_on_not_from_the_ignored_one():
    d = Door()
    d.press("a", 0.0)
    assert d.press("b", 2.0).ring_ignored                                                # ignored, and does not extend the window
    assert d.press("c", 3.5).doorbell_ring                                               # 3.5 s after the last ring that counted
    assert d.fired == ["doorbellRing", "doorbellRing"]


def test_a_later_message_about_an_ignored_event_is_still_ignored():
    d = Door()
    d.press("a", 0.0)
    assert d.press("b", 0.9).ring_ignored
    assert d.press("b", 20.0).ring_ignored                                               # an update of the ignored event, long after: not a new press
    assert d.fired == ["doorbellRing"]


def test_each_doorbell_has_its_own_window():
    a, b = Door("front"), Door("back")
    b.controller = a.controller                                                          # one controller, two doorbells
    a.press("a1", 0.0)
    assert b.press("b1", 0.5).doorbell_ring                                              # a different camera, half a second later: its own press
    assert a.press("a2", 0.6).ring_ignored


def test_other_kinds_of_event_are_not_affected_by_a_ring_just_before_them():
    d = Door()
    d.press("a", 0.0)
    person = pe.interpret_event(d.controller, d.cam, {"type": "smartDetectZone", "id": "z1", "start": 1798570000000, "end": None,
                                                      "smartDetectTypes": ["person"]}, d.states, NOW, now_ts=0.4)
    assert person.triggers == ["personDetected"]


def test_without_a_supplied_time_the_clock_is_used(monkeypatch):
    d = Door()
    monkeypatch.setattr(pe.time, "time", lambda: 5000.0)
    first = pe.interpret_event(d.controller, "door", ring("a"), d.states, NOW)
    monkeypatch.setattr(pe.time, "time", lambda: 5000.5)
    assert first.doorbell_ring and pe.interpret_event(d.controller, "door", ring("b"), d.states, NOW).ring_ignored
    monkeypatch.setattr(pe.time, "time", lambda: 5004.0)
    assert pe.interpret_event(d.controller, "door", ring("c"), d.states, NOW).doorbell_ring


def test_the_window_is_a_few_seconds():
    assert pe.RING_DEBOUNCE_SEC == 3.0


# ================================================================== through the plugin, with the real clock hooks
def test_through_the_plugin_one_press_reported_twice_fires_one_trigger_sets_one_timer_and_moves_the_state_once(env, monkeypatch):
    p, cam, pkg, rings = _setup(env, monkeypatch)
    clock = [1_800_000_000.0]
    monkeypatch.setattr(plugin.time, "time", lambda: clock[0])
    _ring(p, "evt-a")
    clock[0] += 0.907
    _ring(p, "evt-b")                                                                   # the second event for the same press
    assert rings == ["doorbellRing"] and len(Timer.made) == 1
    assert cam.states["doorbellRinging"] is True and cam.states["lastDoorbellRing"]
    stamp = cam.states["lastDoorbellRing"]
    clock[0] += 4.0                                                                     # a visitor presses again
    _ring(p, "evt-c")
    assert rings == ["doorbellRing", "doorbellRing"] and len(Timer.made) == 2 and Timer.made[0].cancelled
    assert pkg.states["doorbellRinging"] is True and stamp                              # the Package Camera follows


def test_an_ignored_ring_leaves_the_clear_timer_and_the_state_alone(env, monkeypatch):
    p, cam, pkg, rings = _setup(env, monkeypatch)
    clock = [1_800_000_000.0]
    monkeypatch.setattr(plugin.time, "time", lambda: clock[0])
    _ring(p, "evt-a")
    first_timer = Timer.made[0]
    clock[0] += 0.9
    _ring(p, "evt-b")
    assert len(Timer.made) == 1 and not first_timer.cancelled                            # the running timer was not restarted or cancelled
