"""Secrets never reach a log or a pasted bug report; the Port dialog and port discovery work.

Both come from one user's report (issue #11): the "Dump Device Payload" button printed a device's whole
record, including its authentication keys and public IP, and he pasted it into a public issue; and the
UniFi Port dialog could not be used (its port list never refreshed, a hand-made port never recorded its
switch, and "Create All Port Devices" looked for a switch the dialog doesn't have).
The values are invented; the field names are the real ones.
"""

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from conftest import FakeDevice

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
MAC = "aa:00:00:00:00:10"

RECORD = {
    "_id": "dev-1", "name": "Gateway", "model": "UDMA6A8", "type": "udm", "mac": MAC, "state": 1,
    "ip": "93.184.216.34", "last_wan_ip": "93.184.216.34", "inform_ip": "127.0.0.1", "lan_ip": "192.168.1.1",
    "serial": "SERIAL0001", "version": "6.0.19.36569",
    "x_authkey": "AUTHKEY-SECRET", "x_vwirekey": "VWIRE-SECRET", "syslog_key": "SYSLOG-SECRET",
    "x_ssh_hostkey_fingerprint": "ba:d0:ba:d0", "x_has_ssh_hostkey": False, "x_aes_gcm": True,
    "port_table": [{"port_idx": 1, "name": "Camera POE", "up": True}],
    "wan": {"x_passphrase": "WIFI-SECRET", "dns": ["1.1.1.1"]},
}
SECRETS = ("AUTHKEY-SECRET", "VWIRE-SECRET", "SYSLOG-SECRET", "WIFI-SECRET", "93.184.216.34", "ba:d0:ba:d0")


# ------------------------------------------------------------------ the redactor
def test_secret_values_are_hidden_everywhere_in_a_record():
    out = plugin.redact_payload(RECORD)
    for key in ("x_authkey", "x_vwirekey", "syslog_key", "x_ssh_hostkey_fingerprint"):
        assert out[key] == "(redacted)"
    assert out["wan"]["x_passphrase"] == "(redacted)"
    assert "SECRET" not in str(out)


def test_diagnostic_values_are_left_alone():
    out = plugin.redact_payload(RECORD)
    assert out["mac"] == MAC and out["model"] == "UDMA6A8" and out["version"] == "6.0.19.36569"
    assert out["lan_ip"] == "192.168.1.1" and out["inform_ip"] == "127.0.0.1"
    assert out["x_has_ssh_hostkey"] is False and out["x_aes_gcm"] is True       # booleans still read
    assert out["port_table"] == RECORD["port_table"] and out["serial"] == "SERIAL0001"


def test_public_ip_addresses_are_hidden_wherever_they_appear_except_under_version_keys():
    out = plugin.redact_payload(RECORD)
    assert out["ip"] == "(public IP)" and out["last_wan_ip"] == "(public IP)"
    assert out["wan"]["dns"] == ["(public IP)"]                                   # hidden under any key (3.12.40; it was ip keys only)
    odd = plugin.redact_payload({"ip_address": "8.8.8.8", "wan_ip_v4": "8.8.4.4", "uplink_ip": "fe80::1",
                                 "dns_ip": "2606:4700::1111", "firmware": "3.0.0.1", "ip": "not an address", "ip2": "8.8.8.8"})
    assert odd["ip_address"] == "(public IP)" and odd["dns_ip"] == "(public IP)"
    assert odd["uplink_ip"] == "fe80::1" and odd["firmware"] == "3.0.0.1" and odd["ip"] == "not an address"
    assert odd["wan_ip_v4"] == "(public IP)"                                     # "ip" as a word anywhere in the key
    assert odd["ip2"] == "(public IP)"                                           # any key now; only version-like keys are exempt


