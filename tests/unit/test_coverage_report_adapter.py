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


@pytest.mark.parametrize('call', [
    lambda a: a.test_ast_info('x', '.', {}),
    lambda a: a.overlap_sets('x'),
    lambda a: a.module_coverage('x', '.'),
    lambda a: a.test_efficiency(None),
])
def test_javascript_adapter_is_a_stub(call):
    a = JavaScriptAdapter()
    assert (a.language, a.name) == ('javascript', 'JavaScript')
    with pytest.raises(NotImplementedError):
        call(a)
