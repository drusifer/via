"""Unit tests for `via coverage report` (standalone HTML test quality report)."""

import json
import sqlite3
import subprocess
import sys

import coverage

from tests.junit_runs import write_junit
from via.commands.coverage import import_contexts
from via.commands.coverage_report import (
    generate_coverage_report,
    render_test_quality_html,
)
from via.commands.coverage_unified import build_unified_quality_data
from via.db.store import DatabaseStore


def _run(cwd, *args):
    return subprocess.run(
        [sys.executable, "-m", "via", *args],
        capture_output=True, text=True, timeout=60, cwd=str(cwd),
    )


def _seed_project(tmp_path):
    """Create a small indexed project with two functions and three tests."""
    src = tmp_path / "app.py"
    src.write_text(
        "def alpha(flag):\n"
        "    if flag:\n"
        "        return 1\n"
        "    return 2\n\n"
        "def beta():\n"
        "    return 3\n"
    )
    tests_dir = tmp_path / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_app.py").write_text(
        "import pytest\n"
        "from app import alpha, beta\n\n"
        "def test_fast_alpha():\n"
        "    assert alpha(True) == 1\n"
        "    assert alpha(False) == 2\n\n"
        "def test_slow_duplicate_alpha():\n"
        "    assert alpha(True) == 1\n\n"
        "def test_slow_zero():\n"
        "    assert True\n"
    )
    assert _run(tmp_path, "index", str(tmp_path)).returncode == 0
    return src


def test_modern_report_accepts_imported_line_only_coverage_without_branch_diagnostics(tmp_path):
    src = _seed_project(tmp_path)
    data_file = tmp_path / '.coverage'
    test_id = 'tests/test_app.py::test_fast_alpha'
    cov_data = coverage.CoverageData(basename=str(data_file))
    cov_data.set_context(test_id)
    cov_data.add_lines({str(src): {2, 3}})
    cov_data.write()
    write_junit(tmp_path / 'junit.xml', {
        test_id: {'status': 'pass', 'duration_seconds': 0.1, 'last_run_at': '2026-12-21T00:00:00'},
    })
    assert import_contexts(str(tmp_path), str(data_file)) == 0
    for artifact in (data_file, tmp_path / 'missing.coverage'):
        report = tmp_path / 'modern.html'
        assert generate_coverage_report(str(tmp_path), str(report), coverage_file=str(artifact)) == 0
        payload = json.JSONDecoder().raw_decode(report.read_text().split('const DATA = ', 1)[1])[0]
        view = payload['coverage_projection']['selections']['symbols|all|all|captured']
        assert (view['covered'], view['eligible'], view['totals']['tests']) == (1, 2, 1)


def test_render_html_escapes_script_closing_tags():
    payload = {
        "generated_at": "2026-11-25 00:00 UTC",
        "tests": [{
            "test_id": "tests/t.py::test_</script><img onerror=1>",
            "file": "tests/t.py", "status": "pass", "dur": 1.0, "cov": 0, "asserts": 1, "flag": "ok",
        }],
    }
    html = render_test_quality_html(payload)
    assert "</script><img" not in html
    assert "\\u003c/script\\u003e\\u003cimg" in html


def test_cli_coverage_report_writes_standalone_html(tmp_path):
    src = _seed_project(tmp_path)
    data_file = tmp_path / ".coverage"
    cov_data = coverage.CoverageData(basename=str(data_file))
    cov_data.set_context("tests/test_app.py::test_fast_alpha")
    cov_data.add_arcs({str(src): {(1, 2), (2, 3)}})
    cov_data.write()

    write_junit(tmp_path / "junit.xml", {
        "tests/test_app.py::test_fast_alpha": {
            "status": "pass", "duration_seconds": 0.01, "last_run_at": "2026-11-25T00:00:00",
        },
    })
    assert import_contexts(str(tmp_path), str(data_file)) == 0

    out_file = tmp_path / "out" / "quality.html"
    rc = generate_coverage_report(str(tmp_path), output_path=str(out_file), coverage_file=str(data_file))
    assert rc == 0
    assert out_file.is_file()
    content = out_file.read_text(encoding="utf-8")
    assert "VIA Test Quality Report" in content
    assert "test_fast_alpha" in content
    assert "Agent Instructions" in content
    assert "Prevent shared-resource flakiness" in content
    assert "Test Pyramid" in content
    assert "Coverage Safety Net" not in content

    # Also exercise CLI subcommand dispatch via `via coverage report`
    cli_out = tmp_path / "out" / "cli_quality.html"
    res = _run(tmp_path, "coverage", "report", "-o", str(cli_out))
    assert res.returncode == 0, res.stderr
    assert cli_out.is_file()


