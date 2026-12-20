"""Sprint 29 Task 5.4 (SEC-P5-1/P5-2/P5-3): hostile test files cannot make the JS analyzer burn CPU or memory.

A test file is untrusted input (a repo or a dependency can ship one). `via coverage report` reads it at
report time, so every cost must be bounded by a documented cap, never by what the file contains:

* `js_test_ids`: numeric-run memo, step budgets (per template and per lookup), placeholder / template /
  depth caps, linear tokenizer, memoised lookup.
* `js_test_analyzer`: file-size cap, cumulative suite-path cap (depth squared), per-scope hook totals,
  bounded snippet decode, `O_NOFOLLOW | O_NONBLOCK` + regular-file check when opening.
* `JavaScriptAdapter`: grammar-load errors degrade to "assertion analysis not available".

Bounds are generous wall-clock ceilings (a fixed run takes well under a tenth of them) or exact
allocation/step counts; none of them sleeps or polls.
"""

import ast
import os
import threading
import time
import tracemalloc
from pathlib import Path

import pytest

import via.parsers.js_test_analyzer as analyzer_module
import via.parsers.js_test_ids as ids_module
from via.commands.test_languages import JavaScriptAdapter
from via.parsers.js_test_analyzer import RuntimeIdResolver, analyze_test_file, resolve_runtime_id
from via.parsers.js_test_ids import matches_tokens, tokenize_template

NOT_AVAILABLE = (None, [], '', set())


def _one_test_file(title: str, name: str = 't.test.js'):
    return analyze_test_file(name, f"it('{title}', () => {{ expect(1 + 1).toBe(2); }});")


def _timed(fn):
    started = time.perf_counter()
    result = fn()
    return result, time.perf_counter() - started


# ---------------------------------------------------------------- P5-1a: numeric tokens, the %d repro

def test_three_hundred_percent_d_then_literal_against_a_thousand_digits_finishes_fast():
    """The repro: each `%d` used to try 32 `float()` slices from every reachable position."""
    entries = _one_test_file('%d' * 300 + 'Z')
    result, elapsed = _timed(lambda: resolve_runtime_id(entries, '1' * 1000))
    assert result is None
    assert elapsed < 2.0


def test_the_largest_allowed_template_of_numeric_tokens_fails_fast_not_slowly():
    entries = _one_test_file('%d' * ids_module.MAX_PLACEHOLDERS + 'Z')
    result, elapsed = _timed(lambda: resolve_runtime_id(entries, '1' * 1000))
    assert result is None
    assert elapsed < 2.0


def test_a_template_with_more_placeholders_than_the_cap_never_matches_even_a_valid_expansion():
    ok = '%d' * ids_module.MAX_PLACEHOLDERS
    over = '%d' * (ids_module.MAX_PLACEHOLDERS + 1)
    digits = '1' * (ids_module.MAX_PLACEHOLDERS + 1)
    assert resolve_runtime_id(_one_test_file(ok), '1' * ids_module.MAX_PLACEHOLDERS) is not None
    assert resolve_runtime_id(_one_test_file(over), digits) is None


def test_numeric_matching_still_agrees_with_the_unbudgeted_meaning():
    """Memoised numeric runs keep NaN / Infinity / signs / exponents (same rule as before the fix)."""
    for text in ('1', '-1.5e3', '+7', 'NaN', 'Infinity', '-Infinity', '12'):
        tokens, _, _ = tokenize_template('%d')
        assert matches_tokens(tokens, text), text
    for text in ('', 'x', '1x', '--1', 'nan', '1.2.3'):
        tokens, _, _ = tokenize_template('%d')
        assert not matches_tokens(tokens, text), text


def test_a_step_budget_makes_the_matcher_answer_no_match_not_raise(monkeypatch):
    tokens, _, _ = tokenize_template('adds %d and %i')
    assert matches_tokens(tokens, 'adds 1 and 22') is True
    monkeypatch.setattr(ids_module, 'MATCH_STEP_BUDGET', 3)
    assert matches_tokens(tokens, 'adds 1 and 22') is False


