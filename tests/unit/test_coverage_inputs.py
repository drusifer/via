"""Standard-format inputs (coverage JSON contexts, JUnit XML) and missing-input guidance."""

import json
import os
import sqlite3
from types import SimpleNamespace

import coverage
import pytest

from tests.via_runner import run_via
from via.commands import coverage as cov
from via.commands import coverage_inputs as ci
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.missing_inputs import index_missing_inputs

JUNIT = (
    '<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" '
    'timestamp="2026-12-22T21:52:19.9-05:00">'
    '<testcase classname="tests.test_x.TestC" name="test_a" time="0.5"/>'
    '<testcase classname="tests.test_x" name="test_b[1]" time="0.25"><failure message="x"/></testcase>'
    '<testcase classname="tests.test_x" name="test_c" time="0.1"><skipped/></testcase>'
    '<testcase classname="tests.test_x" name="test_d" time="0.1"><error message="e"/></testcase>'
    '</testsuite></testsuites>'
)


@pytest.fixture
def proj(tmp_path):
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_x.py").write_text("def test_b(): pass\n")
    return tmp_path


def test_parse_junit_maps_status_and_node_ids(proj):
    (proj / "junit.xml").write_text(JUNIT)
    runs = ci.parse_junit(proj / "junit.xml", {"tests/test_x": ["tests/test_x.py"]})
    assert {k: v["status"] for k, v in runs.items()} == {
        "tests/test_x.py::TestC::test_a": "pass",
        "tests/test_x.py::test_b[1]": "fail",
        "tests/test_x.py::test_c": "skip",
        "tests/test_x.py::test_d": "error",
    }
    assert runs["tests/test_x.py::TestC::test_a"]["duration_seconds"] == 0.5
    assert runs["tests/test_x.py::test_c"]["last_run_at"] == "2026-12-22T21:52:19"


def test_parse_junit_uses_file_attribute(proj):
    (proj / "j.xml").write_text(
        '<testsuite><testcase classname="pkg.test_m.TestK" name="t" file="pkg/test_m.py" time="1"/></testsuite>'
    )
    assert list(ci.parse_junit(proj / "j.xml")) == ["pkg/test_m.py::TestK::t"]


@pytest.mark.parametrize("body", [
    '<!DOCTYPE x [<!ENTITY a "b">]><testsuite/>',
    "<html/>",
    "not xml",
])
def test_parse_junit_rejects_unsafe_or_wrong_files(proj, body):
    (proj / "j.xml").write_text(body)
    with pytest.raises(ci.InputError):
        ci.parse_junit(proj / "j.xml")


def test_covered_lines_from_json_contexts(tmp_path):
    report = {"files": {"m.py": {"contexts": {"1": [""], "2": ["t.py::a|run", "t.py::b|run"]}}}}
    (tmp_path / "c.json").write_text(json.dumps(report))
    assert ci.covered_lines_from_json(tmp_path / "c.json") == {
        "t.py::a": {"m.py": {2}}, "t.py::b": {"m.py": {2}},
    }


def test_json_without_contexts_yields_no_tests(tmp_path):
    (tmp_path / "c.json").write_text(json.dumps({"files": {"m.py": {"executed_lines": [1]}}}))
    assert ci.covered_lines_from_json(tmp_path / "c.json") == {}


@pytest.mark.parametrize("key", ["\u00b2", "\u0663", "9" * 5000, "1" * 10])
def test_s5_non_ascii_or_huge_line_keys_are_skipped_not_a_traceback(tmp_path, key):
    report = {"files": {"m.py": {"contexts": {key: ["t.py::a|run"], "3": ["t.py::a|run"]}}}}
    (tmp_path / "c.json").write_text(json.dumps(report))
    assert ci.covered_lines_from_json(tmp_path / "c.json") == {"t.py::a": {"m.py": {3}}}


