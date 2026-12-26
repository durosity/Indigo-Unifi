"""A dialog's controller menu, with one controller, and the firewall policy diagnostics.

A menu with a single entry is *shown* as selected, but nothing is stored unless the user changes
it - and with one controller there is nothing to change it to. Every list and button that read the
controller from the dialog therefore saw "no controller" for single-controller users. They now fall
back to the only controller, and the firewall policy list and its Dump button say what the controller
actually returned, so an empty list can be explained.
"""

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

POLICIES = [
    {"_id": "p1", "name": "Block IoT to LAN", "enabled": True, "index": 10000, "predefined": False},
    {"_id": "p2", "name": "Allow Return Traffic", "enabled": True, "index": 1, "predefined": True},
    {"_id": "p3", "name": "Allow DNS", "enabled": True, "index": 2, "predefined": True},
]


class _Api:
    site = "default"

    def __init__(self, policies=None, raw=None):
        self.policies, self.raw, self.requests = policies if policies is not None else POLICIES, raw, []

    def get_firewall_policies(self):
        return self.policies

    def _legacy_request(self, method, path):
        self.requests.append((method, path))
        return self.raw if self.raw is not None else self.policies


def _controllers(fake, n):
    return [fake.devices.add(FakeDevice(100 + i, f"Controller {i}", {}, "unifiController")) for i in range(n)]


def _plugin(env, n_controllers, api=None):
    p, fake = env
    _controllers(fake, n_controllers)
    p._debug = False
    p.controllers = {100: {"network_api": api or _Api()}}
    p.logger.warnings, p.logger.infos, p.logger.errors = [], [], []
    p.logger.debugs = []
    p.logger.debug = lambda msg: p.logger.debugs.append(msg)
    return p


# ------------------------------------------------------------------ the helper
def test_blank_controller_falls_back_to_the_only_controller(env):
    p = _plugin(env, 1)
    for blank in ({"controllerId": ""}, {}, None, {"controllerId": None}, {"controllerId": "0"}):
        assert p._dialog_controller_id(blank) == 100


def test_a_chosen_controller_always_wins(env):
    p = _plugin(env, 2)
    assert p._dialog_controller_id({"controllerId": "101"}) == 101
    p1 = _plugin(env, 1)
    assert p1._dialog_controller_id({"controllerId": "555"}) == 555


def test_a_blank_controller_with_several_is_not_guessed(env):
    p = _plugin(env, 2)
    assert p._dialog_controller_id({"controllerId": ""}) == 0


def test_an_action_dialog_device_id_still_takes_priority(env):
    p = _plugin(env, 1)
    assert p._dialog_controller_id({"controllerId": "1"}, 7) == 7


def test_junk_in_the_field_does_not_raise(env):
    p = _plugin(env, 1)
    assert p._dialog_controller_id({"controllerId": "abc"}) == 100


# ------------------------------------------------------------------ the firewall policy list
def test_the_policy_list_works_with_one_controller_and_a_blank_dialog_value(env):
    p = _plugin(env, 1)
    assert p.getFirewallPolicyList(valuesDict={"controllerId": ""}) == [("p1", "Block IoT to LAN")]


def test_the_policy_list_still_works_when_the_controller_is_chosen(env):
    p = _plugin(env, 2)
    assert p.getFirewallPolicyList(valuesDict={"controllerId": "100"}) == [("p1", "Block IoT to LAN")]


def test_the_policy_list_logs_what_the_controller_returned(env):
    p = _plugin(env, 1)
    p.getFirewallPolicyList(valuesDict={})
    assert any("returned 3 policies, 1 of them your own" in m for m in p.logger.debugs)


def test_an_empty_policy_list_says_why_in_the_debug_log(env):
    p = _plugin(env, 2)                                          # two controllers and none chosen
    out = p.getFirewallPolicyList(valuesDict={"controllerId": ""})
    assert out == [(plugin.LIST_ID_NONE, "(none found - pick the controller above first)")]
    assert any("no connected controller to ask" in m for m in p.logger.debugs)


def test_the_policy_list_logs_a_failed_request_even_without_debug_mode(env):
    api = _Api()
    api.get_firewall_policies = lambda: (_ for _ in ()).throw(RuntimeError("HTTP 500"))
    p = _plugin(env, 1, api)
    p.getFirewallPolicyList(valuesDict={})
    assert any("getFirewallPolicyList error: HTTP 500" in m for m in p.logger.debugs)