def test_the_default_step_budget_bounds_the_worst_allowed_template():
    tokens, _, _ = tokenize_template('%s' * ids_module.MAX_PLACEHOLDERS + 'Z')
    result, elapsed = _timed(lambda: matches_tokens(tokens, 'a' * ids_module.MAX_RUNTIME_ID))
    assert result is False
    assert elapsed < 2.0


# ---------------------------------------------------------------- P5-1b: tokenizer is linear, long titles are capped

@pytest.mark.parametrize('template', ['a' * 200_000, '%%' * 100_000, '$a' * 50_000, '%d' * 100_000])
def test_tokenizing_a_huge_title_is_linear(template):
    (tokens, _, _), elapsed = _timed(lambda: tokenize_template(template))
    assert tokens
    assert elapsed < 2.0


def test_tokenizer_output_is_unchanged_by_the_linear_rewrite():
    assert tokenize_template('a%%b%dc$x.y d') == ([('lit', 'a%b'), ('num', ''), ('lit', 'c'), ('any', ''), ('lit', ' d')], 6, True)
    assert tokenize_template('plain') == ([('lit', 'plain')], 5, False)
    assert tokenize_template('cost $5') == ([('lit', 'cost $5')], 7, False)


@pytest.mark.parametrize('title', ['x' * 200_000, '%%' * 100_000, '%d' * 100_000, '$a' * 60_000])
def test_a_huge_title_resolves_to_no_entry_quickly(title):
    started = time.perf_counter()
    entries = _one_test_file(title)
    resolver = RuntimeIdResolver(entries)
    assert resolver.lookup('x' * 500) is None
    assert resolver.lookup('1' * 500) is None
    assert time.perf_counter() - started < 5.0


def test_a_long_title_inside_the_caps_still_resolves_exactly():
    title = 'y' * 4000
    assert 4000 < ids_module.MAX_RUNTIME_ID <= ids_module.MAX_TEMPLATE_CHARS
    assert resolve_runtime_id(_one_test_file(title), title) is not None


def test_a_normal_template_resolves_after_the_caps():
    entries = _one_test_file('adds %d and %i')
    assert resolve_runtime_id(entries, 'adds 1 and 22') is not None


# ---------------------------------------------------------------- P5-1f: lookup is memoised and prefiltered

def test_lookup_is_memoised_per_runtime_id(monkeypatch):
    source = '\n'.join(f"it('case {n} %d', () => {{ expect({n}).toBe({n}); }});" for n in range(30))
    resolver = RuntimeIdResolver(analyze_test_file('t.test.js', source))
    calls = []
    real = ids_module.matches_tokens
    monkeypatch.setattr(ids_module, 'matches_tokens', lambda *a, **k: calls.append(1) or real(*a, **k))
    first = resolver.lookup('case 7 3')
    used = len(calls)
    assert first is not None and used >= 1
    assert resolver.lookup('case 7 3') is first
    assert resolver.lookup('case 7 3') is first
    assert len(calls) == used


def test_templates_that_cannot_fit_the_id_are_skipped_without_running_the_dp(monkeypatch):
    source = (
        "it('abc%dxyz', () => { expect(1).toBe(1); });\n"
        "it('%d%d%d%d%d%d%d%d', () => { expect(1).toBe(1); });\n"
    )
    resolver = RuntimeIdResolver(analyze_test_file('t.test.js', source))
    calls = []
    real = ids_module.matches_tokens
    monkeypatch.setattr(ids_module, 'matches_tokens', lambda *a, **k: calls.append(1) or real(*a, **k))
    assert resolver.lookup('zzz') is None  # shorter than either minimum, wrong prefix
    assert resolver.lookup('abc1xyz') is not None
    assert len(calls) == 1  # only the `abc%dxyz` template passed the length/prefix/suffix prefilter


def test_one_lookup_has_a_global_step_budget_across_many_templates(monkeypatch):
    source = '\n'.join(f"it('case {n} %s %s %s tail', () => {{ expect({n}).toBe({n}); }});" for n in range(400))
    resolver = RuntimeIdResolver(analyze_test_file('t.test.js', source))
    assert resolver.lookup('case 3 a b c tail') is not None
    resolver = RuntimeIdResolver(analyze_test_file('t.test.js', source))  # fresh memo
    monkeypatch.setattr(ids_module, 'LOOKUP_STEP_BUDGET', 50)
    assert resolver.lookup('case 3 a b c tail') is None  # budget exhausted: graceful "no entry"