def test_coverage_safety_net_detects_newly_uncovered_regression_and_is_idempotent(tmp_path):
    src = _seed_project(tmp_path)
    data_file = tmp_path / ".coverage"

    # Run 1: both `alpha` (lines 2-4) and `beta` (line 7) are covered
    cov1 = coverage.CoverageData(basename=str(data_file))
    cov1.set_context("tests/test_app.py::test_fast_alpha")
    cov1.add_arcs({str(src): {(1, 2), (2, 3), (2, 4), (6, 7)}})
    cov1.write()
    write_junit(tmp_path / "junit.xml", {
        "tests/test_app.py::test_fast_alpha": {
            "status": "pass", "duration_seconds": 0.01, "last_run_at": "2026-11-25T00:00:00",
        },
    })
    assert import_contexts(str(tmp_path), str(data_file)) == 0

    with DatabaseStore(str(tmp_path / ".via" / "index.db"), str(tmp_path)) as store:
        run1 = build_unified_quality_data(store, str(data_file))
    overview = "symbols|all|all|captured"
    assert len(run1["coverage"]["history"]["runs"]) == 1
    assert run1["coverage_projection"]["selections"][overview]["covered"] == 2

    # Run 2: `beta` loses coverage
    data_file.unlink()
    cov2 = coverage.CoverageData(basename=str(data_file))
    cov2.set_context("tests/test_app.py::test_fast_alpha")
    cov2.add_arcs({str(src): {(1, 2), (2, 3), (2, 4)}})
    cov2.write()
    assert import_contexts(str(tmp_path), str(data_file)) == 0

    with DatabaseStore(str(tmp_path / ".via" / "index.db"), str(tmp_path)) as store:
        run2 = build_unified_quality_data(store, str(data_file))
        # Re-running on the same .coverage must stay idempotent and preserve the regression diff
        run2_repeat = build_unified_quality_data(store, str(data_file))

    selection = run2["coverage_projection"]["selections"][overview]
    assert selection["covered"] == 1  # `beta` lost its coverage
    runs = run2["coverage"]["history"]["runs"]
    assert [run["projection"]["selections"][overview]["covered"] for run in runs] == [2, 1]
    assert run2_repeat["coverage"]["history"]["runs"] == runs  # the same capture is idempotent: no new dated run
    uncovered = {target["label"] for index, target in enumerate(run2["coverage_projection"]["targets"]["symbols"])
                 if index in selection["measured_targets"] and index not in selection["covered_targets"]}
    assert "beta" in uncovered
    html = render_test_quality_html(run2)
    assert "scatter-mode-toggle" in html
    assert "before-after-card" in html
    assert "symbol-lookup-card" in html
    syms_by_label = {t["label"]: t["tests"] for t in run2["coverage_projection"]["targets"]["symbols"]
                     if t["path"] == "app.py"}
    assert [run2["tests"][i]["test_id"] for i in syms_by_label["alpha"]] == ["tests/test_app.py::test_fast_alpha"]
    assert syms_by_label["beta"] == []


