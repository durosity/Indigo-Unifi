"""Tests for the read-only RTSP URL sync.

Before it, the rtspUrl* states were written only by the Enable RTSP Streaming action, so
anything that reset them (Indigo's state lists wiped by a bad install) left them blank for
good although the streams were still enabled in Protect.
"""

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

RTSP_KEYS = ("rtspUrlHigh", "rtspUrlMedium", "rtspUrlLow", "rtspUrlPackage")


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
    """Protect API stub: get_rtsps_streams is the ONLY thing it supports - a create or
    delete (anything that changes Protect) fails the test."""
    def __init__(self, streams, fail=()):
        self.streams, self.fail, self.reads = streams, set(fail), []

    def get_rtsps_streams(self, cam_id):
        self.reads.append(cam_id)
        if cam_id in self.fail:
            raise plugin.UnifiAPIError("boom")
        return self.streams.get(cam_id, {})

    def create_rtsps_streams(self, *a, **k):
        raise AssertionError("the sync must never create streams")

    def delete_rtsps_streams(self, *a, **k):
        raise AssertionError("the sync must never delete streams")


def _setup(env, streams, fail=(), initial=None):
    p, fake = env
    p._debug = False
    cams = {"camA": fake.devices.add(_Cam(1, "Front Doorbell", (initial or {}).get("camA"))),
            "camB": fake.devices.add(_Cam(2, "Garage Camera", (initial or {}).get("camB")))}
    api = _Api(streams, fail)
    p.controllers = {9: {"protect_api": api, "cameras": {"camA": 1, "camB": 2}, "package_cameras": {}}}
    p.logger.errors, p.logger.warnings, p.logger.infos = [], [], []
    mirrored = []
    p._mirror_to_package_camera = lambda cid, cam_id, states: mirrored.append((cam_id, states[0]["value"]))
    return p, api, cams, mirrored


def test_existing_streams_are_copied_into_the_url_states(env):
    p, api, cams, mirrored = _setup(env, {
        "camA": {"high": "rtsps://h/a-high", "medium": "rtsps://h/a-med", "low": None, "package": "rtsps://h/a-pkg"},
        "camB": {"high": "rtsps://h/b-high"},
    })
    p._sync_rtsp_urls(9)
    assert cams["camA"].states == {"rtspUrlHigh": "rtsps://h/a-high", "rtspUrlMedium": "rtsps://h/a-med",
                                   "rtspUrlLow": "", "rtspUrlPackage": "rtsps://h/a-pkg"}
    assert cams["camB"].states["rtspUrlHigh"] == "rtsps://h/b-high" and cams["camB"].states["rtspUrlMedium"] == ""
    assert ("camA", "rtsps://h/a-pkg") in mirrored            # the package camera device is kept in step


def test_a_camera_with_no_streams_ends_up_blank(env):
    p, api, cams, _ = _setup(env, {}, initial={"camA": {"rtspUrlHigh": "rtsps://stale"}})
    p._sync_rtsp_urls(9)
    assert cams["camA"].states["rtspUrlHigh"] == ""           # Protect says there's no stream, so neither do we


def test_a_failed_read_leaves_that_cameras_urls_alone_and_carries_on(env):
    p, api, cams, _ = _setup(env, {"camB": {"high": "rtsps://h/b-high"}}, fail={"camA"},
                             initial={"camA": {"rtspUrlHigh": "rtsps://keep-me"}})
    p._sync_rtsp_urls(9)                                      # must not raise
    assert cams["camA"].states["rtspUrlHigh"] == "rtsps://keep-me"
    assert cams["camB"].states["rtspUrlHigh"] == "rtsps://h/b-high"
    assert api.reads == ["camA", "camB"]


def test_a_second_sync_with_nothing_new_writes_nothing(env):
    p, api, cams, _ = _setup(env, {"camA": {"high": "rtsps://h/a-high"}})
    p._sync_rtsp_urls(9)
    before = [len(c.writes) for c in cams.values()]
    p._sync_rtsp_urls(9)
    assert [len(c.writes) for c in cams.values()] == before


def test_without_protect_it_does_nothing(env):
    p, fake = env
    p.controllers = {9: {"cameras": {"camA": 1}}}             # no protect_api
    p._sync_rtsp_urls(9)
    p._sync_rtsp_urls(404)                                     # unknown controller


def test_the_user_is_told_once_what_was_found(env):
    p, api, cams, _ = _setup(env, {"camA": {"high": "rtsps://h/a"}})
    p._sync_rtsp_urls(9)
    p._sync_rtsp_urls(9)
    assert len(p.logger.infos) == 1 and "1 of 2" in p.logger.infos[0]


def test_it_says_so_when_protect_genuinely_has_no_streams(env):
    p, api, cams, _ = _setup(env, {})
    p._sync_rtsp_urls(9)
    assert len(p.logger.infos) == 1 and "No RTSP streams are enabled" in p.logger.infos[0]


# ---- when it runs -------------------------------------------------------------------------------------------
def _poll_env(env):
    p, api, cams, _ = _setup(env, {"camA": {"high": "rtsps://h/a"}})
    c = p.controllers[9]
    c.update({"stats_interval_sec": 300, "sanity_interval_sec": 900, "last_stats_at": 10**12, "last_sanity_at": 10**12})
    p._maybe_retry_services = lambda cid, now: None
    p._check_event_feed_health = lambda cid: None
    calls = []
    p._sync_rtsp_urls = lambda cid: calls.append(cid)
    return p, c, calls


def test_first_poll_after_protect_is_up_syncs_once_and_only_once(env):
    p, c, calls = _poll_env(env)
    p._poll_controller(9, now=1000.0)
    p._poll_controller(9, now=1005.0)
    p._poll_controller(9, now=1010.0)
    assert calls == [9]


def test_no_sync_until_protect_is_up_and_cameras_are_linked(env):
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


def test_the_fifteen_minute_resync_syncs_too(env):
    p, api, cams, _ = _setup(env, {"camA": {"high": "rtsps://h/a"}})
    p._refresh_stats = lambda cid: None
    p._update_controller_states = lambda cid: None
    p._sanity_resync(9)
    assert cams["camA"].states["rtspUrlHigh"] == "rtsps://h/a"


def test_a_sync_error_cannot_break_the_resync(env):
    p, api, cams, _ = _setup(env, {})
    p._refresh_stats = lambda cid: None
    p._update_controller_states = lambda cid: None

    def boom(cid):
        raise RuntimeError("anything")
    p._sync_rtsp_urls = boom
    p._sanity_resync(9)                                       # swallowed
