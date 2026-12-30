"""plugin.py must load the way Indigo's plugin host loads it.

Indigo runs plugin.py with exec(), so `__file__` is NOT defined, and the plugin's working directory is its Server Plugin
folder. 3.12.41 used `__file__` to find the new protect_events.py module and could not start at all under Indigo
("name '__file__' is not defined"), yet every test passed, because the tests import plugin the ordinary way, where
`__file__` exists. These tests load it the way Indigo does.
"""

import ast
import shutil
import sys
import types
from pathlib import Path

import pytest

import conftest  # noqa: F401  (installs the fake indigo before plugin import)

SERVER = Path(__file__).resolve().parent.parent / "UniFi.indigoPlugin" / "Contents" / "Server Plugin"
SOURCE = (SERVER / "plugin.py").read_text()


def _exec_like_indigo():
    """Run plugin.py in a namespace with no __file__, exactly as the plugin host does."""
    ns = {"__name__": "plugin_loaded_by_exec"}
    exec(compile(SOURCE, "plugin.py", "exec"), ns)
    return ns


@pytest.fixture
def fresh_import_state(monkeypatch, tmp_path):
    """No protect_events loaded yet, the Server Plugin folder not on the path, and we are somewhere else."""
    monkeypatch.delitem(sys.modules, "protect_events", raising=False)
    monkeypatch.setattr(sys, "path", [p for p in sys.path if Path(p or ".").resolve() != SERVER])
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_no_use_of_file_can_raise_when_it_is_missing():
    """Every reference to __file__ must sit inside a try that catches NameError."""
    tree = ast.parse(SOURCE)
    parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id == "__file__":
            cur, guarded = node, False
            while cur in parents:
                cur = parents[cur]
                if isinstance(cur, ast.Try) and any(
                        h.type is not None and "NameError" in ast.dump(h.type) for h in cur.handlers):
                    guarded = True
                    break
            assert guarded, f"__file__ used without a NameError guard at line {node.lineno}"


def test_it_starts_when_the_working_directory_is_the_plugin_folder(fresh_import_state, monkeypatch):
    monkeypatch.chdir(SERVER)                                                         # what Indigo does
    ns = _exec_like_indigo()
    assert "Plugin" in ns and "protect_events" in sys.modules
    assert str(SERVER) in sys.path


def test_it_starts_when_the_folder_is_already_on_the_path_but_the_working_directory_is_elsewhere(fresh_import_state, monkeypatch):
    monkeypatch.setattr(sys, "path", sys.path + [str(SERVER)])
    _exec_like_indigo()
    assert "protect_events" in sys.modules


def test_it_finds_the_module_by_searching_the_installed_plugins_as_a_last_resort(fresh_import_state, monkeypatch, tmp_path):
    folder = tmp_path / "Indigo" / "Plugins" / "Anything.indigoPlugin" / "Contents" / "Server Plugin"
    folder.mkdir(parents=True)
    shutil.copy(SERVER / "protect_events.py", folder / "protect_events.py")
    other = tmp_path / "Indigo" / "Plugins" / "Other.indigoPlugin" / "Contents" / "Server Plugin"
    other.mkdir(parents=True)                                                         # a plugin without the module is skipped
    indigo = sys.modules["indigo"]
    monkeypatch.setattr(indigo, "server", types.SimpleNamespace(getInstallFolderPath=lambda: str(tmp_path / "Indigo")), raising=False)
    _exec_like_indigo()
    assert "protect_events" in sys.modules and str(folder) in sys.path and str(other) not in sys.path


def test_when_the_module_really_is_missing_the_failure_is_an_import_error_not_a_name_error(fresh_import_state, monkeypatch):
    indigo = sys.modules["indigo"]
    monkeypatch.setattr(indigo, "server", types.SimpleNamespace(getInstallFolderPath=lambda: "/nonexistent"), raising=False)
    with pytest.raises(ImportError):
        _exec_like_indigo()


def test_the_module_works_after_being_found_that_way(fresh_import_state, monkeypatch):
    monkeypatch.chdir(SERVER)
    ns = _exec_like_indigo()
    pe = sys.modules["protect_events"]
    assert ns["SMART_DETECT_STATES"] is pe.SMART_DETECT_STATES
    r = pe.interpret_event({}, "c1", {"type": "ring", "id": "r1"}, {}, "now")
    assert r.triggers == ["doorbellRing"]
