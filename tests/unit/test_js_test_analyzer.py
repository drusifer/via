"""Sprint 29 Task 5.2: the JS/TS assertion-smell analyzer, judged against the 5.1 oracle corpus.

`tests/fixtures/js_smells/manifest.json` is the oracle (one row per test); these tests never
re-derive expectations. See tests/fixtures/js_smells/README.md for the rules.
"""

import ast
import sys
import time
import unicodedata
from pathlib import Path

import pytest
from tree_sitter import Language

import via.parsers.js_test_analyzer as analyzer_module
from tests.js_smell_corpus import (
    DEEP_KINDS,
    build_deep,
    expected_deep,
    iter_cases,
    load_manifest,
    sweep_copy,
    variant_path,
)
from via.parsers.javascript_parser import JavaScriptParser
from via.parsers.js_test_analyzer import (
    QUERIED_NODE_TYPES,
    RuntimeIdResolver,
    TestAstInfo,
    analyze_test_file,
    resolve_runtime_id,
)
from via.parsers.js_test_ids import MAX_RUNTIME_ID, matches_tokens, tokenize_template

MANIFEST = load_manifest()
CASES = list(iter_cases())
CASE_IDS = [f'{b}-{v}' for b, v, _, _ in CASES]
BASES = list(MANIFEST['files'])


def _row_id(key) -> str:
    """Manifest id of an analyzer key: `suite > ... > title`, `#n` from the second repeat on."""
    suite_path, title, occurrence = key
    text = ' > '.join((*suite_path, title))
    return text if occurrence == 1 else f'{text}#{occurrence}'


def _actual(entries) -> dict:
    return {_row_id(k): (v.asserts, v.smells, v.shared_helpers) for k, v in entries.items()}


def _expected(rows) -> dict:
    return {row_id: (count, list(smells), set(shared)) for row_id, count, smells, shared in rows}


def _write(tmp_path: Path, name: str, source: str) -> Path:
    path = tmp_path / name
    path.write_text(source, encoding='utf-8')
    return path


def _only(source: str, name: str = 'one.test.js') -> TestAstInfo:
    entries = analyze_test_file(name, source)
    assert len(entries) == 1, entries
    return next(iter(entries.values()))


# ---------------------------------------------------------------- oracle rows, every variant

@pytest.mark.parametrize('base,variant,path,rows', CASES, ids=CASE_IDS)
def test_committed_fixture_matches_the_oracle(base, variant, path, rows):
    assert _actual(analyze_test_file(path)) == _expected(rows)


@pytest.mark.parametrize('ext', ['ts', 'tsx'])
@pytest.mark.parametrize('base', BASES)
def test_plain_js_fixture_copied_to_another_grammar_matches_the_oracle(base, ext, tmp_path):
    copy = sweep_copy(base, tmp_path, ext)
    assert _actual(analyze_test_file(copy)) == _expected(MANIFEST['files'][base]['rows'])


@pytest.mark.parametrize('base', BASES)
def test_source_argument_is_equivalent_to_reading_the_file(base):
    path = variant_path(base, 'js')
    assert analyze_test_file(path) == analyze_test_file(path, path.read_bytes())
    assert analyze_test_file(path) == analyze_test_file(path, path.read_text(encoding='utf-8'))


def test_smell_codes_are_a_subset_of_the_closed_allow_list():
    allowed = set(MANIFEST['smell_codes']['python_parity']) | set(MANIFEST['smell_codes']['js_only_new'])
    seen = set()
    for _, _, path, _ in CASES:
        for info in analyze_test_file(path).values():
            seen.update(info.smells)
    assert seen == allowed


# ---------------------------------------------------------------- grammar parity (ADR-29-9)

def _grammar_languages():
    parser = JavaScriptParser()
    return {
        'js': parser._get_parser('javascript')[1],
        'ts': parser._get_parser('typescript')[1],
        'tsx': parser._get_parser('tsx')[1],
    }


@pytest.mark.parametrize('grammar', ['js', 'ts', 'tsx'])
def test_every_queried_node_type_exists_in_every_grammar(grammar):
    language: Language = _grammar_languages()[grammar]
    missing = [t for t in sorted(QUERIED_NODE_TYPES) if not language.id_for_node_kind(t, True)]
    assert missing == []


def test_queried_node_types_cover_every_literal_type_name_in_the_module():
    """A node type string used by the analyzer but missing from QUERIED_NODE_TYPES would dodge the parity test."""
    tree = ast.parse(Path(analyzer_module.__file__).read_text(encoding='utf-8'))
    grammar_names = set(QUERIED_NODE_TYPES)
    used = set()
    for node in ast.walk(tree):
        # `x.type == 'foo'` / `x.type in {...}` comparisons name node types directly.
        if isinstance(node, ast.Compare) and isinstance(node.left, ast.Attribute) and node.left.attr == 'type':
            for comp in node.comparators:
                for const in ast.walk(comp):
                    if isinstance(const, ast.Constant) and isinstance(const.value, str):
                        used.add(const.value)
    assert used <= grammar_names, sorted(used - grammar_names)