# ---------------------------------------------------------------- P5-1c: depth-squared suite paths

def _nested_describes(levels: int) -> str:
    return (
        "describe('d', () => { it('t', () => { expect(1 + 1).toBe(2); });\n" * levels
        + '});' * levels
        + '\n'
    )


def test_a_test_at_every_level_of_two_thousand_nested_describes_is_bounded(tmp_path):
    path = tmp_path / 'deep.test.js'
    path.write_text(_nested_describes(2000), encoding='utf-8')
    tracemalloc.start()
    try:
        started = time.perf_counter()
        entries = analyze_test_file(path)
        resolver = RuntimeIdResolver(entries)
        elapsed = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    elements = sum(len(key[0]) + 1 for key in entries)
    assert 100 <= len(entries) < 2000  # graceful: the shallow levels keep their entries
    assert elements <= analyzer_module.MAX_PATH_ELEMENTS
    assert max(len(key[0]) for key in entries) < 1000  # nothing beyond the cumulative cap
    assert peak < 64 * 1024 * 1024
    assert elapsed < 30.0
    assert resolver.lookup('d > t') is not None  # shallow ids still resolve


def test_the_single_leaf_ten_thousand_deep_describe_gets_no_entry_and_does_not_crash(tmp_path):
    """The Sprint 29 deep fixture (one leaf) is past the hard depth cap: no entry, no RecursionError (C26, P5-5)."""
    path = tmp_path / 'one_leaf.test.js'
    path.write_text("describe('d', () => {" * 10_000 + "it('leaf', () => { expect(1).toBe(2); });" + '});' * 10_000, encoding='utf-8')
    assert analyze_test_file(path) == {}


def test_a_leaf_exactly_at_the_depth_cap_keeps_its_entry_and_one_level_deeper_does_not():
    cap = analyzer_module.MAX_SCOPE_DEPTH
    assert cap == ids_module.MAX_SUITE_DEPTH  # a deeper suite path could never be matched by the resolver anyway

    def source(levels):
        return "describe('d', () => {" * levels + "it('leaf', () => { expect(1).toBe(2); });" + '});' * levels

    (key,), info = zip(*analyze_test_file('t.test.js', source(cap)).items())
    assert len(key[0]) == cap and info[0].asserts == 1
    assert analyze_test_file('t.test.js', source(cap + 1)) == {}


def test_a_group_deeper_than_the_suite_depth_cap_is_unmatchable_not_tokenized(monkeypatch):
    calls = []
    real = ids_module.tokenize_template
    monkeypatch.setattr(ids_module, 'tokenize_template', lambda *a, **k: calls.append(1) or real(*a, **k))
    depth = ids_module.MAX_SUITE_DEPTH + 1
    key = (tuple('d' for _ in range(depth)), 't', 1)
    resolver = RuntimeIdResolver({key: analyzer_module.TestAstInfo(asserts=1)})
    assert calls == []
    assert resolver.lookup(' > '.join(('d',) * depth + ('t',))) is None


# ---------------------------------------------------------------- P5-1d: hooks x tests

def test_five_thousand_hooks_times_five_thousand_tests_in_one_scope_is_linear(tmp_path):
    hooks = "beforeEach(() => { expect(1).toBe(1); });\n" * 5000
    tests = '\n'.join(f"it('t{n}', () => {{ expect({n}).toBe({n}); }});" for n in range(5000))
    path = tmp_path / 'hooks.test.js'
    path.write_text(f"describe('d', () => {{\n{hooks}{tests}\n}});\n", encoding='utf-8')
    assert path.stat().st_size < analyzer_module.MAX_FILE_BYTES
    entries, elapsed = _timed(lambda: analyze_test_file(path))
    assert len(entries) == 5000
    assert {info.asserts for info in entries.values()} == {5001}
    assert elapsed < 20.0


