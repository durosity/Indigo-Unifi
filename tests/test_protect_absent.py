"""No Protect application at the address. Run: python3 -m pytest"""

import io
import urllib.error

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin


class _Resp:
    def __init__(self, body):
        self._b = body.encode()

    def read(self):
        return self._b


class _Opener:
    def __init__(self, result):
        self.result = result

    def open(self, req, timeout=None):
        if isinstance(self.result, Exception):
            raise self.result
        return _Resp(self.result)


def _api(result):
    api = plugin.UnifiProtectAPI("10.0.0.1", 443, "key")
    api.opener = _Opener(result)
    return api


def test_html_body_is_no_protect():
    with pytest.raises(plugin.UnifiNoProtectError):
        _api("<!doctype html><html><body>UniFi OS</body></html>")._request("GET", "/x")


def test_empty_get_body_is_an_empty_dict_not_no_protect():
    # get_rtsps_streams relies on this for a camera with no streams.
    assert _api("")._request("GET", "/x") == {}


@pytest.mark.parametrize("method", ["POST", "PATCH"])
def test_empty_write_body_is_an_empty_dict(method):
    assert _api("")._request(method, "/x", data={"a": 1}) == {}


def test_valid_json_still_parses():
    assert _api('{"a": 1}')._request("GET", "/x") == {"a": 1}


def test_other_garbage_keeps_invalid_json_wording():
    with pytest.raises(plugin.UnifiAPIError, match="invalid JSON") as ei:
        _api("not json")._request("GET", "/x")
    assert not isinstance(ei.value, plugin.UnifiNoProtectError)


def test_401_is_auth_not_no_protect():
    err = urllib.error.HTTPError("u", 401, "no", {}, io.BytesIO(b"denied"))
    with pytest.raises(plugin.UnifiAuthError):
        _api(err)._request("GET", "/x")


def test_network_error_is_unavailable_not_no_protect():
    with pytest.raises(plugin.UnifiAPIError, match="network error") as ei:
        _api(urllib.error.URLError("refused"))._request("GET", "/x")
    assert not isinstance(ei.value, plugin.UnifiNoProtectError)


def test_connect_protect_reports_no_protect_as_unavailable_with_the_typed_error(env):
    p, _ = env
    p._debug = False
    orig = plugin.UnifiProtectAPI.test_connection
    plugin.UnifiProtectAPI.test_connection = lambda self: (_ for _ in ()).throw(
        plugin.UnifiNoProtectError("x"))
    try:
        status, detail = p._connect_protect("C", 1, {"websockets": []}, "10.0.0.1", 443, "k",
                                            None, None, False)
    finally:
        plugin.UnifiProtectAPI.test_connection = orig
    assert status == "unavailable" and isinstance(detail, plugin.UnifiNoProtectError)


def test_no_protect_text_wording():
    assert plugin._no_protect_text("10.0.0.1") == (
        "No Protect answered at 10.0.0.1 (got a web page). If Protect runs on a separate NVR, "
        "untick it here and add a second Controller device for the NVR")


def _test_connection(env, enable_protect):
    p, _ = env
    p._debug = False
    orig = plugin.UnifiProtectAPI.test_connection
    orig_net = plugin.UnifiNetworkAPI.test_integration
    plugin.UnifiNetworkAPI.test_integration = lambda self: None  # no real network
    plugin.UnifiProtectAPI.test_connection = lambda self: (_ for _ in ()).throw(
        plugin.UnifiNoProtectError("x"))
    try:
        vd = {"address": "10.0.0.1", "networkApiKey": ""}
        if enable_protect is not None:
            vd["enableProtect"] = enable_protect
        # networkApiKey empty would skip Protect; Protect shares the Network key
        vd["networkApiKey"] = "k"
        p.testConnection(vd)
    finally:
        plugin.UnifiProtectAPI.test_connection = orig
        plugin.UnifiNetworkAPI.test_integration = orig_net
    return p.logger.warnings


def test_test_connection_ticked_gives_untick_advice(env):
    w = [m for m in _test_connection(env, True) if "Protect API" in m]
    assert w == ["✗ Protect API: No Protect answered at 10.0.0.1 (got a web page). If Protect "
                 "runs on a separate NVR, untick it here and add a second Controller device "
                 "for the NVR."]


@pytest.mark.parametrize("unticked", [False, "false"])
def test_test_connection_unticked_never_says_untick(env, unticked):
    w = [m for m in _test_connection(env, unticked) if "Protect API" in m]
    assert w and all("untick" not in m.lower() for m in w)
