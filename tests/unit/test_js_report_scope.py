"""Sprint 30 (ADR-30-2): the JS report counts production source only, by the one shared predicate."""

import pytest

from via.commands.coverage_report import _compute_symbol_safety_net
from via.commands.exclusions import is_js_production_path
from via.commands.test_languages import JavaScriptAdapter, PythonAdapter
from via.db.store import DatabaseStore

PRODUCTION = {
    "via/web/static/app.js",
    "scripts/security-scan-js.mjs",
    "src/agents/planner.js",  # only a top-level `agents/` is a tool folder
    "src/ui/z.js",
}
EXCLUDED = {
    "agents/x/lib.js",
    "agents/trin/shots/a.js",
    "via/data/js/via_vitest_setup.mjs",
    "via/data/js/via_v8_ranges.mjs",
    "src/build/y.js",
    "tests/t.js",
    "src/ui/z.test.js",
    "src/ui/node_modules/p/i.js",
    "src/.via/a.js",
    "src/.git/a.js",
    "htmlcov/c.js",
}
PATHS = sorted(PRODUCTION | EXCLUDED)


@pytest.fixture
def store(tmp_path):
    with DatabaseStore(str(tmp_path / "index.db"), str(tmp_path)) as s:
        s.initialize_schema()
        for path in PATHS:
            s.insert_symbol(
                symbol_name='fn', symbol_type='function', file_path=str(tmp_path) + '/' + path,
                line_number=1, qualified_name='fn', language='javascript', line_end=3,
            )
        yield s


@pytest.mark.parametrize("path", PATHS)
def test_the_predicate_keeps_production_source_only(path):
    assert is_js_production_path(path) is (path in PRODUCTION)


def test_the_report_counts_exactly_the_production_files(store):
    net = _compute_symbol_safety_net(store, 'javascript')

    assert {r['file_path'] for r in net['prod_rows']} == PRODUCTION


def test_the_javascript_adapter_numbers_equal_the_safety_net(store):
    net = _compute_symbol_safety_net(store, 'javascript')

    coverage = JavaScriptAdapter().module_coverage(store, str(store.index_root))

    assert net['total_symbols'] == len(PRODUCTION) and coverage['cov_pct'] == 0.0


def test_the_python_adapter_reads_the_branch_data_file(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "via.commands.coverage_report._compute_module_coverage", lambda data, root: calls.append((data, root)) or {"x": 1}
    )

    assert PythonAdapter().module_coverage("data", "root") == {"x": 1}
    assert calls == [("data", "root")]
