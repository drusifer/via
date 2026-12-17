# Sprint 30 scoped security gate: JS false positives (module-pattern symbols + auto-scope exclusions)

**Author**: Switch | **Date**: 2026-12-17 | **Reviewed**: `48532e2` (Part B, exclusion predicate and report scope) and `de0fe8b` (Part A, `via/parsers/_js_scopes.py` walker, parser, `js_body_ranges`, indexing) against `agents/morpheus/JS_FALSE_POSITIVES_PLAN.md` section 5 and `agents/neo/JS_FALSE_POSITIVES_IMPL.md`.
**Method**: read the two diffs and the new tests; no ad-hoc probes, no old-tree runs (per instructions). Scans re-run: see section 6.

**Verdict: NOT CLEARED.** One Medium (P30-1, algorithmic cost of the new walker on hostile input), one Low, five Info. Points 2, 3 and 4 (trust boundary, report payload, untrusted names) are clean. Everything below P30-1 is non-blocking.

## 1. Findings

| ID | Severity | Where | Finding | Fix | Owner |
|---|---|---|---|---|---|
| P30-1 | **Medium** (cost model from tree-sitter, not measured here; the requested test settles it) | `_js_scopes.py` lines 176, 214, 234, 270 | The walker indexes children with `node.named_child(i)` in a loop. In tree-sitter, `named_child(i)` walks the siblings from the start, so it costs O(i) and the loop costs O(n^2). The caps bound `n`, not the cost: `_nested` loops to `MAX_SCOPE_NODES` (100,000) over a function body inside an IIFE (about 5 x 10^9 sibling steps for one function with 100,000 statements, and `parse` plus `js_body_ranges` each run it); `_scope_bodies` loops to 1,000 call arguments per IIFE statement (about 500k steps each, thousands of statements fit in the 10 MiB cap); `_object_members` and `_has_function_member` loop to 1,000 members per object (the parser calls `_has_function_member` for every `const o = {...}`). A hostile repo can stall `via index` / `via coverage run` for minutes at about 1 MB of input. Every other loop in `via/parsers` iterates `.children` / `.named_children` and avoids index access (this module is the only user of `named_child(`). The existing bounds tests do not reach it: the 100k-statement test uses top-level `root_node.children`, the 5,000-member object is cut at 1,000 members (about 500k steps, harmless). | Replace the four index loops with one bounded iterator: a `TreeCursor` walk (`node.walk()`, `goto_first_child` / `goto_next_sibling`, stop at the cap) or at minimum `named_children[:cap]`. Keep `named_child_count` out of loop conditions. | @Neo |
| P30-2 | Low | `javascript_parser._extract_scope_statement`, `js_body_ranges._declaration_ranges`, `_record` | Ordinary declarations inside IIFE/UMD scopes bypass the new first-wins ledger. Two IIFEs that each declare `function init() {}` (common in legacy bundles) give two symbol rows with one identity, while `js_body_ranges._record` merges both bodies into one range `(min start, max end)`. The merged range spans all code between the two functions, so a test that runs any line there is credited with covering `init`: coverage is over-attributed, which is the unsafe direction for "delete this test". A hostile file can also emit up to 100,000 duplicate rows (node budget, not `MAX_MODULE_SYMBOLS`). Pre-existing for duplicate top-level names; new for in-scope names. | Route in-scope ordinary declarations through the same ledger (first wins, drop later duplicates) and make `_record` first-wins for in-scope keys. Add a test: two IIFEs with the same function name give one row and the first body's range. | @Neo (+ @Trin test) |
| P30-3 | Info | `_js_scopes._nested` line 279 | `name_node.type` is dereferenced without a None check (all other walker sites guard). On an error-recovered `variable_declarator` this raises an uncaught `AttributeError` in `parse` (no try/except around `_extract_symbols`) and in `js_body_ranges` (catches only OSError, ImportError, ValueError). | Guard `name_node is not None`. | @Neo |
| P30-4 | Info | `coverage_unified.normalize_run_info` | `explicit` is `bool(info.get('explicit'))`, so the string `"false"` is truthy. `run_info` is an in-process dict from `_report_run_info`, never read from disk, so this is not reachable today; keep the trust boundary tight anyway. Roots are safe: `_clean_roots` drops absolute, `..`, `.`, empty segments, backslash and NUL, bounds length and count, and the roots are never rendered or placed in the payload (only `source_scope` text, already `_clean_text`). Failure direction is also safe: `explicit` with no roots falls back to the auto predicate. | `info.get('explicit') is True`. | @Neo |
| P30-5 | Info (functional) | `coverage_report._is_javascript_production_path` | Roots that come from the user's own Vitest `coverage.include` or a tsconfig are `explicit=False`, so the report drops `agents/...` files the importer recorded and the plan (section 2.2) said are honoured. Not a security issue. | Decide: mark include-derived roots explicit, or document the narrowing. | @Morpheus |
| P30-6 | Info | `_describe_declaration`, `_candidate_expressions`, `_nested` | `named_children[:MAX]` materializes every child before slicing. Linear in file size and no worse than the existing `node.children` use, so no finding; the cursor iterator in P30-1 removes it too. | covered by P30-1 | @Neo |
| P30-7 | Info | tests | `test_deeply_wrapped_iifes_do_not_recurse` and `test_ten_thousand_nested_bang_iifes_do_not_recurse` discriminate a recursive walker (`parse` does not catch `RecursionError`, so it would fail), but carry no time bound. | Add `time.monotonic()` bound like the neighbours. | @Trin |

