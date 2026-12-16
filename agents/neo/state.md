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
- **Status:** Tasks 0.2a/0.2b implemented; Switch S1-S4,S6,S7 and Morpheus R1-R5 + nits fixed, awaiting Switch re-check of gate 0.3 (no commit; Tank commits in 0.4)
- **Assigned to:** Neo
- **Started:** 2026-12-15
- **Description:** Sprint 29 Phase 0: ADR-29-10 Python side (`--source` default auto, whole-project fallback rc, C16-C20/C24) and JS SAST fixes (4 innerHTML errors, prototype-key lookups).
- **Progress:**
  - [x] `via/core/safe_display.py`, `via/core/safe_write.py` (shared C24/C6 helpers; reuse in 1.0, 2.2, 2.2a)
  - [x] `via/commands/source_roots.py` (`validate_source_root`, `is_excluded_path`), `via/commands/coverage_rc.py` (allow-listed `.via/coveragerc`), `via/commands/coverage.py` (auto default, read-only bounded discovery, fallback Note, `--help`)
  - [x] Report module-coverage reader excludes standard paths (`coverage_report.py`)
  - [x] `app.js` renderers rebuilt with DOM APIs (textContent), `utils.js` `badgeClass` uses a Map, new `ownValue`; `make security-scan-js` 0 findings
  - [x] Review fixes: scandir stale cleanup (S1), safe_display on all paths + Cs/Co/Cn + exact limit (S2/S3), ensure_via_dir + plugin via write_via_file (S4), Mermaid strict (S6), nosec (S7); `via/commands/coverage_run.py` with computed step numbering (R3), single `NON_SOURCE_DIRS` (R4), dev extra includes coverage extra (R5); slow subprocess tests moved to tests/integration/test_coverage_run_e2e.py; `coverage/` untracked + ignored, Vitest reports to coverage/js
  - [x] Tests: python 1567 (was 1552) passed/2 skipped, vitest 128, Playwright 28
- **Blockers:** None
- **Consultations:** Switch (gate 0.3 next).

## Next Steps
- Switch: verify C16-C20, C24 on the 0.2a diff and `make security-scan-js` (gate 0.3).
- Tank: Task 0.4 commit after the gate. CHANGELOG entry is left to Task C.4 (Cypher).
- Neo next: Task 1.0 (reuse `safe_display`), 2.2 (reuse `write_via_file`), 2.2a (extend `source_roots.py`).
