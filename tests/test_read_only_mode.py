"""Read-only mode: no writes to UniFi Network; Protect / Access untouched.
Run: python3 -m pytest tests"""

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
import plugin


@pytest.fixture
def read_only():
    plugin.set_read_only(True)
    yield
    plugin.set_read_only(False)


def _network():
    api = plugin.UnifiNetworkAPI.__new__(plugin.UnifiNetworkAPI)
    sent = []
    api.opener = type("O", (), {"open": lambda self, req, timeout=None: sent.append(req) or (_ for _ in ()).throw(OSError("stop"))})()
    return api, sent


@pytest.mark.parametrize("call", ["_integration_request", "_legacy_request"])
def test_network_writes_blocked(read_only, call):
    api, sent = _network()
    with pytest.raises(plugin.UnifiReadOnlyError, match=r"not sending POST /proxy/network/x$"):
        getattr(api, call)("POST", "/proxy/network/x?token=secret")
    assert not sent


def test_network_reads_still_allowed(read_only):
    # GET passes the read-only check (and then fails later on the stub, not with UnifiReadOnlyError)
    plugin._check_writable("GET", "/proxy/network/x")
    plugin._check_writable("HEAD", "/x")


def test_off_by_default():
    assert plugin.is_read_only() is False
    plugin._check_writable("POST", "/x")         # no error


def test_access_unlock_not_blocked(read_only):
    api = plugin.UnifiAccessAPI.__new__(plugin.UnifiAccessAPI)
    api.api_key, api.base_url = "k", "https://h:12445"
    opened = []

    class R:
        def read(self):
            return b"{}"
    api.opener = type("O", (), {"open": lambda self, req, timeout=None: opened.append(req.get_method()) or R()})()
    api.unlock_door("D")
    assert opened == ["PUT"]