def test_s5_cli_does_not_traceback_on_a_hostile_line_key(proj):
    (proj / ".via").mkdir()
    (proj / "coverage.json").write_text(json.dumps({"files": {"m.py": {"contexts": {"\u00b2": ["t.py::a|run"]}}}}))
    result = _via(proj, "coverage", "import-contexts", "coverage.json")
    assert "Traceback" not in result.stderr and result.returncode == EXIT_ERROR


def test_s6_junit_with_too_many_tags_is_refused_before_parsing(proj, monkeypatch):
    (proj / "j.xml").write_text(JUNIT)
    monkeypatch.setattr(ci, "MAX_JUNIT_MARKUP", 5)
    with pytest.raises(ci.InputError, match="XML tags"):
        ci.parse_junit(proj / "j.xml")
    monkeypatch.setattr(ci, "MAX_JUNIT_MARKUP", 10_000)
    assert len(ci.parse_junit(proj / "j.xml")) == 4


def test_missing_input_message_says_what_and_how():
    text = ci.missing_coverage().render()
    assert "--cov-context=test" in text and text.startswith("Missing:")
    note = ci.missing_results().render()
    assert note.startswith("Note:") and "--junitxml=junit.xml" in note


def _indexed(proj):
    (proj / ".via").mkdir()
    (proj / "m.py").write_text("def f():\n    return 1\n")
    with cov.DatabaseStore(str(proj / ".via" / "index.db"), str(proj)) as store:
        store.initialize_schema()
        store.insert_file(str(proj / "tests" / "test_x.py"), "python")
    return proj


def test_import_without_coverage_file_prints_guidance(proj, capsys):
    _indexed(proj)
    assert cov.import_contexts(str(proj), str(proj / ".coverage")) == EXIT_ERROR
    out = capsys.readouterr().out
    assert "not found" in out and "--cov-context=test" in out


def test_import_json_without_contexts_prints_guidance(proj, capsys):
    _indexed(proj)
    (proj / "coverage.json").write_text(json.dumps({"files": {"m.py": {"executed_lines": [1]}}}))
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_ERROR
    assert "per-test contexts" in capsys.readouterr().out


def test_import_json_and_junit_end_to_end(proj, capsys):
    _indexed(proj)
    (proj / "coverage.json").write_text(json.dumps(
        {"files": {"m.py": {"contexts": {"2": ["tests/test_x.py::test_b[1]|run"]}}}}
    ))
    (proj / "junit.xml").write_text(JUNIT)
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_SUCCESS
    with sqlite3.connect(proj / ".via" / "index.db") as db:
        rows = dict(db.execute("SELECT test_id, status FROM test_runs"))
    assert rows["tests/test_x.py::test_b[1]"] == "fail" and len(rows) == 4


def test_import_without_junit_notes_missing_results(proj, capsys):
    _indexed(proj)
    (proj / "coverage.json").write_text(json.dumps(
        {"files": {"m.py": {"contexts": {"2": ["tests/test_x.py::test_b|run"]}}}}
    ))
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_SUCCESS
    assert "--junitxml=junit.xml" in capsys.readouterr().out


# --- shared helpers -------------------------------------------------------------------------------

def _json_cov(proj, name="coverage.json", test="tests/test_x.py::test_b[1]"):
    path = proj / name
    path.write_text(json.dumps({"files": {"m.py": {"contexts": {"2": [f"{test}|run"]}}}}))
    return path


def _sqlite_cov(proj, name=".coverage", context="tests/test_x.py::test_b[1]|run"):
    path = proj / name
    data = coverage.CoverageData(basename=str(path))
    data.set_context(context)
    data.add_lines({str(proj / "m.py"): [2]})
    data.write()
    return path


# --- content-vs-extension detection (STORY-VIA-CIN-1 AC1) ------------------------------------------

