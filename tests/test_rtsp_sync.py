"""Tests for the read-only RTSP URL sync.

Before it, the rtspUrl* states were written only by the Enable RTSP Streaming action, so
anything that reset them (Indigo's state lists wiped by a bad install) left them blank for
good although the streams were still enabled in Protect.

The sync is paced and runs on its own thread, because Protect rate-limits its integration API
(HTTP 429): a burst of ten reads got only four through.
"""

import threading

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

RTSP_KEYS = ("rtspUrlHigh", "rtspUrlMedium", "rtspUrlLow", "rtspUrlPackage")
TOO_MANY = plugin.UnifiAPIError('Protect API HTTP 429: {"error":"Too many requests"}')


class _Cam(FakeDevice):
    """A camera device that defines the rtsp states and records state writes."""
    def __init__(self, dev_id, name, initial=None):
        super().__init__(dev_id, name, type_id="protectCamera")
        self.states = {k: "" for k in RTSP_KEYS}
        self.states.update(initial or {})
        self.writes = []

    def updateStatesOnServer(self, changed):
        for s in changed:
            self.writes.append((s["key"], s["value"]))
            self.states[s["key"]] = s["value"]


class _Api:
    """Protect API stub. `script` maps camera id -> list of outcomes, one consumed per read:
    a dict is the streams reply, an Exception is raised. After the list runs out the last
    outcome repeats. Creating or deleting a stream (anything that changes Protect) fails
    the test."""
    def __init__(self, script):
        self.script, self.reads = {k: list(v) for k, v in script.items()}, []

    def get_rtsps_streams(self, cam_id):
        self.reads.append(cam_id)
        seq = self.script.get(cam_id, [{}])
        out = seq.pop(0) if len(seq) > 1 else seq[0]
        if isinstance(out, Exception):
            raise out
        return out

    def create_rtsps_streams(self, *a, **k):
        raise AssertionError("the sync must never create streams")

    def delete_rtsps_streams(self, *a, **k):
        raise AssertionError("the sync must never delete streams")


@pytest.fixture
def sleeps(monkeypatch):
    """Record sleeps instead of waiting for them."""
    rec = []
    monkeypatch.setattr(plugin.time, "sleep", lambda s: rec.append(s))
    return rec


def _setup(env, script, initial=None):
    p, fake = env
    p._debug, p.stop_polling = False, False
    cams = {"camA": fake.devices.add(_Cam(1, "Front Doorbell", (initial or {}).get("camA"))),
            "camB": fake.devices.add(_Cam(2, "Garage Camera", (initial or {}).get("camB")))}
    api = _Api(script)
    p.controllers = {9: {"protect_api": api, "cameras": {"camA": 1, "camB": 2}, "package_cameras": {}}}
    p.logger.errors, p.logger.warnings, p.logger.infos = [], [], []
    mirrored = []
    p._mirror_to_package_camera = lambda cid, cam_id, states: mirrored.append((cam_id, states[0]["value"]))
    return p, api, cams, mirrored


# ------------------------------------------------------------------ what a pass does
def test_existing_streams_are_copied_into_the_url_states(env, sleeps):
    p, api, cams, mirrored = _setup(env, {
        "camA": [{"high": "rtsps://h/a-high", "medium": "rtsps://h/a-med", "low": None, "package": "rtsps://h/a-pkg"}],
        "camB": [{"high": "rtsps://h/b-high"}],
    })
    p._rtsp_sync_pass(9)
    assert cams["camA"].states == {"rtspUrlHigh": "rtsps://h/a-high", "rtspUrlMedium": "rtsps://h/a-med",
                                   "rtspUrlLow": "", "rtspUrlPackage": "rtsps://h/a-pkg"}
    assert cams["camB"].states["rtspUrlHigh"] == "rtsps://h/b-high" and cams["camB"].states["rtspUrlMedium"] == ""
    assert ("camA", "rtsps://h/a-pkg") in mirrored            # the package camera device is kept in step


def test_a_camera_with_no_streams_ends_up_blank(env, sleeps):
    p, api, cams, _ = _setup(env, {}, initial={"camA": {"rtspUrlHigh": "rtsps://stale"}})
    p._rtsp_sync_pass(9)
    assert cams["camA"].states["rtspUrlHigh"] == ""           # Protect says there's no stream, so neither do we


