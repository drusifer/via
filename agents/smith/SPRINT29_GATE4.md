# Sprint 29 Gate 4 (Smith) - Task 4.4 UX gate of the unified Python + JavaScript report

Date: 2026-12-16. Scope: commits 39c4a91, 7bc285e, e29aa93, 9cf1ada (+ 9664db0 tests).
Method: read-only code and test review (template.html, report.js, coverage_unified.py, coverage_history.py, coverage_run.py report wiring, tests/e2e/report.spec.js and the test names in tests/js and tests/unit). Nothing was executed, so the "real browser" half of this gate rests on the Playwright spec, not on my own run. Trin's Task 4.7 UAT must produce the screenshots.

## Verdict: CHANGES REQUIRED (2 blocking, 8 non-blocking)

The filter, banners, empty states, badges, scope, parse-warning, footer and understatement-note work are good and meet Gate 1 and Gate 2. Two defects make the numbers on the page disagree with each other. Both are small fixes.

## Gate 1 / Gate 2 traceability

| Requirement | Result | Evidence |
|---|---|---|
| Filter: `role="group"` + name, 3 buttons, `aria-pressed`, default All | PASS | template.html `#lang-filter` `aria-label="Filter by language"`; real `<button>`s; `renderFilterButtons` sets `aria-pressed`. |
| Keyboard (Tab, Space/Enter) | PASS | Native buttons; Playwright spec presses Tab, Space and Enter. |
| Counts `All (N) / Python (N) / JS (N)` | PASS | `FILTER_LABEL` + `counts()`. |
| Count change announced | PASS | `#filter-live` (`role=status`, `aria-live=polite`), E2E asserts `Showing 2 tests: Python`. |
| URL hash, allow-listed, restore on reload | PASS | `parseHash` regex plus availability check, unknown or hostile value falls back to All, never reaches the DOM; `replaceState` write; E2E reload and hostile-hash cases. |
| Focus on empty state | PASS | `state.focusEmpty` focuses `#empty-state` (tabindex -1). |
| One global state | PARTIAL | KPIs, audit table, files table, scatter, symbol lookup and safety net follow the filter. The comparison card does not fully (B2). |
| Per-language KPIs by default in All, threshold shown | PASS | One `<section>` per language, each with its own cards, `slow threshold Ns (--slow-threshold[-js])`, and a "blended" line labelled as such. |
| Banners: exact wording, `role=status`, above KPIs, `stale` marker | PASS | `bannerText` gives the three ADR-29-5 forms; E2E asserts the banner sits above `#kpi-grid` and inside the first screen. `stale` badge on KPI heading and on rows. |
| Empty states (a)(b)(c) literal | PASS | `languageEmptyText` and `noMatchText` match the plan text exactly. |
| Language badge text, not colour only | PASS | `PY`/`JS` text with `title` and `aria-label` of the full name. |
| Overlap-within-language note | PASS (placement) | Note sits under the audit table, not on the overlap header. The report has no overlap section header, so this is acceptable. Shown only when more than one language. |
| `Source scope:` header and every card; `source scope changed (was X, now Y)` | PASS | `scopeLine` on header and `card()`; `_scope_change` in coverage_history. Wording differs from the AC12 example (see N7). |
| Safety-net understatement note | PASS | Shown only when JS is in view; lists what is and is not counted. |
| Tool versions footer | PASS | `Tool versions: ...` plus import notes. |
| `Parse warnings: N file(s)` | PASS | Hidden at 0. |
| JS assertions honesty (R9) | PASS | `assertion analysis: not available for JS` on rows and cards, never `0`. |
| JS "symbol coverage" label, V8 explanation | PASS | `Symbol Coverage` card with the n/a line. |
| Python-only report free of filter, banner, JS card | PASS | `#lang-filter-row` hidden when one language; E2E asserts it. Deliberate additions are the `Source scope:` lines (D5). |
| No DOM-injection path | PASS (not my gate) | DOM APIs and `textContent` throughout; Switch owns Task 4.6. |

## Rulings

### 1. Failing pytest test shows FAILED and counts as flagged: APPROVE the behaviour, REJECT the implementation (blocking B1)
Showing a failing test as healthy was the real hazard, so surfacing it is right and I accept the Python behaviour change. It needs a CHANGELOG `Changed` line (N6). The golden-pinned `flag` plus `failed`/`skipped` booleans is a sound way to keep the payload stable.
But the two halves now disagree for Python:
- `_summarize_kpis` counts `flagged_count` as `flag != 'ok'`. A failing Python test keeps flag `ok`, so it is not in the server count. The front end counts it (`isFlagged` uses `t.failed`). The Flagged card shows 1, while the history snapshot, the Before/After "Flagged Tests" row and the card delta all say 0.
- Python skipped tests are not taken out of the averages (`_STATUS_AWARE` is JS only), yet `Suite Duration` prints `N skipped (not counted)`. For Python they are counted in `total_tests`, duration and slow stats. The copy is false for Python.
- The scatter plot colours a failed Python test from `flag`, so it draws a blue "healthy" dot while the table says FAILED. The legend has no entry for failed (N3).
- A Python test that is failed AND `slow-zero` shows only FAILED; the badge replaces the cause (N4).
A skipped Python test with a smell is also counted flagged yet badged SKIPPED, the same mismatch in reverse.

