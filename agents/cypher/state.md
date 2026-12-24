# Agent State

## Context
- Stories delivered and sprints closed: `docs/sprints/USER_STORIES_COVERAGE_INPUTS.md`, `USER_STORIES_CAPTURE.md` (BKL-CAPTURE-1) and `USER_STORIES_UNITTEST.md` (UT-1). Commit 23bf20c is pushed.
- Standing user direction: LESS and KISS, one short document per story; VIA reports and never judges coverage; owner configures their own tests; one config `[tool.via.coverage]` (key `source` only); no new VIA dependency; per-test numbers stay honest (no credit for lines a test did not run).
- UT-1 v1 decisions: unittest `setUpClass`/`setUpModule` groups only, group row from `|setup` lines under pytest `--cov-context=test`; native unittest gets id mapping plus a "no measurable run" Note; pytest scoped fixtures and JS `beforeAll` not grouped in v1.
- Earlier Sprint 29 and JS follow-up work is closed; evidence in `agents/cypher/JS_FOLLOWUP_CLOSEOUT.md`. Deferred items are in `agents/cypher/BACKLOG.md`.
- No release, tag or version bump is authorized unless the user says so.

## Current Task
- No active task. All assigned stories are complete (100%); gate history is in `agents/CHAT.md`.

## Next Steps
- Cold start: read the tail of `agents/CHAT.md` and `agents/cypher/BACKLOG.md`; ask the conductor or user what to pick up next.
- For any new story, follow the Tier 2 flow: combined story and architecture, Smith Gate 1, Morpheus review, then Mouse plans. Keep it to one page.

---
*Last updated: 2026-12-23*
