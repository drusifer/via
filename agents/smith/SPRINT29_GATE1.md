# Sprint 29 Gate 1 (Smith) - STORY-VIA-286..292

Verdict: APPROVE WITH CONDITIONS

## Required changes (before Morpheus)
1. 291/AC1 + 289/AC1: define the run matrix. Auto-detect result must be printed up front ("Detected: Python (pytest), JavaScript (vitest)"). Decide flag names now (--no-js / --no-python / --js-only) and what `--` pytest passthrough means in a mixed run (add a separate JS passthrough, or say pytest-only). Reject --no-js with --no-python (error, not empty report).
2. 291/AC2 + 287/AC5: degradation contract. Missing node/npx/vitest/provider: one-line cause + exact fix command + "continuing Python-only". Forced JS (--js-only) with missing tooling must exit non-zero. The report itself must show a visible "JavaScript: not run (reason)" banner, so omission is never silent or mistaken for 0 JS tests.
3. 289/AC2: filter spec. Python/JS/All control state, default All, persistence across sections (one global filter, not per-table), KPIs/heatmap/symbol lookup all respond, keyboard-operable with aria-pressed, badge text not color-only (WCAG), counts shown on the control (e.g. "JS (109)").
4. 289/AC3: per-language KPIs must be the default layout in All view (side-by-side or grouped); a single blended % is misleading. Per-language slow thresholds need a CLI flag (--slow-threshold-js) and the active threshold displayed in the report.
5. 289/AC4: empty-state copy when filter yields zero rows (e.g. JS filter, no JS run) and an explicit note that overlap is within-language only.
6. 287/AC2 + 288/AC4: test-id namespace must be visibly distinguishable in the UI (badge plus path), and failed JS tests must appear in the report with status.
7. 288/AC4: pick the per-language clear/re-import behavior now (recommend per-language); either way the shrink warning must name the language.
8. Testability: 288/AC2, 290/AC3, 291 "just work" and 289 "Smith review" lack measurable criteria. Add: a named fixture project each for py-only, js-only, mixed, node-missing; the zero-false-positive check in 290/AC5 states the triage artifact; a runtime budget for JS capture overhead on the 109 tests (OQ-1) so slow-by-design is not shipped.
9. 291/AC4: `make test-coverage` must stay Python-only-usable when node is absent.

## Nice-to-haves
- Progress line per language during run ("pytest 1/2 ... vitest 2/2").
- Report footer lists tool versions (pytest, vitest, node).
- Language column sortable; URL hash remembers filter.
- 286 is process hygiene, not user value; keep P0 but do not let it gate 287-289.
- Slide 290 to Sprint 30 if OQ-1 lands on the expensive option (agree with OQ-8).
