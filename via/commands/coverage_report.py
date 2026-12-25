"""Standalone HTML Test Quality Report generator for VIA.

TLDR:
    Reads per-test coverage (`covered-by`) and execution metadata (`test_runs`)
    from `.via/index.db` (plus optional branch-arc contexts from `.coverage`),
    computes unique coverage, static AST assertion counts, and nearest-faster
    overlap neighbors, and writes a self-contained interactive HTML report to
    surface slow, low-coverage, and overlapping tests.
"""

import ast
import base64
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

import coverage

from coverage.results import Numbers

from via.commands import coverage_history
from via.commands.coverage_inputs import SHARED_RUN
from via.commands.exclusions import is_excluded_path, is_js_production_path
from via.core.constants import EXIT_ERROR, EXIT_SUCCESS
from via.core.missing_inputs import index_missing_inputs
from via.core.safe_display import safe_display
from via.db.store import DatabaseStore, test_runner_for_language
from via.web.api.coverage import (
    _drop_redundant_class_rows,
    _parse_python_file,
    _parse_test_nodeid,
    _resolve_under_root,
)

DEFAULT_REPORT_PATH = 'coverage/via-test-quality-report.html'
DEFAULT_SLOW_THRESHOLD = 0.5
DEFAULT_SLOW_THRESHOLD_JS = 0.1
_LOW_MODULE_COV_THRESHOLD = 85.0
_ASSERT_CALL_NAMES = frozenset({'raises', 'warns', 'fail'})
_MOCK_ASSERT_PREFIXES = (
    'assert_called',
    'assert_not_called',
    'assert_any_call',
    'assert_has_calls',
)
_FLAG_RANK = {'failed': 0, 'ok': 1, 'skipped': 2}


def _call_name(call: ast.Call) -> str:
    fn = call.func
    if isinstance(fn, ast.Attribute):
        return fn.attr
    if isinstance(fn, ast.Name):
        return fn.id
    return ''


_SHARED_FIXTURE_SCOPES = frozenset({'class', 'module', 'package', 'session'})


def _fixture_scope(fn: ast.AST) -> Optional[str]:
    """Return pytest fixture scope (`'function'`, `'class'`, `'module'`, ...) or None."""
    for dec in getattr(fn, 'decorator_list', ()):
        if isinstance(dec, ast.Name) and dec.id == 'fixture':
            return 'function'
        if isinstance(dec, ast.Attribute) and dec.attr == 'fixture':
            return 'function'
        if isinstance(dec, ast.Call) and _call_name(dec) == 'fixture':
            for kw in dec.keywords:
                if kw.arg == 'scope' and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, str):
                    return kw.value.value
            if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                return dec.args[0].value
            return 'function'
    return None


def _is_fixture_func(fn: ast.AST) -> bool:
    return _fixture_scope(fn) is not None


def _param_names(fn: ast.AST) -> Set[str]:
    args = getattr(fn, 'args', None)
    if args is None:
        return set()
    names = {a.arg for a in args.args + args.kwonlyargs}
    return names - {'self', 'cls'}


def _collect_fixture_graph(
    tree: ast.Module,
) -> Tuple[Dict[str, Tuple[str, Set[str]]], Dict[str, Dict[str, Tuple[str, Set[str]]]]]:
    """Map fixture names -> `(scope, param_names)` at module and class levels."""
    mod_fx: Dict[str, Tuple[str, Set[str]]] = {}
    cls_fx: Dict[str, Dict[str, Tuple[str, Set[str]]]] = defaultdict(dict)
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            sc = _fixture_scope(stmt)
            if sc is not None:
                mod_fx[stmt.name] = (sc, _param_names(stmt))
        elif isinstance(stmt, ast.ClassDef):
            for item in stmt.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    sc = _fixture_scope(item)
                    if sc is not None:
                        cls_fx[stmt.name][item.name] = (sc, _param_names(item))
    return mod_fx, cls_fx


def _resolve_shared_fixtures(
    params: Set[str], fixtures: Dict[str, Tuple[str, Set[str]]]
) -> Set[str]:
    """Return all transitive class/module/package/session fixture names used by `params`."""
    shared: Set[str] = set()
    seen: Set[str] = set()
    stack = list(params)
    while stack:
        name = stack.pop()
        if name in seen or name not in fixtures:
            continue
        seen.add(name)
        scope, deps = fixtures[name]
        if scope in _SHARED_FIXTURE_SCOPES:
            shared.add(name)
        stack.extend(deps - seen)
    return shared


