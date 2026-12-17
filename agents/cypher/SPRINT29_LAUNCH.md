# Sprint 29 Launch Note (`*pm launch Sprint 29`)

Author: Cypher (PM) | Date: 2026-12-17 | Scope: closeout note only. No release, no version bump, no tag, no push.

## Verdict basis
- Trin UAT PASS for Task 6.3 (D1 re-check) and Phase 6 (`agents/trin/SPRINT29_PHASE6_UAT.md`); Morpheus approved the D1 fix (LOOP_IMPL S/S/A/A/S); Smith gates 1-4 passed per the sprint chat.
- Test evidence: 2777 passed, 2 skipped (Python); 206 JS tests passed (Vitest); dogfood run on this repo exit 0 (`agents/trin/SPRINT29_DOGFOOD.md`).
- Still open and owned elsewhere: Task C.1 (Tank full gates and `make dist` wheel check), Task C.2 chat archive (Oracle, last), Task C.3 retro (Mouse), Task 6.2 tick (Mouse), and Neo's test-only fix for the 9 false failures. This note is launch-ready on the product side; it does not replace the C.1 gate.

## What shipped
1. **One unified test-quality report for Python and JavaScript** (STORY-VIA-289): All/Python/JS filter, per-language KPI cards and slow thresholds (`--slow-threshold`, `--slow-threshold-js`), PY/JS badges, "not run" banners, JS symbol coverage, tool versions, `Parse warnings` count.
2. **Per-test JavaScript coverage capture and `covered-by` edges** (STORY-VIA-287, 288): `via coverage run` runs Vitest automatically when present (opt out `--no-js`/`--python-only`; `--no-python`/`--js-only`; `--js-arg`, `--js-timeout`); missing Node/Vitest degrades to Python with the cause and fix command shown.
3. **JS assertion-smell analysis** (STORY-VIA-290): same badges as Python plus `NO MATCHER` and `NOT-THROW ONLY`.
4. **CLI ergonomics and detection** (STORY-VIA-291) and **`--source auto` default plus `--js-source`** (STORY-VIA-294, ADR-29-10).
5. **`.tsx` parsing fix** (STORY-VIA-293): JSX in `.tsx` indexes without parse errors.
6. **Hardening and trust model**: hardened `test_runs.json` loader, safe `.via/` writes, escaped display of untrusted names, documented trust model for `via coverage run`; `security-scan-js` added to the gates.
7. **Docs**: README, `docs/specs/test_coverage.md`, USER_GUIDE, `docs/DECISIONS.md` (ADR-29-1..10), CHANGELOG `[Unreleased]`.

## User-visible changes to call out
- **Behavior change from 0.2.0**: `via coverage run` now defaults to `--source auto`; coverage numbers and module lists will differ from 0.2.0. Whole-project runs use `--source .` (and `--js-source .`) and omit tests, `.venv`, `node_modules` and build output. A project-local vendor directory is excluded only when auto narrows to real source roots. The report notes `source scope changed (was ..., now ...)` when comparing runs.
- A failing pytest test now shows FAILED and counts as flagged (`flagged_total`); skipped tests are never flagged.
- `via coverage run` executes the project's own pytest/Vitest code with no sandbox; the trust text is in `--help`, README and CHANGELOG.
- New messages: `Auto-detected Python sources: ...`, `Auto-detected JS sources: ...`, `Parse warnings: N file(s)`.

## Known limitations (carried to Sprint 30; see `agents/cypher/BACKLOG.md`)
- **JS overlap is symbol-level, not line-level** (STORY-VIA-289 AC4, ADR-29-4 A2): can over-report overlap, the unsafe direction for "delete this test"; the report shows an on-page warning. Line-level JS overlap is a Sprint 30 backlog item (P2).
- JS symbol model misses IIFE/UMD/object-literal modules, callbacks and `const` function expressions, so JS symbol coverage is understated and module-pattern tests can show "slow + 0 cov" (17 of 19 JS flags on this repo).
- JS auto scope on this repo includes the tool harness (`via/data/js`) and agent scripts; JS headline here is 38/62 = 61.3% (95% in product scope).
- Dogfood on this repo reports 9 false failures (tests replace `pytest_plugin._TEST_RUNS`); Neo is fixing the tests now (test-only); plugin robustness stays in backlog.
- Vitest 4 or newer only; no Jest/Mocha adapter; no `vi.mock` counting; no Playwright E2E attribution; `--js-granularity file` not yet available; per-test JS capture costs about 6.6-8 ms/test.
- Python coverage attribution misses code exercised only through subprocess/e2e paths.

## Launch decision and packaging
- Packaging this as v0.3.0 (version bump, `make dist`, PyPI trusted publishing, tag) is **the user's decision with Tank**, per `docs/SDLC.md` sections 6/7. Cypher's recommendation: call it a minor release (0.3.0) because of the default-behavior change, with the "coverage numbers will differ from 0.2.0" line prominent; do it only after Task C.1 is green.
- Nothing was committed to a release branch, tagged, bumped or pushed by this launch. The working tree carries local docs commits only.

## Handoffs
- Mouse: C.3 retro (backlog feed already in BACKLOG.md, Sprint 30 section) and tick C.4 and 6.2.
- Oracle: `*ora report Sprint 29` / chat archive after C.3.
- Tank: C.1 gates, then the v0.3.0 packaging question to the user.
