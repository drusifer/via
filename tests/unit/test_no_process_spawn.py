"""T-NOEXEC: reading and serving commands never start another process (Sprint 29, Switch C1/C3).

VIA never starts another process: indexing, querying, serving, importing contexts and reporting
must stay pure. Tests, not the package, run the test runners.
"""

import os
import sqlite3
import subprocess

import pytest

from tests.via_runner import run_via

SPAWN_OS_ATTRS = {"system", "popen", "execv", "execve", "execl", "execlp", "execvp", "spawnl", "spawnv", "fork", "posix_spawn"}


@pytest.fixture
def no_spawn(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("a process was spawned")

    for name in ("run", "Popen", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, refuse)
    for name in SPAWN_OS_ATTRS & set(dir(os)):
        monkeypatch.setattr(os, name, refuse)


@pytest.fixture
def indexed_project(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "pkg" / "core.py").write_text("def f():\n    return 1\n")
    (tmp_path / "web.js").write_text("export function g() { return 2; }\n")
    assert run_via(tmp_path, "index", ".").returncode == 0
    return tmp_path


def test_index_runs_without_spawning(no_spawn, tmp_path):
    (tmp_path / "a.py").write_text("def f():\n    return 1\n")
    (tmp_path / "b.js").write_text("export const g = () => 2;\n")

    assert run_via(tmp_path, "index", ".").returncode == 0


@pytest.mark.parametrize("args", [
    ["stats"],
    ["ask", "-mg", "f", "-tf"],
    ["-mg", "g", "-tf"],
    ["coverage", "report", "-o", "out.html"],
])
def test_read_commands_run_without_spawning(no_spawn, indexed_project, args):
    result = run_via(indexed_project, *args)

    assert "a process was spawned" not in result.stdout + result.stderr
    assert result.returncode in (0, 1)  # report needs coverage data; either way nothing is spawned


def test_the_report_import_runs_without_spawning(no_spawn, indexed_project):
    conn = sqlite3.connect(indexed_project / ".coverage")
    conn.close()

    result = run_via(indexed_project, "coverage", "report", "--coverage-file", ".coverage")

    assert "a process was spawned" not in result.stdout + result.stderr
