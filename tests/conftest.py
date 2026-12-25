import pytest

from tests.coverage_projects import copy_project
from via.services import indexing


@pytest.fixture(autouse=True)
def _index_back_to_back(monkeypatch):
    """Tests index again within seconds; only the already-fresh tests use the real window."""
    monkeypatch.setattr(indexing, "INDEX_FRESH_SECONDS", 0.0)


@pytest.fixture
def coverage_project(tmp_path):
    """Factory: ``coverage_project("js_only", link_node_modules=True)`` -> path of a fresh copy."""
    def make(name, link_node_modules=False):
        return copy_project(name, tmp_path, link_node_modules=link_node_modules)
    return make
