# Sprint 29 Phase 4: Cypher decisions on N1-N4 (2026-12-17)

Scope: copy and small logic fixes in via/data/report/report.js. No Python-side change. Non-blocking for Phase 5 but Neo fixes before release. Smith recommendations adopted for N1 and N4.

## N1 (empty audit table in the untouched default view)  DECISION: describe the state, no button
Rule (in emptyMessage(), AFTER the two existing languageEmptyText branches, BEFORE the noMatchText fallback):
- Condition: `!state.q && state.flag === 'flagged'` (default Flagged chip, no search text).
- Return `{ text: noFlaggedText(label, n), clear: false }` where n = viewTests().length (tests in the current language view) and label = '' for lang 'all', 'Python' for python, 'JS' for javascript (use FILTER_LABEL).
- New exported pure helper `noFlaggedText(label, n)`:
  - label '' : `No tests flagged. Select All Tests to see all ${n} tests.`
  - label set: `No ${label} tests flagged. Select All Tests to see all ${n} ${label} tests.`
  - n === 1 replaces `all 1 tests` with `the 1 test` (label form: `the 1 ${label} test`).
- No Clear filters button (clear:false). `#empty-state` keeps role=status, tabindex=-1 and focus behaviour (state.focusEmpty) unchanged.
- Every other empty case is unchanged: search text or any non-default chip (including `all`, `smelly`, slow-*) keeps `noMatchText(total)` + Clear filters button.
Literal examples:
- mixed/python-only, nothing flagged, 3 tests: `No tests flagged. Select All Tests to see all 3 tests.`
- Python filter, nothing flagged, 3 Python tests: `No Python tests flagged. Select All Tests to see all 3 Python tests.`
- 1 test: `No tests flagged. Select All Tests to see the 1 test.`
Acceptance:
1. Unit (tests/js/report.test.js): noFlaggedText for the five literals above; emptyMessage/render path: default view with zero flagged returns the literal and no `.empty-clear` button; with q set or flag 'smelly'/'all' returns the noMatchText literal with the button; with lang python + flagged + none flagged returns the Python literal.
2. Update the existing expectations that hit the default state (tests/js/report.test.js:196, tests/e2e/report.spec.js:83) only if their state is the untouched default; keep them as-is if they set a search/non-default chip (they should still read `No tests match the current filters. Clear filters to see all 6 tests.`).
3. e2e: healthy Python-only report loads with `#empty-state` text `No tests flagged. Select All Tests to see all N tests.` and zero `Clear filters` buttons.
4. Python-side report tests that assert the old `No matching tests.` do not exist (grep showed none); nothing else changes.

## N2 (Python overlap note lost the fixture-sharing phrase)  DECISION: restore the original sentence tail
Restore the pre-Sprint-29 wording exactly at report.js:550. The suffix becomes:
`' & the named faster neighbor before deleting — high overlap with distinct assertions is a fixture-sharing candidate.'`
Full visible text: `Overlap (<mode>) = highest Jaccard similarity (or strict subset SUB) against a faster test. Check Asserts & the named faster neighbor before deleting — high overlap with distinct assertions is a fixture-sharing candidate.`
(U+2014 em dash, exactly as in the original at coverage_report.py history.) The JS-specific note (JS_OVERLAP_NOTE, line-level caveat) is unchanged and still shows only when JS is in view.
Acceptance: unit test asserts #overlap-note textContent ends with `high overlap with distinct assertions is a fixture-sharing candidate.` for python-only, mixed and JS views; no CHANGELOG line needed (text is back to the shipped wording).

## N3 (symbol lookup `fastest 0.001s • slowest 0.001s`)  DECISION: accept, no change
Visible text is identical to the shipped Python report (old markup: `<count badge> • fastest <b>0.001s</b> • slowest <b>0.001s</b>`); only the bold on the two numbers was dropped, which is not an accessibility or comprehension loss. No code or CHANGELOG change. Optional, low priority, not in this fix.

## N4 (header `13 tests` vs filter `All (14)`)  DECISION: Smith option 1, delta inline
Add a helper `testsLabel()` in report.js:
- uncounted = tests.filter(t => t.skipped && SKIPPED_NOT_COUNTED.indexOf(t.lang) >= 0).length (same population the JS card calls `1 skipped (not counted)`).
- total = Number(k0.total_tests || 0).toLocaleString().
- Returns `${total} tests` when uncounted is 0, else `${total} tests (${uncounted} skipped)`.
Use it in the header (report.js:205, gen-meta) and the blended line (report.js:400) in place of `${total} tests`. Python skipped tests are already inside total_tests, so Python-only reports are byte-identical (no suffix). Invariant: total + uncounted = All filter count (tests.length).
Literals:
- mixed: `Generated <ts> • 13 tests (1 skipped) • <dur>s total • overlap: <modes>` and `All languages (blended): 13 tests (1 skipped) • ...`
- python-only (and JS with no skipped): unchanged `... • 3 tests • ...`
Acceptance: unit test (mixed fixture with one skipped JS test) asserts header contains `13 tests (1 skipped)` and the All chip reads `All (14)`; python-only fixture asserts no `skipped` in #gen-meta; JS card line `1 skipped (not counted)` unchanged.

## Verify and handoff
Neo: tests first (unit in tests/js/report.test.js and the HTML-fixture tests in tests/unit/test_coverage_report_html.py if they pin these strings), `bobp make test-js` / `make test FILE=...`, then `make test-e2e` once. Smith: text-only re-check of the four literals. Do not push or tag.
