# report.test.js restructure (D2, user decision: restructure the tests, do not touch flagging/overlap logic)

Author: Trin | Date: 2026-12-17 | Scope: tests/js/report.test.js only. Not touched: report flagging/overlap logic, report output, report.js (Neo owns the seam below).

## Before (from the dogfood report `coverage/via-test-quality-report.html`, run 2026-12-17 16:17, 3232 tests)
| Metric | Before |
|---|---|
| `it(` in report.test.js | 77 (report data has 78 rows for the file; one row is not explained by the source, noted) |
| Tests that call `initReport` (via `render()`) | 68 (69 with coverage rows: every test with >= 47 covered symbols) |
| Tests that call no report symbol of note | 9 (pure helpers, `own`, `isFlagged` rule) |
| Covered symbols per initReport test | 47 .. 64, 68 of 69 cover the same 48-56 |
| Flagged | 20, all `slow + overlap`, all SUB 100% in the old audit; 0 `slow + 0 cov` |
| Slow (>= 0.1 s) | 20 |

## Why a seam is needed
`initReport(DATA, doc, win)` renders the whole page in its body (`renderHeader(); renderBanners(); renderFooter(); renderAll();`), and every nested render function is private. A test can therefore only reach `renderKpis`, `emptyMessage`, `signalBadges`, ... by rendering everything, so all 68 tests cover the same symbols. Test-side tricks cannot change that. The smallest additive change is a way to construct without the first render and to call the units one by one.

## Seam request to @Neo (additive only; no behaviour change when the new argument is omitted)
In `via/data/report/report.js`:

1. `initReport(DATA, doc, win, opts)`: new optional 4th parameter. When `opts && opts.deferRender === true`, skip the final four calls (`renderHeader(); renderBanners(); renderFooter(); renderAll();`) and still wire every listener exactly as today. Omitted `opts` = unchanged behaviour (template.html and e2e keep calling it with three arguments).
2. The return value gains one property `units`, an object holding the existing nested functions, by these exact names:
   `renderHeader, renderBanners, renderFooter, renderFilterButtons, renderKpis, renderTests, renderOverlapNotes, renderComparison, renderRegressions, renderFiles, renderSafetyNet, renderScatter (= scatter.build), renderLookup (= lookup.render), announce, testsLabel, emptyMessage, filteredRows, signalBadges, testRow, card, langCards`.
   Existing return members (`state`, `setLang`, `renderAll`) unchanged.
3. `root.ViaReport` gains the module-level pure members: `builders, FLAG_META, SMELL_META, num, signed, reasonText`.

No other change. No rename, no move of code. Pattern: same as the existing `root.ViaReport` export of pure helpers "unit-tested".

## Restructure plan (all 77 existing behaviours kept)
- Unit tests mount with `{ deferRender: true }`, set `state` directly, and call only the unit under test (`units.renderKpis()`, `units.emptyMessage()`, `units.testRow(t)`, ...). Handlers that only call `renderTests` (chips, search, sort, scatter dot click) also stay unit-level.
- Only `setLang` (language button click, `hashchange`, `Clear filters`) calls `renderAll`, so those are the integration tests (full render, clearly named `integration:`): language buttons wiring, one click reaches every section, `hashchange`, hostile hash on a whole page, hostile payload whole page (no img/script/onerror), no hrefs anywhere, legacy payload, `Clear filters`, default construction renders every section.
- Split multi-unit tests per unit (stale banner/card/rows, source scope header vs cards, regressions banner vs comparison meta vs card, hostile text per output sink).
- New distinct assertions for units that had none: `builders` (inert text, null/false skipped, nested arrays, SVG namespace), `num`/`signed`/`reasonText`, `SMELL_META`/`FLAG_META` tables vs `signalBadges`, `card`, `langCards`, `filteredRows` (flag filters, search, sort), `testsLabel`, `announce`, `emptyMessage` branches.

## Status log
- Seam requested: see CHAT (Trin -> Neo). Draft tests wait in the session scratchpad until Neo's commit lands; nothing in the repo test tree is changed before then, so `bobp make test-js` stays green.
- 2026-12-17 continuation: Neo seam `1f1aa36` landed with three seam regressions. Restructured the original 77 tests in place, preserving every behavioral assertion; nine are explicitly named `integration:` and retain full rendering/event wiring. The remaining tests construct with `deferRender` and invoke only their named renderer/helper units. Language-specific unit checks set the view state directly; the integration cases retain real language-button/hash/focus/clear behavior.
- Added nine focused helper tests for numeric/reason formatting, inert DOM/SVG construction, one KPI card, language-card data, row filtering/search/sort, announcement/test labels, empty-message selection, and status/smell/hostile-row construction. Source test count is now **86**; JS suite total **218** (including Neo's three seam regressions). All 77 original behaviors passed after restructuring, before the nine helper tests were added, and all 218 passed after them.
- Each jsdom window is closed in `afterEach`; test isolation no longer leaves report windows alive for later tests. No production source, flagging rule, overlap algorithm, or threshold changed in this refactor.
- `bobp make test-js`: **218 passed**. `bobp make lint`: **PASS**, Bandit zero issues.
- Broad browser attempt was interrupted after repeated timeouts. The scoped run with selector commit `0d602d8`, using `bobp make test-e2e 'E2E_ARGS=tests/e2e/report.spec.js --workers=1'`, finished with seven Chromium launch timeouts. Report assertions did not run. Logs: `build/report-e2e-interrupted.out` and `build/report-e2e-scoped.out`.
- The final `bobp make test-coverage` ended at 44% during command service interruptions without generating a report. Two parser bounds tests were marked failed without tracebacks. Both passed on a focused rerun. The incomplete run log is preserved at `build/js-followup-coverage-incomplete.out`. The before metrics above remain the last completed measurements.
