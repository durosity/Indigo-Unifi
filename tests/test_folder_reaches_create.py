"""The chosen folder must reach indigo.device.create from each creation loop."""

import pytest

from conftest import FakeDevice, FakeFolder, FakeFolders

CTRL = 101


class _Protect:
    def get_cameras(self):
        return [{"id": "c1", "name": "Cam"}]

    def get_sensors(self):
        return [{"id": "s1", "name": "Sensor"}]


class _Access:
    def get_doors(self):
        return [{"id": "d1", "name": "Door"}]


class _Network:
    def get_device(self, mac):
        return {"port_table": [{"port_idx": 1, "name": "P1"}]}


@pytest.mark.parametrize("method,vd_extra,device_type", [
    ("createCameraDevices", {}, "protectCamera"),
    ("createSensorDevices", {}, "protectSensor"),
    ("createAccessDoors", {}, "accessDoor"),
    ("createPortDevices", {"parentDevice": "300"}, "unifiPort"),
])
def test_chosen_folder_reaches_device_create(env, method, vd_extra, device_type):
    p, fake = env
    fake.devices.folders = FakeFolders([FakeFolder(7, "Mine")])
    fake.devices.add(FakeDevice(CTRL))
    fake.devices.add(FakeDevice(300, name="Switch", props={"deviceMac": "aa"},
                                type_id="networkDevice"))
    p._debug = False
    p.controllers = {CTRL: {"protect_api": _Protect(), "access_api": _Access(),
                            "network_api": _Network()}}
    vd = {"controllerId": str(CTRL), "createFolderId": "7", "createResult": ""}
    vd.update(vd_extra)
    getattr(p, method)(vd, "unifiController", CTRL)
    made = [k for k in fake.created if k["deviceTypeId"] == device_type]
    assert made, f"{device_type} was not created"
    assert all(k.get("folder") == 7 for k in made)