def test_shared_hooks_are_still_named_and_inherited_after_the_per_scope_cache():
    source = (
        "beforeAll(() => { expect(1).toBe(1); });\n"
        "describe('a', () => { beforeAll(() => {}); it('x', () => { expect(2).toBe(2); });\n"
        "  describe('b', () => { afterAll(() => {}); it('y', () => { expect(3).toBe(3); }); }); });\n"
    )
    entries = analyze_test_file('t.test.js', source)
    by_title = {key[1]: info for key, info in entries.items()}
    assert by_title['x'].shared_helpers == {'beforeAll@(file)', 'beforeAll@a'}
    assert by_title['y'].shared_helpers == {'beforeAll@(file)', 'beforeAll@a', 'afterAll@a > b'}
    assert by_title['x'].asserts == 2 and by_title['y'].asserts == 2


def test_a_shared_hook_label_in_a_very_deep_scope_is_short_and_unique():
    depth = analyzer_module.MAX_LABEL_DEPTH + 5
    source = (
        "describe('d', () => { beforeAll(() => {});\n" * depth
        + "it('leaf', () => { expect(1).toBe(2); });"
        + '});' * depth
    )
    (info,) = analyze_test_file('t.test.js', source).values()
    labels = sorted(info.shared_helpers)
    assert len(labels) == depth and len(set(labels)) == depth
    assert max(len(label) for label in labels) < 200


# ---------------------------------------------------------------- P5-1e: snippet decode is bounded

def test_snippet_never_decodes_more_than_a_small_window_of_a_huge_node():
    class Node:
        start_byte = 0
        end_byte = 8_000_000

    src = b'x ' * 4_000_000
    tracemalloc.start()
    try:
        snippet = analyzer_module._snippet(Node(), src)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert snippet == 'x ' * 30
    assert peak < 256 * 1024


def test_snippet_text_is_unchanged_for_normal_nodes():
    entries = analyze_test_file('t.test.js', "it('x', () => { expect(true).toBe(true); });")
    (info,) = entries.values()
    assert info.smells == ['tautology'] and info.detail == 'expect(true).toBe(true)'


def test_expect_inside_expect_ten_thousand_deep_has_no_quadratic_cost():
    depth = 10_000
    source = "it('x', () => { " + 'expect(f(' * depth + '1' + ')).toBe(1)' * depth + '; });'
    entries, elapsed = _timed(lambda: analyze_test_file('t.test.js', source))
    assert len(entries) == 1
    assert elapsed < 10.0


# ---------------------------------------------------------------- P5-1g: file-size cap

def test_a_test_file_over_the_analyzer_cap_is_not_available(tmp_path):
    cap = analyzer_module.MAX_FILE_BYTES
    assert cap <= 2 * 1024 * 1024
    big = "it('x', () => { expect(1).toBe(2); });\n"
    path = tmp_path / 'big.test.js'
    path.write_text(big + ' ' * (cap - len(big) + 1), encoding='utf-8')
    assert analyze_test_file(path) == {}
    path.write_text(big + ' ' * (cap - len(big)), encoding='utf-8')
    assert len(analyze_test_file(path)) == 1


# ---------------------------------------------------------------- P5-2: FIFO, symlink, TOCTOU

def _run_with_timeout(fn, seconds=5.0):
    outcome = {}

    def target():
        try:
            outcome['value'] = fn()
        except BaseException as exc:  # noqa: BLE001 - reported to the asserting test
            outcome['error'] = exc

    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    thread.join(seconds)
    return thread.is_alive(), outcome


def _unblock_fifo(path: Path) -> None:
    try:
        fd = os.open(path, os.O_WRONLY | os.O_NONBLOCK)
    except OSError:
        return
    os.close(fd)


def test_a_fifo_named_like_a_test_file_is_not_available_and_does_not_block(tmp_path):
    fifo = tmp_path / 'x.test.js'
    os.mkfifo(fifo)
    try:
        blocked, outcome = _run_with_timeout(lambda: analyze_test_file(fifo))
    finally:
        _unblock_fifo(fifo)
    assert not blocked, 'analyze_test_file blocked on a FIFO'
    assert isinstance(outcome.get('error'), OSError)