# ------------------------------------------------------------------ saving the dialog
def test_saving_with_one_controller_stores_it(env):
    p = _plugin(env, 1)
    vd = {"controllerId": "", "policyId": "p1"}
    ok, out = p.validateDeviceConfigUi(vd, "firewallPolicy", 0)[:2]
    assert ok and out["controllerId"] == "100"


def test_saving_with_several_controllers_does_not_invent_one(env):
    p = _plugin(env, 2)
    vd = {"controllerId": "", "policyId": "p1"}
    ok, out = p.validateDeviceConfigUi(vd, "firewallPolicy", 0)[:2]
    assert ok and out["controllerId"] == ""


def test_saving_never_overwrites_a_chosen_controller(env):
    p = _plugin(env, 1)
    ok, out = p.validateDeviceConfigUi({"controllerId": "555", "policyId": "p1"}, "firewallPolicy", 0)[:2]
    assert out["controllerId"] == "555"


def test_the_controller_dialog_itself_is_untouched(env):
    p = _plugin(env, 1)
    ok, out = p.validateDeviceConfigUi({"createResult": "x"}, "unifiController", 0)[:2]
    assert ok and "controllerId" not in out


# ------------------------------------------------------------------ the firewall Dump button
def test_dump_with_nothing_selected_reports_what_the_controller_returned(env):
    api = _Api()
    p = _plugin(env, 1, api)
    p.dumpFirewallPolicyPayload({"controllerId": "", "policyId": plugin.LIST_ID_NONE}, "firewallPolicy", 5)
    text = "\n".join(p.logger.infos)
    assert "returned 3 firewall policies: 1 of your own, 2 built-in" in text
    assert "Block IoT to LAN" in text and "index=10000" in text
    assert "Fields on a policy record: _id, enabled, index, name, predefined" in text
    assert p.logger.errors == []                                # no more "Policy not found (policyId=none)"
    assert api.requests == [("GET", "/proxy/network/v2/api/site/default/firewall-policies")]


def test_dump_with_only_built_in_policies_shows_a_sample(env):
    p = _plugin(env, 1, _Api(policies=POLICIES[1:]))
    p.dumpFirewallPolicyPayload({"policyId": ""}, "firewallPolicy", 5)
    text = "\n".join(p.logger.infos)
    assert "0 of your own, 2 built-in" in text and "A sample of the policies returned" in text


def test_dump_reports_an_answer_that_is_not_a_list(env):
    p = _plugin(env, 1, _Api(raw={"error": "Forbidden", "code": 403}))
    p.dumpFirewallPolicyPayload({"policyId": "none"}, "firewallPolicy", 5)
    assert len(p.logger.warnings) == 1
    assert "wasn't a list (dict)" in p.logger.warnings[0] and "Forbidden" in p.logger.warnings[0]


def test_dump_with_a_selected_policy_still_dumps_it(env):
    p = _plugin(env, 1)
    p.dumpFirewallPolicyPayload({"controllerId": "100", "policyId": "p1"}, "firewallPolicy", 5)
    text = "\n".join(p.logger.infos)
    assert "Raw firewall policy payload" in text and "Block IoT to LAN" in text


def test_dump_of_an_unknown_policy_still_says_not_found(env):
    p = _plugin(env, 1)
    p.dumpFirewallPolicyPayload({"controllerId": "100", "policyId": "zzz"}, "firewallPolicy", 5)
    assert any("Policy not found on controller (policyId=zzz)" in m for m in p.logger.errors)


def test_dump_works_for_a_single_controller_user_with_a_blank_dialog_value(env):
    p = _plugin(env, 1)
    p.dumpFirewallPolicyPayload({"controllerId": "", "policyId": "p1"}, "firewallPolicy", 5)
    assert p.logger.errors == [] and any("Raw firewall policy payload" in m for m in p.logger.infos)


# ------------------------------------------------------------------ the same situation elsewhere
def test_port_forward_and_traffic_route_dumps_say_to_pick_one_first(env):
    api = _Api()
    p = _plugin(env, 1, api)
    p.dumpPortForwardPayload({"controllerId": "", "forwardId": "none"}, "portForward", 5)
    p.dumpTrafficRoutePayload({"controllerId": "", "routeId": ""}, "trafficRoute", 5)
    assert len(p.logger.warnings) == 2
    assert "No port forward rule is selected" in p.logger.warnings[0]
    assert "No traffic route is selected" in p.logger.warnings[1]
    assert p.logger.errors == [] and api.requests == []          # nothing was asked of the controller