### 2. `symbols[].lang` is an optional 4th element, JS rows only: APPROVE
It keeps the golden test, and `report.js` reads `s[3]` through `safeLang`, so an absent value is Python and a hostile value is Python. Non-blocking (N8): add one test that a consumer of `symbols` outside the report tolerates the longer row (`via/web/api/coverage.py` is the other reader).

### 3. Union-of-test-lines count not built, symbol coverage shipped: APPROVE the substitute for the AC
The union count appears in the plan sentence (ADR line 71), not in any AC. STORY-VIA-289 AC3 needs per-language KPIs, which exist. The shipped JS headline is `Symbol Coverage` with covered/total, the V8 explanation and the understatement note, and an unlabelled union count would have invited comparison with Python's percentage. Reading the capture again would add an untrusted-input surface for a number the page does not need. Accept.
Related, and bigger than the union count: AC4 says JS "line-set comparison uses lines". The shipped JS overlap uses covered production symbols (`overlap_mode: symbols`, shown in the header as `symbols (JavaScript)`). Symbol sets are coarser, so two tests that touch the same function but different lines look identical and will be over-reported as SLOW + OVERLAP. This is disclosed, but tersely. Not blocking for UX, but it needs a recorded decision by Morpheus and Cypher (N2).

### 4. No heatmap, filter applies to KPIs, tables, scatter, symbol lookup, safety net, comparison: APPROVE the omission, REJECT the "comparison" claim (blocking B2)
There is no heatmap in this report, so there is nothing to filter. Update Task 4.3 text, which still lists "heatmap" (N5).
The comparison card is not filtered. Its overall rows (Total Test Duration, Slow Test Time, Flagged Tests, Coverage (Stmt + Branch), Covered Symbols) are blended or Python-primary whichever filter is active, and per-language rows are only added below them:
- `Slow Test Time (≥ <k0.slow_threshold>s)` sums slow time over two different thresholds (0.5 s Python, 0.1 s JS) and labels it with the Python one.
- `Coverage (Stmt + Branch)` is the primary language's number: in the JS filter, or in a JS-only run, it shows JS symbol coverage under a statements-and-branches label, or Python's figure next to JS data.
These are the exact misreadings Gate 1 #4 asked to prevent.

### 5. Large-suite Note timing and rounding: APPROVE with a doc fix (N1)
Before capture when the previous run's count is known and over 500, otherwise right after the first run, printed once. That meets my condition as far as the data allows (a first run cannot know the count). A stale prior count could warn wrongly after a narrowed run. Acceptable. The text the code prints rounds to whole seconds (501 tests gives `4`), which matches the literal recorded in task.md Task 2.4 and is the better choice (7 ms per test is not accurate to 0.1 s). The plan ADR text still says "rounded to 1 decimal". Make the plan say whole seconds.

