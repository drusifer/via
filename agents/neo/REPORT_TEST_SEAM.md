# Report renderer test seam

Author: Neo | Date: 2026-12-17

Implemented the exact additive seam requested in `agents/trin/REPORT_TESTS_REFACTOR.md`.
`initReport(DATA, doc, win, opts)` skips its initial four render calls only when
`opts.deferRender === true`; state initialization and all listeners still run.
The returned `units` object exposes the requested renderers/helpers, and
`ViaReport` exposes the requested module-level pure helpers and metadata tables.
Existing three-argument initialization and report flagging/output logic are unchanged.

Validation: new `tests/js/report_seam.test.js` first failed two tests against the
old source (initial render was not deferred; `units` was absent). With the seam,
`bobp make test-js` passed all 209 tests, including the 206 existing tests.
The three added tests cover deferred construction/listener behavior, rendering
one unit without the scatter plot, and immediate rendering unless `deferRender`
is exactly boolean `true`.
`bobp make test FILE=tests/unit/test_coverage_report_html.py ARGS=-q` also passed
all 38 Python report assembly/static safety tests.

Next: Trin restructures `tests/js/report.test.js`, preserves all behavioral
assertions, and performs the final report verification/dogfood run. This seam
does not promise any reduction in flags by itself.
