"""The RTSP check must not depend on how far Indigo's startup has got.

The first check runs as soon as one camera is linked, but Indigo starts devices in no fixed order, so it saw 9, 10, or (once) only 5 of
10 cameras. The rest then waited for the 15-minute re-sync, and the log's "found for 5 of 5" was never corrected, because the
findings were reported once per connection. Now a camera that links after the first check asks for another, which runs once cameras
have stopped arriving, and the findings are reported again when the camera count changes.
"""

import types

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice
from test_rtsp_sync import _setup, sleeps, inline_threads, parked_threads  # noqa: F401  (fixtures and helpers)

S = plugin.RTSP_SETTLE_SEC


def _controller(env, **extra):
    p, fake = env
    p._debug = False
    p.controllers = {9: {"protect_api": object(), "cameras": {}, **extra}}
    p._get_controller = lambda d: (9, p.controllers[9])
    p._update_camera_states = lambda *a, **k: None
    p._apply_device_states = lambda *a, **k: None
    spy = []
    p._sync_rtsp_urls = lambda cid: spy.append(cid)
    return p, p.controllers[9], spy


def _link(p, camera_id, dev_id=1):
    dev = FakeDevice(dev_id, f"Camera {camera_id}", {"cameraId": camera_id}, "protectCamera")
    p._setup_camera_link(dev)


# ================================================================== a late camera asks for another check
def test_a_camera_that_links_before_the_first_check_does_not_ask_for_another(env):
    p, c, spy = _controller(env)
    _link(p, "camA")
    assert "rtsp_resync_needed" not in c and c["last_camera_link_at"] > 0              # the first check will see it anyway


def test_a_camera_that_links_after_the_first_check_started_asks_for_another(env):
    p, c, spy = _controller(env, rtsp_synced=True)
    _link(p, "camB", 2)
    assert c["rtsp_resync_needed"] is True and c["cameras"] == {"camB": 2}


# ================================================================== when that check runs
def test_it_waits_for_the_cameras_to_stop_arriving_then_runs_once(env):
    p, c, spy = _controller(env, rtsp_synced=True, rtsp_resync_needed=True, last_camera_link_at=1000.0)
    p._maybe_resync_rtsp(9, 1000.0 + S - 1)
    assert spy == [] and c["rtsp_resync_needed"] is True                               # still settling
    p._maybe_resync_rtsp(9, 1000.0 + S)
    assert spy == [9] and c["rtsp_resync_needed"] is False
    p._maybe_resync_rtsp(9, 1000.0 + S + 60)
    assert spy == [9]                                                                  # one check per burst, not one per tick


def test_a_burst_of_cameras_keeps_pushing_the_check_back_and_then_runs_once(env):
    p, c, spy = _controller(env, rtsp_synced=True, rtsp_resync_needed=True)
    for t in (100.0, 105.0, 110.0):
        c["last_camera_link_at"] = t
        p._maybe_resync_rtsp(9, t + 1)
    assert spy == []
    p._maybe_resync_rtsp(9, 110.0 + S - 1)
    assert spy == []
    p._maybe_resync_rtsp(9, 110.0 + S)
    assert spy == [9]


def test_it_never_starts_a_check_while_one_is_running_and_does_not_lose_the_request(env):
    p, c, spy = _controller(env, rtsp_synced=True, rtsp_resync_needed=True, last_camera_link_at=0.0, rtsp_sync_running=True)
    p._maybe_resync_rtsp(9, 5000.0)
    assert spy == [] and c["rtsp_resync_needed"] is True
    c["rtsp_sync_running"] = False                                                     # the running check ends
    p._maybe_resync_rtsp(9, 5001.0)
    assert spy == [9]


def test_nothing_happens_without_a_request_without_protect_or_without_a_controller(env):
    p, c, spy = _controller(env, rtsp_synced=True, last_camera_link_at=0.0)
    p._maybe_resync_rtsp(9, 9999.0)
    c["rtsp_resync_needed"] = True
    c["protect_api"] = None
    p._maybe_resync_rtsp(9, 9999.0)
    p._maybe_resync_rtsp(404, 9999.0)
    assert spy == []


def test_the_polling_tick_runs_it(env):
    p, fake = env
    calls = []
    p._maybe_retry_services = lambda *a, **k: None
    p._refresh_policy_devices = lambda *a, **k: None
    p._check_event_feed_health = lambda cid: None
    p._maybe_resync_rtsp = lambda cid, now: calls.append((cid, now))
    p.controllers = {1: {"stats_interval_sec": 0, "sanity_interval_sec": 0, "last_stats_at": 0, "last_sanity_at": 0}}
    p._poll_controller(1, 1234.5)
    assert calls == [(1, 1234.5)]


# ================================================================== the scenario from the log, end to end
def test_a_first_check_that_saw_only_some_cameras_is_followed_by_one_that_sees_all_and_says_so(env, sleeps, inline_threads):
    script = {"camA": [{"high": "rtsps://h/a"}], "camB": [{"high": "rtsps://h/b"}]}
    p, api, cams, mirrored = _setup(env, script)
    controller = p.controllers[9]
    controller["cameras"] = {"camA": 1}                                                # Indigo has only started one camera so far
    p._get_controller = lambda d: (9, controller)
    p._update_camera_states = lambda *a, **k: None
    p._rtsp_sync_pass(9)                                                               # the startup check
    controller["rtsp_synced"] = True
    assert api.reads == ["camA"] and cams["camB"].states["rtspUrlHigh"] == ""
    assert p.logger.infos == ["RTSP streams found in Protect for 1 of 1 camera(s); their URL states are up to date"]
    plugin_link = FakeDevice(2, "Garage Camera", {"cameraId": "camB"}, "protectCamera")
    p._setup_camera_link(plugin_link)                                                  # the other camera starts a moment later
    assert controller["rtsp_resync_needed"] is True
    p._maybe_resync_rtsp(9, controller["last_camera_link_at"] + S + 1)                 # ... and once things settle, the second check
    assert cams["camB"].states["rtspUrlHigh"] == "rtsps://h/b" and cams["camA"].states["rtspUrlHigh"] == "rtsps://h/a"
    assert p.logger.infos[-1] == "RTSP streams found in Protect for 2 of 2 camera(s); their URL states are up to date"
    assert len(p.logger.infos) == 2


def test_the_findings_are_not_repeated_while_the_number_of_cameras_stays_the_same(env, sleeps):
    p, api, cams, mirrored = _setup(env, {"camA": [{"high": "rtsps://h/a"}], "camB": [{"high": "rtsps://h/b"}]})
    for _ in range(3):
        p._rtsp_sync_pass(9)
    assert len(p.logger.infos) == 1 and "2 of 2" in p.logger.infos[0]


def test_it_is_reported_again_if_the_number_of_cameras_changes_either_way(env, sleeps):
    p, api, cams, mirrored = _setup(env, {"camA": [{"high": "x"}], "camB": [{"high": "y"}]})
    p._rtsp_sync_pass(9)
    del p.controllers[9]["cameras"]["camB"]
    p._rtsp_sync_pass(9)
    assert [("2 of 2" in m, "1 of 1" in m) for m in p.logger.infos] == [(True, False), (False, True)]
