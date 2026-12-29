"""Firewall policy devices: hit counts that stay current, the extra states, the "Was Hit" trigger.

Policy, traffic route and port forward devices used to be written only when the device started or
was switched from Indigo, so a policy's hit count froze at plugin start (and a policy changed in the
UniFi app was never noticed). They are now refreshed about once a minute, one request per kind.

The record below is a real firewall policy as Network 11.2.51 returns it, with the MAC addresses and
zone ids replaced by invented ones.
"""

import json
import types
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
LAST_HIT_MS = 1798282517217

POLICY = {
    "_id": "pol-block-internet",
    "action": "BLOCK",
    "connection_state_type": "ALL",
    "connection_states": [],
    "create_allow_respond": False,
    "destination": {"match_opposite_ports": False, "matching_target": "ANY", "port_matching_type": "ANY",
                    "zone_id": "zone-external"},
    "enabled": True,
    "hits": 126749,
    "icmp_typename": "ANY",
    "icmp_v6_typename": "ANY",
    "index": 10000,
    "ip_version": "BOTH",
    "last_hit": LAST_HIT_MS,
    "logging": False,
    "match_ip_sec": False,
    "match_opposite_protocol": False,
    "name": "Block Internet",
    "predefined": False,
    "protocol": "all",
    "report_flow": True,
    "report_flow_supported": True,
    "schedule": {"mode": "ALWAYS", "repeat_on_days": [], "time_all_day": False},
    "source": {"client_macs": ["aa:00:00:00:00:01", "aa:00:00:00:00:02", "aa:00:00:00:00:03", "aa:00:00:00:00:04"],
               "match_opposite_ports": False, "matching_target": "CLIENT", "matching_target_type": "SPECIFIC",
               "port_matching_type": "ANY", "zone_id": "zone-internal"},
}


def _policy(**changes):
    p = json.loads(json.dumps(POLICY))
    p.update(changes)
    return p


class _Api:
    def __init__(self, policies=None, routes=None, forwards=None):
        self.policies = [POLICY] if policies is None else policies
        self.routes = routes or []
        self.forwards = forwards or []
        self.calls = []

    def get_firewall_policies(self):
        self.calls.append("policies")
        return self.policies

    def get_traffic_routes(self):
        self.calls.append("routes")
        return self.routes

    def get_port_forwards(self):
        self.calls.append("forwards")
        return self.forwards


class _Trigger:
    def __init__(self, device="any", min_hits=None, enabled=True, name="t"):
        self.pluginTypeId, self.enabled, self.name = "firewallPolicyHit", enabled, name
        self.pluginProps = {"device": device}
        if min_hits is not None:
            self.pluginProps["minHits"] = min_hits


def _setup(env, api=None, triggers=()):
    p, fake = env
    p._debug = False
    api = api or _Api()
    fake.devices.add(FakeDevice(21, "Block Internet", {"policyId": "pol-block-internet"}, "firewallPolicy"))
    p.controllers = {1: {"network_api": api, "firewall_policies": {"pol-block-internet": 21},
                         "traffic_routes": {}, "port_forwards": {}}}
    applied, ran = [], []
    p._apply_device_states = lambda dev, states: applied.append({s["key"]: s["value"] for s in states})
    fake.triggers = types.SimpleNamespace(iter=lambda f: list(triggers))
    fake.trigger = types.SimpleNamespace(execute=lambda t: ran.append(t))
    p.logger.debugs = []
    p.logger.debug = lambda msg: p.logger.debugs.append(msg)
    return p, api, applied, ran


# ------------------------------------------------------------------ the states
def test_every_state_comes_from_the_real_record(env):
    p, api, applied, _ = _setup(env)
    p._update_firewallpolicy_states(1, "pol-block-internet")
    s = applied[-1]
    assert s["policyName"] == "Block Internet" and s["action"] == "BLOCK"
    assert s["hits"] == 126749 and s["hitsSinceLastCheck"] == 0
    assert s["lastHit"] == datetime.fromtimestamp(LAST_HIT_MS / 1000).strftime("%Y-%m-%d %H:%M:%S")
    assert s["lastHitEpoch"] == 1798282517
    assert s["policyIndex"] == 10000
    assert (s["sourceType"], s["sourceCount"]) == ("CLIENT", 4)
    assert (s["protocol"], s["ipVersion"], s["scheduleMode"]) == ("all", "BOTH", "ALWAYS")
    assert s["loggingEnabled"] is False and s["status"] == "enabled" and s["onOffState"] is True


