"""T-NOEXEC: reading and serving commands never start another process (Sprint 29, Switch C1/C3).

VIA never starts another process: indexing, querying, serving, importing contexts and reporting
must stay pure. Tests, not the package, run the test runners.
"""

import ast
import os
import sqlite3
import subprocess
from pathlib import Path

import pytest

from tests.via_runner import run_via

VIA_DIR = Path(__file__).resolve().parent.parent.parent / "via"
SPAWN_MODULES = {"subprocess", "multiprocessing", "pty"}
SPAWN_OS_ATTRS = {"system", "popen", "execv", "execve", "execl", "execlp", "execvp", "spawnl", "spawnv", "fork", "posix_spawn"}


def _spawn_mentions(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found += [a.name for a in node.names if a.name.split(".")[0] in SPAWN_MODULES]
        elif isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in SPAWN_MODULES:
            found.append(node.module)
        elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == "os" and node.attr in SPAWN_OS_ATTRS:
                found.append(f"os.{node.attr}")
    return found


def test_the_spawn_detector_flags_each_way_to_start_a_process(tmp_path):
    sources = {
        "sub.py": "import subprocess\n",
        "pool.py": "from multiprocessing import Pool\n",
        "shell.py": "import os\nos.system('true')\n",
        "clean.py": "import json\nimport os\nos.getcwd()\n",
    }
    for name, text in sources.items():
        (tmp_path / name).write_text(text)

    assert {name: _spawn_mentions(tmp_path / name) for name in sources} == {
        "sub.py": ["subprocess"], "pool.py": ["multiprocessing"], "shell.py": ["os.system"], "clean.py": [],
    }


def test_no_module_can_spawn_processes():
    modules = sorted(VIA_DIR.rglob("*.py"))
    spawners = {str(p.relative_to(VIA_DIR.parent)) for p in modules if _spawn_mentions(p)}

    assert len(modules) > 50  # the scan really covers the package, so an empty result means something
    assert spawners == set()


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
