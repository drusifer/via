"""One Python project with every kind of test, read through the report payload and HTML.

The quality flags (slow, low coverage, overlap, mocks-only, smelly) belong to the selected view of
`coverage_projection`; these tests read them from the all-runners, all-languages selection.
"""

import json
import re
import subprocess
import sys

import coverage
import pytest

from tests.junit_runs import write_junit
from via.commands.coverage import import_contexts
from via.commands.coverage_report import render_test_quality_html
from via.commands.coverage_unified import build_unified_quality_data
from via.db.store import DatabaseStore
from via.web.api.coverage import get_test_efficiency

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
    write_junit(root / "junit.xml", {
        T + n: {"status": s, "duration_seconds": d, "last_run_at": "2026-11-25T00:00:00"}
        for n, (s, d, _) in SPEC.items()
    })
    assert import_contexts(str(root), str(data_file)) == 0
    return root, data_file


def _payload(project, threshold=THRESHOLD):
    root, data_file = project
    with DatabaseStore(str(root / ".via" / "index.db"), str(root)) as store:
        return build_unified_quality_data(store, str(data_file), slow_threshold=threshold)


def _metrics(payload):
    """Per-test metric rows of the all-runners selection, keyed by the test's short name."""
    model = payload["coverage_projection"]
    view = model["selections"]["symbols|all|all|captured"]
    rows = (dict(zip(model["test_columns"], row)) for row in model["test_metrics"][view["test_metrics"]])
    return {payload["tests"][row["index"]]["test_id"].split("::")[1]: row for row in rows}


def test_every_scenario_is_in_the_payload(project):
    by = {t["test_id"].split("::")[1]: t for t in _payload(project)["tests"]}

    assert {n: by[n]["status"] for n in SPEC} == {n: s for n, (s, _, _) in SPEC.items()}
    assert by["test_mocks_only"]["mocks_only"] is True
    assert by["test_no_asserts"]["smells"] and by["test_tautology"]["smells"]
    assert by["test_shared_user"]["shared_fixture"]


def test_the_projection_classifies_each_scenario(project):
    flags = {name: row["flag"] for name, row in _metrics(_payload(project)).items()}

    assert flags["test_slow_zero"] == "slow-zero"
    assert flags["test_fails_beta"] == "failed"
    assert flags["test_skipped_gamma"] == "skipped"
    assert flags["test_mocks_only"] == "mocks-only"
    assert flags["test_no_asserts"] == "smelly-assert"
    assert flags["test_shared_user"] == "ok"
    assert flags["test_fast_alpha"] == "ok"


def test_overlap_names_a_faster_test_over_the_same_symbols(project):
    dup = _metrics(_payload(project))["test_slow_duplicate_alpha"]

    assert dup["contained"] is True
    assert dup["overlap"] > 50.0
    assert dup["flag"] == "slow-low"  # few symbols outranks overlap in the one classification


def test_slow_threshold_is_parameter(project):
    low = _payload(project, threshold=0.05)["kpis"]
    high = _payload(project, threshold=5.0)["kpis"]
    base = _payload(project)["kpis"]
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
                   "search-input", "sym-search", "agent-instructions"):
        assert f'id="{needle}"' in html
    for chip in ("flagged", "smelly", "slow-low", "all"):
        assert f'data-filter="{chip}"' in html
    m = re.search(r"const DATA = (\{.*?\});\n", html, re.S)
    assert m, "embedded DATA not found"
    embedded = json.loads(m.group(1).replace("<\\/", "</"))
    assert embedded == json.loads(json.dumps(payload))
    assert len(embedded["tests"]) == len(SPEC)
    assert {"total_tests", "slow_count", "flagged_count"} <= set(embedded["kpis"])
    assert embedded["kpis"]["total_tests"] == len(SPEC)
    body = html.replace(m.group(1), "")
    assert "NaN" not in body
    assert "NaN" not in m.group(1) and "undefined" not in m.group(1)