def test_ipv6_addresses_and_their_isp_prefix_are_hidden_wherever_they_appear():
    """Found on a real access point: its `ipv6` list holds a global address with a /64 prefix, which names the
    household's ISP allocation. Link-local addresses identify nothing and stay."""
    out = plugin.redact_payload({
        "ipv6": ["2606:4700:1234::b6fb:e4ff:fe49:2e12/64", "fe80::b6fb:e4ff:fe49:2e12/64"],
        "wan_ip6": "2606:4700:4700::1111", "note": "2606:4700:4700::1111 is a resolver",
        "uplink_ip": "2606:4700::6810:84e5", "lldp": {"neighbour_ip": "fe80::1"}})
    assert out["ipv6"][0] == "(public IP)"
    assert out["wan_ip6"] == "(public IP)" and out["uplink_ip"] == "(public IP)"
    assert out["ipv6"][1] == "fe80::b6fb:e4ff:fe49:2e12/64" and out["lldp"]["neighbour_ip"] == "fe80::1"
    assert out["note"] == "2606:4700:4700::1111 is a resolver"          # prose is not an address


def test_documentation_ranges_are_not_public_but_real_prefixes_with_a_length_are():
    f = plugin._is_public_ip
    assert f("93.184.216.34") and f("93.184.216.0/24") and f("2606:4700::1111/64") and f("2606:4700::1111%en0")
    assert not f("10.0.1.1") and not f("192.168.0.1/24") and not f("fe80::1/64") and not f("::1") and not f("not an ip")


def test_a_capability_number_named_credential_is_not_mistaken_for_a_secret():
    out = plugin.redact_payload({"credential_caps": 1, "credential": "x", "credentials": {"user": "a", "pass": "b"},
                                 "guest_token": "t", "x_fingerprint": "91:13:cc:ed:b9:89:ff:42:28:5e:a5:bf:35:23:4e:4b:82:38:62:82"})
    assert out["credential_caps"] == 1 and out["credential"] == "(redacted)" and out["credentials"] == "(redacted)"
    assert out["guest_token"] == "(redacted)" and out["x_fingerprint"].startswith("91:13")           # a public fingerprint stays


def test_a_real_access_point_record_comes_out_clean_but_still_useful():
    ap = {"mac": "aa:00:00:00:00:51", "model": "U7PG2", "type": "uap", "ip": "10.0.1.51", "serial": "SER1", "version": "6.8.2.15592",
          "ipv6": ["2606:4700:1234::1/64", "fe80::1/64"], "syslog_key": "S", "x_vwirekey": "V", "x_authkey": "A", "x_ssh_hostkey_fingerprint": "H",
          "x_has_ssh_hostkey": True, "guest_token": "T", "credential_caps": 1, "has_temperature": False, "inform_url": "http://10.0.1.1:8080/inform",
          "uplink": {"uplink_mac": "aa:00:00:00:00:10", "uplink_device_name": "Rack Switch", "speed": 1000, "up": True},
          "radio_table": [{"name": "wifi0", "channel": 11, "tx_power": 20}]}
    out = plugin.redact_payload(ap)
    assert "S" != out["syslog_key"] and all(out[k] == "(redacted)" for k in ("syslog_key", "x_vwirekey", "x_authkey", "x_ssh_hostkey_fingerprint", "guest_token"))
    assert out["ipv6"][0] == "(public IP)"
    for kept in ("mac", "model", "type", "ip", "serial", "version", "x_has_ssh_hostkey", "credential_caps", "inform_url", "uplink", "radio_table"):
        assert out[kept] == ap[kept], kept


def test_rtsp_stream_urls_are_hidden_because_they_work_as_a_password():
    out = plugin.redact_payload({"high": "rtsps://10.0.0.5:7441/AbC123?enableSrtp", "note": "see rtsp docs"})
    assert out["high"] == "rtsp://(redacted)" and out["note"] == "see rtsp docs"


def test_the_original_is_never_modified_and_odd_input_passes_through():
    before = repr(RECORD)
    plugin.redact_payload(RECORD)
    assert repr(RECORD) == before
    for value in (None, 5, "text", [], {}, [1, "x", None], 3.5):
        assert plugin.redact_payload(value) == value
    assert plugin.redact_payload({"x_authkey": "", "token": None, "password": False}) == {"x_authkey": "", "token": None, "password": False}


@pytest.mark.parametrize("key", ["x_authkey", "x_vwirekey", "syslog_key", "x_ssh_hostkey_fingerprint", "x_passphrase", "password",
                                 "api_key", "private_key", "preshared_key", "wpa_psk", "access_token", "secret", "setup_code",
                                 "radius_secret", "credential", "key"])
