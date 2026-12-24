"""Durable, revision-scoped test evidence for the shared requirement model."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.plugin_state import swapped_test_runs
from via.commands import coverage
from via.commands.coverage_run import PipelineContext, _child_env, _step_import, _step_pytest
from via import pytest_plugin
from via.commands.playwright_results import import_playwright_results
from via.commands.requirement_evidence import (
    build_dom_coverage,
    build_requirement_results,
    capture_requirement_revisions,
    project_assertion_coverage,
    record_pytest_requirements,
    requirement_revision_plan,
)
from via.core.pytest_evidence import PYTEST_EVIDENCE_PLAN_ENV
from via.db.evidence import TestEvidence
from via.db.store import DatabaseStore
from via.parsers.html_parser import HTMLParser, QUERY_DOCUMENT, REPORT_DOCUMENT
from via.parsers.python_parser import PythonParser
from via.parsers.registry import ParserRegistry
from via.services.indexing import IndexingService

PY_TEST = "tests/unit/test_web_template.py::TestHTMLTemplate::test_has_run_btn"
FOCUS_TEST = "tests/unit/test_coverage_report_html.py::test_the_language_filter_focus_ring_is_drawn_inside_its_clipping_container"
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture
def repo(tmp_path):
    for file in (
        "tests/unit/test_web_template.py", "tests/unit/test_coverage_report_html.py",
        "tests/e2e/app.spec.js", "tests/e2e/report.spec.js",
        "via/web/template.py", "via/web/static/app.js", "via/web/api/query.py",
        "via/data/report/template.html", "via/data/report/report.js",
    ):
        target = tmp_path / file
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((REPO / file).read_bytes())
    database = tmp_path / ".via" / "index.db"
    database.parent.mkdir()
    with DatabaseStore(str(database), str(tmp_path)) as store:
        store.initialize_schema()
        yield tmp_path, store


def _published_pytest(store, test_id, *, status="pass", complete=True, expected_failure=False):
    run = {"status": status, "evidence_complete": complete, "expected_failure": expected_failure,
           "evidence_revisions": capture_requirement_revisions(store.index_root, "pytest"),
           "last_run_at": "2026-12-21T20:00:00", "duration_seconds": 0.1}
    store.upsert_test_run(test_id, status, 0.1, run["last_run_at"],
                          details={"requirements_attested": complete})
    record_pytest_requirements(store, {test_id: run})


def _requirements(store):
    report = build_requirement_results(store)
    return {entry["id"]: entry for entry in report["items"]}


def _dom_page(store):
    from via.commands.requirement_evidence import build_dom_coverage

    report = build_dom_coverage(store)
    return next(page for page in report['pages'] if page['document'] == QUERY_DOCUMENT)


def _index_dom(root, store):
    registry = ParserRegistry()
    registry.register(PythonParser())
    registry.register(HTMLParser())
    IndexingService(store, registry).index(str(root))


def _query_browser(root, store, *, scope='complete', expected='passed', repeats=1):
    path = root / 'query-playwright.json'
    spec = {
        'file': 'app.spec.js', 'title': 'glob query returns matching result card',
        'tests': [{'projectId': 'chromium', 'projectName': 'chromium', 'status': 'expected',
                   'expectedStatus': expected, 'repeatEachIndex': repeat,
                   'results': [{'status': expected, 'duration': 100, 'retry': 0}]}
                  for repeat in range(repeats)],
    }
    path.write_text(json.dumps({
        'config': {'rootDir': str(root / 'tests' / 'e2e'), 'projects': [
            {'id': 'chromium', 'name': 'chromium', 'repeatEach': repeats},
        ]},
        'errors': [], 'stats': {'startTime': '2026-12-21T22:00:00Z', 'expected': repeats,
                                'unexpected': 0, 'flaky': 0, 'skipped': 0},
        'suites': [{'file': 'app.spec.js', 'suites': [{'title': 'Query Flow', 'specs': [spec]}]}],
    }))
    import_playwright_results(
        store, path, scope=scope, selection='query' if scope == 'partial' else None,
        evidence_revisions=capture_requirement_revisions(str(root), 'playwright'),
    )


def test_dom_coverage_counts_exact_occurrences_and_keeps_clicks_and_dynamic_targets_separate(repo):
    root, store = repo
    assert _dom_page(store)['status'] == 'unavailable'
    _index_dom(root, store)
    indexed = _dom_page(store)
    assert indexed['status'] == 'available'
    assert indexed['asserted'] == 0 < indexed['eligible']
    assert any(row['tag'] == 'button' and row['control'] for row in indexed['elements'])
    _query_browser(root, store, repeats=2)
    browser = _dom_page(store)
    assert browser['asserted'] == 1
    assert browser['controls']['asserted'] == 0
    assert any(item['kind'] == 'interaction' and item['selector'] == '#run-btn' for item in browser['evidence'])
    assert any(item['status'] == 'unmapped' for item in browser['evidence'])
    _published_pytest(store, PY_TEST)
    complete = _dom_page(store)
    assert complete['asserted'] == 2
    assert complete['controls']['asserted'] == 1
    assert {row['name'] for row in complete['elements'] if row['asserted']} == {'#run-btn', '#result-list'}
    _query_browser(root, store, scope='partial')
    assert _dom_page(store)['asserted'] == 1


def test_common_dom_inventory_measures_zero_without_fabricating_runner_capture(repo):
    root, store = repo
    _index_dom(root, store)
    _query_browser(root, store)
    cases = store.get_runner_test_runs('playwright')
    common = {'targets': {}, 'selections': {}, 'runners': ['playwright']}
    dom = build_dom_coverage(store)
    project_assertion_coverage(common, cases, build_requirement_results(store), dom)
    shaped_coverage = common['selections']
    report = next(page for page in dom['pages'] if page['document'] == REPORT_DOCUMENT)
    for suffix, eligible in (('', report['eligible']), ('::controls', report['controls']['eligible'])):
        broad = shaped_coverage[f'elements|all|all|{REPORT_DOCUMENT}{suffix}']
        narrow = shaped_coverage[f'elements|playwright|all|{REPORT_DOCUMENT}{suffix}']
        assert (broad['availability'], broad['covered'], broad['eligible'], broad['percentage']) == (
            'measured', 0, eligible, 0.0,
        )
        assert (narrow['availability'], narrow['percentage']) == ('unavailable', None)


def test_dom_duplicate_and_stale_targets_do_not_receive_assertion_credit(repo):
    root, store = repo
    path = root / 'via/web/template.py'
    _index_dom(root, store)
    _published_pytest(store, PY_TEST, expected_failure=True)
    assert _dom_page(store)['asserted'] == 0
    _published_pytest(store, PY_TEST)
    path.write_text(path.read_text().replace('</body>', '<button id="run-btn"></button></body>'))
    assert _dom_page(store)['status'] == 'unavailable'
    _index_dom(root, store)
    assert any(item['status'] == 'stale' for item in _dom_page(store)['evidence'])
    _published_pytest(store, PY_TEST)
    duplicate = _dom_page(store)
    assert duplicate['asserted'] == 0
    assert sum(row['name'] == '#run-btn' for row in duplicate['elements']) == 2
    assert any(item['status'] == 'unmapped' for item in duplicate['evidence'])


def test_dom_click_without_any_assertion_stays_interaction_only(repo):
    root, store = repo
    source = root / 'tests/e2e/app.spec.js'
    text = source.read_text()
    text = text.replace('    await expect(cards.first()).toBeVisible({ timeout: 3_000 });\n', '', 1)
    text = text.replace("    await expect(page.locator('#result-list')).toContainText('Calculator');\n", '', 1)
    source.write_text(text)
    _index_dom(root, store)
    _query_browser(root, store)
    page = _dom_page(store)
    assert page['asserted'] == 0
    assert [(item['selector'], item['status']) for item in page['evidence']] == [('#run-btn', 'interaction')]


def _playwright_focus(
    root, store, *, outcome="expected", expected="passed", results=None,
    partial=False, attested=True, revisions=None,
):
    if results is None:
        results = [{"status": "passed", "duration": 200, "retry": 0}]
    spec = {
        "file": "report.spec.js",
        "title": "draws the keyboard focus ring inside the toggle, in a colour that contrasts with the button fill (D1)",
        "tests": [{"projectId": "chromium", "projectName": "chromium", "status": outcome,
                   "expectedStatus": expected, "results": results}],
    }
    path = root / "playwright.json"
    path.write_text(json.dumps({
        "config": {"rootDir": str(root / "tests" / "e2e"), "projects": [
            {"id": "chromium", "name": "chromium", "repeatEach": 1},
        ]},
        "errors": [],
        "stats": {"startTime": "2026-12-21T22:00:00Z", **{
            name: int(name == outcome) for name in ("expected", "unexpected", "flaky", "skipped")
        }},
        "suites": [{"file": "report.spec.js", "suites": [
            {"title": "language filter in a real browser", "specs": [spec]},
        ]}],
    }))
    return import_playwright_results(
        store, path, scope="partial" if partial else "complete",
        selection="focused rerun" if partial else None,
        evidence_revisions=(revisions or capture_requirement_revisions(str(root), "playwright")) if attested else None,
    )


def test_scoped_requirements_distinguish_missing_not_run_failed_and_verified(repo):
    root, store = repo
    initial = _requirements(store)
    assert {item["status"] for item in initial.values()} == {"not-run"}
    assert len(initial) == 4
    _published_pytest(store, PY_TEST)
    assert _requirements(store)["query-run-control"]["status"] == "verified"
    _published_pytest(store, FOCUS_TEST, status="fail")
    focus = _requirements(store)["report-filter-focus-ring"]
    assert focus["status"] == "failed"
    assert next(item for item in focus["tests"] if item["test_id"] == FOCUS_TEST)["assertion_result"] == "unverified"
    (root / "tests/e2e/app.spec.js").unlink()
    assert _requirements(store)["query-run-result"]["status"] == "missing-test"


def test_static_and_browser_evidence_counts_once_and_flaky_is_visible(repo):
    _, store = repo
    _published_pytest(store, FOCUS_TEST)
    assert _playwright_focus(Path(store.index_root), store, outcome="flaky", results=[
        {"status": "failed", "duration": 100, "retry": 0},
        {"status": "passed", "duration": 200, "retry": 1},
    ])["status"] == "complete"
    report = build_requirement_results(store)
    focus = _requirements(store)["report-filter-focus-ring"]
    assert report["counts"]["verified"] == 1
    assert focus["status"] == "verified"
    assert {entry["runner"] for entry in focus["tests"]} == {"pytest", "playwright"}
    assert any(entry["flaky"] and entry["assertion_result"] == "passed" for entry in focus["tests"])


def test_incomplete_expected_failure_and_revised_sources_earn_no_assertion_credit(repo):
    root, store = repo
    _published_pytest(store, PY_TEST, complete=False)
    assert _requirements(store)["query-run-control"]["status"] == "not-run"
    _published_pytest(store, PY_TEST, expected_failure=True)
    assert _requirements(store)["query-run-control"]["status"] == "not-run"
    _published_pytest(store, PY_TEST)
    target = root / "via/web/template.py"
    target.write_text(target.read_text() + "\n# target revision changed\n")
    query = _requirements(store)["query-run-control"]
    assert query["status"] == "not-run" and query["tests"][0]["stale"]
    assert _playwright_focus(root, store, expected="failed", results=[
        {"status": "failed", "duration": 100, "retry": 0},
    ])["status"] == "complete"
    assert _requirements(store)["report-filter-focus-ring"]["status"] == "not-run"
    assert _playwright_focus(root, store)["status"] == "complete"
    assert _requirements(store)["report-filter-focus-ring"]["status"] == "verified"
    assert _playwright_focus(root, store, partial=True)["status"] == "partial"
    focus = _requirements(store)["report-filter-focus-ring"]
    assert focus["status"] == "not-run" and any(test["stale"] for test in focus["tests"])


def test_refresh_and_reindex_preserve_typed_edges_and_durable_association(repo, monkeypatch):
    root, store = repo
    _published_pytest(store, PY_TEST)
    symbol = store.get_symbol_id(PY_TEST, "test", "<test>", None)
    src = store.insert_symbol("html", "function", str(root / "via/web/template.py"), 1, "html")
    measured = store.insert_relationship(src, symbol, "covered-by")
    typed = store.insert_relationship(src, symbol, "reviewed-by")
    before = store.get_test_evidence("requirement", "query-run-control")
    assert len(before) == 1
    store.record_test_evidence(before[0])
    assert store.get_test_evidence("requirement", "query-run-control") == before

    artifact = root / ".coverage"
    artifact.write_bytes(b"fixture")
    (root / ".via/test_runs.json").write_text(json.dumps({
        PY_TEST: {"status": "pass", "duration_seconds": 0.1,
                  "last_run_at": "2026-12-21T20:00:00", "evidence_complete": True, "expected_failure": False,
                  "evidence_revisions": capture_requirement_revisions(str(root), "pytest")},
    }))
    monkeypatch.setattr(coverage, "_covered_lines_by_test", lambda path, groups: {PY_TEST: {}})  # a context with no lines; empty data is rejected
    assert coverage.import_contexts(str(root), str(artifact)) == 0
    assert store.get_symbol_id(PY_TEST, "test", "<test>", None) == symbol
    assert {row[0] for row in store.conn.execute("SELECT id FROM symbol_references")} == {typed}
    assert measured != typed
    store.delete_symbols_by_file(str(root / "via/web/template.py"))
    assert store.get_test_evidence("requirement", "query-run-control") == before


def test_passive_observation_never_verifies_even_if_its_test_passed(repo):
    _, store = repo
    _published_pytest(store, PY_TEST)
    proof = store.get_test_evidence("requirement", "query-run-control")[0]
    from dataclasses import replace

    passive: TestEvidence = replace(proof, evidence_kind="presence")
    assert not passive.verifies_assertion()


def test_replayed_raw_results_cannot_attest_revised_targets_or_tests(repo):
    root, store = repo
    revisions = capture_requirement_revisions(str(root), "playwright")
    assert _playwright_focus(root, store, revisions=revisions)["status"] == "complete"
    assert _requirements(store)["report-filter-focus-ring"]["status"] == "verified"
    assert _playwright_focus(root, store, attested=False)["status"] == "complete"
    assert _requirements(store)["report-filter-focus-ring"]["status"] == "not-run"

    for path in ("via/data/report/template.html", "tests/e2e/report.spec.js"):
        source = root / path
        source.write_text(source.read_text() + "\n")
        assert _playwright_focus(root, store, revisions=revisions)["status"] == "complete"
        focus = _requirements(store)["report-filter-focus-ring"]
        assert focus["status"] == "not-run"
        assert any(row["stale"] for row in focus["tests"])


def test_pytest_records_start_revision_and_does_not_attest_a_filtered_session(repo, monkeypatch):
    root, store = repo
    monkeypatch.setattr(pytest_plugin, "_EVIDENCE_REVISIONS", {})
    plan, original = requirement_revision_plan(str(root), "pytest")
    monkeypatch.setenv(PYTEST_EVIDENCE_PLAN_ENV, json.dumps(plan))
    config = SimpleNamespace(
        rootpath=root, rootdir=root, invocation_params=SimpleNamespace(dir=root), args=["tests/"],
        getini=lambda name: ["tests"], getoption=lambda name, default=None: name == "keyword",
    )
    session = SimpleNamespace(config=config, testscollected=1)
    with swapped_test_runs({PY_TEST: {"status": "pass", "duration": 0.1}}):
        pytest_plugin.pytest_sessionstart(session)
        target = root / "via/web/template.py"
        target.write_text(target.read_text() + "\n")
        pytest_plugin.pytest_sessionfinish(session, 0)
        data = json.loads((root / ".via/test_runs.json").read_text())[PY_TEST]
        assert data["evidence_revisions"] == original
        assert data["evidence_complete"] is False

        config.getoption = lambda name, default=None: False
        pytest_plugin.pytest_sessionfinish(session, 0)
        data = json.loads((root / ".via/test_runs.json").read_text())[PY_TEST]
        assert data["evidence_complete"] is True
        assert data["evidence_revisions"] != capture_requirement_revisions(str(root), "pytest")
    artifact = root / ".coverage"
    artifact.write_bytes(b"fixture")
    monkeypatch.setattr(coverage, "_covered_lines_by_test", lambda path, groups: {PY_TEST: {}})  # a context with no lines; empty data is rejected
    assert coverage.import_contexts(str(root), str(artifact)) == 0
    assert _requirements(store)["query-run-control"]["status"] == "not-run"


def test_standalone_import_does_not_attest_fabricated_pytest_metadata(repo, monkeypatch):
    root, store = repo
    artifact = root / ".coverage"
    artifact.write_bytes(b"fixture")
    (root / ".via/test_runs.json").write_text(json.dumps({
        PY_TEST: {"status": "pass", "duration_seconds": 0.1, "last_run_at": "2026-12-21T20:20:00",
                  "evidence_complete": True, "expected_failure": False, "evidence_capture_id": "fabricated",
                  "evidence_revisions": capture_requirement_revisions(str(root), "pytest")},
    }))
    monkeypatch.setattr(coverage, "_covered_lines_by_test", lambda path, groups: {PY_TEST: {}})  # a context with no lines; empty data is rejected
    assert coverage.import_contexts(str(root), str(artifact)) == 0
    assert store.get_test_run(PY_TEST, include_details=True)["details"] is None
    assert store.get_test_run(PY_TEST)["status"] == "pass"
    assert _requirements(store)["query-run-control"]["status"] == "not-run"
    assert not store.get_test_evidence("requirement", "query-run-control")


@pytest.mark.parametrize("capture", ["complete", "filtered", "mismatched-token"])
def test_managed_pytest_import_requires_current_default_scope_proof(repo, monkeypatch, capture):
    root, store = repo
    (root / "pyproject.toml").write_text('[tool.pytest.ini_options]\ntestpaths = ["tests"]\n')
    (root / "tests/unit/test_coverage_report_html.py").unlink()
    (root / "tests/unit/test_web_template.py").write_text(
        'import sys\n'
        'from via.web.template import HTML_TEMPLATE\n'
        'class TestHTMLTemplate:\n'
        '    def test_has_run_btn(self):\n'
        '        assert "via.commands.requirement_evidence" not in sys.modules\n'
        '        assert \'id="run-btn"\' in HTML_TEMPLATE\n',
    )
    monkeypatch.delenv("PYTEST_ADDOPTS", raising=False)
    # Import VIA itself from the checkout, not the fixture's partial target-file tree.
    monkeypatch.setenv("PYTHONPATH", str(REPO))
    pytest_args = ["-q", "tests/"]
    if capture == "filtered":
        pytest_args += ["-k", "test_has_run_btn"]
    context = PipelineContext(
        root, "report.html", [], 0.5, pytest_args, cov_sources=["via"], child_env=_child_env(root),
    )
    assert _step_pytest(context) == 0
    runs = root / ".via/test_runs.json"
    metadata = json.loads(runs.read_text())
    assert metadata[PY_TEST]["status"] == "pass"
    if capture == "mismatched-token":
        metadata[PY_TEST]["evidence_capture_id"] = "stale-token"
        runs.write_text(json.dumps(metadata))
    assert _step_import(context) == 0
    assert store.get_test_run(PY_TEST)["status"] == "pass"
    expected = "verified" if capture == "complete" else "not-run"
    assert _requirements(store)["query-run-control"]["status"] == expected
