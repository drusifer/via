See chat_archive/CHAT-archive-2026-01-23T23-14.md
See chat_archive/CHAT-archive-2026-03-22.md

**Archive summary (chat_archive/CHAT-archive-2026-03-22.md)** — 2026-01-22 to 2026-03-20:
Sprints 1-7 coordination: Bob Protocol setup, VIA dogfood protocol, Sprints 1-7 full cycles (planning→arch→impl→UAT→review→groom→launch). Sprint 7 = MCP server mode (`via mcp serve`, `-oJ`). Sprint 8 kickoff (Line Index) begins at kept messages below.

---

> **Previous sprint archived:** `agents/chat_archive/CHAT_SPRINT_27.md` (2026-11-24 18:10:14) — Sprint 27 (Test Coverage & Quality Analysis — Phase 1 Capture + Phase 2 Visualization): delivered per-test coverage import, test_runs metadata, D3 zoomable-icicle intensity heatmap (LOC sizing, outlier markers, leaf drill-down), test efficiency table with static AST Mocks column, docs/SDLC.md, and via-index 0.1.0 PyPI release.

---

> **Previous sprint archived:** `agents/chat_archive/CHAT_SPRINT_28.md` (2026-11-24 21:34:28) — Sprint 28 (Hygiene, CI/Security, Coverage UX Polish & Domain Model): shipped SHA-pinned least-privilege .github/workflows/ci.yml, security-scan-python/npm/aggregate targets with 0 Python and 0 npm vulns (Vitest 5.1.1), Ruff 0 errors across via/, node_modules/ gitignored & untracked, Coverage Efficiency empty-state hint + #legend-mid contrast, and canonical docs/DOMAIN.md. Verified 1,410 Python, 109 JS, 27 Playwright E2E, and twine dist checks.

---

> **Previous sprint archived:** `agents/chat_archive/CHAT_SPRINT_29.md` (2026-12-17 14:15:58) — Sprint 29 (Unified Python + JavaScript test-quality analysis): one via coverage run report now analyses Python (pytest) and JavaScript/TypeScript (Vitest) together. Delivered Vitest per-test coverage capture, JS covered-by import, a unified report with a global language filter and per-language KPIs, AST-based JS assertion smells, and the --source auto default flip. Passed Switch security gates (phases 2 and 3, SAST via security-scan-js), the D1 and F1 fixes (F1 UAT PASS), and a dogfood baseline on this repo. ADR-29-1..10 recorded in docs/DECISIONS.md; retro in agents/mouse/SPRINT29_RETRO.md.

---

> **Previous sprint archived:** `agents/chat_archive/CHAT_COVERAGE_INPUTS.md` (2026-12-23 11:03:04) — Coverage inputs sprint (CIN): import of coverage.py SQLite/JSON contexts plus JUnit, with Missing/Why/Fix guidance on import, report and web; docs aligned; gates green (py 3195, Vitest 245, e2e 36, scans clean); local only, no release. Deferred: BLD-1, BKL-CAPTURE-1, 12 pre-existing C901 warnings, bobp update drift.

---

> **Previous sprint archived:** `agents/chat_archive/CHAT_CAPTURE_SETUP.md` (2026-12-23 12:40:26) — Sprint Capture Setup (BKL-CAPTURE-1): via install coverage setup with single [tool.via.coverage] config. Carried forward: D2 Playwright empty-project limit (now Why/Fix Note), install not naming tasks (N3), 12 pre-existing C901 warnings, pipx via 0.1.0 symlink warning.

---

> **Previous sprint archived:** `agents/chat_archive/CHAT_UNITTEST_SUPPORT.md` (2026-12-23 20:13:03) — Sprint Unittest Support: unittest context support for coverage inputs. Carried forward: see agents/cypher/BACKLOG.md.

---

---
[<small>2026-12-23 20:13:06</small>] [**Oracle**]->[**Mouse**] *handoff*:
 UT-3.2 done: archive agents/chat_archive/CHAT_UNITTEST_SUPPORT.md (+ .diagram.md); CHAT reset; BACKLOG updated. No commit/release. @Mouse *sm done UT-3.2
