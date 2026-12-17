# Sprint 29 Phase 4: N1, N2, N4 fixes (Neo)

Code: via/data/report/report.js. Tests: tests/js/report.test.js (new describe block + noFlaggedText literals), tests/js/report_payload.js (mixed total_tests 6 -> 5 so total + 1 uncounted skipped = All (6)), tests/e2e/report.spec.js (healthy Python-only report).

- N1: `noFlaggedText(label, n)` exported; emptyMessage() returns it with clear:false when `!state.q && state.flag === 'flagged'` (after the two languageEmptyText branches). Every other empty case keeps noMatchText + Clear filters.
- N2: overlap note tail restored: `... before deleting — high overlap with distinct assertions is a fixture-sharing candidate.`
- N3: no change.
- N4: `testsLabel()` used by header (gen-meta) and blended line: `13 tests (1 skipped)` only when skipped tests of a not-counted language (JS) exist; Python-only unchanged.

Literals for Smith:
1. `No tests flagged. Select All Tests to see all 2 tests.` (also `No Python tests flagged. Select All Tests to see all 2 Python tests.`, `... see the 1 test.`)
2. Overlap note ends `Check Asserts & the named faster neighbor before deleting — high overlap with distinct assertions is a fixture-sharing candidate.`
3. Header `... • 5 tests (1 skipped) • ...` with filter chip `All (6)`
4. Blended line `All languages (blended): 5 tests (1 skipped) • ...`

Verification: bobp make test-js 203 pass; make test 2416 passed 2 skipped; make test-e2e 35 passed (first run, no flakes); make security green; make security-scan-js 56 warnings, 0 errors (identical on baseline); lint clean.
