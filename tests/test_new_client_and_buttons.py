"""Client: New Client Seen, the folder for auto-created clients, and non-blocking dialog buttons.

(Issue #11.) Someone joining the guest Wi-Fi has no Indigo device yet, so a trigger has nothing to carry the
details: they are put in "New Client" states on the controller device just before it fires, one alert at a
time. Auto-created clients can go to their own folder (a "Quarantine" folder). And the buttons that create
devices used to make Indigo's dialog wait until it timed out ("timeout waiting for plugin response ... UiAction").
"""

import threading
import time
import types
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice, FakeFolder, FakeFolders

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
CTRL = 101
MAC = "a4:10:00:00:00:01"                  # even first octet with the "private" bit clear: a real, fixed MAC
RANDOM_MAC = "0a:10:00:00:00:02"          # second hex digit 'a' = locally administered (private) address


class _Api:
    def __init__(self, record=None, fail=False):
        self.record, self.fail, self.asked = record, fail, []

    def get_client(self, mac):
        self.asked.append(mac)
        if self.fail:
            raise RuntimeError("HTTP 500")
        return self.record


class _Trigger:
    def __init__(self, scope="new", network="", guest=False, ignore_random=False, device="", enabled=True, name="t"):
        self.pluginTypeId, self.enabled, self.name = "newClientSeen", enabled, name
        self.pluginProps = {"device": device, "scope": scope, "network": network,
                            "guestOnly": "true" if guest else "false", "ignoreRandomised": "true" if ignore_random else "false"}


class _Timer:
    """threading.Timer that runs at once and remembers the delay it was asked for."""
    made = []

    def __init__(self, delay, fn, args=()):
        self.delay, self.fn, self.args, self.daemon, self.cancelled = delay, fn, args, False, False
        _Timer.made.append(self)

    def start(self):
        self.fn(*self.args)

    def is_alive(self):
        return False

    def cancel(self):
        self.cancelled = True


def _setup(env, monkeypatch, triggers=(), record=None, api_fails=False, clients=None):
    p, fake = env
    p._debug = False
    _Timer.made = []
    p._announced_clients, p._new_client_next_at, p._new_client_timers = set(), 0.0, set()     # a fresh run each time
    monkeypatch.setattr(plugin.threading, "Timer", _Timer)
    cdev = fake.devices.add(FakeDevice(CTRL, "Controller", {}, "unifiController"))
    p.controllers = {1: {"device": cdev, "clients": dict(clients or {}), "network_devices": {},
                         "network_api": _Api(record if record is not None else {}, fail=api_fails)}}
    p.controllers[CTRL] = p.controllers[1]
    applied, ran = [], []
    p._apply_device_states = lambda d, states: applied.append({s["key"]: s["value"] for s in states})
    fake.triggers = types.SimpleNamespace(iter=lambda f: list(triggers))
    fake.trigger = types.SimpleNamespace(execute=lambda t: ran.append(t))
    p.logger.debugs = []
    p.logger.debug = lambda msg: p.logger.debugs.append(msg)
    return p, applied, ran


def _new_client_states(applied):
    return next((a for a in applied if "newClientMac" in a), None)


def _connect_event(mac=MAC, key="EVT_WU_Connected", **extra):
    ev = {"key": key, "user": mac, "ap": "aa:00:00:00:00:51", "ssid": "Guest WiFi", "msg": "connected", "time": 1798570000000}
    ev.update(extra)
    return ev


FRESH = {"mac": MAC, "name": "Bill's iPhone", "ip": "10.0.7.44", "oui": "Apple, Inc.", "first_seen": int(time.time()) - 30,
         "essid": "Guest WiFi", "network": "Guests", "is_guest": True}


