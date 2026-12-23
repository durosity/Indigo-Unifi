"""Access door states filled from the Access WebSocket: last access / denied,
method, hub type / firmware / online, emergency mode, sensor wired; and an
Access event that names the door by id / location_id. Run: python3 -m pytest tests"""

import time

import conftest  # noqa: F401  (installs the fake indigo before plugin import)

DOOR = "2508117f-eacf-416e-b4ad-ed5266c033de"

LOG_EVENT = {"event": "access.logs.add", "data": {"_source": {
    "actor": {"display_name": "Access Token"},
    "event": {"type": "access.door.unlock", "result": "ACCESS", "published": 1795816222000},
    "authentication": {"credential_provider": "REMOTE_THROUGH_UAH"},
    "target": [{"type": "UA-Hub-Door-Mini", "id": "cc35"}, {"type": "door", "id": DOOR}]}}}


class Door:
    def __init__(self):
        self.id, self.name, self.deviceTypeId, self.pluginProps = 7, "Front", "accessDoor", {"doorId": DOOR}
        self.states = {}

    def updateStatesOnServer(self, changes):
        for c in changes:
            self.states[c["key"]] = c["value"]

    def updateStateOnServer(self, key, value, **kw):
        self.states[key] = value


def _setup(env):
    p, fake = env
    p._debug = False
    dev = fake.devices.add(Door())
    updated = []
    p.controllers = {1: {"doors": {DOOR: dev.id}}}
    p._update_door_states = lambda cid, door_id: updated.append(door_id)
    return p, dev, updated


def test_last_access_and_denied(env):
    p, dev, _ = _setup(env)
    p._on_access_ws(1, LOG_EVENT)
    assert dev.states["lastAccessUser"] == "Access Token"
    assert dev.states["lastAccessMethod"] == "Remote"
    assert dev.states["lastAccessTime"] == time.strftime(
        "%Y-%m-%d %H:%M:%S", time.localtime(1795816222))
    denied = {"event": "access.logs.add", "data": {"_source": dict(
        LOG_EVENT["data"]["_source"], actor={"display_name": "Stranger"},
        event={"type": "access.door.unlock", "result": "BLOCKED"})}}
    p._on_access_ws(1, denied)
    assert dev.states["lastAccessUser"] == "Access Token"
    assert dev.states["lastDeniedUser"] == "Stranger" and dev.states["lastDeniedTime"]


def test_hub_info_emergency_and_sensor(env):
    p, dev, _ = _setup(env)
    p._on_access_ws(1, {"event": "access.data.v2.device.update", "data": {
        "id": "cc35", "device_type": "UA-Hub-Door-Mini", "firmware": "v1.5.20.0", "online": True,
        "category": ["hub"], "location_id": DOOR,
        "location_states": [{"location_id": DOOR, "dps_connected": True,
                             "emergency": {"software": "lockdown", "hardware": "none"}}]}})
    assert (dev.states["deviceType"], dev.states["firmwareVersion"]) == ("UA-Hub-Door-Mini", "v1.5.20.0")
    assert dev.states["hubOnline"] is True and dev.states["positionSensorConnected"] is True
    assert dev.states["emergency"] == "lockdown"
    assert any("emergency" in w for w in p.logger.warnings)
    p._on_access_ws(1, {"event": "access.data.v2.device.update", "data": {
        "id": "6b00", "device_type": "UVC G6 Pro Entry", "firmware": "v5", "category": ["camera"],
        "location_id": DOOR}})
    assert dev.states["deviceType"] == "UA-Hub-Door-Mini"   # a camera on the door doesn't win


def test_event_naming_door_by_its_own_id(env):
    p, _, updated = _setup(env)
    p._on_access_ws(1, {"event": "access.data.v2.location.update", "data": {"id": DOOR, "state": {}}})
    assert updated == [DOOR]
