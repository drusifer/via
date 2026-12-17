# Sprint 30: JS false positives (module-pattern symbols + auto-scope exclusions) - Neo implementation notes

Plan: `agents/morpheus/JS_FALSE_POSITIVES_PLAN.md`. Two local commits on `main` (not pushed): `48532e2` (Part B, slices 1-3) and `de0fe8b` (Part A, slices 4-6). Slice 7 is NOT done (see below). No user question is open.

## Gates (final tree)
- `bobp make test` (full): 2977 passed, 1 skipped, 1 failed. The failure (`test_run_info_reports_a_failed_vitest_run_and_a_good_one`) was an intended-change expectation; fixed, and its file (105 tests) re-ran green. The full suite was not re-run after that one-line expectation change.
- `bobp make test-js`: 206 passed. `bobp make lint`: exit 0. `bobp make security`: exit 0. `bobp make security-scan-js`: exit 0 (0 errors, 56 warnings, unchanged: no JS file was touched).
- `bobp make test-e2e`: not run, because `report.js`, `template.html` and every harness `.mjs` are unchanged. `SHA256SUMS` untouched.
- `tests/unit/test_coverage_report_golden.py` green and unedited: the Python payload is byte-identical.

## What changed (production)
Part B (ADR-30-2)
- `via/commands/source_roots.py`: `AGENT_TOOL_DIRS`, `HARNESS_SETUP_NAME/WRAPPER_NAME`, `TOOL_HARNESS_FILES`, `JS_OUTPUT_DIRS_EXTRA` (merged into `JS_NON_SOURCE_DIRS`), `ALWAYS_EXCLUDED_SEGMENTS` (single owner of `node_modules`/`.via`/`.git`), the one predicate `is_js_auto_excluded(rel_path)`, `DiscoveryResult.agent_skipped`, and the `Note: skipped N JS file(s) in agent folders (agents/); use --js-source to measure them` (only when N > 0). `agents` is matched only as the first path segment, so `src/agents/planner.js` stays measured. `scripts/` stays measured. Python lists untouched (literal-set pin tests).
- Predicate users: discovery (`is_js_source_file`), importer (`coverage_js_import._excluded_by_location`, roots-None branch), report (`coverage_report._is_javascript_production_path`, replaces `_is_javascript_test_path`), runner (`js_runner._SKIP_DIRS` also takes `AGENT_TOOL_DIRS`; `SETUP_NAME/WRAPPER_NAME` now come from `source_roots`).
- Report scope plumbing: `coverage_run._javascript_run_info` adds `explicit` and (not whole-project) `roots`; `coverage_unified.normalize_run_info` keeps cleaned `roots` for both languages plus bool `explicit` (JS only; Python entries get `explicit: False`, never read); `_analyze` passes both; `_compute_symbol_safety_net(store, language, roots, explicit)`; `TestLanguageAdapter.module_coverage(data_ref, index_root, roots=None, explicit=False)` (Python adapter ignores them). `--js-source` help text mentions the exclusions.
- Behaviour: JS symbol numbers in the report are now scoped to the run's JS roots (Python D1 parity). With roots None (whole project, or report-only) the auto predicate applies, also for an explicit `--js-source .` (this matches the importer, which treats whole project as roots None).

Part A (ADR-30-1)
- NEW `via/parsers/_js_scopes.py`: pure, iterative, bounded walker. `iter_scope_symbols(root, content)` yields every statement of the program and of each IIFE/UMD/revealing-module body with the NEW-path `Descriptor`s it defines. Constants (pinned by tests): `MAX_SCOPE_DEPTH=4`, `MAX_SCOPE_NODES=100_000`, `MAX_OBJECT_MEMBERS=1_000`, `MAX_MODULE_SYMBOLS=10_000`, `MAX_UNWRAP=8`, `MAX_NAME_LENGTH=256`.
- `javascript_parser._extract_symbols` iterates the walker; ordinary handlers run unchanged on program statements; `_extract_var_declaration` no longer records function expressions / function-member objects as globals; first-wins `_SymbolLedger` drops duplicate new-path symbols. `FunctionEntity.parent_name` added (additive). Object literals are `ClassEntity(symbol_subtype='object_literal')`.
- `js_body_ranges` uses the same walker and the same identity rule (claims mirror the parser ledger), `SAFETY_NET_NOTE` and docstring updated. `coverage._iter_symbol_ranges` and `indexing._store_function_symbols` / `_store_declares_relationships` carry `parent_name`.

