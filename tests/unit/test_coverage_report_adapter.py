"""Task 1.2 / ADR-29-4: the language-adapter seam."""

import pytest

from via.commands.test_languages import JavaScriptAdapter, PythonAdapter, TestLanguageAdapter


def test_adapter_is_abstract():
    with pytest.raises(TypeError):
        TestLanguageAdapter()


def test_python_adapter_wraps_existing_functions():
    a = PythonAdapter()
    assert (a.language, a.name, a.label) == ('python', 'Python', 'Python (pytest)')


def test_python_adapter_ast_info_unknown_test_is_empty(tmp_path):
    assert PythonAdapter().test_ast_info('not-a-test-id', str(tmp_path), {}) == (None, [], '', set())


def test_javascript_adapter_identity_and_honest_gaps():
    a = JavaScriptAdapter()
    assert (a.language, a.name, a.label) == ('javascript', 'JavaScript', 'JavaScript (vitest)')
    assert a.test_ast_info('t.test.js::x', '.', {}) == (None, [], '', set())  # never "0 assertions"
    assert a.assertion_note == 'assertion analysis: not available for JS'
    assert a.safety_net_note['understated'] is True


@pytest.mark.parametrize('adapter, test_id, expected', [
    (PythonAdapter(), 'tests/test_a.py::TestX::test_y[1]', ('tests/test_a.py', 'TestX', 'test_y')),
    (PythonAdapter(), 'no-separator', None),
    (JavaScriptAdapter(), 'tests/js/a.test.js::suite > inner > title', ('tests/js/a.test.js', None, 'suite > inner > title')),
    (JavaScriptAdapter(), 'tests/js/a.test.js::', None),
    (JavaScriptAdapter(), 'a.test.js', None),
])
def test_parse_test_id(adapter, test_id, expected):
    assert adapter.parse_test_id(test_id) == expected


# --- Sprint 29 Task 5.2: JavaScript assertion analysis through the adapter ------------------------

import shutil

from tests.js_smell_corpus import variant_path
from via.commands.coverage_report import _resolve_shared_fixture_attribution

NOT_AVAILABLE = (None, [], '', set())


def _project(tmp_path, *bases, variant='js'):
    """Copy corpus fixtures to `<tmp>/tests/js/` and return the index root."""
    target = tmp_path / 'tests' / 'js'
    target.mkdir(parents=True)
    for base in bases:
        src = variant_path(base, variant)
        shutil.copyfile(src, target / src.name)
    return str(tmp_path)


def test_javascript_adapter_returns_real_tuples_for_analyzed_tests(tmp_path):
    root = _project(tmp_path, 'tautology', 'no_asserts')
    adapter = JavaScriptAdapter()
    cache = {}

    asserts, smells, detail, shared = adapter.test_ast_info('tests/js/tautology.test.js::tautology > literal true', root, cache)
    assert (asserts, smells, shared) == (1, ['tautology'], set())
    assert detail == 'expect(true).toBe(true)'
    assert adapter.test_ast_info('tests/js/tautology.test.js::not tautologies > different values', root, cache) == (1, [], '', set())
    assert adapter.test_ast_info('tests/js/no_asserts.test.js::no asserts > empty body', root, cache)[:2] == (0, ['no-asserts'])
    assert len(cache) == 2  # one analysis per file, reused for every test in it


def test_the_not_available_text_is_only_for_tests_with_no_entry(tmp_path):
    root = _project(tmp_path, 'good_titles')
    adapter = JavaScriptAdapter()
    cache = {}
    unknown = [
        'tests/js/good_titles.test.js::titles > not written yet',  # it.todo: no body
        'tests/js/good_titles.test.js::titles > a b',  # two templates fit equally: never guess
        'tests/js/good_titles.test.js::titles > nonexistent',
        'tests/js/missing.test.js::x',  # file does not exist
        '../escape.test.js::x',  # outside the index root
        'not-a-js-test-id',
    ]
    for test_id in unknown:
        assert adapter.test_ast_info(test_id, root, cache) == NOT_AVAILABLE, test_id
    assert adapter.test_ast_info('tests/js/good_titles.test.js::titles > adds 2 and 3', root, cache)[0] == 1


def test_a_file_with_a_syntax_error_has_no_analysis(tmp_path):
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests' / 'broken.test.ts').write_text("describe('a', () => { it('b', () => { expect(1 + 1).toBe(2; }); });", encoding='utf-8')

    assert JavaScriptAdapter().test_ast_info('tests/broken.test.ts::a > b', str(tmp_path), {}) == NOT_AVAILABLE


def test_the_returned_collections_are_not_shared_between_calls(tmp_path):
    root = _project(tmp_path, 'good_helpers_hooks')
    adapter = JavaScriptAdapter()
    cache = {}
    test_id = 'tests/js/good_helpers_hooks.test.js::beforeAll shared setup > relies on beforeAll'
    first = adapter.test_ast_info(test_id, root, cache)
    first[1].append('mutated')
    first[3].add('mutated')

    assert adapter.test_ast_info(test_id, root, cache) == (1, [], '', {'beforeAll@beforeAll shared setup'})
    assert adapter.test_ast_info('tests/js/nope.test.js::x', root, cache) == NOT_AVAILABLE


def test_beforeall_provenance_flows_through_the_shared_fixture_attribution(tmp_path):
    """README 3.7: `beforeAll` is the JS analogue of a shared fixture for `cov == 0` tests."""
    root = _project(tmp_path, 'good_helpers_hooks')
    adapter = JavaScriptAdapter()
    cache = {}
    owner = 'tests/js/good_helpers_hooks.test.js::beforeAll shared setup > relies on beforeAll'
    rider = 'tests/js/good_helpers_hooks.test.js::beforeAll shared setup > second test shares the same beforeAll'
    own_setup = 'tests/js/good_helpers_hooks.test.js::beforeEach assertions > own plus hook'
    eff = [
        {'test_id': owner, 'covered_symbol_count': 4},
        {'test_id': rider, 'covered_symbol_count': 0},
        {'test_id': own_setup, 'covered_symbol_count': 0},  # no shared hook: nothing to attribute
    ]
    ast_by_tid = {row['test_id']: adapter.test_ast_info(row['test_id'], root, cache) for row in eff}

    assert _resolve_shared_fixture_attribution(eff, ast_by_tid) == {
        rider: 'beforeAll@beforeAll shared setup → beforeAll shared setup > relies on beforeAll (4 syms)',
    }