def test_only_assert_underscore_and_assert_camel_calls_count_as_assertions(tmp_path):
    from via.commands.coverage_report import _analyze_test_file_ast

    tf = tmp_path / "test_names.py"
    tf.write_text(
        "class T:\n"
        "    def test_unittest(self):\n        self.assertEqual(1, 1)\n"
        "    def test_lookalikes(self):\n        assertion_helper(1)\n        asserted()\n"
    )
    info = _analyze_test_file_ast(str(tf))
    assert info[("T", "test_unittest")][0] == 1
    assert info[("T", "test_lookalikes")][0] == 0 and "no-asserts" in info[("T", "test_lookalikes")][1]


def test_ast_assertion_smell_detection_catches_false_greens_without_flagging_helpers(tmp_path):
    from via.commands.coverage_report import _analyze_test_file_ast

    tf = tmp_path / "test_smells.py"
    tf.write_text(
        "import pytest\n\n"
        "def _check_positive(val):\n"
        "    assert val > 0\n\n"
        "@pytest.fixture\n"
        "def test_fixture_named_like_test():\n"
        "    return 42\n\n"
        "def test_clean_with_helper():\n"
        "    _check_positive(1)\n\n"
        "def test_clean_literal_loop():\n"
        "    for v in (1, 2, 3):\n"
        "        assert v > 0\n\n"
        "def test_tautology():\n"
        "    assert True\n\n"
        "def test_broad_raises():\n"
        "    with pytest.raises(Exception):\n"
        "        raise ValueError('boom')\n\n"
        "def test_conditional_only(items):\n"
        "    for x in items:\n"
        "        assert x > 0\n\n"
        "def test_swallowed_assert():\n"
        "    try:\n"
        "        assert 1 == 2\n"
        "    except Exception:\n"
        "        pass\n\n"
        "def test_no_asserts():\n"
        "    x = 1 + 1\n\n"
        "def test_mock_only_asserts(m):\n"
        "    m.assert_called_once_with(1)\n\n"
        "def test_mock_plus_value_assert(m):\n"
        "    m.assert_called_once()\n"
        "    assert m.return_value == 1\n"
    )
    info = _analyze_test_file_ast(str(tf))
    assert info[(None, "test_fixture_named_like_test")][1] == []
    assert info[(None, "test_clean_with_helper")][1] == []
    assert info[(None, "test_clean_literal_loop")][1] == []
    assert info[(None, "test_mock_plus_value_assert")][1] == []
    assert "tautology" in info[(None, "test_tautology")][1]
    assert "broad-raises" in info[(None, "test_broad_raises")][1]
    assert "conditional-only" in info[(None, "test_conditional_only")][1]
    assert "swallowed-assert" in info[(None, "test_swallowed_assert")][1]
    assert "no-asserts" in info[(None, "test_no_asserts")][1]
    assert "mock-only-asserts" in info[(None, "test_mock_only_asserts")][1]


def test_shared_fixture_attribution_suppresses_false_slow_zero(tmp_path):
    src = _seed_project(tmp_path)
    (tmp_path / "tests" / "test_shared.py").write_text(
        "import pytest\n"
        "from app import alpha\n\n"
        "@pytest.fixture(scope='module')\n"
        "def live_daemon():\n"
        "    return alpha(True)\n\n"
        "@pytest.fixture(scope='class')\n"
        "def step_result(live_daemon):\n"
        "    return live_daemon\n\n"
        "class TestShared:\n"
        "    def test_first(self, live_daemon):\n"
        "        assert live_daemon == 1\n\n"
        "    def test_second(self, step_result):\n"
        "        assert step_result == 1\n"
    )
    assert _run(tmp_path, "index", str(tmp_path)).returncode == 0

    data_file = tmp_path / ".coverage"
    cov_data = coverage.CoverageData(basename=str(data_file))
    # Only test_first gets coverage attributed (simulating a shared module daemon)
    cov_data.set_context("tests/test_shared.py::TestShared::test_first")
    cov_data.add_arcs({str(src): {(1, 2), (2, 3)}})
    cov_data.write()

    write_junit(tmp_path / "junit.xml", {
        "tests/test_shared.py::TestShared::test_first": {
            "status": "pass", "duration_seconds": 0.2, "last_run_at": "2026-11-25T00:00:00",
        },
        "tests/test_shared.py::TestShared::test_second": {
            "status": "pass", "duration_seconds": 0.8, "last_run_at": "2026-11-25T00:00:00",
        },
    })
    assert import_contexts(str(tmp_path), str(data_file)) == 0

    with DatabaseStore(str(tmp_path / ".via" / "index.db"), str(tmp_path)) as store:
        payload = build_unified_quality_data(store, str(data_file), slow_threshold=0.5)

    by_id = {t["test_id"]: t for t in payload["tests"]}
    second = by_id["tests/test_shared.py::TestShared::test_second"]
    assert second["shared_fixture"] is not None
    assert "live_daemon" in second["shared_fixture"]
    model = payload["coverage_projection"]
    view = model["selections"]["symbols|all|all|captured"]
    flags = {payload["tests"][row[0]]["test_id"]: row[model["test_columns"].index("flag")]
             for row in model["test_metrics"][view["test_metrics"]]}
    assert flags["tests/test_shared.py::TestShared::test_second"] == "ok"  # not a false slow-zero


