# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Recent decisions & shipped commits (all pushed to `origin/main`):**
  - `3923760`: Sprint 28 closed & pushed (Ruff 0 errors, `node_modules/` untracked, Vitest 5.1.1 with 0 vulns, Coverage UX polish, `docs/DOMAIN.md`).
  - `53ecc30`: Removed `.github/workflows/ci.yml` per user directive (local-only verification + release-only `.github/workflows/publish.yml`).
  - `1c5a3f2`: Added branch-required `via coverage report` (`via/commands/coverage_report.py`), native subprocess per-test branch coverage (`pyproject.toml` `branch = true`, `parallel = true`, `sigterm = true`, `patch = ["subprocess"]` + `tests/conftest.py`), and self-contained idempotent `Makefile` targets (`test-coverage`).
  - `26e0c85`: Optimized VIA's test suite (`150.6s → 65.9s`), fixed real `WatchService` SIGINT startup race (`via/services/watch.py`) and `WebServer` 500ms shutdown stall (`via/web/server.py`), and added animated `Before` / `After` scatter, headline deltas, Symbol → Covering Tests Lookup, Coverage Safety Net (`.via/coverage_history.json`), and Agent Instructions.
  - `dda15dd` & `0cd7d86`: Added 6 high-confidence AST assertion-smell flags (`tautology`, `swallowed-assert`, `broad-raises`, `conditional-only` excluding non-empty literal `for`-loops, `no-asserts`, `mock-only-asserts`), static shared-fixture coverage attribution, `.via/coverage_history.json` schema auto-backfill, and fixed all 29 assertion smells across 17 test files (down to `0` smelly asserts, `59.4s` total test time, `52 → 8` flagged, `84%` stmt+branch, `coverage_report.py` at `89%`).
  - `86b47f7` (tag `v0.2.0`): Bumped `via/__init__.py` & `via/core/constants.py` to `0.2.0`, updated `CHANGELOG.md`, and published **`via-index 0.2.0`** to PyPI (`Publish to PyPI` run `45758333539` succeeded).
- **Key findings & files:**
  - `via/commands/coverage_report.py` strictly requires branch coverage (`has_arcs() == True`) and uses direct read-only SQLite against `.coverage` (~8s generation).
  - `tests/uat/test_sprint27_phase2_cycle1_uat.py` spotlighted that a single real-index `/api/coverage/hierarchy` call takes ~5.9s — candidate production performance optimization if prioritized later.
  - Working tree has only uncommitted checkpoint edits (`agents/CHAT.md`, `agents/neo/state.md`, `agents/tank/state.md`).

## Current Task
- **Status:** Completed
- **Assigned to:** Neo
- **Started:** 2026-11-24
- **Description:** Test Quality Report (`via coverage report`), VIA test-suite optimization + smell remediation, and `v0.2.0` PyPI release.
- **Progress:**
  - [x] Branch-aware `via coverage report` with animated Before/After, Symbol Lookup, Coverage Safety Net, AST smelliness, shared-fixture attribution, and Agent Instructions
  - [x] VIA test suite optimized (`150.6s → 59.4s`, `-61%`) and all 29 assertion smells resolved (`1,421 passed, 1 skipped`, `84%` stmt+branch)
  - [x] `via-index 0.2.0` tagged, released on GitHub, and published to PyPI (run `45758333539` succeeded)
- **Blockers:** None
- **Consultations:** Tank (release/SDLC), Switch (security scans: 0 Python / 0 npm vulns).

## Next Steps
- **Immediate cold-start resume plan:**
  1. Run `git status -s` — expect only `agents/CHAT.md`, `agents/neo/state.md`, and `agents/tank/state.md` modified from this checkpoint (commit only if the user asks).
  2. Pick next work with the user:
     - **Option A (Sprint 29 planning):** Read `agents/cypher/BACKLOG.md` and run `*plan sprint` for the next sprint.
     - **Option B (Production perf win spotted by report):** Profile `GET /api/coverage/hierarchy` in `via/web/api/coverage.py` (~5.9s on real `.via/index.db` per `tests/uat/test_sprint27_phase2_cycle1_uat.py`) and benchmark before/after with `bobp make test-coverage`.
     - **Option C (Smoke-verify PyPI install):** Run `pipx install via-index==0.2.0 --force` or test in an isolated venv (`via --version`).
- **Waiting on:** User direction for next sprint or task.

---
*Last updated: 2026-11-26*
