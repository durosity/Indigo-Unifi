"""3.12.37: auto-start streams (opt-in), Protect detection tracking, the event-feed flag, UNAS power commands,
the configuration-error trigger and clearer action names.

The detection cases come from a contributor's review (issue #2): Protect can name a detection type in a LATER
update of an event instead of its first message, and events can overlap on one camera; before, a type that
arrived late never switched on, and the first "end" switched a state off while another event was still running.
"""

import http.client
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
CAM = "cam-1"
OTHER_CAM = "cam-2"


# ================================================================== the detection tracker
def _track(p, controller, event_id, active, types=(), cam=CAM, aggregate=None):
    return p._track_detection(controller, cam, event_id, active, list(types), aggregate=aggregate)


def test_a_type_named_only_in_a_later_update_still_starts_once(env):
    p, _ = env
    c = {}
    assert _track(p, c, "e1", True, [], aggregate="_audio") == (["_audio"], [])      # first message: no types yet
    assert _track(p, c, "e1", True, ["alrmSmoke"]) == (["alrmSmoke"], [])             # a later update names one
    assert _track(p, c, "e1", True, ["alrmSmoke"]) == ([], [])                        # and repeating it changes nothing
    assert _track(p, c, "e1", True, ["alrmSmoke", "alrmSpeak"]) == (["alrmSpeak"], [])


def test_an_end_clears_everything_the_event_started(env):
    p, _ = env
    c = {}
    _track(p, c, "e1", True, [], aggregate="_audio")
    _track(p, c, "e1", True, ["alrmSmoke"])
    started, cleared = _track(p, c, "e1", False, [])                                  # the end message names no types
    assert started == [] and sorted(cleared) == ["_audio", "alrmSmoke"]
    assert c["detection_events"] == {} and c["detections_live"] == {}


def test_when_two_events_overlap_the_type_stays_on_until_the_last_one_ends(env):
    p, _ = env
    c = {}
    _track(p, c, "A", True, ["person"])
    assert _track(p, c, "B", True, ["person"]) == (["person"], [])                    # a new event: its trigger fires, as it always did
    assert _track(p, c, "A", False, ["person"]) == ([], [])                           # A ends, B still running: stays on
    assert _track(p, c, "B", False, ["person"]) == ([], ["person"])                   # the last one ends: now off


def test_overlapping_events_of_different_types_end_independently(env):
    p, _ = env
    c = {}
    _track(p, c, "A", True, ["person"])
    _track(p, c, "B", True, ["vehicle"])
    assert _track(p, c, "A", False, ["person"]) == ([], ["person"])
    assert _track(p, c, "B", False, ["vehicle"]) == ([], ["vehicle"])


def test_cameras_are_tracked_separately(env):
    p, _ = env
    c = {}
    _track(p, c, "A", True, ["person"], cam=CAM)
    assert _track(p, c, "B", True, ["person"], cam=OTHER_CAM) == (["person"], [])
    assert _track(p, c, "A", False, ["person"], cam=CAM) == ([], ["person"])          # the other camera still has one


def test_an_end_for_an_event_never_seen_starting_still_clears_what_it_names(env):
    p, _ = env                                                                        # e.g. the plugin restarted mid-event
    assert _track(p, {}, "x", False, ["person"]) == ([], ["person"])
    assert _track(p, {}, "x", False, [], aggregate="_motion") == ([], ["_motion"])


def test_a_message_with_no_event_id_keeps_the_old_behaviour(env):
    p, _ = env
    assert _track(p, {}, None, True, ["person"]) == ([], [])
    assert _track(p, {}, None, False, ["person"], aggregate="_audio") == ([], ["person", "_audio"])


def test_unrecognised_or_odd_type_values_are_ignored_safely(env):
    p, _ = env
    assert _track(p, {}, "e", True, ["person", None, 5, "person"]) == (["person"], [])


def test_the_tracker_cannot_grow_without_limit(env):
    p, _ = env
    c = {}
    for i in range(520):
        _track(p, c, f"e{i}", True, ["person"])
    assert len(c["detection_events"]) < 520


# ================================================================== the events handler, end to end
def _handler_env(env):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(FakeDevice(30, "Front Camera", {}, "protectCamera"))
    dev.states = {}
    controller = {"cameras": {CAM: 30}}
    p.controllers = {1: controller}
    state, fired = {}, []
    p._apply_device_states = lambda d, states: state.update({s["key"]: s["value"] for s in states})
    p._fire_trigger = lambda trigger_id, d, predicate=None: fired.append(trigger_id)
    p._mirror_event_states_to_package_camera = lambda *a, **k: None
    return p, controller, state, fired


