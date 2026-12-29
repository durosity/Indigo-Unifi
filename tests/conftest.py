"""Stub ``indigo`` with real classes (not MagicMock) before importing plugin.py.

``class Plugin(indigo.PluginBase)`` must resolve to a real class, so the tests
execute the real method bodies. The Plugin is built with ``__new__`` to skip
``__init__`` (it loads asset files); only the attributes the folder code uses
are set.
"""

import logging
import sys
import types
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent / "UniFi.indigoPlugin"
                       / "Contents" / "Server Plugin"))


class FakeFolder:
    def __init__(self, folder_id, name):
        self.id = folder_id
        self.name = name


class FakeFolders:
    """indigo.devices.folders: iterable of folders, KeyError for a missing id."""

    def __init__(self, folders=()):
        self._folders = {f.id: f for f in folders}
        self.raises = None  # set to an exception to simulate "the lookup itself failed"

    def __getitem__(self, folder_id):
        if self.raises is not None:
            raise self.raises
        return self._folders[folder_id]

    def __iter__(self):
        return iter(self._folders.values())


class FakeDevice:
    def __init__(self, dev_id, name="Controller", props=None, type_id="unifiController"):
        self.id = dev_id
        self.name = name
        self.pluginProps = dict(props or {})
        self.deviceTypeId = type_id


class FakeDevices:
    def __init__(self):
        self._devices = {}
        self.folders = FakeFolders()

    def add(self, dev):
        self._devices[dev.id] = dev
        return dev

    def __getitem__(self, dev_id):
        return self._devices[dev_id]

    def __iter__(self):
        return iter(self._devices.values())

    def __contains__(self, dev_id):
        return dev_id in self._devices

    def iter(self, filter=None):  # noqa: A002 - Indigo's signature
        return list(self._devices.values())


class FakePluginBase:
    class StopThread(Exception):
        pass

    def __init__(self, *args, **kwargs):
        self.logger = logging.getLogger("Plugin")

    def didDeviceCommPropertyChange(self, origDev, newDev):
        return "BASE"


def _install_fake_indigo():
    fake = types.ModuleType("indigo")
    fake.PluginBase = FakePluginBase
    fake.Dict = dict
    fake.List = list
    fake.kProtocol = types.SimpleNamespace(Plugin="Plugin")
    fake.devices = FakeDevices()
    fake.device = types.SimpleNamespace(create=None)
    sys.modules["indigo"] = fake
    return fake


_install_fake_indigo()


class _Logger:
    def __init__(self):
        self.warnings, self.errors, self.infos = [], [], []

    def warning(self, msg):
        self.warnings.append(msg)

    def error(self, msg):
        self.errors.append(msg)

    def info(self, msg):
        self.infos.append(msg)

    def debug(self, msg):
        pass


@pytest.fixture
def env():
    """(plugin, fake indigo module). indigo.devices is reset for each test and
    indigo.device.create records its kwargs in ``fake.created``."""
    fake = sys.modules["indigo"]
    fake.devices = FakeDevices()
    fake.created = []

    def create(**kwargs):
        fake.created.append(kwargs)
        return FakeDevice(5000 + len(fake.created), name=kwargs["name"])

    fake.device = types.SimpleNamespace(create=create)

    import plugin
    p = plugin.Plugin.__new__(plugin.Plugin)
    p.logger = _Logger()
    p.controllers = {}
    p._warned_missing_folders = set()
    p._background_buttons = False        # dialog buttons run inline in tests (test_background_buttons turns it on)
    p.deleted_clients = set()
    return p, fake