def test_every_kind_of_secret_key_is_caught(key):
    assert plugin.redact_payload({key: "VALUE"})[key] == "(redacted)"


@pytest.mark.parametrize("key", ["hash_id", "anon_id", "device_id", "keyboard", "monkey_count", "name", "model", "uptime"])
def test_ordinary_keys_are_not_caught(key):
    assert plugin.redact_payload({key: "VALUE"})[key] == "VALUE"


# ------------------------------------------------------------------ the places that dump
def _plugin(env, debug=False):
    p, fake = env
    p._debug = debug
    p.logger.debugs = []
    p.logger.debug = lambda msg: p.logger.debugs.append(msg)
    return p, fake


def test_the_dump_device_payload_button_hides_secrets(env):
    p, fake = _plugin(env)

    class Api:
        def get_device(self, mac):
            return RECORD
    fake.devices.add(FakeDevice(7, "Gateway", {}, "networkDevice"))
    p.controllers = {1: {"network_api": Api()}}
    fake.devices.add(FakeDevice(1, "Controller", {}, "unifiController"))
    p.dumpNetworkDevicePayload({"controllerId": "1", "deviceMac": MAC}, "networkDevice", 7)
    text = "\n".join(p.logger.infos)
    assert "Raw device payload" in text and "UDMA6A8" in text and MAC in text       # still useful
    for secret in SECRETS:
        assert secret not in text


def test_the_debug_dump_of_every_network_device_hides_secrets(env):
    p, fake = _plugin(env, debug=True)
    dev = fake.devices.add(FakeDevice(5, "Gateway", {}, "networkDevice"))
    dev.states = {}
    p.controllers = {1: {"network_devices": {MAC: 5}}}
    p._apply_device_states = lambda d, states: None
    p._fire_trigger = lambda *a, **k: None
    p._apply_netdev_state(1, MAC, RECORD)
    text = "\n".join(p.logger.debugs)
    assert "Network raw device payload" in text and "UDMA6A8" in text
    for secret in SECRETS:
        assert secret not in text


def test_the_firewall_overview_hides_secrets_in_an_odd_answer(env):
    p, fake = _plugin(env)

    class Api:
        site = "default"

        def _legacy_request(self, method, path):
            return {"error": "x", "x_authkey": "AUTHKEY-SECRET"}
    p._log_firewall_overview("Policy", Api())
    assert "AUTHKEY-SECRET" not in "\n".join(p.logger.warnings)


# ------------------------------------------------------------------ ports: the dialog
def _switch(fake, dev_id, name, ports, mac=None, controller="1"):
    dev = fake.devices.add(FakeDevice(dev_id, name, {"deviceMac": (mac or f"aa:00:00:00:00:{dev_id:02x}").upper(), "controllerId": controller}, "networkDevice"))
    dev.states = {"portCount": ports}
    return dev


def test_the_parent_list_offers_only_devices_with_ports_and_no_any_option(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 8)
    _switch(fake, 12, "Gateway", 7)
    _switch(fake, 13, "Access Point", 0)
    out = p.getPortParentList()
    assert out == [("11", "Switch"), ("12", "Gateway")]
    assert all(value != plugin.LIST_ID_ANY for value, _ in out)


def test_the_parent_list_says_what_to_do_when_there_is_nothing(env):
    p, fake = _plugin(env)
    out = p.getPortParentList()
    assert len(out) == 1 and "discover" in out[0][1].lower()


def test_the_port_list_follows_the_chosen_switch(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 8)
    _switch(fake, 12, "Gateway", 3)
    assert [v for v, _ in p.getPortList(valuesDict={"parentDevice": "11"})] == [str(n) for n in range(1, 9)]
    assert [v for v, _ in p.getPortList(valuesDict={"parentDevice": "12"})] == ["1", "2", "3"]


def test_with_several_candidates_and_none_chosen_the_user_is_asked(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 8)
    _switch(fake, 12, "Gateway", 3)
    for blank in ({}, {"parentDevice": ""}, {"parentDevice": "any"}, {"parentDevice": "0"}, {"parentDevice": "abc"}, None):
        assert p.getPortList(valuesDict=blank) == [("0", "Select a switch first")]


