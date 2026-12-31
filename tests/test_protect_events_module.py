"""protect_events.py on its own: plain dictionaries in, states and triggers out, no Indigo anywhere.

The handler's behaviour is covered end to end in the other test files; these pin the module's own contract so a change to
the event logic can be tested (and contributed) without an Indigo test harness.
"""

import re
import subprocess
import sys
import types
from pathlib import Path

import conftest  # noqa: F401  (puts the plugin folder on the path)
import protect_events as pe

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
CAM = "cam-1"
NOW = "2026-12-30 09:00:00"


def ev(kind, event_id, end=None, types=None):
    e = {"type": kind, "id": event_id, "start": 1798570000000, "end": end}
    if types is not None:
        e["smartDetectTypes"] = types
    return e


class Camera:
    """The controller dictionary and the camera's states, applying what interpret_event decides, like the plugin does."""
    def __init__(self, smart_as_motion=False):
        self.controller, self.states, self.fired = {}, {}, []
        self.smart_as_motion = smart_as_motion

    def send(self, event, fast_path=False, at=0.0):
        r = pe.interpret_event(self.controller, CAM, event, self.states, NOW,
                               smart_counts_as_motion=self.smart_as_motion, fast_path_active=fast_path, now_ts=at)
        self.fired += r.triggers
        for s in r.states:
            self.states[s["key"]] = s["value"]
        return r


