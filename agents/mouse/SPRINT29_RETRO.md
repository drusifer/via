# Sprint 29 Retro (Task C.3) - Mouse

Sprint 29: unified Python + JavaScript test-quality report (Vitest per-test capture, JS assertion smells, `--source auto` default, `--js-source`, `.tsx` fix, Parse warnings). Closeout retro, 2026-12-17. Evidence: `task.md`, `git log`, `agents/CHAT.md`, per-persona `agents/*/SPRINT29_*.md`.

## Velocity facts

- Board: 49 task lines (46 planned + 0.2b, 0.2c, 4.8 folded). At retro: 44 ticked, 5 open: C.2 (chat archive pending, runs last), C.3 (this retro), and 2.5, 2.6, 3.4 (see Board hygiene).
- Git: 79 commits between `eb3097d` (Task 0.4 handoff, 2026-12-15) and `2cf208a`; per day 12 / 35 / 38 over 2026-12-15..17 (three working days).
- Tests at start vs end: Python 1631 (Phase 1) -> 2780 + 1 skip (C.1); JS 109 (Sprint 28 baseline) -> 206; Playwright E2E 28 -> 35; security-scan-js 17 files / 56 warnings, 0 errors (baseline held); Python bandit 0, npm audit 0, dist OK, wheel == repo.
- Dogfood baseline (this repo, f3dab68): 256 s wall, 2985 tests (Py 2779, JS 206), 149 flagged (Py 130, JS 19), Python coverage 88.4%, JS symbol coverage 38/62 = 61.3%, 91 slow tests = 72.3% of test time, report 2.4 MiB.
- Gate rounds that did NOT pass first time (rework cost):
  - Switch Phase 5 gate (5.4): blocked 3 rounds (SEC-P5-1 Medium; SEC-P5-5 Medium + P5-4 Low; cleared at 4f76a27). Earlier Switch rounds: 0.3 (S1-S7), 1.4a (S8, then D1-D4), 3.4 (S-I; then S-N), so Switch needed at least two passes on 5 of 6 code gates.
  - Trin UAT FAIL: Phase 1 (D1-D4), Phase 2 (D1 overhead budget, D2 JS-only exit 5), 4.7 (D1 focus ring clipped), 6.3 (D1 symbol safety net ignores source scope). Phase 3 (3.3) passed with defects. Only 5.5 passed first time.
  - Smith Gate 4: CHANGES REQUIRED (B1, B2); Gate 2: approve with conditions twice (plan text defects D2-D6).
  - Morpheus reviews: 4.5 changes required (JS overlap note literal), 2.6 required 3 changes, 3.4 required changes.

## What went well

- Design-first paid off: Smith Gate 2 and Switch C1-C26 were folded into the plan and task text before code, so Phase 0-3 code gates mostly found implementation edges (hostile input bounds), not design holes.
- Defect-to-guard discipline: nearly every UAT/gate defect came back with a deterministic unit or E2E guard (S8 deep-tree regression tests, 41 and 58 bound tests for P5, CSS focus-ring unit and Playwright computed-style test, D1 safety-net unit test). Test pyramid held; no ad-hoc probe was left as the only evidence.
- Switch's severity triage was honest and bounded: only Medium and above blocked; Info items (P5-6, P5-7) stayed optional.
- Trin's 6.3 UAT caught a real doc-vs-behaviour mismatch (D1) before release, and the fix was a small scoped change (38b38f4) plus a docs re-word (1c1d738) with Morpheus diff review.
- The dogfood run (6.2) found a genuine test-side defect (F1: 9 passing tests recorded as `error`) that would have shown false failures in the shipped report; Neo fixed it test-only (5f2a901) before the final gates.
- Closeout sequencing (6.2 -> C.2 -> C.1 -> C.3 -> C.4 -> archive last) kept the final gates running on a quiet machine and the chat archive after all handoffs.

## What went poorly

- Rework loops at gates: three blocked Switch rounds in Phase 5 for one analyzer (P5-1, then P5-5/P5-4). Resource-bound requirements (step budgets, depth and label caps) were not specified in Task 5.2 up front; Switch discovered them round by round. C26 named iterative walks only.
- Trin UAT defects at 4.7 (focus ring clipped by `overflow: hidden`) and 6.3 (safety net ignoring source scope) were visible only in real-browser or docs-claim checks, i.e. late in each phase; jsdom and unit tests had no way to see them until the guard tests were added.
- Interrupted agent runs: several persona runs were cut off mid-task (user pauses, "Paused by user" checkpoints at Phase 4, resume via `*resume`), leaving partly done work and state files out of date; handoff pointers sometimes did not match actual repo state.
- Loaded machine: heavy gates (make test ~177 s, test-coverage, e2e) ran concurrently with other personas' work; Tank's C.1 had to wait for 6.2 to finish; e2e flaky timeouts appeared on baseline too (Neo, 4.7), diluting signal.
- Persona drift from protocol: handoffs without the required pointer format or exact verification literals (for example `security gate (phase 2/3): No blocking findings`), gates reported "cleared" in prose only, and ticks not recorded.
- Git stash and `agents/CHAT.md` conflicts: shared working-tree files (CHAT.md, state.md, task.md) are edited by many personas, and `git stash` or concurrent edits on a dirty tree caused conflicts and lost or duplicated lines.
- Stale `/tmp` artifacts: scratch files and fixtures left in `/tmp` from earlier runs risked making probes or tests pass or fail for the wrong reason.

