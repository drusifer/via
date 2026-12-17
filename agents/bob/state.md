# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Sprint 29** (JS/TS test analysis in the same report as Python): the user ordered "/sprint *impl sprint 29 till done". Authorization is **local commits on `main` only**. NO push, tags, releases, PyPI or Forgejo. Commits end with `Co-Authored-By: Claude Sonnet 5.5 <noreply@anthropic.com>`. Never commit `.claude/settings.local.json`, `.env*`, `node_modules`, `.via/`. Do not touch `.continue/` (it holds a tracked, apparently real API key at `.continue/agents/config.yaml:10`; the user must rotate it; do not print it or rewrite history).
- **Status:** Phases 0-3 CLOSED (UAT PASS, Switch CLEARED, Morpheus approved). Phase 4 (unified report, STORY-VIA-289): 4.1-4.3 committed (`39c4a91`, `7bc285e`, `e29aa93`, `9cf1ada`, then `e86fd59`, `5a5e05d`, `2624a15`, `2fda0e5`, `637b3b7`, `a089ef1`, `69cee79`). 4.4 Smith APPROVED (ticked). 4.6 Switch CLEARED (ticked; P4-1/P4-2/P4-3 fixed in `a089ef1`/`69cee79`). 4.5 Morpheus: CHANGES REQUIRED (blocking JS overlap warning, fixed in `2fda0e5`), needs a diff-only re-check to tick. 4.7 Trin UAT not started. Phases 5, 6 and closeout not started.
- **Neo's last batch** (items from Morpheus 4.5, Smith nits, Switch P4-1..3) is committed, but its final full checks never reported. Last known counts (before that batch): `make test` 2389 passed/2 skipped, `npm test` 187, `make security` clean, `make security-scan-js` 0 errors/59 warnings. Not verified for the final commits.
- **Design decisions:** `flagged_count` stays golden-pinned; `flagged_total` is the user-facing flagged KPI (failed or any quality flag, never skipped). JS overlap uses symbol sets, not lines (documented limitation, JS warning on the page). Union-of-test-lines count dropped. Report template split under `via/data/report/`. Smith's Gate 4 doc: `agents/smith/SPRINT29_GATE4.md`. Plan section 3e holds Morpheus's A2 decisions. Cypher still needs to confirm the AC4 story change.
- **User rules (this session, hard):** Always use Bob Protocol: `bobp chat` for handoffs and `bobp make` for builds (never bare `make`, never skip chat). Handoffs are persona switching. Chat messages are short pointers (<=512 chars by `bobp chat --help`; the user says 256): details live in the agent artifacts (`state.md`, plan, gate and review docs, `task.md`). Follow the test pyramid and the QA skill: unit tests first; deterministic checks become unit tests via Neo, not manual probes. Ask the user before any ad-hoc probe (a single test or test file via `make test FILE=` is fine). Always activate `.venv`. Full suite (about 2 minutes on an idle machine) only at checkpoints. No sleep or poll loops, no long foreground timeouts. Never pipe a command into `tail` when its exit code matters. Do not save memory without showing the user first. Pronouns: they/them.
- **Open concerns:** persona subagents keep drifting from the protocol (manual probes, polling loops, bare `make`, skipping chat). The user is considering mechanical enforcement (permission denies, PreToolUse and SessionStart hooks via the `update-config` skill; show drafts for review first) and a standard subagent prompt: "Init Bob Protocol, load persona X, follow the latest handoff to @X in agents/CHAT.md", with details in the artifacts. Not decided.
- **Uncommitted files** (all under `agents/` plus `task.md`): `agents/CHAT.md`, `agents/CHAT.diagram.md`, `agents/cypher/BACKLOG.md`, `agents/cypher/SPRINT29_USER_STORIES.md`, `agents/morpheus/SPRINT29_PLAN.md`, `agents/morpheus/state.md`, `agents/smith/SPRINT29_GATE2.md`, `agents/smith/state.md`, `agents/switch/SPRINT29_SECURITY_REVIEW.md`, `agents/switch/state.md`, `agents/trin/state.md`, `task.md`, plus untracked `agents/smith/SPRINT29_GATE4.md` and `agents/trin/SPRINT29_PHASE{1_UAT,2_UAT,3_VERIFY}.md`. No code changes are uncommitted. Nothing pushed.

## Current Task
- **Status:** Paused at the user's direction (Neo stopped; no agents running).
- **Assigned to:** Bob (conductor)
- **Started:** 2026-12-16
- **Description:** Drive Sprint 29 to completion with persona subagents.
- **Progress:**
  - [x] Phases 0-3 closed
  - [x] 4.1-4.3 implemented and committed
  - [x] 4.4 Smith approved
  - [x] 4.6 Switch cleared
  - [ ] 4.5 Morpheus diff-only re-check (JS overlap warning, N8, N2 recorded)
  - [ ] Verify Neo's final batch with one `bobp make test`, `npm test`, `make security`, `make security-scan-js`
  - [ ] 4.7 Trin UAT (real-browser screenshots; "Phase 4 complete; Phase 5 GO")
  - [ ] Phase 5 (JS assertion smells), Phase 6 (docs), Closeout C.1-C.4
- **Blockers:** None technical. Waiting on the user's decision about how to proceed (see Open concerns).
- **Consultations:** None pending.

## Next Steps
- **Immediate next action:** Ask no new question. Wait for the user. On "go", read `task.md` (Phase 4 board), `agents/morpheus/state.md` and `agents/smith/SPRINT29_GATE4.md`.
- **Step 1:** Post a short handoff with `bobp chat` for `@Morpheus *lead review 4.5 re-check` (pointer to `agents/morpheus/SPRINT29_PLAN.md` section 3e). Morpheus does a diff-only check of `2fda0e5` and ticks 4.5.
- **Step 2:** Run once, with `bobp make test` (about 2 minutes), `npm test`, `bobp make security`, `bobp make security-scan-js`, to confirm Neo's final batch. Read the output once. Do not pipe to `tail`.
- **Step 3:** `@Trin *qa uat 4.7` using the standard prompt. Trin uses make targets only, no ad-hoc probes. Deterministic gaps go to Neo as unit tests.
- **Step 4:** Commit the `agents/` docs and `task.md` locally, after checking that no secrets or `.continue/` files are included.
- **Then:** Phase 5 (`via/parsers/js_test_analyzer.py` and its smells, Switch gate 5.4 C26), Phase 6 (README and docs, CHANGELOG wording for the `--source auto` default flip), closeout C.1-C.4. Final summary to the user. No push or release.
- **Waiting on:** User direction.

---
*Last updated: 2026-12-16*