def test_a_policy_that_has_never_been_hit_or_lacks_fields_does_not_break(env):
    bare = {"_id": "pol-block-internet", "name": "Bare", "enabled": False}
    p, api, applied, _ = _setup(env, _Api([bare]))
    p._update_firewallpolicy_states(1, "pol-block-internet")
    s = applied[-1]
    assert s["hits"] == 0 and s["lastHit"] == "" and s["lastHitEpoch"] == 0
    assert s["sourceType"] == "" and s["sourceCount"] == 0 and s["scheduleMode"] == "" and s["policyIndex"] == 0
    assert s["status"] == "disabled" and s["onOffState"] is False


FAMILY_POLICY = {   # a real policy from another user's controller: network source, app-category destination, never hit
    "_id": "pol-block-internet", "action": "BLOCK", "description": "Down 10pm to 7am",
    "destination": {"app_category_ids": [0, 4, 8, 24], "matching_target": "APP_CATEGORY", "zone_id": "z-ext"},
    "enabled": False, "index": 10000, "ip_version": "BOTH", "logging": False, "name": "Kids Downtime (Family Network)",
    "predefined": False, "protocol": "all", "schedule": {"mode": "ALWAYS"},
    "source": {"match_mac": False, "matching_target": "NETWORK", "network_ids": ["net-family"], "zone_id": "z-int"},
}


def test_a_network_source_counts_networks_and_the_destination_type_is_reported(env):
    p, api, applied, _ = _setup(env, _Api([FAMILY_POLICY]))
    p._update_firewallpolicy_states(1, "pol-block-internet")
    s = applied[-1]
    assert (s["sourceType"], s["sourceCount"], s["destinationType"]) == ("NETWORK", 1, "APP_CATEGORY")
    assert s["hits"] == 0 and s["lastHit"] == "" and s["lastHitEpoch"] == 0          # a rule that has never been hit
    assert s["status"] == "disabled" and s["scheduleMode"] == "ALWAYS" and s["policyIndex"] == 10000


def test_a_destination_of_any_is_reported_as_any(env):
    p, api, applied, _ = _setup(env)
    p._update_firewallpolicy_states(1, "pol-block-internet")
    assert applied[-1]["destinationType"] == "ANY"


def test_a_source_type_the_plugin_does_not_know_counts_zero(env):
    odd = _policy(source={"matching_target": "REGION", "regions": ["GB", "FR"], "zone_id": "z"})
    p, api, applied, _ = _setup(env, _Api([odd]))
    p._update_firewallpolicy_states(1, "pol-block-internet")
    assert (applied[-1]["sourceType"], applied[-1]["sourceCount"]) == ("REGION", 0)


def test_a_non_client_source_has_no_device_count(env):
    anyone = _policy(source={"matching_target": "ANY", "zone_id": "zone-internal"})
    p, api, applied, _ = _setup(env, _Api([anyone]))
    p._update_firewallpolicy_states(1, "pol-block-internet")
    assert (applied[-1]["sourceType"], applied[-1]["sourceCount"]) == ("ANY", 0)


def test_a_policy_list_passed_in_means_no_request(env):
    p, api, applied, _ = _setup(env)
    p._update_firewallpolicy_states(1, "pol-block-internet", [POLICY])
    assert api.calls == [] and applied


def test_a_deleted_policy_says_so(env):
    p, api, applied, _ = _setup(env, _Api([]))
    p._update_firewallpolicy_states(1, "pol-block-internet")
    assert applied[-1] == {"status": "Error: Policy not found (deleted?)"}


