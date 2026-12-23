"""Tests for the stale-state-list handling in _apply_device_states, and the log-handler guard.

When Indigo's cached state list for a device is out of date (it was wiped twice by installs
that dropped Devices.xml), every write used to log a "state key X not defined" error per
state and re-send them all on every refresh - about 40 lines per device every few seconds.
"""

import logging

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice


class _Rec:
    """A logger that records everything, at every level."""
    def __init__(self):
        self.lines = {"debug": [], "info": [], "warning": [], "error": []}
        self.level = None

    def setLevel(self, level): self.level = level
    def debug(self, m): self.lines["debug"].append(m)
    def info(self, m): self.lines["info"].append(m)
    def warning(self, m): self.lines["warning"].append(m)
    def error(self, m): self.lines["error"].append(m)


class _Dev(FakeDevice):
    """A device whose Indigo-side state list may be stale (empty) until Indigo is asked to
    re-read it. Writing an undefined key is what Indigo logs as an error."""
    def __init__(self, dev_id, defined, stale=True, refresh_works=True):
        super().__init__(dev_id, "USW Aggregation", type_id="networkDevice")
        self._defined, self.refresh_works = set(defined), refresh_works
        self.states = {} if stale else {k: None for k in defined}
        self.refreshes, self.writes = 0, []

    def stateListOrDisplayStateIdChanged(self):
        self.refreshes += 1
        if self.refresh_works:
            self.states.update({k: None for k in self._defined if k not in self.states})

    def updateStatesOnServer(self, changed):
        for s in changed:
            assert s["key"] in self.states, f"wrote undefined key {s['key']!r}"
            self.writes.append(s["key"])
            self.states[s["key"]] = s["value"]


def _setup(env, **kw):
    p, fake = env
    p._debug = False
    p.logger = _Rec()
    dev = fake.devices.add(_Dev(7, **kw))
    return p, dev


def test_stale_state_list_is_refreshed_then_written(env):
    p, dev = _setup(env, defined={"status", "isConnected"})
    p._apply_device_states(dev, [{"key": "status", "value": "online"}, {"key": "isConnected", "value": True}])
    assert dev.refreshes == 1
    assert dev.states == {"status": "online", "isConnected": True}
    assert p.logger.lines["warning"] == []


def test_unhealable_list_warns_once_and_never_writes_undefined_keys(env):
    p, dev = _setup(env, defined={"status"}, refresh_works=False)
    for _ in range(6):                              # six refresh cycles
        p._apply_device_states(dev, [{"key": "status", "value": "online"}, {"key": "model", "value": "x"}])
    assert dev.writes == []                         # nothing undefined was ever sent
    assert len(p.logger.lines["warning"]) == 1      # ONE warning, not 6 x N error lines
    assert "USW Aggregation" in p.logger.lines["warning"][0]
    assert dev.refreshes == 1                       # asking Indigo again is rate limited


def test_refresh_is_retried_after_the_window(env):
    p, dev = _setup(env, defined={"status"}, refresh_works=False)
    p._apply_device_states(dev, [{"key": "status", "value": "a"}])
    p._state_list_refreshed[dev.id] = 0             # the rate-limit window has passed
    p._apply_device_states(dev, [{"key": "status", "value": "b"}])
    assert dev.refreshes == 2
    assert len(p.logger.lines["warning"]) == 1      # still only one warning


def test_defined_keys_are_still_written_when_others_are_not(env):
    p, dev = _setup(env, defined={"status"}, stale=False, refresh_works=False)
    p._apply_device_states(dev, [{"key": "status", "value": "online"}, {"key": "bogus", "value": 1}])
    assert dev.writes == ["status"]
    assert "bogus" in p.logger.lines["warning"][0]


def test_many_missing_keys_are_summarised(env):
    p, dev = _setup(env, defined=set(), refresh_works=False)
    p._apply_device_states(dev, [{"key": f"k{i}", "value": i} for i in range(9)])
    msg = p.logger.lines["warning"][0]
    assert "9 of this device" in msg and "and 5 more" in msg


def test_normal_devices_never_trigger_a_refresh(env):
    p, dev = _setup(env, defined={"status"}, stale=False)
    p._apply_device_states(dev, [{"key": "status", "value": "online"}])
    p._apply_device_states(dev, [{"key": "status", "value": "online"}])   # unchanged -> no write
    assert dev.refreshes == 0 and dev.writes == ["status"] and p.logger.lines["warning"] == []


def test_display_text_only_changes_are_still_written(env):
    """A gate's onOffState stays True through opening -> open -> closing; only its display
    text changes. The stale-list check must not interfere with that write."""
    p, fake = env
    p._debug = False
    p.logger = _Rec()

    class _Gate(_Dev):
        def updateStatesOnServer(self, changed):
            super().updateStatesOnServer(changed)
            for s in changed:
                if "uiValue" in s:
                    self.states[f"{s['key']}.ui"] = s["uiValue"]
    dev = fake.devices.add(_Gate(8, defined={"onOffState", "onOffState.ui"}, stale=False))
    dev.states["onOffState"], dev.states["onOffState.ui"] = True, "Opening"
    p._apply_device_states(dev, [{"key": "onOffState", "value": True, "uiValue": "Open"}])
    assert dev.writes == ["onOffState"] and dev.states["onOffState.ui"] == "Open"


def test_missing_indigo_handlers_do_not_break_startup(env):
    """If this Indigo lacks the separate Event Log / file handlers, set the one logger level
    and carry on - the plugin must not fail to load over logging."""
    p, _ = env
    p.logger = _Rec()                                  # no indigo_log_handler / plugin_file_handler at all
    assert p._setup_logging({"showDebugLevel": "30", "showDebugFileLevel": "10"}) == (30, 10)
    assert p.logger.level == 30 and p._debug is True


def test_present_handlers_are_still_set_independently(env):
    class _H:
        level = formatter = None
        def setLevel(self, level): self.level = level
        def setFormatter(self, f): self.formatter = f
    p, _ = env
    p.logger = _Rec()
    p.indigo_log_handler, p.plugin_file_handler = _H(), _H()
    p._setup_logging({"showDebugLevel": "20", "showDebugFileLevel": "10"})
    assert (p.indigo_log_handler.level, p.plugin_file_handler.level) == (20, 10)
    assert p.logger.level == logging.DEBUG
