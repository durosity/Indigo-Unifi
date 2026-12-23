"""Separate Event Log and log-file levels. Run: python3 -m pytest tests"""

import logging

import conftest  # noqa: F401  (installs the fake indigo before plugin import)


class _Handler:
    def __init__(self):
        self.level = None

    def setLevel(self, level):
        self.level = level

    def setFormatter(self, f):
        pass


def _plugin(env):
    p, _ = env
    p.logger = logging.getLogger("unifi-test")
    p.indigo_log_handler, p.plugin_file_handler = _Handler(), _Handler()
    p.controllers = {}
    return p


def test_file_debug_keeps_event_log_at_info(env):
    p = _plugin(env)
    p._setup_logging({"showDebugLevel": "20", "showDebugFileLevel": "10"})
    assert p._debug is True                      # debug messages get built ...
    assert p.indigo_log_handler.level == logging.INFO    # ... but not shown in the Event Log
    assert p.plugin_file_handler.level == logging.DEBUG
    # Indigo's own PluginBase.debug is a property whose setter switches the
    # Event Log handler to DEBUG - it must never be set.
    assert "debug" not in vars(p)


def test_both_info_turns_debug_off_in_helpers(env):
    p = _plugin(env)

    class Api:
        debug, logger = True, None
    api = Api()
    p.controllers = {1: {"network_api": api}}
    p._setup_logging({"showDebugLevel": "20", "showDebugFileLevel": "20"})
    assert p._debug is False and api.debug is False


def test_old_checkbox_carried_over(env):
    p = _plugin(env)
    assert p._log_levels({"showDebugInfo": True}) == (logging.DEBUG, logging.INFO)
    assert p._log_levels({}) == (logging.INFO, logging.INFO)