def _detect_tautology(expr: ast.expr) -> Optional[str]:
    if isinstance(expr, ast.Constant) and bool(expr.value):
        return f"assert {expr.value!r}"
    if isinstance(expr, ast.Compare) and len(expr.ops) == 1 and len(expr.comparators) == 1:
        op, left, right = expr.ops[0], expr.left, expr.comparators[0]
        if isinstance(op, (ast.Eq, ast.Is, ast.LtE, ast.GtE)) and ast.dump(left) == ast.dump(right):
            return f"self-compare ({ast.unparse(expr)})"
        is_len_ge_zero = (
            isinstance(op, ast.GtE)
            and isinstance(left, ast.Call)
            and isinstance(left.func, ast.Name)
            and left.func.id == 'len'
            and isinstance(right, ast.Constant)
            and right.value == 0
        )
        if is_len_ge_zero:
            return f"always-true ({ast.unparse(expr)})"
    return None


def _is_broad_raises(call: ast.Call) -> bool:
    if _call_name(call) != 'raises' or not call.args:
        return False
    arg0 = call.args[0]
    if not (isinstance(arg0, ast.Name) and arg0.id in ('Exception', 'BaseException')):
        return False
    return not any(kw.arg == 'match' for kw in call.keywords)


def _try_swallows_assert(node: ast.Try) -> bool:
    for handler in node.handlers:
        catches_broad = handler.type is None or (
            isinstance(handler.type, ast.Name)
            and handler.type.id in ('Exception', 'BaseException', 'AssertionError')
        )
        if catches_broad and not any(isinstance(x, ast.Raise) for x in ast.walk(handler)):
            return True
    return False


def _has_direct_assertion(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Assert):
            return True
        if isinstance(child, ast.Call):
            name = _call_name(child)
            if name in _ASSERT_CALLS_OR_PREFIX or name.startswith('assert'):
                return True
    return False


_ASSERT_CALLS_OR_PREFIX = _ASSERT_CALL_NAMES


def _collect_assert_helpers(tree: ast.Module) -> Tuple[Set[str], Dict[str, Set[str]]]:
    file_helpers: Set[str] = set()
    class_helpers: Dict[str, Set[str]] = defaultdict(set)
    for stmt in tree.body:
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if not stmt.name.startswith('test_') and _has_direct_assertion(stmt):
                file_helpers.add(stmt.name)
        elif isinstance(stmt, ast.ClassDef):
            for item in stmt.body:
                if (
                    isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and not item.name.startswith('test_')
                    and _has_direct_assertion(item)
                ):
                    class_helpers[stmt.name].add(item.name)
    return file_helpers, class_helpers


def _record_assert(
    node: ast.Assert, state: Dict[str, Any], in_cf: bool, in_swallow: bool
) -> None:
    state['total'] += 1
    if not in_cf:
        state['top'] += 1
    taut = _detect_tautology(node.test)
    if taut:
        state['smells'].append(('tautology', taut))
    if in_swallow:
        state['smells'].append(('swallowed-assert', ast.unparse(node)[:60]))


def _record_call_check(
    node: ast.Call, helpers: Set[str], state: Dict[str, Any], in_cf: bool
) -> None:
    name = _call_name(node)
    if name in _ASSERT_CALL_NAMES or re.match(r'assert(_|[A-Z])', name) or name in helpers:  # `assert_x` and unittest's `assertEqual`, not `assertion_x`
        state['total'] += 1
        if not in_cf:
            state['top'] += 1
        if name.startswith(_MOCK_ASSERT_PREFIXES):
            state['mock_asserts'] += 1
        if _is_broad_raises(node):
            state['smells'].append(('broad-raises', ast.unparse(node)[:60]))


def _walk_try_node(
    node: ast.Try, helpers: Set[str], state: Dict[str, Any], in_cf: bool, in_swallow: bool
) -> None:
    swallows = in_swallow or _try_swallows_assert(node)
    for s in node.body:
        _walk_test_checks(s, helpers, state, in_cf=in_cf, in_swallow=swallows)
    for h in node.handlers:
        for s in h.body:
            _walk_test_checks(s, helpers, state, in_cf=True, in_swallow=in_swallow)
    for s in node.orelse + node.finalbody:
        _walk_test_checks(s, helpers, state, in_cf=in_cf, in_swallow=in_swallow)