def test_kind_is_detected_by_content_not_extension(proj):
    _indexed(proj)
    as_sqlite = _json_cov(proj, name="data.coverage")  # JSON saved under a coverage-ish name
    as_json = _sqlite_cov(proj, name="renamed.json")  # SQLite saved under a .json name
    assert ci.coverage_file_kind(as_sqlite) == "json"
    assert ci.coverage_file_kind(as_json) == "sqlite"
    assert cov.import_contexts(str(proj), str(as_sqlite)) == EXIT_SUCCESS
    assert cov.import_contexts(str(proj), str(as_json)) == EXIT_SUCCESS


# --- malformed / oversize / unmatched ------------------------------------------------------------

def test_malformed_json_coverage_is_one_missing_block(proj, capsys):
    _indexed(proj)
    (proj / "coverage.json").write_text("{not json")
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_ERROR
    assert "Missing: per-test coverage data" in capsys.readouterr().out


def test_malformed_junit_is_an_error_and_writes_nothing(proj, capsys):
    _indexed(proj)
    _json_cov(proj)
    (proj / "junit.xml").write_text("<testsuite><testcase")
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_ERROR
    assert "not valid XML" in capsys.readouterr().out
    with sqlite3.connect(proj / ".via" / "index.db") as db:
        assert db.execute("SELECT count(*) FROM test_runs").fetchone()[0] == 0


def test_oversize_files_are_refused(proj, monkeypatch):
    (proj / "j.xml").write_text(JUNIT)
    monkeypatch.setattr(ci, "MAX_JUNIT_BYTES", 10)
    with pytest.raises(ci.InputError, match="larger than"):
        ci.parse_junit(proj / "j.xml")
    cov_json = _json_cov(proj)
    monkeypatch.setattr(ci, "MAX_COVERAGE_JSON_BYTES", 10)
    with pytest.raises(ci.InputError, match="larger than"):
        ci.covered_lines_from_json(cov_json)
    monkeypatch.setattr(ci, "MAX_COVERAGE_DB_BYTES", 10)
    with pytest.raises(ci.InputError, match="larger than"):
        ci.coverage_file_kind(cov_json)


def test_results_without_a_coverage_context_import_silently(proj, capsys):
    """Subprocess/e2e tests and shared class fixtures legitimately have no per-test context: not an input error."""
    _indexed(proj)
    _json_cov(proj, test="tests/test_other.py::test_z")
    (proj / "junit.xml").write_text(JUNIT)  # four results, none with a context
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_SUCCESS
    assert "Missing:" not in capsys.readouterr().out


# --- symlinks and special files (S2, S3) ----------------------------------------------------------

def test_explicit_junit_symlink_is_refused_not_followed(proj, capsys):
    _indexed(proj)
    _json_cov(proj)
    (proj / "real.xml").write_text(JUNIT)
    os.symlink(proj / "real.xml", proj / "link.xml")
    assert cov.import_contexts(str(proj), str(proj / "coverage.json"), junit_path=str(proj / "link.xml")) == EXIT_ERROR
    assert "symlinks are not followed" in capsys.readouterr().out


def test_explicit_coverage_symlink_is_refused_not_followed(proj, capsys):
    _indexed(proj)
    real = _json_cov(proj, name="real.json")
    os.symlink(real, proj / "link.json")
    assert cov.import_contexts(str(proj), str(proj / "link.json")) == EXIT_ERROR
    assert "symlinks are not followed" in capsys.readouterr().out


def test_sniff_refuses_a_fifo_without_blocking(proj, capsys):
    _indexed(proj)
    os.mkfifo(proj / "pipe.cov")
    assert cov.import_contexts(str(proj), str(proj / "pipe.cov")) == EXIT_ERROR
    assert "not a regular file" in capsys.readouterr().out


def test_discovery_skips_symlinked_candidates(proj):
    (proj / "real.xml").write_text(JUNIT)
    os.symlink(proj / "real.xml", proj / "junit.xml")
    assert ci.find_input(proj, ci.JUNIT_CANDIDATES) is None


# --- XML hardening (S1) ----------------------------------------------------------------------------

_ENTITY_DOC = '<?xml version="1.0" encoding="{enc}"?><!DOCTYPE t [<!ENTITY a "b">]><testsuite><testcase classname="t" name="&a;"/></testsuite>'


