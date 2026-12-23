"""Polling watchdog: a polling loop that stops ticking is noticed, logged with
where it's stuck, and replaced. Run: python3 -m pytest tests"""

import threading
import time

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin

_real_sleep = time.sleep


def test_stuck_poll_is_replaced(env, monkeypatch):
    p, _ = env
    p._debug = False
    p.stop_polling = False
    p.polling_thread = None
    p._poll_generation = 0
    p._maybe_retry_starts = lambda now: None
    p.controllers = {1: {}}
    monkeypatch.setattr(plugin.time, "sleep", lambda s: _real_sleep(0.01))
    monkeypatch.setattr(plugin, "POLL_STALL_SEC", 0.2)

    release, calls = threading.Event(), []

    def poll(cid, now):
        calls.append(threading.current_thread().name)
        if threading.current_thread().name == "unifi-poll-1":
            release.wait(5)                      # the first loop hangs here
    p._poll_controller = poll

    p._start_polling_thread()
    stuck = p.polling_thread
    _real_sleep(0.4)                             # heartbeat now older than POLL_STALL_SEC

    ticks = []

    def watchdog_sleep(sec):
        ticks.append(sec)
        if len(ticks) > 1:
            raise p.StopThread()
    p.sleep = watchdog_sleep
    p.runConcurrentThread()

    errors = p.logger.errors
    assert errors and "Polling has been stuck" in errors[0] and "release.wait" in errors[0]
    assert p.polling_thread is not stuck and p.polling_thread.name == "unifi-poll-2"
    _real_sleep(0.1)
    assert "unifi-poll-2" in calls                # the replacement is polling

    release.set()                                 # the stuck loop wakes ...
    stuck.join(2)
    assert not stuck.is_alive()                   # ... and exits instead of running twice
    p.stop_polling = True
    p.polling_thread.join(2)


def test_healthy_poll_left_alone(env):
    p, _ = env
    p.stop_polling = False
    p._poll_heartbeat = time.time()
    p.polling_thread = None
    started = []
    p._start_polling_thread = lambda: started.append(1)
    ticks = []

    def watchdog_sleep(sec):
        ticks.append(sec)
        if len(ticks) > 2:
            raise p.StopThread()
    p.sleep = watchdog_sleep
    p.runConcurrentThread()
    assert not started and not p.logger.errors