def _event(kind, event_id, end=None, types=None):
    item = {"type": kind, "id": event_id, "device": CAM, "start": 1798570000000, "end": end}
    if types is not None:
        item["smartDetectTypes"] = types
    return {"type": "add" if end is None else "update", "item": item}


def test_smoke_named_in_a_later_update_switches_the_state_on_and_fires_once(env):
    p, controller, state, fired = _handler_env(env)
    p._on_protect_events_ws(1, _event("smartAudioDetect", "a1", types=[]))
    assert state["audioDetected"] is True and "smokeAlarmDetected" not in state and fired == []
    p._on_protect_events_ws(1, _event("smartAudioDetect", "a1", types=["alrmSmoke"]))
    assert state["smokeAlarmDetected"] is True and fired == ["smokeAlarmDetected"]
    p._on_protect_events_ws(1, _event("smartAudioDetect", "a1", types=["alrmSmoke"]))
    assert fired == ["smokeAlarmDetected"]                                            # not fired again
    p._on_protect_events_ws(1, _event("smartAudioDetect", "a1", end=1798570009000, types=["alrmSmoke"]))
    assert state["smokeAlarmDetected"] is False and state["audioDetected"] is False


def test_a_person_named_in_a_later_update_is_detected_with_its_last_seen_time(env):
    p, controller, state, fired = _handler_env(env)
    p._on_protect_events_ws(1, _event("smartDetectZone", "z1", types=[]))
    assert "personDetected" not in state
    p._on_protect_events_ws(1, _event("smartDetectZone", "z1", types=["person"]))
    assert state["personDetected"] is True and len(state["lastPersonDetection"]) == 19 and fired == ["personDetected"]
    p._on_protect_events_ws(1, _event("smartDetectZone", "z1", end=1798570009000, types=["person"]))
    assert state["personDetected"] is False


def test_a_normal_single_frame_event_behaves_exactly_as_before(env):
    p, controller, state, fired = _handler_env(env)
    p._on_protect_events_ws(1, _event("smartDetectZone", "z1", types=["person", "vehicle", "package"]))
    assert (state["personDetected"], state["vehicleDetected"], state["packageDetected"]) == (True, True, True)
    assert sorted(fired) == ["packageDetected", "personDetected", "vehicleDetected"]
    p._on_protect_events_ws(1, _event("smartDetectZone", "z1", end=1798570009000, types=["person", "vehicle", "package"]))
    assert (state["personDetected"], state["vehicleDetected"], state["packageDetected"]) == (False, False, False)


def test_overlapping_person_detections_do_not_switch_off_early(env):
    p, controller, state, fired = _handler_env(env)
    p._on_protect_events_ws(1, _event("smartDetectZone", "z1", types=["person"]))
    p._on_protect_events_ws(1, _event("smartDetectZone", "z2", types=["person"]))
    assert fired == ["personDetected", "personDetected"]                              # each new event fires, as it always did
    p._on_protect_events_ws(1, _event("smartDetectZone", "z1", end=1798570009000, types=["person"]))
    assert state["personDetected"] is True                                            # z2 is still running
    p._on_protect_events_ws(1, _event("smartDetectZone", "z2", end=1798570019000, types=["person"]))
    assert state["personDetected"] is False


def test_overlapping_motion_stays_on_until_the_last_event_ends(env):
    p, controller, state, fired = _handler_env(env)
    p._on_protect_events_ws(1, _event("motion", "m1"))
    p._on_protect_events_ws(1, _event("motion", "m2"))
    assert fired == ["motionDetected", "motionDetected"] and state["motionDetected"] is True and state["onOffState"] is True
    p._on_protect_events_ws(1, _event("motion", "m1", end=1798570009000))
    assert state["motionDetected"] is True
    p._on_protect_events_ws(1, _event("motion", "m2", end=1798570019000))
    assert state["motionDetected"] is False and state["onOffState"] is False


def test_a_repeated_start_message_is_not_a_second_motion(env):
    p, controller, state, fired = _handler_env(env)
    for _ in range(3):
        p._on_protect_events_ws(1, _event("motion", "m1"))
    assert fired == ["motionDetected"]