# ------------------------------------------------------------------ the alert
def test_a_new_client_is_reported_in_the_controllers_states_and_fires_the_trigger(env, monkeypatch):
    t = _Trigger()
    p, applied, ran = _setup(env, monkeypatch, [t], record=FRESH)
    p._parse_network_event(1, _connect_event())
    s = _new_client_states(applied)
    assert (s["newClientName"], s["newClientMac"], s["newClientIp"]) == ("Bill's iPhone", MAC, "10.0.7.44")
    assert (s["newClientNetwork"], s["newClientVendor"], s["newClientIsGuest"], s["newClientIsNew"]) == ("Guest WiFi", "Apple, Inc.", True, True)
    assert len(s["newClientTime"]) == 19 and ran == [t]


def test_the_states_are_written_before_the_trigger_runs(env, monkeypatch):
    order = []
    p, applied, ran = _setup(env, monkeypatch, [_Trigger()], record=FRESH)
    p._apply_device_states = lambda d, states: order.append("states") if any(s["key"] == "newClientMac" for s in states) else None
    import indigo
    indigo.trigger.execute = lambda t: order.append("trigger")
    p._parse_network_event(1, _connect_event())
    assert order == ["states", "trigger"]


def test_the_websocket_connect_message_is_a_second_way_in_and_is_only_reported_once(env, monkeypatch):
    p, applied, ran = _setup(env, monkeypatch, [_Trigger()], record=FRESH)
    p._maybe_auto_create_client = lambda *a, **k: None
    p._on_network_ws(1, {"meta": {"message": "sta:connect"}, "data": [{"mac": MAC, "essid": "Guest WiFi"}]})
    p._parse_network_event(1, _connect_event())                          # the event for the same connect
    p._on_network_ws(1, {"meta": {"message": "sta:connect"}, "data": [{"mac": MAC}]})   # and a reconnect
    assert len(ran) == 1 and sum(1 for a in applied if "newClientMac" in a) == 1


def test_all_four_connect_kinds_count_and_guest_connects_are_marked_guest(env, monkeypatch):
    for key, guest in (("EVT_WU_Connected", False), ("EVT_WG_Connected", True), ("EVT_LU_Connected", False), ("EVT_LG_Connected", True)):
        p, applied, ran = _setup(env, monkeypatch, [_Trigger()], record={"first_seen": int(time.time())})
        p._parse_network_event(1, _connect_event(key=key))
        assert _new_client_states(applied)["newClientIsGuest"] is guest, key


def test_other_events_do_not_announce_anything(env, monkeypatch):
    p, applied, ran = _setup(env, monkeypatch, [_Trigger()], record=FRESH)
    for key in ("EVT_WU_Disconnected", "EVT_WU_Roam", "EVT_AP_Lost_Contact", ""):
        p._parse_network_event(1, _connect_event(key=key))
    assert ran == [] and _new_client_states(applied) is None


def test_a_client_that_already_has_a_device_or_was_deleted_is_not_new(env, monkeypatch):
    p, applied, ran = _setup(env, monkeypatch, [_Trigger()], record=FRESH, clients={MAC: 77})
    fake_dev = FakeDevice(77, "Known client", {}, "clientDevice")
    sys_indigo = __import__("indigo")
    sys_indigo.devices.add(fake_dev)
    fake_dev.states = {}
    p._update_client_states = lambda *a, **k: None
    p._parse_network_event(1, _connect_event())
    assert ran == []
    p2, applied2, ran2 = _setup(env, monkeypatch, [_Trigger()], record=FRESH)
    p2.deleted_clients = {MAC}
    p2._parse_network_event(1, _connect_event())
    assert ran2 == []


# ------------------------------------------------------------------ which triggers want it
def test_by_default_only_a_device_new_to_the_network_is_reported(env, monkeypatch):
    old = dict(FRESH, first_seen=int(time.time()) - 86400 * 400)
    p, applied, ran = _setup(env, monkeypatch, [_Trigger(scope="new", name="new-only"), _Trigger(scope="any", name="any")], record=old)
    p._parse_network_event(1, _connect_event())
    assert [t.name for t in ran] == ["any"]
    assert _new_client_states(applied)["newClientIsNew"] is False          # the states are still written


