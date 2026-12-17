"""Sprint 29 D1: the Python symbol safety net honours the resolved source scope and the standard omits."""

import json

import coverage
import pytest

from tests.via_runner import run_via
from via.commands import coverage as cov
from via.commands import coverage_run
from via.commands import js_runner
from via.commands.coverage_report import _compute_symbol_safety_net
from via.commands.coverage_unified import build_unified_quality_data, normalize_run_info
from via.commands.source_roots import is_in_python_roots
from via.db.store import DatabaseStore

PY = "tests/test_app.py::"
EXTRA_DIRS = ('vendor_x', '.venv', 'venv', 'build', '.hidden', 'scripts', 'x.egg-info', '.tox', 'test')


@pytest.fixture
def store(tmp_path):
    with DatabaseStore(str(tmp_path / "index.db"), str(tmp_path)) as s:
        s.initialize_schema()
        yield s


def _function(store, name, path):
    return store.insert_symbol(
        symbol_name=name, symbol_type='function', file_path=str(store.index_root) + '/' + path,
        line_number=1, qualified_name=name, language='python', line_end=3,
    )


@pytest.fixture
def scoped(store):
    """`calc` holds one covered and one uncovered function; every other directory holds one uncovered one."""
    covered = _function(store, 'add', 'calc/ops.py')
    _function(store, 'sub', 'calc/ops.py')
    for directory in EXTRA_DIRS:
        _function(store, 'extra', f'{directory}/m.py')
    _function(store, 'in_tests', 'tests/test_x.py')
    store.upsert_test_run(PY + 't', 'pass', 0.5, 't', language='python')
    test_symbol = store.insert_symbol(
        symbol_name=PY + 't', symbol_type='test', file_path='<test>', line_number=0,
        qualified_name=PY + 't', language='python',
    )
    store.insert_relationship(covered, test_symbol, 'covered-by')
    return store


# --- the safety net, scoped (the D1 spec) --------------------------------------------------------

def test_an_explicit_scope_counts_only_symbols_under_the_roots(scoped):
    net = _compute_symbol_safety_net(scoped, 'python', roots=['calc'])

    assert net['total_symbols'] == 2
    assert net['covered_symbols'] == 1
    assert net['uncovered_symbols'] == 1
    assert [u['symbol'] for u in net['uncovered_top']] == ['calc/ops.py:sub']
    assert {r['file_path'] for r in net['prod_rows']} == {'calc/ops.py'}


def test_whole_project_scope_drops_only_the_standard_omits(scoped):
    net = _compute_symbol_safety_net(scoped, 'python')

    kept = {r['file_path'] for r in net['prod_rows']}
    assert kept == {'calc/ops.py', 'vendor_x/m.py', 'scripts/m.py'}
    assert net['total_symbols'] == 4 and net['covered_symbols'] == 1


def test_the_omits_also_apply_inside_an_explicit_scope(scoped):
    _function(scoped, 'deep', 'calc/.hidden/m.py')
    _function(scoped, 'egg', 'calc/pkg.egg-info/m.py')

    net = _compute_symbol_safety_net(scoped, 'python', roots=['calc'])

    assert net['total_symbols'] == 2


def test_a_module_root_and_several_roots_are_honoured(scoped):
    _function(scoped, 'lone', 'tool.py')

    net = _compute_symbol_safety_net(scoped, 'python', roots=['tool', 'scripts'])

    assert {r['file_path'] for r in net['prod_rows']} == {'tool.py', 'scripts/m.py'}


def test_the_javascript_safety_net_follows_its_own_roots_not_the_python_ones(store):
    _function(store, 'py', 'calc/ops.py')
    store.insert_symbol(
        symbol_name='jsFn', symbol_type='function', file_path=str(store.index_root) + '/web/mod.js',
        line_number=1, qualified_name='jsFn', language='javascript', line_end=3,
    )

    assert [r['file_path'] for r in _compute_symbol_safety_net(store, 'javascript')['prod_rows']] == ['web/mod.js']
    assert [r['file_path'] for r in _compute_symbol_safety_net(store, 'javascript', roots=['web'])['prod_rows']] == ['web/mod.js']
    assert _compute_symbol_safety_net(store, 'javascript', roots=['calc'])['prod_rows'] == []


# --- the root matcher ----------------------------------------------------------------------------

