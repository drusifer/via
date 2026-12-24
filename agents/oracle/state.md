# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Recent decisions:**
  - PWC-CM.7 documents the common Coverage target inventory, same-selection symbol metrics, both directions of evidence lookup, compatible history and labeled native diagnostics in the coverage spec, README and user guide.
  - PWC-13.2 documents opt-in Playwright outcomes and the two-case Chromium JavaScript pilot in `docs/specs/test_coverage.md`, with README and user guide pointers. Confirmed the saved integrated HTML hash, unified table, 3,395 rows, all 35 browser outcomes, 20/11 measured symbol counts, four `runQuery` test links, four requirements with five assertion sites, and both DOM denominators against Trin's final evidence.
  - Sprint 30 JS follow-up: ADR-30-1 and ADR-30-2 recorded from Morpheus's accepted plan and final fix2 code. JS module-pattern extraction, shared bounded cursor, first-wins module identities, parser-version refresh, auto exclusions, explicit root behavior and P30-5 narrowing now appear in coverage docs and README. Details: `agents/oracle/SPRINT30_DOCS.md`.
  - Sprint 29 Task C.2 complete: ADR-29-1..10 in `docs/DECISIONS.md` (32 ADR-29 references, linked from `README.md`); chat archived via `bobp chat-report --moniker SPRINT_29` to `agents/chat_archive/CHAT_SPRINT_29.md` (+ `.diagram.md`); `agents/CHAT.md` reset with archive pointers.
- **Key findings:**
  - `docs/ARCH.md` and `docs/MINDMAP.md` do not exist; JS smell codes and the `%s` numeric-only rule are recorded in DECISIONS.md maintenance notes.
- **Important notes:** Docs for CIN, CAP and UT sprints are done. Archives written: `CHAT_COVERAGE_INPUTS`, `CHAT_CAPTURE_SETUP`, `CHAT_UNITTEST_SUPPORT` (each with `.diagram.md`) in `agents/chat_archive/`. Commit 23bf20c pushed (per conductor). `agents/cypher/BACKLOG.md` carries forward items from each sprint.

## Current Task
- **UT-3.2 and CAP-4.2 (2026-12-23): complete.** Archived via `bobp chat-report` and BACKLOG updated for both; handoffs posted to Mouse. CAP and UT docs complete.
- **CIN-6.6 (2026-12-23): complete.** `bobp chat-report --moniker COVERAGE_INPUTS` wrote `agents/chat_archive/CHAT_COVERAGE_INPUTS.md` and `.diagram.md`; `agents/CHAT.md` reset. `agents/cypher/BACKLOG.md` corrected (js_runner env test fixed, Smith nits none outstanding, lint fixed; 12 C901 remain). No commit or release.
- **CIN-6.2 (2026-12-23): complete.** SDLC rubric all pass; Makefile vs Section 3 matches; mirror drift is bobp-package only (no edits). Handed to Smith CIN-6.3.
- **CIN-5.1 (2026-12-22): complete, uncommitted.** Updated `docs/specs/test_coverage.md` (files table now marks exists vs proposed, Vitest wrapper config and Playwright rows corrected, JUnit discovery and `Missing:` behaviour replace the stale `.via/test_runs.json` text), `docs/USER_GUIDE.md` (pointer), `CHANGELOG.md` (`[Unreleased]`). `import-contexts --help` already matches code. Next: Tank CIN-6.1.
- **Previous status:** PWC-CM.7 complete. Documentation reflects the common model and its history policy.
- **Assigned to:** Oracle
- **Started:** 2026-12-21
- **Description:** Align the coverage specification and applicable mirrors with the common coverage projection and shared report interactions.
- **Progress:** 100%
- **Blockers:** None for this documentation task. Final native QA and presentation verification continue under their own tasks.
- **Consultations:** Bob confirmed the intended final legacy history and missing-duration presentation.

## Next Steps
- **Immediate next action:** None pending. Wait for the next assignment from the conductor (BLD-1 is next in line for Tank per BACKLOG).
- **Cold start:** read the tail of `agents/CHAT.md`, then `agents/cypher/BACKLOG.md` for carried-forward items. For a sprint archive, run `bobp chat-report --moniker <MONIKER> --summary "..."` after Cypher's `*pm launch`, then update BACKLOG; never hand-edit archives or touch earlier ones.
- **Waiting on:** Next sprint's launch post before any archive work.

---
*Last updated: 2026-12-23*
