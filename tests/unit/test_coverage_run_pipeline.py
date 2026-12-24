"""`via coverage run` pipeline logic, run in-process with indexing/pytest/import/report stubbed (ADR-29-10)."""

import os
import sqlite3
import time
from types import SimpleNamespace

import pytest

from via.commands import coverage_run, source_roots
from via.commands.coverage_run import (
    INDEX_ROW_LIMIT,
    WHOLE_PROJECT_NOTE,
    discover_source_packages_ex,
    pipeline_steps,
    run_pipeline,
)

FALLBACK_NOTE = (
    "Note: no Python sources auto-detected; measuring the whole project "
    "(use --source/--js-source to choose)"
)


def _write_index(root, paths):
    (root / ".via").mkdir(exist_ok=True)
    conn = sqlite3.connect(root / ".via" / "index.db")
    conn.execute("CREATE TABLE IF NOT EXISTS files (id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL)")
    conn.executemany("INSERT OR IGNORE INTO files (path) VALUES (?)", [(p,) for p in paths])
    conn.commit()
    conn.close()


@pytest.fixture
def fake_pipeline(monkeypatch):
    """Run run_pipeline in-process with indexing/pytest/import/report stubbed; record pytest argv/env."""
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(SimpleNamespace(cmd=list(cmd), env=kwargs.get("env")))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(coverage_run.subprocess, "run", fake_run)
    monkeypatch.setattr(coverage_run, "import_contexts", lambda *a, **k: 0)
    monkeypatch.setattr(coverage_run, "generate_coverage_report", lambda *a, **k: 0)
    monkeypatch.delenv("COVERAGE_RCFILE", raising=False)
    return calls


def _pytest_call(calls):
    return next(c for c in calls if "pytest" in c.cmd)


def _make_pkg(root, name="mypkg"):
    (root / name).mkdir(parents=True, exist_ok=True)
    (root / name / "__init__.py").write_text("")


@pytest.mark.parametrize("omitted", [None, [], ["auto"]])
def test_omitted_source_flag_means_auto(tmp_path, fake_pipeline, capsys, omitted):
    _make_pkg(tmp_path)
    _write_index(tmp_path, ["mypkg/__init__.py", "mypkg/core.py", "tests/__init__.py"])

    assert run_pipeline(str(tmp_path), sources=omitted) == 0

    out = capsys.readouterr().out
    assert "Auto-detected Python sources: mypkg" in out
    argv = _pytest_call(fake_pipeline).cmd
    assert "--cov=mypkg" in argv
    assert "--cov-config" not in argv
    assert not (tmp_path / ".via" / "coveragerc").exists()


def test_explicit_source_overrides_auto(tmp_path, fake_pipeline, capsys):
    _make_pkg(tmp_path)
    _make_pkg(tmp_path, "other")
    _write_index(tmp_path, ["mypkg/__init__.py", "other/__init__.py"])

    assert run_pipeline(str(tmp_path), sources=["other"]) == 0

    out = capsys.readouterr().out
    assert "Python sources (--source): other" in out
    assert "Auto-detected" not in out
    argv = _pytest_call(fake_pipeline).cmd
    assert "--cov=other" in argv
    assert "--cov=mypkg" not in argv


def test_src_layout_is_discovered(tmp_path):
    _make_pkg(tmp_path / "src", "pkg")
    _write_index(tmp_path, ["src/pkg/__init__.py", "src/pkg/sub/__init__.py"])

    assert discover_source_packages_ex(str(tmp_path)).roots == ["src/pkg"]


