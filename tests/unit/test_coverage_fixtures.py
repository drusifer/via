"""Each named coverage fixture project works on its own and stays within the 30 s ceiling (R6)."""

import json
import time

import pytest

from tests.coverage_projects import (
    NODE_AVAILABLE,
    PROJECT_NAMES,
    PROJECTS_DIR,
    link_vitest_modules,
    run_vitest,
)

CEILING_SECONDS = 30
needs_node = pytest.mark.skipif(not NODE_AVAILABLE, reason="node or the repo's vitest is not available")


def _vitest_results(project_dir):
    out = project_dir / "vitest-out.json"
    result = run_vitest(project_dir, f"--outputFile={out}")
    return result, json.loads(out.read_text())


def _statuses(report):
    return {
        (a["fullName"], a["status"])
        for suite in report["testResults"]
        for a in suite["assertionResults"]
    }


@pytest.mark.parametrize("name", PROJECT_NAMES)
def test_fixture_project_is_committed_without_node_modules(name):
    project = PROJECTS_DIR / name
    assert project.is_dir()
    assert not (project / "node_modules").exists()
    assert not (project / "web" / "node_modules").exists()


@needs_node
def test_js_only_reports_designed_outcomes_and_disambiguatable_titles(coverage_project):
    project = coverage_project("js_only", link_node_modules=True)
    started = time.monotonic()

    result, report = _vitest_results(project)

    assert result.returncode == 1, "the deliberately failing fixture must return Vitest exit 1"
    assert (report["numTotalTests"], report["numPassedTests"]) == (11, 9), "fixture total/passed counts changed"
    assert (report["numFailedTests"], report["numPendingTests"]) == (1, 1), "fixture failed/skipped counts changed"
    assert time.monotonic() - started < CEILING_SECONDS
    statuses = _statuses(report)
    names = [a["fullName"] for s in report["testResults"] for a in s["assertionResults"]]

    assert names.count("math add works") == 2, "duplicate declaration titles must remain disambiguatable"
    assert ("math add adds 2 and 3", "passed") in statuses, "the parameterized math case changed"
    assert ("Greeting greets Grace", "passed") in statuses, "the parameterized TSX case changed"
    assert ("math clamp deliberately fails", "failed") in statuses, "the expected failure title/status changed"
    assert ("math clamp clamps above the upper bound", "skipped") in statuses, "the expected skipped title/status changed"


@needs_node
def test_mixed_web_dir_has_the_same_vitest_outcomes(coverage_project):
    project = coverage_project("mixed")
    web = project / "web"
    link_vitest_modules(web)
    started = time.monotonic()

    result, report = _vitest_results(web)

    assert result.returncode == 1
    assert (report["numPassedTests"], report["numFailedTests"], report["numPendingTests"]) == (9, 1, 1)
    assert time.monotonic() - started < CEILING_SECONDS

