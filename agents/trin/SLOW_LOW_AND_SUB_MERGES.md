# Slow + Low first, then verified scenario merges

Author: Trin | Date: 2026-12-20 | Code baseline: `a3a91cb`

Applied the report's embedded Agent Instructions (matching
`via/data/report/template.html`): inspect delays/setup/I/O, prefer cheaper
equivalents without mocking away real boundaries, distinguish setup attribution,
then compare named neighbors' fixture state, actions and assertions before
merging. No new tests, production changes, threshold tuning, browser run or full
dogfood. The saved report remains **2026-12-20 20:49 UTC**, 3,257 rows, 140 flags
and zero failures; it predates the shared graph-picker fix and these test edits.

All before/after commands used the same environment and existing `bobp make`
targets serially, without a TMPDIR override. Python timing includes the project's
normal `--cov=via` instrumentation; `--durations=0` separates setup/call/teardown.
This is targeted before/after evidence, not a refreshed report or full-suite
benchmark. Report observations alone were not treated as controlled timings.

## Slow + Low, descending reported time

| Report-selected item | Current baseline / result | Decision and contract retained |
|---|---|---|
| Real-index intensity UAT, reported 12.5255s | Four existing real-index acceptance checks passed in 14.31s. First setup **12.79s**, intensity call **0.06s**; docstring call 0.02s, LOC call 0.01s, final teardown 0.02s. | Retained unchanged. The shared fixture starts one real WebServer and fetches the real hierarchy once. Ground-truth DB/source assertions and a real symbol-detail request stay. Moving the fetch merely to improve attribution would not eliminate its cost; mocking or shrinking the real index would change the acceptance boundary. |
| CSS pressed contrast / clipped focus ring, reported 9.6490 / 9.5936s | Exact two-case baseline: **2 passed, 21.08s**, call phases **9.85 / 9.80s**. After: **2 passed, 1.64s**; all call/setup/teardown phases below 0.005s. | Isolated `<style>` contents and parsed rules/declarations once at test-module import. The old unanchored regex repeatedly scanned the unmatched trailing HTML. Ordered rules, grouped selectors, comment removal and later-declaration-wins behavior remain; every lookup returns a fresh merged dict. All four original assertions and both test methods are unchanged. Whole pytest elapsed includes the new one-time parsing, so work was removed rather than hidden in setup. |
| Real 100,000-row import, reported 8.7274s | Before **1 passed, 10.24s**, call **8.58s**; after **1 passed, 10.04s**, call **8.30s**. | Retained all 100,000 unique records, real artifact parsing, importer transaction and exit-code check. Cardinality now uses `COUNT(*) WHERE language='javascript'` instead of transferring/filtering/materializing all status rows. `test_runs.test_id` is a primary key, so this matches the old filtered dictionary length. Modest single-run timing difference; **no robust speedup claim** for the import itself. |
| Wide IIFE argument guards, reported 7.3004 / 4.0187s | Source-reviewed; not retimed because unchanged. | Retained 1,000-wide argument cases and repeated statements, relative bare-grammar-parse bound, five-second floor and separate parser/range entry points. Smaller repeats could weaken the cost guard; no proven equivalent reduction. |
| Deep JSX/TSX, reported 6.8400 / 6.7983s | Source-reviewed; not retimed because unchanged. | Retained 5,000 and 50,000 depth parameters and JS/JSX/TSX/TS grammar variants. Grammar-dependent extreme depth is the condition, not duplicate assertion coverage. |
| 100,500-statement parser budget crossing, reported 6.5702s | Source-reviewed; not retimed because unchanged. | Retained the actual 100,000-node-budget crossing with head/tail survival and late-symbol exclusion. Lowering a production cap or input size would change the edge being guarded. |

No fixed sleep was removed from these targets: the dominant safe opportunity
was repeated test-helper parsing. The real-index boundary and deliberate stress
fixtures remain independent and unchanged.

## Verified scenario merges