def test_nothing_found_falls_back_to_whole_project_with_rc(tmp_path, fake_pipeline, capsys):
    (tmp_path / "script.py").write_text("x = 1\n")
    (tmp_path / "pyproject.toml").write_text(
        '[tool.coverage.run]\nsource = ["x"]\npatch = ["subprocess"]\nparallel = true\n'
        'sigterm = true\nrelative_files = true\ndata_file = "/tmp/elsewhere"\n'
    )
    _write_index(tmp_path, ["script.py"])

    assert run_pipeline(str(tmp_path)) == 0

    out = capsys.readouterr().out
    assert FALLBACK_NOTE in out.splitlines()
    assert WHOLE_PROJECT_NOTE == FALLBACK_NOTE
    argv = _pytest_call(fake_pipeline).cmd
    assert "--cov=." in argv
    rc = tmp_path / ".via" / "coveragerc"
    assert argv[argv.index("--cov-config") + 1] == str(rc)
    text = rc.read_text()
    assert "tests/*" in text
    assert ".venv/*" in text
    assert "subprocess" in text
    assert "parallel = true" in text
    assert "data_file = .coverage" in text
    assert "source" not in text.replace("sources", "")
    assert oct(os.stat(rc).st_mode & 0o777) == "0o600"


def test_explicit_dot_is_whole_project_opt_out(tmp_path, fake_pipeline, capsys):
    _make_pkg(tmp_path)
    _write_index(tmp_path, ["mypkg/__init__.py"])

    assert run_pipeline(str(tmp_path), sources=["."]) == 0

    argv = _pytest_call(fake_pipeline).cmd
    assert "--cov=." in argv
    assert "--cov-config" in argv
    assert FALLBACK_NOTE not in capsys.readouterr().out


def test_auto_mixed_with_other_values_is_a_usage_error(tmp_path, fake_pipeline, capsys):
    assert run_pipeline(str(tmp_path), sources=["auto", "x"]) == 2

    assert "cannot be combined" in capsys.readouterr().err
    assert fake_pipeline == []


def test_dot_mixed_with_other_values_is_rejected(tmp_path, fake_pipeline):
    _make_pkg(tmp_path)

    assert run_pipeline(str(tmp_path), sources=[".", "mypkg"]) == 2
    assert fake_pipeline == []


@pytest.mark.parametrize("value", ["../x", "/etc", "a,b", "-evil", "a b", "x=y", "C:/x", "nope"])
def test_hostile_explicit_root_is_rejected_before_anything_runs(tmp_path, fake_pipeline, capsys, value):
    assert run_pipeline(str(tmp_path), sources=[value]) == 2

    assert "invalid --source" in capsys.readouterr().err
    assert fake_pipeline == []


def test_hostile_root_is_printed_escaped(tmp_path, fake_pipeline, capsys):
    assert run_pipeline(str(tmp_path), sources=["a\x1b[31m\r\u202e"]) == 2

    err = capsys.readouterr().err
    assert "\x1b" not in err
    assert "\r" not in err
    assert "\u202e" not in err
    assert "\\x1b" in err
    assert "\\u202e" in err


def test_symlink_out_root_is_rejected(tmp_path, tmp_path_factory, fake_pipeline):
    project = tmp_path / "p"
    project.mkdir()
    os.symlink(tmp_path_factory.mktemp("outside"), project / "escape")

    assert run_pipeline(str(project), sources=["escape"]) == 2


def test_hostile_index_rows_are_dropped_and_counted(tmp_path, tmp_path_factory):
    _make_pkg(tmp_path)
    os.symlink(tmp_path_factory.mktemp("outside"), tmp_path / "linked")
    _write_index(tmp_path, [
        "mypkg/__init__.py",
        "../x/__init__.py",
        "/abs/__init__.py",
        "a\\b/__init__.py",
        "linked/__init__.py",
        "a\x1b[31m/__init__.py",
        "bidi\u202e/__init__.py",
    ])

    result = discover_source_packages_ex(str(tmp_path))

    assert result.roots == ["mypkg"]
    assert result.dropped == 6


def test_dropped_roots_are_reported_without_raw_control_chars(tmp_path, fake_pipeline, capsys):
    _make_pkg(tmp_path)
    _write_index(tmp_path, ["mypkg/__init__.py", "evil\x1b]0;pwn\x07/__init__.py"])

    run_pipeline(str(tmp_path))

    out = capsys.readouterr().out
    assert "\x1b" not in out
    assert "\x07" not in out
    assert "1 discovered source root(s) were dropped" in out


def test_index_query_is_bounded_and_flags_truncation(tmp_path):
    _write_index(tmp_path, [f"d{i}/__init__.py" for i in range(INDEX_ROW_LIMIT + 5000)])

    started = time.monotonic()
    result = discover_source_packages_ex(str(tmp_path))
    elapsed = time.monotonic() - started

    assert result.truncated is True
    assert elapsed < 15


