# Sprint 30 JS false positives: fix round 2 (Switch NOT CLEARED + Trin D1)

Author: Neo | Date: 2026-12-17 | Scope: P30-1..P30-7 (agents/switch/JS_FALSE_POSITIVES_SECURITY_REVIEW.md), D1 (agents/trin/JS_FALSE_POSITIVES_UAT.md), flaky 400k test. D2 untouched (pending decision).

## What changed
| Item | Change | Where |
|---|---|---|
| P30-1 | One bounded cursor iterator `_named_children(node, limit)` (lazy, one `TreeCursor`, stops at `limit` named children or `2*limit+2` siblings) replaces all four `named_child(i)` loops and every `named_children[:cap]` / `named_children` use in the walker (also `_first_named`, `_candidate_expressions`, `_describe_declaration`, scope body lists). Removes P30-6 too. | `via/parsers/_js_scopes.py` |
| P30-2 | In-scope ordinary declarations (function, class, arrow const) go through the first-wins `_SymbolLedger` (parser, via a scratch `ParseResult`); `js_body_ranges` gets `_claim` (first wins inside module scopes). Program scope unchanged (duplicate top-level names still merge, as before). | `javascript_parser.py::_extract_scope_statement`, `js_body_ranges.py::_claim` |
| P30-3 | `_nested_declarator` guards a missing name node (extracted helper). | `_js_scopes.py` |
| P30-4 | `explicit` is `info.get('explicit') is True`. | `coverage_unified.py::normalize_run_info` |
| P30-5 | NOT done, logged: needs a decision (see below). | - |
| P30-7 | `time.monotonic()` 10 s bounds on the two no-recursion tests. | `test_javascript_parser_module_patterns.py` |
| D1 | `ParserABC.symbol_version` (default 1; `JavaScriptParser` = 2). The indexer stamps `{language: version}` into index metadata (`parser_versions`) and treats every file of a language whose stored version differs as changed. A missing or unreadable stamp counts as version 1, so Python is untouched and JS re-parses once after upgrade. Stamp is written inside the index transaction. | `base.py`, `javascript_parser.py`, `via/services/indexing.py` |
| Flaky test | `test_four_hundred_thousand_helper_calls_in_a_leaf_at_the_depth_cap_finish_fast` now asserts a work counter (scope probes <= `MAX_HELPER_HOPS + cap`, the one memoised walk; 400,000 would mean per-call lookups) instead of `elapsed < 60`. | `test_js_test_analyzer_bounds.py` |

## Tests (written first)
- `tests/unit/test_js_scopes_cost.py`: Switch's three cost shapes plus variants (100k-statement function body in an IIFE, 600 IIFE statements x 1,000 arguments (and function arguments), 300 objects x 1,000 non-function members, 8 objects x 1,000 methods, 5,000 declarators), each run through `parse` and `js_body_ranges`; bound is `6 x bare grammar parse of the same bytes + 5 s`, so a slow box does not flake. A source guard pins no index access in the walker. Iterator unit tests (order, cap, equality with `named_children` on a sample tree). P30-2 tests (two IIFEs `function init`, arrow consts, classes, top-level claims the name first, 5,000 duplicates give one row, top-level duplicates unchanged). P30-3 error-recovered declarators.
- `tests/unit/test_indexing_parser_versions.py` (16): stamp written, unchanged skips, bump re-parses and new symbols appear, only that language, downgrade, legacy index without stamp, unreadable stamp, force, real JS "old index gains module-pattern symbols" scenario (Trin's spec).
- `tests/unit/test_js_report_scope.py`: only boolean `True` is explicit (`"false"`, `1`, `[True]`...).

## Honest finding on P30-1
I measured the old code before changing it: on this box (tree-sitter in the venv) `named_child(i)` was NOT quadratic for these shapes. A 50,000-statement function body in an IIFE cost 0.21 s for `parse` against 0.16 s for the bare grammar parse; 500 IIFE statements with 1,000 arguments 1.17 s vs 0.89 s; 300 objects x 1,000 members 1.37 s vs 0.83 s (the library skips balanced hidden subtrees, so index access is near O(log n) for long lists). So the new cost tests are regression guards (they pass before and after) rather than failing repros; the discriminating checks for the fix are the source guard and the iterator tests. The fix removes the dependence on a library cost model anyway, and the walker no longer materialises child lists.

## P30-5 (logged, @Morpheus)
`--js-source` roots are `explicit`; roots from Vitest `coverage.include` or tsconfig are not, so the report still hides `agents/...` files the importer recorded (the importer bypasses the auto exclusions for any root). Choices: mark include-derived roots explicit in `_javascript_run_info` (needs the origin of the roots threaded from `resolve_import_roots`, not a one-liner) or document the narrowing. Not touched.

## Not changed
D2 (overlap flags), item 4 (nested LOC double count in `build_coverage_hierarchy`; not in this task's scope), CHANGELOG (Cypher). Failed parse still stamps the new version (a file that failed to parse keeps its old rows until it changes; `via index --force` fixes it).
