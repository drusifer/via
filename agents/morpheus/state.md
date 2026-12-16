# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Recent decisions:**
  - Co-authored canonical `docs/DOMAIN.md` (`STORY-VIA-285`) with Cypher covering all 4 bounded contexts (`Indexing`, `Querying`, `Test Quality`, `Presentation & MCP`), 1:1 code-verified glossary, Mermaid context map and file lifecycle `stateDiagram-v2`, 3 aggregates + invariants, 4 domain events, and 4 documented architectural drifts.
  - Approved Phase 1 (`via/db/store.py` & 6-module helper decomposition) and Phase 2 (Coverage UX) code reviews (`rubric LOOP_IMPL: SCOPE=S TESTS=S QUALITY=S DOCS=S HANDOFF=S`).
- **Key findings:**
  - Smith approved `docs/DOMAIN.md` (`rubric DOMAIN: LANG=S BOUND=S INVAR=S STATE=S EVENT=S`); Oracle linked it from `README.md`.
  - The 4 documented drifts (`SymbolType` enum vs DB kinds, `MatchRecord` presentation coupling, `DatabaseStore` multi-concern concentration, dual `Relation`/`ReferenceType` + on-demand Test Quality split) are now tracked as optional Sprint 29+ backlog candidates in `agents/cypher/BACKLOG.md`.
- **Important notes:** Sprint 28 closed and launched; awaiting explicit user commit/push authorization.

## Current Task
- **Status:** Complete (Sprint 29 plan step 3 delivered)
- **Assigned to:** Morpheus
- **Started:** 2026-12-15
- **Description:** `*lead plan` Sprint 29 (unified Python+JS test-quality): ADR-29-1..8 + phased board in `agents/morpheus/SPRINT29_PLAN.md`. Prototype proved in-process V8 per-test coverage (+~10% overhead, lines preserved by Vitest transform).
- **Progress:** 100% — Switch final verify N1-N8/G1 applied (helpers built in 0.2a, C21 in 3.2/3.4, C26 gate at 5.4, task.md C16-C26 rows); Smith D2-D6, Switch C16-C26 (section 3d, new Task 1.5, Task 0.3 after 0.2a) and Mouse fixes folded in; user's FINAL decisions (default `auto`; fallback omit tests/.venv + standard excludes) recorded in ADR-29-10, Task 0.2a, R8, risks, CHANGELOG (C.4); ADR-29-9 (.tsx routing, STORY-VIA-293) and ADR-29-10 (source roots, 291 AC-src) added; Gate 2 conditions R1-R10 folded into plan (section 3b); awaiting Smith diff re-gate, then Switch, Mouse.
- **Blockers:** None
- **Consultations:** Cypher, Neo, Trin, Switch, Smith, Oracle, Mouse.

## Next Steps
- **Immediate next action:** Smith Gate 2 on `agents/morpheus/SPRINT29_PLAN.md`, then Switch, then Mouse.
- **Waiting on:** Smith Gate 2
- **Planned work:** Optional Architecture Tech Debt sprint addressing `docs/DOMAIN.md` §3 drifts if prioritized.

## Task 0.2 review (Sprint 29 Phase 0 diff) - 2026-12-15
- **Verdict:** Approve with required changes (Phase 0 architecture sound; boundaries clean: safe_display/safe_write in core, source_roots/coverage_rc in commands, plugin shipped in package).
- **Required (Neo):** R1 `safe_display` must escape category `Cs` (lone surrogates from non-UTF8 filenames crash `print`; verified `UnicodeEncodeError`); R2 `via/pytest_plugin.py` writes `.via/test_runs.json` with plain `write_text` - route through `write_via_file` (C6 symlinked `.via`); R3 before Phase 2 split `run_pipeline` into a step list (hardcoded `[1/4]..[4/4]`) and move discovery + pipeline out of `coverage.py` into `coverage_run.py`; R4 one exclusion source (`_NON_SOURCE_DIRS` vs `source_roots._EXCLUDED_TOP_DIRS`); R5 `coverage` extra: `dev` should include `via-index[coverage]` (no duplicated pins).
- **Nits:** ellipsis exceeds `limit` by 3; mid-file `import os # noqa: E402` and compound `assert a and b` in test_coverage_run_pipeline.py; subprocess e2e tests live under unit/ (slow); source_roots re-lists Cc/Cf/Zl/Zp; Windows `commonpath` ValueError; `ownValue` docstring wording.
- **JS DOM rewrite:** behaviour parity confirmed (badge spacing, `fmt`, sort via `ownValue`); closes innerHTML injection of `symbol_type`/`line_number`. Mermaid `innerHTML` suppression comment is right only because `initialize` omits securityLevel (default strict) - pin `securityLevel: 'strict'` explicitly.
- **Decisions:** (a) commit `.agents`, `.claude/agents`, `.codex/agents`, `.gemini/agents` (generated team config, referenced by AGENTS.md); add `.claude/settings.local.json` to repo `.gitignore` (today only the user's global ignore covers it). (b) untrack `coverage/via-test-quality-report.html` (1.1 MB regenerated artifact) and ignore `coverage/`; point Vitest `reportsDirectory` at a subdir (`coverage/js`) because Vitest `clean: true` wipes the dir.

---
*Last updated: 2026-12-15*
