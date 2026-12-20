# Agent State

## Context
- Work is local on `main`; no push, tag, release or version bump is authorized. Use `.venv` and `bobp make`; preserve concurrent work, no stash or child agents.
- User expanded the baseline picker to the duration/coverage graph: one picker above it drives graph Before, comparison metrics and duration trend; After always stays latest. Latest audit, KPIs and symbol lookup remain fixed; regression alerts/per-file details still compare latest with immediate previous.
- `via/commands/coverage_history.py` retains up to 20 lightweight aggregate summaries using the unchanged fingerprint. New summaries get first-recorded UTC dates; legacy/repaired entries keep unknown dates. Optional payload is omitted with fewer than two runs. Scope/threshold caveats and missing/different-kind metrics are explicit.
- Authoritative previous/current alignment gates immediate-previous per-file details and genuine legacy graph fallback. Complete compact graph point arrays are optional: at most 10,000 points/run, 2 MiB total, oldest arrays omitted first. Malformed/oversized arrays are omitted whole. The 16 MiB writer drops optional points before refusing an oversized write, preserving all summaries when existing detailed snapshots fit.
- The graph now resolves selected points dynamically, shows Before after selection, preserves that view during language redraws, and explicitly shows latest when selected graph data is unavailable. Invalid partial detailed snapshots cannot re-enter through the immediate-previous fallback. Graph axis maxima use reductions to avoid large argument lists.
- Agent Instructions now have neutral core triage/fix/verification, SUB/Merge Test Method advice, and labeled pytest/Vitest examples. Existing Copy Instructions includes both.
- Details and validation: `agents/neo/REPORT_HISTORY_NAVIGATION.md`. Earlier seam and test-refactor work is complete; see `agents/neo/REPORT_TEST_SEAM.md` and Trin's records.
- Concurrent conductor/Morpheus changes in chat, Bob/Morpheus state, and Morpheus plan are not Neo-owned. Root owns `docs/specs/test_coverage.md`; do not stage it.

## Current Task
- **Status:** Shared graph/comparison baseline fix committed locally; awaiting conductor review/acceptance.
- **Validation:** Existing-case red reproduction: 2 JS and 4 backend failures. Green: JS225 passed; focused history/mixed/HTML/golden Python90 passed; final affected history/mixed45 passed after partial-data guard. Lint/Bandit passed. JS SAST19 files/68 warnings/0 errors/2 existing suppressions (two new bounded history reads, no new suppression). Owned-path `git diff --check` clean; inherited chat EOF formatting left untouched. No unrelated tests added.
- **Blockers:** None in scoped implementation. Browser/manual acceptance and broader sprint gates remain with the conductor. No full suite, browser or dogfood run was started.

## Next Steps
1. Conductor routes final diff through review and user browser acceptance. Owned fix paths: history backend, report.js/template.html, `tests/unit/test_coverage_history_navigation.py`, `tests/unit/test_coverage_history_mixed.py`, `tests/js/report_history.test.js`, this state and implementation note. Root owns docs/specs.
2. Keep generated report regeneration tied to valid final run data: focused Python tests overwrite `.coverage`; Neo did not regenerate the existing report HTML or claim fresh dogfood metrics.
3. If review identifies a defect, reproduce with a narrow regression and fix only that scope. Otherwise complete documentation/board closeout through the owning personas; no push/release.
