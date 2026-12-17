# Sprint 30 UAT: JS false positives (module-pattern symbols + auto-scope exclusions)

Author: Trin | Date: 2026-12-17 | Commits under test: 48532e2, de0fe8b (+ f989d66 docs) on main
Plan: `agents/morpheus/JS_FALSE_POSITIVES_PLAN.md` (A1-A11). Neo notes: `agents/neo/JS_FALSE_POSITIVES_IMPL.md`. Baseline: `agents/trin/SPRINT29_DOGFOOD.md`.

## Verdict: CONDITIONAL PASS
- Code behaviour and gates: PASS (A1-A9).
- A10 dogfood: harness/agents scope, Note line, JS symbol coverage and "no slow + 0 cov" all PASS, but the backlog target "JS flagged <= 2" is NOT met (19 -> 22). The 17 false "slow + 0 cov" flags became 20 "slow + overlap" flags (the unsafe direction Morpheus warned about). Reported, not tuned (plan Risk 3).
- One real defect (D1, stale index after a parser upgrade) makes the improvement invisible on an existing index until `via index --force`. Not a blocker for the local commits; fix before release.
- A11 (Switch) is separate and was read-only concurrent; not assessed here.

## Gates run (this session, .venv active, all through `bobp make`)
| Gate | Result |
|---|---|
| `bobp make test` (full, once, after Neo's last edit) | 2978 passed, 1 skipped, 0 failed (187 s). Neo's one-line fix to `test_run_info_reports_a_failed_vitest_run_and_a_good_one` is green in the full suite. |
| `bobp make test-js` | 206 passed (4 files) |
| `bobp make lint` | exit 0 |
| `bobp make test-coverage` (dogfood) | exit 0, run twice (see "Index staleness") |
| Pre-flight | no orphan pytest/vitest processes; stale `/tmp/pytest-of-*` removed first |

## Dogfood: before vs after (second run, after `via index . --force`; see D1)
| Metric | Baseline (Sprint 29, f3dab68) | After (de0fe8b+) | Verdict |
|---|---|---|---|
| JS flagged | 19 (17 slow+0cov, 2 slow+low) | 22 (0 slow+0cov, 20 slow+overlap, 2 slow+low) | NOT met (target <= 2); 0-cov false flags gone, replaced by overlap flags |
| `slow + 0 cov` on report.test.js | 17 | 0 | PASS |
| JS symbol coverage | 38/62 = 61.3% | 98/100 = 98.0% | PASS (target >= 90%) |
| JS uncovered symbols | 24 (22 harness) | 2: `app.js:renderIcicleD3` (67 LOC), `app.js:renderDiagram` (25 LOC): the real gaps from backlog item 4 | PASS |
| JS scope | `agents/trin/sprint29_phase5_screenshots, scripts, via/data/js, via/data/report, via/web/static` | `scripts, via/data/report, via/web/static` | PASS: `agents/` and `via/data/js` gone, `scripts` kept |
| Note line | none | `Note: skipped 1 JS file(s) in agent folders (agents/); use --js-source to measure them` (printed after the Python scope line, before "Auto-detected JS sources") | PASS (the 1 file is `agents/trin/.../shot.mjs`) |
| JS covered-by edges | 462 | 3,881 over 205 tests (report.js tests now attribute to initReport + nested) | expected |
| `.via/test_runs.json` error rows | 9 | 0 (2976 pass, 2 skip, 1 fail) | PASS (F1 fix holds) |
| Failed (report) | 9 | 1: `test_js_test_analyzer_bounds.py::test_four_hundred_thousand_helper_calls_in_a_leaf_at_the_depth_cap_finish_fast`, `elapsed < 60` bound, took 146.8 s (run 1) and 446 s (run 2) | ENVIRONMENT, see below |
| Python coverage | 88.4% (10361 stmts / 1030 miss; 3520 br / 581) | 88.8% (10747 stmts / 1034 miss; 3730 br / 588) | explained: +386 stmts of new production code (`_js_scopes.py` 402 lines etc.), well covered |
| Python symbol coverage | 944/1046 | 995/1096 (101 uncovered, was 102) | explained: +50 symbols (27 in `_js_scopes.py`, rest in touched modules) and see D1 note on index drift |
| Python flagged | 130 (58 smelly, 37 overlap, 32 low, 3 0-uniq) | 133-134 (58 / 35 / 37 / 4) | timing noise (slow-low/overlap move with wall time; smells unchanged at 58) |
| Total tests | 2985 | 3185 (2979 Python + 206 JS) | +194 new Python tests |

Python numbers are not byte-identical but every difference traces to added code/tests or timing noise; the golden test (`test_coverage_report_golden.py`) is green and unedited, so the Python payload shape is unchanged.

### Environmental note on the one failed test (not attributed to Neo)
- Isolated, with the exact dogfood flags (`-p via.pytest_plugin --cov=via --cov-branch --cov-context=test`), the test passes in 20.6 s. With Neo's new module-pattern test files run before it in the same session: 18.7 s, 143 passed. Plain `make test` runs the whole file in 29.7 s.
- During the full dogfood the box was memory-starved: swap 199/199 MB, 3.4 GB of the 4 GB tmpfs `/tmp` in use (each pytest run leaves a ~540 MB `pytest-N` dir; another session's scratchpad holds 1.7 GB), pytest in D state with 82% CPU idle. The report's "biggest per-file runtime changes" table shows `test_js_capture.py` 16.6 s -> 220.5 s in the same run, i.e. the slowdown was not specific to one file. Whole-suite wall time was 337 s (run 1) and 843 s (run 2) against 198 s at baseline.
- Consequence: Python slow share (84-94%), suite duration and "failed 1" in this report are contaminated by the machine, not by the change. A clean-memory re-run is the only way to get a pristine "failed 0"; I did not run a third 5-14 minute pass because the 3 data points above already isolate the cause. Recommendation (Tank/Neo, backlog): a 60 s wall-clock assertion on a 400k-call test is fragile on a Pi class box; assert on a work counter, or widen it. Also `/tmp` hygiene: keep `--basetemp` bounded or lower `tmp_path_retention_count`.

## Index staleness (D1, defect, medium, to Neo)
First dogfood run, before any forced re-index: JS symbols 38/40, JS flagged 21 (20 `slow + 0 cov`), `report.js` had 2 symbols in `.via/index.db`. `via coverage run` step 1 runs `via index .`, which is mtime-based (`indexing.py::_should_index`: `file_info.mtime > existing.mtime`), so a changed parser never re-parses unchanged files. Neo's note ("coverage run does that in step 1") is wrong. After `via index . --force` the same file has 60 symbols (initReport + 40 nested, `builders` + 4 nested, 14 top-level) and the numbers above appear. Forced vs incremental index also differed on Python (1083 vs 1096 symbols, e.g. `FileDiscovery` methods and `_js_body.py` functions missing in the incremental index), so the index was already stale in places on this box.
User impact: anyone upgrading via with an existing `.via/` sees none of the benefit (and none of the scope cleanup is affected, only symbols) until files change or they run `--force`. Request to @Neo (unit-test shaped): store a parser/symbol-extraction version in index metadata (`metadata` table already holds `schema_version`), and when it differs make the next `via index .` treat all files of the affected language as changed; test: index a fixture IIFE file with version N-1 metadata, run incremental index, assert the new symbols appear. Alternative (docs only): CHANGELOG line "run `via index --force` after upgrading". Morpheus to pick.

## D2 (design, medium, to Morpheus/Smith): false `slow + 0 cov` became real-looking `slow + overlap`
All 68-71 report.test.js tests that build the report cover the same 48-56 symbols (every `initReport.*` nested symbol shows exactly 68 covering tests) because each test calls `initReport`, which renders everything. The audit therefore shows 20 JS tests as `SLOW + OVERLAP ... SUB 100%` ("strict subset of a faster test", Uniq 0). They are not redundant (each has 2-15 distinct assertions). This is the unsafe direction: it now reads as "delete candidate" rather than "unknown". The existing mitigations are visible in the page and worked in the browser: footer line "JavaScript overlap compares covered functions, not lines; it can over-report overlap. Check the neighbour before deleting.", the "Never delete a test solely because Unique = 0" playbook step, and the safety-net note. Nothing was tuned. Options for Morpheus (not mine to pick): demote JS overlap flags whose covered set is dominated by one enclosing function, or flag only when the neighbour has the same asserts, or accept and document. Plan target "JS flagged <= 2" cannot be reached by symbol extraction alone for single-entry-point modules.

## Neo's flagged deviations: user-visible impact
1. Variables inside an IIFE are no longer recorded as globals: no regression. Before this change IIFE bodies were not walked at all, so nothing in them was ever indexed (verified: `report.js` has 0 `global` rows before and after). Program-scope globals unchanged. Impact: none vs baseline; closure-private `var`s still not searchable (known limit).
2. Top-level `const o = { m() {} }` becomes an object entity (`class`, subtype `object_literal`) with methods: cannot be exercised on this repo, because no JS file here has such an object (`symbol_subtype='object_literal'` count 0 in the index; JS classes 0, TS classes 15). Web heatmap safety is by code reading: `via/web/api/coverage.py::_drop_redundant_class_rows` drops a `class` row that has `method` rows with the same parent in the same file, so objects with methods do not add a duplicate leaf; their methods appear as leaves under a class node, as in Python. Tests exist (`test_js_module_pattern_linking.py`, parser table). Residual risk: heatmap counts will rise for JS projects that use such objects (intended, CHANGELOG), and an object with function members but none covered shows one extra class-of-methods group. Not defective.
3. Module-pattern functions have no call edges: confirmed as a known gap (plan 1.2). User impact: `via -mg ... --via calls` queries return nothing for functions inside IIFEs (e.g. no callers of `renderHeader`). Backlog item exists in Morpheus' list.
4. Extra observation on the web heatmap (new, low): nested functions are listed as sibling leaves of their parent function, so a module-pattern file is double counted by LOC. `report.js` (1062 physical lines) has leaf LOC sum 1511 (`initReport` 905 plus its 40 nested). The icicle will over-weight such files by up to the nesting share. Only `method` rows are grouped under a parent in `build_coverage_hierarchy`. Suggest: skip the parent's own LOC or group nested functions under it (Neo, small, unit-testable on `build_coverage_hierarchy`). Severity low, JS-module-pattern files only.
5. Not user-visible but worth knowing: after force re-index, 1196 report symbols (was 1123 on the stale index) and symbol-lookup entries use `Parent.child` names.

## Real browser check (Playwright/Chromium against `coverage/via-test-quality-report.html`, no console errors, no network requests)
- JS filter button -> hash `#lang=javascript`, "Showing 206 tests: JS", KPI cards show per-language values with `Source scope: scripts, via/data/report, via/web/static`.
- JS KPI cards: Suite 9 s, Slow 3.8 s (22 slow), Flagged 22 (0 zero, 2 low, 20 overlap), Symbol coverage 98% (98/100 syms), "stmts/branches: n/a (JS)".
- Safety-net section: JS understated note now lists the new symbol kinds (function expression assigned to a const, object-literal method, exports assignment, nested function one level inside an IIFE/UMD) and the not-symbols list; Top 15 uncovered shows exactly `app.js:renderIcicleD3` and `app.js:renderDiagram`.
- Symbol lookup: `renderHeader` -> pill `initReport.renderHeader 68`, summary `via/data/report/report.js:initReport.renderHeader function JS 68 tests, fastest 0.053 s, slowest 0.603 s`; `builders` -> `builders`, `builders.badge/el/kids/svg`; `initReport.` -> 40 matches; `via_vitest_setup` and `agents/` -> 0 matches (excluded).
- Screenshot: scratch only (`.../scratchpad/s30/js_full.png`, `sym_renderHeader.png`); not committed.
- Before/After table compares against the first (stale-index) run, which is why it shows JS flagged 21 -> 22; irrelevant to the baseline comparison above.

## Acceptance
| ID | Result | Evidence |
|---|---|---|
| A1 table rows + negative table | PASS | `test_javascript_parser_module_patterns.py` in full suite |
| A2 caps / adversarial | PASS | same file, green; ran 6.1 s and 2.5 s worst cases under coverage |
| A3 parser/range agreement, linking | PASS | `test_js_module_pattern_linking.py`, SYMBOL_TABLE, green |
| A4 real report.js | PASS | after force index: 60 symbols incl. `initReport`, `parseHash`, `bannerText`, `safeLang`, 40 `initReport.*` |
| A5 one predicate, pinned lists | PASS | suite green; dogfood scope proves discovery + report layers |
| A6 explicit bypass vs hard rules | PASS (tests); not exercised live with `--js-source agents` |
| A7 harness and `agents/` gone, `scripts` kept | PASS | scope string, uncovered list, symbol lookup 0 matches |
| A8 Python unchanged | PASS | golden green; differences explained above |
| A9 full gates | PASS | test 2978p/1s, test-js 206p, lint 0 (security-scan not re-run by me; Neo: exit 0) |
| A10 dogfood | PARTIAL | symbols 98%, 0 `slow+0cov`, scope/Note OK; JS flagged 22 vs target <= 2 (D2); failed 1 environmental |
| A11 Switch | n/a here | concurrent, read only |

## Handoffs
- @Neo: D1 (index version/force reindex, unit test spec above); item 4 (nested LOC double count, unit test on `build_coverage_hierarchy`).
- @Morpheus (with @Smith): D2 decision on JS overlap semantics for single-entry-point modules; fragile wall-clock bound test and `/tmp` retention (to @Tank backlog).
- @Cypher: CHANGELOG should say run `via index --force` after upgrading unless D1 is fixed; add Slice 7 and the two backlog items above.

Generated output (`coverage/`, `.via/`, `build/`) is gitignored and not committed. Nothing pushed, tagged or released.

---

# Re-check after Neo fix round 2 (commits ecc2d3b code, e11fac1 notes; Switch re-gate 5ab2ba4 cleared)

Date 2026-12-17. Scope: verify D1 (stale index after parser upgrade) and re-measure the dogfood. Not touched: tests/js/report.test.js, report flagging logic (user wants this data before deciding on D2).

## Gates
| Gate | Result |
|---|---|
| `bobp make test` | 3025 passed, 1 skipped, exit 0 (213.6 s; was 2978p) |
| `bobp make test-js` | 206 passed, 4 files, exit 0 |
| `bobp make test-coverage` (dogfood, no `--force`) | exit 0, 3232 tests, 160 flagged (report KPI `flagged_total` 159), overlap=branches |

## D1 verification (stale index, no `--force`)
- Honest caveat: the `.via/index.db` that existed at the start was unstamped but NOT stale for report.js: it already held 62 report.js symbols (my own `--force` re-index in the earlier rerun). Dogfooding that file would have proven nothing about D1.
- So I staged a true stale index: exported the pre-module-pattern tree (`git archive 48532e2 via`, scratchpad only, not committed) and ran its `python -m via index /home/drusifer/Projects/via --force`. Result: report.js 2 symbols, JS symbols 897 total, `metadata` table without `parser_versions`.
- Then ran the current tree's `bobp make test-coverage` WITHOUT `--force`. Result: report.js 62 symbols (2 -> 62), JS symbols 957 total, `metadata.parser_versions = {"python": 1, "markdown": 1, "javascript": 2, "dart": 1}` written.
- Idempotence: a second plain `python -m via index .` printed "Files indexed: 0" (864 discovered). The re-parse is one-time.
- report.test.js tests: 77 total, 0 with zero covering symbols, 0 `slow + 0 cov` (min 1 covering symbol, max 56). JS `slow_zero_count` = 0.
- Verdict D1: FIXED. Unit-test claim (`tests/unit/test_indexing_parser_versions.py`) also green in the full suite.

## Dogfood numbers
| Metric | Baseline (pre Sprint 30) | My last rerun (pre D1 fix) | Now |
|---|---|---|---|
| JS flagged | 19 | 22 (2 low + 20 overlap) | 20 (0 zero, 0 low, 20 overlap) |
| JS `slow + 0 cov` | n/a | 0 (after forced re-index) | 0 (no force, from stale index) |
| JS symbol coverage | n/a | 98% (98/100) | 98% (98/100); uncovered `app.js:renderIcicleD3`, `app.js:renderDiagram` |
| JS tests / slow (>0.1 s) / duration | | 206 / 22 / 8.9 s | 206 / 20 / 8.9 s (slow 3.6 s, 40.6%) |
| Python flagged | | 140 | 140 (39 slow+overlap, 38 slow-low, 59 smelly, 4 slow-0uniq; slow_zero 0) |
| Python line / branch coverage | | | 88.9% line (10812 stmts, 1030 miss), 3766 branches (585 miss) |
| Python symbol coverage | | | 91% (1004/1103) |
| Python failed | n/a | 1 (400k test, wall-clock bound under memory starvation) | 0 |
| Python tests / skipped | | | 3026 / 2 |
| `.via/test_runs.json` | | | 3026 rows: 3024 pass, 2 skip, 0 error rows |

Total report: 3232 tests, suite 425 s (previous run 843 s, delta -418 s).

## Failed count and the 400k test
Failed 0 (Python and JS). The 400k-helper-call test (`test_four_hundred_thousand_helper_calls_in_a_leaf_at_the_depth_cap_finish_fast`) passed: 208.5 s under the per-test coverage dogfood (was 446 s in the previous run), flagged `slow-low` (peer overlap 100%). Caveat: it is still 49% of the whole Python suite time under dogfood (208 of 416 s); plain `make test` is unaffected (whole suite 213 s). `test_js_capture.py` went 220 s -> 16 s.

## What is left of the 20 `slow + overlap` flags (all JS, all in tests/js/report.test.js)
- 20 of 77 report.test.js tests are slow (> 0.1 s JS threshold); every one is flagged `slow-overlap`. No other JS file has a slow test (dom 53, utils 50, coverage-view 26 tests: 0 slow).
- Durations 0.101 to 0.587 s, sum 3.62 s; report.test.js total 7.16 s of the 8.91 s JS suite.
- Each covers 48 to 56 symbols, overlap 94.5% to 100%, unique symbols 0 (or 1 in a few). 17 of 20 are a strict subset (`SUB 100%`) of another test; the 3 non-subset are 98.1%, 96.4% and 94.5% overlap.
- They point at only 9 distinct peers (language filter hash restore, no-data banner, stale banner, comparison card follows language filter, filter applies one state to everything, scatter redraw, failing-test-in-Flagged, prototype-safe lookups, JS-ran-no-tests).
- Cause (unchanged from D2): every test calls `initReport(...)`, which renders the whole page, so every test covers the same ~48-56 symbols. This is now true module-pattern symbols, no longer the false `0 cov`.
- Net vs target: JS flagged 20, target was <= 2. Versus the 19 baseline, these are +1 overall but now real findings (overlap) not artifacts. Nothing was tuned or restructured in this run.

## Decision data for D2 (user's call)
Options remain: (a) accept and document that single-entry-point modules flag overlap; (b) restructure report.test.js (split render-everything tests vs per-section tests, sharing a rendered fixture); (c) adjust overlap logic for single-entry modules (flagging code; explicitly not touched here). The flags cost nothing functionally: 0 failures, 3.6 s.

## Acceptance update
| ID | Result |
|---|---|
| D1 | PASS (fixed, verified from a truly stale index) |
| A9 full gates | PASS (test 3025p/1s, test-js 206p) |
| A10 dogfood | PARTIAL: symbols 98%, 0 slow+0cov, failed 0; JS flagged 20 vs target <= 2 (D2 open, user decision) |

Not committed: `.via/`, `coverage/`, `build/` (gitignored). Scratch copy of the old tree lives only in the session scratchpad. Nothing pushed, tagged or released.
