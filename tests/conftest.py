import pytest

from tests.coverage_projects import copy_project


@pytest.fixture
def coverage_project(tmp_path):
    """Factory: ``coverage_project("js_only", link_node_modules=True)`` -> path of a fresh copy."""
    def make(name, link_node_modules=False):
        return copy_project(name, tmp_path, link_node_modules=link_node_modules)
    return make
