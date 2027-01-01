"""The system-log diagnostic (3.15.02).

A Teleport connection shows on UniFi's Logs page but is not on the live message feed the plugin listens to (3.15.01 proved it on a real controller), so the
plugin cannot see Teleport at all. The Logs page reads the controller's system-log store, and nobody has yet confirmed the address on a real controller. This
diagnostic asks the likely addresses and reports what each returns, so the next release can be built on a fact. It must never raise, must honour read-only
mode, and must hide anything a public log should not carry.
"""

import json
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

API = plugin.UnifiNetworkAPI
SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"

TELEPORT_ENTRY = {"id": "e1", "category": "VPN", "event": "TELEPORT_CLIENT_CONNECTED", "time": 1798700000000,
                  "message": "Perfection has connected to the Teleport VPN. Source IP: 192.168.5.2", "ip": "82.69.119.17"}
WIREGUARD_ENTRY = {"id": "e2", "category": "VPN", "event": "VPN_CLIENT_CONNECTED", "message": "Client 1 has connected to WireGuard-Server2's VPN."}
OTHER_ENTRY = {"id": "e3", "category": "SECURITY", "event": "BLOCKED", "message": "Lounge TV was blocked"}


class _Api(API):
    """A network API whose requests are scripted: `answers` maps a path fragment to a reply (or an exception to raise)."""
    def __init__(self, answers=None):
        self.site, self.logger, self.calls = "default", None, []
        self.answers = answers or {}

    def _legacy_request(self, method, path, data=None, **kw):
        self.calls.append((method, path, data))
        for fragment, reply in self.answers.items():
            if fragment in path:
                if isinstance(reply, Exception):
                    raise reply
                return reply
        raise plugin.UnifiAPIError("Legacy API HTTP 404: not found")


# ================================================================== describing a reply
def test_a_list_of_entries_is_counted_and_teleport_entries_come_first_in_the_sample():
    d = API._describe_system_log_reply([OTHER_ENTRY, WIREGUARD_ENTRY, TELEPORT_ENTRY])
    assert d["count"] == 3 and d["teleport"] == 1 and d["vpn"] == 2
    assert "Teleport" in d["sample"][0] and len(d["sample"]) == 2


def test_the_entries_may_sit_under_data_or_another_common_key_or_just_be_the_longest_list():
    for key in ("data", "entries", "events", "items", "logs", "results"):
        assert API._describe_system_log_reply({key: [TELEPORT_ENTRY], "total": 1})["count"] == 1
    assert API._describe_system_log_reply({"weird": [1, 2, 3], "other": [1]})["count"] == 3
    assert API._describe_system_log_reply({"total": 4})["keys"] == ["total"]


def test_a_public_address_in_an_entry_is_hidden_in_the_sample():
    sample = API._describe_system_log_reply([TELEPORT_ENTRY])["sample"][0]
    assert "82.69.119.17" not in sample and "192.168.5.2" in sample                          # the tunnel address is private, the public one is not shown


def test_a_sample_is_cut_short():
    big = {"message": "x" * 5000, "category": "VPN"}
    assert all(len(s) <= 1500 for s in API._describe_system_log_reply([big])["sample"])


@pytest.mark.parametrize("junk", [None, "text", 7, 3.5, True, [], {}, [None, 7, "x"], {"data": None}, {"data": [None]}])
def test_whatever_comes_back_it_never_raises(junk):
    d = API._describe_system_log_reply(junk)
    assert set(d) == {"keys", "count", "teleport", "vpn", "sample"}


def test_a_filter_listing_that_is_not_a_list_is_shown_as_a_sample():
    d = API._describe_system_log_reply({"categories": {"a": 1}, "events": {"b": 2}})
    assert d["count"] is None and d["keys"] == ["categories", "events"] and d["sample"]       # shown, not summarised


# ================================================================== the probe itself
def test_it_asks_the_log_five_ways_with_a_thirty_minute_window_and_a_vpn_category(monkeypatch):
    monkeypatch.setattr(plugin.time, "time", lambda: 1_800_000_000.0)
    api = _Api({"system-log/all": {"data": [TELEPORT_ENTRY]}, "system-log/count": {"count": 12}, "filter-data": {"categories": ["VPN"]}, "stat/event": {"data": []}})
    results = api.probe_system_log()
    assert len(results) == 5 and all(r["ok"] for r in results)
    methods = [(m, p.split("?")[0].replace("/proxy/network", "")) for m, p, _ in api.calls]
    assert methods == [("POST", "/v2/api/site/default/system-log/all"), ("POST", "/v2/api/site/default/system-log/all"), ("POST", "/v2/api/site/default/system-log/count"),
                       ("GET", "/v2/api/site/default/system-log/filter-data"), ("GET", "/api/s/default/stat/event")]
    first = api.calls[0][2]
    assert first["categories"] == ["VPN"] and first["timestampTo"] - first["timestampFrom"] == 1800 * 1000 and first["timestampTo"] == 1_800_000_000_000
    assert "categories" not in api.calls[1][2]


