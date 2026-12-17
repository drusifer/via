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
