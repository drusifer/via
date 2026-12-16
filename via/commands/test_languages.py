"""Language adapter seam for the test-quality report (Sprint 29, ADR-29-4).

TLDR:
    `TestLanguageAdapter` is the per-language interface the report talks to.
    `PythonAdapter` wraps the existing pytest-only functions verbatim (no
    behaviour change); `JavaScriptAdapter` is a stub that raises
    NotImplementedError until Phases 3/4 supply the vitest implementation.
    Wrapped functions are imported lazily to avoid a circular import with
    `coverage_report`.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Set, Tuple

__test__ = False  # not a pytest collection target despite the Test* names


class TestLanguageAdapter(ABC):
    """Per-language operations the unified test-quality report needs."""

    __test__ = False

    language: str
    label: str
    default_slow_threshold: float

    @abstractmethod
    def parse_test_id(self, test_id: str) -> Optional[Tuple[str, Optional[str], str]]:
        """Split a test id into (file, class-or-None, test name), or None if foreign."""

    @abstractmethod
    def test_ast_info(
        self, test_id: str, index_root: str, cache: Dict[str, Any]
    ) -> Tuple[Optional[int], List[str], str, Set[str]]:
        """Return (assert count|None, smells, smell detail, shared fixtures)."""

    @abstractmethod
    def overlap_sets(self, data_ref: str) -> Dict[str, Set[Any]]:
        """Return test_id -> coverage set used for overlap detection."""

    @abstractmethod
    def module_coverage(self, data_ref: str, index_root: str) -> Dict[str, Any]:
        """Return the language's module-level coverage summary."""

    @abstractmethod
    def test_efficiency(self, store) -> List[Dict[str, Any]]:
        """Return per-test efficiency rows (duration, covered symbols, mocks...)."""


class PythonAdapter(TestLanguageAdapter):
    """pytest / coverage.py implementation; thin wrappers over the existing functions."""

    language = 'python'
    label = 'Python (pytest)'
    default_slow_threshold = 0.5

    def parse_test_id(self, test_id):
        from via.web.api.coverage import _parse_test_nodeid
        return _parse_test_nodeid(test_id)

    def test_ast_info(self, test_id, index_root, cache):
        from via.commands.coverage_report import _lookup_test_ast_info
        return _lookup_test_ast_info(test_id, index_root, cache)

    def overlap_sets(self, data_ref):
        from via.commands.coverage_report import _load_branch_arc_sets
        return _load_branch_arc_sets(data_ref)

    def module_coverage(self, data_ref, index_root):
        from via.commands.coverage_report import _compute_module_coverage
        return _compute_module_coverage(data_ref, index_root)

    def test_efficiency(self, store):
        from via.web.api.coverage import get_test_efficiency
        return get_test_efficiency(store)


class JavaScriptAdapter(TestLanguageAdapter):
    """vitest implementation; stubbed until Phases 3 and 4."""

    language = 'javascript'
    label = 'JavaScript (vitest)'
    default_slow_threshold = 0.1

    def _pending(self):
        raise NotImplementedError("JavaScript test analysis is not implemented yet (Sprint 29 Phases 3/4)")

    def parse_test_id(self, test_id):
        self._pending()

    def test_ast_info(self, test_id, index_root, cache):
        self._pending()

    def overlap_sets(self, data_ref):
        self._pending()

    def module_coverage(self, data_ref, index_root):
        self._pending()

    def test_efficiency(self, store):
        self._pending()