def test_a_failed_read_leaves_that_cameras_urls_alone_and_carries_on(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [plugin.UnifiAPIError("Protect API HTTP 500: boom")],
                                   "camB": [{"high": "rtsps://h/b-high"}]},
                             initial={"camA": {"rtspUrlHigh": "rtsps://keep-me"}})
    p._rtsp_sync_pass(9)                                      # must not raise
    assert cams["camA"].states["rtspUrlHigh"] == "rtsps://keep-me"
    assert cams["camB"].states["rtspUrlHigh"] == "rtsps://h/b-high"
    assert api.reads == ["camA", "camB"]
    assert sum(sleeps) < plugin.RTSP_SYNC_RETRY_SEC           # an ordinary error doesn't trigger the 429 wait


def test_a_second_pass_with_nothing_new_writes_nothing(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "rtsps://h/a-high"}]})
    p._rtsp_sync_pass(9)
    before = [len(c.writes) for c in cams.values()]
    p._rtsp_sync_pass(9)
    assert [len(c.writes) for c in cams.values()] == before


def test_without_protect_it_does_nothing(env, sleeps):
    p, fake = env
    p._debug, p.stop_polling = False, False
    p.controllers = {9: {"cameras": {"camA": 1}}}             # no protect_api
    p._sync_rtsp_urls(9)
    p._rtsp_sync_pass(9)
    p._sync_rtsp_urls(404)                                     # unknown controller


def test_the_user_is_told_once_what_was_found(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "rtsps://h/a"}]})
    p._rtsp_sync_pass(9)
    p._rtsp_sync_pass(9)
    assert len(p.logger.infos) == 1 and "1 of 2" in p.logger.infos[0]


def test_it_says_so_when_protect_genuinely_has_no_streams(env, sleeps):
    p, api, cams, _ = _setup(env, {})
    p._rtsp_sync_pass(9)
    assert len(p.logger.infos) == 1 and "No RTSP streams are enabled" in p.logger.infos[0]


# ------------------------------------------------------------------ pacing and the 429 back-off
def test_reads_are_paced_one_camera_apart(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "a"}], "camB": [{"high": "b"}]})
    p._rtsp_sync_pass(9)
    assert sleeps == [plugin.RTSP_SYNC_SPACING_SEC, plugin.RTSP_SYNC_SPACING_SEC]


def test_a_429_stops_the_pass_waits_then_resumes_with_only_the_unread_cameras(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "rtsps://h/a"}],
                                   "camB": [TOO_MANY, {"high": "rtsps://h/b"}]})
    p._rtsp_sync_pass(9)
    assert api.reads == ["camA", "camB", "camB"]              # camA is NOT read again
    assert sum(sleeps) >= plugin.RTSP_SYNC_RETRY_SEC          # it really did wait before retrying
    assert cams["camA"].states["rtspUrlHigh"] == "rtsps://h/a"
    assert cams["camB"].states["rtspUrlHigh"] == "rtsps://h/b"
    assert p.logger.infos and "2 of 2" in p.logger.infos[0] and "could not be read" not in p.logger.infos[0]


def test_it_gives_up_after_the_retry_limit_and_leaves_unread_cameras_alone(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "rtsps://h/a"}], "camB": [TOO_MANY]},
                             initial={"camB": {"rtspUrlHigh": "rtsps://keep-me"}})
    p._rtsp_sync_pass(9)                                      # must terminate, must not raise
    assert api.reads.count("camB") == plugin.RTSP_SYNC_MAX_RETRIES + 1
    assert cams["camB"].states["rtspUrlHigh"] == "rtsps://keep-me"
    assert "1 more could not be read yet" in p.logger.infos[0]


def test_a_pass_that_left_cameras_unread_reports_again_next_time(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "rtsps://h/a"}], "camB": [TOO_MANY]})
    p._rtsp_sync_pass(9)
    api.script["camB"] = [{"high": "rtsps://h/b"}]
    p._rtsp_sync_pass(9)
    assert len(p.logger.infos) == 2 and "could not be read" not in p.logger.infos[1]


def test_shutdown_cuts_the_wait_short(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [TOO_MANY]})
    p.stop_polling = True
    p._rtsp_sleep(60)
    assert sleeps == []


def test_a_shutdown_during_a_pass_stops_it_quietly(env, sleeps):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "a"}], "camB": [{"high": "b"}]})
    p.stop_polling = True
    p._rtsp_sync_pass(9)
    assert api.reads == []


# ------------------------------------------------------------------ it runs off the polling thread
class _FakeThread:
    created = []

    def __init__(self, target=None, args=(), daemon=None, name=None):
        self.target, self.args, self.name, self.started = target, args, name, False
        _FakeThread.created.append(self)

    def start(self):
        self.started = True


