import pytest

from tests.coverage_projects import copy_project


@pytest.fixture
def coverage_project(tmp_path):
    """Factory: ``coverage_project("js_only", link_node_modules=True)`` -> path of a fresh copy."""
    def make(name, link_node_modules=False):
        return copy_project(name, tmp_path, link_node_modules=link_node_modules)
    return make


@pytest.fixture(autouse=True)
def _guard_pytest_plugin_state():
    """A test must never clear or replace the plugin's run history: `via coverage run` records this very session."""
    from via import pytest_plugin

    before_object, before_size = pytest_plugin._TEST_RUNS, len(pytest_plugin._TEST_RUNS)
    yield
    assert pytest_plugin._TEST_RUNS is before_object, "a test replaced via.pytest_plugin._TEST_RUNS (use monkeypatch)"
    assert len(pytest_plugin._TEST_RUNS) >= before_size, "a test cleared via.pytest_plugin._TEST_RUNS (use monkeypatch)"
