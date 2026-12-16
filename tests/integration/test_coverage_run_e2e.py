"""`via coverage run` end to end in real subprocesses (slow; moved out of tests/unit)."""

import os
import subprocess
import sys

import coverage as coverage_lib

from via.commands.coverage_run import discover_source_packages


def _via(cwd, *args):
    return subprocess.run(
        [sys.executable, "-m", "via", *args],
        capture_output=True, text=True, timeout=240, cwd=str(cwd),
    )


def _make_project(root):
    (root / "app.py").write_text("def add(a, b):\n    return a + b\n")
    (root / "test_app.py").write_text(
        "from app import add\n\ndef test_add():\n    assert add(1, 2) == 3\n"
    )


def test_coverage_run_produces_report_and_imports_runs(tmp_path):
    _make_project(tmp_path)
    out = tmp_path / "report.html"

    result = _via(tmp_path, "coverage", "run", "-o", str(out), "--source", "app", "--", "-q", "-p", "no:cacheprovider")

    assert result.returncode == 0, result.stdout + result.stderr
    assert out.exists()
    assert "test_app.py::test_add" in out.read_text()
    assert (tmp_path / ".via" / "test_runs.json").exists()


def test_coverage_run_continues_when_a_test_fails(tmp_path):
    _make_project(tmp_path)
    (tmp_path / "test_bad.py").write_text("def test_bad():\n    assert False\n")
    out = tmp_path / "report.html"

    result = _via(tmp_path, "coverage", "run", "-o", str(out), "--source", "app", "--", "-q")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "some tests failed" in result.stdout
    assert out.exists()


def test_source_auto_discovers_top_level_packages_only(tmp_path):
    (tmp_path / "mypkg" / "sub").mkdir(parents=True)
    (tmp_path / "mypkg" / "__init__.py").write_text("")
    (tmp_path / "mypkg" / "sub" / "__init__.py").write_text("")
    (tmp_path / "mypkg" / "core.py").write_text("def f():\n    return 1\n")
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "__init__.py").write_text("")
    (tmp_path / "tests" / "test_core.py").write_text(
        "from mypkg.core import f\n\ndef test_f():\n    assert f() == 1\n"
    )
    assert _via(tmp_path, "index", ".").returncode == 0

    assert discover_source_packages(str(tmp_path)) == ["mypkg"]


def test_coverage_run_source_auto_runs_end_to_end(tmp_path):
    (tmp_path / "mypkg").mkdir()
    (tmp_path / "mypkg" / "__init__.py").write_text("")
    (tmp_path / "mypkg" / "core.py").write_text("def f():\n    return 1\n")
    (tmp_path / "test_core.py").write_text(
        "from mypkg.core import f\n\ndef test_f():\n    assert f() == 1\n"
    )
    out = tmp_path / "report.html"

    result = _via(tmp_path, "coverage", "run", "-o", str(out), "--source", "auto", "--", "-q")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Auto-detected Python sources: mypkg" in result.stdout
    assert out.exists()




FALLBACK_NOTE = (
    "Note: no Python sources auto-detected; measuring the whole project "
    "(use --source/--js-source to choose)"
)


def test_help_states_new_default():
    result = _via(os.getcwd(), "coverage", "run", "--help")

    flat = " ".join(result.stdout.split())
    assert "`--source auto` (the default)" in flat
    assert "use `--source . --js-source .` to measure the whole project" in flat


def test_coverage_run_fallback_end_to_end_ignores_hostile_user_config(tmp_path, tmp_path_factory):
    outside = tmp_path_factory.mktemp("elsewhere") / "cov.data"
    (tmp_path / "tests").mkdir()
    (tmp_path / "app.py").write_text("def add(a, b):\n    return a + b\n")
    (tmp_path / "tests" / "test_app.py").write_text(
        "import sys, os\nsys.path.insert(0, os.getcwd())\nfrom app import add\n\n"
        "def test_add():\n    assert add(1, 2) == 3\n"
    )
    (tmp_path / ".coveragerc").write_text(
        f"[run]\nsource = nowhere\ndata_file = {outside}\nbranch = true\nomit = docs/100%/*\n"
    )
    out = tmp_path / "report.html"

    result = _via(tmp_path, "coverage", "run", "-o", str(out), "--", "-q", "-p", "no:cacheprovider", "tests")

    assert result.returncode == 0, result.stdout + result.stderr
    assert FALLBACK_NOTE in result.stdout.splitlines()
    assert "Note: ignored [run] source" in result.stdout
    assert (tmp_path / ".coverage").exists()
    assert not outside.exists()
    measured = coverage_lib.CoverageData(basename=str(tmp_path / ".coverage"))
    measured.read()
    names = [os.path.relpath(f, tmp_path) for f in measured.measured_files()]
    assert "app.py" in names and not any(n.startswith("tests") for n in names)


def test_coverage_run_step_one_repeats_parse_warnings(tmp_path):
    # Real subprocesses: the suite-wide conftest otherwise runs `via ...` in-process, which
    # swallows the nested `via index` child's inherited stdout that users actually see.
    from conftest import _real_subprocess_run

    _make_project(tmp_path)
    (tmp_path / "bad.tsx").write_text("export function ok() { return 1; }\nconst x = (;\n")
    out = tmp_path / "report.html"

    def run_once():
        return _real_subprocess_run(
            [sys.executable, "-m", "via", "coverage", "run", "-o", str(out), "--source", "app",
             "--", "-q", "-p", "no:cacheprovider"],
            capture_output=True, text=True, timeout=240, cwd=str(tmp_path),
        )

    first = run_once()
    second = run_once()  # incremental: the warning must survive it

    assert first.returncode == 0, first.stdout + first.stderr
    assert "Parse warnings: 1 file(s)" in first.stdout
    assert "  bad.tsx: syntax error near line 2" in first.stdout
    assert second.returncode == 0, second.stdout + second.stderr
    assert "Parse warnings: 1 file(s)" in second.stdout
    assert "  bad.tsx: syntax error near line 2" in second.stdout
