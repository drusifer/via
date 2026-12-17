# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Sprint 29** (JS/TS test analysis in the same report as Python): the user ordered "/sprint *impl sprint 29 till done". Authorization is **local commits on `main` only**. NO push, tags, releases, PyPI or Forgejo. Commits end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Never commit `.claude/settings.local.json`, `.env*`, `node_modules`, `.via/`. Do not touch `.continue/` (it holds a tracked, apparently real API key at `.continue/agents/config.yaml:10`; the user must rotate it; do not print it or rewrite history).
- **Status (2026-12-17):** Phases 0-3 CLOSED. Phase 4 (unified report, STORY-VIA-289): 4.1-4.3 committed; 4.4 Smith APPROVED; 4.5 Morpheus re-check PASSED (`rubric LOOP_IMPL: SCOPE=S TESTS=S QUALITY=S DOCS=S HANDOFF=S`, ticked in `task.md`; non-blocking nit: `via/web/api/coverage.py` does not read payload `symbols`, so the N8 test checks row shape only); 4.6 Switch CLEARED. **4.7 Trin UAT is the only open Phase 4 task.** Cypher confirmed the STORY-VIA-289 AC4 amendment (JS overlap by covered-symbol sets within each language, exact on-page JS warning, union-of-lines count dropped; line-level JS overlap filed as Sprint 30 P2 in `agents/cypher/BACKLOG.md`). Phases 5, 6 and closeout not started.
- **Verified at HEAD `cca90d0`** (run 2026-12-17, after Neo's final batch): `bobp make test` 2414 passed/2 skipped (130s), `bobp make test-js` 194 passed, `bobp make security` clean (Medium 0, High 0), `bobp make security-scan-js` 0 errors/56 warnings. Working tree clean. Nothing pushed.
- **Skills:** `bobp update` renamed `init`/`prep-clear`/`resume` to `bob-init`/`pack`/`unpack`; they were untracked after `516e687`, now committed in `cca90d0`. `bobp update /home/drusifer/Projects/via` reports "No changes" (`.codex` is a directory now, no stray file).
- **Design decisions:** `flagged_count` stays golden-pinned; `flagged_total` is the user-facing flagged KPI (failed or any quality flag, never skipped). JS overlap uses symbol sets, not lines (documented limitation, JS warning on the page). Report template split under `via/data/report/`. Smith's Gate 4 doc: `agents/smith/SPRINT29_GATE4.md`. Plan section 3e holds Morpheus's A2 decisions.
- **User rules (hard):** Always use Bob Protocol: `bobp chat` for handoffs and `bobp make` for builds (never bare `make`, never skip chat). Handoffs are persona switching. Chat messages are short pointers (<=512 chars; the user says 256): details live in the agent artifacts. Standard subagent prompt: "Init Bob Protocol, load persona X, follow the latest handoff to @X in agents/CHAT.md", with details in artifacts. Follow the test pyramid and the QA skill: unit tests first; deterministic checks become unit tests via Neo, not manual probes. Ask the user before any ad-hoc probe (a single test or test file via `make test FILE=` is fine). Always activate `.venv`. Full suite (about 2 minutes on an idle machine) only at checkpoints. No sleep or poll loops, no long foreground timeouts. Never pipe a command into `tail` when its exit code matters. Do not save memory without showing the user first. Pronouns: they/them.
- **Open concerns:** persona subagents keep drifting from the protocol (manual probes, polling loops, bare `make`, skipping chat). The user is considering mechanical enforcement (permission denies, PreToolUse and SessionStart hooks via the `update-config` skill; show drafts for review first). Not decided. Warm subagent IDs from this session are gone after `/clear`; start fresh ones.

## Current Task
- **Status:** Packed at the user's request (`/pack`); no agents running.
- **Assigned to:** Bob (conductor)
- **Started:** 2026-12-16
- **Description:** Drive Sprint 29 to completion with persona subagents.
- **Progress:**
  - [x] Phases 0-3 closed
  - [x] 4.1-4.3 implemented and committed
  - [x] 4.4 Smith approved
  - [x] 4.5 Morpheus re-check passed
  - [x] 4.6 Switch cleared
  - [x] Neo's final batch verified (2414p/2s, npm 194, security clean, scan-js 0 errors/56 warnings)
  - [x] Cypher AC4 confirmation
  - [x] New skills and Sprint 29 docs committed (`cca90d0`)
  - [ ] 4.7 Trin UAT (real-browser screenshots; "Phase 4 complete; Phase 5 GO")
  - [ ] Phase 5 (JS assertion smells), Phase 6 (docs), Closeout C.1-C.4
- **Blockers:** None.
- **Consultations:** None pending.

## Next Steps
- **Immediate next action:** Read `task.md` Phase 4 board, then post a short handoff: `bobp chat "Task 4.7 Phase 4 UAT: real-browser report screenshots (mixed/py_only/node_missing/--no-js), Python-only report unchanged. Gate 4 doc agents/smith/SPRINT29_GATE4.md. @Trin *qa uat 4.7" --persona Bob --cmd handoff --to trin`, then spawn the `trin` subagent with the standard prompt (activate `.venv`, make targets only via `bobp make`, no ad-hoc probes, deterministic gaps go to Neo as unit tests, no push).
- **Step 1:** Trin runs `bobp make test` and `bobp make test-e2e` (the Playwright report spec) and captures real-browser screenshots; verdict `rubric UAT:` in chat. On pass, Mouse posts `Phase 4 complete; Phase 5 GO` and ticks 4.7 in `task.md`.
- **Step 2:** Commit any new `agents/` docs and `task.md` locally (check for secrets and `.continue/` first).
- **Then:** Phase 5 (`via/parsers/js_test_analyzer.py`, fixture corpus first, Switch gate 5.4 C26 iterative walks), Phase 6 (README and docs, CHANGELOG wording for the `--source auto` default flip), closeout C.1-C.4. Final summary to the user. No push or release.
- **Waiting on:** Nothing; the user has said to drive the sprint to completion.

---
*Last updated: 2026-12-17*
