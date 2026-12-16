"""Task 1.2 / ADR-29-4: the language-adapter seam."""

import pytest

from via.commands.test_languages import JavaScriptAdapter, PythonAdapter, TestLanguageAdapter


def test_adapter_is_abstract():
    with pytest.raises(TypeError):
        TestLanguageAdapter()


def test_python_adapter_wraps_existing_functions():
    a = PythonAdapter()
    assert (a.language, a.default_slow_threshold) == ('python', 0.5)
    assert a.parse_test_id('tests/t.py::TestX::test_y') == ('tests/t.py', 'TestX', 'test_y')
    assert a.parse_test_id('tests/t.py::test_y') == ('tests/t.py', None, 'test_y')


def test_python_adapter_ast_info_unknown_test_is_empty(tmp_path):
    assert PythonAdapter().test_ast_info('not-a-test-id', str(tmp_path), {}) == (None, [], '', set())


@pytest.mark.parametrize('call', [
    lambda a: a.parse_test_id('x'),
    lambda a: a.test_ast_info('x', '.', {}),
    lambda a: a.overlap_sets('x'),
    lambda a: a.module_coverage('x', '.'),
    lambda a: a.test_efficiency(None),
])
def test_javascript_adapter_is_a_stub(call):
    a = JavaScriptAdapter()
    assert (a.language, a.default_slow_threshold) == ('javascript', 0.1)
    with pytest.raises(NotImplementedError):
        call(a)