def _is_nonempty_literal_iter(expr: ast.expr) -> bool:
    if isinstance(expr, (ast.List, ast.Tuple, ast.Set)):
        return len(expr.elts) > 0
    if isinstance(expr, ast.Dict):
        return len(expr.keys) > 0
    return False


def _walk_test_checks(
    node: ast.AST,
    helpers: Set[str],
    state: Dict[str, Any],
    in_cf: bool = False,
    in_swallow: bool = False,
) -> None:
    if isinstance(node, ast.Assert):
        _record_assert(node, state, in_cf, in_swallow)
        return
    if isinstance(node, ast.Call):
        _record_call_check(node, helpers, state, in_cf)
    if isinstance(node, (ast.For, ast.AsyncFor)):
        child_cf = in_cf or not _is_nonempty_literal_iter(node.iter)
        for ch in ast.iter_child_nodes(node):
            _walk_test_checks(ch, helpers, state, in_cf=child_cf, in_swallow=in_swallow)
        return
    if isinstance(node, (ast.If, ast.While)):
        for ch in ast.iter_child_nodes(node):
            _walk_test_checks(ch, helpers, state, in_cf=True, in_swallow=in_swallow)
        return
    if isinstance(node, ast.Try):
        _walk_try_node(node, helpers, state, in_cf, in_swallow)
        return
    for ch in ast.iter_child_nodes(node):
        _walk_test_checks(ch, helpers, state, in_cf=in_cf, in_swallow=in_swallow)


def _inspect_test_ast(fn: ast.AST, helpers: Set[str]) -> Tuple[int, List[str], str]:
    """Return `(assert_count, smell_codes, concise_detail)` for one test function."""
    state: Dict[str, Any] = {'total': 0, 'top': 0, 'mock_asserts': 0, 'smells': []}
    for stmt in getattr(fn, 'body', ()):
        _walk_test_checks(stmt, helpers, state)

    smell_pairs: List[Tuple[str, str]] = list(state['smells'])
    if state['total'] == 0 and not _is_fixture_func(fn):
        smell_pairs.append(('no-asserts', '0 assertions, raises, or assert helpers'))
    elif state['total'] > 0:
        if state['top'] == 0:
            smell_pairs.append(
                ('conditional-only', f"all {state['total']} assertion(s) inside if/for/except")
            )
        if state['mock_asserts'] == state['total']:
            smell_pairs.append(
                ('mock-only-asserts', f"{state['mock_asserts']} mock assert(s) only (no value checks)")
            )

    codes: List[str] = []
    details: List[str] = []
    for code, detail in smell_pairs:
        if code not in codes:
            codes.append(code)
            details.append(detail)
    return state['total'], codes, '; '.join(details)


def _analyze_test_file_ast(
    file_path: str,
) -> Dict[Tuple[Optional[str], str], Tuple[int, List[str], str, Set[str]]]:
    """Map `(class_name_or_None, func_name)` -> `(asserts, smells, detail, shared_fixtures)`."""
    tree = _parse_python_file(file_path)
    if tree is None:
        return {}
    file_helpers, class_helpers = _collect_assert_helpers(tree)
    mod_fx, cls_fx = _collect_fixture_graph(tree)
    info: Dict[Tuple[Optional[str], str], Tuple[int, List[str], str, Set[str]]] = {}
    defs = (ast.FunctionDef, ast.AsyncFunctionDef)
    # A unittest shared run is marked by name: `setUpModule` for the file, `<Class>.setUpClass` for a class.
    module_run = {'setUpModule'} if any(isinstance(s, defs) and s.name == 'setUpModule' for s in tree.body) else set()
    for stmt in tree.body:
        if isinstance(stmt, defs):
            cnt, smells, detail = _inspect_test_ast(stmt, file_helpers)
            shared = _resolve_shared_fixtures(_param_names(stmt), mod_fx) | module_run
            info[(None, stmt.name)] = (cnt, smells, detail, shared)
        elif isinstance(stmt, ast.ClassDef):
            helpers = file_helpers | class_helpers[stmt.name]
            fixtures = {**mod_fx, **cls_fx[stmt.name]}
            class_run = {f'{stmt.name}.setUpClass'} if any(isinstance(i, defs) and i.name == 'setUpClass' for i in stmt.body) else set()
            for item in stmt.body:
                if isinstance(item, defs):
                    cnt, smells, detail = _inspect_test_ast(item, helpers)
                    shared = _resolve_shared_fixtures(_param_names(item), fixtures) | module_run | class_run
                    info[(stmt.name, item.name)] = (cnt, smells, detail, shared)
    return info


