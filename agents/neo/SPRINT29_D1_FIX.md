# Sprint 29 Task 6.3 D1 fix (Neo)

Defect: Python branch of `_compute_symbol_safety_net` ignored the run's source scope and the standard omits.

Fix (no logic duplicated):
- `source_roots.is_in_python_roots(rel_path, roots)`: dir / `.py` module / dotted-name roots, None or `.` = everywhere.
- `coverage_report._is_python_production_path`: old filters + `is_excluded_path` (the module-table helper, so
  hidden dirs, `*.egg-info`, NON_SOURCE_DIRS) + `is_in_python_roots`. `_compute_symbol_safety_net(store, lang, roots=None)`;
  `roots` is Python-only, JS branch untouched.
- Plumbing: `coverage_run._python_run_info` adds `roots` (resolved `--source` roots; omitted for whole project);
  `normalize_run_info` cleans it (`_clean_roots`: strings, relative, no `..`/NUL/backslash, bounded, deduped);
  `_analyze(source_roots=...)` passes it to the safety net. Standalone/legacy report (no run_info) and whole-project
  runs: omits only, so the golden payload is unchanged (golden test green).

Behaviour change: whole-project Python runs now drop `.hidden/`, `.venv/`, `build/`, `*.egg-info` etc. symbols
(`vendor_x/` and `scripts/` are not in the documented omit list, so they stay in whole-project mode).

Tests: `tests/unit/test_coverage_python_scope.py` (18): scoped count (2 of calc, none from vendor_x/.venv/build/.hidden/scripts),
whole-project drops only standard omits, omits inside a root, module/multiple roots, JS unaffected, matcher table,
run_info roots, normalize, and end-to-end `build_unified_quality_data` for scoped / whole / legacy.
Updated the exact-equality assert in `tests/unit/test_coverage_run_matrix.py` (python run info now has `roots`).

Verified: bobp make test 2777 passed 2 skipped; test-js 206 passed; lint exit 0; security exit 0 (High 0, Medium 0).
test-e2e not run: no report JS/template change.