def test_grammar_routing_is_by_extension_only(tmp_path):
    tsx_content = 'describe("a", () => { it("b", () => { const el = <b>x</b>; expect(el).toBeDefined(); }); });\n'
    ts_file = _write(tmp_path, 'jsx_in.test.ts', tsx_content)
    tsx_file = _write(tmp_path, 'jsx_in.test.tsx', tsx_content)
    parser = JavaScriptParser()
    assert parser.get_tree_sitter_parser(str(ts_file)) is parser.get_tree_sitter_parser('x.mts')
    assert parser.get_tree_sitter_parser(str(tsx_file)) is not parser.get_tree_sitter_parser(str(ts_file))
    assert analyze_test_file(ts_file) == {}  # TSX content under the .ts grammar: parse errors, no entries
    assert len(analyze_test_file(tsx_file)) == 1


# ---------------------------------------------------------------- runtime id resolution (README 3.6)

def _lookup_cases():
    return list(MANIFEST['lookups']['resolve'].items())


@pytest.mark.parametrize('runtime_id,target', _lookup_cases(), ids=[c[0] for c in _lookup_cases()])
def test_runtime_id_lookup_table(runtime_id, target):
    entries = analyze_test_file(variant_path(MANIFEST['lookups']['file'], 'js'))
    expected = None if target in (None, 'ambiguous') else entries[_key_for(entries, target)]

    assert resolve_runtime_id(entries, runtime_id) is expected


def _key_for(entries, row_id):
    return next(k for k in entries if _row_id(k) == row_id)


def test_resolver_object_and_function_agree():
    entries = analyze_test_file(variant_path('good_titles', 'js'))
    resolver = RuntimeIdResolver(entries)
    runtime_ids = list(MANIFEST['lookups']['resolve'])

    assert runtime_ids  # the corpus has lookup rows to compare
    assert [id(resolver.lookup(i)) for i in runtime_ids] == [id(resolve_runtime_id(entries, i)) for i in runtime_ids]


def test_exact_title_beats_a_template_that_also_matches():
    source = (
        "describe('s', () => {\n"
        "  it.each(['x'])('%s', v => { expect(v).toBe('x'); });\n"
        "  it('plain', () => { expect(1).toBe(1); expect(2).toBe(2); });\n"
        '});\n'
    )
    entries = analyze_test_file('t.test.js', source)
    assert resolve_runtime_id(entries, 's > plain').asserts == 2


def test_hash_n_suffix_beyond_the_source_repeats_falls_back_to_the_only_entry():
    """`it.each` rows that expand to the same title repeat at runtime (`#2`); the source has one entry."""
    entries = analyze_test_file('t.test.js', "it.each([1, 1])('n %d', n => { expect(n).toBe(1); });\n")
    assert resolve_runtime_id(entries, 'n 1#2') is resolve_runtime_id(entries, 'n 1')
    assert resolve_runtime_id(entries, 'n 1') is not None


def test_title_containing_the_path_separator_resolves():
    entries = analyze_test_file('t.test.js', "describe('a', () => { it('x > y', () => { expect(1).toBe(1); }); });\n")
    assert resolve_runtime_id(entries, 'a > x > y') is not None


# ---------------------------------------------------------------- extras

def test_empty_file_has_no_entries():
    assert analyze_test_file(variant_path('good_titles', 'js').parent.parent / 'extras' / 'empty.test.js') == {}


def test_syntax_error_file_has_no_entries_and_does_not_raise():
    broken = variant_path('good_titles', 'js').parent.parent / 'extras' / 'broken_syntax.test.ts'
    assert analyze_test_file(broken) == {}


def test_missing_file_raises_oserror_for_the_caller_to_handle(tmp_path):
    with pytest.raises(OSError):
        analyze_test_file(tmp_path / 'nope.test.js')


def test_hostile_detail_is_passed_through_safe_display_and_titles_stay_raw():
    path = variant_path('good_titles', 'js').parent.parent / 'extras' / 'hostile_detail.test.js'
    rows = MANIFEST['extras']['hostile_detail.test.js']['rows_in_order']
    entries = analyze_test_file(path)
    assert [(v.asserts, v.smells) for v in entries.values()] == [(r[0], r[1]) for r in rows]
    for info in entries.values():
        assert info.detail and len(info.detail) <= 80
        assert all(unicodedata.category(c) not in ('Cc', 'Cf', 'Zl', 'Zp') for c in info.detail)
    keys = list(entries)
    assert keys[0][0] == ('hostile <img src=x onerror=alert(1)> ${x}',)
    assert '‮' in keys[0][1] and '</script>' in keys[0][1]


