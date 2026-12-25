"""Sprint 29 D1: the Python symbol safety net honours the resolved source scope and the standard omits."""

import json

import coverage
import pytest

from tests.junit_runs import write_junit
from tests.via_runner import run_via
from via.commands import coverage as cov
from via.commands.coverage_report import _compute_symbol_safety_net
from via.commands.coverage_unified import build_unified_quality_data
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


# --- the safety net: the whole project minus the standard omits ----------------------------------

def test_the_safety_net_drops_only_the_standard_omits(scoped):
    net = _compute_symbol_safety_net(scoped, 'python')

    kept = {r['file_path'] for r in net['prod_rows']}
    assert kept == {'calc/ops.py', 'vendor_x/m.py', 'scripts/m.py'}
    assert net['total_symbols'] == 4 and net['covered_symbols'] == 1
    assert [u['symbol'] for u in net['uncovered_top']][0] in {
        'calc/ops.py:sub', 'vendor_x/m.py:extra', 'scripts/m.py:extra',
    }


def test_hidden_and_egg_info_directories_are_omitted_at_any_depth(scoped):
    _function(scoped, 'deep', 'calc/.hidden/m.py')
    _function(scoped, 'egg', 'calc/pkg.egg-info/m.py')

    net = _compute_symbol_safety_net(scoped, 'python')

    assert net['total_symbols'] == 4


def test_the_safety_net_counts_each_language_on_its_own(store):
    _function(store, 'py', 'calc/ops.py')
    store.insert_symbol(
        symbol_name='jsFn', symbol_type='function', file_path=str(store.index_root) + '/web/mod.js',
        line_number=1, qualified_name='jsFn', language='javascript', line_end=3,
    )

    assert [r['file_path'] for r in _compute_symbol_safety_net(store, 'javascript')['prod_rows']] == ['web/mod.js']
    assert [r['file_path'] for r in _compute_symbol_safety_net(store, 'python')['prod_rows']] == ['calc/ops.py']


# --- what the report counts ----------------------------------------------------------------------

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
    write_junit(base / "junit.xml", {
        PY + "test_add": {"status": "pass", "duration_seconds": 0.01, "last_run_at": "2026-12-01T00:00:00"},
    })
    assert cov.import_contexts(str(base), str(data)) == 0
    return data


def test_the_report_counts_the_whole_project_except_the_standard_omits(tmp_path):
    base = tmp_path.resolve()
    data = _project(base)
    with DatabaseStore(str(base / ".via" / "index.db"), str(base)) as store:
        payload = build_unified_quality_data(store, str(data))

    files = {target["path"] for target in payload["coverage_projection"]["targets"]["symbols"]}
    assert files == {"calc/ops.py", "vendor_x/m.py"}  # hidden and virtualenv directories are omitted