## 2. Point 1: parser bounds (`_js_scopes.py`) - PASS except P30-1

- No recursion on tree depth: the walk is a `deque` work list, `_peel` is a bounded loop (`MAX_UNWRAP` 8, so a 10,000-deep `((((` costs a constant), `_nested` is one level, `_assignment_name` is fixed depth. Program statements are always yielded to the ordinary extractors (no change for plain files); only module-pattern work stops when the budget is spent.
- Caps are real and pinned: scope depth 4 (`iter_module_scopes`, tested at depth+2), node budget 100,000 shared by scopes, members and nested statements (tested with 40,000 sibling IIFEs and a 100,500-statement file), members 1,000 (tested with 5,000), symbols 10,000 (tested with 10,500), name length 256 (tested). Cap hit returns what it has, no exception, no `parse_error`.
- Duplicate names: new-path symbols are first-wins through `_SymbolLedger` (amortized linear, the `[self._functions:]` slices do not rescan). Gap for ordinary in-scope declarations: P30-2.
- Hostile cost not covered by a test and not bounded by the caps: P30-1.
- Partial parse: syntax errors inside an IIFE or object keep outside symbols (tested); edge crash P30-3.
- No eval, file read, network or new dependency. Names go only through parameterised `insert_symbol`.

## 3. Point 2: `is_js_auto_excluded` trust boundary - PASS

- Hard rules (`node_modules`, `.via`, `.git`, test-named files) are checked before and independent of roots and `explicit` in all three layers: `_is_javascript_production_path` (any path part, `.test.` / `.spec.` in the name), `coverage_js_import._excluded_by_location` and `resolve_covered_file` (raw and realpath segments), and `validate_source_root` (`_FORBIDDEN_SEGMENTS` is now an alias of `ALWAYS_EXCLUDED_SEGMENTS`, same three values). Tests `test_hard_rules_hold_under_any_explicit_root` (importer) and `test_explicit_roots_never_bypass_the_hard_rules` (report) pin it.
- `agents` is matched on the first segment only and only with more than one segment, so `src/agents/x.js` stays measured and a file literally named `agents` is not caught. A `.` segment is treated as hidden (fail closed); `..` is not, but callers pass normalized index paths or realpath-derived `rel`, and `check_coverage_path` rejects `.` / `..` / absolute / backslash / drive paths before any filesystem access.
- No path traversal or symlink weakening: `resolve_covered_file` still resolves with `realpath`, requires `commonpath` inside the project, applies exclusions to the resolved `rel`, and `lstat`-checks for a regular file under the size cap. None of that changed. A symlink named like an allowed dir that points into `agents/` is classified by its real location.
- Fail-open note, pre-existing and not widened: hard-rule and agent-folder matching is case-sensitive, so `Node_Modules` on a case-insensitive filesystem is not matched (the realpath still must stay inside the project and be a regular file under the size cap).
- Test discrimination: `test_hard_rules_*` pin pre-existing behaviour and pass on old code (they are regression guards). The new-behaviour rows (`agents/`, harness basename, `htmlcov` etc. in `is_js_source_file`, the importer and the report) fail on old code: the old predicates only knew `JS_NON_SOURCE_DIRS` and hidden dirs, and the old `_compute_symbol_safety_net` had no `explicit` argument.