def _lookup_test_ast_info(
    test_id: str,
    index_root: str,
    cache: Dict[str, Dict[Tuple[Optional[str], str], Tuple[int, List[str], str, Set[str]]]],
) -> Tuple[Optional[int], List[str], str, Set[str]]:
    parsed = _parse_test_nodeid(test_id)
    if parsed is None:
        return None, [], '', set()
    rel_path, class_name, func_name = parsed
    if test_id.endswith(f'::{SHARED_RUN}'):  # the group row owns its class's (or module's) shared run
        return None, [], '', {f'{class_name}.setUpClass' if class_name else 'setUpModule'}
    resolved = _resolve_under_root(index_root, rel_path)
    if resolved is None or not os.path.isfile(resolved):
        return None, [], '', set()
    if resolved not in cache:
        cache[resolved] = _analyze_test_file_ast(resolved)
    found = cache[resolved].get((class_name, func_name))
    if found is None:
        return None, [], '', set()
    return found


def _resolve_shared_fixture_attribution(
    eff: List[Dict[str, Any]],
    ast_by_tid: Dict[str, Tuple[Optional[int], List[str], str, Set[str]]],
) -> Dict[str, str]:
    """Map `cov == 0` tests sharing a module/class fixture with a `cov > 0` sibling to provenance."""
    best_owner: Dict[Tuple[str, str], Tuple[str, int]] = {}
    for row in eff:
        tid = row['test_id']
        cov = int(row['covered_symbol_count'] or 0)
        if cov <= 0:
            continue
        tfile = tid.split('::', 1)[0]
        for fx in ast_by_tid[tid][3]:
            if fx.endswith(('.setUpClass', 'setUpModule')) and not tid.endswith(f'::{SHARED_RUN}'):
                continue  # a member never owns its shared run: only the group row does
            prev = best_owner.get((tfile, fx))
            if prev is None or cov > prev[1]:
                best_owner[(tfile, fx)] = (tid, cov)

    attributed: Dict[str, str] = {}
    for row in eff:
        tid = row['test_id']
        cov = int(row['covered_symbol_count'] or 0)
        asserts, smells, _, shared_fx = ast_by_tid[tid]
        if cov > 0 or smells or not asserts or not shared_fx:
            continue
        tfile = tid.split('::', 1)[0]
        matches = [
            (fx, best_owner[(tfile, fx)])
            for fx in sorted(shared_fx)
            if (tfile, fx) in best_owner
        ]
        if matches:
            fx, (owner_tid, owner_cov) = max(matches, key=lambda item: item[1][1])
            owner_short = owner_tid.split('::', 1)[-1]
            if owner_tid.endswith(f'::{SHARED_RUN}'):
                attributed[tid] = f"shared run: {owner_short} ({owner_cov} syms)"
            else:
                attributed[tid] = f"{fx} → {owner_short} ({owner_cov} syms)"
    return attributed


def _summarize_kpis(tests: List[Dict[str, Any]], slow_threshold: float) -> Dict[str, Any]:
    """Per-language timing and outcome totals; the selected view's quality flags come from coverage_projection."""
    total_dur = sum(t['dur'] for t in tests)
    slow_tests = [t for t in tests if t['dur'] >= slow_threshold]
    slow_dur = sum(t['dur'] for t in slow_tests)
    return {
        'total_tests': len(tests),
        'total_dur': round(total_dur, 1),
        'slow_threshold': slow_threshold,
        'slow_count': len(slow_tests),
        'slow_dur': round(slow_dur, 1),
        'slow_pct_time': round(100.0 * slow_dur / total_dur, 1) if total_dur else 0.0,
        'flagged_count': sum(1 for t in tests if t['flag'] != 'ok'),
        'flagged_total': sum(1 for t in tests if t.get('failed')),
        'failed_count': sum(1 for t in tests if t.get('failed')),
        'skipped_count': sum(1 for t in tests if t.get('skipped')),
    }


