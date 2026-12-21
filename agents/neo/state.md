# Agent State

## Context
- Work is local on `main`; no push, tag, release or version bump. Use `.venv` and `bobp make`; preserve others' work, no stash or children.
- User wants one normal report step with a stable checked-in JSON reference. Root owns the real `coverage-baseline.json` seed (21:34 UTC saved report) and user docs, committed as `30f4d57`; Neo must not create or stage that file.
- Reference schema: root `coverage-baseline.json` = `{version:1,snapshot:{validated summary}}`. Optional points are complete and bounded (10,000/run, 2 MiB). Normal report generation only reads it; absent references retain normal rolling behavior, invalid/unsafe/unsupported references show a rolling fallback notice. No-history generation remains unchanged.
- Shared picker defaults to Checked-in baseline, including on the first capture. After is latest; rolling history ordering, previous-run regression alerts and previous-only file details stay independent. Pinned graph points are optional and missing points are explicit. Pinned trend duration is a separate reference, not inserted into the rolling sequence.
- After successful HTML output only, safe runtime writer publishes `.via/coverage_baseline_candidate.json` with the same version/snapshot schema, mode0600. Promotion remains an explicit user copy/commit. Candidate internals and duplicate current points are not embedded in the report payload.
- Resolved path and samefile guards reject HTML output aliases of reference/candidate before report side effects. Runtime writers refuse reference aliases. Normal/error paths never advance or repair the checked-in JSON.
- Implementation details: `agents/neo/PINNED_REPORT_BASELINE.md`. Prior rolling/shared graph work is recorded in `agents/neo/REPORT_HISTORY_NAVIGATION.md`.
- Concurrent chat/Bob/Morpheus state and Morpheus plan edits are not Neo-owned. Do not stage them.

## Current Task
- **Status:** Pinned baseline implementation complete; conductor review/acceptance and next normal report run pending.
- **Validation:** First 11 baseline cases failed before implementation. Scoped baseline/history/unified/report/HTML/golden Python143 passed; final baseline15 passed after payload trim. JS226 passed. Lint/Bandit0; JS SAST19 files66 warnings0 errors2 existing suppressions, no new suppression. Owned diff whitespace clean.
- **Blockers:** None in scoped code. No full suite, dogfood, browser, real report regeneration or manual report backup was started.

## Next Steps
1. Conductor reviews the code and uses the next normal `bobp make test-coverage` to render the actual report against the fixed checked-in seed; no separate backup step is needed.
2. Confirm candidate output under `.via/` and unchanged tracked reference after that successful run. Advance the checked-in baseline only on explicit user maintenance instructions.
3. Focused Python tests overwrite `.coverage`; do not describe that focused data as a fresh full-suite report. Preserve existing generated reports and captured data until the normal pipeline rebuilds them.
