"""Protect sensors: the fields the plugin reads, and the opt-in "Capture Protect sensor data".

The plugin used to read stats.motion.isTriggered and stats.alarm.isTriggered, which are not in a sensor record, so a
sensor's motion and a leak or smoke alarm never registered. The records below have the shape of Ubiquiti's published
"Get all sensors" schema: isMotionDetected (a boolean), and alarmTriggeredAt / leakDetectedAt / externalLeakDetectedAt /
tamperingDetectedAt (timestamps, null when never seen; the published sample shows 0).
"""

import json
import types
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
SENSOR_STATES = {s.get("id"): s.find("ValueType").text
                 for d in ET.parse(SERVER / "Devices.xml").getroot().iter("Device") if d.get("id") == "protectSensor"
                 for s in d.iter("State")}
MOTION_AT = 1798570000000


class _Sensor(FakeDevice):
    """A sensor device with every declared state defined (as Indigo has), recording what is written to it."""
    def __init__(self, dev_id, name, props):
        super().__init__(dev_id, name, props, "protectSensor")
        zero = {"Boolean": False, "Number": 0, "String": ""}
        self.states = {k: zero[t] for k, t in SENSOR_STATES.items()}
        self.states["onOffState"] = False
        self.ui = {}

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]
            if "uiValue" in s:
                self.ui[s["key"]] = s["uiValue"]


def _record(**overrides):
    rec = {"id": "s1", "modelKey": "sensor", "name": "Hall Sensor", "mac": "AA:BB:CC:00:11:22", "state": "CONNECTED",
           "mountType": "none", "batteryStatus": {"percentage": 87, "isLow": False},
           "stats": {"light": {"value": 120, "status": "neutral"}, "humidity": {"value": 51.24, "status": "neutral"},
                     "temperature": {"value": 20.84, "status": "neutral"}},
           "isOpened": False, "openStatusChangedAt": None, "isMotionDetected": False, "motionDetectedAt": None,
           "alarmTriggeredAt": None, "leakDetectedAt": None, "externalLeakDetectedAt": None, "tamperingDetectedAt": None}
    rec.update(overrides)
    return rec


def _setup(env, record=None, props=None, capture=False):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(_Sensor(30, "Hall Sensor", props or {}))
    cdev = FakeDevice(1, "Controller", {"captureSensorData": "true"} if capture else {}, "unifiController")
    holder = {"rec": record or _record()}
    api = types.SimpleNamespace(get_sensor=lambda sid: holder["rec"], _sensors_by_id={})
    p.controllers = {1: {"protect_api": api, "sensors": {"s1": 30}, "device": cdev, "cameras": {}}}
    fired = []
    p._fire_trigger = lambda trigger_id, d, predicate=None: fired.append(trigger_id)
    p.logger.infos, p.logger.errors, p.logger.warnings = [], [], []
    return p, dev, holder, fired


def _update(p):
    p._update_sensor_states(1, "s1")


# ------------------------------------------------------------------ motion
def test_a_general_purpose_sensor_reports_motion_from_isMotionDetected(env):
    p, dev, holder, fired = _setup(env)
    holder["rec"] = _record(isMotionDetected=True, motionDetectedAt=MOTION_AT)
    _update(p)
    assert dev.states["motionDetected"] is True and dev.states["onOffState"] is True and dev.ui["onOffState"] == "Detected"
    assert dev.states["lastMotion"] == datetime.fromtimestamp(MOTION_AT / 1000).strftime("%Y-%m-%d %H:%M:%S")
    assert fired == ["sensorMotionDetected"]


def test_motion_fires_once_and_clears(env):
    p, dev, holder, fired = _setup(env)
    holder["rec"] = _record(isMotionDetected=True, motionDetectedAt=MOTION_AT)
    _update(p)
    _update(p)                                                                        # still active: no second trigger
    assert fired == ["sensorMotionDetected"]
    holder["rec"] = _record(isMotionDetected=False, motionDetectedAt=MOTION_AT)
    _update(p)
    assert dev.states["motionDetected"] is False and dev.states["onOffState"] is False and dev.ui["onOffState"] == "Clear"


def test_the_field_the_plugin_used_to_read_is_not_a_motion_signal(env):
    p, dev, holder, fired = _setup(env)
    holder["rec"] = _record(stats={"motion": {"isTriggered": True}})                  # not a real field
    del holder["rec"]["isMotionDetected"]
    _update(p)
    assert dev.states["motionDetected"] is False and fired == []