def test_discovered_roots_are_capped_at_64(tmp_path):
    for i in range(70):
        _make_pkg(tmp_path, f"pkg{i:02d}")
    _write_index(tmp_path, [f"pkg{i:02d}/__init__.py" for i in range(70)])

    result = discover_source_packages_ex(str(tmp_path))

    assert len(result.roots) == 64
    assert result.dropped == 6


def test_truncation_note_is_printed(tmp_path, fake_pipeline, capsys, monkeypatch):
    monkeypatch.setattr(source_roots, "INDEX_ROW_LIMIT", 3)
    for name in ("mypkg", "a", "b"):
        _make_pkg(tmp_path, name)
    _write_index(tmp_path, ["mypkg/__init__.py", "a/__init__.py", "b/__init__.py", "c/__init__.py"])

    run_pipeline(str(tmp_path))

    assert "discovery was truncated" in capsys.readouterr().out


def test_index_is_opened_read_only(tmp_path):
    _write_index(tmp_path, ["mypkg/__init__.py"])
    (tmp_path / ".via" / "index.db").chmod(0o444)
    before = (tmp_path / ".via" / "index.db").read_bytes()

    discover_source_packages_ex(str(tmp_path))

    assert (tmp_path / ".via" / "index.db").read_bytes() == before


def test_planted_rc_symlink_aborts_whole_project_run(tmp_path, fake_pipeline, capsys):
    (tmp_path / "script.py").write_text("x = 1\n")
    _write_index(tmp_path, ["script.py"])
    victim = tmp_path / "victim"
    victim.write_text("keep")
    (tmp_path / ".via" / "coveragerc").symlink_to(victim)

    assert run_pipeline(str(tmp_path)) == 1

    assert "cannot prepare .via/coveragerc" in capsys.readouterr().err
    assert victim.read_text() == "keep"
    assert not any("pytest" in c.cmd for c in fake_pipeline)


def test_unsafe_user_config_aborts_whole_project_run(tmp_path, fake_pipeline, capsys):
    (tmp_path / "script.py").write_text("x = 1\n")
    (tmp_path / "pyproject.toml").write_text(
        "[tool.coverage.run]\nomit = [" + ",".join(f'"d{i}/*"' for i in range(257)) + "]\n"
    )
    _write_index(tmp_path, ["script.py"])

    assert run_pipeline(str(tmp_path)) == 1
    assert "more than 256" in capsys.readouterr().err


def test_rcfile_env_outside_root_is_ignored_and_not_passed_to_pytest(tmp_path, tmp_path_factory, fake_pipeline, capsys, monkeypatch):
    project = tmp_path / "p"
    project.mkdir()
    _make_pkg(project)
    _write_index(project, ["mypkg/__init__.py"])
    outside = tmp_path_factory.mktemp("o") / "evil.rc"
    outside.write_text("[run]\ntimid = true\n")
    monkeypatch.setenv("COVERAGE_RCFILE", str(outside))

    assert run_pipeline(str(project)) == 0

    assert "outside the project root" in capsys.readouterr().out
    assert "COVERAGE_RCFILE" not in _pytest_call(fake_pipeline).env


def test_c_run_pins_the_ctrace_core(tmp_path, fake_pipeline, capsys, monkeypatch):
    _make_pkg(tmp_path)
    _write_index(tmp_path, ["mypkg/__init__.py"])
    monkeypatch.delenv("COVERAGE_CORE", raising=False)
    assert run_pipeline(str(tmp_path)) == 0
    assert _pytest_call(fake_pipeline).env["COVERAGE_CORE"] == "ctrace"
    assert "COVERAGE_CORE=ctrace" in capsys.readouterr().out


def test_c_run_keeps_a_core_the_user_chose(tmp_path, fake_pipeline, monkeypatch):
    _make_pkg(tmp_path)
    _write_index(tmp_path, ["mypkg/__init__.py"])
    monkeypatch.setenv("COVERAGE_CORE", "pytrace")
    assert run_pipeline(str(tmp_path)) == 0
    assert _pytest_call(fake_pipeline).env["COVERAGE_CORE"] == "pytrace"