# ------------------------------------------------------------------ independence
def test_the_module_never_imports_indigo():
    source = (SERVER / "protect_events.py").read_text()
    assert not re.search(r"^\s*(import|from)\s+indigo\b", source, re.M)
    out = subprocess.run([sys.executable, "-c", "import sys; sys.modules['indigo'] = None; import protect_events"],
                         cwd=SERVER, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr


def test_the_plugin_still_exposes_the_two_tables_from_their_old_home():
    import plugin
    assert plugin.SMART_DETECT_STATES is pe.SMART_DETECT_STATES and plugin.AUDIO_DETECT_STATES is pe.AUDIO_DETECT_STATES


# ------------------------------------------------------------------ what each kind of message decides
def test_a_motion_event_starts_and_ends_motion():
    c = Camera()
    r = c.send(ev("motion", "m1"))
    assert r.triggers == ["motionDetected"] and c.states["motionDetected"] is True and c.states["lastMotion"] == NOW
    assert (r.doorbell_ring, r.fast_path_skipped, r.ring_ignored) == (False, False, False)
    c.send(ev("motion", "m1", end=1798570009000))
    assert c.states["motionDetected"] is False and c.states["onOffState"] is False


def test_while_the_fast_path_is_live_motion_is_left_to_it_but_other_events_are_not():
    c = Camera()
    r = c.send(ev("motion", "m1"), fast_path=True)
    assert r.fast_path_skipped and r.states == [] and r.triggers == [] and c.controller.get("detection_events") is None
    c.send(ev("smartDetectZone", "z1", types=["person"]), fast_path=True)
    assert c.states["personDetected"] is True


def test_smart_types_arrive_start_once_and_end():
    c = Camera()
    assert c.send(ev("smartDetectZone", "z1", types=[])).triggers == []
    assert c.send(ev("smartDetectZone", "z1", types=["person"])).triggers == ["personDetected"]
    assert c.send(ev("smartDetectZone", "z1", types=["person", "vehicle"])).triggers == ["vehicleDetected"]
    assert c.send(ev("smartDetectZone", "z1", types=["person"])).triggers == []
    c.send(ev("smartDetectZone", "z1", end=1798570009000, types=["person"]))
    assert c.states["personDetected"] is False and c.states["vehicleDetected"] is False


def test_audio_events_have_their_aggregate_and_each_type():
    c = Camera()
    r = c.send(ev("smartAudioDetect", "a1", types=["alrmSmoke", "alrmSpeak"]))
    assert c.states["audioDetected"] is True and c.states["lastAudio"] == NOW
    assert r.triggers == ["smokeAlarmDetected", "speechDetected"]
    c.send(ev("smartAudioDetect", "a1", end=1798570009000, types=["alrmSmoke", "alrmSpeak"]))
    assert not any(c.states[k] for k in ("audioDetected", "smokeAlarmDetected", "speechDetected"))


def test_an_unknown_type_is_tracked_but_does_nothing():
    c = Camera()
    r = c.send(ev("smartDetectZone", "z1", types=["animal"]))
    assert r.states == [] and r.triggers == []
    assert c.controller["detections_live"][(CAM, "animal")] == {"z1"}


def test_a_ring_is_one_ring_however_many_messages_and_asks_the_caller_for_the_timer():
    c = Camera()
    r = c.send(ev("ring", "r1"))
    assert r.doorbell_ring and r.triggers == ["doorbellRing"] and c.states["doorbellRinging"] is True and c.states["lastDoorbellRing"] == NOW
    again = c.send(ev("ring", "r1"))
    assert again.ring_ignored and not again.doorbell_ring and again.triggers == [] and again.states == []
    assert c.send(ev("ring", "r2"), at=10.0).doorbell_ring                                  # a second press, ten seconds later


def test_only_the_last_fifty_ring_ids_are_remembered():
    c = Camera()
    for i in range(60):
        c.send(ev("ring", f"r{i}"), at=i * 10.0)                                            # sixty presses, ten seconds apart
    assert len(c.controller["handled_ring_ids"]) == 50 and c.send(ev("ring", "r0"), at=1000.0).doorbell_ring   # r0 was forgotten


def test_other_event_types_decide_nothing():
    c = Camera()
    for kind in ("sensorMotion", "smartAudioDetectX", "", "nonsense"):
        r = c.send(ev(kind, "x1"))
        assert r.states == [] and r.triggers == [] and not r.doorbell_ring


def test_the_active_event_set_follows_starts_and_ends():
    c = Camera()
    c.send(ev("motion", "m1"))
    c.send(ev("smartDetectZone", "z1", types=["person"]))
    assert c.controller["active_protect_events"] == {"m1", "z1"}
    c.send(ev("motion", "m1", end=1798570009000))
    assert c.controller["active_protect_events"] == {"z1"}


# ------------------------------------------------------------------ smart detections as motion, at module level
def test_smart_as_motion_is_one_trigger_for_one_occurrence_and_clears_last():
    c = Camera(smart_as_motion=True)
    c.send(ev("smartDetectZone", "z1", types=["person"]))
    c.send(ev("motion", "m1"))
    assert c.fired.count("motionDetected") == 1
    c.send(ev("smartDetectZone", "z1", end=1798570009000, types=["person"]))
    assert c.states["motionDetected"] is True
    c.send(ev("motion", "m1", end=1798570019000))
    assert c.states["motionDetected"] is False


def test_smart_as_motion_leaves_fast_path_motion_alone():
    c = Camera(smart_as_motion=True)
    c.states["motionDetected"] = True                                                   # set by the fast path, untracked
    c.send(ev("smartDetectZone", "z1", types=["person"]))
    c.send(ev("smartDetectZone", "z1", end=1798570009000, types=["person"]))
    assert c.fired == ["personDetected"] and c.states["motionDetected"] is True


def test_the_setting_off_means_smart_never_touches_motion():
    c = Camera(smart_as_motion=False)
    c.send(ev("smartDetectZone", "z1", types=["person"]))
    assert "motionDetected" not in c.states and "smart_motion_events" not in c.controller


# ------------------------------------------------------------------ the adapter in plugin.py
def test_the_plugin_writes_states_then_mirrors_then_fires_triggers(env):
    p, fake = env
    p._debug = False
    from conftest import FakeDevice
    dev = fake.devices.add(FakeDevice(30, "Front Camera", {}, "protectCamera"))
    dev.states = {}
    p.controllers = {1: {"cameras": {CAM: 30}}}
    order = []
    p._fire_trigger = lambda trigger_id, d, predicate=None: order.append(("trigger", trigger_id))
    p._apply_device_states = lambda d, states: order.append(("states", [s["key"] for s in states]))
    p._mirror_event_states_to_package_camera = lambda *a, **k: order.append(("mirror",))
    p._on_protect_events_ws(1, {"type": "add", "item": ev("smartDetectZone", "z1", types=["person"]) | {"device": CAM}})
    assert [o[0] for o in order] == ["states", "mirror", "trigger"] and order[-1] == ("trigger", "personDetected")


def test_a_ring_sets_one_timer_and_a_second_press_replaces_it(env, monkeypatch):
    import plugin
    p, fake = env
    p._debug = False
    from conftest import FakeDevice
    dev = fake.devices.add(FakeDevice(30, "Doorbell", {}, "protectCamera"))
    dev.states = {}
    p.controllers = {1: {"cameras": {CAM: 30}}}
    made = []

    class _Timer:
        def __init__(self, delay, fn, args=()):
            self.delay, self.fn, self.args, self.cancelled, self.daemon = delay, fn, args, False, False
            made.append(self)

        def start(self):
            pass

        def cancel(self):
            self.cancelled = True

    monkeypatch.setattr(plugin.threading, "Timer", _Timer)
    clock = [1_800_000_000.0]
    monkeypatch.setattr(plugin.time, "time", lambda: clock[0])
    p._fire_trigger = lambda *a, **k: None
    p._apply_device_states = lambda *a, **k: None
    p._mirror_event_states_to_package_camera = lambda *a, **k: None
    msg = lambda i: {"type": "add", "item": ev("ring", i) | {"device": CAM}}
    p._on_protect_events_ws(1, msg("r1"))
    p._on_protect_events_ws(1, msg("r1"))                                               # an update of the same press
    assert len(made) == 1 and made[0].delay == 5.0 and made[0].fn.__name__ == "_clear_doorbell"
    clock[0] += 10.0                                                                    # the visitor presses again
    p._on_protect_events_ws(1, msg("r2"))
    assert len(made) == 2 and made[0].cancelled is True and made[1].cancelled is False
