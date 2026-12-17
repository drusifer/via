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