## 4. Point 3: untrusted `roots` / `explicit` in the report payload - PASS (P30-4 Info)

`normalize_run_info` / `_clean_roots` as described in P30-4. `roots` and `explicit` only flow into `_compute_symbol_safety_net` and the adapter as filters; the payload entry (`_language_entry`) carries neither, so there is nothing to escape in `report.js`. A crafted root can only narrow or widen which index rows are summed, never read a file, and cannot lift the hard rules. Tests: `test_javascript_roots_and_explicit_are_cleaned`, `test_missing_or_hostile_javascript_scope_degrades_without_raising`, `test_the_roots_list_is_bounded_and_python_entries_are_unchanged`.

## 5. Point 4: untrusted file and symbol names - PASS

- The new `Note: skipped N JS file(s) in agent folders (agents/); ...` interpolates only an integer counted from the index (bounded by `INDEX_ROW_LIMIT`); the rest is a constant. No file name reaches it.
- Symbol names come from identifier text, capped at 256 characters in the walker and stored through the parameterised `insert_symbol`. tree-sitter-javascript accepts a permissive identifier alphabet (for example bidi and C1 control code points), so names may carry them; that is not new (function names already could) and the control is unchanged: `safe_display` (escapes Cc, Cf, Zl, Zp, Cs, Co, Cn) on terminal output and DOM text-only rendering in the report. The new entity names (`module.exports`, `default`, object names) go through the same paths.
- Object-literal members are restricted to `property_identifier` keys; computed and string keys are skipped.

## 6. Scans (2026-12-17)

- `bobp make security` (bandit): exit 0, 0 issues at all severities and confidences, 0 files skipped.
- `bobp make security-scan-js`: exit 0. A concurrent `make test-coverage` by another persona overwrote the shared `build/build.out` mid-run, so I re-ran the target's own command (`node scripts/security-scan-js.mjs`): **17 files, 56 findings (0 errors, 56 warnings, 2 suppressed inline), unchanged** from the 56 baseline. No JS file was touched by these commits, so this is expected.
- Language gaps: none new. The Python change is covered by bandit; JS SAST covers only repo `.js/.mjs` (the new code is Python).

## 7. Test requests

- @Trin / @Neo (P30-1): one parser test each, with a time bound under 10 s, using `parse`: (a) an IIFE whose function body has 100,000 statements; (b) 5,000 IIFE statements, each a call with 1,000 function arguments; (c) 1,500 `const o = {` statements with 1,000 non-function members each. These fail (or crawl) today under the cost model and must pass after the cursor fix.
- @Trin (P30-2): two IIFEs declaring the same function name give one symbol row and the first body's range (parser and `js_body_ranges` agree).
- @Trin (P30-7): time bounds on the two no-recursion tests.

## 8. Gate status

NOT CLEARED on P30-1. Re-gate on the fix diff: verify the iterator replaces all four index loops, the three cost tests pass, the P30-2 duplicate test, then re-run `bobp make security` and `bobp make security-scan-js`. P30-3 to P30-7 do not block.

---

# Re-gate 1: fix diff `ecc2d3b` (code and tests) and `e11fac1` (notes)

**Date**: 2026-12-17 | **Method**: read the diff, `agents/neo/JS_FALSE_POSITIVES_FIX2.md` and the committed tests; ran only committed tests (`test_js_scopes_cost.py` 22 passed, `test_indexing_parser_versions.py` 16 passed) and the two scans. No ad-hoc probes.

**Verdict: CLEARED. No blocking findings.** P30-1 and P30-2 are fixed in the code; P30-3, P30-4, P30-6, P30-7 fixed. Three new Info items, none blocking. P30-5 stays Info and does not block.