def test_a_client_whose_first_seen_time_is_unknown_is_reported_rather_than_missed(env, monkeypatch):
    no_first_seen = {k: v for k, v in FRESH.items() if k != "first_seen"}
    for record, fails in ((no_first_seen, False), ({}, True)):
        p, applied, ran = _setup(env, monkeypatch, [_Trigger()], record=record, api_fails=fails)
        p._parse_network_event(1, _connect_event())
        assert len(ran) == 1 and _new_client_states(applied)["newClientIsNew"] is True


def test_the_network_filter_matches_part_of_an_ssid_or_a_network_name(env, monkeypatch):
    guest, work, by_net, none = _Trigger(network="guest", name="g"), _Trigger(network="Work", name="w"), _Trigger(network="GUESTS", name="n"), _Trigger(network="", name="x")
    p, applied, ran = _setup(env, monkeypatch, [guest, work, by_net, none], record=FRESH)
    p._parse_network_event(1, _connect_event())
    assert sorted(t.name for t in ran) == ["g", "n", "x"]


def test_guests_only_and_ignore_private_macs(env, monkeypatch):
    p, applied, ran = _setup(env, monkeypatch, [_Trigger(guest=True, name="guests")], record=dict(FRESH, is_guest=False))
    p._parse_network_event(1, _connect_event())
    assert ran == []                                                       # not a guest, so a guests-only trigger waits
    p, applied, ran = _setup(env, monkeypatch, [_Trigger(ignore_random=True, name="r"), _Trigger(name="plain")], record=dict(FRESH, mac=RANDOM_MAC))
    p._parse_network_event(1, _connect_event(mac=RANDOM_MAC))
    assert [t.name for t in ran] == ["plain"]


def test_a_trigger_can_name_one_controller_and_a_disabled_one_stays_quiet(env, monkeypatch):
    mine, other, off = _Trigger(device=str(CTRL), name="mine"), _Trigger(device="999", name="other"), _Trigger(enabled=False, name="off")
    p, applied, ran = _setup(env, monkeypatch, [mine, other, off], record=FRESH)
    p._parse_network_event(1, _connect_event())
    assert [t.name for t in ran] == ["mine"]


# ------------------------------------------------------------------ one at a time
def test_alerts_that_arrive_together_are_spaced_out(env, monkeypatch):
    p, applied, ran = _setup(env, monkeypatch, [_Trigger()], record=FRESH)
    for i in range(3):
        p._parse_network_event(1, _connect_event(mac=f"a4:10:00:00:00:{i + 10:02x}"))
    delays = [t.delay for t in _Timer.made]
    assert delays[0] == pytest.approx(0, abs=0.05)
    assert delays[1] == pytest.approx(plugin.NEW_CLIENT_SPACING_SEC, abs=0.1)
    assert delays[2] == pytest.approx(2 * plugin.NEW_CLIENT_SPACING_SEC, abs=0.1)


def test_a_failed_lookup_or_a_missing_controller_does_not_raise(env, monkeypatch):
    p, applied, ran = _setup(env, monkeypatch, [_Trigger()], api_fails=True)
    p._parse_network_event(1, _connect_event())
    assert len(ran) == 1
    p.controllers = {}
    p._parse_network_event(1, _connect_event(mac="a4:10:00:00:00:99"))      # unknown controller: nothing happens
    p._announce_new_client(1, "", event=None)
    p._announce_new_client(1, None, event=None)


def test_shutdown_cancels_alerts_that_have_not_fired_yet(env):
    p, fake = env
    class Pending:
        cancelled = False

        def cancel(self):
            self.cancelled = True

        def is_alive(self):
            return True
    pending = Pending()
    p._new_client_timers = {pending}
    p.polling_thread = None
    p.shutdown()
    assert pending.cancelled is True


# ------------------------------------------------------------------ the quarantine folder
def _folder_setup(env, auto_folder, general_folder="5", auto_create=True):
    p, fake = env
    fake.devices.folders = FakeFolders([FakeFolder(5, "General"), FakeFolder(9, "Quarantine")])
    props = {"createFolderId": general_folder, "autoCreateClients": auto_create}
    if auto_folder is not None:
        props["autoCreateFolderId"] = auto_folder
    fake.devices.add(FakeDevice(CTRL, "Controller", props, "unifiController"))
    p._debug = False
    p.controllers = {CTRL: {"device": fake.devices[CTRL], "clients": {}}}
    return p, fake


