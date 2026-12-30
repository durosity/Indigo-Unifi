"""Dumps must not reveal where the user is.

Found in a real gateway's dump: public IPs in `address` fields (plain, and as `a.b.c.d/32`), and `geo_info` giving each
internet connection's city, latitude and longitude. The values here are invented (public example addresses, a made-up town).
"""

import json

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin

PUBLIC = "81.2.69.142"             # a public address (MaxMind's documented example), not a reserved/documentation range


def _gateway():
    return {
        "type": "udm", "version": "5.0.5.14000", "displayable_version": "3.0.0.1", "kernel_version": "5.4.213",
        "last_wan_ip": PUBLIC, "wan1": {"ip": PUBLIC, "up": True, "latency": 6, "uplink_ifname": "ppp0"},
        "reported_networks": [{"name": "ppp0", "address": f"{PUBLIC}/32", "ip": PUBLIC},
                              {"name": "gre1", "address": "100.127.125.129/31", "ip": "100.127.125.129"},
                              {"name": "br0", "address": "10.0.1.1/24", "ip": "10.0.1.1"}],
        "geo_info": {"WAN": {"accuracy": 20.0, "address": PUBLIC, "asn": 5089, "city": "Exampleton", "continent_code": "EU",
                             "country_code": "GB", "country_name": "United Kingdom", "isp_name": "Example ISP",
                             "isp_organization": "Example Broadband Ltd", "latitude": 54.9783, "longitude": -1.6178,
                             "timezone": "Europe/London"}},
        "active_geo_info": {"WAN": {"address": PUBLIC, "city": "Exampleton", "latitude": 54.9783, "longitude": -1.6178}},
        "speedtest-status": {"latency": 0, "server": {"cc": "GB", "city": "Londonton", "lat": 51.5, "lon": -0.12, "provider": "Example"}},
        "uptime_stats": {"WAN": {"monitors": [{"target": "1.1.1.1", "availability": 100.0}], "latency_average": 7}},
    }


def test_the_real_gateway_shape_no_longer_reveals_the_connections_address_or_place():
    text = json.dumps(plugin.redact_payload(_gateway()))
    for secret in (PUBLIC, "Exampleton", "54.9783", "-1.6178", "Londonton", "51.5", "-0.12"):
        assert secret not in text, secret


def test_a_public_address_is_hidden_in_every_form_it_takes():
    out = plugin.redact_payload(_gateway())
    assert out["reported_networks"][0]["address"] == "(public IP)" and out["reported_networks"][0]["ip"] == "(public IP)"
    assert out["geo_info"]["WAN"]["address"] == "(public IP)" and out["active_geo_info"]["WAN"]["address"] == "(public IP)"
    assert out["last_wan_ip"] == "(public IP)" and out["wan1"]["ip"] == "(public IP)"


def test_an_address_inside_text_is_hidden_and_a_private_one_beside_it_is_kept():
    out = plugin.redact_payload({"msg": f"WAN up from {PUBLIC} via ppp0 ({PUBLIC}/32). DNS is 10.0.1.1, gateway 192.168.1.1."})
    assert out["msg"] == "WAN up from (public IP) via ppp0 ((public IP)). DNS is 10.0.1.1, gateway 192.168.1.1."


def test_location_fields_are_hidden_but_coarse_and_useful_ones_are_kept():
    out = plugin.redact_payload(_gateway())["geo_info"]["WAN"]
    assert out["city"] == out["latitude"] == out["longitude"] == "(location hidden)"
    assert (out["country_code"], out["isp_name"], out["timezone"], out["asn"], out["continent_code"]) == ("GB", "Example ISP", "Europe/London", 5089, "EU")
    server = plugin.redact_payload(_gateway())["speedtest-status"]["server"]
    assert server["city"] == server["lat"] == server["lon"] == "(location hidden)" and server["provider"] == "Example"


def test_empty_or_non_text_location_values_are_not_turned_into_noise():
    out = plugin.redact_payload({"city": "", "latitude": None, "lat": True, "zip": 0})
    assert out == {"city": "", "latitude": None, "lat": True, "zip": "(location hidden)"}


def test_what_diagnosis_needs_is_kept():
    out = plugin.redact_payload(_gateway())
    assert out["reported_networks"][1]["address"] == "100.127.125.129/31"             # carrier-grade NAT range: not a public address
    assert out["reported_networks"][2] == {"name": "br0", "address": "10.0.1.1/24", "ip": "10.0.1.1"}
    assert out["wan1"]["up"] is True and out["wan1"]["latency"] == 6 and out["wan1"]["uplink_ifname"] == "ppp0"


def test_firmware_and_build_numbers_that_look_like_addresses_are_left_alone():
    out = plugin.redact_payload({"version": "6.5.28.1", "displayable_version": "3.0.0.1", "kernel_version": "5.4.213",
                                 "firmware": "4.0.66.10832", "fw_build": "8.8.8.8", "serial": "1.2.3.4", "hash_id": "93.184.216.34"})
    assert out == {"version": "6.5.28.1", "displayable_version": "3.0.0.1", "kernel_version": "5.4.213",
                   "firmware": "4.0.66.10832", "fw_build": "8.8.8.8", "serial": "1.2.3.4", "hash_id": "93.184.216.34"}


def test_numbers_that_merely_look_like_part_of_an_address_are_not_touched():
    plain = {"uptime": "1.2.3.4.5", "ratio": "12.34.56", "note": "version 1.2.3.4.5 build", "port": 443, "mac": "e0:63:da:5a:c5:5a"}
    assert plugin.redact_payload(plain) == plain


def test_the_public_dns_servers_a_gateway_pings_are_hidden_too_which_is_harmless():
    assert plugin.redact_payload(_gateway())["uptime_stats"]["WAN"]["monitors"][0]["target"] == "(public IP)"


def test_the_original_record_is_never_modified():
    rec = _gateway()
    before = json.dumps(rec, sort_keys=True)
    plugin.redact_payload(rec)
    assert json.dumps(rec, sort_keys=True) == before
