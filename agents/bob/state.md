# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Authorization:** User renewed sprint continuation on 2026-12-17. Local commits on `main` only; no push, tag, release or publishing. Preserve unrelated edits and never commit secrets or generated output. `.continue/` was removed and its invalid, rotated key has one accepted history fingerprint; do not revive rotation work. User rejected wheel-equals-repo enforcement.
- **Status (2026-12-17):** Phases 0-3 CLOSED. Phase 4 (unified report, STORY-VIA-289): 4.1-4.3 committed; 4.4 Smith APPROVED; 4.5 Morpheus re-check PASSED (`rubric LOOP_IMPL: SCOPE=S TESTS=S QUALITY=S DOCS=S HANDOFF=S`, ticked in `task.md`; non-blocking nit: `via/web/api/coverage.py` does not read payload `symbols`, so the N8 test checks row shape only); 4.6 Switch CLEARED. **4.7 Trin UAT is the only open Phase 4 task.** Cypher confirmed the STORY-VIA-289 AC4 amendment (JS overlap by covered-symbol sets within each language, exact on-page JS warning, union-of-lines count dropped; line-level JS overlap filed as Sprint 30 P2 in `agents/cypher/BACKLOG.md`). Phases 5, 6 and closeout not started.
- **Verified at HEAD `cca90d0`** (run 2026-12-17, after Neo's final batch): `bobp make test` 2414 passed/2 skipped (130s), `bobp make test-js` 194 passed, `bobp make security` clean (Medium 0, High 0), `bobp make security-scan-js` 0 errors/56 warnings. Working tree clean. Nothing pushed.
- **Skills:** `bobp update` renamed `init`/`prep-clear`/`resume` to `bob-init`/`pack`/`unpack`; they were untracked after `516e687`, now committed in `cca90d0`. `bobp update /home/drusifer/Projects/via` reports "No changes" (`.codex` is a directory now, no stray file).
- **Design decisions:** `flagged_count` stays golden-pinned; `flagged_total` is the user-facing flagged KPI (failed or any quality flag, never skipped). JS overlap uses symbol sets, not lines (documented limitation, JS warning on the page). Report template split under `via/data/report/`. Smith's Gate 4 doc: `agents/smith/SPRINT29_GATE4.md`. Plan section 3e holds Morpheus's A2 decisions.
- **User rules (hard):** Always use Bob Protocol: `bobp chat` for handoffs and `bobp make` for builds (never bare `make`, never skip chat). Handoffs are persona switching. Chat messages are short pointers (<=512 chars; the user says 256): details live in the agent artifacts. Standard subagent prompt: "Init Bob Protocol, load persona X, follow the latest handoff to @X in agents/CHAT.md", with details in artifacts. Follow the test pyramid and the QA skill: unit tests first; deterministic checks become unit tests via Neo, not manual probes. Ask the user before any ad-hoc probe (a single test or test file via `make test FILE=` is fine). Always activate `.venv`. Full suite (about 2 minutes on an idle machine) only at checkpoints. No sleep or poll loops, no long foreground timeouts. Never pipe a command into `tail` when its exit code matters. Do not save memory without showing the user first. Pronouns: they/them.
- **Open concerns:** persona subagents keep drifting from the protocol (manual probes, polling loops, bare `make`, skipping chat). The user is considering mechanical enforcement (permission denies, PreToolUse and SessionStart hooks via the `update-config` skill; show drafts for review first). Not decided. Warm subagent IDs from this session are gone after `/clear`; start fresh ones.

## Current Task
- **Status:** Active conductor; finishing agreed JS follow-up and report-test restructuring after Sprint 29 launch/archive. Older Sprint 29 Context status above is historical, superseded by current CHAT and task.md evidence.
- **Assigned to:** Bob; native persona subagents Neo and Mouse active.
- **Completed:** JS module-pattern extraction and auto-scope changes; fix2 `ecc2d3b`; Switch cleared at `5ab2ba4`; Trin final UAT `9ab90ca`: Python 3025 passed/1 skipped, JS 206 passed, JS symbol coverage 98/100, 20 real overlap flags, failed 0. Stale index upgrade verified without force.
- **In flight:** Neo implements exact additive seam from `agents/trin/REPORT_TESTS_REFACTOR.md`; Mouse reconciles board and scopes remaining closeout.
- **Remaining:** Trin focused report-test restructuring preserving every assertion; final appropriate checks/dogfood; scoped reviews; CHANGELOG and ADR-30 documentation; local closeout commits.
- **Deferred:** Optional P30-5/8/9/10 and extraction fallback unless needed for this work. No expansion to unrelated backlog.

## Next Steps
- **Immediate:** Wait for Neo seam and Mouse reconciliation. Do not restart completed Sprint 29 phases.
- **Then:** Route seam commit to Trin for `tests/js/report.test.js` restructuring and one final dogfood run; no tuning flagging logic or overlap thresholds. Preserve full-render integration tests and all existing behavioral assertions.
- **Reviews/close:** Separate Switch and Morpheus reviewers on final changes; Tank/Oracle/Smith/Cypher scoped closeout as required by reconciled task.md. Run heavy checks serially to avoid shared build/build.out collisions.
- **Recovery:** Native subagents in this resumed run are `/root/neo` and `/root/mouse`; use existing agents where alive. Fresh sessions recover from current artifact and chat handoffs. Ask at most one user question at a time, only for an actual unresolved decision.

---
*Last updated: 2026-12-17*