def test_the_adapter_reports_a_fifo_test_file_as_not_available_without_blocking(tmp_path):
    (tmp_path / 'tests').mkdir()
    fifo = tmp_path / 'tests' / 'x.test.js'
    os.mkfifo(fifo)
    try:
        blocked, outcome = _run_with_timeout(
            lambda: JavaScriptAdapter().test_ast_info('tests/x.test.js::case', str(tmp_path), {})
        )
    finally:
        _unblock_fifo(fifo)
    assert not blocked, 'the report blocked on a FIFO'
    assert outcome['value'] == NOT_AVAILABLE


def test_a_device_or_directory_is_not_read_as_a_test_file(tmp_path):
    directory = tmp_path / 'dir.test.js'
    directory.mkdir()
    with pytest.raises(OSError):
        analyze_test_file(directory)
    with pytest.raises(OSError):
        analyze_test_file('/dev/null')


def test_a_symlinked_final_component_is_refused_even_when_resolution_is_skipped(tmp_path):
    """TOCTOU: after `realpath` a path component can become a link; O_NOFOLLOW refuses it."""
    outside = tmp_path / 'outside.test.js'
    outside.write_text("it('x', () => { expect(1).toBe(2); });", encoding='utf-8')
    link = tmp_path / 'inside.test.js'
    link.symlink_to(outside)
    with pytest.raises(OSError):
        analyze_test_file(link)
    assert len(analyze_test_file(outside)) == 1


def test_the_adapter_refuses_a_symlink_to_a_file_outside_the_root(tmp_path):
    root = tmp_path / 'root'
    (root / 'tests').mkdir(parents=True)
    outside = tmp_path / 'outside.test.js'
    outside.write_text("it('x', () => { expect(1).toBe(2); });", encoding='utf-8')
    (root / 'tests' / 'a.test.js').symlink_to(outside)
    assert JavaScriptAdapter().test_ast_info('tests/a.test.js::x', str(root), {}) == NOT_AVAILABLE


def test_a_regular_file_is_still_read_through_the_hardened_open(tmp_path):
    path = tmp_path / 'ok.test.js'
    path.write_text("it('x', () => { expect(1).toBe(2); });", encoding='utf-8')
    assert len(analyze_test_file(path)) == 1


# ---------------------------------------------------------------- P5-3: grammar / import failures degrade

@pytest.mark.parametrize('error', [ImportError('no tree-sitter'), RuntimeError('grammar failed to load')])
def test_a_grammar_load_failure_degrades_to_not_available_and_is_cached(tmp_path, monkeypatch, error):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'a.test.js').write_text("it('x', () => { expect(1).toBe(2); });", encoding='utf-8')
    calls = []

    def boom(*args, **kwargs):
        calls.append(1)
        raise error

    monkeypatch.setattr(analyzer_module, 'analyze_test_file', boom)
    adapter, cache = JavaScriptAdapter(), {}
    assert adapter.test_ast_info('tests/a.test.js::x', str(tmp_path), cache) == NOT_AVAILABLE
    assert adapter.test_ast_info('tests/a.test.js::y', str(tmp_path), cache) == NOT_AVAILABLE
    assert len(calls) == 1  # the failure is cached as "no resolver"


def test_a_real_grammar_load_error_inside_the_parser_is_also_not_available(tmp_path, monkeypatch):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'a.test.js').write_text("it('x', () => { expect(1).toBe(2); });", encoding='utf-8')

    def boom(self, path):
        raise RuntimeError('Incompatible Language version')

    monkeypatch.setattr(analyzer_module.JavaScriptParser, 'get_tree_sitter_parser', boom)
    assert JavaScriptAdapter().test_ast_info('tests/a.test.js::x', str(tmp_path), {}) == NOT_AVAILABLE


# ---------------------------------------------------------------- C26 follow-up: dispatch-aware call graph

def _dispatch_aware_graph(module_path: Path):
    """Module call graph that also follows `getattr(self, _DISPATCH...)` handler names and string tables."""
    tree = ast.parse(module_path.read_text(encoding='utf-8'))
    funcs = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            funcs.setdefault(node.name, []).append(node)
    handler_names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign) and getattr(node.target, 'id', None) == '_DISPATCH':
            handler_names = {c.value for c in ast.walk(node.value) if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    handler_names |= {'_on_other'}
    graph = {name: set() for name in funcs}
    for name, defs in funcs.items():
        for fn in defs:
            dynamic = False
            for call in ast.walk(fn):
                if isinstance(call, ast.Call):
                    callee = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, 'id', None)
                    if callee in funcs:
                        graph[name].add(callee)
                    if callee == 'getattr':
                        dynamic = True
            if dynamic:
                graph[name] |= handler_names
    return graph, handler_names