def test_one_failing_call_does_not_stop_the_others_and_its_reason_is_kept():
    api = _Api({"system-log/all": plugin.UnifiAPIError("Legacy API HTTP 400: bad body"), "system-log/count": {"count": 3}})
    results = api.probe_system_log()
    assert [r["ok"] for r in results] == [False, False, True, False, False]
    assert "HTTP 400" in results[0]["error"] and results[2]["ok"]
    assert "404" in results[3]["error"]                                                      # an address nobody answers is reported, not hidden


def test_an_html_error_page_is_reported_not_parsed():
    api = _Api({"system-log": plugin.UnifiAPIError("Legacy API returned HTML (endpoint may not exist)")})
    assert "HTML" in api.probe_system_log()[0]["error"]


def test_a_failure_of_any_kind_is_a_result_and_never_an_exception():
    api = _Api({"system-log": RuntimeError("boom"), "stat/event": ValueError("bad")})
    results = api.probe_system_log()
    assert len(results) == 5 and not any(r["ok"] for r in results) and results[0]["error"] == "boom"


def test_read_only_mode_still_lets_the_system_log_questions_through(monkeypatch):
    monkeypatch.setitem(plugin._READ_ONLY, "enabled", True)                                  # the two system-log POSTs only read, so read-only mode allows them
    api = _Api({"system-log/all": {"data": [TELEPORT_ENTRY]}, "system-log/count": {"count": 1}, "filter-data": {"categories": ["VPN"]}, "stat/event": {"data": []}})
    results = api.probe_system_log()
    assert all(r["ok"] for r in results) and [m for m, _, _ in api.calls] == ["POST", "POST", "POST", "GET", "GET"]


def test_a_request_the_guard_still_refuses_is_reported_as_skipped(monkeypatch):
    monkeypatch.setitem(plugin._READ_ONLY, "enabled", True)

    monkeypatch.setattr(plugin, "_READ_ONLY_SAFE_POSTS", ())                                # as if the allowance were removed: the old behaviour
    api = _Api({"filter-data": {"categories": ["VPN"]}, "stat/event": {"data": [TELEPORT_ENTRY]}})
    results = api.probe_system_log()
    assert [r["ok"] for r in results] == [False, False, False, True, True]
    assert "skipped" in results[0]["error"] and [m for m, _, _ in api.calls] == ["GET", "GET"]


# ================================================================== the menu item
def test_the_menu_item_is_declared_and_its_callback_exists():
    root = ET.parse(SERVER / "MenuItems.xml").getroot()
    items = {m.get("id"): m.find("CallbackMethod").text for m in root.iter("MenuItem")}
    assert items == {"probeSystemLog": "probeSystemLogMenu"}
    assert callable(getattr(plugin.Plugin, "probeSystemLogMenu"))


class _Inline:
    """threading.Thread that runs its target at once, so a test can read what the background work logged."""
    def __init__(self, target=None, args=(), daemon=None, **kw):
        self.target, self.args = target, args

    def start(self):
        self.target(*self.args)


@pytest.fixture
def probe_env(env, monkeypatch):
    p, fake = env
    p._debug = False
    p.logger.infos, p.logger.warnings = [], []
    monkeypatch.setattr(plugin.threading, "Thread", _Inline)
    return p


def test_with_no_controller_connected_it_says_so(probe_env):
    probe_env.controllers = {}
    probe_env.probeSystemLogMenu()
    assert any("no UniFi Network controller is connected" in m for m in probe_env.logger.warnings)


def test_with_a_controller_it_logs_each_answer_a_sample_and_that_it_finished(probe_env):
    p = probe_env
    api = _Api({"system-log/all": {"data": [OTHER_ENTRY, TELEPORT_ENTRY]}, "system-log/count": {"count": 2}, "filter-data": {"categories": ["VPN"]}})
    p.controllers = {1: {"network_api": api, "device": FakeDevice(1, "Byrewood", {}, "unifiController")}}
    p.probeSystemLogMenu()
    lines = [m for m in p.logger.infos if m.startswith("[System log probe]")]
    text = "\n".join(lines)
    assert "Byrewood: asking for the last 30 minutes" in text and "Byrewood: done" in text
    assert "2 entries (1 mention Teleport" in text and "sample:" in text and "Teleport" in text
    assert "HTTP 404" in text                                                                # the legacy event list was not answered: that is shown too
    assert "82.69.119.17" not in text


def test_a_probe_that_fails_outright_is_reported_as_a_warning_not_raised(probe_env):
    p = probe_env

    class Broken:
        def probe_system_log(self):
            raise RuntimeError("exploded")
    p.controllers = {1: {"network_api": Broken(), "device": FakeDevice(1, "Byrewood", {}, "unifiController")}}
    p.probeSystemLogMenu()
    assert any("could not finish: exploded" in m for m in p.logger.warnings)


def test_every_connected_controller_is_asked(probe_env):
    p = probe_env
    a, b = _Api({"system-log/all": {"data": []}}), _Api({"system-log/all": {"data": []}})
    p.controllers = {1: {"network_api": a, "device": FakeDevice(1, "One", {}, "unifiController")}, 2: {"network_api": b, "device": FakeDevice(2, "Two", {}, "unifiController")},
                     3: {"device": FakeDevice(3, "No network part", {}, "unifiController")}}
    p.probeSystemLogMenu()
    assert a.calls and b.calls and any("Two: done" in m for m in p.logger.infos) and not any("No network part" in m for m in p.logger.infos)
