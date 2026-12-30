"""Secrets inside text values, and the three real network shapes.

A real NordVPN WireGuard client network stores its whole configuration file as one string, with a "PrivateKey = ..."
line under the harmless key name wireguard_client_configuration_file; the secret filter only looked at key names and let
it through into a dump. The values below are invented, but the shapes are the three records a real controller sent:
a normal VLAN, a WireGuard server and a WireGuard client (VPN connection).
"""

import json

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin
from test_vlan_networks import _Api, _setup

WG_CONFIG = ("[Interface]\nPrivateKey = FAKEPRIVKEY0123456789abcdefghijklmnopqrst=\nAddress = 10.5.0.2/16\nDNS = 103.86.96.100\n"
             "[Peer]\nPublicKey = FAKEPUBKEY0123456789abcdefghijklmnopqrstu=\nAllowedIPs = 0.0.0.0/0\n"
             "Endpoint = new-york.us.example.net:51820\nPersistentKeepalive = 25")

VINTAGE = {"_id": "357a68f3", "name": "Vintage", "enabled": True, "vlan_enabled": True, "purpose": "corporate", "vlan": 9,
           "ip_subnet": "10.0.9.1/24", "networkgroup": "LAN", "dhcpd_start": "10.0.9.11", "dhcpd_stop": "10.0.9.150",
           "dhcpd_enabled": True, "ipv6_pd_start": "2a02:8010:663e::1", "dhcpdv6_start": "2a02:8010:663e:1::2",
           "lte_lan_enabled_devices": ["74:f9:2c:b2:dc:5d"], "firewall_zone_id": "097c124b"}
WG_SERVER = {"_id": "6ef1c84d", "name": "WireGuard-Server", "enabled": True, "vlan_enabled": False, "purpose": "remote-user-vpn",
             "ip_subnet": "10.0.99.1/24", "vpn_type": "wireguard-server", "local_port": 51821, "dhcpd_start": "10.0.99.2",
             "dhcpd_stop": "10.0.99.254", "x_wireguard_private_key": "FAKESERVERPRIVKEY=", "wireguard_public_key": "FAKESERVERPUBKEY="}
WG_CLIENT = {"_id": "09a06ef9", "name": "NordVPN (US)", "enabled": True, "vlan_enabled": False, "purpose": "vpn-client",
             "ip_subnet": "10.5.0.2/16", "vpn_type": "wireguard-client", "wireguard_client_mode": "file",
             "wireguard_client_configuration_filename": "us6949-nordvpn.conf", "wireguard_client_configuration_file": WG_CONFIG}


# ------------------------------------------------------------------ secrets inside text
def test_a_wireguard_config_keeps_everything_except_the_private_key():
    out = plugin.redact_payload({"wireguard_client_configuration_file": WG_CONFIG})["wireguard_client_configuration_file"]
    assert "FAKEPRIVKEY" not in out and "PrivateKey = (redacted)" in out
    for kept in ("Address = 10.5.0.2/16", "PublicKey = FAKEPUBKEY", "AllowedIPs = 0.0.0.0/0", "Endpoint = new-york.us.example.net:51820"):
        assert kept in out


@pytest.mark.parametrize("line", ["PresharedKey = FAKEPSK123=", "privatekey=FAKEPSK123=", "   PRIVATEKEY   =   FAKEPSK123="])
def test_private_and_preshared_key_lines_are_hidden_however_they_are_written(line):
    out = plugin.redact_payload({"conf": f"[Peer]\n{line}\nEndpoint = x:1"})["conf"]
    assert "FAKEPSK123" not in out and "(redacted)" in out and "Endpoint = x:1" in out


def test_a_pem_private_key_is_hidden_but_a_certificate_is_not():
    pem = "-----BEGIN PRIVATE KEY-----\nMIIFAKEFAKEFAKE\nabc123\n-----END PRIVATE KEY-----"
    rsa = "-----BEGIN RSA PRIVATE KEY-----\nMIIFAKERSA\n-----END RSA PRIVATE KEY-----"
    cert = "-----BEGIN CERTIFICATE-----\nMIICERTBODY\n-----END CERTIFICATE-----"
    out = plugin.redact_payload({"a": pem, "b": rsa, "c": cert, "d": f"<ca>\n{cert}\n</ca>\n<key>\n{pem}\n</key>"})
    assert "MIIFAKE" not in json.dumps(out) and "abc123" not in json.dumps(out)
    assert out["c"] == cert and "MIICERTBODY" in out["d"]
    assert out["a"] == "(redacted PRIVATE KEY)" and out["b"] == "(redacted RSA PRIVATE KEY)"