def test_the_only_candidate_is_used_even_when_the_menu_never_stored_it(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 4)
    assert [v for v, _ in p.getPortList(valuesDict={})] == ["1", "2", "3", "4"]


def test_a_port_made_by_discovery_finds_its_switch_by_mac(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 8, mac="AA:00:00:00:00:0B")
    _switch(fake, 12, "Gateway", 3, mac="AA:00:00:00:00:0C")
    assert p._dialog_port_parent({"deviceMac": "aa:00:00:00:00:0c"}) == 12


def test_saving_a_hand_made_port_records_the_switch_mac(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 8, mac="AA:00:00:00:00:0B", controller="1")
    _switch(fake, 12, "Gateway", 3)
    ok, vd = p.validateDeviceConfigUi({"parentDevice": "11", "portNumber": "5", "controlMode": "poe"}, "unifiPort", 0)[:2]
    assert ok and (vd["deviceMac"], vd["parentDevice"], vd["controllerId"], vd["portNumber"]) == ("aa:00:00:00:00:0b", "11", "1", "5")


def test_saving_a_port_without_a_switch_or_port_says_what_is_missing(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 8)
    _switch(fake, 12, "Gateway", 3)
    ok, vd, errors = p.validateDeviceConfigUi({"parentDevice": "", "portNumber": "0"}, "unifiPort", 0)
    assert ok is False and set(errors) == {"parentDevice", "portNumber"}
    ok, vd, errors = p.validateDeviceConfigUi({"parentDevice": "11", "portNumber": ""}, "unifiPort", 0)
    assert ok is False and set(errors) == {"portNumber"}


def test_a_switch_with_no_mac_recorded_is_refused_with_a_clear_message(env):
    p, fake = _plugin(env)
    dev = fake.devices.add(FakeDevice(11, "Switch", {"controllerId": "1"}, "networkDevice"))
    dev.states = {"portCount": 4}
    ok, vd, errors = p.validateDeviceConfigUi({"parentDevice": "11", "portNumber": "2"}, "unifiPort", 0)
    assert ok is False and "MAC" in errors["parentDevice"]


def test_other_dialogs_are_not_affected_by_the_port_validation(env):
    p, fake = _plugin(env)
    ok, vd = p.validateDeviceConfigUi({"policyId": "p1", "controllerId": "1"}, "firewallPolicy", 0)[:2]
    assert ok


# ------------------------------------------------------------------ ports: the dump button
class _SwitchApi:
    def __init__(self):
        self.ports = [{"port_idx": 1, "name": "Camera POE", "up": True}, {"port_idx": 2, "name": "Plex", "up": False}]

    def get_device(self, mac):
        return {"mac": mac, "port_table": self.ports}


def test_the_port_dump_button_works_before_the_port_is_saved(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 8, mac="AA:00:00:00:00:0B")
    fake.devices.add(FakeDevice(1, "Controller", {}, "unifiController"))
    p.controllers = {1: {"network_api": _SwitchApi()}}
    p.dumpPortPayload({"controllerId": "1", "parentDevice": "11", "portNumber": "2"}, "unifiPort", 99)
    text = "\n".join(p.logger.infos)
    assert "Raw port payload" in text and "Plex" in text and p.logger.errors == []


def test_the_port_dump_button_still_asks_for_a_port_when_none_is_chosen(env):
    p, fake = _plugin(env)
    _switch(fake, 11, "Switch", 8)
    fake.devices.add(FakeDevice(1, "Controller", {}, "unifiController"))
    p.controllers = {1: {"network_api": _SwitchApi()}}
    p.dumpPortPayload({"controllerId": "1", "parentDevice": "11", "portNumber": "0"}, "unifiPort", 99)
    assert any("Missing parent switch/port number" in m for m in p.logger.errors)


