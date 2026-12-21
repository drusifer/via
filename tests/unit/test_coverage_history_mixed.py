"""Task 4.2: history and comparison across languages, `source_scope`, legacy snapshots (ADR-29-7, ADR-29-10)."""

import hashlib
import json

import pytest

from tests.unit.test_coverage_report_unified import _write_js, _write_python
from tests.unit.test_coverage_report_unified import root  # noqa: F401  (fixture)
from via.commands import coverage_history as hist
from via.commands.coverage_unified import build_unified_quality_data
from via.db.store import DatabaseStore


def _kpis(total=10, dur=5.0, slow=2.0, flagged=1):
    return {
        "total_tests": total, "total_dur": dur, "slow_dur": slow, "slow_count": 1, "flagged_count": flagged,
        "slow_zero_count": 0, "slow_low_count": 0, "slow_overlap_count": 0, "slow_0uniq_count": 0,
        "mocks_only_count": 0,
    }


def _legacy_snapshot():
    """What a pre-Sprint-29 report wrote: no `by_lang`, no `source_scope`."""
    return {
        "cov_pct": 80.0, "total_dur": 4.0, "slow_dur": 1.0, "slow_count": 1, "flagged_count": 3, "total_tests": 8,
        "covered_symbols": 1, "covered_keys": ["app.py:alpha"], "file_durations": {"t.py": 4.0},
        "scatter_points": [["t.py::a", 1.0, 1, "ok"]],
    }


def _seed(tmp_path, snapshot, current_hash="old"):
    (tmp_path / ".via").mkdir(exist_ok=True)
    (tmp_path / ".via" / hist.HISTORY_FILE).write_text(json.dumps({
        "current_hash": current_hash, "current": snapshot, "previous": None,
    }))


def _run(tmp_path, fingerprint="new", kpis_by_lang=None, scope=None, kpis=None, breadth=None):
    return hist.update_history(
        tmp_path, fingerprint, 82.0, kpis or _kpis(), [{"test_id": "t.py::a", "dur": 1.0, "cov": 1, "flag": "ok"}],
        [{"file": "t.py", "dur": 5.0}], {"app.py:alpha"}, {"app.py:alpha"},
        kpis_by_lang=kpis_by_lang if kpis_by_lang is not None else {"python": _kpis()}, source_scope=scope,
        breadth_by_lang=breadth,
    )


# --- source scope --------------------------------------------------------------------------------

def test_legacy_snapshot_versus_an_auto_run_says_the_source_scope_changed(tmp_path):
    _seed(tmp_path, _legacy_snapshot())

    scope = _run(tmp_path, scope={"python": "via, app"})["comparison"]["source_scope"]

    assert scope["changed"] is True
    assert scope["message"] == "source scope changed (was not recorded, now Python: via, app)"
    assert "source scope changed" in scope["message"]


def test_legacy_snapshot_versus_a_whole_project_run_is_not_a_change(tmp_path):
    _seed(tmp_path, _legacy_snapshot())

    scope = _run(tmp_path, scope={"python": "whole project (fallback)"})["comparison"]["source_scope"]

    assert (scope["changed"], scope["message"]) == (False, None)


def test_a_recorded_scope_that_differs_names_both_sides(tmp_path):
    _seed(tmp_path, {**_legacy_snapshot(), "source_scope": {"python": "via", "javascript": "web"}})

    scope = _run(tmp_path, scope={"python": "via", "javascript": "web, extra"})["comparison"]["source_scope"]

    assert scope["message"] == (
        "source scope changed (was Python: via; JavaScript: web, now Python: via; JavaScript: web, extra)"
    )


def test_an_unchanged_scope_shows_no_message(tmp_path):
    _seed(tmp_path, {**_legacy_snapshot(), "source_scope": {"python": "via"}})

    scope = _run(tmp_path, scope={"python": "via"})["comparison"]["source_scope"]

    assert (scope["changed"], scope["message"]) == (False, None)


def test_an_unknown_current_scope_makes_no_claim(tmp_path):
    _seed(tmp_path, _legacy_snapshot())

    assert _run(tmp_path, scope=None)["comparison"]["source_scope"] is None


def test_the_scope_is_stored_in_the_snapshot(tmp_path):
    _run(tmp_path, scope={"python": "via"})

    state = json.loads((tmp_path / ".via" / hist.HISTORY_FILE).read_text())
    assert state["current"]["source_scope"] == {"python": "via"}
    assert state["current"]["by_lang"]["python"] == {"total_tests": 10, "total_dur": 5.0, "slow_dur": 2.0, "flagged_count": 1}


# --- by_lang ---------------------------------------------------------------------------------------