def test_each_audio_type_has_its_state_and_trigger(env):
    for alrm, state_key in (("alrmSmoke", "smokeAlarmDetected"), ("alrmCmonx", "coAlarmDetected"), ("alrmSiren", "sirenDetected"),
                            ("alrmBabyCry", "babyCryDetected"), ("alrmSpeak", "speechDetected"), ("alrmBark", "barkDetected"),
                            ("alrmBurglar", "burglarAlarmDetected"), ("alrmCarHorn", "carHornDetected"), ("alrmGlassBreak", "glassBreakDetected")):
        p, controller, state, fired = _handler_env(env)
        p._on_protect_events_ws(1, _event("smartAudioDetect", "a-" + alrm, types=[alrm]))
        assert state[state_key] is True and fired == [state_key], alrm


# ================================================================== the event feed flag
def test_a_stale_event_feed_flag_is_corrected_even_though_protect_never_connected(env):
    p, fake = env
    dev = fake.devices.add(FakeDevice(30, "Front Camera", {}, "protectCamera"))
    dev.states = {"eventFeedLive": True, "motionDetected": True, "personDetected": True}
    p.controllers = {1: {"cameras": {CAM: 30}}}                                       # no protect_events_ws at all
    written = []
    p._apply_device_states = lambda d, states: written.append({s["key"]: s["value"] for s in states})
    p._mirror_to_package_camera = lambda *a, **k: None
    p._check_event_feed_health(1)
    assert written and written[0]["eventFeedLive"] is False
    assert written[0]["motionDetected"] is False and written[0]["personDetected"] is False


def test_the_poll_checks_the_feed_even_when_there_is_no_feed_object(env):
    p, fake = env
    calls = []
    p._maybe_retry_services = lambda *a, **k: None
    p._refresh_policy_devices = lambda *a, **k: None
    p._check_event_feed_health = lambda cid: calls.append(cid)
    p.controllers = {1: {"cameras": {CAM: 30}, "stats_interval_sec": 0, "sanity_interval_sec": 0, "last_stats_at": 0, "last_sanity_at": 0}}
    p._poll_controller(1, 1000.0)
    assert calls == [1]


def test_starting_up_without_protect_does_not_log_a_phantom_restored_message(env):
    p, fake = env
    dev = fake.devices.add(FakeDevice(30, "Front Camera", {}, "protectCamera"))
    dev.states = {"eventFeedLive": False}
    cdev = FakeDevice(1, "Controller", {}, "unifiController")
    controller = {"cameras": {CAM: 30}, "device": cdev}
    p.controllers = {1: controller}
    p._apply_device_states = lambda d, states: None
    p._mirror_to_package_camera = lambda *a, **k: None
    p.logger.infos, p.logger.warnings = [], []
    p._check_event_feed_health(1)                                                     # no feed yet
    controller["protect_events_ws"] = types.SimpleNamespace(connected=True)           # then it connects, as on any start
    p._check_event_feed_health(1)
    assert not any("restored" in m for m in p.logger.infos) and p.logger.warnings == []


def test_a_real_drop_still_logs_and_forgets_what_it_was_tracking(env):
    p, fake = env
    dev = fake.devices.add(FakeDevice(30, "Front Camera", {}, "protectCamera"))
    dev.states = {"eventFeedLive": True}
    ws = types.SimpleNamespace(connected=True)
    cdev = FakeDevice(1, "Controller", {}, "unifiController")
    controller = {"cameras": {CAM: 30}, "device": cdev, "protect_events_ws": ws,
                  "detection_events": {"e": {"types": {"person"}}}, "detections_live": {(CAM, "person"): {"e"}}}
    p.controllers = {1: controller}
    p._apply_device_states = lambda d, states: None
    p._mirror_to_package_camera = lambda *a, **k: None
    p.logger.infos, p.logger.warnings = [], []
    p._check_event_feed_health(1)
    ws.connected = False
    controller["event_feed_last_up"] = 0                                              # long gone, beyond the grace period
    p._check_event_feed_health(1)
    assert any("disconnected" in m for m in p.logger.warnings)
    assert "detection_events" not in controller and "detections_live" not in controller


# ================================================================== UNAS reboot and shutdown
class _Unas(plugin.UnifiDriveAPI):
    def __init__(self, outcome):
        self.outcome, self.sent = outcome, []

    def _request(self, method, path, data=None, timeout=None, expect_json=True):
        self.sent.append((method, path, expect_json))
        if isinstance(self.outcome, BaseException):
            raise self.outcome
        return self.outcome