# ------------------------------------------------------------------ leak, alarm, tamper
def test_a_leak_sensor_reads_wet_when_a_leak_timestamp_is_set(env):
    p, dev, holder, fired = _setup(env, _record(mountType="leak"))
    _update(p)
    assert dev.states["onOffState"] is False and dev.ui["onOffState"] == "Dry" and dev.states["leakDetected"] is False
    holder["rec"] = _record(mountType="leak", leakDetectedAt=MOTION_AT)
    _update(p)
    assert dev.states["onOffState"] is True and dev.ui["onOffState"] == "Wet"
    assert dev.states["leakDetected"] is True and dev.states["alarmActive"] is True and fired == ["sensorAlarmTriggered"]


def test_an_external_leak_probe_counts_as_a_leak(env):
    p, dev, holder, fired = _setup(env, _record(mountType="leak", externalLeakDetectedAt=MOTION_AT))
    _update(p)
    assert dev.states["leakDetected"] is True and dev.ui["onOffState"] == "Wet"


@pytest.mark.parametrize("unseen", [None, 0])
def test_a_timestamp_that_is_null_or_zero_means_it_has_not_happened(env, unseen):
    p, dev, holder, fired = _setup(env, _record(mountType="leak", alarmTriggeredAt=unseen, leakDetectedAt=unseen,
                                                externalLeakDetectedAt=unseen, tamperingDetectedAt=unseen))
    _update(p)
    assert (dev.states["alarmActive"], dev.states["leakDetected"], dev.states["tamperDetected"]) == (False, False, False)
    assert fired == []


def test_a_smoke_or_co_alarm_sets_alarmActive_but_not_leak(env):
    p, dev, holder, fired = _setup(env, _record(alarmTriggeredAt=MOTION_AT))
    _update(p)
    assert dev.states["alarmActive"] is True and dev.states["leakDetected"] is False and fired == ["sensorAlarmTriggered"]


def test_the_primary_state_setting_can_make_the_sensor_read_alarm_or_leak(env):
    p, dev, holder, fired = _setup(env, _record(alarmTriggeredAt=MOTION_AT), props={"primaryState": "alarm"})
    _update(p)
    assert dev.states["onOffState"] is True and dev.ui["onOffState"] == "Alarm"
    p, dev, holder, fired = _setup(env, _record(leakDetectedAt=MOTION_AT), props={"primaryState": "leak"})
    _update(p)
    assert dev.states["onOffState"] is True and dev.ui["onOffState"] == "Wet"


def test_tamper_is_its_own_state_and_not_an_alarm(env):
    p, dev, holder, fired = _setup(env, _record(tamperingDetectedAt=MOTION_AT))
    _update(p)
    assert dev.states["tamperDetected"] is True and dev.states["alarmActive"] is False and fired == []


# ------------------------------------------------------------------ what already worked still does
def test_a_door_sensor_still_reports_open_and_closed_and_fires(env):
    p, dev, holder, fired = _setup(env, _record(mountType="door"))
    holder["rec"] = _record(mountType="door", isOpened=True, openStatusChangedAt=MOTION_AT)
    _update(p)
    assert dev.states["isOpened"] is True and dev.states["onOffState"] is True and dev.ui["onOffState"] == "Open"
    holder["rec"] = _record(mountType="door", isOpened=False)
    _update(p)
    assert dev.ui["onOffState"] == "Closed" and fired == ["sensorOpened", "sensorClosed"]


def test_battery_and_environment_readings_are_unchanged(env):
    p, dev, holder, fired = _setup(env)
    _update(p)
    assert (dev.states["batteryLevel"], dev.states["batteryLow"], dev.states["batteryStatus"]) == (87, False, "OK")
    assert (dev.states["temperature"], dev.states["humidity"], dev.states["lightLevel"]) == (20.8, 51.2, 120.0)
    assert dev.states["status"] == "online" and dev.states["mountType"] == "none" and dev.states["macAddress"] == "AA:BB:CC:00:11:22"