def _reaches_itself(graph):
    found = []
    for start in graph:
        stack, seen = list(graph[start]), set()
        while stack:
            name = stack.pop()
            if name == start:
                found.append(start)
                break
            if name not in seen:
                seen.add(name)
                stack.extend(graph.get(name, ()))
    return found


def test_the_call_graph_including_getattr_dispatch_has_no_cycle():
    module_path = Path(analyzer_module.__file__)
    graph, handlers = _dispatch_aware_graph(module_path)
    assert {'_on_call', '_on_try', '_on_other'} <= handlers  # the table's handlers are really followed
    assert 'run' in graph and '_on_call' in graph['run']
    assert _reaches_itself(graph) == []


def test_the_dispatch_aware_check_would_catch_a_handler_that_re_enters_the_walker():
    graph = {'run': {'_on_call'}, '_on_call': {'run'}}
    assert _reaches_itself(graph) == ['run', '_on_call']


# ---------------------------------------------------------------- P5-5: depth-scaled hook labels and helper lookups

def test_a_beforeall_at_every_level_of_a_ten_thousand_deep_describe_chain_is_bounded(tmp_path):
    """Retained label sets used to grow as depth squared (50 million entries at 10,000 levels)."""
    depth = 10_000
    path = tmp_path / 'hooks_deep.test.js'
    path.write_text(
        "describe('d', () => { beforeAll(() => {});\n" * depth
        + "it('leaf', () => { expect(1).toBe(2); });"
        + '});' * depth,
        encoding='utf-8',
    )
    assert path.stat().st_size < analyzer_module.MAX_FILE_BYTES
    tracemalloc.start()
    try:
        started = time.perf_counter()
        entries = analyze_test_file(path)
        elapsed = time.perf_counter() - started
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert entries == {}  # past the hard depth cap: no entry, not an exception
    assert peak < 64 * 1024 * 1024
    assert elapsed < 30.0


def test_a_beforeall_at_every_level_up_to_the_depth_cap_keeps_the_leaf_and_its_labels():
    cap = analyzer_module.MAX_SCOPE_DEPTH
    source = (
        "describe('d', () => { beforeAll(() => {});\n" * cap
        + "it('leaf', () => { expect(1).toBe(2); });"
        + '});' * cap
    )
    (info,) = analyze_test_file('t.test.js', source).values()
    assert len(info.shared_helpers) == cap
    assert info.asserts == 1


def test_many_distinct_deep_scopes_with_hooks_retain_a_bounded_number_of_label_elements(monkeypatch):
    """Wide and deep: a chain at the cap, then thousands of sibling scopes with their own beforeAll."""
    cap = analyzer_module.MAX_SCOPE_DEPTH
    monkeypatch.setattr(analyzer_module, 'MAX_LABEL_ELEMENTS', 5_000)
    siblings = 300  # 300 tests at depth 256 cost 77,100 path elements, under MAX_PATH_ELEMENTS
    source = (
        "describe('d', () => { beforeAll(() => {});\n" * (cap - 1)
        + ''.join(
            f"describe('s{n}', () => {{ beforeAll(() => {{}}); it('t', () => {{ expect({n}).toBe(1); }}); }});\n"
            for n in range(siblings)
        )
        + '});' * (cap - 1)
    )
    entries = analyze_test_file('t.test.js', source)
    assert len(entries) == siblings  # every test keeps its entry
    distinct = {id(info.shared_helpers): info.shared_helpers for info in entries.values()}
    assert sum(len(labels) for labels in distinct.values()) <= 5_000 + cap + 1  # the budget plus one scope's overshoot
    assert all(info.asserts == 1 for info in entries.values())