def test_a_snapshot_without_by_lang_is_read_as_python_only(tmp_path):
    _seed(tmp_path, _legacy_snapshot())
    js = _kpis(total=3, dur=0.6, slow=0.2, flagged=1)

    cmp = _run(tmp_path, kpis_by_lang={"python": _kpis(), "javascript": js})["comparison"]["by_lang"]

    assert cmp["python"]["total_dur"] == {"before": 4.0, "after": 5.0, "delta": 1.0}
    assert cmp["python"]["flagged_count"] == {"before": 3, "after": 1, "delta": -2}
    assert cmp["python"]["total_tests"]["delta"] == 2
    assert cmp["javascript"]["total_dur"] == {"before": None, "after": 0.6, "delta": None}


def test_recorded_by_lang_gives_per_language_deltas(tmp_path):
    first = {"python": _kpis(dur=5.0), "javascript": _kpis(total=3, dur=0.5, slow=0.1, flagged=0)}
    _run(tmp_path, "h1", first, scope={"python": "via", "javascript": "web"})

    second = {"python": _kpis(dur=4.0), "javascript": _kpis(total=4, dur=0.9, slow=0.4, flagged=2)}
    cmp = _run(tmp_path, "h2", second, kpis=_kpis(dur=4.9), scope={"python": "via", "javascript": "web"})["comparison"]

    assert cmp["by_lang"]["python"]["total_dur"]["delta"] == -1.0
    assert cmp["by_lang"]["javascript"]["total_dur"] == {"before": 0.5, "after": 0.9, "delta": 0.4}
    assert cmp["by_lang"]["javascript"]["flagged_count"]["delta"] == 2
    assert cmp["total_dur"]["delta"] == -0.1  # the overall delta is still reported
    assert cmp["source_scope"]["changed"] is False


def test_the_first_run_has_no_comparison(tmp_path):
    result = _run(tmp_path)

    assert result["has_previous"] is False and result["comparison"] is None


def test_rerunning_with_the_same_fingerprint_does_not_rotate_the_snapshot(tmp_path):
    _seed(tmp_path, _legacy_snapshot(), current_hash="same")
    state_before = json.loads((tmp_path / ".via" / hist.HISTORY_FILE).read_text())

    result = _run(tmp_path, fingerprint="same")

    assert json.loads((tmp_path / ".via" / hist.HISTORY_FILE).read_text()) == state_before
    assert result["has_previous"] is False


# --- fingerprint -----------------------------------------------------------------------------------

def test_without_javascript_files_the_fingerprint_is_the_old_python_only_one(tmp_path):
    data = tmp_path / ".coverage"
    data.write_bytes(b"coverage-bytes")

    assert hist.fingerprint(str(data), tmp_path / "missing") == hashlib.sha256(b"coverage-bytes").hexdigest()[:16]
    assert hist.fingerprint(str(data)) == hist.fingerprint(str(data), tmp_path)


def test_a_javascript_only_change_rotates_the_fingerprint(tmp_path):
    data = tmp_path / ".coverage"
    data.write_bytes(b"c")
    cov = tmp_path / "cov"
    cov.mkdir()
    base = hist.fingerprint(str(data), cov)
    (cov / "100-aa.json").write_text("{}")
    with_js = hist.fingerprint(str(data), cov)
    (cov / "100-aa.json").write_text('{"x": 1}')
    changed = hist.fingerprint(str(data), cov)

    assert len({base, with_js, changed}) == 3
    assert hist.fingerprint(None, cov) not in {base, with_js, changed}  # javascript-only run still fingerprints


def test_only_regular_worker_files_count_toward_the_fingerprint(tmp_path):
    cov = tmp_path / "cov"
    cov.mkdir()
    (cov / "100-aa.json").write_text("{}")
    base = hist.fingerprint(None, cov)
    (cov / "notes.json").write_text("zzz")
    (cov / "101-bb.json.tmp").write_text("zzz")
    (cov / "elsewhere").write_text("zzz")
    (cov / "102-cc.json").symlink_to(cov / "elsewhere")

    assert hist.fingerprint(None, cov) == base


def test_scope_text_orders_languages_and_tolerates_nothing():
    assert hist.scope_text({"javascript": "web", "python": "via"}) == "Python: via; JavaScript: web"
    assert hist.scope_text(None) is None and hist.scope_text({}) is None


# --- through the unified builder -------------------------------------------------------------------

def test_two_unified_runs_record_languages_and_notice_a_scope_change(root):  # noqa: F811
    data = _write_python(root)
    _write_js(root)

    def build(scope):
        info = {"python": {"ran": True, "scope": scope["python"]}, "javascript": {"ran": True, "scope": scope["javascript"]}}
        with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
            return build_unified_quality_data(store, str(data), run_info=info)

    first = build({"python": "app", "javascript": "src"})
    _write_js(root, name="101-bb.json")  # a JavaScript-only change rotates the history
    second = build({"python": "app", "javascript": "src, lib"})

    assert first["coverage"]["has_previous"] is False
    cmp = second["coverage"]["comparison"]
    assert set(cmp["by_lang"]) == {"python", "javascript"}
    assert "source scope changed (was Python: app; JavaScript: src," in cmp["source_scope"]["message"]
    assert second["source_scope"] == {"python": "app", "javascript": "src, lib"}
    retained = second["coverage"]["history"]["runs"][-1]
    assert retained["coverage_by_lang"]["python"]["kind"] == "module"
    assert retained["coverage_by_lang"]["javascript"]["kind"] == "symbol"