@pytest.mark.parametrize('path, roots, expected', [
    ('calc/ops.py', ['calc'], True),
    ('calc/sub/ops.py', ['calc'], True),
    ('calcium/ops.py', ['calc'], False),       # prefix of a name is not a directory prefix
    ('calc.py', ['calc'], True),               # a module root
    ('calc/ops.py', ['calc/ops.py'], True),    # a file root
    ('calc/sub/ops.py', ['calc.sub'], True),   # a dotted module name
    ('calc/sub.py', ['calc.sub'], True),
    ('other/x.py', ['calc', 'lib'], False),
    ('anything/x.py', None, True),             # no scope: everything
    ('anything/x.py', ['.'], True),            # the whole project
])
def test_is_in_python_roots(path, roots, expected):
    assert is_in_python_roots(path, roots) is expected


# --- how the roots reach the safety net ----------------------------------------------------------

def test_the_pipeline_tells_the_report_the_resolved_roots():
    plan = js_runner.JsPlan(js_runner.JsDetection())
    scoped_ctx = coverage_run.PipelineContext(
        root=None, output_path="o.html", requested_sources=["auto"], slow_threshold=0.5, pytest_args=[],
        js_plan=plan, cov_sources=["app", "lib"],
    )
    whole_ctx = coverage_run.PipelineContext(
        root=None, output_path="o.html", requested_sources=["."], slow_threshold=0.5, pytest_args=[],
        js_plan=plan, cov_sources=["."], whole_project=True,
    )

    assert coverage_run._report_run_info(scoped_ctx)["python"]["roots"] == ["app", "lib"]
    assert "roots" not in coverage_run._report_run_info(whole_ctx)["python"]


def test_normalize_keeps_clean_roots_and_drops_unsafe_ones(tmp_path):
    raw = {"python": {"ran": True, "scope": "calc", "roots": ["calc", "/etc", "../x", "a\\b", "", 7, "lib/", "calc"]}}

    assert normalize_run_info(raw, tmp_path)["python"]["roots"] == ["calc", "lib"]
    assert normalize_run_info({"python": {"ran": True, "roots": "calc"}}, tmp_path)["python"]["roots"] is None
    assert normalize_run_info({"python": {"ran": True, "roots": ["/etc"]}}, tmp_path)["python"]["roots"] is None
    assert normalize_run_info({"python": {"ran": True}}, tmp_path)["python"]["roots"] is None
    assert normalize_run_info({"python": {"ran": True, "roots": ["a"] * 500}}, tmp_path)["python"]["roots"] == ["a"]


def _project(base):
    (base / "calc").mkdir()
    (base / "calc" / "ops.py").write_text("def add():\n    return 1\n\ndef sub():\n    return 2\n")
    for directory in ('vendor_x', '.hidden', '.venv'):
        (base / directory).mkdir()
        (base / directory / "m.py").write_text("def extra():\n    return 1\n")
    assert run_via(base, "index", ".").returncode == 0
    data = base / ".coverage"
    cd = coverage.CoverageData(basename=str(data))
    cd.set_context(PY + "test_add")
    cd.add_arcs({str(base / "calc" / "ops.py"): {(1, 2)}})
    cd.write()
    (base / ".via" / "test_runs.json").write_text(json.dumps({
        PY + "test_add": {"status": "pass", "duration_seconds": 0.01, "last_run_at": "2026-12-01T00:00:00"},
    }))
    assert cov.import_contexts(str(base), str(data)) == 0
    return data


def _symbol_files(payload):
    return {entry[0].split(':', 1)[0] for entry in payload["symbols"]}


def test_the_report_payload_is_scoped_to_the_run_roots(tmp_path):
    base = tmp_path.resolve()
    data = _project(base)
    with DatabaseStore(str(base / ".via" / "index.db"), str(base)) as store:
        scoped_payload = build_unified_quality_data(
            store, str(data), update_history=False,
            run_info={"python": {"ran": True, "scope": "calc", "roots": ["calc"]}},
        )
        whole_payload = build_unified_quality_data(
            store, str(data), update_history=False,
            run_info={"python": {"ran": True, "scope": "whole project (--source .)"}},
        )
        legacy_payload = build_unified_quality_data(store, str(data), update_history=False)

    assert _symbol_files(scoped_payload) == {"calc/ops.py"}
    assert scoped_payload["coverage"]["total_symbols"] == 2
    assert _symbol_files(whole_payload) == {"calc/ops.py", "vendor_x/m.py"}
    assert _symbol_files(legacy_payload) == _symbol_files(whole_payload)