def test_module_coverage_reader_excludes_tests_venv_and_hidden_in_every_mode(tmp_path):
    import coverage

    from via.commands.coverage_report import _compute_module_coverage

    files = ["app.py", "tests/test_app.py", ".venv/lib/dep.py", "node_modules/x/y.py", ".hidden/h.py", "foo.egg-info/e.py"]
    measured = {}
    for rel in files:
        path = tmp_path / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("a = 1\nb = 2\nc = 3\n")
        measured[str(path)] = [1]
    data = coverage.CoverageData(basename=str(tmp_path / ".coverage"))
    data.add_lines(measured)
    data.write()

    summary = _compute_module_coverage(str(tmp_path / ".coverage"), str(tmp_path))

    assert [m["file"] for m in summary["low_modules"]] == ["app.py"]
    assert summary["stmts"] == 3


def test_cli_coverage_report_refreshes_a_stale_index(tmp_path):
    """The report never runs on an index that disagrees with the files: deleted code and symbols are pruned first."""
    _seed_project(tmp_path)
    (tmp_path / "extra.py").write_text("def doomed():\n    return 0\n")
    assert _run(tmp_path, "index", str(tmp_path)).returncode == 0
    (tmp_path / "extra.py").unlink()
    (tmp_path / "app.py").write_text("def alpha(flag):\n    return 1\n")  # beta removed
    with sqlite3.connect(tmp_path / ".via" / "index.db") as conn:  # the last index ran seconds ago; age it past the fresh window
        conn.execute("UPDATE metadata SET value = '0' WHERE key = 'last_index_finished'")

    _run(tmp_path, "coverage", "report", "-o", str(tmp_path / "out.html"))

    conn = sqlite3.connect(tmp_path / ".via" / "index.db")
    names = {row[0] for row in conn.execute("SELECT symbol_name FROM symbols WHERE symbol_type = 'function'")}
    conn.close()
    assert "doomed" not in names
    assert "beta" not in names
    assert "alpha" in names


def _write_coverage_and_junit(tmp_path, src, lines):
    """What the project's own test run leaves behind: `.coverage` with one per-test context, and junit.xml."""
    cov = coverage.CoverageData(basename=str(tmp_path / ".coverage"))
    cov.set_context("tests/test_app.py::test_fast_alpha")
    cov.add_lines({str(src): lines})
    cov.write()
    write_junit(tmp_path / "junit.xml", {
        "tests/test_app.py::test_fast_alpha": {
            "status": "pass", "duration_seconds": 0.01, "last_run_at": "2026-11-25T00:00:00",
        },
    })


def _covered_symbols(tmp_path):
    with sqlite3.connect(tmp_path / ".via" / "index.db") as conn:
        return {row[0] for row in conn.execute(
            "SELECT s.symbol_name FROM symbol_references r JOIN symbols s ON s.id = r.from_symbol_id "
            "WHERE r.reference_type = 'covered-by'")}