@pytest.mark.parametrize("call,path", [("reboot", plugin.DRIVE_REBOOT_PATH), ("shutdown", plugin.DRIVE_POWEROFF_PATH)])
def test_an_accepted_command_is_reported_as_sent(call, path):
    api = _Unas((200, "ok"))
    assert getattr(api, call)() is True and api.sent == [("POST", path, False)]


@pytest.mark.parametrize("failure", [
    plugin.UnifiAPIError("Drive API network error: <urlopen error [Errno 61] Connection refused>"),
    plugin.UnifiAPIError("Drive API HTTP 500: internal error"),
    plugin.UnifiAPIError("Drive API network error: <urlopen error timed out>"),
    plugin.UnifiAuthError("Drive API auth failed (HTTP 401): bad key"),
])
@pytest.mark.parametrize("call", ["reboot", "shutdown"])
def test_a_command_that_did_not_get_through_is_an_error_not_a_success(call, failure):
    with pytest.raises((plugin.UnifiAPIError, plugin.UnifiAuthError)):
        getattr(_Unas(failure), call)()


@pytest.mark.parametrize("status", [400, 404, 500, 503])
def test_an_error_status_in_the_reply_is_an_error(status):
    with pytest.raises(plugin.UnifiAPIError, match=f"HTTP {status}"):
        _Unas((status, "nope")).reboot()
    with pytest.raises(plugin.UnifiAPIError, match=f"Shutdown failed: HTTP {status}"):
        _Unas((status, "nope")).shutdown()


@pytest.mark.parametrize("dropped", [http.client.RemoteDisconnected("closed"), ConnectionResetError(), BrokenPipeError(),
                                     TimeoutError(), http.client.BadStatusLine("")])
def test_a_connection_that_drops_after_the_command_is_what_a_restarting_unas_does(dropped):
    assert _Unas(dropped).reboot() == "no-reply" and _Unas(dropped).shutdown() == "no-reply"


def _unas_action_env(env, api):
    p, fake = env
    dev = FakeDevice(7, "UNAS", {}, "unifiDriveController")
    written = []
    p._get_drive_controller = lambda action: (1, {"drive_api": api}, dev)
    p._apply_device_states = lambda d, states: written.append(states[0]["value"])
    p.logger.infos, p.logger.errors = [], []
    return p, written


def test_the_reboot_action_reports_success_failure_and_a_dropped_connection_honestly(env):
    p, written = _unas_action_env(env, _Unas((200, "ok")))
    p.actionRebootUNAS(types.SimpleNamespace(deviceId=7))
    assert p.logger.infos == ["UNAS: Reboot command sent"] and written == ["Rebooting…"]
    p, written = _unas_action_env(env, _Unas(TimeoutError()))
    p.actionRebootUNAS(types.SimpleNamespace(deviceId=7))
    assert "closed the connection without replying" in p.logger.infos[0] and written == ["Rebooting…"]
    p, written = _unas_action_env(env, _Unas(plugin.UnifiAPIError("Drive API network error: Connection refused")))
    p.actionRebootUNAS(types.SimpleNamespace(deviceId=7))
    assert p.logger.infos == [] and written == [] and any("Connection refused" in m for m in p.logger.errors)


def test_the_shutdown_action_does_not_claim_success_on_an_http_error(env):
    p, written = _unas_action_env(env, _Unas((500, "boom")))
    p.actionShutdownUNAS(types.SimpleNamespace(deviceId=7))
    assert p.logger.infos == [] and written == [] and any("Shutdown failed: HTTP 500" in m for m in p.logger.errors)


# ================================================================== automatically start streams
class _StreamCam(FakeDevice):
    def __init__(self, dev_id, name):
        super().__init__(dev_id, name, type_id="protectCamera")
        self.states = {k: "" for k in ("rtspUrlHigh", "rtspUrlMedium", "rtspUrlLow", "rtspUrlPackage")}

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]


class _StreamApi:
    def __init__(self, existing, create=None):
        self.existing, self.create, self.created = existing, create, []

    def get_rtsps_streams(self, cam_id):
        return dict(self.existing.get(cam_id, {}))

    def create_rtsps_streams(self, cam_id, qualities):
        self.created.append((cam_id, list(qualities)))
        if isinstance(self.create, Exception):
            raise self.create
        return {q: f"rtsps://nvr/{cam_id}-{q}" for q in qualities}


@pytest.fixture
def no_sleep(monkeypatch):
    monkeypatch.setattr(plugin.time, "sleep", lambda s: None)


