"""Network devices: switch details, and where every device plugs in.

Before this, a switch had only two of its states filled (port count and a PoE total); client counts,
satisfaction and temperature read 0 although the controller reports them, and nothing said where a
switch, access point or the LTE unit plugs in. The values below are real, taken from a 48-port PoE
switch, an aggregation switch and a Flex Mini, with MAC addresses and serial numbers replaced.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
MAC, PARENT_MAC = "aa:00:00:00:00:10", "aa:00:00:00:00:01"


def _ports(up_flags, poe):
    return [{"port_idx": i + 1, "up": u, "poe_power": w, "poe_enable": w != "0.00", "is_uplink": False}
            for i, (u, w) in enumerate(zip(up_flags, poe))]


POE_SWITCH = {
    "type": "usw", "name": "Rack Switch", "model": "US48P500", "mac": MAC, "state": 1, "serial": "SERIAL-POE-1",
    "num_sta": 24, "user-num_sta": 24, "guest-num_sta": 0, "satisfaction": 93,
    "has_temperature": True, "general_temperature": 56, "has_fan": True, "fan_level": 50, "overheating": False,
    "total_max_power": 436, "total_used_power": 74.65,
    "system-stats": {"cpu": "72.7", "mem": "40.1", "uptime": "1234567"},
    "port_table": _ports([True, False, True, True], ["11.03", "0.00", "63.62", "0.00"]),
    "uplink": {"type": "wire", "speed": 10000, "uplink_remote_port": 7, "uplink_mac": PARENT_MAC,
               "media": "SFP+", "up": True, "port_idx": 49},
}
AGGREGATION = {
    "type": "usw", "name": "USW Aggregation", "model": "USL8A", "mac": MAC, "state": 1, "serial": "SERIAL-AGG-1",
    "num_sta": 2, "user-num_sta": 2, "guest-num_sta": 0, "satisfaction": 100,
    "has_temperature": False, "has_fan": False, "overheating": False, "total_max_power": 0,
    "system-stats": {"cpu": "15.6", "mem": "30.0", "uptime": "999"},
    "port_table": _ports([True, True, False, False], ["0.00"] * 4),
    "uplink": {"type": "wire", "speed": 10000, "uplink_remote_port": 11, "uplink_mac": PARENT_MAC, "media": "SFP+"},
}
FLEX_MINI = {
    "type": "usw", "name": "USW Flex Mini (Rack)", "model": "USMINI", "mac": MAC, "state": 1, "serial": "SERIAL-MINI-1",
    "num_sta": 0, "user-num_sta": 0, "guest-num_sta": 0, "satisfaction": -1,
    "has_temperature": False, "has_fan": False, "overheating": False,
    "system-stats": {"cpu": "5.0", "mem": "50.0"},
    "port_table": _ports([True, True, False, False, False], ["0.00"] * 5),
    "uplink": {"type": "wire", "speed": 1000, "uplink_remote_port": 46, "uplink_mac": PARENT_MAC, "media": "GE", "up": True},
}
ACCESS_POINT = {
    "type": "uap", "name": "Landing U7 Pro", "model": "U7PRO", "mac": MAC, "state": 1, "serial": "SERIAL-AP-1",
    "num_sta": 16, "user-num_sta": 15, "guest-num_sta": 1, "satisfaction": 98, "radio_table": [],
    "system-stats": {"cpu": "10", "mem": "40", "temps": [48.5]},
    "uplink": {"type": "wire", "speed": 1000, "uplink_remote_port": 23, "uplink_mac": PARENT_MAC, "up": True},
}
GATEWAY = {"type": "udm", "name": "Gateway", "model": "UDMPRO", "mac": MAC, "state": 1, "serial": "SERIAL-GW-1",
           "system-stats": {"cpu": "20", "mem": "60"}}


class _States(dict):
    pass


def _setup(env, parent_named="USW Aggregation"):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(FakeDevice(5, "• Network - Device", {}, "networkDevice"))
    dev.states = _States()
    mapping = {MAC: 5}
    if parent_named is not None:
        parent = fake.devices.add(FakeDevice(6, "• Network - Parent", {}, "networkDevice"))
        parent.states = _States(deviceName=parent_named)
        mapping[PARENT_MAC] = 6
    p.controllers = {1: {"network_devices": mapping}}
    raw = []
    p._apply_device_states = lambda d, states: raw.append(list(states))
    p._fire_trigger = lambda *a, **k: None
    return p, raw


def _states(env, payload, **kw):
    p, raw = _setup(env, **kw)
    p._apply_netdev_state(1, MAC, payload)
    return {s["key"]: s["value"] for s in raw[-1]}, raw[-1]


# ------------------------------------------------------------------ a PoE switch
def test_a_poe_switch_gets_its_details(env):
    s, _ = _states(env, POE_SWITCH)
    assert (s["connectedClients"], s["userClients"], s["guestClients"]) == (24, 24, 0)
    assert s["satisfaction"] == 93
    assert s["temperature"] == 56.0
    assert s["fanLevel"] == 50 and s["overheating"] is False
    assert s["poeBudgetWatts"] == 436.0 and s["poeConsumption"] == 74.65
    assert s["poeUsagePercent"] == pytest.approx(17.1, abs=0.05)
    assert s["portsUp"] == 3 and s["portCount"] == 4
    assert s["serialNumber"] == "SERIAL-POE-1"


def test_the_states_a_switch_already_had_are_unchanged(env):
    s, _ = _states(env, POE_SWITCH)
    assert (s["status"], s["model"], s["deviceType"], s["cpuUsage"], s["memoryUsage"]) == ("online", "US48P500", "usw", 72.7, 40.1)


# ------------------------------------------------------------------ a switch without PoE, fan or sensor
def test_a_switch_with_no_poe_or_fan_reports_zeros(env):
    s, _ = _states(env, AGGREGATION)
    assert (s["poeBudgetWatts"], s["poeUsagePercent"], s["fanLevel"], s["overheating"]) == (0.0, 0, 0, False)
    assert s["portsUp"] == 2 and s["connectedClients"] == 2 and s["satisfaction"] == 100
    assert "temperature" not in s                                   # no sensor, so nothing is made up


def test_satisfaction_of_minus_one_means_no_data_and_is_not_written(env):
    s, _ = _states(env, FLEX_MINI)
    assert "satisfaction" not in s and s["connectedClients"] == 0


def test_a_temperature_the_system_stats_already_gave_is_not_overridden(env):
    sw = dict(POE_SWITCH, **{"system-stats": {"cpu": "1", "mem": "2", "temps": [61.0]}})
    s, raw = _states(env, sw)
    assert s["temperature"] == 61.0
    assert sum(1 for x in raw if x["key"] == "temperature") == 1


def test_temperature_needs_the_sensor_flag_and_a_number(env):
    for sw in (dict(POE_SWITCH, has_temperature=False), dict(POE_SWITCH, general_temperature="hot"),
               {k: v for k, v in POE_SWITCH.items() if k != "general_temperature"}):
        s, _ = _states(env, sw)
        assert "temperature" not in s


# ------------------------------------------------------------------ the uplink
def test_the_uplink_names_the_device_it_plugs_into(env):
    s, _ = _states(env, POE_SWITCH)
    assert s["uplinkDevice"] == "USW Aggregation" and s["uplinkPort"] == 7
    assert s["uplinkSpeedMbps"] == 10000 and s["uplinkMedia"] == "SFP+" and s["uplinkUp"] is True


def test_the_name_in_the_controllers_record_is_used_even_before_the_other_device_is_linked(env):
    """Found live: on the first update after a start the parent had not been linked yet, so a MAC showed."""
    named = dict(POE_SWITCH, uplink=dict(POE_SWITCH["uplink"], uplink_device_name="Rack Switch"))
    s, _ = _states(env, named, parent_named=None)
    assert s["uplinkDevice"] == "Rack Switch"


def test_the_controllers_name_wins_over_the_indigo_device_name(env):
    named = dict(POE_SWITCH, uplink=dict(POE_SWITCH["uplink"], uplink_device_name="Name From Controller"))
    s, _ = _states(env, named, parent_named="Name From Indigo")
    assert s["uplinkDevice"] == "Name From Controller"


def test_the_parent_device_record_is_the_second_source_of_the_name(env):
    named = dict(POE_SWITCH, parent_device={"name": "Parent From Record", "mac": PARENT_MAC, "port": 7})
    s, _ = _states(env, named, parent_named=None)
    assert s["uplinkDevice"] == "Parent From Record"
    s, _ = _states(env, dict(POE_SWITCH, parent_device="not a dict"), parent_named=None)
    assert s["uplinkDevice"] == PARENT_MAC


def test_an_uplink_to_an_unlinked_device_shows_its_mac(env):
    s, _ = _states(env, POE_SWITCH, parent_named=None)
    assert s["uplinkDevice"] == PARENT_MAC


def test_a_missing_up_flag_means_up_and_a_false_one_means_down(env):
    s, _ = _states(env, AGGREGATION)
    assert s["uplinkUp"] is True
    down = dict(POE_SWITCH, uplink=dict(POE_SWITCH["uplink"], up=False))
    s, _ = _states(env, down)
    assert s["uplinkUp"] is False


def test_an_access_point_gets_the_uplink_and_serial_but_no_switch_states(env):
    s, _ = _states(env, ACCESS_POINT)
    assert (s["uplinkDevice"], s["uplinkPort"], s["uplinkSpeedMbps"], s["uplinkMedia"]) == ("USW Aggregation", 23, 1000, "")
    assert s["serialNumber"] == "SERIAL-AP-1" and s["connectedClients"] == 16 and s["temperature"] == 48.5
    for key in ("poeBudgetWatts", "portsUp", "fanLevel", "overheating"):
        assert key not in s


def test_the_gateway_has_no_uplink_but_has_a_serial(env):
    s, _ = _states(env, GATEWAY)
    assert "uplinkDevice" not in s and "uplinkUp" not in s and s["serialNumber"] == "SERIAL-GW-1"


def test_bad_data_cannot_break_the_update(env):
    junk = dict(POE_SWITCH, **{"num_sta": "many", "fan_level": None, "total_max_power": "n/a", "satisfaction": "x",
                              "port_table": [None, "x", {"up": True}, {"up": False}],
                              "uplink": {"speed": "fast", "uplink_remote_port": None, "uplink_mac": None, "up": None}})
    s, _ = _states(env, junk)
    assert s["portsUp"] == 1 and s["fanLevel"] == 0 and s["poeBudgetWatts"] == 0.0 and s["poeUsagePercent"] == 0
    assert (s["uplinkSpeedMbps"], s["uplinkPort"], s["uplinkDevice"]) == (0, 0, "")
    assert "connectedClients" not in s and "satisfaction" not in s


def test_an_uplink_that_is_not_a_dict_is_ignored(env):
    for bad in (None, [], "wire", 5):
        s, _ = _states(env, dict(POE_SWITCH, uplink=bad))
        assert "uplinkDevice" not in s


# ------------------------------------------------------------------ the declarations
def test_devices_xml_declares_every_new_network_state():
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == "networkDevice")
    declared = {s.get("id"): s.find("ValueType").text for s in dev.iter("State")}
    want = {"uplinkDevice": "String", "uplinkPort": "Number", "uplinkSpeedMbps": "Number", "uplinkMedia": "String",
            "uplinkUp": "Boolean", "poeBudgetWatts": "Number", "poeUsagePercent": "Number", "fanLevel": "Number",
            "overheating": "Boolean", "portsUp": "Number", "serialNumber": "String"}
    for key, kind in want.items():
        assert declared.get(key) == kind, key
    assert declared["poeConsumption"] == "Number" and declared["temperature"] == "Number"   # existing ones untouched