# ------------------------------------------------------------------ hits since the last check
def test_new_hits_are_the_difference_since_the_previous_look(env):
    p, api, applied, _ = _setup(env)
    p._update_firewallpolicy_states(1, "pol-block-internet")                 # first look: 0
    p._update_firewallpolicy_states(1, "pol-block-internet", [_policy(hits=126800)])
    p._update_firewallpolicy_states(1, "pol-block-internet", [_policy(hits=126800)])
    assert [a["hitsSinceLastCheck"] for a in applied] == [0, 51, 0]


def test_a_counter_that_went_down_was_reset_so_all_of_it_is_new(env):
    p, api, applied, _ = _setup(env)
    p._update_firewallpolicy_states(1, "pol-block-internet")
    p._update_firewallpolicy_states(1, "pol-block-internet", [_policy(hits=7)])
    assert applied[-1]["hitsSinceLastCheck"] == 7


# ------------------------------------------------------------------ the trigger
def test_no_trigger_on_the_first_look_but_one_when_the_rule_is_hit(env):
    t = _Trigger()
    p, api, applied, ran = _setup(env, triggers=[t])
    p._update_firewallpolicy_states(1, "pol-block-internet")
    assert ran == []                                                         # nothing to compare with yet
    p._update_firewallpolicy_states(1, "pol-block-internet", [_policy(hits=126750)])
    assert ran == [t]
    p._update_firewallpolicy_states(1, "pol-block-internet", [_policy(hits=126750)])
    assert ran == [t]                                                        # no new hits, no new firing


def test_the_minimum_new_hits_setting_is_honoured(env):
    few, many = _Trigger(min_hits="1", name="few"), _Trigger(min_hits="100", name="many")
    p, api, applied, ran = _setup(env, triggers=[few, many])
    p._update_firewallpolicy_states(1, "pol-block-internet")
    p._update_firewallpolicy_states(1, "pol-block-internet", [_policy(hits=126799)])    # 50 new
    assert ran == [few]
    p._update_firewallpolicy_states(1, "pol-block-internet", [_policy(hits=126999)])    # 200 new
    assert ran == [few, few, many]


def test_the_trigger_can_name_one_policy_and_a_disabled_trigger_stays_quiet(env):
    mine, other, off = _Trigger(device="21"), _Trigger(device="999"), _Trigger(enabled=False)
    p, api, applied, ran = _setup(env, triggers=[mine, other, off])
    p._update_firewallpolicy_states(1, "pol-block-internet")
    p._update_firewallpolicy_states(1, "pol-block-internet", [_policy(hits=126750)])
    assert ran == [mine]


def test_a_blank_or_bad_minimum_means_one(env):
    for raw, want in (("", 1), ("abc", 1), ("0", 1), ("5", 5), (" 7 ", 7), (None, 1)):
        t = _Trigger(min_hits=raw if raw is not None else None)
        if raw is None:
            t.pluginProps.pop("minHits", None)
        assert plugin.Plugin._trigger_min_hits(t) == want, raw


def test_other_triggers_still_fire_without_a_condition(env):
    p, fake = env
    p._debug = False
    t = types.SimpleNamespace(pluginTypeId="motionDetected", enabled=True, name="m", pluginProps={"device": ""})
    ran = []
    fake.triggers = types.SimpleNamespace(iter=lambda f: [t])
    fake.trigger = types.SimpleNamespace(execute=lambda x: ran.append(x))
    p._fire_trigger("motionDetected", FakeDevice(5, "Cam", type_id="protectCamera"))
    assert ran == [t]


def test_the_trigger_dialog_validates_the_minimum(env):
    p, fake = env
    for good in ("1", "25", " 3 ", ""):
        assert p.validateEventConfigUi({"minHits": good}, "firewallPolicyHit", 0) == (True, {"minHits": good})
    for bad in ("0", "-2", "abc", "1.5"):
        ok, vd, errors = p.validateEventConfigUi({"minHits": bad}, "firewallPolicyHit", 0)
        assert ok is False and "minHits" in errors
    assert p.validateEventConfigUi({"minHits": "abc"}, "motionDetected", 0)[0] is True    # other events untouched


