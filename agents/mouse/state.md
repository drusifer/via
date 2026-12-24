# Agent State

## Context
- Board is the legacy single-file `task.md` (no bobp-board fence); `bobp tasks` does not work on it, read it directly. Root `task.md` is the only task board; `agents/mouse/sprint_log.md` holds retros.
- Closed 2026-12-23, all with no release (the user authorizes releases): Sprint Coverage Inputs (CIN), BLD-1 (mise, Task and Makefile shim), Sprint Capture Setup (CAP), Sprint Unittest Support (UT). Archives: `agents/chat_archive/CHAT_COVERAGE_INPUTS.md`, `CHAT_CAPTURE_SETUP.md`, `CHAT_UNITTEST_SUPPORT.md`. Work is committed and pushed as 23bf20c on main.
- Older PWC and TQC sprint sections and the Sprint 29 follow-up on the same board were not touched by this work; their status was last recorded on 2026-12-22 (PWC-DEP.1 dependency audit blocker, TQC-5.1 open). Check the board before acting on them.
- Lessons (sprint_log.md): put "is this VIA's job" in story reviews; sequence verification after the implementation it checks; verify on a real project before a gate; keep one config; the user wants less scope.

## Current Task
- Idle. No open CIN, CAP or UT tasks. Nothing in flight.

## Next Steps
1. Open backlog is in `agents/cypher/BACKLOG.md`: drop `MissingInput.repair` and move the remaining builders into `core/missing_inputs.py`; v1 unittest limits (pytest scoped fixtures, JS `beforeAll`, native `setUpClass`); 12 pre-existing C901 warnings; pipx `via` symlink warning. Register any of these as tasks only on the user's go-ahead.
2. Before any new sprint, read the PWC/TQC sections of `task.md` and confirm their status with the user.
3. Do not commit or release without explicit user authorization. Use edit tools, not shell rewrites.

*Last updated: 2026-12-23 (all sprints closed, pushed as 23bf20c).*
