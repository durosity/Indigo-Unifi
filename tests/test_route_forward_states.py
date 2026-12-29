"""Traffic route and port forward devices: the descriptive states added in 3.12.34.

Neither record type carries hit counters (checked against real records from Network 11.2.51), so
these are descriptive only: what a port forward logs and who it accepts connections from, and who a
traffic route applies to and which domains it matches. The records below are real ones with the
domain, ids and LAN address replaced by invented values.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"

PORT_FORWARD = {
    "_id": "pf-screens", "external_id": "ext-1", "name": "Screens", "enabled": False, "log": True,
    "src": "any", "dst_port": "5900,2299", "destination_ip": "any", "fwd": "10.0.9.10",
    "fwd_port": "5900,2299", "proto": "tcp_udp", "pfwd_interface": "wan",
    "src_limiting_enabled": False, "site_id": "site-1",
}
ROUTE = {
    "_id": "rt-apple-tvs", "description": "Apple TVs Via VPN (US)",
    "domains": [{"domain": "stream.example.com", "port_ranges": [], "ports": []}],
    "enabled": False, "ip_addresses": [], "ip_ranges": [], "kill_switch_enabled": True,
    "matching_target": "DOMAIN", "network_id": "net-1", "next_hop": "", "regions": [],
    "target_devices": [{"type": "ALL_CLIENTS"}],
}


class _Api:
    def __init__(self, routes=None, forwards=None):
        self.routes = [ROUTE] if routes is None else routes
        self.forwards = [PORT_FORWARD] if forwards is None else forwards

    def get_firewall_policies(self):
        return []

    def get_traffic_routes(self):
        return self.routes

    def get_port_forwards(self):
        return self.forwards


def _setup(env, api=None):
    p, fake = env
    p._debug = False
    fake.devices.add(FakeDevice(40, "Route", {}, "trafficRoute"))
    fake.devices.add(FakeDevice(41, "Forward", {}, "portForward"))
    p.controllers = {1: {"network_api": api or _Api(), "traffic_routes": {"rt-apple-tvs": 40},
                         "port_forwards": {"pf-screens": 41}, "firewall_policies": {}}}
    applied = []
    p._apply_device_states = lambda dev, states: applied.append({s["key"]: s["value"] for s in states})
    return p, applied


# ------------------------------------------------------------------ port forward
def test_port_forward_states_from_a_real_record(env):
    p, applied = _setup(env)
    p._update_portforward_states(1, "pf-screens")
    s = applied[-1]
    assert s["forwardName"] == "Screens" and s["destinationIP"] == "10.0.9.10"
    assert s["destinationPort"] == "5900,2299" and s["forwardPort"] == "5900,2299" and s["protocol"] == "tcp_udp"
    assert s["loggingEnabled"] is True and s["sourceAddress"] == "any" and s["wanInterface"] == "wan"
    assert s["status"] == "disabled" and s["onOffState"] is False


def test_a_port_forward_missing_the_new_fields_still_updates(env):
    bare = {"_id": "pf-screens", "name": "Old", "enabled": True, "fwd": "10.0.9.10"}
    p, applied = _setup(env, _Api(forwards=[bare]))
    p._update_portforward_states(1, "pf-screens")
    s = applied[-1]
    assert (s["loggingEnabled"], s["sourceAddress"], s["wanInterface"]) == (False, "", "")
    assert s["status"] == "enabled"


def test_a_restricted_source_and_the_second_wan_are_reported(env):
    rule = dict(PORT_FORWARD, src="203.0.113.0/24", pfwd_interface="wan2", log=False)
    p, applied = _setup(env, _Api(forwards=[rule]))
    p._update_portforward_states(1, "pf-screens")
    s = applied[-1]
    assert (s["sourceAddress"], s["wanInterface"], s["loggingEnabled"]) == ("203.0.113.0/24", "wan2", False)


# ------------------------------------------------------------------ traffic route
def test_traffic_route_states_from_a_real_record(env):
    p, applied = _setup(env)
    p._update_trafficroute_states(1, "rt-apple-tvs")
    s = applied[-1]
    assert s["routeDescription"] == "Apple TVs Via VPN (US)" and s["matchingTarget"] == "DOMAIN"
    assert s["killSwitchEnabled"] is True
    assert s["targetType"] == "ALL_CLIENTS" and s["domains"] == "stream.example.com"
    assert s["status"] == "disabled" and s["onOffState"] is False


def test_a_route_with_no_domains_or_targets_does_not_break(env):
    bare = {"_id": "rt-apple-tvs", "description": "Bare", "enabled": True}
    p, applied = _setup(env, _Api(routes=[bare]))
    p._update_trafficroute_states(1, "rt-apple-tvs")
    assert (applied[-1]["targetType"], applied[-1]["domains"]) == ("", "")


def test_target_types_are_joined_without_repeats():
    f = plugin.Plugin._route_target_type
    assert f({"target_devices": [{"type": "CLIENT"}, {"type": "NETWORK"}, {"type": "CLIENT"}]}) == "CLIENT,NETWORK"
    assert f({"target_devices": []}) == "" and f({}) == "" and f({"target_devices": None}) == ""
    assert f({"target_devices": [None, "x", {"nope": 1}, {"type": "ALL_CLIENTS"}]}) == "ALL_CLIENTS"


def test_domains_are_listed_and_long_lists_are_summarised():
    f = plugin.Plugin._route_domains_text
    names = [f"d{i}.example.com" for i in range(12)]
    assert f({"domains": [{"domain": n} for n in names[:3]]}) == "d0.example.com, d1.example.com, d2.example.com"
    ten = f({"domains": [{"domain": n} for n in names[:10]]})
    assert "more" not in ten and ten.count(",") == 9                      # exactly ten: no suffix
    twelve = f({"domains": [{"domain": n} for n in names]})
    assert twelve.endswith("(+2 more)") and "d9.example.com" in twelve and "d10.example.com" not in twelve


def test_domain_entries_may_be_plain_strings_and_junk_is_ignored():
    f = plugin.Plugin._route_domains_text
    assert f({"domains": ["a.example.com", {"domain": "b.example.com"}, {"domain": ""}, None, {"x": 1}, "  "]}) \
        == "a.example.com, b.example.com"
    assert f({}) == "" and f({"domains": None}) == ""


def test_a_very_long_domain_list_is_cut_to_a_sane_length():
    long = [{"domain": "x" * 60 + f"{i}.example.com"} for i in range(10)]
    assert len(plugin.Plugin._route_domains_text({"domains": long})) <= 250


# ------------------------------------------------------------------ the periodic refresh reaches them
def test_the_periodic_refresh_fills_the_new_states(env):
    p, applied = _setup(env)
    p.logger.debug = lambda msg: None
    p._refresh_policy_devices(1, now=1000.0)
    keys = set().union(*applied)
    assert {"targetType", "domains", "loggingEnabled", "sourceAddress", "wanInterface"} <= keys


# ------------------------------------------------------------------ the declarations
def _declared(device_id):
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == device_id)
    return {s.get("id"): s.find("ValueType").text for s in dev.iter("State")}


def test_devices_xml_declares_the_new_states():
    route, forward = _declared("trafficRoute"), _declared("portForward")
    assert (route["targetType"], route["domains"]) == ("String", "String")
    assert (forward["loggingEnabled"], forward["sourceAddress"], forward["wanInterface"]) == ("Boolean", "String", "String")
    assert route["killSwitchEnabled"] == "Boolean" and forward["protocol"] == "String"   # existing ones untouched