@pytest.mark.parametrize("setting,expected", [("same", 5), (None, 5), ("", 5), ("0", 0), ("9", 9), ("77", 0)])
def test_the_auto_create_folder_follows_its_own_setting(env, setting, expected):
    p, fake = _folder_setup(env, setting)
    assert p._auto_create_folder(CTRL) == expected


def test_an_auto_created_client_goes_to_the_quarantine_folder_and_bulk_discovery_does_not(env):
    p, fake = _folder_setup(env, "9")
    p._update_client_states = lambda *a, **k: None
    p._maybe_auto_create_client(CTRL, {"mac": MAC, "name": "Phone"}, MAC)
    assert fake.created[-1]["folder"] == 9 and fake.created[-1]["name"] == "Phone (UniFi Client)"
    p._create_client_device(CTRL, {"mac": "a4:10:00:00:00:77", "name": "Laptop"})          # what "Create All Clients" uses
    assert fake.created[-1]["folder"] == 5


def test_auto_create_still_does_nothing_unless_it_is_switched_on(env):
    p, fake = _folder_setup(env, "9", auto_create=False)
    p._maybe_auto_create_client(CTRL, {"mac": MAC, "name": "Phone"}, MAC)
    assert fake.created == []


def test_the_folder_menu_offers_same_top_level_and_every_folder(env):
    p, fake = env
    fake.devices.folders = FakeFolders([FakeFolder(9, "Quarantine"), FakeFolder(5, "General")])
    assert p.getAutoCreateFolderList() == [("same", "(same as Create in folder)"), ("0", "(top level)"), ("5", "General"), ("9", "Quarantine")]


# ------------------------------------------------------------------ buttons that don't block the dialog
class _Host:
    """Just enough of the plugin to run the background_button wrapper."""
    _run_button_in_background = plugin.Plugin._run_button_in_background
    _set_create_message = plugin.Plugin._set_create_message

    def __init__(self, work):
        self.logger, self.work, self._background_buttons = conftest._Logger(), work, True

    @plugin.background_button
    def createThingsDevices(self, valuesDict, typeId, devId):
        return self.work(valuesDict, typeId, devId)


def _wait(cond, seconds=3.0):
    end = time.time() + seconds
    while time.time() < end and not cond():
        time.sleep(0.01)
    return cond()


def test_a_button_returns_at_once_and_reports_when_it_finishes():
    release, started = threading.Event(), threading.Event()
    host = _Host(lambda vd, t, d: (started.set(), release.wait(3)))
    vd = {"createResult": ""}
    t0 = time.time()
    out = host.createThingsDevices(vd, "unifiController", 5)
    assert time.time() - t0 < 0.5 and out is vd                                # the dialog is not kept waiting
    assert "running in the background" in vd["createResult"] and started.wait(2)
    release.set()
    assert _wait(lambda: any("finished in" in m for m in host.logger.infos))
    assert any(m.startswith("Create things devices: finished in") for m in host.logger.infos)


def test_the_work_sees_a_copy_of_the_dialogs_values():
    seen = {}
    host = _Host(lambda vd, t, d: seen.update(vd=dict(vd), type=t, dev=d))
    host.createThingsDevices({"controllerId": "1", "createFolderId": "7"}, "unifiController", 42)
    assert _wait(lambda: "vd" in seen)
    assert seen["vd"] == {"controllerId": "1", "createFolderId": "7"} and (seen["type"], seen["dev"]) == ("unifiController", 42)