# --- the history file is untrusted input (Switch P4-1) ------------------------------------------

def _hist(tmp_path):
    return tmp_path / ".via" / hist.HISTORY_FILE


def _write_hist(tmp_path, snapshot, **extra):
    (tmp_path / ".via").mkdir(exist_ok=True)
    _hist(tmp_path).write_text(json.dumps({"current_hash": "old", "current": snapshot, "previous": None, **extra}))


@pytest.mark.parametrize("bad", [
    {"scatter_points": [None]},
    {"total_dur": []},
    {**_legacy_snapshot(), "total_dur": []},
    {"total_dur": "x", "cov_pct": 1},
    [None],
    "text",
    None,
])
def test_a_malformed_previous_snapshot_means_no_previous_results_not_a_traceback(tmp_path, bad):
    (tmp_path / ".via").mkdir()
    _hist(tmp_path).write_text(json.dumps({"current_hash": "old", "current": bad, "previous": bad}))

    result = _run(tmp_path)

    assert result["has_previous"] is False and result["comparison"] is None


def test_bad_fields_of_a_good_snapshot_are_dropped_and_the_comparison_still_works(tmp_path):
    snap = {
        **_legacy_snapshot(), "by_lang": {"python": 1, "ruby": {"total_tests": 1}}, "covered_keys": [[1], "app.py:alpha", None],
        "file_durations": {"t.py": "slow", "u.py": 2.0}, "slow_dur": [], "source_scope": {"python": ["x"]},
        "scatter_points": [None, ["a", "x", 1, "constructor"], ["t.py::a", 1.0, 1, "ok"], ["b", 1, 1, "__proto__"], ["c", -1, 1, "ok"]],
    }
    _write_hist(tmp_path, snap)

    cmp = _run(tmp_path, scope={"python": "whole project (fallback)"})["comparison"]

    assert cmp["prev_scatter"] == []  # Invalid points make the complete historical graph unavailable.
    assert cmp["by_lang"]["python"]["total_dur"]["before"] == 4.0  # `by_lang` was invalid: read as Python-only
    assert cmp["source_scope"]["was"] == hist.LEGACY_SCOPE


@pytest.mark.parametrize("flag", ["constructor", "__proto__", "toString", "", None, 5])
def test_every_embedded_scatter_point_has_a_known_flag(tmp_path, flag):
    _write_hist(tmp_path, {**_legacy_snapshot(), "scatter_points": [["t.py::a", 1.0, 1, flag], ["t.py::b", 1.0, 1, "slow-low"]]})

    assert _run(tmp_path)["comparison"]["prev_scatter"] == []  # Never plot a silently partial baseline.


@pytest.mark.parametrize("text", ["{not json", "[1,2]", "NaN", '{"current": {"total_dur": NaN}}', "[" * 5000, ""])
def test_unparseable_history_is_no_history(tmp_path, text):
    (tmp_path / ".via").mkdir()
    _hist(tmp_path).write_text(text)

    assert _run(tmp_path)["has_previous"] is False
    assert json.loads(_hist(tmp_path).read_text())["current"]["total_tests"] == 10  # and a fresh one is written


def test_a_symlinked_history_file_is_neither_read_nor_overwritten(tmp_path):
    (tmp_path / ".via").mkdir()
    victim = tmp_path / "victim.json"
    victim.write_text(json.dumps({"current_hash": "x", "current": _legacy_snapshot(), "previous": None}))
    _hist(tmp_path).symlink_to(victim)
    before = victim.read_text()

    result = _run(tmp_path)

    assert result["has_previous"] is False  # not followed on read
    assert victim.read_text() == before  # not followed on write
    assert _hist(tmp_path).is_symlink()


def test_an_oversized_history_file_is_not_read(tmp_path):
    (tmp_path / ".via").mkdir()
    with open(_hist(tmp_path), "wb") as handle:
        handle.write(b'{"current_hash": "x", "pad": "' + b"a" * (hist.MAX_HISTORY_BYTES + 10) + b'"}')

    assert hist.read_state(tmp_path) == {}
    assert _run(tmp_path)["has_previous"] is False


def test_the_history_file_is_written_privately_and_atomically_replaced(tmp_path):
    _run(tmp_path, "h1")
    _run(tmp_path, "h2")

    assert oct(_hist(tmp_path).stat().st_mode & 0o777) == "0o600"
    assert json.loads(_hist(tmp_path).read_text())["previous"]["total_tests"] == 10