def test_repeated_helper_calls_at_the_depth_cap_share_one_bounded_lookup(monkeypatch):
    """One more call than the probe budget detects uncached lookups without a huge parse fixture.

    The global helper is beyond the hop cap, so this also checks that an unsuccessful lookup is
    memoised. Even one scope probe per uncached call exceeds the unchanged bound; the separate
    over-depth test below retains the 400,000-call stress fixture.
    """
    cap = analyzer_module.MAX_SCOPE_DEPTH
    probe_budget = analyzer_module.MAX_HELPER_HOPS + cap
    calls = 'a();' * (probe_budget + 1)
    source = (
        'function a() { expect(1).toBe(1); }\n'
        + "describe('d', () => {" * cap
        + f"it('leaf', () => {{ {calls} }});"
        + '});' * cap
    )
    assert len(source.encode('utf-8')) < analyzer_module.MAX_FILE_BYTES  # inside the file cap: the walks must be bounded
    probes = _count_helper_probes(monkeypatch)
    entries = analyze_test_file('t.test.js', source)
    assert len(entries) == 1
    assert 0 < len(probes) <= analyzer_module.MAX_HELPER_HOPS + cap  # one memoised walk, not one per call


def test_four_hundred_thousand_helper_calls_in_a_ten_thousand_deep_leaf_finish_fast_with_no_entry(tmp_path):
    depth = 10_000
    path = tmp_path / 'calls.test.js'
    path.write_text(
        'function a() { expect(1).toBe(1); }\n'
        + "describe('d', () => {" * depth
        + f"it('leaf', () => {{ {'a();' * 400_000} }});"
        + '});' * depth,
        encoding='utf-8',
    )
    assert path.stat().st_size < analyzer_module.MAX_FILE_BYTES  # inside the file cap: the depth cap must answer
    entries, elapsed = _timed(lambda: analyze_test_file(path))
    assert entries == {}
    assert elapsed < 30.0


def _count_helper_probes(monkeypatch):
    """Replace `_Scope` so every `helpers.get(name)` (one scope visited by a lookup) is recorded."""
    probes = []

    class Probe(dict):
        def get(self, key, default=None):
            probes.append(key)
            return super().get(key, default)

    real_scope = analyzer_module._Scope

    class CountingScope(real_scope):
        __slots__ = ()

        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.helpers = Probe()

    monkeypatch.setattr(analyzer_module, '_Scope', CountingScope)
    return probes


def test_helper_lookup_walks_at_most_the_hop_cap_ancestors_and_memoises_per_scope(monkeypatch):
    source = (
        'function a() { expect(1).toBe(1); }\n'
        + "describe('d', () => {" * 70
        + "it('leaf', () => { a(); a(); a(); });"
        + '});' * 70
    )
    probes = _count_helper_probes(monkeypatch)
    (info,) = analyze_test_file('t.test.js', source).values()
    assert 0 < len(probes) <= analyzer_module.MAX_HELPER_HOPS  # three calls, one memoised walk, capped
    assert info.asserts == 0  # the helper is 70 scopes up: past the hop cap it is an unknown name


def test_a_helper_within_the_hop_cap_still_counts_its_assertions():
    source = (
        'function a() { expect(1).toBe(1); }\n'
        "describe('d', () => { it('leaf', () => { a(); a(); }); });\n"
    )
    (info,) = analyze_test_file('t.test.js', source).values()
    assert info.asserts == 2 and info.smells == []


def test_names_that_are_never_defined_do_not_walk_the_scope_chain(monkeypatch):
    source = (
        "describe('d', () => {" * 100
        + "it('leaf', () => { " + ''.join(f'x{n}();' for n in range(500)) + " expect(1).toBe(2); });"
        + '});' * 100
    )
    probes = _count_helper_probes(monkeypatch)
    (info,) = analyze_test_file('t.test.js', source).values()
    assert probes == []
    assert info.asserts == 1


# ---------------------------------------------------------------- P5-4: a cap hit is always "no entry", never another entry

def _two_template_resolver():
    """`a %s` (less specific, first, 1 assertion) and `a %s b %s c` (more specific, last, 2) both match `a x b y c`."""
    source = (
        "it('a %s', () => { expect(1).toBe(1); });\n"
        "it('a %s b %s c', () => { expect(2).toBe(2); expect(3).toBe(3); });\n"
    )
    return RuntimeIdResolver(analyze_test_file('t.test.js', source))