def test_the_trigger_device_list_offers_any_and_each_policy(env):
    p, fake = env
    fake.devices.add(FakeDevice(21, "Block Internet", {}, "firewallPolicy"))
    out = p.getFirewallPolicyDeviceList()
    assert out[0] == (plugin.LIST_ID_ANY, "Any Firewall Policy") and ("21", "Block Internet") in out


# ------------------------------------------------------------------ the periodic refresh
def _devices_of_every_kind(env, n_policies=3):
    p, fake = env
    p._debug = False
    api = _Api(policies=[_policy(_id=f"pol{i}") for i in range(n_policies)],
               routes=[{"_id": "rt1", "description": "VPN", "enabled": True}],
               forwards=[{"_id": "pf1", "name": "Plex", "enabled": True, "dst_port": 32400}])
    for i in range(n_policies):
        fake.devices.add(FakeDevice(30 + i, f"Policy {i}", {}, "firewallPolicy"))
    fake.devices.add(FakeDevice(40, "Route", {}, "trafficRoute"))
    fake.devices.add(FakeDevice(41, "Forward", {}, "portForward"))
    p.controllers = {1: {"network_api": api,
                         "firewall_policies": {f"pol{i}": 30 + i for i in range(n_policies)},
                         "traffic_routes": {"rt1": 40}, "port_forwards": {"pf1": 41}}}
    seen = []
    p._apply_device_states = lambda dev, states: seen.append((dev.id, {s["key"]: s["value"] for s in states}))
    p.logger.debug = lambda msg: None
    return p, api, seen


def test_one_request_per_kind_however_many_devices(env):
    p, api, seen = _devices_of_every_kind(env, n_policies=3)
    p._refresh_policy_devices(1, now=1000.0)
    assert sorted(api.calls) == ["forwards", "policies", "routes"]            # 3 policy devices, 1 request
    assert sorted(i for i, _ in seen) == [30, 31, 32, 40, 41]
    assert dict(seen)[41]["destinationPort"] == "32400"


def test_the_refresh_waits_for_its_interval(env):
    p, api, seen = _devices_of_every_kind(env)
    p._refresh_policy_devices(1, now=1000.0)
    n = len(api.calls)
    p._refresh_policy_devices(1, now=1000.0 + plugin.POLICY_REFRESH_SEC - 1)
    assert len(api.calls) == n                                                # too soon
    p._refresh_policy_devices(1, now=1000.0 + plugin.POLICY_REFRESH_SEC)
    assert len(api.calls) == 2 * n                                            # due again


def test_no_devices_means_no_requests_at_all(env):
    p, fake = env
    p._debug = False
    api = _Api()
    p.controllers = {1: {"network_api": api, "firewall_policies": {}, "traffic_routes": {}, "port_forwards": {}}}
    p._refresh_policy_devices(1, now=1000.0)
    assert api.calls == []


def test_a_controller_without_the_network_api_is_skipped(env):
    p, fake = env
    p.controllers = {1: {"firewall_policies": {"x": 1}}}
    p._refresh_policy_devices(1, now=1000.0)                                  # no error
    p._refresh_policy_devices(99, now=1000.0)                                 # unknown controller: no error


def test_one_kind_failing_does_not_stop_the_others(env):
    p, api, seen = _devices_of_every_kind(env)
    api.get_traffic_routes = lambda: (_ for _ in ()).throw(RuntimeError("HTTP 500"))
    p._refresh_policy_devices(1, now=1000.0)
    assert {i for i, _ in seen} == {30, 31, 32, 41}                           # routes skipped, the rest updated


def test_a_failing_device_update_does_not_stop_the_rest(env):
    p, api, seen = _devices_of_every_kind(env)
    real = p._update_firewallpolicy_states
    p._update_firewallpolicy_states = lambda cid, pid, items=None: (_ for _ in ()).throw(ValueError("x")) if pid == "pol0" else real(cid, pid, items)
    p._refresh_policy_devices(1, now=1000.0)
    assert {30, 31, 32, 40, 41} - {i for i, _ in seen} == {30}


