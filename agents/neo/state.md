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
- **Update (Phase 2 review follow-ups done):** Morpheus required 1-3 + nits and Switch S-A/S-B/S-D (+S-C/S-G/S-H) fixed: strict in-project vitest (fixtures now use a project-local node_modules: real vitest copy + symlinked deps, see `tests/coverage_projects.link_vitest_modules`), vitest>=4 gate, `unmapped_files` warning, explicit `--js-source` overrides excluded dirs, exclusions shared via `.via/js/config.json`, digests in `via/data/js/SHA256SUMS` (`make js-pins`), finite `--js-timeout`, `/proc`-based sweep of detached children, watcher re-index serialised (real bug behind the TestUAT62 flake). Awaiting Trin 2.4 and 2.7.
- **Update (Phase 2, Tasks 2.1/2.2/2.2a/2.3 done, committed locally cede6f3, 64791a3, 7bc51ca):** `via/commands/js_runner.py` (detect by intent at root or one subdir such as `web/`, resolve node + project-local `.bin/vitest`, `vitest run` via Popen argv/shell=False/process-group timeout, `--js-arg` deny-list, `.via/js` via safe_write), `via/data/js/{via_vitest_setup,vitest.via.config}.mjs` (V8 precise coverage per test; source maps decoded in the setup file because Vitest's SSR transform shifts V8 lines; hash-pinned in `tests/unit/test_js_capture.py`, update the hashes whenever either file changes), JS roots in `source_roots.py` (coverage.include > tsconfig > index > whole project), `coverage run` flags/steps, flush fix for piped Parse warnings. Deviations: trace-mapping not used (own VLQ decoder); `coverage.include` is only known after vitest loads its config, so its tier is applied post-run; JS-only report step is a Note until Phase 4; setup-file pruning only for explicit `--js-source`. Awaiting Trin 2.4 (overhead budget) and Switch 2.5.
- **Update:** Trin Phase 1 UAT defects D1-D4 fixed: partial-parse symbols stored + warning kept (STORY-VIA-293 AC6), all indexing/watch/discovery logs through safe_display, parse warnings persisted in index metadata so incremental runs and `coverage run` step 1 still report them, e2e UX shots go to gitignored test-results (`make ux-screenshots` refreshes tracked baselines). Awaiting Trin re-UAT and Switch re-gate.
- **Update:** Switch S8 + Morpheus nits fixed (iterative body analyzers and `node.has_error`, deep-nesting regression tests; adapter/label/index nits). Declined adding idx_test_runs_language to CREATE_INDEXES (breaks v8 upgrade: indexes run before ALTER); comment added. Fixed flaky test_web_server port-pair test. Awaiting Switch re-gate and Trin UAT 1.5.
- **Update:** Tasks 1.2 (adapter seam, `via/commands/test_languages.py`, additive payload keys `lang/kpis_by_lang/languages`, golden unchanged) and 1.3 (schema v9, per-language store methods and import_contexts) done and committed locally; awaiting Morpheus Task 1.4 review.
- **Status:** Sprint 29 Task 1.0 done and committed locally (TSX grammar routing + visible `Parse warnings`).
- **Assigned to:** Neo
- **Description:** ADR-29-9: `.tsx` -> `language_tsx()` (lazy class-cached `_tsx_parser`), `_get_parser` ValueError on unknown key, `get_tree_sitter_parser(path)` accessor for Task 5.2, `ParseResult.parse_error_line`, `via/core/parse_warnings.py` (`Parse warnings: N file(s)`, 20 cap, `+M more`, safe_display), `IndexingStats.parse_warnings`, printed by `via index` (coverage run step 1 inherits it). Report-header count (Task 4.3) can read `stats.parse_warnings` later.
- **Also:** Playwright artifacts to gitignored `tests/e2e/test-results/` (`screenshot: only-on-failure`; auto screenshots untracked, ux-*.png kept); `test_safe_display` strict-codec assert; `react/no-danger` NOT enabled (no TSX in repo, needs eslint-plugin-react; note stays in task.md for Tank).

## Next Steps
- Switch: verify C16-C20, C24 on the 0.2a diff and `make security-scan-js` (gate 0.3).
- Tank: Task 0.4 commit after the gate. CHANGELOG entry is left to Task C.4 (Cypher).
- Neo next: Task 1.0 (reuse `safe_display`), 2.2 (reuse `write_via_file`), 2.2a (extend `source_roots.py`).
