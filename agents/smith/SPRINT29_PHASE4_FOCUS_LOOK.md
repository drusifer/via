# Sprint 29 Phase 4: focus-ring re-look and N1/N4 UX opinion (Smith, 2026-12-17)

Source: agents/trin/sprint29_phase4_screenshots/focus2_{All,Python,JS}_{pressed,unpressed}_200pct.png (viewed), UAT notes in agents/trin/SPRINT29_PHASE4_UAT.md, copy at via/data/report/report.js:94 and :477-484. Nothing executed.

rubric UAT: E2E=S UX=S ACCESS=S REGR=S VERDICT=S  (PASS, non-blocking look; D1 closed)

## Focus ring (6 shots)
- Unpressed (All, Python, JS): complete 2 px blue rectangle on all four sides, inside the button, not clipped. Clear. Blue on white is about 5.7:1 (passes 1.4.11 / 2.4.7).
- Pressed (All, Python, JS): white inset ring on the blue fill, all sides intact, about 5.7:1 against the fill. Distinguishable from pressed-but-unfocused (compare the pressed button in the unpressed shots).
- Minor, no action: the pressed ring is a thin white line with a blue band outside it, so it reads quieter than the unpressed ring; JS pressed sits close to the rounded right edge but stays complete. Acceptable.
- Recommendation: none blocking. Optional polish later: a 3 px ring on pressed buttons.

## N1 (healthy Python-only report: "No tests match the current filters. Clear filters to see all 3 tests." + Clear filters button, no filter active)
UX opinion: defect-grade copy, should fix before release (Low-Medium). The message blames a filter the user never set and offers a button that does nothing useful; it reads as a failure on the best possible outcome (nothing flagged). Describe the state, not a cause.
Recommended behaviour (Cypher to decide wording):
- If no filter, search or flag chip is active and the table is empty: state the fact, no button. E.g. `No tests flagged. All 3 tests look healthy.` (or restore the old neutral `No matching tests.` as the minimum).
- If a search or flag chip is active: keep `No tests match the current filters. Clear filters to see all N tests.` with the button.
- Fix location: report.js emptyMessage() fallback at line 483. Checked: the default state is `flag: 'flagged'` (line 186), so the empty audit table is the default 'flagged' view with nothing flagged, not a user filter. Branch on `!state.q && state.flag === 'flagged' && state.lang === 'all'` (the untouched default) and say `No tests flagged`; offer 'Show all tests' (switch chip to all) instead of 'Clear filters' if a button is wanted. Add a unit test for both branches. Keep the focus/live-region behaviour for the real-filter case.

## N4 (header "13 tests" vs filter "All (14)"; skipped JS test counted only in the filter)
UX opinion: not a blocker, but make the two numbers reconcilable on the first screen. Two sums on one screen that differ by one with the explanation buried in a card sub-line erodes trust in the report.
Options, in preference order:
1. Header reads `13 tests (1 skipped)` when skipped_count > 0, so 13 + 1 = All (14). Smallest change, no new concept.
2. Filter labels count the same population as the KPIs (13), and the skipped test shows only in the table. Cleaner but hides a test from All; I prefer 1.
3. Leave as is: acceptable only if the JS card line stays (`1 skipped (not counted)`); weakest.
Rule of thumb: every count a user can see at the top must either match or carry its delta inline.

## Hand-off
Cypher decides N1 copy and N4 option (and N2/N3). Neo implements after the decision. Smith will do a text-only re-check.
