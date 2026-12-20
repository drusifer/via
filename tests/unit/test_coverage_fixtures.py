"""Each named coverage fixture project works on its own and stays within the 30 s ceiling (R6)."""

import json
import shutil
import sys
import time

import pytest

from tests.coverage_projects import (
    NODE_AVAILABLE,
    PROJECT_NAMES,
    PROJECTS_DIR,
    link_vitest_modules,
    path_without_node,
    run_vitest,
)

from conftest import _real_subprocess_run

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


@pytest.mark.parametrize("name", ["py_only", "py_src_layout", "mixed"])
def test_python_fixtures_pass_under_plain_pytest(coverage_project, name):
    project = coverage_project(name)
    started = time.monotonic()

    result = _real_subprocess_run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:cov", "tests"],
        capture_output=True, text=True, timeout=60, cwd=str(project),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 passed" in result.stdout
    assert time.monotonic() - started < CEILING_SECONDS


def test_py_only_passes_through_via_coverage_run(coverage_project):
    project = coverage_project("py_only")
    report = project / "report.html"
    started = time.monotonic()

    result = _real_subprocess_run(
        [sys.executable, "-m", "via", "coverage", "run", "-o", str(report),
         "--", "-q", "-p", "no:cacheprovider"],
        capture_output=True, text=True, timeout=120, cwd=str(project),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert report.exists()
    assert (project / ".coverage").exists()
    assert time.monotonic() - started < CEILING_SECONDS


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


@needs_node
@pytest.mark.parametrize("name,expected_tests", [("js_src_layout", 1), ("monorepo", 2)])
def test_layout_variants_pass(coverage_project, name, expected_tests):
    project = coverage_project(name, link_node_modules=True)
    started = time.monotonic()

    result, report = _vitest_results(project)

    assert result.returncode == 0, result.stdout + result.stderr
    assert (report["numPassedTests"], report["numFailedTests"]) == (expected_tests, 0)
    assert time.monotonic() - started < CEILING_SECONDS


def test_node_missing_lists_vitest_but_cannot_resolve_it(coverage_project):
    project = coverage_project("node_missing")
    manifest = json.loads((project / "package.json").read_text())

    assert "vitest" in manifest["devDependencies"]
    assert not (project / "node_modules").exists()
    assert shutil.which("vitest", path=str(project / "node_modules" / ".bin")) is None


def test_scrubbed_path_hides_node_and_npm_but_keeps_python():
    scrubbed = path_without_node()

    assert shutil.which("node", path=scrubbed) is None
    assert shutil.which("npm", path=scrubbed) is None
    assert shutil.which("python3", path=scrubbed) is not None or shutil.which("python", path=scrubbed) is not None


def test_nothing_found_has_only_flat_scripts(coverage_project):
    project = coverage_project("nothing_found")

    names = sorted(p.name for p in project.iterdir())

    assert names == ["script.py", "test_script.py", "tool.js"]