@pytest.mark.parametrize("encoding,bom", [
    ("utf-16-le", b""), ("utf-16-be", b""), ("utf-16", b""),
])
def test_doctype_in_any_encoding_is_rejected(proj, encoding, bom):
    declared = "utf-16" if encoding.startswith("utf-16") else encoding
    (proj / "j.xml").write_bytes(bom + _ENTITY_DOC.format(enc=declared).encode(encoding))
    with pytest.raises(ci.InputError, match="DOCTYPE/ENTITY"):
        ci.parse_junit(proj / "j.xml")


@pytest.mark.parametrize("encoding", ["utf-32-le", "cp037"])
def test_encodings_expat_cannot_read_are_refused_too(proj, encoding):
    (proj / "j.xml").write_bytes(_ENTITY_DOC.format(enc=encoding).encode(encoding))
    with pytest.raises(ci.InputError):
        ci.parse_junit(proj / "j.xml")


def test_billion_laughs_is_rejected_before_expansion(proj):
    lols = "".join(f'<!ENTITY l{i} "&l{i - 1};&l{i - 1};&l{i - 1};&l{i - 1};">' for i in range(1, 9))
    body = f'<!DOCTYPE t [<!ENTITY l0 "lol">{lols}]><testsuite><testcase classname="t" name="&l8;"/></testsuite>'
    for encoding in ("utf-8", "utf-16-le"):
        decl = '<?xml version="1.0" encoding="utf-16"?>' if encoding == "utf-16-le" else ""
        (proj / "j.xml").write_bytes((decl + body).encode(encoding))
        with pytest.raises(ci.InputError, match="DOCTYPE/ENTITY"):
            ci.parse_junit(proj / "j.xml")


# --- classname hardening (S4) ----------------------------------------------------------------------

@pytest.mark.parametrize("classname", ["/etc.passwd", "a/b.c", "x\x00y.z", "..", "a\\b.c"])
def test_classname_segments_with_separators_never_probe_paths(proj, classname, monkeypatch):
    monkeypatch.setattr(type(proj), "is_file", lambda self: pytest.fail("the filesystem was probed"))
    result = ci._resolve_classname(classname, "t", None, {"tests/test_x": ["tests/test_x.py"]})
    assert "tests/test_x.py" not in result  # never mapped, so never a path under the project


# --- wording (W1-W6) --------------------------------------------------------------------------------

def test_w1_unusable_explicit_coverage_path_does_not_claim_nothing_was_found(proj, capsys):
    _indexed(proj)
    (proj / "adir").mkdir()
    assert cov.import_contexts(str(proj), str(proj / "adir")) == EXIT_ERROR
    out = capsys.readouterr().out
    assert "adir" in out and "not a regular file" in out
    assert "no coverage file found" not in out and "looked for" not in out


def test_w2_one_headline_per_problem(proj, capsys):
    _indexed(proj)
    assert cov.import_contexts(str(proj), str(proj / "nope.json")) == EXIT_ERROR
    out = capsys.readouterr().out
    assert "Error:" not in out and out.count("Missing:") == 1


def test_w3_missing_contexts_fix_matches_the_file_kind(proj, capsys):
    _indexed(proj)
    (proj / "coverage.json").write_text(json.dumps({"files": {"m.py": {"executed_lines": [1]}}}))
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_ERROR
    assert "  Fix: coverage json --show-contexts" in capsys.readouterr().out
    plain = proj / ".coverage"
    data = coverage.CoverageData(basename=str(plain))
    data.add_lines({str(proj / "m.py"): [2]})  # recorded outside any test context
    data.write()
    assert cov.import_contexts(str(proj), str(plain)) == EXIT_ERROR
    assert "  Fix: pytest --cov=<pkg> --cov-context=test" in capsys.readouterr().out


