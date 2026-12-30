"""Speed-test results from the controller's own messages, the "Gateway: Speed Test Completed" trigger, and "Run Speed Test".

Built from what a real controller sent (captured with "Capture controller messages"): while a test runs it sends `speed-test:update` with
status_summary 1 and zero results; when finished, status_summary 2 with rundate (epoch seconds), xput_download and xput_upload in Mbps and
latency in ms - and it then re-sends that last result about every 30 seconds. Not a guess: the capture of a 1466 / 2000 Mbps, 13 ms test.
"""

import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice
from test_vpn_network_control import _NetApi

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
GW_MAC = "e0:63:da:5a:c5:51"
RUNDATE = 1798660437
SPEED_STATES = ("speedTestDownloadMbps", "speedTestUploadMbps", "speedTestPingMs", "speedTestLastRun", "speedTestStatus")


def _msg(summary, **extra):
    rec = {"latency": 13, "rundate": 0, "runtime": 0, "server": {"cc": "GB", "city": "(location hidden)", "provider": "Exascale"},
           "source_interface": "if!ppp0", "status_download": 1, "status_ping": 2, "status_summary": summary, "status_upload": 0,
           "xput_download": 0.0, "xput_upload": 0.0, "timestamp": 1798660418834, "interface_name": "ppp0"}
    if summary == 2:
        rec.update(rundate=RUNDATE, runtime=21, status_download=2, status_upload=2, xput_download=1466.0, xput_upload=2000.0)
    rec.update(extra)
    return {"meta": {"rc": "ok", "message": "speed-test:update", "mac": GW_MAC}, "data": [rec]}


RUNNING, DONE = _msg(1), _msg(2)


class _Gateway(FakeDevice):
    def __init__(self):
        super().__init__(5, "• Network - UDMP", {"deviceMac": GW_MAC}, "networkDevice")
        self.states = {k: "" if k in ("speedTestLastRun", "speedTestStatus") else 0 for k in SPEED_STATES}
        self.states["speedTestStatus"] = "Idle"

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.states[s["key"]] = s["value"]


def _env(env):
    p, fake = env
    p._debug = False
    gw = fake.devices.add(_Gateway())
    p.controllers = {1: {"network_devices": {GW_MAC: 5}, "device": FakeDevice(1, "Controller", {}, "unifiController")}}
    fired = []
    p._fire_trigger = lambda trigger_id, d, predicate=None: fired.append(trigger_id)
    p.logger.infos, p.logger.warnings, p.logger.errors, p.logger.debugs = [], [], [], []
    p.logger.debug = lambda m: p.logger.debugs.append(m)
    return p, p.controllers[1], gw, fired


def _send(p, message):
    p._on_network_ws(1, message)


# ================================================================== results from the messages
def test_a_finished_test_sets_the_states_in_mbps_ms_and_local_time(env):
    p, c, gw, fired = _env(env)
    _send(p, DONE)
    assert (gw.states["speedTestDownloadMbps"], gw.states["speedTestUploadMbps"], gw.states["speedTestPingMs"]) == (1466.0, 2000.0, 13)
    assert gw.states["speedTestLastRun"] == plugin.Plugin._sensor_time(RUNDATE) and len(gw.states["speedTestLastRun"]) == 19
    assert gw.states["speedTestStatus"] == "Idle"


def test_a_running_test_says_running_and_does_not_wipe_the_last_result(env):
    p, c, gw, fired = _env(env)
    _send(p, DONE)
    _send(p, RUNNING)                                                                      # the new test's early messages carry zeros
    assert gw.states["speedTestStatus"] == "Running"
    assert (gw.states["speedTestDownloadMbps"], gw.states["speedTestUploadMbps"], gw.states["speedTestPingMs"]) == (1466.0, 2000.0, 13)
    _send(p, _msg(2, rundate=RUNDATE + 600, xput_download=900.5, xput_upload=1800.0, latency=15))
    assert gw.states["speedTestStatus"] == "Idle" and gw.states["speedTestDownloadMbps"] == 900.5 and gw.states["speedTestPingMs"] == 15


# ================================================================== the trigger
def test_the_old_result_seen_at_startup_and_its_repeats_never_fire_the_trigger(env):
    p, c, gw, fired = _env(env)
    for _ in range(6):                                                                     # the controller re-sends it about every 30 seconds
        _send(p, DONE)
    assert fired == []


