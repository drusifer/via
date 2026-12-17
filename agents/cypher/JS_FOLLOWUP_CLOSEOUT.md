# JS follow-up product closeout preparation

Author: Cypher | Date: 2026-12-17 | Status: prepared; final validation and launch pending

The user resumed the bounded JS report-accuracy and report-test work after Sprint 29 had closed. The active scope is root `task.md` F.1–F.C3. Other Sprint 30 candidates remain backlog. Delivery remains local on `main`; no version bump, push, tag or release is authorized.

## Delivered behavior recorded

- JavaScript module-pattern extraction covers IIFE/UMD/revealing-module bodies, function-expression variables, object-literal methods, export assignments and one nested level within module-pattern functions. The shared bounded walker and first-wins scoped identities keep parser symbols and body ranges aligned.
- JS auto scope skips the tool harness, top-level agent/hidden skill folders and generated test/coverage output. `src/agents/` and ordinary `scripts/` remain eligible. The report counts the run's JS roots; explicit `--js-source` bypasses auto exclusions, with hard path/test rules preserved. Python scope is unchanged.
- A parser-version stamp causes existing unstamped indexes to refresh JS symbols once without `--force`. Failed per-file refreshes can leave stale rows until the file changes or a forced index runs.
- Neo's additive report seam (`1f1aa36`) enables focused tests while preserving default rendering. Trin's test restructuring and final measurements are in progress; the CHANGELOG does not claim a completed flag-count reduction.

## Evidence and limits

Implementation: `48532e2`, `de0fe8b`, `ecc2d3b`; parser/scope security gate: `5ab2ba4`; Trin pre-restructuring verification: `9ab90ca`. That run recorded JS symbol coverage 98/100, failed 0, and 20 real `slow + overlap` flags in `report.test.js`. It confirmed a genuinely stale index moved `report.js` from 2 to 62 symbols without `--force`. These are baseline evidence for the current restructuring, not its final result.

P30-5 (include-derived roots retain report auto exclusions), P30-8 (failed refresh retry), P30-9 (deeply nested planted metadata), P30-10 (broader source guard), optional no-extractable-symbol notes and line-level JS overlap remain deferred. The current user override and limitations are documented in the CHANGELOG/backlog.

The `.continue` key was invalid and rotated; the folder was removed and exactly one history fingerprint accepted. Rotation/remediation is resolved. The owner declined scripted wheel-equals-repo enforcement; it is not active work.

## Readiness

`CHANGELOG.md` and `agents/cypher/BACKLOG.md` now describe delivered code and remaining limits. Oracle owns ADR-30-1/ADR-30-2 and source-scope documentation; Mouse owns board closure. Final product review and completion await Trin's final JS/lint/E2E/dogfood results, the final Switch/Morpheus/Smith/Tank verdicts and the scoped retrospective. No launch verdict has been posted.

No builds or tests were run for these documentation-only changes. `git diff --check` is the applicable formatting check; the commit hook performs its normal staged secret scan.
