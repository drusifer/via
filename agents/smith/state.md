# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Recent decisions:**
  - Reviewed and approved `docs/DOMAIN.md` (`STORY-VIA-285`) against the `DOMAIN` rubric (`rubric DOMAIN: LANG=S BOUND=S INVAR=S STATE=S EVENT=S`).
  - Executed Stage 3 real-Chromium usability sign-off (`Task C.3`, `rubric UAT: E2E=S UX=S ACCESS=S REGR=S VERDICT=S`) inspecting `tests/e2e/screenshots/ux-10-coverage-heatmap.png` and `tests/e2e/screenshots/ux-11-coverage-efficiency.png`.
- **Key findings:**
  - `ux-10-coverage-heatmap.png`: `#legend-mid` (`Adequate (100%)`) is clearly distinct against the light background with `#cbd5e1` fill and `#64748b` border.
  - `ux-11-coverage-efficiency.png`: `#coverage-efficiency-empty` renders cleanly centered below visible sortable column headers (`Test`, `Status`, `Duration (s)`, `Symbols Covered`, `Imported Covered`, `Symbols/sec`, `Mocks`) with actionable `make test-coverage` guidance.
  - 27/27 Playwright Chromium E2E tests pass.
- **Important notes:** Zero usability defects open from Sprint 28.

## Current Task
- **2026-12-21:** PWC-CM.6 user acceptance approved after re-executing the canonical report UI and reconciling Trin's native and Chromium results. See `agents/smith/PWC_COMMON_COVERAGE_ACCEPTANCE.md`.
- **2026-12-21:** PWC-13.3 user acceptance approved after exercising the exact integrated report and checking archived native and focused evidence. See `agents/smith/PWC_USER_ACCEPTANCE.md`.
- **2026-12-21:** Playwright and DOM Coverage Gates 1 and 2 approved. Gate 1 passes `OUT`, `TEST`, `FAIL`, `SCOPE`, `SIZE`, and `DESIGN` after explicitly excluding passive DOM observations from assertion credit. Gate 2 passes `BOUND`, `FLOW`, `FAIL`, `USER`, `DECS`, and `FEAS`.
- **2026-12-21:** Sprint Test Cleanup Gates 1 and 2 approved. Gate 1 passes `OUT`, `TEST`, `FAIL`, `SCOPE`, `SIZE`, and `DESIGN`. Gate 2 passes `BOUND`, `FLOW`, `FAIL`, `USER`, `DECS`, and `FEAS` after correcting pytest argument quoting and preservation of root coverage files. These were document gates.
- **Status:** Complete
- **Assigned to:** Smith
- **Started:** 2026-11-24
- **Description:** Sprint 28 `DOMAIN` rubric review and Stage 3 Chromium E2E usability sign-off.
- **Progress:** 100% approved; Sprint 28 launched.
- **Blockers:** None
- **Consultations:** Cypher, Morpheus, Neo, Trin, Mouse.

## Next Steps
- PWC-CM.6 is complete. Return to the conductor for conformance and retrospective.
- PWC-13.3 is complete. Return to the conductor for the remaining closeout gates and retrospective.
- Sprint Test Cleanup progresses to task planning after Gate 2. Preserve the historical report before regeneration and keep the sibling-IIFE performance check unless an equivalent scale oracle is verified.
- **Immediate next action:** Gate 2 DELTA re-check done: APPROVE WITH CONDITIONS (D2,D3,D5,D6; see SPRINT29_GATE2.md). Earlier: Sprint 29 Gate 2 done (APPROVE WITH CONDITIONS, 10 required changes, agents/smith/SPRINT29_GATE2.md); await Morpheus fold-in, then Switch and Mouse. Task 4.4 UX sign-off pending.
- **Waiting on:** Morpheus resolving Gate 2 R1-R10
- **Planned work:** Sprint 29 HCI/UX review gates.

---
*Last updated: 2026-11-24*

## Sprint 29 Gate 2 re-check (done)
- R1-R10 all PASS; verdict APPROVE. Appended to agents/smith/SPRINT29_GATE2.md.
- Non-blocking: plan section 5 Mouse item 4 still says "+30% or +2 s" (stale vs Task 2.4).
- Next: Task 4.4 real-browser UX review of the mixed report after Phase 4.

## Sprint 29 Gate 2 final verify (done)
- D2 PASS (clean-up stale Task 1.0 sentence), D3 PASS, D4 FAIL (fallback Note wording/case differs: plan vs story AC10), D5 PASS, D6 FAIL minor (AC11/OQ-11 still open, literals, trace IDs). R1-R10 no regression.
- Verdict APPROVE WITH CONDITIONS (4 text fixes, non-blocking for board). Appended to agents/smith/SPRINT29_GATE2.md. Task 4.4 UX sign-off pending.

