# Maintenance Sprint User Stories — Test Cleanup

- **Planning tier** — Tier 2 maintenance
- **Branch** — `main` under the project SDLC
- **Source** — Owner request on 2026-12-21 in `agents/CHAT.md`
- **Status** — Draft for Smith Gate 1

## Goal

Contributors can run the highest-cost low-coverage checks with less avoidable work and retain the regression protection those checks provide. Maintainers can use the coverage report to tell where a test genuinely exercises VIA through a child process and why other rows have no attributable production coverage.

## Assumptions made for the owner

- Use the ten longest-duration rows with the existing `slow-low` flag as the first triage batch. Start with the longest and record a reason for retaining any expensive test that still needs its original workload.
- Use saved `coverage/via-test-quality-report.html` generated 2026-12-21 02:21 UTC as the historical evidence. It contains 3,272 tests, 36 `slow-low` rows totaling 94.8 seconds of recorded test time, zero failures and one skip. It predates the watcher merge. Measure changes against the code immediately before the cleanup under equivalent collection settings and identify differences from the saved report, including the watcher merge.
- Keep the attribution investigation independent of test speedups. Completion depends on evidence that accounts for the historical rows and confirms the behavior of child-process scenarios in scope.

## STORY-VIA-CLEANUP-1 — Reduce the cost of the worst slow + low tests

**As a** VIA contributor, **I want** the highest-cost low-coverage regressions to do less avoidable work **so that** routine checks return sooner and still catch the failures they were written for.

### Acceptance Criteria

1. Given the saved report, when a maintainer reads the triage evidence, they can identify the ten longest `slow-low` test IDs in descending recorded duration, the regression each detects, and a proposed cleanup or evidenced reason to retain the original workload. The starting rows include the real-index intensity cross-check (12.6061s), 100k JS import (8.6433s), and IIFE argument-scaling test (7.1797s).
2. Given comparable runs, when the cleaned checks are measured, at least one targeted regression takes reproducibly less recorded test time. Evidence gives the before and after duration and report flag for every changed case, maps replaced or merged test IDs to the surviving checks, and states the run scope and conditions. Use comparable focused repeats when timing differences are within ordinary run-to-run variation. Retained cases have an explicit disposition.
3. Given a change to a test fixture or assertion, when the original failure condition is deliberately introduced in a focused check, the surviving assertion rejects it. Existing performance boundaries, scale shapes, error paths and real process contracts still have an explicit regression check wherever they formed part of the original oracle.
4. Given the normal VIA report workflow after cleanup, when a maintainer inspects the result, the changed checks pass and the run has no new failures or skips. The evidence reports any observed change to production symbol and Python branch coverage from the affected cases, with a surviving check identified for each previously protected behavior.

## STORY-VIA-CLEANUP-2 — Explain the unclassified rows and verify subprocess attribution

**As a** maintainer using the VIA coverage report, **I want** the unclassified rows accounted for and real CLI child-process coverage traced to its initiating scenario **so that** I can distinguish actionable attribution gaps from tests with no measured product links.

### Acceptance Criteria

1. Given the historical report, when the analysis is reconciled, the inventory accounts for all 287 unclassified test IDs exactly once. It reproduces the reported 285 Python rows with bookkeeping-only coverage, one skipped row and one JavaScript row with no symbol links. The evidence distinguishes tests observing results of a shared subprocess from tests that exercise a distinct product action, and identifies any remaining gap or insufficient evidence by test ID or named fixture group.
2. Given a genuine subprocess scenario in the selected cohort, when it runs under normal coverage collection, an evidence check follows the attributable product execution from the owning test context to its report links. It demonstrates the current watcher case and at least one relevant shared-fixture case found by the investigation. For snapshot-only siblings, evidence identifies the test that launched or drove the shared subprocess. When touching a scenario, keep assertions for its distinct stimuli, readiness, output, exit status or cleanup where the original contract covered them. Preserve real process execution for the contract being checked. `@Switch`
3. Given a skip, a bookkeeping-only test, a missing JavaScript symbol link, or unavailable attribution, when the evidence is reviewed, the recorded reason agrees with the available coverage and status data. Genuinely unlinked cases remain unclassified. The before/after evidence explains count changes from the watcher merge, entry additions or removals, and any newly verified links.

## Out of Scope

- Changes to report thresholds, flagging rules or the meaning of unclassified.
- A broad suite rewrite, a requirement for zero unclassified rows, and attribution without execution evidence.
- Changes to user-facing CLI behavior or release work.

## Open Questions

- Which shared-fixture groups represent distinct live actions with a verified attribution gap? The attribution investigation records the answer before any fixture or capture change for those groups.