## 1. P30-1 (Medium): FIXED
- `_js_scopes._named_children(node, limit)` is the only way the walker reads children: one `TreeCursor`, `goto_first_child` / `goto_next_sibling`, lazy (a generator), stops at `limit` named children or `2*limit+2` siblings. Grep of the module: no `named_child(`, `.child(`, `named_child_count` or `named_children` left; all ten loops (`_first_named`, `_candidate_expressions`, `_scope_bodies` arguments, scope bodies, `_object_members`, `_has_function_member`, `_nested` statements and declarators, `_describe_declaration`) go through it. The scope work list now holds the generators, so a body is not materialised either.
- Remaining materialisation, judged not a finding: `iter_module_scopes` starts from `root_node.children` (one linear list of the program's statements, the same call the 15 other `javascript_parser` loops make; the 100k-top-level-statement bounds test covers it). `js_body_ranges._function_body_range` / `_class_ranges` / `_variable_declaration_ranges` use `named_children` once per function or class body; these are linear, the descriptors only reach one nesting level, so the total is about twice the file size under the 10 MiB cap. All pre-date this task.
- The caps still bound work: the visit cap (2*limit+2) is at most 200,002 siblings per scope body and 2,002 per argument list or object. When anonymous tokens crowd out named children the iterator stops early, which can only drop symbols (safe direction).
- Cost tests as guards: Neo's measurement says the old code was not quadratic on this tree-sitter, so the tests pass before and after and cannot show the fix on this box. They are still meaningful, with a limit: bound = 6x the bare grammar parse of the same bytes + 5 s. A quadratic `named_child(i)` on the 100,000-statement bodies (about 5 x 10^9 sibling steps) would blow past 5 s, so those two tests would catch a library or code that goes quadratic. The 600 x 1,000-argument and 300 x 1,000-member shapes (about 3 x 10^8 steps) would stay under the 5 s floor even if quadratic, so those are smoke tests only. The discriminating guards for the fix itself are the iterator tests (order, cap, equality with `named_children` for every node of a sample tree) and `test_no_index_access_is_left_in_the_walker`. Acceptable.

## 2. P30-2 (Low): FIXED, parser and `js_body_ranges` agree
- Parser: `_extract_scope_statement` extracts into a scratch `ParseResult` and appends only what `ledger.claim` accepts. The ledger lazily absorbs everything already in `result` (the whole program scope is emitted before any IIFE body, because the walk is breadth first), so a top-level name wins over an IIFE name, and the first IIFE wins over later ones. Duplicate classes are dropped whole (methods live inside the `ClassEntity`), so no orphan method rows. Scratch allocation happens only for function, class and variable declarations, bounded by the node budget. The ledger slices are incremental, so the cost stays linear (5,000 duplicates give one row, tested).
- `js_body_ranges._claim`: first wins inside module scopes, program scope unchanged (duplicates still merge, same as before and as the parser). Keys match the parser's `(kind, name, parent)`; the within-statement order (ordinary declaration, then descriptors) is the same on both sides, so a `var init = function` descriptor and a later `function init` in another IIFE drop the same one. The over-attribution that caused P30-2 (merged `(min, max)` range credited to `init`) is gone for scoped names. Tests: two IIFEs, arrow consts, classes, top-level-first, and the unchanged top-level duplicate case.

## 3. P30-3, P30-4, P30-6, P30-7: FIXED
`_nested_declarator` returns None on a missing name node (tested with a stub and three error-recovered sources); `explicit` is `info.get('explicit') is True` (tests for `"false"`, `1`, `[True]`); the materialising slices are gone with P30-1; both no-recursion tests carry a `time.monotonic()` 10 s bound.

## 4. D1 `symbol_version` stamp (`via/services/indexing.py`, `base.py`): PASS, one Info
- Where it comes from: the parsers' class attribute (`ParserABC.symbol_version`, default 1; JavaScript 2). Nothing from a scanned file, the command line or the network feeds it. `_parser_versions` keys it by `language_name` (max across parsers), so the stamp has a fixed key set.
- Where it is stored: the existing `metadata` table under `parser_versions`, written with the parameterised `set_metadata` **inside the index transaction** (after the file loop, before `commit_transaction`); a crash, `KeyboardInterrupt` or an exception that reaches the outer `except` rolls back the rows and the stamp together, so an interrupted re-parse is retried on the next run. `set_metadata` defers its commit while the transaction is open (same pattern as `parse_warnings`).
- Migration: no stamp, an unparseable stamp, or a non-dict stamp reads as `{}`, and a missing language reads as version 1 (`BASELINE_SYMBOL_VERSION`). So Python (version 1) is untouched and JS (2) re-parses once; the next run is stamped and skips again. Any difference, up or down, re-parses (downgrade tested), so an old `via` binary on a newer index also converges. Tests cover unstamped, unreadable (`stored` parametrised), force, only-that-language, and a real old-index-gains-symbols scenario.
- Untrusted input cannot set or lower it: the only writer is `index()` and it writes the current code versions. The one way to influence the stored value is a planted `.via/index.db` (the directory is in `.gitignore`, so a clone does not carry one); with that access an attacker already owns the index, and the effect of a forged stamp is a skipped re-parse of stale rows, not code execution. `json.loads` of a deeply nested forged value can raise `RecursionError`, which is not in the `(ValueError, TypeError)` catch; the existing `parse_warnings` read has the identical gap and the same trust level, so this is not new exposure (Info P30-9).
- Failure mid re-parse: per-file exceptions are caught in the loop (`failed_files`), the loop continues, and the stamp is then written, so a file whose re-parse raised keeps its old rows until its mtime changes or `via index --force` runs (Info P30-8). It is not security-relevant (the file's own hostile input only affects that file's symbols) and Neo documented it.

## 5. 400k-call test: PASS
It now counts `helpers.get` probes through a `_Scope` subclass and asserts `0 < probes <= MAX_HELPER_HOPS + cap` (the single memoised walk), where a per-call lookup would be 400,000. It discriminates a missing memo and no longer depends on wall time or memory pressure. The 10,000-deep variant keeps its own time bound.

## 6. P30-5 (Vitest-include roots not explicit): does not block
Functional, not security. The hard rules (`node_modules`, `.via`, `.git`, test files) hold under any root, `agents/` is only hidden from the report (never read or executed), and the failure direction is that the report omits agent-folder files the importer recorded, with the `Note: skipped N JS file(s) in agent folders` line stating how many. Morpheus decides between marking include-derived roots explicit (needs origin threaded from `resolve_import_roots`) and documenting the narrowing.

## 7. New Info items (none block)
| ID | Where | Note | Owner |
|---|---|---|---|
| P30-8 | `indexing.index` | The language stamp advances even when a file of that language failed during the re-parse, leaving that file stale until it changes or `--force`. Suggest: keep the old stamp for a language with `failed_files > 0` (small change, retry next run). | @Neo |
| P30-9 | `_languages_to_reparse` | `json.loads` catch is `(ValueError, TypeError)`; `RecursionError` from a planted deeply nested stamp would abort `via index` (same as the existing `parse_warnings` read, planted-DB only). Optional: catch `RecursionError` in both reads. | @Neo |
| P30-10 | `test_no_index_access_is_left_in_the_walker` | Textual check for `named_child(` only; a future `.child(i)` or `named_child_count` loop would pass it. Optional: also reject `.child(` and `_count` in loop headers. | @Trin |

## 8. Scans (2026-12-17, nothing else running)
- `bobp make security`: exit 0, 0 issues at all severities and confidences, 0 files skipped (19,945 LOC).
- `bobp make security-scan-js`: exit 0, 17 files, 56 findings (0 errors, 56 warnings, 2 suppressed inline), unchanged from baseline; no JS file changed in `ecc2d3b` or `e11fac1`.
- Language gaps: none. The changed code is Python (bandit); JS SAST covers the repo's own `.js/.mjs` only.

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 17 files, 56 findings (0 new, 56 benign baseline)
security gate (JS false-positives): No blocking findings
Severity: Info | Verdict: No blocking findings | Owner: @Neo (P30-8, P30-9 optional), @Trin (P30-10 optional), @Morpheus (P30-5)