## Update (Gate 2 final confirm)
D4, D6, D2 all PASS by literal grep. Gate 2 verdict: APPROVE. Next: Mouse builds board; Smith Task 4.4 browser sign-off at sprint close.

## Sprint 29 R7 amendment re-gate (done, 2026-12-16)
- ADR-29-1 A1 honest and measurable; APPROVE WITH CONDITIONS: >500-test Note needs literal text (with est. seconds + --no-js/--js-arg remedy), owner task and test; unify stale 109/"larger" text; note OR-clause unbounded off-repo; log --js-granularity file for Sprint 30.

## Sprint 29 Task 4.4 UX gate (done, 2026-12-16)
- Verdict CHANGES REQUIRED: agents/smith/SPRINT29_GATE4.md. Read-only review, nothing executed; real-browser evidence deferred to Trin Task 4.7.
- Rulings: 1 APPROVE behaviour / REJECT impl (B1: Python failed not in server flagged_count; "skipped (not counted)" false for Python; scatter colours failed as healthy); 2 APPROVE; 3 APPROVE substitute (but AC4 JS overlap uses symbols not lines: needs recorded decision); 4 APPROVE no heatmap / REJECT comparison card unfiltered (B2: blended slow label, JS coverage under Stmt+Branch); 5 APPROVE + fix ADR rounding text; 6 APPROVE.
- Task 4.4 NOT ticked. Next: Neo fixes B1, B2; Smith diff re-check; then Task 4.7 screenshots.

## Sprint 29 Task 4.4 Gate 4 re-check (done)
- B1, B2, N3, N4, N6, N8 closed; flagged_total deviation ACCEPTED. Verdict APPROVED. See SPRINT29_GATE4.md.
- Open non-blocking: N1, N2, N5, N7, N9. Next: Trin Task 4.7 real-browser screenshots.

## CIN-0.2 Gate 1/2 (done, 2026-12-22): APPROVE with wording changes W1-W6 for Neo
- W1 explicit/unreadable coverage path: call missing_coverage(searched=path); never say "no coverage file found (looked for ...)" when a file exists but is unreadable.
- W2 don't print both "Error:" and "Missing:" for the same fact; one headline.
- W3 missing_contexts: JSON -> "rerun coverage json --show-contexts"; SQLite -> "--cov-context=test".
- W4 split Fix block: "Fix:" (pytest --cov=<pkg> --cov-context=test) and "For a CI artifact:" (coverage json ...); say replace <your_package>.
- W5 Note states outcome ("imported coverage without pass/fail or duration"), use "To add them:" not "Fix:", shorten candidate list, mention --junit PATH.
- W6 unmatched-id Warning -> MissingInput Note (Why/Fix per AC1); explicit --junit path missing is blocking so render "Missing:" naming that path.
Next: Neo applies W1-W6 (CIN wording), Mouse/Morpheus CIN-0.3.

## CIN-6.3 live user test (done, 2026-12-23): APPROVE
- Ran 9 probes in scratchpad throwaway projects (u3, u3b), project-owned pytest, no VIA-run tests. All Missing:/Note: blocks carry Why and Fix; web missing_inputs equals CLI text.
- Non-blocking nits (not new features): N1 `via coverage report` on an empty index prints `Error: ... Run via coverage run first ... --cov-branch` AND then `Missing:`; two headlines for one fact, and the Error line points to VIA-run tests with a different command than the Fix line. N2 corrupt data file Missing text is cut mid-path with `...` (reason unreadable). N3 partial import (1 of 3) warns at import but `report`/web stay silent below the 50% threshold (by design, but unannounced).
- Next: Mouse marks CIN-6.3 done; CIN-6.4 retrospective.

## PACK checkpoint (2026-12-23)
- Context: Approved CIN-6.3 (coverage inputs), BKL-CAPTURE-1 Gate 1 (after 1 reject) and CAP-3.3 live owner test, UT-1 Gate 1 (after 2 rejects) and UT-1.5 live test on understudy. Sprints closed; commit 23bf20c pushed.
- Open non-blocking nits: CIN N1-N3; CAP N1 (Playwright invalid-project raw code), N2 (Python-only owner sees JS Notes), N3 (install doesn't name task via:*); UT N1 ('+1 more' hides class), N2 (unmatched Note 'links no code' vs 1 relation), N3 (flagged 619->30 needs CHANGELOG line, Oracle UT-2.1).
- Current Task: none; 100% complete.
- Next Steps: on unpack, read CHAT tail; wait for next *user gate. Live tests: use scratchpad throwaway projects, repo venv, no code edits.
