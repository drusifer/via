"""Characterization (golden) tests for the coverage report payload and HTML.

Written BEFORE the Sprint 29 language-adapter refactor (ADR-29-4, Task 1.1).
The golden JSON is generated from the pre-refactor behaviour; later payload
changes must be additive only (new keys allowed, removed/changed keys fail).

Update procedure (only when a behaviour change is intended and reviewed):
    VIA_UPDATE_GOLDEN=1 make test FILE=tests/unit/test_coverage_report_golden.py
then review the diff of tests/fixtures/golden/coverage_report_payload.json.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import coverage
import pytest

from via.commands.coverage import import_contexts
from via.commands.coverage_report import (
    build_test_quality_data,
    render_test_quality_html,
)
from via.db.store import DatabaseStore
from via.web.api.coverage import get_test_efficiency

GOLDEN = Path(__file__).resolve().parents[1] / "fixtures" / "golden" / "coverage_report_payload.json"
THRESHOLD = 0.5
T = "tests/test_app.py::"

APP_SRC = (
    "def alpha(flag):\n"
    "    if flag:\n"
    "        return 1\n"
    "    return 2\n\n"
    "def beta():\n"
    "    return 3\n\n"
    "def gamma():\n"
    "    return 4\n\n"
    "def delta():\n"
    "    return 5\n"
)

TEST_SRC = (
    "import pytest\n"
    "from unittest import mock\n"
    "from app import alpha, beta, gamma, delta\n\n"
    "@pytest.fixture(scope='module')\n"
    "def shared():\n"
    "    return alpha(True)\n\n"
    "def test_fast_alpha():\n"
    "    assert alpha(True) == 1\n"
    "    assert alpha(False) == 2\n\n"
    "def test_slow_duplicate_alpha():\n"
    "    assert alpha(True) == 1\n\n"
    "def test_slow_zero():\n"
    "    assert 1 + 1 == 2\n\n"
    "def test_fails_beta():\n"
    "    assert beta() == 99\n\n"
    "@pytest.mark.skip(reason='later')\n"
    "def test_skipped_gamma():\n"
    "    assert gamma() == 4\n\n"
    "def test_mocks_only():\n"
    "    with mock.patch('app.delta') as m:\n"
    "        m.return_value = 5\n"
    "        assert m() == 5\n\n"
    "def test_no_asserts():\n"
    "    gamma()\n\n"
    "def test_tautology():\n"
    "    assert True\n\n"
    "def test_shared_owner(shared):\n"
    "    assert shared == 1\n\n"
    "def test_shared_user(shared):\n"
    "    assert shared == 1\n"
)

# test id -> (status, duration, arcs-by-symbol)
ALPHA_FULL = {(1, 2), (2, 3), (2, 4)}
SPEC = {
    "test_fast_alpha": ("pass", 0.01, {"app": ALPHA_FULL}),
    "test_slow_duplicate_alpha": ("pass", 1.2, {"app": {(1, 2), (2, 3)}}),
    "test_slow_zero": ("pass", 0.8, {}),
    "test_fails_beta": ("fail", 0.02, {"app": {(6, 7)}}),
    "test_skipped_gamma": ("skip", 0.0, {}),
    "test_mocks_only": ("pass", 0.03, {}),
    "test_no_asserts": ("pass", 0.04, {"app": {(9, 10)}}),
    "test_tautology": ("pass", 0.05, {}),
    "test_shared_owner": ("pass", 0.06, {"app": {(1, 2), (2, 4)}}),
    "test_shared_user": ("pass", 0.9, {}),
}


def _run(cwd, *args):
    return subprocess.run(
        [sys.executable, "-m", "via", *args],
        capture_output=True, text=True, timeout=60, cwd=str(cwd),
    )


@pytest.fixture(scope="module")
def project(tmp_path_factory):
    root = tmp_path_factory.mktemp("golden_proj")
    (root / "app.py").write_text(APP_SRC)
    (root / "tests").mkdir()
    (root / "tests" / "test_app.py").write_text(TEST_SRC)
    assert _run(root, "index", str(root)).returncode == 0

    data_file = root / ".coverage"
    cov = coverage.CoverageData(basename=str(data_file))
    for name, (_, _, arcs) in SPEC.items():
        cov.set_context(T + name)
        if arcs:
            cov.add_arcs({str(root / "app.py"): arcs["app"]})
    cov.write()
    (root / ".via" / "test_runs.json").write_text(json.dumps({
        T + n: {"status": s, "duration_seconds": d, "last_run_at": "2026-11-25T00:00:00"}
        for n, (s, d, _) in SPEC.items()
    }))
    assert import_contexts(str(root), str(data_file)) == 0
    return root, data_file


def _payload(project, threshold=THRESHOLD):
    root, data_file = project
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        return build_test_quality_data(
            store, branch_data_file=str(data_file), slow_threshold=threshold,
            update_history=False,
        )


def normalise(obj, root):
    """Strip volatile fields: timestamps, absolute paths, durations."""
    root_s = str(root)
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k == "generated_at":
                out[k] = "<TS>"
            elif k in ("dur", "total_dur", "slow_dur", "slow_low_dur", "slow_zero_dur",
                       "slow_overlap_dur", "slow_0uniq_dur", "sps", "dur_delta_s"):
                out[k] = "<NUM>" if v is not None else None
            else:
                out[k] = normalise(v, root)
        return out
    if isinstance(obj, list):
        return [normalise(v, root) for v in obj]
    if isinstance(obj, str):
        return obj.replace(root_s, "<ROOT>")
    return obj


def additive_diff(golden, current, path=""):
    """Return problems where `current` removed or changed anything in `golden`.

    Added dict keys in `current` are tolerated; list lengths and scalar values
    must match, and every golden key must still be present.
    """
    problems = []
    if isinstance(golden, dict):
        if not isinstance(current, dict):
            return [f"{path}: type {type(golden).__name__} -> {type(current).__name__}"]
        for k, v in golden.items():
            if k not in current:
                problems.append(f"{path}/{k}: removed")
            else:
                problems += additive_diff(v, current[k], f"{path}/{k}")
    elif isinstance(golden, list):
        if not isinstance(current, list) or len(golden) != len(current):
            return [f"{path}: list shape changed"]
        for i, (g, c) in enumerate(zip(golden, current)):
            problems += additive_diff(g, c, f"{path}[{i}]")
    elif golden != current:
        problems.append(f"{path}: {golden!r} -> {current!r}")
    return problems


def test_additive_diff_detects_removed_changed_and_tolerates_added():
    g = {"a": 1, "b": [{"x": 1}]}
    assert additive_diff(g, {"a": 1, "b": [{"x": 1, "new": 2}], "extra": 3}) == []
    assert additive_diff(g, {"b": [{"x": 1}]}) == ["/a: removed"]
    assert additive_diff(g, {"a": 2, "b": [{"x": 1}]}) == ["/a: 1 -> 2"]
    assert additive_diff(g, {"a": 1, "b": []}) == ["/b: list shape changed"]


def test_payload_matches_golden_additively(project):
    current = normalise(_payload(project), project[0])
    if os.environ.get("VIA_UPDATE_GOLDEN") == "1":
        GOLDEN.write_text(json.dumps(current, indent=2, sort_keys=True) + "\n")
    golden = json.loads(GOLDEN.read_text())
    problems = additive_diff(golden, current)
    assert problems == [], "payload regressed vs golden:\n" + "\n".join(problems[:20])


def test_golden_exercises_all_scenarios(project):
    by = {t["test_id"].split("::")[1]: t for t in _payload(project)["tests"]}
    assert {n: by[n]["status"] for n in SPEC} == {n: s for n, (s, _, _) in SPEC.items()}
    assert by["test_slow_zero"]["flag"] == "slow-zero"
    assert by["test_slow_duplicate_alpha"]["flag"] == "slow-low"
    assert by["test_mocks_only"]["flag"] == "mocks-only"
    assert by["test_mocks_only"]["mocks_only"] is True
    assert by["test_no_asserts"]["smells"] and by["test_no_asserts"]["flag"] == "smelly-assert"
    assert by["test_tautology"]["smells"]
    assert by["test_shared_user"]["shared_fixture"]
    assert by["test_shared_user"]["flag"] == "ok"


def test_overlap_uses_branch_arcs(project):
    p = _payload(project)
    by = {t["test_id"].split("::")[1]: t for t in p["tests"]}
    assert p["overlap_mode"] == "branches"
    dup = by["test_slow_duplicate_alpha"]
    assert dup["subsumed"] is True
    assert dup["peer"] == T + "test_fast_alpha"
    assert dup["overlap_pct"] > 50.0


def test_slow_threshold_is_parameter(project):
    low = _payload(project, threshold=0.05)["kpis"]
    high = _payload(project, threshold=5.0)["kpis"]
    base = _payload(project)["kpis"]
    assert base["slow_threshold"] == THRESHOLD
    assert high["slow_count"] == 0 and high["flagged_count"] < base["flagged_count"]
    assert low["slow_count"] > base["slow_count"] >= 3


def test_per_test_status_preserved_in_payload_and_efficiency(project):
    root, _ = project
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        eff = {r["test_id"]: r for r in get_test_efficiency(store)}
    assert eff[T + "test_fails_beta"]["status"] == "fail"
    assert eff[T + "test_skipped_gamma"]["status"] == "skip"
    assert eff[T + "test_mocks_only"]["mocks_only"] is True
    assert eff[T + "test_fast_alpha"]["mock_call_count"] in (0, None)
    for key in ("symbols_per_second", "imported_module_covered_count", "duration_seconds"):
        assert key in eff[T + "test_fast_alpha"]


def test_html_smoke(project):
    payload = _payload(project)
    html = render_test_quality_html(payload)
    for needle in ("kpi-grid", "tests-tbody", "files-tbody", "scatter-box",
                   "search-input", "sym-search", "low-mods-tbody", "agent-instructions"):
        assert f'id="{needle}"' in html
    for chip in ("flagged", "smelly", "slow-low", "all"):
        assert f'data-filter="{chip}"' in html
    m = re.search(r"const DATA = (\{.*?\});\n", html, re.S)
    assert m, "embedded DATA not found"
    embedded = json.loads(m.group(1).replace("<\\/", "</"))
    assert embedded == json.loads(json.dumps(payload))
    assert len(embedded["tests"]) == len(SPEC)
    assert {"total_tests", "slow_count", "flagged_count", "smell_counts"} <= set(embedded["kpis"])
    assert embedded["kpis"]["total_tests"] == len(SPEC)
    body = html.replace(m.group(1), "")
    assert "NaN" not in body
    assert "NaN" not in m.group(1) and "undefined" not in m.group(1)
