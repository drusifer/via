"""Language adapter seam for the test-quality report (Sprint 29, ADR-29-4).

TLDR:
    `TestLanguageAdapter` is the per-language interface the report talks to.
    `PythonAdapter` wraps the existing pytest-only functions verbatim (no
    behaviour change); `JavaScriptAdapter` answers from the index (symbol-id
    sets, symbol coverage) because V8 gives no executable-line denominator and
    assertion analysis for JS arrives in Phase 5. Wrapped functions are
    imported lazily to avoid a circular import with `coverage_report`.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Set, Tuple, Type

from .js_body_ranges import SAFETY_NET_NOTE

__test__ = False  # not a pytest collection target despite the Test* names


class TestLanguageAdapter(ABC):
    """Per-language operations the unified test-quality report needs."""

    __test__ = False

    language: str  # 'python' | 'javascript'
    name: str  # short display name used in messages, e.g. 'JavaScript'
    label: str  # report label, e.g. 'JavaScript (vitest)'
    # What the language's symbol coverage cannot see; the report shows it next to that language's numbers.
    safety_net_note: Optional[Dict[str, Any]] = None
    # Shown instead of an assertion count when the language has no assertion analysis (never "0 assertions").
    assertion_note: Optional[str] = None

    @abstractmethod
    def parse_test_id(self, test_id: str) -> Optional[Tuple[str, Optional[str], str]]:
        """Return (relative test file, class|None, test name) or None for an id of another shape."""

    @abstractmethod
    def test_ast_info(
        self, test_id: str, index_root: str, cache: Dict[str, Any]
    ) -> Tuple[Optional[int], List[str], str, Set[str]]:
        """Return (assert count|None, smells, smell detail, shared fixtures)."""

    @abstractmethod
    def overlap_sets(self, data_ref: Any) -> Dict[str, Set[Any]]:
        """Return test_id -> coverage set used for overlap detection.

        *data_ref* is the language's coverage source: a branch data file for
        Python, the open `DatabaseStore` for JavaScript. Sets never mix languages.
        """

    @abstractmethod
    def module_coverage(self, data_ref: Any, index_root: str) -> Dict[str, Any]:
        """Return the language's module-level coverage summary (same *data_ref* rule as `overlap_sets`)."""

    @abstractmethod
    def test_efficiency(self, store) -> List[Dict[str, Any]]:
        """Return per-test efficiency rows (duration, covered symbols, mocks...)."""


class PythonAdapter(TestLanguageAdapter):
    """pytest / coverage.py implementation; thin wrappers over the existing functions."""

    language = 'python'
    name = 'Python'
    label = 'Python (pytest)'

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
        return get_test_efficiency(store, self.language)


class JavaScriptAdapter(TestLanguageAdapter):
    """vitest implementation, answered from the index: no AST, no branch arcs, no mock counting."""

    language = 'javascript'
    name = 'JavaScript'
    label = 'JavaScript (vitest)'
    safety_net_note = SAFETY_NET_NOTE
    assertion_note = 'assertion analysis: not available for JS'

    def parse_test_id(self, test_id):
        """`<test file>::<suite > ... > title>`: the title keeps its ` > ` path, there is no class."""
        path, separator, title = test_id.partition('::')
        if not separator or not path or not title:
            return None
        return path, None, title

    def test_ast_info(self, test_id, index_root, cache):
        return None, [], '', set()

    def overlap_sets(self, data_ref):
        """Covered production-symbol ids per JS test, from the index (only JS tests, so JS never overlaps Python)."""
        return data_ref.get_test_covered_symbol_ids(self.language)

    def module_coverage(self, data_ref, index_root):
        """Symbol coverage (covered / total JS production symbols); V8 offers no statement or branch denominator."""
        from via.commands.coverage_report import _compute_symbol_safety_net
        net = _compute_symbol_safety_net(data_ref, self.language)
        total = net['total_symbols']
        return {
            'cov_pct': round(100.0 * net['covered_symbols'] / total, 1) if total else 0.0,
            'stmts': None,
            'miss_stmts': None,
            'branches': None,
            'miss_branches': None,
            'low_modules': [],
        }

    def test_efficiency(self, store):
        from via.web.api.coverage import get_test_efficiency
        return get_test_efficiency(store, self.language)


ADAPTERS: Dict[str, Type[TestLanguageAdapter]] = {
    PythonAdapter.language: PythonAdapter,
    JavaScriptAdapter.language: JavaScriptAdapter,
}
