"""Sprint 30 (ADR-30-2): the JS symbol safety net honours the run's roots and the auto-exclusion predicate."""

import pytest

from via.commands import coverage_run, js_runner
from via.commands.coverage_report import _compute_symbol_safety_net
from via.commands.coverage_unified import normalize_run_info
from via.commands.test_languages import JavaScriptAdapter, PythonAdapter
from via.db.store import DatabaseStore

PATHS = [
    "via/web/static/app.js",
    "scripts/security-scan-js.mjs",
    "agents/x/lib.js",
    "agents/trin/shots/a.js",
    "src/agents/planner.js",
    "via/data/js/via_vitest_setup.mjs",
    "via/data/js/vitest.via.config.mjs",
    "src/build/y.js",
    "src/ui/z.js",
    "tests/t.js",
    "src/ui/z.test.js",
    "src/ui/node_modules/p/i.js",
    "src/.via/a.js",
    "src/.git/a.js",
    "htmlcov/c.js",
]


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


def _files(net):
    return {r['file_path'] for r in net['prod_rows']}


def test_without_roots_the_auto_exclusions_drop_agents_harness_outputs_and_tests(store):
    net = _compute_symbol_safety_net(store, 'javascript')

    assert _files(net) == {
        "via/web/static/app.js", "scripts/security-scan-js.mjs", "src/agents/planner.js", "src/ui/z.js",
    }


def test_roots_limit_the_scope(store):
    net = _compute_symbol_safety_net(store, 'javascript', roots=['via/web/static'])

    assert _files(net) == {"via/web/static/app.js"}


def test_auto_roots_still_apply_the_auto_exclusions_inside_a_root(store):
    net = _compute_symbol_safety_net(store, 'javascript', roots=['src'], explicit=False)

    assert _files(net) == {"src/agents/planner.js", "src/ui/z.js"}  # src/build/y.js is output


def test_explicit_roots_bypass_the_auto_exclusions(store):
    net = _compute_symbol_safety_net(store, 'javascript', roots=['agents/x', 'via/data/js', 'htmlcov'], explicit=True)

    assert _files(net) == {
        "agents/x/lib.js", "via/data/js/via_vitest_setup.mjs", "via/data/js/vitest.via.config.mjs", "htmlcov/c.js",
    }


def test_explicit_roots_never_bypass_the_hard_rules(store):
    net = _compute_symbol_safety_net(store, 'javascript', roots=['src', 'tests'], explicit=True)

    assert _files(net) == {"src/agents/planner.js", "src/build/y.js", "src/ui/z.js", "tests/t.js"}
    # tests/t.js is kept only because the user named `tests`; node_modules, .via, .git and *.test.js never come back.


def test_the_python_branch_ignores_the_new_parameters(store):
    store.insert_symbol(
        symbol_name='py', symbol_type='function', file_path=str(store.index_root) + '/calc/ops.py',
        line_number=1, qualified_name='py', language='python', line_end=3,
    )

    with_flags = _compute_symbol_safety_net(store, 'python', roots=['calc'], explicit=True)

    assert _files(with_flags) == {'calc/ops.py'}
    assert _compute_symbol_safety_net(store, 'python', roots=['calc']) == with_flags


def test_the_report_uses_the_shared_predicate(store, monkeypatch):
    from via.commands import coverage_report

    seen = []
    monkeypatch.setattr(coverage_report, "is_js_auto_excluded", lambda path: seen.append(path) or False)

    _compute_symbol_safety_net(store, 'javascript')

    assert "agents/x/lib.js" in seen


# --- normalize_run_info: untrusted roots and explicit ---------------------------------------------

def test_javascript_roots_and_explicit_are_cleaned(tmp_path):
    raw = {"javascript": {
        "ran": True, "roots": ["via/web/static", "/etc", "../x", "a\\b", "", 7, "lib/", "via/web/static"],
        "explicit": True,
    }}

    info = normalize_run_info(raw, tmp_path)["javascript"]

    assert info["roots"] == ["via/web/static", "lib"]
    assert info["explicit"] is True


@pytest.mark.parametrize("value", ["false", "False", "0", 1, 2, [True], {"a": 1}, None, False])
def test_only_the_boolean_true_means_explicit(tmp_path, value):
    """P30-4: the truthy string "false" must not widen the report scope."""
    info = normalize_run_info({"javascript": {"ran": True, "roots": ["lib"], "explicit": value}}, tmp_path)["javascript"]

    assert info["explicit"] is False


@pytest.mark.parametrize("raw", [{"ran": True}, {"ran": True, "roots": "x", "explicit": "yes"}, {"ran": True, "roots": ["/etc"]}])
def test_missing_or_hostile_javascript_scope_degrades_without_raising(tmp_path, raw):
    info = normalize_run_info({"javascript": raw}, tmp_path)["javascript"]

    assert info["roots"] is None
    assert isinstance(info["explicit"], bool)


def test_the_roots_list_is_bounded_and_python_entries_are_unchanged(tmp_path):
    info = normalize_run_info({
        "python": {"ran": True, "roots": ["calc"]},
        "javascript": {"ran": True, "roots": [f"d{i}" for i in range(500)], "explicit": True},
    }, tmp_path)

    assert len(info["javascript"]["roots"]) == 64
    assert info["python"]["roots"] == ["calc"]
    assert info["python"]["explicit"] is False


# --- what the pipeline reports -------------------------------------------------------------------

def _ctx(js_sources, js_roots, whole=False):
    return coverage_run.PipelineContext(
        root=None, output_path="o.html", requested_sources=["auto"], slow_threshold=0.5, pytest_args=[],
        js_plan=js_runner.JsPlan(js_runner.JsDetection()), cov_sources=["app"],
        requested_js_sources=js_sources, js_roots=js_roots, js_whole_project=whole, run_js=True,
        js_result=js_runner.JsRunResult(ok=True),
    )


def test_the_javascript_run_info_carries_roots_and_explicit(monkeypatch):
    auto = coverage_run._javascript_run_info(_ctx(["auto"], ["via/web/static", "scripts"]))
    explicit = coverage_run._javascript_run_info(_ctx(["agents/x"], ["agents/x"]))
    whole = coverage_run._javascript_run_info(_ctx(["."], ["."], whole=True))

    assert auto["roots"] == ["via/web/static", "scripts"] and auto["explicit"] is False
    assert explicit["roots"] == ["agents/x"] and explicit["explicit"] is True
    assert "roots" not in whole and whole["explicit"] is True


# --- the adapters --------------------------------------------------------------------------------

def test_the_javascript_adapter_numbers_equal_the_scoped_safety_net(store):
    net = _compute_symbol_safety_net(store, 'javascript', roots=['via/web/static', 'scripts'])

    coverage = JavaScriptAdapter().module_coverage(store, str(store.index_root), roots=['via/web/static', 'scripts'])

    assert net['total_symbols'] == 2 and coverage['cov_pct'] == 0.0
    unscoped = JavaScriptAdapter().module_coverage(store, str(store.index_root))
    assert unscoped['cov_pct'] == 0.0


def test_the_python_adapter_ignores_roots_and_explicit(monkeypatch):
    calls = []
    monkeypatch.setattr(
        "via.commands.coverage_report._compute_module_coverage", lambda data, root: calls.append((data, root)) or {"x": 1}
    )

    assert PythonAdapter().module_coverage("data", "root", roots=['x'], explicit=True) == {"x": 1}
    assert calls == [("data", "root")]