def test_a_new_result_fires_the_trigger_exactly_once(env):
    p, c, gw, fired = _env(env)
    _send(p, DONE)
    _send(p, RUNNING)
    _send(p, RUNNING)
    assert fired == []                                                                     # nothing until it finishes
    new = _msg(2, rundate=RUNDATE + 900, xput_download=1200.0)
    _send(p, new)
    _send(p, new)                                                                          # and its re-sends
    assert fired == ["gatewaySpeedTestCompleted"]


def test_two_successive_new_results_fire_twice(env):
    p, c, gw, fired = _env(env)
    _send(p, DONE)
    _send(p, _msg(2, rundate=RUNDATE + 100))
    _send(p, _msg(2, rundate=RUNDATE + 200))
    assert fired == ["gatewaySpeedTestCompleted"] * 2


def test_messages_for_an_unknown_gateway_or_in_odd_shapes_are_ignored_safely(env):
    p, c, gw, fired = _env(env)
    other = _msg(2)
    other["meta"]["mac"] = "aa:bb:cc:dd:ee:ff"
    for junk in (other, {"meta": {"message": "speed-test:update"}}, {"meta": {"message": "speed-test:update", "mac": GW_MAC}, "data": []},
                 {"meta": {"message": "speed-test:update", "mac": GW_MAC}, "data": "x"}, {"meta": {"message": "speed-test:update", "mac": GW_MAC}, "data": [None]},
                 _msg(0), _msg(2, rundate=0), _msg(3)):
        _send(p, junk)
    assert fired == [] and gw.states["speedTestDownloadMbps"] == 0 and p.logger.errors == []


def test_these_messages_are_used_so_they_are_not_captured_as_unknown(env):
    p, c, gw, fired = _env(env)
    c["device"] = FakeDevice(1, "Controller", {"captureControllerMessages": "true"}, "unifiController")
    _send(p, DONE)
    _send(p, RUNNING)
    assert [m for m in p.logger.infos if "[Message capture]" in m] == []


# ================================================================== Run Speed Test
class _Api(plugin.UnifiNetworkAPI):
    """Records speed-test requests; `fail` is a list of outcomes, one per request (an Exception is raised, anything else succeeds)."""
    def __init__(self, record=None, fail=()):
        self.site, self.record, self.fail, self.requests = "default", record if record is not None else {"type": "udm", "uplink": {"name": "ppp0"}}, list(fail), []

    def get_device(self, mac):
        return self.record

    def run_speed_test(self, interface_name=None):
        self.requests.append(interface_name)
        outcome = self.fail.pop(0) if self.fail else None
        if isinstance(outcome, Exception):
            raise outcome
        return {}


def _action_env(env, api=None):
    p, c, gw, fired = _env(env)
    api = api or _Api()
    c["network_api"] = api
    p._get_controller_for_dev = lambda d: (1, c)
    timers = []

    class _Timer:
        def __init__(self, delay, fn, args=()):
            self.delay, self.fn, self.args, self.daemon = delay, fn, args, False
            timers.append(self)

        def start(self):
            pass

    plugin.threading.Timer = _Timer
    return p, c, gw, api, timers


@pytest.fixture(autouse=True)
def _restore_timer():
    saved = plugin.threading.Timer
    yield
    plugin.threading.Timer = saved


def _run(p):
    p.actionRunSpeedTest(types.SimpleNamespace(deviceId=5))


def test_it_asks_the_gateway_for_a_speed_test_and_sets_a_watch(env):
    p, c, gw, api, timers = _action_env(env)
    _run(p)
    assert api.requests == [None] and p.logger.errors == []
    assert "speed test requested" in p.logger.infos[0] and len(timers) == 1 and timers[0].delay == plugin.SPEEDTEST_WATCH_SEC


def test_the_request_goes_to_the_gateways_command_interface():
    net = _NetApi([])
    plugin.UnifiNetworkAPI.run_speed_test(net)
    plugin.UnifiNetworkAPI.run_speed_test(net, "ppp0")
    assert net.puts == [("POST", "/proxy/network/api/s/default/cmd/devmgr", {"cmd": "speedtest"}),
                        ("POST", "/proxy/network/api/s/default/cmd/devmgr", {"cmd": "speedtest", "interface_name": "ppp0"})]


def test_if_the_plain_request_is_refused_it_tries_again_for_the_active_connection(env):
    p, c, gw, api, timers = _action_env(env, _Api(fail=[plugin.UnifiAPIError("HTTP 400: bad request")]))
    _run(p)
    assert api.requests == [None, "ppp0"] and p.logger.errors == [] and "speed test requested" in p.logger.infos[0]


