"""Language adapter seam for the test-quality report (Sprint 29, ADR-29-4).

TLDR:
    `TestLanguageAdapter` is the per-language interface the report talks to.
    `PythonAdapter` wraps the existing pytest-only functions verbatim (no
    behaviour change); `JavaScriptAdapter` answers from the index (symbol-id
    sets, symbol coverage) because V8 gives no executable-line denominator, and
    runs assertion analysis at report time through `via.parsers.js_test_analyzer`
    (tree-sitter, Task 5.2). Wrapped functions are imported lazily to avoid a
    circular import with `coverage_report`.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple, Type

from .js_body_ranges import SAFETY_NET_NOTE

__test__ = False  # not a pytest collection target despite the Test* names


def _no_ast_info() -> Tuple[Optional[int], List[str], str, Set[str]]:
    """A fresh "not available" tuple (callers may mutate the list/set)."""
    return None, [], '', set()


class TestLanguageAdapter(ABC):
    """Per-language operations the unified test-quality report needs."""

    __test__ = False

    language: str  # 'python' | 'javascript'
    runner: str
    name: str  # short display name used in messages, e.g. 'JavaScript'
    label: str  # report label, e.g. 'JavaScript (vitest)'
    # What the language's symbol coverage cannot see; the report shows it next to that language's numbers.
    safety_net_note: Optional[Dict[str, Any]] = None
    native_coverage = False
    # Shown instead of an assertion count when the language has no assertion analysis (never "0 assertions").
    assertion_note: Optional[str] = None

    def production_symbols(self, store, roots=None, explicit=False):
        """Translate the collector's source scope into indexed production targets."""
        from via.commands.coverage_report import _production_symbol_rows
        return _production_symbol_rows(store, self.language, roots, explicit)

    def native_diagnostic(self, measurement):
        return None

    def symbol_capture_status(self, store):
        return {}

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
    def module_coverage(
        self, data_ref: Any, index_root: str, roots: Optional[Sequence[str]] = None, explicit: bool = False
    ) -> Dict[str, Any]:
        """Return the language's module-level coverage summary (same *data_ref* rule as `overlap_sets`).

        *roots* is the run's resolved source scope and *explicit* says it came from `--js-source`; the Python
        adapter ignores both (its scope is applied elsewhere).
        """

    @abstractmethod
    def test_efficiency(self, store) -> List[Dict[str, Any]]:
        """Return per-test efficiency rows (duration, covered symbols, mocks...)."""


class PythonAdapter(TestLanguageAdapter):
    """pytest / coverage.py implementation; thin wrappers over the existing functions."""

    language = 'python'
    runner = 'pytest'
    name = 'Python'
    label = 'Python (pytest)'
    native_coverage = True

    def parse_test_id(self, test_id):
        from via.web.api.coverage import _parse_test_nodeid
        return _parse_test_nodeid(test_id)

    def native_diagnostic(self, measurement):
        if measurement.get('stmts') is None:
            return None
        return {'runner': self.runner, 'language': self.language, 'label': 'coverage.py native diagnostic',
                'statements': measurement['stmts'], 'branches': measurement['branches'],
                'percentage': measurement['cov_pct']}

    def test_ast_info(self, test_id, index_root, cache):
        from via.commands.coverage_report import _lookup_test_ast_info
        return _lookup_test_ast_info(test_id, index_root, cache)

    def overlap_sets(self, data_ref):
        from via.commands.coverage_report import _load_branch_arc_sets
        return _load_branch_arc_sets(data_ref)

    def module_coverage(self, data_ref, index_root, roots=None, explicit=False):
        from via.commands.coverage_report import _compute_module_coverage
        return _compute_module_coverage(data_ref, index_root)

    def test_efficiency(self, store):
        from via.web.api.coverage import get_test_efficiency
        return get_test_efficiency(store, self.language, runner=self.runner)


class JavaScriptAdapter(TestLanguageAdapter):
    """vitest implementation, answered from the index: no AST, no branch arcs, no mock counting."""

    language = 'javascript'
    runner = 'vitest'
    name = 'JavaScript'
    label = 'JavaScript (vitest)'
    safety_net_note = SAFETY_NET_NOTE
    assertion_note = 'assertion analysis: not available for JS'

    def symbol_capture_status(self, store):
        return {row['test_id']: 'measured' if row['details']['symbol_capture'] else 'not-collected'
                for row in store.get_runner_test_runs(self.runner) if 'symbol_capture' in (row['details'] or {})}

    def parse_test_id(self, test_id):
        """`<test file>::<suite > ... > title>`: the title keeps its ` > ` path, there is no class."""
        path, separator, title = test_id.partition('::')
        if not separator or not path or not title:
            return None
        return path, None, title

    def test_ast_info(self, test_id, index_root, cache):
        """Static assertion analysis of the test, or the "not available" tuple when it cannot be resolved.

        The test file is resolved strictly under *index_root* and analyzed once per file (the resolver is
        kept in *cache*). A missing/unreadable file, a file with a syntax error, or a runtime title that
        matches no test (or more than one equally well) yields `(None, [], '', set())`, which the report
        words as `assertion analysis: not available for JS` instead of a misleading "0 assertions".
        """
        parsed = self.parse_test_id(test_id)
        if parsed is None:
            return _no_ast_info()
        from via.web.api.coverage import _resolve_under_root
        resolved = _resolve_under_root(index_root, parsed[0])
        if resolved is None:
            return _no_ast_info()
        if resolved not in cache:
            cache[resolved] = self._build_resolver(resolved)
        resolver = cache[resolved]
        found = resolver.lookup(parsed[2]) if resolver is not None else None
        return _no_ast_info() if found is None else found.as_tuple()

    @staticmethod
    def _build_resolver(path: str):
        """Per-file resolver, or None ("not available") when the file cannot be read or the grammar cannot load."""
        try:
            from via.parsers.js_test_analyzer import RuntimeIdResolver, analyze_test_file
            return RuntimeIdResolver(analyze_test_file(path))
        except (OSError, ImportError, RuntimeError):
            return None

    def overlap_sets(self, data_ref):
        """Covered production-symbol ids per Vitest test, from the index."""
        return data_ref.get_test_covered_symbol_ids(self.language, runner=self.runner)

    def module_coverage(self, data_ref, index_root, roots=None, explicit=False):
        """Symbol coverage (covered / total JS production symbols in scope); V8 offers no statement or branch denominator."""
        from via.commands.coverage_report import _compute_symbol_safety_net
        net = _compute_symbol_safety_net(data_ref, self.language, roots=roots, explicit=explicit)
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
        return get_test_efficiency(store, self.language, runner=self.runner)


ADAPTERS: Dict[str, Type[TestLanguageAdapter]] = {
    PythonAdapter.language: PythonAdapter,
    JavaScriptAdapter.language: JavaScriptAdapter,
}