def test_detail_is_at_most_80_characters_for_every_smelly_corpus_row():
    infos = [info for _, _, path, _ in CASES for info in analyze_test_file(path).values()]

    assert infos  # the corpus has rows to check
    assert max(len(info.detail) for info in infos) <= 80
    assert [info.detail == '' for info in infos] == [not info.smells for info in infos]


# ---------------------------------------------------------------- C26: deep nesting, no recursion

@pytest.mark.parametrize('kind', DEEP_KINDS)
def test_ten_thousand_deep_input_completes_without_recursion(kind, tmp_path):
    depth = MANIFEST['deep']['depth']
    path = _write(tmp_path, f'{kind}.test.ts', build_deep(kind, depth))
    want = expected_deep()[kind]
    old = sys.getrecursionlimit()
    sys.setrecursionlimit(300)
    try:
        entries = analyze_test_file(path)
    finally:
        sys.setrecursionlimit(old)
    assert len(entries) == want.get('entries', 1)
    if not entries:
        return  # past the hard suite-depth cap (SEC-P5-5): "no entry", not an exception
    (key, info), = entries.items()
    assert (info.asserts, info.smells) == (want['asserts'], want['smells'])


def test_no_function_in_the_analyzer_modules_is_recursive():
    """C26 source review: no function calls itself or a peer in a cycle (module-level call graph)."""
    for module_path in (
        Path(analyzer_module.__file__),
        Path(analyzer_module.__file__).with_name('js_test_ids.py'),
    ):
        tree = ast.parse(module_path.read_text(encoding='utf-8'))
        funcs = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                funcs.setdefault(node.name, []).append(node)
        graph = {name: set() for name in funcs}
        for name, defs in funcs.items():
            for fn in defs:
                for call in ast.walk(fn):
                    if isinstance(call, ast.Call):
                        callee = call.func.attr if isinstance(call.func, ast.Attribute) else getattr(call.func, 'id', None)
                        if callee in funcs:
                            graph[name].add(callee)
        assert not _cycles(graph), f'{module_path.name}: recursive call cycle {_cycles(graph)}'


def _cycles(graph):
    """Names that can reach themselves (iterative DFS)."""
    found = []
    for start in graph:
        stack = list(graph[start])
        seen = set()
        while stack:
            name = stack.pop()
            if name == start:
                found.append(start)
                break
            if name in seen:
                continue
            seen.add(name)
            stack.extend(graph.get(name, ()))
    return found


def test_analyzer_never_scans_source_with_regular_expressions():
    """README rule: tree-sitter nodes only. The analyzer module does not even import `re`."""
    tree = ast.parse(Path(analyzer_module.__file__).read_text(encoding='utf-8'))
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert 're' not in imported and 'regex' not in imported


# ---------------------------------------------------------------- targeted behaviours beyond the corpus

def test_assigned_expect_without_a_matcher_is_not_a_no_matcher_smell():
    info = _only("it('x', () => { const e = expect(1 + 1); e.toBe(2); });")
    assert 'no-matcher' not in info.smells


def test_bare_expect_as_an_expression_bodied_callback_is_no_matcher():
    info = _only("it('x', () => expect(1 + 1));")
    assert info.smells == ['no-matcher'] and info.asserts == 0


def test_no_asserts_is_suppressed_when_no_matcher_fires():
    info = _only("it('x', () => { expect(1); });")
    assert info.smells == ['no-matcher']


def test_unresolved_prefix_helpers_count_but_other_names_do_not():
    source = (
        "it('x', () => { assertShape(1); verifyOk(2); check(3); expect_x(4); expectation(5); checked(6); });"
    )
    info = _only(source)
    assert info.asserts == 4  # assertShape, verifyOk, check, expect_x ; `expectation`/`checked` are not helpers


def test_describe_scoped_helper_applies_inside_but_not_outside():
    source = (
        "describe('a', () => {\n"
        "  const must = () => { expect(1).toBe(1); };\n"
        "  it('in', () => { must(); });\n"
        '});\n'
        "describe('b', () => { it('out', () => { must(); }); });\n"
    )
    entries = analyze_test_file('t.test.js', source)
    by_title = {k[1]: v for k, v in entries.items()}
    assert by_title['in'].asserts == 1
    assert by_title['out'].asserts == 0 and by_title['out'].smells == ['no-asserts']


def test_conditional_assertion_next_to_unconditional_one_is_clean():
    info = _only("it('x', () => { if (a) { expect(1 + 1).toBe(2); } expect(2 + 2).toBe(4); });")
    assert info.smells == []