@pytest.fixture
def parked_threads(monkeypatch):
    """Threads that are created and started but never run - so a test can look at them."""
    _FakeThread.created = []
    monkeypatch.setattr(plugin.threading, "Thread", _FakeThread)
    return _FakeThread


@pytest.fixture
def inline_threads(monkeypatch):
    """Threads that run their target immediately, on start()."""
    class _Inline(_FakeThread):
        def start(self):
            self.started = True
            self.target(*self.args)
    monkeypatch.setattr(plugin.threading, "Thread", _Inline)


def test_starting_a_sync_does_not_touch_protect_on_the_calling_thread(env, sleeps, parked_threads):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "a"}]})
    p._sync_rtsp_urls(9)
    assert api.reads == []                                    # nothing read here - the pass is on its own thread
    (t,) = parked_threads.created
    assert t.started and t.name == "unifi-rtsp-sync" and t.args == (9,)


def test_only_one_pass_runs_at_a_time(env, sleeps, parked_threads):
    p, api, cams, _ = _setup(env, {})
    p._sync_rtsp_urls(9)
    p._sync_rtsp_urls(9)
    p._sync_rtsp_urls(9)
    assert len(parked_threads.created) == 1


def test_the_running_flag_clears_when_the_pass_finishes_or_fails(env, sleeps, inline_threads):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "a"}]})
    p._sync_rtsp_urls(9)
    assert p.controllers[9]["rtsp_sync_running"] is False and cams["camA"].states["rtspUrlHigh"] == "a"

    def boom(cid):
        raise RuntimeError("anything")
    p._rtsp_sync_pass = boom
    p._sync_rtsp_urls(9)                                      # the error is swallowed, the flag still clears
    assert p.controllers[9]["rtsp_sync_running"] is False


def test_a_thread_that_cannot_be_created_does_not_leave_the_flag_set(env, sleeps, monkeypatch):
    p, api, cams, _ = _setup(env, {})

    def no_thread(*a, **k):
        raise RuntimeError("can't start new thread")
    monkeypatch.setattr(plugin.threading, "Thread", no_thread)
    with pytest.raises(RuntimeError):
        p._sync_rtsp_urls(9)
    assert p.controllers[9]["rtsp_sync_running"] is False


# ------------------------------------------------------------------ when it runs
def _poll_env(env):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "rtsps://h/a"}]})
    c = p.controllers[9]
    c.update({"stats_interval_sec": 300, "sanity_interval_sec": 900, "last_stats_at": 10**12, "last_sanity_at": 10**12})
    p._maybe_retry_services = lambda cid, now: None
    p._check_event_feed_health = lambda cid: None
    calls = []
    p._sync_rtsp_urls = lambda cid: calls.append(cid)
    return p, c, calls


def test_first_poll_after_protect_is_up_syncs_once_and_only_once(env, sleeps):
    p, c, calls = _poll_env(env)
    p._poll_controller(9, now=1000.0)
    p._poll_controller(9, now=1005.0)
    p._poll_controller(9, now=1010.0)
    assert calls == [9]


def test_no_sync_until_protect_is_up_and_cameras_are_linked(env, sleeps):
    p, c, calls = _poll_env(env)
    del c["protect_api"]
    p._poll_controller(9, now=1000.0)
    assert calls == []                                        # Protect not up yet
    c["protect_api"], c["cameras"] = object(), {}
    p._poll_controller(9, now=1005.0)
    assert calls == []                                        # up, but no cameras linked yet
    c["cameras"] = {"camA": 1}
    p._poll_controller(9, now=1010.0)
    assert calls == [9]                                       # connected late: picked up on the next tick


def test_the_fifteen_minute_resync_syncs_too(env, sleeps, inline_threads):
    p, api, cams, _ = _setup(env, {"camA": [{"high": "rtsps://h/a"}]})
    p._refresh_stats = lambda cid: None
    p._update_controller_states = lambda cid: None
    p._sanity_resync(9)
    assert cams["camA"].states["rtspUrlHigh"] == "rtsps://h/a"


def test_a_sync_error_cannot_break_the_resync(env, sleeps):
    p, api, cams, _ = _setup(env, {})
    p._refresh_stats = lambda cid: None
    p._update_controller_states = lambda cid: None

    def boom(cid):
        raise RuntimeError("anything")
    p._sync_rtsp_urls = boom
    p._sanity_resync(9)                                       # swallowed