def _auto(env, existing, setting="true", create=None, done=None):
    p, fake = env
    p._debug, p.stop_polling = False, False
    cams = {"camA": fake.devices.add(_StreamCam(1, "Front Doorbell")), "camB": fake.devices.add(_StreamCam(2, "Garage Camera"))}
    cdev = FakeDevice(9, "Controller", {} if setting is None else {"autoStartStreams": setting}, "unifiController")
    api = _StreamApi(existing, create)
    p.controllers = {9: {"protect_api": api, "device": cdev, "cameras": {"camA": 1, "camB": 2}, "package_cameras": {}}}
    p.pluginPrefs = {"autoStreamsDone": list(done)} if done else {}
    p._mirror_to_package_camera = lambda *a, **k: None
    p.logger.errors, p.logger.warnings, p.logger.infos = [], [], []
    p.logger.debugs = []
    p.logger.debug = lambda m: p.logger.debugs.append(m)
    return p, api, cams


def test_a_camera_with_no_stream_gets_high_medium_and_low_started_once(env, no_sleep):
    p, api, cams = _auto(env, {"camB": {"high": "rtsps://nvr/b-high"}})
    p._rtsp_sync_pass(9)
    assert api.created == [("camA", ["high", "medium", "low"])]
    assert cams["camA"].states["rtspUrlHigh"] == "rtsps://nvr/camA-high" and cams["camA"].states["rtspUrlLow"] == "rtsps://nvr/camA-low"
    assert cams["camA"].states["rtspUrlPackage"] == ""
    assert any("started RTSP streams automatically (high, medium, low)" in m for m in p.logger.infos)
    assert sorted(p.pluginPrefs["autoStreamsDone"]) == ["camA", "camB"]


def test_a_camera_that_already_has_any_stream_is_left_alone(env, no_sleep):
    p, api, cams = _auto(env, {"camA": {"low": "rtsps://nvr/a-low"}, "camB": {"package": "rtsps://nvr/b-pkg"}})
    p._rtsp_sync_pass(9)
    assert api.created == []
    assert cams["camA"].states["rtspUrlLow"] == "rtsps://nvr/a-low" and cams["camA"].states["rtspUrlHigh"] == ""


def test_it_does_nothing_unless_it_is_switched_on(env, no_sleep):
    for setting in ("false", False, None, ""):
        p, api, cams = _auto(env, {}, setting=setting)
        p._rtsp_sync_pass(9)
        assert api.created == [] and "autoStreamsDone" not in p.pluginPrefs, setting


def test_a_stream_you_switched_off_later_is_never_switched_back_on(env, no_sleep):
    p, api, cams = _auto(env, {"camA": {"high": "rtsps://nvr/a-high"}, "camB": {"high": "rtsps://nvr/b-high"}})
    p._rtsp_sync_pass(9)                                                              # both seen with streams, remembered
    api.existing = {}                                                                 # now every stream has been switched off
    p._rtsp_sync_pass(9)
    assert api.created == []


def test_a_camera_is_only_ever_started_once_even_after_a_restart(env, no_sleep):
    p, api, cams = _auto(env, {}, done=["camA"])
    p._rtsp_sync_pass(9)
    assert api.created == [("camB", ["high", "medium", "low"])]


def test_a_failed_start_is_reported_remembered_for_the_next_time_and_retried_later_not_every_pass(env, no_sleep):
    p, api, cams = _auto(env, {"camB": {"high": "x"}}, create=plugin.UnifiAPIError("Protect API HTTP 500: boom"))
    p._rtsp_sync_pass(9)
    assert len(api.created) == 1 and any("could not start RTSP streams automatically" in m for m in p.logger.warnings)
    assert "camA" not in p.pluginPrefs.get("autoStreamsDone", [])
    p._rtsp_sync_pass(9)
    assert len(api.created) == 1                                                      # not hammered again at once
    p.controllers[9]["rtsp_auto_failed"]["camA"] = 0                                  # an hour on
    api.create = None
    p._rtsp_sync_pass(9)
    assert len(api.created) == 2 and "camA" in p.pluginPrefs["autoStreamsDone"]


def test_rate_limiting_is_quiet_and_retried_sooner(env, no_sleep):
    p, api, cams = _auto(env, {"camB": {"high": "x"}}, create=plugin.UnifiAPIError("Protect API HTTP 429: Too many requests"))
    p._rtsp_sync_pass(9)
    assert p.logger.warnings == [] and any("rate-limiting" in m for m in p.logger.debugs)
    wait = p.controllers[9]["rtsp_auto_failed"]["camA"] - plugin.time.time()
    assert 0 < wait <= plugin.RTSP_AUTO_RATE_LIMIT_SEC < plugin.RTSP_AUTO_RETRY_SEC