## Deviations and decisions to review
1. Inside IIFE/UMD scopes only functions, classes and arrow consts are extracted by the ordinary path; `var` values there are NOT recorded as globals (closure-private, would flood the index), and no imports/types. Program scope is unchanged.
2. Caps: ordinary declarations inside scopes (`function a(){}` in an IIFE) are bounded by the node budget (100,000 statements per file), not by `MAX_MODULE_SYMBOLS` (which bounds new-path symbols). The budget also bounds discovered scopes. Program statements are always yielded to the ordinary extractors (no change for huge plain files); past the node budget only module-pattern symbols stop being added.
3. When the budget is spent, a `const f = function () {}` past the cap is neither a symbol nor a global (the global suppression is a pure local check). Edge case, documented here only.
4. Top-level `const o = { m() {} }` in ordinary ES modules also becomes an object entity (plan section 1.2, intended). This also changes the web heatmap counts for those files (Risk 1 in the plan: not special-cased).
5. Calls, HTTP calls and string constants stay top-level only (plan 1.2), so module-pattern functions have no `calls` edges yet.
6. The static capture harness is unchanged, so a run still records lines under `agents/`; the importer drops them at import (auto), keeps them only for an explicit root.

## Existing tests changed (intended behaviour only)
- `test_js_body_ranges.py`: `fnExpr` is now a symbol (range 26-26) instead of "not a symbol".
- `test_coverage_import_js_hardening.py::SYMBOL_TABLE`: rows for function expression and object literal moved from "no symbol" to symbols; table now compares `(name, 'function', parent)` and gained IIFE/UMD/exports/nested rows.
- `test_coverage_python_scope.py`: the JS net now honours its own roots (test renamed, asserts both unscoped and scoped behaviour).
- `test_coverage_run_matrix.py`: good JS run-info now includes `explicit` and `roots`.
- New: `test_js_report_scope.py`, `test_javascript_parser_module_patterns.py`, `test_js_module_pattern_linking.py` (indexing, linking, parser/range drift on a corpus and on the real report.js, scripts, tests/js and web/static files, end-to-end Vitest IIFE run); additions to `test_js_source_roots.py`, `test_source_roots.py`, `test_js_runner.py`, `test_coverage_import_js_hardening.py`.

## Acceptance
A1 rows 1.1 and negative table: `test_javascript_parser_module_patterns.py`. A2 caps and adversarial inputs (10,000-deep parentheses and `!function` chains, 20k/40k sibling IIFEs, 5,000-member object, 100k statements): same file, all well under 10 s. A3 drift: `test_js_module_pattern_linking.py` (corpus + real files) and `SYMBOL_TABLE`. A4 real `report.js`: yields `parseHash`, `bannerText`, `initReport`, `safeLang`, at least one `initReport.<nested>`, 20+ symbols, deterministic, under 5 s. A5 one predicate and pinned lists: `test_js_source_roots.py`, `test_source_roots.py`, `test_js_report_scope.py` (spy on the shared predicate in discovery, importer and report). A6 explicit bypass and hard rules: `test_coverage_import_js_hardening.py`, `test_js_report_scope.py`. A7: discovery test with `agents/`, harness, `scripts`, `via/web/static`. A8: golden and literal-set pins. A9: gates above. A10 (dogfood rerun) belongs to Trin; A11 to Switch.

## Slice 7 (optional): not done, logged
The "symbols not extractable" line needs an additive payload field, `report.js` rendering, a `tests/js/report.test.js` case and an e2e/golden refresh: not cheap, and after Part A the residue is only shapes outside the closed list. Suggested backlog item for Cypher: "report names in-scope JS files with zero extractable symbols".

## For Switch (scoped review, the four points)
1. Parser bounds: `via/parsers/_js_scopes.py` (iterative, budgets, no recursion; tests in `test_javascript_parser_module_patterns.py`). `_peel` and `_iife_function` are the only wrapper-peeling code.
2. Exclusion trust boundary: `source_roots.is_js_auto_excluded`, `ALWAYS_EXCLUDED_SEGMENTS`, `coverage_js_import._excluded_by_location` / `resolve_covered_file`, `coverage_report._is_javascript_production_path`. Hard rules (`node_modules`, `.via`, `.git`, test-named files) hold under any explicit root.
3. Untrusted `roots`/`explicit` into the report payload: `coverage_unified.normalize_run_info` / `_clean_roots` (bounded by `MAX_ROOTS`, `MAX_ROOT_LENGTH`; roots only filter paths and are never rendered; `explicit` is coerced to bool).
4. Untrusted names into the index and printed notes: names are stored only via the parameterised `insert_symbol`, capped at 256 chars in the walker; the new Note prints only a count.

## For Trin (A10, later)
One `via coverage run` on this repo: before/after table of JS flagged (19 before), JS symbols and coverage, `report.test.js` should no longer be `slow + 0 cov`, harness and `agents/**` absent from scope, `scripts` present. Report, do not tune. Note: `.via/index.db` must be re-indexed for the new symbols. CORRECTION (Trin D1, fixed in agents/neo/JS_FALSE_POSITIVES_FIX2.md): the earlier claim that `coverage run` step 1 re-indexes old files was wrong, because the index is mtime-based and skips unchanged files. A parser version stamp now forces the re-parse.

## For Cypher / Oracle
CHANGELOG `[Unreleased]` text and `docs/specs/test_coverage.md` are as in plan section 7 (not edited by Neo). ADR-30-1/2 to record. Add the Slice 7 backlog item above.