## Board hygiene (Mouse's own gap)

- Tasks 1.4 and 1.4a were done (evidence in CHAT) but unticked; ticked at this retro.
- Tasks 2.5, 2.6 and 3.4 are substantively done (Switch "Task 2.5 gate CLEARED", Morpheus rubric on 2.6 with 3 required changes (fixes appear in the Phase 2 commits, no re-approval posted), 3.4 cleared at c7e3e8b and S-N at d118216) but the literal verification strings (`security gate (phase 2/3): No blocking findings`, a re-approve rubric for 2.6) were never posted, so I did NOT tick them. Owners: Switch posts the two literals, Morpheus posts the 2.6 re-approval; or Bob/user waives. I should have chased these at each phase close instead of at retro.

## Process fixes proposed

1. Mechanical enforcement (hooks the user is considering): a pre-commit or Stop hook that fails when (a) a handoff message exceeds the 256-character pointer rule or lacks `@Persona *command`, (b) a task is ticked in `task.md` without its Verification literal present in `agents/CHAT.md`, (c) a persona writes to another persona's state file. Replaces reliance on protocol compliance by prompt.
2. Stale-`/tmp` guard: tests and probes use `tmp_path`/scratchpad only; add a pre-run check (Tank, Makefile or conftest) that warns or fails when known stale `via-*` dirs exist under `/tmp`, and a cleanup step in `make test` teardown.
3. Avoid `git stash` on the shared tree: working rule "no stash, no checkout of other personas' files"; use a worktree for experiments; one persona edits `CHAT.md` via `bobp chat` only (append), never by hand.
4. Phase-close checklist for Mouse: before posting `Phase N complete`, list every gate and UAT literal and tick only with evidence; ping owners for missing literals the same day.
5. Resource bounds in the plan: for any parser or analyzer over untrusted input, the task text must carry explicit step, depth, size and memory budgets (lesson of P5-1/P5-5) so Switch's first pass is a verification, not a discovery.
6. Real-browser and docs-claim checks earlier: add the Trin UAT "what the user sees" probe list to the phase test-first step (focus ring, clipping, scope claims), not only at phase end.
7. Quiet-machine rule for heavy gates: do not run C.1-class gates while other personas run suites; Mouse sequences them (as done here).

## Carry-forward backlog feed (to Cypher, Sprint 30)

Already in `agents/cypher/BACKLOG.md` (Sprint 30 candidates): `--js-granularity file`; quieter "Python not run" notice for JS-only projects; line-level JS overlap; six dogfood items (plugin-state test robustness / stable store reference, JS module-pattern symbol extraction, exclude harness and agent scripts from JS auto scope, cover `renderDiagram`/`renderIcicleD3`, clear Python `conditional-only` smells, non-gating dogfood CI job).

To add or confirm from this retro (Cypher decides priority):

| Item | Source | Note |
|---|---|---|
| JS callbacks and `const` symbols | Plan sec 5 item 6; dogfood F2 | Overlaps backlog item 2 (module-pattern symbols); do together |
| `vi.mock` counting (JS `mock_call_count` is None) | Plan line 55; launch limits | JS efficiency table shows no mock signal |
| Playwright E2E attribution | Story 292 out of scope; launch limits | Different attribution model (browser V8 coverage) |
| Jest / Mocha adapters | Story out of scope; Switch notes unsupported runners are skipped | Runner abstraction is an extension point |
| JS branch-level overlap | Plan sec 5 item 6 | Follows line-level overlap item; see ADR-29-4 A2 |
| Plugin store robustness | Dogfood F1 remainder | Stable store reference in `via/pytest_plugin.py` plus guard test that a passing run never yields `error` |
| Shared `sanitize_roots` helper | User/Cypher Sprint 30 list (root validators C19/C25 exist per language) | One validated helper instead of per-language copies; Morpheus to confirm scope |
| C13 wheel-vs-repo check scripted | Tank C.1 gap (`agents/tank/SPRINT29_C1_GATES.md`, SDLC section 9) | Needs Switch audit before it touches the release path |
| Switch residual risks P5-6, P5-7 | `agents/switch/SPRINT29_SECURITY_REVIEW.md` s22 | Info: first-literal index for lookup; skip oversize join in `_scope_label` |
| Switch Lows S-A, S-B, S-D, Dart recursion | Switch review (Phase 1 and 2 gates) | Closeout Lows; Switch to confirm which landed and which remain open |
| Test-pyramid hygiene | Mouse | Python `conditional-only` 57 -> 0, `via/data/js` harness helpers unit-tested |
| `.continue/agents/config.yaml:10` key rotation | Pre-existing gitleaks finding (commit `9817f24`) | **Only the user can do this** (rotate the key and decide on history remediation); `make security-scan-secrets` stays red until then |

## Release note

v0.3.0 packaging (version bump, CHANGELOG `[Unreleased]` -> `[0.3.0]`, dist re-run and C13 re-check, push) is a Tank + user decision. No push, tag or release was performed in this sprint.
