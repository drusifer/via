"""unittest support (UT-1.1): dotted contexts and JUnit classnames map to indexed file ids."""

import json

import pytest

from via.commands import coverage as cov
from via.commands import coverage_inputs as ci
from via.core.constants import EXIT_SUCCESS


def _index(*paths):
    """The suffix index `import_contexts` builds once from the store's file paths."""
    index = {}
    for path in paths:
        parts = path[:-3].split('/')
        for i in range(len(parts)):
            index.setdefault('/'.join(parts[i:]), []).append(path)
    return index


INDEX = _index('tests/python/test_household.py', 'tests/a/test_dup.py', 'tests/b/test_dup.py', 'pkg/mod.py')


def test_unique_module_maps_to_file_id():
    assert ci.dotted_to_test_id('test_household.LedgerTests', 'test_x', INDEX) == \
        'tests/python/test_household.py::LedgerTests::test_x'


def test_module_level_function_and_package_prefix_map():
    assert ci.dotted_to_test_id('test_household', 'test_f', INDEX) == 'tests/python/test_household.py::test_f'
    assert ci.dotted_to_test_id('python.test_household.C', 't', INDEX) == 'tests/python/test_household.py::C::t'


@pytest.mark.parametrize('container', ['test_dup.C', 'nothing.C', 'a/b.C', '..', 'x\x00y.C', 'tests.py/test_household.C', '', 'a.' * 40 + 'b'])
def test_ambiguous_unmatched_and_hostile_names_are_not_guessed(container):
    unmatched = set()
    got = ci.dotted_to_test_id(container, 't', INDEX, unmatched)
    assert got == (f'{container}.t' if container else 't')
    assert unmatched == ({container} if container else set())


def test_empty_index_records_nothing():
    unmatched = set()
    assert ci.dotted_to_test_id('a.B', 't', {}, unmatched) == 'a.B.t'
    assert not unmatched


def test_unmatched_note_names_the_names_safely():
    text = ci.unmatched_names({'ev\x1bil.C', 'b.C'}).render()
    assert '\x1b' not in text and 'b.C' in text and 'Note:' in text and 'Why:' in text


def _junit(tmp_path, classname, name='test_x'):
    (tmp_path / 'j.xml').write_text(f'<testsuite><testcase classname="{classname}" name="{name}" time="0.1"/></testsuite>')
    return tmp_path / 'j.xml'


def test_junit_unittest_classname_maps_and_unmatched_is_collected(tmp_path):
    unmatched = set()
    runs = ci.parse_junit(_junit(tmp_path, 'test_household.LedgerTests'), INDEX, unmatched)
    assert list(runs) == ['tests/python/test_household.py::LedgerTests::test_x'] and not unmatched
    runs = ci.parse_junit(_junit(tmp_path, 'test_dup.C'), INDEX, unmatched)
    assert list(runs) == ['test_dup.C.test_x'] and unmatched == {'test_dup.C'}


def test_junit_parametrized_name_with_dots_stays_one_name(tmp_path):
    runs = ci.parse_junit(_junit(tmp_path, 'pkg.mod', 'test_p[1.5]'), INDEX)
    assert list(runs) == ['pkg/mod.py::test_p[1.5]']


def test_import_maps_dotted_contexts_and_reports_one_note(tmp_path, capsys, monkeypatch):
    (tmp_path / '.via').mkdir()
    (tmp_path / 'tests' / 'python').mkdir(parents=True)
    (tmp_path / 'tests' / 'python' / 'test_household.py').write_text('def test_f():\n    pass\n')
    (tmp_path / 'm.py').write_text('def f():\n    return 1\n')
    with cov.DatabaseStore(str(tmp_path / '.via' / 'index.db'), str(tmp_path)) as store:
        store.initialize_schema()
        store.insert_file(str(tmp_path / 'tests' / 'python' / 'test_household.py'), 'python')
    contexts = {'1': ['test_household.T.test_a|run', 'ghost.T.test_b|run', 'tests/x.py::test_c|run',
                      'python.test_household.T.test_a|run']}
    (tmp_path / 'coverage.json').write_text(json.dumps({'files': {'m.py': {'contexts': contexts}}}))
    seen = {}
    monkeypatch.setattr(cov, 'link_covered_symbols', lambda store, registry, by_test, *a, **k: seen.update(by_test) or 0)
    assert cov.import_contexts(str(tmp_path), str(tmp_path / 'coverage.json')) == EXIT_SUCCESS
    out = capsys.readouterr().out
    assert out.count('Note: 1 test name') == 1 and 'ghost.T' in out
    # the second name would map onto an id already taken: it keeps its own, nothing is overwritten
    assert set(seen) == {'tests/python/test_household.py::T::test_a', 'ghost.T.test_b', 'tests/x.py::test_c',
                         'python.test_household.T.test_a'}


def test_missing_junit_note_names_the_unittest_reporter():
    assert 'unittest-xml-reporting' in ci.missing_results().render()


# --- UT-1.2: the shared run (setUpClass / setUpModule) is one `[shared run]` row -------------------

GROUPS = {'tests/test_led.py::LedgerTests', 'tests/test_mod.py'}


