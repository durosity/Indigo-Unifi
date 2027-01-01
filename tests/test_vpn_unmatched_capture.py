"""A VPN user the plugin has no device for (3.15.01).

Seen on a real controller: a Teleport client connected, UniFi's own log recorded it, and the plugin could say nothing, because Teleport has no Indigo
device and `vpn-users:sync` is a message the plugin handles, so it was neither used nor captured. With "Capture controller messages" on, such records are
now logged (redacted, a few samples) so a Teleport feature can be built on what the controller really sends. With capture off nothing changes, and a
record for a network that does have a device is handled exactly as before.
"""

import conftest  # noqa: F401  (installs the fake indigo before plugin import)
from conftest import FakeDevice
from test_vpn_users import NET, OFFLINE, REC, _send, world  # noqa: F401  (a fixture)

WHAT = "vpn-users:sync (no matching device)"
OTHER = "tele0000-0000-0000-0000-00000000port"


def lines(w):
    return [m for m in w.p.logger.infos if m.startswith("[Message capture]") and WHAT in m]


def capture_on(w):
    w.c["device"] = FakeDevice(1, "Controller", {"captureControllerMessages": "true"}, "unifiController")


def teleport_user(**extra):
    rec = dict(REC, id="tele-user-1", network_id=OTHER, name="Perfection", status="online", remote_ip="31.94.30.145", ip="192.168.5.2")
    rec.update(extra)
    return rec


def test_a_user_of_a_network_with_no_device_is_captured_when_capture_is_on(world):
    w = world
    capture_on(w)
    _send(w, teleport_user())
    got = lines(w)
    assert len(got) == 1 and "(sample 1 of 3)" in got[0] and "Perfection" in got[0] and "192.168.5.2" in got[0]
    assert w.fired == [] and w.dev.states.get("connectedUsers", 0) in (0, None)        # nothing was done with it


def test_a_public_address_in_the_record_is_hidden(world):
    w = world
    capture_on(w)
    _send(w, teleport_user())
    assert "31.94.30.145" not in lines(w)[0]


def test_with_capture_off_nothing_is_logged(world):
    w = world
    _send(w, teleport_user())
    assert lines(w) == [] and not any("Message capture" in m for m in w.p.logger.infos)


def test_a_record_for_a_network_that_has_a_device_is_not_captured_and_is_handled_as_before(world):
    w = world
    capture_on(w)
    _send(w, REC)
    assert lines(w) == [] and w.dev.states["connectedUsers"] == 1 and w.dev.states["clientCount"] == 1
    w.clock["t"] += 31
    _send(w, OFFLINE)
    assert lines(w) == [] and w.dev.states["connectedUsers"] == 0


def test_a_record_with_no_id_is_captured_and_nothing_fails(world):
    w = world
    capture_on(w)
    rec = teleport_user()
    del rec["id"]
    _send(w, rec)
    assert len(lines(w)) == 1


def test_only_a_few_samples_are_logged_however_often_the_records_arrive(world):
    w = world
    capture_on(w)
    for _ in range(8):
        _send(w, teleport_user())
    assert len(lines(w)) == 3 and w.c["message_capture_counts"][WHAT] == 8


def test_junk_in_the_list_is_ignored(world):
    w = world
    capture_on(w)
    w.p._apply_vpn_users_message(1, ["junk", 7, None, {}, [teleport_user()]])
    assert len(lines(w)) == 1                                                            # only the empty dict counts as a record (it has nothing in it)


def test_records_for_a_matched_and_an_unmatched_network_in_one_message_are_each_handled(world):
    w = world
    capture_on(w)
    w.p._apply_vpn_users_message(1, [REC, teleport_user()])
    assert w.dev.states["connectedUsers"] == 1 and len(lines(w)) == 1
