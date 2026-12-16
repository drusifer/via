# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Recent decisions:** Sprint 29 Task 2.0 done: eight fixture projects under tests/fixtures/coverage_projects (py_only, js_only, mixed, node_missing + py_src_layout, js_src_layout, monorepo, nothing_found); helpers tests/coverage_projects.py, fixture `coverage_project` in tests/conftest.py.
- **Key findings:** vitest 5 uses `oxc.jsx` (classic, local h()) for .tsx; node_modules symlinked per tmp copy; 20 fixture tests in 8 s; make test 1657 pass/1 skip.
- **Important notes:** pyproject norecursedirs added so repo pytest ignores fixture projects. Conditional-only smell in parse-warnings e2e test fixed.

## Current Task
- **Status:** Complete
- **Assigned to:** Trin
- **Description:** Sprint 29 Task 2.0 fixtures.
- **Progress:** 100%
- **Blockers:** None

## Next Steps
- **Immediate next action:** Neo uses fixtures for Tasks 2.1-2.3; Trin verifies Phase 2 afterwards.
- **Waiting on:** Neo

---
*Last updated: 2026-12-16*