def test_the_more_specific_last_template_wins_when_within_budget():
    entry = _two_template_resolver().lookup('a x b y c')
    assert entry is not None and entry.asserts == 2


def test_the_last_candidate_running_out_of_its_own_steps_gives_no_entry_not_the_earlier_match(monkeypatch):
    tokens_a, _, _ = tokenize_template('a %s')
    steps = ids_module._Steps(10_000)
    assert matches_tokens(tokens_a, 'a x b y c', steps)
    cost_a = 10_000 - steps.left
    monkeypatch.setattr(ids_module, 'MATCH_STEP_BUDGET', cost_a + 1)  # `a %s` fits, `a %s b %s c` does not
    assert _two_template_resolver().lookup('a x b y c') is None


def test_a_lookup_budget_drained_to_zero_by_the_last_candidate_gives_no_entry(monkeypatch):
    tokens_a, _, _ = tokenize_template('a %s')
    steps = ids_module._Steps(10_000)
    matches_tokens(tokens_a, 'a x b y c', steps)
    cost_a = 10_000 - steps.left
    # 1 per template scanned + the first template's DP cost leaves exactly 3 steps for the second candidate
    monkeypatch.setattr(ids_module, 'LOOKUP_STEP_BUDGET', 1 + cost_a + 1 + 3)
    assert _two_template_resolver().lookup('a x b y c') is None


def test_an_exhausted_template_in_the_middle_still_gives_no_entry(monkeypatch):
    source = (
        "it('a %s', () => { expect(1).toBe(1); });\n"
        "it('a %s b %s c', () => { expect(2).toBe(2); });\n"
        "it('a %s b %s c %s', () => { expect(3).toBe(3); });\n"
    )
    resolver = RuntimeIdResolver(analyze_test_file('t.test.js', source))
    monkeypatch.setattr(ids_module, 'MATCH_STEP_BUDGET', 13)
    assert resolver.lookup('a x b y c') is None


def test_a_dropped_duplicate_does_not_resolve_to_the_first_occurrence(monkeypatch):
    monkeypatch.setattr(analyzer_module, 'MAX_PATH_ELEMENTS', 1)
    source = (
        "it('dup', () => { expect(1).toBe(1); });\n"
        "it('dup', () => { expect(2).toBe(2); });\n"
    )
    entries = analyze_test_file('t.test.js', source)
    assert len(entries) == 1 and getattr(entries, 'truncated', False) is True
    resolver = RuntimeIdResolver(entries)
    assert resolver.lookup('dup') is not None
    assert resolver.lookup('dup#2') is None  # the second occurrence was dropped: not the first one's analysis


def test_a_dropped_duplicate_of_a_template_group_does_not_map_onto_the_first_occurrence(monkeypatch):
    monkeypatch.setattr(analyzer_module, 'MAX_PATH_ELEMENTS', 1)
    source = (
        "it('row %d', () => { expect(1).toBe(1); });\n"
        "it('row %d', () => { expect(2).toBe(2); });\n"
    )
    resolver = RuntimeIdResolver(analyze_test_file('t.test.js', source))
    assert resolver.lookup('row 5') is not None
    assert resolver.lookup('row 5#2') is None


def test_the_each_rows_that_repeat_a_title_still_fall_back_to_the_one_source_entry_when_nothing_was_dropped():
    entries = analyze_test_file('t.test.js', "it.each([1, 1])('row %d', () => { expect(1).toBe(1); });\n")
    assert getattr(entries, 'truncated', False) is False
    resolver = RuntimeIdResolver(entries)
    assert resolver.lookup('row 1') is not None
    assert resolver.lookup('row 1#2') is resolver.lookup('row 1')


def test_a_plain_dict_of_entries_is_never_treated_as_truncated():
    entries = dict(analyze_test_file('t.test.js', "it.each([1, 1])('row %d', () => { expect(1).toBe(1); });\n"))
    resolver = RuntimeIdResolver(entries)
    assert resolver.lookup('row 1#2') is not None