# ------------------------------------------------------------------ ports: Create All Port Devices
def _discovery(env, parent_props, port_table):
    p, fake = _plugin(env)
    fake.devices.add(FakeDevice(1, "Controller", {}, "unifiController"))
    parent = fake.devices.add(FakeDevice(11, "UCG Fiber", parent_props, "networkDevice"))
    parent.states = {"portCount": len(port_table)}

    class Api:
        def get_device(self, mac):
            return {"port_table": port_table}
    p.controllers = {1: {"network_api": Api()}}
    made = []
    p._create_or_skip = lambda name, type_id, props, folder=0: made.append((name, type_id, props)) or object()
    return p, made


def test_create_all_port_devices_uses_the_device_whose_dialog_it_is(env):
    p, made = _discovery(env, {"deviceMac": "AA:00:00:00:00:0B", "controllerId": "1"},
                         [{"port_idx": 1, "name": "Camera POE"}, {"port_idx": 2}, {"port_idx": 3, "name": "Uplink"}])
    # the button's dialog is the UniFi Device's own: it has a MAC and no "parentDevice" at all
    p.createPortDevices({"deviceMac": "aa:00:00:00:00:0b"}, "networkDevice", 11)
    assert [(n, t) for n, t, _ in made] == [("UCG Fiber - Camera POE", "unifiPort"), ("UCG Fiber - Port 2", "unifiPort"),
                                            ("UCG Fiber - Uplink", "unifiPort")]
    assert made[0][2] == {"controllerId": "1", "parentDevice": "11", "deviceMac": "aa:00:00:00:00:0b",
                          "portNumber": "1", "controlMode": "poe"}


def test_create_all_port_devices_still_honours_a_named_parent(env):
    p, made = _discovery(env, {"deviceMac": "AA:00:00:00:00:0B", "controllerId": "1"}, [{"port_idx": 1}])
    p.createPortDevices({"parentDevice": "11"}, "unifiPort", 99)
    assert len(made) == 1 and made[0][2]["parentDevice"] == "11"


def test_create_all_port_devices_reports_a_missing_parent_instead_of_crashing(env):
    p, made = _discovery(env, {"deviceMac": "AA:00:00:00:00:0B", "controllerId": "1"}, [{"port_idx": 1}])
    p.createPortDevices({"parentDevice": "any"}, "networkDevice", 999)
    assert made == [] and any("Parent switch device not found" in m for m in p.logger.errors)


# ------------------------------------------------------------------ port devices: byte counts
def _port_states(env, port):
    p, fake = _plugin(env)
    dev = fake.devices.add(FakeDevice(30, "Port 46", {"controlMode": "poe"}, "unifiPort"))
    dev.states = {}
    p.controllers = {1: {"ports": {f"{MAC}:46": 30}, "network_api": None}}
    raw = []
    p._apply_device_states = lambda d, states: raw.append({s["key"]: s["value"] for s in states})
    p._fire_trigger = lambda *a, **k: None
    p._apply_port_state(1, MAC, 46, {"port_table": [port]})
    return raw[-1]


PORT = {"port_idx": 46, "name": "Rack: Vintage Switch", "up": True, "enable": True, "port_poe": True, "poe_enable": True, "poe_power": "1.35",
        "speed": 1000, "full_duplex": True, "rx_bytes": 9876543210, "tx_bytes": 1234567890, "rx_packets": 582774, "tx_packets": 112312526,
        "last_connection": {"connected": True, "mac": "aa:00:00:00:00:77"}}


def test_a_port_device_reports_bytes_as_well_as_packets(env):
    s = _port_states(env, PORT)
    assert (s["rxBytes"], s["txBytes"]) == (9876543210, 1234567890)             # declared since 3.12.17, never written before
    assert (s["rxPackets"], s["txPackets"]) == (582774, 112312526)
    assert s["up"] is True and s["poePower"] == 1.35 and s["clientMac"] == "aa:00:00:00:00:77" and s["speed"] == 1000


def test_a_port_with_no_counters_reads_zero_instead_of_failing(env):
    s = _port_states(env, {"port_idx": 46, "up": False})
    assert (s["rxBytes"], s["txBytes"], s["rxPackets"]) == (0, 0, 0)
    s = _port_states(env, dict(PORT, rx_bytes=None, tx_bytes=None))
    assert (s["rxBytes"], s["txBytes"]) == (0, 0)