def test_an_unreadable_camera_is_never_started(env, no_sleep):
    p, api, cams = _auto(env, {})
    api.get_rtsps_streams = lambda cam: (_ for _ in ()).throw(plugin.UnifiAPIError("HTTP 500"))
    p._rtsp_sync_pass(9)
    assert api.created == []


def test_the_setting_is_a_controller_tick_box_that_defaults_to_off():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    ctrl = next(d for d in root.iter("Device") if d.get("id") == "unifiController")
    field = next(f for f in ctrl.iter("Field") if f.get("id") == "autoStartStreams")
    assert (field.get("type"), field.get("defaultValue"), field.get("visibleBindingId")) == ("checkbox", "false", "enableProtect")
    unas = next(d for d in root.iter("Device") if d.get("id") == "unifiDriveController")
    assert not any(f.get("id") == "autoStartStreams" for f in unas.iter("Field"))


# ================================================================== the configuration-error trigger
KNOWN_AP = "e0:63:da:5a:c5:51"
COMMIT_ERROR = {"key": "EVT_DM_CommitError", "msg": f"{KNOWN_AP} There is a problem with applying the recent configuration. "
                                                      "Please revert your last changes or contact support.", "time": 1798570000000}


def _commit_env(env, known=KNOWN_AP):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(FakeDevice(40, "Hallway AP", {}, "networkDevice"))
    cdev = fake.devices.add(FakeDevice(1, "Controller", {}, "unifiController"))
    p.controllers = {1: {"network_devices": {known: 40}, "clients": {}, "device": cdev}}
    written, fired = [], []
    p._apply_device_states = lambda d, states: written.append((d.id, {s["key"]: s["value"] for s in states}))
    p._fire_trigger = lambda trigger_id, d, predicate=None: fired.append((trigger_id, d.id))
    return p, written, fired


def test_a_commit_error_reaches_the_device_it_names_and_fires_the_trigger(env):
    p, written, fired = _commit_env(env)
    p._parse_network_event(1, dict(COMMIT_ERROR))
    assert fired == [("deviceConfigError", 40)]
    assert written[0][0] == 40 and written[0][1]["lastEventKey"] == "EVT_DM_CommitError" and "applying the recent configuration" in written[0][1]["lastEventMessage"]


def test_a_commit_error_for_a_device_we_do_not_have_goes_to_the_controller_without_a_device_trigger(env):
    p, written, fired = _commit_env(env, known="aa:bb:cc:dd:ee:ff")
    p._parse_network_event(1, dict(COMMIT_ERROR))
    assert fired == [] and written[0][0] == 1                                          # the controller device's last-event states


def test_the_mac_in_the_message_is_only_used_for_device_manager_events(env):
    p, written, fired = _commit_env(env)
    p._parse_network_event(1, {"key": "EVT_AD_Login", "msg": f"{KNOWN_AP} logged in"})
    assert all(f[1] != 40 for f in fired) and all(w[0] != 40 for w in written) and written[0][0] == 1


def test_the_commit_error_event_is_known_and_declared():
    assert "EVT_DM_CommitError" in plugin._KNOWN_EVENT_KEYS and plugin.NETWORK_DEVICE_EVENT_TRIGGERS["EVT_DM_CommitError"] == "deviceConfigError"
    ev = next(e for e in ET.parse(SERVER / "Events.xml").getroot().iter("Event") if e.get("id") == "deviceConfigError")
    assert ev.find("Name").text == "Network Device: Configuration Error"
    assert ev.find(".//List").get("method") == "getNetworkDeviceList" and hasattr(plugin.Plugin, "getNetworkDeviceList")


# ================================================================== the clearer action names
def test_the_two_confusable_discover_actions_have_clear_and_distinct_names_and_unchanged_ids():
    actions = {a.get("id"): a.find("Name").text for a in ET.parse(SERVER / "Actions.xml").getroot().iter("Action")}
    assert actions["menuDiscoverWLANs"] == "Discover Wi-Fi Networks (SSIDs)"
    assert actions["menuDiscoverVlanNetworks"] == "Discover Networks / VLANs (wired and VPN)"
    assert actions["menuDiscoverNetworkDevices"] == "Discover Network Devices"
    names = list(actions.values())
    assert len(names) == len(set(names))