def test_the_poll_loop_runs_the_refresh_every_tick(env):
    p, fake = env
    p._debug = False
    now = 5000.0
    p.controllers = {1: {"stats_interval_sec": 300, "sanity_interval_sec": 900,
                         "last_stats_at": now, "last_sanity_at": now}}
    calls = []
    p._maybe_retry_services = lambda cid, n: None
    p._refresh_policy_devices = lambda cid, n: calls.append((cid, n))
    p._poll_controller(1, now)
    assert calls == [(1, now)]


def test_a_refresh_that_raises_cannot_break_the_poll_loop(env):
    p, fake = env
    p._debug = False
    now = 5000.0
    p.controllers = {1: {"stats_interval_sec": 300, "sanity_interval_sec": 900,
                         "last_stats_at": now, "last_sanity_at": now}}
    p._maybe_retry_services = lambda cid, n: None
    p._refresh_policy_devices = lambda cid, n: (_ for _ in ()).throw(RuntimeError("boom"))
    p.logger.debug = lambda msg: None
    p._poll_controller(1, now)                                                # must not raise


def test_traffic_route_and_port_forward_take_a_list_too(env):
    p, api, seen = _devices_of_every_kind(env)
    api.calls.clear()
    p._update_trafficroute_states(1, "rt1", [{"_id": "rt1", "description": "VPN", "enabled": False}])
    p._update_portforward_states(1, "pf1", [{"_id": "pf1", "name": "Plex", "enabled": False}])
    assert api.calls == [] and [s["status"] for _, s in seen] == ["disabled", "disabled"]


# ------------------------------------------------------------------ SQL Logger default
class _SharedDev(FakeDevice):
    def __init__(self, type_id, shared=None):
        super().__init__(50, "Dev", {}, type_id)
        self.sharedProps, self.replaced = dict(shared or {}), []

    def replaceSharedPropsOnServer(self, props):
        self.replaced.append(dict(props))
        self.sharedProps = dict(props)


def test_counters_are_kept_out_of_the_sql_logger_by_default(env):
    p, fake = env
    dev = _SharedDev("firewallPolicy")
    p._set_sql_ignore(dev)
    assert dev.sharedProps["sqlLoggerIgnoreStates"] == "hits,hitsSinceLastCheck,lastHit,lastHitEpoch"
    p._set_sql_ignore(dev)
    assert len(dev.replaced) == 1                                             # set once, not every start


def test_a_choice_the_user_already_made_is_never_overridden(env):
    p, fake = env
    dev = _SharedDev("firewallPolicy", {"sqlLoggerIgnoreStates": "status"})
    p._set_sql_ignore(dev)
    assert dev.replaced == [] and dev.sharedProps["sqlLoggerIgnoreStates"] == "status"


def test_other_device_types_and_odd_devices_are_left_alone(env):
    p, fake = env
    cam = _SharedDev("protectCamera")
    p._set_sql_ignore(cam)
    assert cam.replaced == []
    p._set_sql_ignore(FakeDevice(51, "No shared props", {}, "firewallPolicy"))  # no sharedProps: must not raise


# ------------------------------------------------------------------ the declarations
def test_devices_xml_declares_every_state_the_updater_writes():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == "firewallPolicy")
    declared = {s.get("id"): s.find("ValueType").text for s in dev.iter("State")}
    for key, kind in {"hits": "Number", "hitsSinceLastCheck": "Number", "lastHit": "String", "lastHitEpoch": "Number",
                      "policyIndex": "Number", "sourceType": "String", "sourceCount": "Number", "protocol": "String",
                      "ipVersion": "String", "loggingEnabled": "Boolean", "scheduleMode": "String",
                      "destinationType": "String", "policyName": "String", "action": "String", "status": "String"}.items():
        assert declared.get(key) == kind, key


def test_events_xml_declares_the_trigger_and_its_callbacks_exist():
    root = ET.parse(SERVER / "Events.xml").getroot()
    ev = next(e for e in root.iter("Event") if e.get("id") == "firewallPolicyHit")
    assert ev.find("Name").text == "Firewall Policy: Was Hit"
    assert {f.get("id") for f in ev.iter("Field")} >= {"device", "minHits"}
    for lst in ev.iter("List"):
        assert hasattr(plugin.Plugin, lst.get("method"))