@pytest.mark.parametrize("value,kind", [(MOTION_AT, "ms"), (MOTION_AT // 1000, "seconds")])
def test_protect_timestamps_in_milliseconds_or_seconds_become_local_time(value, kind):
    assert plugin.Plugin._sensor_time(value) == datetime.fromtimestamp(MOTION_AT / 1000).strftime("%Y-%m-%d %H:%M:%S")


@pytest.mark.parametrize("junk", [None, "", "x", float("nan")])
def test_a_missing_or_unreadable_timestamp_falls_back_to_now(junk):
    out = plugin.Plugin._sensor_time(junk)
    assert len(out) == 19 and out[:2] == "20"


# ------------------------------------------------------------------ capture
def test_nothing_is_captured_unless_it_is_switched_on(env):
    p, dev, holder, fired = _setup(env)
    _update(p)
    p._on_protect_events_ws(1, {"type": "add", "item": {"type": "sensorAlarm", "id": "e1", "device": "s1"}})
    assert not any("[Sensor capture]" in m for m in p.logger.infos)


def test_the_first_record_shows_which_fields_are_present_and_their_values(env):
    p, dev, holder, fired = _setup(env, capture=True)
    _update(p)
    text = "\n".join(p.logger.infos)
    assert "[Sensor capture] Hall Sensor: first record - fields present:" in text and "'tamperingDetectedAt'" in text
    snap_line = next(m for m in p.logger.infos if m.endswith("}"))
    snap = json.loads(snap_line.split("Hall Sensor: ", 1)[1])
    assert snap["isMotionDetected"] is False and snap["battery"] == "87%" and snap["temperature"] == "20.84 (neutral)"


def test_only_changes_are_logged_afterwards_before_and_after(env):
    p, dev, holder, fired = _setup(env, capture=True)
    _update(p)
    n = len(p.logger.infos)
    _update(p)
    assert len(p.logger.infos) == n                                                    # unchanged: silent
    holder["rec"] = _record(isMotionDetected=True, motionDetectedAt=MOTION_AT)
    _update(p)
    line = p.logger.infos[-1]
    assert len(p.logger.infos) == n + 1
    assert "isMotionDetected: False -> True" in line and f"motionDetectedAt: None -> {MOTION_AT}" in line


def test_a_leak_clearing_would_be_visible_in_the_capture(env):
    p, dev, holder, fired = _setup(env, _record(mountType="leak", leakDetectedAt=MOTION_AT), capture=True)
    _update(p)
    holder["rec"] = _record(mountType="leak", leakDetectedAt=None)
    _update(p)
    assert f"leakDetectedAt: {MOTION_AT} -> None" in p.logger.infos[-1]


def test_nothing_identifying_is_captured(env):
    p, dev, holder, fired = _setup(env, capture=True)
    _update(p)
    holder["rec"] = _record(isOpened=True)
    _update(p)
    text = "\n".join(p.logger.infos)
    assert "AA:BB:CC:00:11:22" not in text and "Hall Sensor" in text                   # the device's own name, never the MAC


def test_sensor_event_messages_are_captured_and_other_events_are_not(env):
    p, dev, holder, fired = _setup(env, capture=True)
    p._on_protect_events_ws(1, {"type": "add", "item": {"type": "sensorAlarm", "id": "e1", "device": "s1", "start": MOTION_AT,
                                                         "metadata": {"alarmType": {"text": "glassBreak"}}}})
    p._on_protect_events_ws(1, {"type": "add", "item": {"type": "ring", "id": "e2", "device": "cam-x"}})
    events = [m for m in p.logger.infos if "[Sensor capture] event:" in m]
    assert len(events) == 1 and "sensorAlarm" in events[0] and "glassBreak" in events[0]


# ------------------------------------------------------------------ declared
def test_the_new_states_and_the_tick_box_are_declared_and_the_old_ones_kept():
    assert SENSOR_STATES["leakDetected"] == "Boolean" and SENSOR_STATES["tamperDetected"] == "Boolean"
    for old in ("isOpened", "motionDetected", "lastMotion", "temperature", "humidity", "lightLevel", "batteryLevel", "alarmActive"):
        assert old in SENSOR_STATES
    root = ET.parse(SERVER / "Devices.xml").getroot()
    ctrl = next(d for d in root.iter("Device") if d.get("id") == "unifiController")
    field = next(f for f in ctrl.iter("Field") if f.get("id") == "captureSensorData")
    assert (field.get("type"), field.get("defaultValue"), field.get("visibleBindingId")) == ("checkbox", "false", "enableProtect")
