"""A checked-in reference is read-only; generated refresh candidates stay under .via."""

import json
import os
import re
from pathlib import Path

import pytest

from tests.unit.test_coverage_history_mixed import _run
from tests.unit.test_coverage_report_unified import _write_python
from tests.unit.test_coverage_report_unified import root  # noqa: F401
from via.commands import coverage_history as history
from via.commands.coverage_report import generate_coverage_report
from via.commands.coverage_unified import build_unified_quality_data
from via.db.store import DatabaseStore


def _pin(path, snapshot=None, version=1):
    content = json.dumps({"version": version, "snapshot": snapshot or {"total_dur": 999, "recorded_at": None}})
    (path / "coverage-baseline.json").write_text(content)
    return content.encode()


def test_reference_is_pinned_separately_from_rolling_runs_and_never_advanced(tmp_path):
    original = _pin(tmp_path)
    first = _run(tmp_path, "first")
    second = _run(tmp_path, "second")
    assert first["baseline"]["snapshot"]["total_dur"] == 999
    assert first["baseline"]["current"]["total_dur"] == 5
    assert "history" not in first
    assert len(second["history"]["runs"]) == 2
    assert all(run["total_dur"] == 5 for run in second["history"]["runs"])
    assert (tmp_path / "coverage-baseline.json").read_bytes() == original


@pytest.mark.parametrize("content", ["not json", '{"version":2,"snapshot":{"total_dur":1}}', '{"version":true,"snapshot":{"total_dur":1}}', '{"version":1,"snapshot":{}}'])
def test_invalid_reference_is_untouched_and_reports_clear_rolling_fallback(tmp_path, content):
    reference = tmp_path / "coverage-baseline.json"
    reference.write_text(content)
    result = _run(tmp_path)
    assert "baseline" not in result
    assert "Checked-in baseline unavailable" in result["baseline_notice"]
    assert reference.read_text() == content


@pytest.mark.parametrize("pinned", [True, False])
def test_successful_report_writes_validated_candidate_without_touching_reference(root, pinned):  # noqa: F811
    data = _write_python(root)
    original = _pin(root) if pinned else None
    output = root / "report.html"
    assert generate_coverage_report(str(root), str(output), coverage_file=str(data)) == 0
    payload = json.loads(re.search(r"const DATA = (.*?);\n", output.read_text(), re.S).group(1))
    candidate = root / ".via" / "coverage_baseline_candidate.json"
    snapshot = json.loads(candidate.read_text())["snapshot"]
    assert json.loads(candidate.read_text())["version"] == 1
    assert snapshot["total_dur"] == payload["kpis"]["total_dur"]
    assert snapshot["breadth_by_lang"] == payload["breadth_by_lang"]
    assert sum(row[0] for row in payload["breadth_by_lang"]["python"]) == 2
    if pinned:
        assert {key: value for key, value in snapshot.items() if key != "scatter_points"} == payload["coverage"]["baseline"]["current"]
        assert len(snapshot["scatter_points"]) == len(payload["tests"])
    assert oct(candidate.stat().st_mode & 0o777) == "0o600"
    if pinned:
        assert (root / "coverage-baseline.json").read_bytes() == original
    else:
        assert not (root / "coverage-baseline.json").exists()


@pytest.mark.parametrize("alias", ["direct", "symlink", "hardlink", "reference-symlink", "candidate"])
def test_report_output_cannot_overwrite_reference_or_an_alias(tmp_path, alias, capsys):
    original = _pin(tmp_path)
    reference = tmp_path / "coverage-baseline.json"
    output = reference
    if alias in ("symlink", "hardlink"):
        output = tmp_path / "report.html"
        if alias == "symlink":
            output.symlink_to(reference)
        else:
            os.link(reference, output)
    if alias == "reference-symlink":
        output = tmp_path / "original.json"
        reference.rename(output)
        reference.symlink_to(output)
    if alias == "candidate":
        output = tmp_path / ".via" / "coverage_baseline_candidate.json"
    assert generate_coverage_report(str(tmp_path), str(output)) != 0
    assert "baseline" in capsys.readouterr().err.lower()
    assert reference.read_bytes() == original
    assert not (tmp_path / ".via" / "coverage_baseline_candidate.json").exists()


def test_no_history_does_not_consume_reference_or_create_candidate(root):  # noqa: F811
    data = _write_python(root)
    _pin(root)
    current = {}
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        result = build_unified_quality_data(store, str(data), update_history=False, _current_summary_out=current)
    assert "baseline" not in result["coverage"] and "baseline_notice" not in result["coverage"]
    assert current == {}
    assert not (root / ".via" / "coverage_baseline_candidate.json").exists()


def test_failed_html_does_not_advance_candidate_or_reference(root, monkeypatch):  # noqa: F811
    data = _write_python(root)
    original = _pin(root)
    candidate = root / ".via" / "coverage_baseline_candidate.json"
    candidate.write_text('old candidate')
    output = root / "report.html"
    write = Path.write_text

    def fail_output(path, *args, **kwargs):
        if path == output:
            raise OSError('output refused')
        return write(path, *args, **kwargs)

    monkeypatch.setattr(Path, "write_text", fail_output)
    with pytest.raises(OSError, match='output refused'):
        generate_coverage_report(str(root), str(output), coverage_file=str(data))
    assert candidate.read_text() == 'old candidate'
    assert (root / "coverage-baseline.json").read_bytes() == original


def test_candidate_cannot_follow_an_alias_to_the_reference(tmp_path):
    original = _pin(tmp_path)
    candidate = tmp_path / ".via" / "coverage_baseline_candidate.json"
    candidate.parent.mkdir()
    candidate.symlink_to(tmp_path / "coverage-baseline.json")
    assert history.write_baseline_candidate(tmp_path, {"total_dur": 1}) is False
    assert (tmp_path / "coverage-baseline.json").read_bytes() == original