def test_a_failing_button_logs_an_error_and_can_be_run_again():
    calls = []
    def boom(vd, t, d):
        calls.append(1)
        raise RuntimeError("controller unreachable")
    host = _Host(boom)
    host.createThingsDevices({}, "x", 1)
    assert _wait(lambda: any("finished in" in m for m in host.logger.infos))
    assert any("controller unreachable" in m for m in host.logger.errors)
    host.createThingsDevices({}, "x", 1)
    assert _wait(lambda: len(calls) == 2)


def test_a_second_click_while_it_is_still_running_is_refused_politely():
    release = threading.Event()
    host = _Host(lambda vd, t, d: release.wait(3))
    host.createThingsDevices({}, "x", 1)
    vd = {"createResult": ""}
    host.createThingsDevices(vd, "x", 1)
    assert any("already running" in m for m in host.logger.warnings) and "already running" in vd["createResult"]
    release.set()
    assert _wait(lambda: any("finished in" in m for m in host.logger.infos))


def test_with_background_off_the_button_runs_inline_and_returns_the_handlers_answer():
    host = _Host(lambda vd, t, d: {"returned": True})
    host._background_buttons = False
    assert host.createThingsDevices({}, "x", 1) == {"returned": True}


@pytest.mark.parametrize("name", ["createCameraDevices", "createSensorDevices", "createNetworkDevices", "createPortDevices",
                                  "createAccessDoors", "createFanDevice", "createDrivePools", "createDriveDisks"])
def test_every_device_creating_button_is_non_blocking(name):
    assert hasattr(getattr(plugin.Plugin, name), "__wrapped__"), name


def test_buttons_that_are_quick_were_left_alone():
    for name in ("dumpNetworkDevicePayload", "dumpPortPayload", "dumpFirewallPolicyPayload"):
        assert not hasattr(getattr(plugin.Plugin, name), "__wrapped__"), name


# ------------------------------------------------------------------ the declarations
def test_the_trigger_is_declared_with_its_settings_and_methods_exist():
    root = ET.parse(SERVER / "Events.xml").getroot()
    ev = next(e for e in root.iter("Event") if e.get("id") == "newClientSeen")
    assert ev.find("Name").text == "Client: New Client Seen"
    assert {f.get("id") for f in ev.iter("Field")} >= {"device", "scope", "network", "guestOnly", "ignoreRandomised"}
    assert [o.get("value") for o in ev.iter("Option")] == ["new", "any"]
    for lst in ev.iter("List"):
        if lst.get("method"):
            assert hasattr(plugin.Plugin, lst.get("method"))


def test_the_controller_declares_the_new_client_states_and_the_folder_setting():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == "unifiController")
    declared = {s.get("id"): s.find("ValueType").text for s in dev.iter("State")}
    want = {"newClientName": "String", "newClientMac": "String", "newClientIp": "String", "newClientNetwork": "String",
            "newClientVendor": "String", "newClientTime": "String", "newClientIsGuest": "Boolean", "newClientIsNew": "Boolean"}
    for key, kind in want.items():
        assert declared.get(key) == kind, key
    assert declared["updateAvailable"] == "Boolean"                                 # existing states untouched
    fields = {f.get("id"): f for f in dev.iter("Field")}
    assert fields["autoCreateFolderId"].get("defaultValue") == "same"
    assert fields["autoCreateFolderId"].find("List").get("method") == "getAutoCreateFolderList"
    assert fields["autoCreateFolderId"].get("visibleBindingId") == "autoCreateClients"


def test_the_new_client_states_are_kept_out_of_the_sql_logger_by_default(env):
    p, fake = env
    dev = types.SimpleNamespace(deviceTypeId="unifiController", name="Controller", sharedProps={}, replaced=[])
    dev.replaceSharedPropsOnServer = lambda props: dev.replaced.append(dict(props))
    p._set_sql_ignore(dev)
    assert dev.replaced and "newClientMac" in dev.replaced[0]["sqlLoggerIgnoreStates"]
    assert set(dev.replaced[0]["sqlLoggerIgnoreStates"].split(",")) == {"newClientName", "newClientMac", "newClientIp", "newClientNetwork",
                                                                        "newClientVendor", "newClientTime", "newClientIsGuest", "newClientIsNew"}