# ------------------------------------------------------------------ a gateway's ports are counted
def _netdev(env, payload):
    p, fake = _plugin(env)
    dev = fake.devices.add(FakeDevice(5, "Device", {}, "networkDevice"))
    dev.states = {}
    p.controllers = {1: {"network_devices": {MAC: 5}}}
    raw = []
    p._apply_device_states = lambda d, states: raw.append({s["key"]: s["value"] for s in states})
    p._fire_trigger = lambda *a, **k: None
    p._apply_netdev_state(1, MAC, payload)
    return raw[-1]


def test_a_gateway_reports_its_port_count(env):
    s = _netdev(env, {"type": "udm", "mac": MAC, "state": 1, "port_table": [{"port_idx": i} for i in range(1, 8)]})
    assert s["portCount"] == 7


def test_a_switch_still_reports_its_port_count(env):
    assert _netdev(env, {"type": "usw", "mac": MAC, "state": 1, "port_table": [{"port_idx": 1}, {"port_idx": 2}]})["portCount"] == 2


@pytest.mark.parametrize("gateway_type", ["udm", "ugw", "uxg", "ucg"])
def test_every_kind_of_gateway_reports_its_ports(env, gateway_type):
    assert _netdev(env, {"type": gateway_type, "mac": MAC, "state": 1, "port_table": [{"port_idx": i} for i in (1, 2, 3)]})["portCount"] == 3


@pytest.mark.parametrize("other_type", ["uap", "umbb"])
def test_an_access_point_or_the_lte_unit_is_not_somewhere_to_make_port_devices(env, other_type):
    """A Hallway AP AC Pro lists two Ethernet ports of its own; counting them put it in the Port dialog's switch menu."""
    s = _netdev(env, {"type": other_type, "mac": MAC, "state": 1, "num_sta": 0, "port_table": [{"port_idx": 1}, {"port_idx": 2}]})
    assert s["portCount"] == 0


def test_an_access_point_that_was_counted_before_is_reset_to_zero(env):
    p, fake = _plugin(env)
    dev = fake.devices.add(FakeDevice(5, "Device", {}, "networkDevice"))
    dev.states = {"portCount": 2}
    p.controllers = {1: {"network_devices": {MAC: 5}}}
    raw = []
    p._apply_device_states = lambda d, states: raw.append({s["key"]: s["value"] for s in states})
    p._fire_trigger = lambda *a, **k: None
    p._apply_netdev_state(1, MAC, {"type": "uap", "mac": MAC, "state": 1, "port_table": [{"port_idx": 1}, {"port_idx": 2}]})
    assert raw[-1]["portCount"] == 0


# ------------------------------------------------------------------ the declarations
def _fields(device_id):
    root = ET.parse(SERVER / "Devices.xml").getroot()
    dev = next(d for d in root.iter("Device") if d.get("id") == device_id)
    return {f.get("id"): f for f in dev.iter("Field")}


def test_the_port_dialog_refreshes_its_port_list_when_a_switch_is_picked():
    f = _fields("unifiPort")
    assert f["parentDevice"].find("List").get("method") == "getPortParentList"
    assert f["parentDevice"].find("CallbackMethod").text == "portParentChanged"
    assert f["portNumber"].find("List").get("dynamicReload") == "true"
    for name in ("getPortParentList", "portParentChanged", "getPortList"):
        assert hasattr(plugin.Plugin, name)


def test_the_unused_plugin_wide_client_settings_are_gone_and_the_controller_one_remains():
    cfg = (SERVER / "PluginConfig.xml").read_text()
    assert "autoCreateClients" not in cfg and "autoCreateKnownOnly" not in cfg and "Client Auto-Discovery" not in cfg
    ET.fromstring(cfg)
    assert "autoCreateClients" in _fields("unifiController") and "autoCreateSkipRandomized" in _fields("unifiController")


def test_no_two_actions_share_a_name():
    root = ET.parse(SERVER / "Actions.xml").getroot()
    names = [a.find("Name").text for a in root.iter("Action") if a.find("Name") is not None]
    assert len(names) == len(set(names)), sorted({n for n in names if names.count(n) > 1})