@pytest.mark.parametrize('context, expected', [
    ('tests/test_led.py::LedgerTests::test_a|setup', 'tests/test_led.py::LedgerTests::[shared run]'),
    ('tests/test_led.py::LedgerTests::test_a|run', 'tests/test_led.py::LedgerTests::test_a'),
    ('tests/test_led.py::LedgerTests::test_a|teardown', 'tests/test_led.py::LedgerTests::test_a'),
    ('tests/test_led.py::Other::test_a|setup', 'tests/test_led.py::Other::test_a'),
    ('tests/test_mod.py::Any::test_a|setup', 'tests/test_mod.py::[shared run]'),
    ('tests/test_mod.py::test_f|setup', 'tests/test_mod.py::[shared run]'),
    ('tests/other.py::test_f|setup', 'tests/other.py::test_f'),
    ('test_household.T.test_a', 'test_household.T.test_a'),
])
def test_setup_lines_of_a_grouped_class_go_to_the_group_row(context, expected):
    assert ci.context_test_id(context, GROUPS) == expected


LED = (
    "import unittest\n\nclass LedgerTests(unittest.TestCase):\n    @classmethod\n    def setUpClass(cls):\n"
    "        cls.records = [1]\n\n    def test_a(self):\n        self.assertEqual(self.records, [1])\n\n"
    "    def test_b(self):\n        self.assertTrue(self.records)\n"
)


def _shared_project(tmp_path, setup_context=True):
    import coverage

    from tests.via_runner import run_via
    root = tmp_path.resolve()
    (root / 'app.py').write_text('def alpha():\n    return 1\n')
    (root / 'tests').mkdir()
    (root / 'tests' / 'test_led.py').write_text(LED)
    assert run_via(root, 'index', '.').returncode == 0
    pre = 'tests/test_led.py::LedgerTests::'
    data = root / '.coverage'
    cd = coverage.CoverageData(basename=str(data))
    cd.set_context(pre + 'test_a|setup' if setup_context else '')
    cd.add_arcs({str(root / 'app.py'): {(1, 2)}})
    cd.set_context(pre + 'test_b|run')
    cd.add_arcs({str(root / 'app.py'): {(2, -1)}})
    cd.write()
    (root / 'junit.xml').write_text(
        '<testsuite><testcase classname="tests.test_led.LedgerTests" name="test_a" time="0.1"/>'
        '<testcase classname="tests.test_led.LedgerTests" name="test_b" time="0.1"/></testsuite>')
    return root, data


def test_pytest_run_gets_one_group_row_and_members_never_hold_its_lines(tmp_path, capsys):
    from via.commands.coverage_unified import build_unified_quality_data
    from via.db.store import DatabaseStore
    root, data = _shared_project(tmp_path)
    assert cov.import_contexts(str(root), str(data), junit_path=str(root / 'junit.xml')) == EXIT_SUCCESS
    assert 'no measurable run' not in capsys.readouterr().out
    with DatabaseStore(str(root / '.via' / 'index.db'), str(root)) as store:
        payload = build_unified_quality_data(store, str(data), update_history=False)
    rows = {t['test_id'].split('::', 2)[-1]: t for t in payload['tests']}
    group, a, b = rows['[shared run]'], rows['test_a'], rows['test_b']
    assert (group['cov'], group['dur'], a['cov']) == (1, 0, 0)
    assert 'LedgerTests::[shared run]' in a['shared_fixture'] and a['shared_fixture'].startswith('shared run')
    assert b['cov'] == 1 and not b['shared_fixture']  # b keeps only what it ran itself
    assert sum(f['tests'] for f in payload['files']) == 2  # the group row is not a test in any rollup
    with DatabaseStore(str(root / '.via' / 'index.db'), str(root)) as store:
        projected = build_unified_quality_data(store, str(data), update_history=False, legacy_metrics=False)
    assert projected['kpis']['total_tests'] == 2  # nor in the total of tests


def test_a_group_row_never_overwrites_an_existing_run_with_its_id():
    gid = 'tests/test_led.py::LedgerTests::[shared run]'
    runs = {gid: {'status': 'fail', 'duration_seconds': 9.0, 'last_run_at': 't'}}
    cov._add_shared_run_rows({gid: {}}, runs, {'tests/test_led.py::LedgerTests'})
    assert runs[gid] == {'status': 'fail', 'duration_seconds': 9.0, 'last_run_at': 't'}


def test_note_lists_only_classes_present_in_the_import(tmp_path, capsys):
    root, data = _shared_project(tmp_path, setup_context=False)
    (root / 'tests' / 'test_other.py').write_text(LED.replace('LedgerTests', 'AbsentTests'))
    from tests.via_runner import run_via
    assert run_via(root, 'index', '.').returncode == 0
    (root / 'junit.xml').write_text(  # the report lists a class the coverage file never mentions
        '<testsuite><testcase classname="tests.test_led.LedgerTests" name="test_b" time="0.1"/>'
        '<testcase classname="tests.test_other.AbsentTests" name="test_a" time="0.1"/></testsuite>')
    assert cov.import_contexts(str(root), str(data), junit_path=str(root / 'junit.xml')) == EXIT_SUCCESS
    out = capsys.readouterr().out
    assert 'no measurable run for LedgerTests' in out and 'AbsentTests' not in out


def test_native_unittest_has_no_group_row_and_says_so_with_why_and_fix(tmp_path, capsys):
    root, data = _shared_project(tmp_path, setup_context=False)
    assert cov.import_contexts(str(root), str(data), junit_path=str(root / 'junit.xml')) == EXIT_SUCCESS
    out = capsys.readouterr().out
    assert 'Note: no measurable run for LedgerTests' in out
    assert 'empty coverage context' in out and 'Fix: run the same tests under pytest with --cov-context=test' in out
