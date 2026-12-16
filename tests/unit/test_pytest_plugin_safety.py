"""The pytest plugin writes `.via/test_runs.json` through the safe-write helper (S4)."""

import json
from types import SimpleNamespace

from via import pytest_plugin


def _session(root):
    return SimpleNamespace(config=SimpleNamespace(rootdir=str(root)))


def test_plugin_writes_runs_with_mode_0600(tmp_path, monkeypatch):
    monkeypatch.setattr(pytest_plugin, "_TEST_RUNS", {"t::a": {"duration": 0.5, "status": "pass"}})

    pytest_plugin.pytest_sessionfinish(_session(tmp_path), 0)

    path = tmp_path / ".via" / "test_runs.json"
    assert json.loads(path.read_text())["t::a"]["status"] == "pass"
    assert oct(path.stat().st_mode & 0o777) == "0o600"


def test_plugin_does_not_write_through_a_symlinked_via_dir(tmp_path, monkeypatch, capsys):
    victim = tmp_path / "victim"
    victim.mkdir()
    project = tmp_path / "p"
    project.mkdir()
    (project / ".via").symlink_to(victim)
    monkeypatch.setattr(pytest_plugin, "_TEST_RUNS", {"t::a": {"duration": 0.5, "status": "pass"}})

    pytest_plugin.pytest_sessionfinish(_session(project), 0)

    assert list(victim.iterdir()) == []
    assert "could not write" in capsys.readouterr().err