def test_password_style_assignments_inside_text_are_hidden():
    out = plugin.redact_payload({"profile": "client\nauth-user-pass\npassword=hunter2\nsecret: s3cr3t\nremote vpn.example.net 1194"})["profile"]
    assert "hunter2" not in out and "s3cr3t" not in out and "remote vpn.example.net 1194" in out


def test_secrets_inside_nested_lists_and_dicts_are_found_too():
    out = plugin.redact_payload({"peers": [{"name": "phone", "config": WG_CONFIG}], "deep": {"more": {"file": WG_CONFIG}}})
    assert "FAKEPRIVKEY" not in json.dumps(out)


def test_ordinary_text_is_left_alone():
    plain = {"name": "NordVPN (US)", "note": "Use the password manager; no token needed here", "filename": "us6949-nordvpn.conf",
             "endpoint": "new-york.us.example.net:51820"}
    assert plugin.redact_payload(plain) == plain


def test_public_keys_stay_visible_and_private_ones_do_not():
    out = plugin.redact_payload(WG_SERVER)
    assert out["wireguard_public_key"] == "FAKESERVERPUBKEY=" and out["x_wireguard_private_key"] == "(redacted)"
    assert out["vpn_type"] == "wireguard-server" and out["local_port"] == 51821 and out["ip_subnet"] == "10.0.99.1/24"


def test_the_real_vlan_record_keeps_what_diagnosis_needs_and_hides_the_public_ipv6(env):
    out = plugin.redact_payload(VINTAGE)
    assert out["ipv6_pd_start"] == "(public IP)" and out["dhcpdv6_start"] == "(public IP)"
    assert out["vlan"] == 9 and out["ip_subnet"] == "10.0.9.1/24" and out["lte_lan_enabled_devices"] == ["74:f9:2c:b2:dc:5d"]


def test_a_vpn_client_networks_dump_no_longer_carries_its_private_key(env):
    p, api, applied = _setup(env, _Api(networks=[WG_CLIENT]), registered=("09a06ef9",))
    p.dumpVlanNetworkPayload({"controllerId": "1", "networkId": "09a06ef9"}, "vlanNetwork", 60)
    text = "\n".join(p.logger.infos)
    assert "Raw network payload" in text and "wireguard-client" in text and "PrivateKey = (redacted)" in text
    assert "FAKEPRIVKEY" not in text and "us6949-nordvpn.conf" in text and "new-york.us.example.net:51820" in text


# ------------------------------------------------------------------ the three real shapes
def test_a_real_vlan_reads_correctly():
    v = plugin.Plugin._vlan_network_values(VINTAGE)
    assert (v["name"], v["vlan_id"], v["purpose"], v["subnet"], v["gateway"]) == ("Vintage", 9, "corporate", "10.0.9.0/24", "10.0.9.1")
    assert (v["dhcp"], v["range"], v["enabled"], v["guest"], v["vpn"]) == (True, "10.0.9.11 - 10.0.9.150", True, False, "")


def test_a_wireguard_server_has_no_vlan_and_reports_its_address_pool():
    v = plugin.Plugin._vlan_network_values(WG_SERVER)
    assert (v["vlan_id"], v["purpose"], v["vpn"], v["subnet"], v["gateway"]) == (0, "remote-user-vpn", "wireguard-server", "10.0.99.0/24", "10.0.99.1")
    assert (v["dhcp"], v["range"]) == (False, "10.0.99.2 - 10.0.99.254")        # the client address pool; there is no DHCP server flag


def test_a_vpn_client_has_no_gateway_because_its_address_is_its_own_tunnel_end():
    v = plugin.Plugin._vlan_network_values(WG_CLIENT)
    assert (v["vlan_id"], v["purpose"], v["vpn"], v["subnet"], v["gateway"]) == (0, "vpn-client", "wireguard-client", "10.5.0.0/16", "")


def test_all_three_become_states_on_their_devices(env):
    p, api, applied = _setup(env, _Api(networks=[VINTAGE, WG_SERVER, WG_CLIENT], clients=[]), registered=("357a68f3", "6ef1c84d", "09a06ef9"))
    p._refresh_policy_devices(1, now=1000.0)
    by_name = {a[1]["networkName"]: a[1] for a in applied}
    assert by_name["Vintage"]["vlanId"] == 9 and by_name["Vintage"]["status"] == "enabled"
    assert by_name["WireGuard-Server"]["vpnType"] == "wireguard-server" and by_name["WireGuard-Server"]["gatewayAddress"] == "10.0.99.1"
    assert by_name["NordVPN (US)"]["vpnType"] == "wireguard-client" and by_name["NordVPN (US)"]["gatewayAddress"] == ""
