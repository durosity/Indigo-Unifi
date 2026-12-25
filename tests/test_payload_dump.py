"""The debug dump of a controller payload must show EVERY top-level field.

It used to be cut at a fixed length, and a switch's long port_table meant the cut landed in the
middle of the ports - hiding every field after them (uplink, temperatures, client counts, power
budget ...), which are exactly the fields needed to see what a device reports.
"""

import json

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice


def _switch_payload(ports=8):
    return {
        "mac": "60:22:32:31:fc:79", "type": "usw", "model": "USMINI", "name": "USW Flex Mini (Rack)",
        "state": 1, "version": "2.1.6.762",
        "port_overrides": [{"port_idx": i, "name": f"Port {i}"} for i in range(1, 4)],
        "port_table": [{"port_idx": i, "speed": 1000, "poe_power": "0.00", "padding": "x" * 300}
                       for i in range(1, ports + 1)],
        "general_temperature": 41, "num_sta": 7, "uplink": {"speed": 1000, "port_idx": 5},
        "total_max_power": 0,
    }


def test_long_lists_are_cut_to_the_first_entry_and_a_count():
    out = plugin.Plugin._summarise_payload(_switch_payload())
    assert out["port_table"][0]["port_idx"] == 1
    assert out["port_table"][1] == "... and 7 more (8 in total)"
    assert len(out["port_table"]) == 2
    assert out["port_overrides"][1] == "... and 2 more (3 in total)"


def test_fields_after_the_long_lists_survive_and_keep_their_order():
    payload = _switch_payload()
    out = plugin.Plugin._summarise_payload(payload)
    for key in ("general_temperature", "num_sta", "uplink", "total_max_power"):
        assert out[key] == payload[key]
    assert list(out) == list(payload)


def test_short_lists_and_scalars_are_left_alone_and_the_input_is_not_modified():
    payload = {"a": [1], "b": [], "c": "x", "d": {"k": [1, 2, 3]}, "e": [1, 2]}
    before = json.dumps(payload)
    out = plugin.Plugin._summarise_payload(payload)
    assert out["a"] == [1] and out["b"] == [] and out["c"] == "x"
    assert out["d"] == {"k": [1, 2, 3]}                       # only top-level lists are cut
    assert out["e"] == [1, "... and 1 more (2 in total)"]
    assert json.dumps(payload) == before


def test_a_payload_that_is_not_a_dict_is_returned_unchanged():
    assert plugin.Plugin._summarise_payload("odd") == "odd"
    assert plugin.Plugin._summarise_payload(None) is None


class _AllStates(dict):
    def __contains__(self, k):
        return True


class _Rec:
    def __init__(self):
        self.debug_lines = []

    def debug(self, m): self.debug_lines.append(m)
    def info(self, m): pass
    def warning(self, m): pass
    def error(self, m): pass


def test_the_logged_dump_of_a_switch_shows_the_fields_that_used_to_be_cut_off(env):
    p, fake = env
    dev = fake.devices.add(FakeDevice(5, "USW Flex Mini (Rack)", type_id="networkDevice"))
    dev.states = _AllStates()
    dev.updateStatesOnServer = lambda changed: None
    p._debug, p.logger = True, _Rec()
    p.controllers = {1: {"network_devices": {"60:22:32:31:fc:79": 5}}}
    p._fire_trigger = lambda *a, **k: None
    p._apply_netdev_state(1, "60:22:32:31:fc:79", _switch_payload(ports=48))
    dump = next(m for m in p.logger.debug_lines if "Network raw device payload" in m)
    assert "general_temperature" in dump and "total_max_power" in dump and "uplink" in dump
    assert "truncated" not in dump
    assert dump.count('"port_idx"') < 6                       # 48 ports were summarised, not dumped
