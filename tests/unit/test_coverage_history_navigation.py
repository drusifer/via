"""Bounded aggregate history for comparing an older baseline with the latest run."""

import json

from tests.unit.test_coverage_history_mixed import _legacy_snapshot, _run, _seed
from via.commands import coverage_history as hist


def test_history_retains_recorded_order_and_deduplicates_report_regeneration(tmp_path):
    first = _run(tmp_path, "a")
    assert "history" not in first
    _run(tmp_path, "b")
    before = hist.read_state(tmp_path)
    result = _run(tmp_path, "b")
    assert len(result["history"]["runs"]) == 2
    assert hist.read_state(tmp_path) == before
    dates = [run["recorded_at"] for run in result["history"]["runs"]]
    assert all(date.endswith("Z") for date in dates)
    assert dates == sorted(dates)
    assert not ({"covered_keys", "file_durations"} & result["history"]["runs"][0].keys())
    assert result["history"]["runs"][0]["scatter_points"] == [["t.py::a", 1.0, 1, "ok"]]


def test_history_keeps_only_twenty_aggregates_and_latest_detailed_pair(tmp_path, monkeypatch):
    monkeypatch.setattr(hist, "MAX_RETAINED_SCATTER_BYTES", 100)
    for number in range(25):
        result = _run(tmp_path, str(number), kpis={
            "total_tests": number, "total_dur": number, "slow_dur": 0, "slow_count": 0,
            "slow_zero_count": 0, "slow_low_count": 0, "slow_overlap_count": 0,
            "slow_0uniq_count": 0, "mocks_only_count": 0,
        })
    runs = result["history"]["runs"]
    assert [run["total_tests"] for run in runs] == list(range(5, 25))
    state = hist.read_state(tmp_path)
    assert state["previous"]["total_tests"] == 23
    assert state["current"]["total_tests"] == 24
    point_bytes = sum(len(json.dumps(run["scatter_points"], separators=(",", ":")).encode()) for run in runs if "scatter_points" in run)
    assert point_bytes <= 100
    assert "scatter_points" not in runs[0]
    assert runs[-1]["scatter_points"] == [["t.py::a", 1.0, 1, "ok"]]
    oversized = {"total_dur": 1, "scatter_points": [["t.py::a", 1, 1, "ok"]] * (hist.MAX_SCATTER_POINTS_PER_RUN + 1)}
    assert "scatter_points" not in hist._clean_summary(oversized)  # No partial plot for an over-budget run.


def test_legacy_history_is_seeded_without_inventing_dates_or_language_coverage(tmp_path):
    _seed(tmp_path, _legacy_snapshot())
    result = _run(tmp_path)
    before, after = result["history"]["runs"]
    assert before["recorded_at"] is None
    assert before["total_dur"] == 4
    assert "coverage_by_lang" not in before
    assert after["recorded_at"].endswith("Z")
    assert result["comparison"]["total_dur"]["before"] == 4
    assert before["scatter_points"] == _legacy_snapshot()["scatter_points"]


def test_malformed_history_summaries_are_dropped_and_bounded(tmp_path):
    _seed(tmp_path, _legacy_snapshot())
    path = tmp_path / ".via" / hist.HISTORY_FILE
    state = json.loads(path.read_text())
    state["runs"] = [None, {"total_dur": True}, {"total_dur": -1}, {"total_dur": 10 ** 400}, {
        "total_dur": 8, "recorded_at": "<script>", "source_scope": {"python": "src", "constructor": "bad"},
        "by_lang": {"javascript": {"total_tests": 1, "total_dur": 2, "slow_dur": 0, "flagged_count": 0}},
        "coverage_by_lang": {"python": {"kind": "module", "cov_pct": 80, "covered_symbols": 3}},
        "scatter_points": [["should not survive", 1, 2, "constructor"], ["valid but incomplete", 1, 2, "ok"]],
    }]
    path.write_text(json.dumps(state))
    runs = hist.read_state(tmp_path)["runs"]
    assert len(runs) == 1
    assert runs[0]["recorded_at"] is None
    assert runs[0]["source_scope"] == {"python": "src"}
    assert runs[0]["coverage_by_lang"]["python"]["cov_pct"] == 80
    assert "scatter_points" not in runs[0]


def test_write_never_replaces_readable_history_with_an_oversized_file(tmp_path, monkeypatch):
    _run(tmp_path, "a")
    path = tmp_path / ".via" / hist.HISTORY_FILE
    before = path.read_bytes()
    monkeypatch.setattr(hist, "MAX_HISTORY_BYTES", len(before) + 10)
    hist._write_state(tmp_path, {"pad": "x" * (len(before) + 20)})
    assert path.read_bytes() == before
    summaries = [{"total_dur": i, "scatter_points": [["x" * 200, 1, 1, "ok"]]} for i in range(20)]
    hist._write_state(tmp_path, {"current_hash": "new", "runs": summaries})
    retained = json.loads(path.read_text())
    assert len(retained["runs"]) == 20
    assert not any("scatter_points" in run for run in retained["runs"])
    assert len(path.read_bytes()) <= hist.MAX_HISTORY_BYTES


def test_no_history_stays_legacy_shaped():
    assert "history" not in hist.no_history()


def test_malformed_retained_pair_reconstructs_authoritative_previous_without_borrowing_its_date(tmp_path):
    _run(tmp_path, "a")
    _run(tmp_path, "b")
    path = tmp_path / ".via" / hist.HISTORY_FILE
    state = json.loads(path.read_text())
    state["previous"]["total_dur"] = 123
    state["runs"][0] = {"total_dur": True}
    path.write_text(json.dumps(state))
    result = _run(tmp_path, "b")
    assert result["history"]["previous_retained"] is True
    assert result["history"]["runs"][-2]["total_dur"] == 123
    assert result["history"]["runs"][-2]["recorded_at"] is None