### 6. Extras: APPROVE both
- `--slow-threshold-js` on `via coverage report`: needed. The cards print `--slow-threshold-js` as the way to change the number, and a report-only run must honour it. `--help` is asserted.
- The pipeline always writes the unified report, including JS-only runs: right, and it removes the two "report does not include JavaScript yet" placeholder notes. Python-only projects get no JS entry (no intent), so R8 holds. Consequence to know about: a JS-only or `--js-only` run shows a `Python: not run (...) - no data` banner and a `Python (0)` button. That is honest (Gate 1 #2) and, for `--js-only`, expected; for a repo that simply has no Python tests it is a little noisy (N9).

## Required changes for Neo

Blocking
1. B1. Make Python failed/skipped consistent. Pick one rule and apply it on the server and the client: either `flagged_count` counts `failed` rows (so history, comparison and card agree), or the front end stops adding `failed` to Flagged. I recommend the first. Fix the skipped copy: either exclude Python skipped tests from the counted rows as JS does (changes the Python numbers, golden-sensitive, so ask Morpheus), or word the text per language (`N skipped`, with "not counted" only when true). Colour failed rows in the scatter by `failed`, not by `flag`. Add a unit test: a Python failing test (and a skipped one) gives the same flagged count in `kpis_by_lang`, the history snapshot, and the jsdom Flagged card.
2. B2. Scope the comparison card to the active filter. When one language is selected, show only that language's rows (duration, slow time with its own threshold, flagged, tests) and its own coverage row labelled `Symbol coverage` for JS or `Coverage (Stmt + Branch)` for Python. In All view keep the blended rows but drop the threshold from the blended slow-time label (or label it per language), and never print JS symbol coverage under the statements-and-branches name. Add a jsdom test for the `javascript` filter and for a JS-only payload.

Non-blocking
- N1. Plan ADR-29-1 A1 / section 4 Note text: change "rounded to 1 decimal" to whole seconds to match the code and task.md.
- N2. Record a decision (Morpheus, Cypher) on AC4: JS overlap uses symbol sets, not lines. Either amend AC4 or add the line-set follow-up to Sprint 30. Make the header text clearer than `symbols (JavaScript)`, for example in the overlap note: "JavaScript overlap compares covered functions, not lines".
- N3. Scatter: in the All view the slow zone uses the smallest threshold (0.1 s), so a 0.2 s Python test with low coverage lands in the red "Slow + Low Coverage" zone but is classed healthy. Draw the zone per language or add a note. Add a `Failed` entry to the legend (FLAG_META already has the colour).
- N4. When a test is failed (or skipped) and also carries a cause flag, show both: `FAILED` plus the cause badge, as smells already do.
- N5. Task 4.3 text in task.md and the plan still says heatmap; correct it so Task 4.7 does not look for one.
- N6. CHANGELOG `Changed`: a failing pytest test now shows FAILED and counts as flagged; the report now reads `Source scope:` and `source scope changed`.
- N7. `Source scope:` wording is `Python: via; JavaScript: src`. AC12 gave `Python via; JS via/web/static` as an example, so this is fine; update the story example to match what shipped so Trin does not assert the old string.
- N8. Add the one-line test that other consumers of `symbols` accept the optional 4th element.
- N9. Consider a quieter Python notice (no filter button, one banner) when Python was not run only because no pytest tests exist in a JS-only project.
- Accessibility carry-over from earlier sprints, now wider because of the new `Lang` column: sortable headers and the clickable symbol rows are mouse-only (no `tabindex`, no `aria-sort`). Backlog item, not part of this gate. Also: with no flagged tests the default view says "No tests match the current filters", which reads as an error on a healthy suite; a "No flagged tests. All N tests look healthy." line would be kinder, but that is not the literal in the plan, so leave it for Cypher to decide.

## What Trin must show in Task 4.7 (real browser, mixed fixture)
Screenshots of: All view; JS-only view; Python view; the `--no-js` banner above the cards; the `node_missing` empty state with focus ring; keyboard focus ring on each filter button at 200% zoom. I will check them against the table above. Do not tick Task 4.4 until B1 and B2 are fixed and I re-check them (diff only).

## Re-check (diff only: e86fd59, 5a5e05d, 2624a15) - Task 4.4

Verdict: **APPROVED**. B1, B2, N3, N4, N6, N8 closed.

Ruling on the deviation: ACCEPTED. `flagged_count` stays pinned at 5 (golden). New additive KPI `flagged_total` = failed, or any quality flag, never skipped; one rule mirrored in `_counts_as_flagged` (server) and `isFlagged` (client). History snapshot, per-language snapshot, comparison row, card and delta all read `flagged_total`, with a fall-back to `flagged_count` for older payloads. This is what I asked for in outcome; the field name is the only difference. Condition: document that `flagged_count` is quality-flag-only and `flagged_total` is what users see (Neo/Oracle, non-blocking).

| Item | Result |
|---|---|
| B1 server/client agree (failed counted, skipped never) | PASS. Tests: failing Python flagged, skipped never; kpis/history/comparison agree; JS total matches flags; jsdom card/chip/table. |
| B1 skipped wording | PASS. "N skipped" for Python, "(not counted)" only for JavaScript. |
| B1 scatter colour | PASS. Failed rows use the failed colour (red); legend has `Failed`. |
| B2 comparison scoped to filter | PASS. Language filter shows only that language's duration, slow time at its own threshold, flagged, tests; coverage row only for the primary language (`Coverage (Stmt + Branch)` Python, `Symbol coverage` JS). All view: slow-time label per language, no single threshold, no JS symbol coverage under the stmt+branch name. Tests for All, JS, Python, JS-only payload, no-previous-results message, single-language unchanged. |
| N3 per-language slow zones, Failed legend | PASS |
| N4 cause badge beside FAILED/SKIPPED | PASS |
| N6 CHANGELOG | PASS |
| N8 symbols 4th element | PASS |

Minor, non-blocking: (a) in a language-filtered comparison the meta line still counts global coverage regressions; (b) Failed (#dc2626) and Slow+0 cov are both red, so distinguish by the legend and the table badge; (c) N1, N2, N5, N7, N9 remain open as documentation/backlog items for Morpheus/Cypher.
I ran no tests (per instruction); relied on Neo's 2389p/2s and npm 187.