def test_beforeeach_is_never_shared_but_beforeall_and_afterall_are():
    source = (
        "describe('d', () => {\n"
        '  beforeEach(() => {});\n'
        '  beforeAll(() => {});\n'
        '  beforeAll(() => {});\n'
        '  afterAll(() => {});\n'
        "  describe('n', () => { it('t', () => { expect(1).toBe(1); }); });\n"
        '});\n'
        "beforeAll(() => {});\n"
    )
    info = _only(source)
    assert info.shared_helpers == {'beforeAll@d', 'beforeAll@d#2', 'afterAll@d', 'beforeAll@(file)'}


def test_template_literal_with_substitution_title_is_skipped():
    assert analyze_test_file('t.test.js', 'it(`a ${b}`, () => { expect(1).toBe(1); });') == {}


def test_non_literal_title_and_missing_callback_produce_no_entry():
    source = "it(name, () => { expect(1).toBe(1); });\nit('todo');\nit('ref', someFn);\n"
    assert analyze_test_file('t.test.js', source) == {}


def test_assertions_in_a_nested_test_helper_chain_are_counted_once():
    info = _only("it('x', () => { function inner() { expect(1 + 1).toBe(2); } inner(); });")
    assert info.asserts == 1 and info.smells == []


def test_expect_inside_expect_arguments_is_still_counted():
    info = _only("it('x', () => { expect(() => { expect(1 + 1).toBe(2); }).not.toThrow(); });")
    assert info.asserts == 2 and info.smells == []


def test_negated_tautology_and_resolves_are_not_flagged():
    source = "it('x', () => { expect(true).not.toBe(true); expect(1).resolves.toBe(1); });"
    assert _only(source).smells == []


def test_loop_over_a_non_empty_literal_stays_unconditional():
    info = _only("it('x', () => { for (const n of [1, 2]) { expect(n).toBeTruthy(); } });")
    assert info.smells == []


def test_analyzer_preserves_oracle_results_across_different_sources_at_the_same_path():
    source = variant_path('conditional_only', 'js').read_text(encoding='utf-8')
    other_source = variant_path('good_assertions', 'js').read_text(encoding='utf-8')
    expected = _expected(MANIFEST['files']['conditional_only']['rows'])
    other_expected = _expected(MANIFEST['files']['good_assertions']['rows'])
    assert expected, 'the primary source needs a non-empty independent oracle'
    assert other_expected, 'the intervening source needs a non-empty independent oracle'
    assert other_expected != expected, 'the intervening source must exercise different results'

    first = analyze_test_file('a.test.js', source)
    assert _actual(first) == expected

    other = analyze_test_file('a.test.js', other_source)
    assert _actual(other) == other_expected
    assert _actual(first) == expected, 'analyzing another source must not mutate earlier results'

    repeated = analyze_test_file('a.test.js', source)
    assert _actual(repeated) == expected


# ---------------------------------------------------------------- template tokens (js_test_ids)


@pytest.mark.parametrize('template,text,expected', [
    ('adds %d and %i', 'adds 1 and 22', True),
    ('adds %d and %i', 'adds one and 2', False),
    ('value %f', 'value -1.5e3', True),
    ('100%% sure', '100% sure', True),
    ('100%% sure', '100%% sure', False),
    ('user $name', 'user bob', True),
    ('user $a.b.c!', 'user x!', True),
    ('row $#', 'row 3', True),
    ('cost $5', 'cost $5', True),  # `$5` is not an identifier placeholder: literal text
    ('plain', 'plain', True),
    ('plain', 'plainer', False),
    ('%s-%s', '-', True),
])
def test_template_tokens_match_expansions(template, text, expected):
    tokens, _, _ = tokenize_template(template)
    assert matches_tokens(tokens, text) is expected


def test_a_percent_s_over_a_number_table_only_matches_numbers():
    tokens, _, _ = tokenize_template('%s', numeric_s=True)
    assert matches_tokens(tokens, '3') and matches_tokens(tokens, '-1.5')
    assert not matches_tokens(tokens, 'nonexistent')


def test_many_placeholders_against_a_long_unmatched_id_stay_fast():
    """Titles and runtime ids are untrusted: matching is a dynamic program, never backtracking."""
    title = '%s' * 12 + 'END'
    entries = analyze_test_file('t.test.js', f"it.each(['x'])('{title}', v => {{ expect(v).toBe('x'); }});")
    started = time.perf_counter()
    assert resolve_runtime_id(entries, 'a' * (MAX_RUNTIME_ID - 10)) is None
    assert resolve_runtime_id(entries, 'a' * (MAX_RUNTIME_ID + 1)) is None
    assert time.perf_counter() - started < 5