def _compute_module_coverage(data_file: str, index_root: str) -> Dict[str, Any]:
    """Compute statement+branch coverage summary and modules below 85% from `.coverage`."""
    cov = coverage.Coverage(data_file=data_file)
    cov.load()
    data = cov.get_data()
    root_real = os.path.realpath(index_root)
    total = Numbers()
    low_modules: List[Dict[str, Any]] = []
    for path in sorted(data.measured_files()):
        rel_path = os.path.relpath(os.path.realpath(path), root_real).replace('\\', '/')
        if is_excluded_path(rel_path):
            continue
        try:
            nums = cov._analyze(path).numbers
        except Exception:  # nosec B112 - unreadable/unparseable measured file is skipped by design
            continue
        total += nums
        if nums.n_statements == 0 or nums.pc_covered >= _LOW_MODULE_COV_THRESHOLD:
            continue
        low_modules.append({
            'file': rel_path,
            'cover_pct': round(nums.pc_covered, 1),
            'stmts': nums.n_statements,
            'miss_stmts': nums.n_missing,
            'branches': nums.n_branches,
            'miss_branches': nums.n_missing_branches,
        })
    low_modules.sort(key=lambda m: (m['cover_pct'], -m['miss_stmts']))
    return {
        'cov_pct': round(total.pc_covered, 1),
        'stmts': total.n_statements,
        'miss_stmts': total.n_missing,
        'branches': total.n_branches,
        'miss_branches': total.n_missing_branches,
        'low_modules': low_modules,
    }


def _is_python_production_path(path: str) -> bool:
    """A Python symbol file that is production source: outside tests and the standard omits."""
    return (
        not path.startswith('tests/')
        and not path.endswith('conftest.py')
        and path not in ('<test>', '<coverage>', '<external>')
        and not is_excluded_path(path)
    )


def _production_symbol_rows(store, language):
    """Apply the source policy at the index-to-report boundary."""
    is_production = is_js_production_path if language == 'javascript' else _is_python_production_path
    return [r for r in _drop_redundant_class_rows(store.get_symbol_coverage_counts_for(language))
            if is_production(r['file_path'])]


def _compute_symbol_safety_net(store: DatabaseStore, language: str = 'python') -> Dict[str, Any]:
    """Summarize production symbol coverage and top uncovered symbols by LOC."""
    prod_rows = _production_symbol_rows(store, language)
    all_keys: Set[str] = set()
    covered_keys: Set[str] = set()
    uncovered: List[Dict[str, Any]] = []
    for r in prod_rows:
        sym_label = (
            f"{r['parent_name']}.{r['symbol_name']}"
            if r.get('parent_name')
            else r['symbol_name']
        )
        key = f"{r['file_path']}:{sym_label}"
        all_keys.add(key)
        if r['covering_test_count'] > 0:
            covered_keys.add(key)
        else:
            line_start = r['line_number'] or 0
            line_end = r['line_end'] or line_start
            loc = max(1, line_end - line_start + 1)
            uncovered.append({
                'symbol': key,
                'type': r['symbol_type'],
                'loc': loc,
            })
    uncovered.sort(key=lambda x: (-x['loc'], x['symbol']))
    return {
        'total_symbols': len(all_keys),
        'covered_symbols': len(covered_keys),
        'uncovered_symbols': len(all_keys) - len(covered_keys),
        'all_keys': all_keys,
        'covered_keys': covered_keys,
        'uncovered_top': uncovered[:15],
        'prod_rows': prod_rows,
    }


def _read_symbol_edges(store: DatabaseStore, tests: List[Dict[str, Any]]) -> dict[int, list[int]]:
    test_idx = {(t.get('runner') or test_runner_for_language(t.get('lang')), t['test_id']): i
                for i, t in enumerate(tests)
                if t.get('coverage_status') not in ('not-collected', 'unavailable')}
    edges_by_sym: Dict[int, Set[int]] = defaultdict(set)
    rows = store.conn.execute(
        """
        SELECT sr.from_symbol_id, t.runner, t.qualified_name
        FROM symbol_references sr
        JOIN symbols t ON t.id = sr.to_symbol_id AND t.symbol_type = 'test'
        JOIN test_runs tr ON tr.test_id = t.qualified_name AND tr.runner = t.runner
                         AND tr.language = COALESCE(t.language, 'python')
        WHERE sr.reference_type = 'covered-by'
        """
    ).fetchall()
    for sym_id, runner, tname in rows:
        idx = test_idx.get((runner, tname))
        if idx is not None:
            edges_by_sym[sym_id].add(idx)
    return {key: sorted(value) for key, value in edges_by_sym.items()}


