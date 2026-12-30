"""Opt-in "Smart detections count as motion".

A camera reports plain motion and smart detections (person, vehicle ...) as separate events and sometimes sends only the
smart one, so motionDetected and the motion trigger never fired. With the setting on, a smart detection also switches
motion on - but one occurrence must still be one trigger, so the trigger fires only when motion turns on from off.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
CAM = "cam-1"
END = 1798570009000


class _Camera(FakeDevice):
    def __init__(self):
        super().__init__(30, "Front Camera", {}, "protectCamera")
        self.states = {"motionDetected": False, "onOffState": False}


def _setup(env, setting="true"):
    p, fake = env
    p._debug = False
    cam = fake.devices.add(_Camera())
    cdev = FakeDevice(1, "Controller", {} if setting is None else {"smartCountsAsMotion": setting}, "unifiController")
    controller = {"cameras": {CAM: 30}, "device": cdev}
    p.controllers = {1: controller}
    fired = []

    def apply(dev, states):
        for s in states:
            dev.states[s["key"]] = s["value"]

    p._apply_device_states = apply
    p._fire_trigger = lambda trigger_id, d, predicate=None: fired.append(trigger_id)
    p._mirror_event_states_to_package_camera = lambda *a, **k: None
    return p, controller, cam, fired


def _ev(kind, event_id, end=None, types=None):
    item = {"type": kind, "id": event_id, "device": CAM, "start": 1798570000000, "end": end}
    if types is not None:
        item["smartDetectTypes"] = types
    return {"type": "add" if end is None else "update", "item": item}


def _send(p, *events):
    for e in events:
        p._on_protect_events_ws(1, e)


def _motion_triggers(fired):
    return fired.count("motionDetected")


# ------------------------------------------------------------------ the case it exists for
def test_a_smart_detection_with_no_motion_event_switches_motion_on_and_off(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("smartDetectZone", "z1", types=["person"]))
    assert cam.states["motionDetected"] is True and cam.states["onOffState"] is True
    assert _motion_triggers(fired) == 1 and "personDetected" in fired
    _send(p, _ev("smartDetectZone", "z1", end=END, types=["person"]))
    assert cam.states["motionDetected"] is False and cam.states["onOffState"] is False
    assert cam.states["personDetected"] is False


def test_a_detection_whose_type_has_not_arrived_yet_still_counts_as_motion(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("smartDetectZone", "z1", types=[]))
    assert cam.states["motionDetected"] is True and _motion_triggers(fired) == 1


def test_all_three_kinds_of_smart_event_count(env):
    for kind in ("smartDetectZone", "smartDetectLine", "smartDetectLoiterZone"):
        p, controller, cam, fired = _setup(env)
        _send(p, _ev(kind, "z1", types=["vehicle"]))
        assert cam.states["motionDetected"] is True and _motion_triggers(fired) == 1, kind


# ------------------------------------------------------------------ one occurrence is still one trigger
def test_motion_then_smart_is_one_trigger_and_stays_on_until_both_have_ended(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("motion", "m1"), _ev("smartDetectZone", "z1", types=["person"]))
    assert _motion_triggers(fired) == 1
    _send(p, _ev("motion", "m1", end=END))                                            # the plain motion ends first
    assert cam.states["motionDetected"] is True                                       # the person is still there
    _send(p, _ev("smartDetectZone", "z1", end=END, types=["person"]))
    assert cam.states["motionDetected"] is False


def test_smart_then_motion_is_one_trigger_and_the_first_end_does_not_clear_it(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("smartDetectZone", "z1", types=["person"]), _ev("motion", "m1"))
    assert _motion_triggers(fired) == 1
    _send(p, _ev("smartDetectZone", "z1", end=END, types=["person"]))                 # the smart one ends first
    assert cam.states["motionDetected"] is True
    _send(p, _ev("motion", "m1", end=END))
    assert cam.states["motionDetected"] is False


def test_overlapping_smart_detections_hold_motion_until_the_last_ends(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("smartDetectZone", "z1", types=["person"]), _ev("smartDetectZone", "z2", types=["vehicle"]))
    assert _motion_triggers(fired) == 1
    _send(p, _ev("smartDetectZone", "z1", end=END, types=["person"]))
    assert cam.states["motionDetected"] is True
    _send(p, _ev("smartDetectZone", "z2", end=END, types=["vehicle"]))
    assert cam.states["motionDetected"] is False


def test_a_second_occurrence_after_a_gap_fires_again(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("smartDetectZone", "z1", types=["person"]), _ev("smartDetectZone", "z1", end=END, types=["person"]))
    _send(p, _ev("smartDetectZone", "z2", types=["person"]))
    assert _motion_triggers(fired) == 2


def test_repeated_updates_of_one_smart_event_do_not_fire_again(env):
    p, controller, cam, fired = _setup(env)
    for _ in range(4):
        _send(p, _ev("smartDetectZone", "z1", types=["person"]))
    assert _motion_triggers(fired) == 1


# ------------------------------------------------------------------ the fast path
def test_motion_already_on_from_the_fast_path_is_left_alone(env):
    p, controller, cam, fired = _setup(env)
    cam.states["motionDetected"] = True                                               # set by the private fast path, untracked
    _send(p, _ev("smartDetectZone", "z1", types=["person"]))
    assert _motion_triggers(fired) == 0                                               # no second trigger
    _send(p, _ev("smartDetectZone", "z1", end=END, types=["person"]))
    assert cam.states["motionDetected"] is True                                       # and it does not switch it off early


# ------------------------------------------------------------------ off by default
def test_nothing_changes_unless_it_is_switched_on(env):
    for setting in ("false", False, None, ""):
        p, controller, cam, fired = _setup(env, setting=setting)
        _send(p, _ev("smartDetectZone", "z1", types=["person"]))
        assert cam.states["motionDetected"] is False and _motion_triggers(fired) == 0 and "personDetected" in fired, setting


def test_with_it_off_every_new_motion_event_still_fires_as_before(env):
    p, controller, cam, fired = _setup(env, setting="false")
    _send(p, _ev("motion", "m1"), _ev("motion", "m2"))
    assert _motion_triggers(fired) == 2


def test_with_it_on_overlapping_plain_motion_is_also_one_trigger(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("motion", "m1"), _ev("motion", "m2"))
    assert _motion_triggers(fired) == 1 and cam.states["motionDetected"] is True
    _send(p, _ev("motion", "m1", end=END))
    assert cam.states["motionDetected"] is True
    _send(p, _ev("motion", "m2", end=END))
    assert cam.states["motionDetected"] is False


# ------------------------------------------------------------------ what it must not touch
def test_audio_detections_never_count_as_motion(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("smartAudioDetect", "a1", types=["alrmSmoke"]))
    assert cam.states["motionDetected"] is False and _motion_triggers(fired) == 0


def test_a_smart_message_with_no_event_id_is_ignored_for_motion(env):
    p, controller, cam, fired = _setup(env)
    item = {"type": "smartDetectZone", "device": CAM, "start": 1798570000000, "end": None, "smartDetectTypes": ["person"]}
    _send(p, {"type": "add", "item": item})
    assert cam.states["motionDetected"] is False and _motion_triggers(fired) == 0


def test_an_end_for_a_smart_event_that_never_started_does_not_clear_real_motion(env):
    p, controller, cam, fired = _setup(env)
    _send(p, _ev("motion", "m1"))
    _send(p, _ev("smartDetectZone", "never-seen", end=END, types=["person"]))
    assert cam.states["motionDetected"] is True


def test_a_dropped_event_feed_forgets_which_smart_events_it_was_following(env):
    import types as _t
    p, controller, cam, fired = _setup(env)
    dev = cam
    dev.states["eventFeedLive"] = True
    controller["protect_events_ws"] = _t.SimpleNamespace(connected=False)
    controller["event_feed_last_up"] = 0
    controller["smart_motion_events"] = {"z1"}
    p._mirror_to_package_camera = lambda *a, **k: None
    p._check_event_feed_health(1)
    assert "smart_motion_events" not in controller


def test_the_setting_is_a_controller_tick_box_that_defaults_to_off():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    ctrl = next(d for d in root.iter("Device") if d.get("id") == "unifiController")
    field = next(f for f in ctrl.iter("Field") if f.get("id") == "smartCountsAsMotion")
    assert (field.get("type"), field.get("defaultValue"), field.get("visibleBindingId")) == ("checkbox", "false", "enableProtect")
    unas = next(d for d in root.iter("Device") if d.get("id") == "unifiDriveController")
    assert not any(f.get("id") == "smartCountsAsMotion" for f in unas.iter("Field"))