def test_report_alone_imports_what_the_tests_wrote_and_writes_the_report(tmp_path):
    src = _seed_project(tmp_path)
    _write_coverage_and_junit(tmp_path, src, {1, 2, 3})
    out = tmp_path / "out" / "quality.html"

    result = _run(tmp_path, "coverage", "report", "-o", str(out))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Imported per-test covered-by relationships" in result.stdout
    assert out.is_file() and "test_fast_alpha" in out.read_text(encoding="utf-8")
    assert "alpha" in _covered_symbols(tmp_path)


def test_report_reindexes_before_it_imports(tmp_path):
    """Code added after the last index is in the index by the time the contexts are mapped onto symbols."""
    src = _seed_project(tmp_path)
    src.write_text(src.read_text() + "\ndef gamma():\n    return 4\n")  # lines 9-10, new since the index
    with sqlite3.connect(tmp_path / ".via" / "index.db") as conn:  # the index ran seconds ago; age it past the fresh window
        conn.execute("UPDATE metadata SET value = '0' WHERE key = 'last_index_finished'")
    _write_coverage_and_junit(tmp_path, src, {10})

    result = _run(tmp_path, "coverage", "report", "-o", str(tmp_path / "quality.html"))

    assert result.returncode == 0, result.stdout + result.stderr
    assert "gamma" in _covered_symbols(tmp_path)


def test_report_with_nothing_to_import_names_what_is_missing_and_fails(tmp_path):
    _seed_project(tmp_path)

    result = _run(tmp_path, "coverage", "report", "-o", str(tmp_path / "quality.html"))

    assert result.returncode != 0
    assert "no coverage file found; looked for .coverage, coverage.json" in result.stdout
    assert not (tmp_path / "quality.html").exists()


def test_a_repeat_report_with_unchanged_inputs_skips_the_import(tmp_path):
    src = _seed_project(tmp_path)
    _write_coverage_and_junit(tmp_path, src, {1, 2, 3})
    out = ["-o", str(tmp_path / "quality.html")]
    assert "Imported per-test covered-by relationships" in _run(tmp_path, "coverage", "report", *out).stdout

    repeat = _run(tmp_path, "coverage", "report", *out)

    assert repeat.returncode == 0, repeat.stdout + repeat.stderr
    assert "Imports are up to date" in repeat.stdout
    assert "Imported per-test covered-by relationships" not in repeat.stdout
    assert "alpha" in _covered_symbols(tmp_path)  # the earlier import is still there


def test_new_test_results_are_imported_again(tmp_path):
    src = _seed_project(tmp_path)
    _write_coverage_and_junit(tmp_path, src, {1, 2, 3})
    out = ["-o", str(tmp_path / "quality.html")]
    _run(tmp_path, "coverage", "report", *out)
    (tmp_path / ".coverage").unlink()
    _write_coverage_and_junit(tmp_path, src, {6, 7})  # a new run: beta only

    result = _run(tmp_path, "coverage", "report", *out)

    assert "Imported per-test covered-by relationships" in result.stdout
    assert _covered_symbols(tmp_path) == {"beta"}


def test_a_reindexed_source_file_is_imported_again(tmp_path):
    """Re-indexing a changed file drops its covered-by edges, so identical inputs still need an import."""
    src = _seed_project(tmp_path)
    _write_coverage_and_junit(tmp_path, src, {1, 2, 3})
    out = ["-o", str(tmp_path / "quality.html")]
    _run(tmp_path, "coverage", "report", *out)
    src.write_text(src.read_text() + "\n# touched\n")
    with sqlite3.connect(tmp_path / ".via" / "index.db") as conn:
        conn.execute("UPDATE metadata SET value = '0' WHERE key = 'last_index_finished'")

    result = _run(tmp_path, "coverage", "report", *out)

    assert "Imported per-test covered-by relationships" in result.stdout
    assert "alpha" in _covered_symbols(tmp_path)