### Real mixed Python/JS pipeline

`test_real_mixed_run_captures_javascript_and_keeps_python` used `_mixed`, which
copies the `mixed` fixture and links Vitest in `web/`. The richer importer case
does exactly those two setup operations and calls the same `run_pipeline` with
the same pytest arguments and an explicit temporary HTML output. Only the output
basename differed; neither test exercised a basename-dependent branch.

Moved the matrix case's six observations into
`test_real_mixed_run_keeps_python_data_intact`, sharing the common successful
return assertion: six progress stages, 11 imported JS tests, the deliberate-JS-
failure notice, real worker artifacts and the output file. Kept every importer
status/language/edge/symbol observation. Crucially, the **second Python-only run
and its assertion that JS rows remain unchanged are retained**. Capture stdout
before that second action so its stages cannot satisfy the initial-run checks.

This removes one duplicate mixed capture; it does not remove either distinct
action. Before: **2 passed in 6.28s**, call phases **2.59 + 1.83s**. After:
**1 passed in 4.47s**, richer case call **2.59s**. Aggregate covered
statement/branch totals in the two logs match; explicit assertion preservation
is the primary contract evidence. Four pre-existing sqlite ResourceWarnings
appeared in the baseline; none appeared after, but no warning fix is claimed.

Signal accuracy: this pair is **not literally SUB in the 20:49 report**. The
importer row is `slow-overlap` (2.5018s) and names the matrix case; the matrix row
is `slow-0uniq` (1.7057s). Both have `subsumed=false`. Source equivalence and the
user-approved merge scope justify the merge, not a false SUB claim.

### DOM loading state

The report's literal SUB row `showLoading > makes #loading visible` names
`hides #initial-state, #empty-state and #error-state` as its faster peer.
Merged those two existing methods into one transition with explicit initial
state: loader hidden, prior state panels visible, then one `showLoading()`.
All four original visibility assertions remain. The separate stale result-list,
table/diagram and result-count scenarios retain their own fixtures/checks.
No shared response snapshot or prefetch was introduced.

JS baseline: **225 passed in 7.19s**; after: **224 passed in 6.94s**. These are
whole small JS-suite timings, not isolated loading-test benchmarks; no claim is
made about the small wall-time difference. One duplicate fixture/action is
removed. The first case still pays module-import setup, so no claim is made that
its future report flag disappears.

## Commands and retained logs

All Python commands used `source .venv/bin/activate && bobp make test`, the exact
existing node IDs as `FILE`, and `ARGS=-q --durations=0`:

- Real boundary: `tests/uat/test_sprint27_phase2_cycle1_uat.py::TestCycle1RealIndexCrossCheck`.
- CSS pair: both original `test_the_language_filter_focus_ring_is_drawn_inside_its_clipping_container`
  and `test_the_pressed_language_button_ring_contrasts_with_its_fill` in
  `tests/unit/test_coverage_report_html.py`, unchanged before/after.
- Size stress: `tests/unit/test_coverage_import_js.py::test_a_100k_test_file_imports`, unchanged test identity.
- Merge baseline: importer `test_real_mixed_run_keeps_python_data_intact` plus
  matrix `test_real_mixed_run_captures_javascript_and_keeps_python`; after: importer case only.
- JS before/after: `source .venv/bin/activate && bobp make test-js`.

Ignored logs: `build/slow-low-real-index-baseline-2026-12-20.out`,
`build/slow-low-css-{baseline,after}-2026-12-20.out`,
`build/slow-low-100k-{baseline,after}-2026-12-20.out`,
`build/merge-mixed-{baseline,after}-2026-12-20.out`,
`build/merge-dom-{baseline,after}-2026-12-20.out`.

Owned-path `git diff --check` passes. No parameter cases or distinct behavioral
assertions were removed; two duplicate test methods were collapsed. No report
was overwritten, no post-edit flag counts were inferred, and the user retains
browser validation. Trace annotation does not cover this Codex run.