def test_w4_fix_block_is_split_and_names_the_placeholder():
    text = ci.missing_coverage().render()
    lines = text.splitlines()
    assert any(l.startswith("  Fix: pytest --cov=<pkg> --cov-context=test") and "replace <pkg>" in l for l in lines)
    assert "  For a CI artifact: coverage json --show-contexts -o coverage.json" in lines
    assert "<your_package>" not in text


def test_w5_note_states_the_outcome_and_how_to_add_results(proj, capsys):
    _indexed(proj)
    _json_cov(proj)
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_SUCCESS
    out = capsys.readouterr().out
    assert "Note: imported coverage without pass/fail or duration" in out
    assert "  To add them: pytest --junitxml=junit.xml" in out and "--junit PATH" in out
    assert "Fix:" not in out and "build/test-results/junit.xml" not in out


def test_w6_explicit_missing_junit_is_blocking_and_names_the_path(proj, capsys):
    _indexed(proj)
    _json_cov(proj)
    gone = proj / "ci" / "gone.xml"
    assert cov.import_contexts(str(proj), str(proj / "coverage.json"), junit_path=str(gone)) == EXIT_ERROR
    out = capsys.readouterr().out
    assert out.startswith("Missing: test results (") and "gone.xml not found" in out
    assert "Error:" not in out and "Note:" not in out
    with sqlite3.connect(proj / ".via" / "index.db") as db:
        assert db.execute("SELECT count(*) FROM test_runs").fetchone()[0] == 0


# --- CIN-1.2: partial context sets, core guidance, rerun without JUnit ----------------------------------------

def _json_cov_many(proj, tests):
    path = proj / "coverage.json"
    path.write_text(json.dumps({"files": {"m.py": {"contexts": {"2": [f"{t}|run" for t in tests]}}}}))
    return path


def test_a_fix_lines_tell_python_314_users_to_set_the_core():
    for text in (ci.missing_coverage().render(), ci.missing_contexts(ci.Path("x.coverage")).render()):
        assert "COVERAGE_CORE=ctrace" in text and "core = ctrace" in text


def test_a_help_and_docs_tell_python_314_users_to_set_the_core(proj):
    flat = " ".join(_via(proj, "coverage", "import-contexts", "--help").stdout.split())
    assert "COVERAGE_CORE=ctrace" in flat and "core = ctrace" in flat
    spec = (ci.Path(__file__).resolve().parents[2] / "docs" / "specs" / "test_coverage.md").read_text()
    assert "COVERAGE_CORE=ctrace" in spec


def test_rerun_without_junit_replaces_results_and_says_how_many_were_removed(proj, capsys):
    _indexed(proj)
    cov_file = _json_cov_many(proj, ["tests/test_x.py::test_b[1]"])
    (proj / "junit.xml").write_text(JUNIT)
    assert cov.import_contexts(str(proj), str(cov_file)) == EXIT_SUCCESS
    (proj / "junit.xml").unlink()
    capsys.readouterr()
    assert cov.import_contexts(str(proj), str(cov_file)) == EXIT_SUCCESS
    out = capsys.readouterr().out
    assert "Note: removed 4 earlier test results (status/duration); this import had none. Add --junit PATH to restore them." in out
    with sqlite3.connect(proj / ".via" / "index.db") as db:
        assert db.execute("SELECT count(*) FROM test_runs").fetchone()[0] == 0


def test_rerun_with_junit_or_first_import_prints_no_removal_note(proj, capsys):
    _indexed(proj)
    cov_file = _json_cov_many(proj, ["tests/test_x.py::test_b[1]"])
    assert cov.import_contexts(str(proj), str(cov_file)) == EXIT_SUCCESS
    (proj / "junit.xml").write_text(JUNIT)
    assert cov.import_contexts(str(proj), str(cov_file)) == EXIT_SUCCESS
    assert cov.import_contexts(str(proj), str(cov_file)) == EXIT_SUCCESS
    assert "removed" not in capsys.readouterr().out