def test_if_both_requests_are_refused_it_says_so_and_starts_no_watch(env):
    p, c, gw, api, timers = _action_env(env, _Api(fail=[plugin.UnifiAPIError("HTTP 400: a"), plugin.UnifiAPIError("HTTP 400: b")]))
    _run(p)
    assert api.requests == [None, "ppp0"] and timers == [] and p.logger.infos == []
    assert any("could not start a speed test" in m and "HTTP 400: b" in m for m in p.logger.errors)


def test_read_only_mode_stops_it_with_a_warning_not_an_error(env):
    p, c, gw, api, timers = _action_env(env, _Api(fail=[plugin.UnifiReadOnlyError("Read-only mode is on")]))
    _run(p)
    assert api.requests == [None] and timers == [] and p.logger.errors == [] and any("speed test not started" in m for m in p.logger.warnings)


def test_it_only_runs_on_a_gateway(env):
    for kind in ("usw", "uap", ""):
        p, c, gw, api, timers = _action_env(env, _Api(record={"type": kind}))
        _run(p)
        assert api.requests == [] and any("choose your gateway device" in m for m in p.logger.errors), kind


def test_not_connected_or_a_failing_lookup_is_reported(env):
    p, c, gw, api, timers = _action_env(env)
    c.pop("network_api")
    _run(p)
    assert any("Network is not connected" in m for m in p.logger.errors)
    p, c, gw, api, timers = _action_env(env)
    api.get_device = lambda mac: (_ for _ in ()).throw(RuntimeError("boom"))
    _run(p)
    assert any("could not start a speed test: boom" in m for m in p.logger.errors)


# ================================================================== the watch
def test_the_watch_stays_quiet_when_the_controller_reports_a_running_test_or_a_new_result(env):
    p, c, gw, api, timers = _action_env(env)
    c["speedtest_rundate"] = {GW_MAC: RUNDATE}
    _run(p)
    baseline, started = timers[0].args[3], timers[0].args[4]
    assert baseline == RUNDATE
    p._speedtest_watch(1, GW_MAC, "gw", baseline, started + 1)                             # nothing happened ...
    assert len(p.logger.warnings) == 1
    p.logger.warnings.clear()
    c["speedtest_running_at"] = {GW_MAC: started + 3}                                      # ... a test ran
    p._speedtest_watch(1, GW_MAC, "gw", baseline, started)
    c["speedtest_running_at"] = {}
    c["speedtest_rundate"] = {GW_MAC: RUNDATE + 60}                                        # ... or a new result arrived
    p._speedtest_watch(1, GW_MAC, "gw", baseline, started)
    assert p.logger.warnings == []


def test_the_watch_warns_plainly_when_nothing_happened(env):
    p, c, gw, api, timers = _action_env(env)
    _run(p)
    fn, args = timers[0].fn, timers[0].args
    fn(*args)
    assert any("no speed test seems to have started" in m and "Try one from the UniFi app" in m for m in p.logger.warnings)


def test_a_test_started_from_the_action_that_really_runs_is_seen_end_to_end(env):
    p, c, gw, api, timers = _action_env(env)
    _send(p, DONE)                                                                         # the old result, re-sent
    _run(p)
    _send(p, RUNNING)                                                                      # the controller reports it running ...
    _send(p, _msg(2, rundate=RUNDATE + 120, xput_download=1500.0))                         # ... and then the new result
    timers[0].fn(*timers[0].args)
    assert p.logger.warnings == [] and gw.states["speedTestDownloadMbps"] == 1500.0 and c["speedtest_rundate"][GW_MAC] == RUNDATE + 120


# ================================================================== declared
def test_the_trigger_and_action_are_declared():
    ev = next(e for e in ET.parse(SERVER / "Events.xml").getroot().iter("Event") if e.get("id") == "gatewaySpeedTestCompleted")
    assert ev.find("Name").text == "Gateway: Speed Test Completed" and ev.find(".//List").get("method") == "getNetworkDeviceList"
    actions = {a.get("id"): a for a in ET.parse(SERVER / "Actions.xml").getroot().iter("Action")}
    a = actions["runSpeedTest"]
    assert a.get("deviceFilter") == "self.networkDevice" and a.find("Name").text == "Run Speed Test (gateway)"
    assert a.find("CallbackMethod").text == "actionRunSpeedTest" and hasattr(plugin.Plugin, "actionRunSpeedTest")
    assert len({x.find("Name").text for x in actions.values()}) == len(actions)
    assert "speed-test:update" in plugin.NETWORK_WS_HANDLED