# ---------------------------------------------------------------------------
# Review fixes: step numbering (R3), stale-file cleanup (S1), `.via` safety (S4)
# ---------------------------------------------------------------------------

def test_step_numbering_is_computed_from_the_step_list(tmp_path, fake_pipeline, capsys, monkeypatch):
    _make_pkg(tmp_path)
    _write_index(tmp_path, ["mypkg/__init__.py"])
    extra = ("Extra step...", lambda ctx: 0)
    monkeypatch.setattr(coverage_run, "pipeline_steps", lambda *a, **k: [*pipeline_steps(*a, **k), extra])

    assert run_pipeline(str(tmp_path)) == 0

    lines = [ln for ln in capsys.readouterr().out.splitlines() if ln.startswith("[")]
    assert lines == [
        "[1/5] Indexing project...",
        "[2/5] Running tests with per-test coverage...",
        "[3/5] Importing per-test coverage...",
        "[4/5] Generating report...",
        "[5/5] Extra step...",
    ]


def test_a_failing_step_stops_the_pipeline(tmp_path, fake_pipeline, monkeypatch):
    _make_pkg(tmp_path)
    _write_index(tmp_path, ["mypkg/__init__.py"])
    monkeypatch.setattr(coverage_run, "import_contexts", lambda *a, **k: 7)

    assert run_pipeline(str(tmp_path)) == 7


def test_stale_coverage_files_are_removed_but_only_regular_files_in_root(tmp_path, fake_pipeline):
    project = tmp_path / "pa*"
    sibling = tmp_path / "paXX"
    project.mkdir()
    sibling.mkdir()
    (sibling / ".coverage").write_text("sibling data")
    (project / ".coverage").write_text("old")
    (project / ".coverage.host.123").write_text("old shard")
    (project / ".coverage.d").mkdir()
    (project / ".coverage.d" / "keep").write_text("dir content")
    (project / "coveragefile").write_text("unrelated")

    coverage_run._remove_stale_coverage_files(project)

    assert (sibling / ".coverage").read_text() == "sibling data"
    assert not (project / ".coverage").exists()
    assert not (project / ".coverage.host.123").exists()
    assert (project / ".coverage.d" / "keep").read_text() == "dir content"
    assert (project / "coveragefile").exists()


def test_stale_symlink_is_unlinked_without_touching_its_target(tmp_path):
    victim = tmp_path / "victim"
    victim.write_text("precious")
    project = tmp_path / "p"
    project.mkdir()
    (project / ".coverage.x").symlink_to(victim)

    coverage_run._remove_stale_coverage_files(project)

    assert not os.path.lexists(project / ".coverage.x")
    assert victim.read_text() == "precious"


def test_pipeline_survives_a_coverage_dir_in_root(tmp_path, fake_pipeline):
    _make_pkg(tmp_path)
    _write_index(tmp_path, ["mypkg/__init__.py"])
    (tmp_path / ".coverage.d").mkdir()

    assert run_pipeline(str(tmp_path)) == 0


def test_symlinked_via_dir_aborts_before_indexing(tmp_path, tmp_path_factory, fake_pipeline, capsys):
    project = tmp_path / "p"
    project.mkdir()
    (project / "script.py").write_text("x = 1\n")
    target = tmp_path_factory.mktemp("target")
    (target / "test_runs.json").write_text("keep")
    (project / ".via").symlink_to(target)

    assert run_pipeline(str(project)) == 1

    assert "cannot prepare the project workspace" in capsys.readouterr().err
    assert (target / "test_runs.json").read_text() == "keep"
    assert fake_pipeline == []


def test_import_errors_print_escaped_paths(tmp_path, capsys):
    from via.commands.coverage import import_contexts

    missing = tmp_path / "evil\x1b[31m\r‮.cov"
    assert import_contexts(str(tmp_path), str(missing)) == 1

    out = capsys.readouterr().out
    assert "\x1b" not in out
    assert "\r" not in out
    assert "‮" not in out
    assert "\\x1b" in out