_REPORT_DIR = Path(__file__).resolve().parent.parent / 'data' / 'report'


def _load_template() -> str:
    """The report page: `template.html` with the front end (`report.js`) inlined, so the output stays one file."""
    page = (_REPORT_DIR / 'template.html').read_text(encoding='utf-8')
    script = (_REPORT_DIR / 'report.js').read_text(encoding='utf-8')
    return page.replace('__REPORT_JS__', script)


_HTML_TEMPLATE = _load_template()


_SCRIPT_UNSAFE = {
    '<': '\\u003c', '>': '\\u003e', '&': '\\u0026', '\u2028': '\\u2028', '\u2029': '\\u2029',
}


def _script_safe_json(payload: Dict[str, Any]) -> str:
    """JSON for embedding in a `<script>`: `<`, `>`, `&`, U+2028, U+2029 become `\\uXXXX` (C10), parse-identical."""
    text = json.dumps(payload)
    return ''.join(_SCRIPT_UNSAFE.get(ch, ch) for ch in text)


def render_test_quality_html(payload: Dict[str, Any]) -> str:
    """Render a self-contained HTML test quality report from a structured payload.

    The page carries a Content-Security-Policy: nothing external, and the one inline script is allowed by its
    SHA-256 (no `unsafe-inline` for scripts). Styles need `unsafe-inline` because the page sets style attributes.
    """
    page = _HTML_TEMPLATE.replace('__REPORT_DATA__', _script_safe_json(payload))
    start = page.index('<script>') + len('<script>')
    script = page[start:page.index('</script>', start)]
    digest = base64.b64encode(hashlib.sha256(script.encode('utf-8')).digest()).decode('ascii')
    return page.replace('__REPORT_CSP_HASH__', digest)


def generate_coverage_report(
    project_root: str,
    output_path: str = DEFAULT_REPORT_PATH,
    slow_threshold: float = DEFAULT_SLOW_THRESHOLD,
    coverage_file: str = '.coverage',
    slow_threshold_js: float = DEFAULT_SLOW_THRESHOLD_JS,
) -> int:
    """Generate a standalone HTML test quality report from `.via/index.db` and branch `.coverage`.

    One report covers every language that has data: Python from branch coverage,
    JavaScript from the index.
    A checked-in baseline is read-only; successful HTML output publishes only a
    runtime refresh candidate under `.via/`.
    """
    from via.commands.coverage_unified import build_unified_quality_data  # lazy: it imports this module

    root = Path(project_root).resolve()
    out = Path(output_path)
    out = out if out.is_absolute() else root / out
    if coverage_history.is_reserved_output(root, out):
        print('Error: report output is reserved for coverage-baseline.json or the baseline candidate; choose a different output.', file=sys.stderr)
        return EXIT_ERROR
    db_path = root / '.via' / 'index.db'
    if not db_path.exists():
        print(f"Error: Database not found: {safe_display(db_path)}", file=sys.stderr)
        return EXIT_ERROR

    candidate = Path(coverage_file)
    resolved_cov = str(candidate if candidate.is_absolute() else root / candidate)

    try:
        with DatabaseStore(str(db_path), str(root)) as store:
            store.initialize_schema()
            for missing in index_missing_inputs(store):
                print(missing.render())
            payload = build_unified_quality_data(
                store,
                branch_data_file=resolved_cov,
                slow_threshold=slow_threshold,
                slow_threshold_js=slow_threshold_js,
            )
    except ValueError as exc:
        print(f"Error: {safe_display(exc)}", file=sys.stderr)
        return EXIT_ERROR

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_test_quality_html(payload), encoding='utf-8')
    latest_run = (payload['coverage'].get('history', {}).get('runs') or [None])[-1]
    if latest_run and not coverage_history.write_baseline_candidate(root, latest_run):
        print('Note: baseline refresh candidate could not be written safely.', file=sys.stderr)
    notice = payload['coverage'].get('baseline_notice')
    if notice:
        print(f'Note: {notice}', file=sys.stderr)

    k = payload['kpis']
    flagged = int(k.get('flagged_count', 0))
    tests_reported = (
        sum(runner['tests'] for runner in payload['runner_summary'].values())
        if payload.get('runner_summary') else k['total_tests']
    )
    print(
        f"Wrote test quality report: {safe_display(out)} "
        f"({tests_reported} tests, {flagged} flagged)"
    )
    return EXIT_SUCCESS