def test_report_with_zero_test_cases_is_not_called_missing(proj, capsys):
    _indexed(proj)
    cov_file = _json_cov_many(proj, ["tests/test_x.py::test_b[1]"])
    (proj / "junit.xml").write_text('<testsuites><testsuite name="pytest"/></testsuites>')
    assert cov.import_contexts(str(proj), str(cov_file)) == EXIT_SUCCESS
    out = capsys.readouterr().out
    assert "no test cases in" in out and "junit.xml" in out
    assert "no JUnit XML report found" not in out


# --- CLI ------------------------------------------------------------------------------------------------

_via = run_via


def test_help_describes_the_standard_inputs(proj):
    out = _via(proj, "coverage", "import-contexts", "--help").stdout
    flat = " ".join(out.split())
    assert "--junit" in flat and "JUnit XML" in flat and "pytest --junitxml=junit.xml" in flat
    assert "coverage json --show-contexts" in flat and "coverage.json" in flat


def test_cli_without_any_file_says_what_was_looked_for(proj):
    result = _via(proj, "coverage", "import-contexts")
    assert result.returncode == EXIT_ERROR
    assert "no coverage file found; looked for .coverage, coverage.json" in result.stdout


def test_managed_run_still_imports_outcomes_when_no_context_was_recorded(proj, capsys):
    _indexed(proj)
    (proj / "coverage.json").write_text(json.dumps({"files": {"m.py": {"executed_lines": [1]}}}))
    (proj / "junit.xml").write_text(JUNIT)
    assert cov.import_contexts(str(proj), str(proj / "coverage.json"), require_contexts=False) == EXIT_SUCCESS
    with sqlite3.connect(proj / ".via" / "index.db") as db:
        assert db.execute("SELECT count(*) FROM test_runs").fetchone()[0] == 4
    assert "Missing:" not in capsys.readouterr().out


# --- CIN-3.1: guidance from index state (report and web share it) ---------------------------------

def _store(edges, runs):
    return SimpleNamespace(index_has_inputs=lambda: (edges, runs))


@pytest.mark.parametrize("edges,runs,needle,blocking", [
    (False, False, "per-test coverage data", True),
    (False, True, "per-test contexts", True),
    (True, False, "test results", False),
])
def test_index_missing_inputs_cases_end_with_the_import_step(edges, runs, needle, blocking):
    (item,) = index_missing_inputs(_store(edges, runs))
    assert needle in item.what and item.blocking is blocking
    assert item.render().rstrip().endswith("via coverage import-contexts")


def test_index_missing_inputs_empty_when_complete():
    assert index_missing_inputs(_store(True, True)) == []


def test_to_dict_carries_fields_and_prerendered_text():
    item = ci.missing_results()
    data = item.to_dict()
    assert data["text"] == item.render() and data["blocking"] is False and data["what"] == item.what


def test_report_prints_guidance_for_an_empty_index(proj, capsys):
    from via.commands.coverage_report import generate_coverage_report

    _indexed(proj)
    generate_coverage_report(str(proj), str(proj / "r.html"))
    out = capsys.readouterr().out
    assert "Missing: per-test coverage data" in out and "via coverage import-contexts" in out


def test_report_is_silent_about_inputs_when_complete(proj, capsys):
    from via.commands.coverage_report import generate_coverage_report

    _indexed(proj)
    run_via(proj, "index", str(proj))
    (proj / "coverage.json").write_text(json.dumps(
        {"files": {str(proj / "m.py"): {"contexts": {"2": ["tests/test_x.py::test_b|run"]}}}}
    ))
    (proj / "junit.xml").write_text(
        '<testsuites><testsuite name="p"><testcase classname="tests.test_x" name="test_b" time="0.25"/></testsuite></testsuites>'
    )
    assert cov.import_contexts(str(proj), str(proj / "coverage.json")) == EXIT_SUCCESS
    capsys.readouterr()
    generate_coverage_report(str(proj), str(proj / "r.html"))
    out = capsys.readouterr().out
    assert "Missing:" not in out and "Note:" not in out
