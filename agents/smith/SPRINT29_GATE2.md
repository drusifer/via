# Sprint 29 Gate 2 (Smith) - Architecture/Design UX review of SPRINT29_PLAN.md

Verdict: APPROVE WITH CONDITIONS

Gate 1 conditions are all substantively addressed by an ADR or task. None is merely mentioned. The gaps are specificity and measurability, plus a few usability risks the plan introduces. None needs a redesign. Each fix is a task-text or verification edit that Morpheus or Mouse can make before the board is created.

## Gate 1 traceability

| # | Condition | Status | Note |
|---|---|---|---|
| 1 | Run matrix, flags, passthrough | Met, with defect (see R1) | Flags, mutual-exclusion error and `--js-arg` are concrete. The detection rule contradicts the degradation rule. |
| 2 | Degradation + banner | Partial (R2) | The message format is good. Banner text has no assertion. |
| 3 | Filter spec | Partial (R3) | `aria-pressed`, counts, default All, URL hash are listed. Verification is conditional ("if harness reusable"). |
| 4 | Per-language KPIs/thresholds | Met (R8 note) | `--slow-threshold-js` and the threshold shown on each card are specified. |
| 5 | Empty state + overlap note | Partial (R4) | Copy is not specified and there is no verification. |
| 6 | Namespace + failed tests | Partial (R5) | `PY`/`JS` badge plus path is good. Showing a failed JS test in the report is tested only at capture level. |
| 7 | Per-language clear + warning | Met (R9 note) | Task 1.3 has an injected-row test. The warning text is not asserted. |
| 8 | Fixtures, triage, budget | Partial (R6, R7) | Four fixture names exist but no task builds them. The budget is loose and unrepeatable. |
| 9 | `make test-coverage` w/o node | Partial (R10) | Verification is good but sits in the last phase. |

## Required changes (before Switch / Mouse)

1. **Fix the detection/degradation contradiction (ADR-29-8).** JS is "detected iff `package.json` lists vitest or a config exists, AND `node_modules/.bin/vitest` resolves". The degradation rule says "auto-detected JS with missing tool -> `JavaScript skipped: <cause>. Fix: <cmd>`". A repo that lists vitest but has no `node_modules` can never reach that message. Split the two steps: detect by intent (package.json or config), then resolve tools. The `Detected:` line should print `JavaScript (vitest) - not runnable: <cause>`. Add a test row to Task 2.2 for this exact case (vitest in package.json, no node_modules, expect the Fix line "npm install").
2. **Make the not-run banner a testable string.** Task 4.3 and ADR-29-5 must fix the literal text. A suggested form is `JavaScript: not run (<reason>)`, with the variants `showing results from <timestamp>` and `no data`. The banner must be visible without scrolling, above the KPI cards. It must be a text element, not colour only, and use `role="status"`. Stale-language KPIs and rows must also carry a visible "stale" marker. Task 4.3's verification must assert all three banner variants against the `node_missing` and `--no-js` fixtures.
3. **Make filter verification mandatory and specific.** Replace "Playwright smoke if `tests/e2e` harness reusable" with a required E2E check. The spec to assert: a `role="group"` with an accessible name, three buttons operable by Tab then Space/Enter, `aria-pressed` toggling, labels like `All (N) / Python (N) / JS (N)`, and one global state that changes KPIs, tables, heatmap, symbol lookup and charts together. Hash restore on reload. The count change should be announced (an `aria-live` region or equivalent). Say what happens to focus when the filter yields an empty table.
4. **Specify empty-state copy exactly, with a test.** There are three distinct states. (a) JS filter and JS not run: it names the reason and the fix. (b) JS ran and found zero tests. (c) No rows match other active filters. Each needs literal text in the plan and an assertion. The within-language-overlap note needs literal text and a placement (on the overlap section header).
5. **Show failed and skipped JS tests in the report, not only in capture.** Add to Task 4.1 or 4.3 a verification on the `js_only` fixture, which must contain one failing and one skipped test. The generated report must list both with a visible status text, `PY`/`JS` badge and path. State how `_classify_test` treats a failed test that has line coverage, so it is not shown as "healthy".
6. **Add a task that creates the four fixture projects.** `tests/fixtures/coverage_projects/{py_only,js_only,mixed,node_missing}` are referenced by Tasks 2.1, 2.3 and 4.4 but no task owns them, and Phase 2 depends on them. Add the task (Trin or Neo) at the start of Phase 2, or in Phase 1. It must say how `vitest` gets into the fixtures (committed `node_modules` is unlikely, a symlink to the repo's install is plausible). Matrix tests must `skipif` node is absent. State the fixture suite's total runtime ceiling (suggest under 30 s).
7. **Tighten the overhead budget (Task 2.4).** "<= +30% wall or +2 s, whichever is larger" on a 3.35 s baseline allows 5.35 s, roughly +60%. That is looser than the +10% prototype, and the budget will not catch a regression. Use "whichever is smaller", or a fixed ceiling (suggest at most +1.0 s or +30% on the repo's 109 tests). Compare like with like: `vitest run` against `vitest run` with the setup file, not `npm test` against the whole `via coverage run`, which includes indexing and report generation. Record the median of at least 3 runs.
8. **Protect the Python-only user from regression and noise.** The plan guards payload bytes (golden test) but not what the user sees. Add as testable acceptance criteria for a project with no JS:
   - The report shows no language filter, no "JavaScript: not run" banner and no "n/a (JS)" cards. It is visually identical to today's, apart from a version footer.
   - Progress shows only the steps that apply, for example `[1/4]`, not six steps with two skipped.
   - `Detected:` prints one line, `Detected: Python (pytest)`, and no JS warning appears.
   A project that has JS but where the user passed `--no-js` is the case that gets a banner.
   Also say in the release notes and `--help` that `via coverage run` now runs vitest automatically when it finds it. That behaviour change affects this repo's own `make test-coverage`.
9. **Define what ships if the cut line is hit (Phase 5 slides to Sprint 30).** Without 290, `JavaScriptAdapter.test_ast_info` returns `asserts=None`. The report must then show "assertion analysis: not available for JS" (on the test row and KPI card). It must not show `0 assertions`, a blank, or a clean smell count, which would read as "no smells found". Add this as a Phase 4 requirement so the Phase 4 release is honest. Also assert it in the Task 4.1 or 4.3 tests. In JS KPI cards, the `stmts/branches n/a (JS)` text should explain why (V8 has no executable-line denominator). Label "symbol coverage" so users do not compare it with the Python module percentage.
10. **Prove `make test-coverage` without node early.** Move the node-less check from Task 6.1 into Task 2.3, as soon as the run pipeline changes. Phase 6 is the last phase and the first to slip. The verification must scrub only the `node`/`npm` entries from `PATH`, not remove `python`/`make`, and must assert the skip notice text and exit 0.

## Notes (non-blocking)
- 7 phases is large but the sequencing is sound (seam, capture, import, report). Phase 0 in parallel and the Phase 5 cut line are the right controls. The midpoint trigger for the cut should name a date or task count so it is not a judgement call.
- Task 1.3's shrink warning should have its literal text asserted (`JavaScript: this import covers 12 tests, 100 were previously tracked`) in the test, not only the behaviour.
- `--python-only` and `--js-only` aliases double the flag surface. Acceptable, but `--help` should list them together on one line.
- `--js-arg` values starting with `-` need `--js-arg=--bail` form. Document it.
- The forced `isolate:true`/`pool:forks` override changes the user's test environment. The warning should also appear in the report footer, not only in the terminal.
- Task 4.4 (my UX review) needs the four fixtures first, which depends on R6.

## Re-gate
Mouse may build the board once R1-R10 are folded into the plan text. I do not need to re-review the whole document, only a diff against these ten items. My real-browser sign-off stays at Task 4.4.

---

## Re-check (Smith, after Morpheus revision; scope: R1-R10 only)

I read the cited task and ADR text, not only the 3b table.

| # | Result | Evidence |
|---|---|---|
| R1 | PASS | ADR-29-8 splits detect-by-intent from tool resolution and prints `JavaScript (vitest) - not runnable: <cause>` plus a Fix line. Task 2.2 has the exact test: vitest in package.json, no node_modules, Fix contains `npm install`, Python continues. |
| R2 | PASS | ADR-29-5 fixes the three literal banner forms, above the KPI cards, `role="status"`, `stale` markers. Task 4.3 asserts all three variants, `role="status"` and `stale` on the mixed, `--no-js` and `node_missing` reports. |
| R3 | PASS | Task 4.3 makes the Playwright E2E required (`bobp make test-e2e`). It lists group name, Tab and Space/Enter, `aria-pressed`, `All (N)/Python (N)/JS (N)`, global state, `aria-live`, hash restore, and focus on the empty-state message. |
| R4 | PASS | Task 4.3 gives literal strings for empty states (a), (b), (c) and the overlap note on the section header, and asserts all three. |
| R5 | PASS | Task 2.0 fixtures include failing and skipped tests. Task 4.1 adds the `failed` flag, which outranks all quality flags, so a failing test with line coverage is never `ok`. `skipped` is excluded from averages. Both render with status text, badge and path, and the test runs on `js_only`. |
| R6 | PASS | Task 2.0 owns the four fixtures: symlinked node_modules created by a pytest fixture, `node_missing` with no node_modules, `skipif`, 30 s ceiling checked with `--durations`. |
| R7 | PASS | Task 2.4: median of 3 or more runs, `vitest run` against the wrapper config, delta <= max(10%, 0.5 s) and <= 1.0 s absolute. Effective limit is about 0.5 s, tighter than my ask. |
| R8 | PASS | Task 2.3 asserts the one `Detected: Python (pytest)` line, steps `[1/4]..[4/4]`, no JS warning, and no filter, banner or n/a card in the HTML. ADR-29-8 and Task 6.1 document auto-vitest in `--help`, README and release notes. |
| R9 | PASS | Task 4.1 requires `asserts=None` and the text `assertion analysis: not available for JS` in Phase 4, with that text asserted. Task 4.3 has the V8 n/a explanation and the "symbol coverage" label. The Phase 5 cut line is now by task count (70%) as well as midpoint. |
| R10 | PASS | Task 2.3 runs `make test-coverage` with only node and npm scrubbed from PATH and asserts the skip notice text and exit 0. Phase 6.1 no longer owns this. |

### Verdict: APPROVE

All ten items have a concrete, measurable task or ADR. One non-blocking inconsistency remains. Section 5, Mouse item 4, still says "Task 2.4 overhead budget (<= +30% or +2 s)", which contradicts ADR-29-1 and Task 2.4. Morpheus or Mouse should correct it when building the board. Task 2.4 is the authority.

Mouse may build the board. My real-browser sign-off stays at Task 4.4.

---

## Delta re-check (Smith, Plan 3c + STORY-VIA-293/294, edits to 286/291)

Scope: ADR-29-9, ADR-29-10, Tasks 0.2a, 1.0, 2.2a, 2.3 CLI copy, C.4, 6.1, and the story text. R1-R10 re-checked at the end.

| # | Item | Result | Evidence / required change |
|---|---|---|---|
| D1 | `.tsx` routing and AC (293 AC1-5, Task 1.0) | PASS | Extension-only routing, `.ts` angle-bracket case kept, fixture that fails on pre-fix code, and the "same content as `.ts` still errors" test. All measurable. |
| D2 | `Parse warnings` output wording (ADR-29-9, Task 1.0) | FAIL (minor) | Format is clear and bounded (`Parse warnings: N file(s)`, `  <path>: <error>`, first 20, `+M more`). Gaps: (a) the `+M more` literal is not fixed, so it cannot be asserted. (b) The raw tree-sitter `<error>` text is opaque to users; use a plain message such as `syntax error near line N` and keep it short. (c) State that nothing is printed at zero warnings and that the exit code is unchanged. (d) 293 AC6 still says "Morpheus confirms the exact surface". The plan did confirm it, so close the AC. The HTML report should carry the same count, because step 1 output scrolls away. |
| D3 | Default flip to `auto`: ergonomics | FAIL | Three problems. (1) `--source .` is the advertised opt-out, but it is Python-only. The plan says `--source` never affects JS, and `validate_source_root()` rejects `.` segments, so there is no way to measure the whole JS project. Add `--js-source .` as an allowed literal, or document `--source . --js-source .` and make the validator accept it. (2) Bare `--source auto` resolves both languages while `--source pkg` affects only Python. State this once in `--help` and test it. (3) Ordering and separators of the printed lines are unspecified: say where they sit relative to `Detected:`, and use a comma-separated list for several roots. |
| D4 | Printed-line wording (ADR-29-10) | PASS with note | Four forms (auto, explicit, fallback, per-language) are literal and testable, and the source tag set is closed. Add to the fallback Note: `use --source/--js-source to choose`. It is currently a dead end. The Python auto line has no `(from ...)` tag, which is fine but asymmetric. Say so. |
| D5 | Discoverability for v0.2.0 users | FAIL | CHANGELOG `Changed` text (C.4), `--help` (0.2a, 2.3) and README (6.1) are good and verified by grep. Missing: a visible note in the report itself. Task 4.2 text and verification do not contain `source_scope`; it appears only in ADR-29-8/10 prose. A report reader (often not the person who ran the command) sees only a lower percentage. Required: the report header and every KPI card carry a `Source scope: <roots>` line, and the history comparison shows `source scope changed`. Put both in Task 4.2/4.3 with literal text and an assertion. A one-time stderr note on the first auto run after upgrade is optional. |
| D6 | Measurable ACs (294) | FAIL | The story file is stale. It still lists open questions (a) and (b), which the user has decided, and has no AC for the new default, the `--source .` opt-out, the fallback omit list, or the report note. 294 AC2 omits `--source` for Python. 286 AC4 credits "291 AC (Python half)", but 291 has only AC1-4 and no such AC; the plan's "291 AC5" does not exist either. Cypher must add: default-is-auto AC, opt-out AC (both languages), report-note AC, and 291 AC5, then close the open questions. AC3's exact wording must be quoted in the story. |
| D7 | Fallback via `.via/coveragerc` | PASS | User keys copied (`patch=subprocess`), tested. Writing under `.via/` only. Fine. |

### R1-R10 status
R1-R7, R9 and R10 unaffected: PASS. R8: PASS in intent (baseline moved to explicit `--source .`, extra `Auto-detected Python sources` line asserted), but the baseline run reproduces v0.2.0 only for Python; with JS present the baseline needs `--js-source .` (see D3).

### Verdict: APPROVE WITH CONDITIONS
Required before Mouse builds the board: (1) D3 JS whole-project opt-out plus the `--help` one-liner; (2) D5 report-visible `Source scope` line and `source scope changed` moved into Task 4.2/4.3 with literal assertions; (3) D6 story updates (Cypher); (4) D2 fix the `+M more` literal and user-readable parse error text. D4 fallback hint is non-blocking. Task 4.4 real-browser sign-off stays.

---

## Final verify (Smith, D2-D6 + R1-R10 regression; plan, stories and task.md read together)

| # | Item | Result | Evidence / remaining defect |
|---|---|---|---|
| D2 | Parse warnings format | PASS (clean-up) | ADR-29-9 and Task 1.0 "Output contract" fix `Parse warnings: <N> file(s)`, `  <path>: <message>`, `syntax error near line <L>`, max 20, literal `  +<M> more`, nothing at zero, exit code unchanged, report header count in Task 4.3. Defect: Task 1.0 (plan and task.md) still carries the old sentence (`<path>: <error>`, `+M more`) before the new contract, so one task states two formats. Delete the old sentence. Task 1.0 Verification only says "prints no warning"; point it at the broken-file literal test. |
| D3 | `--js-source .`, scope text, ordering | PASS (plan) | ADR-29-10: `.` accepted by both flags, baseline `--source . --js-source .`, one-line `--help` asserted verbatim (Task 2.3), lines print after `Detected:` and before `[1/N]`, comma-space separated, Python first. Task 2.2a asserts `--js-source .` measures the whole JS project. Story side is still open (see D6). |
| D4 | Printed lines + fallback hint | FAIL | Plan fallback: `Note: no <Python\|JS> source directories detected; measuring the whole project (excluding tests, .venv, node_modules, build output). Use --source/--js-source to choose.` Story AC10: `Note: no <Python\|JS> sources auto-detected; measuring the whole project (use --source/--js-source to choose)` and asserts lowercase `use --source/--js-source to choose`. Different wording and case, so the two tests cannot both pass. No task verification asserts the hint text. Pick one string (the plan's is the more informative), copy it into AC10, and add a literal assertion to Task 0.2a/2.2a Verification. The asymmetric Python line (no tag) is documented, fine. |
| D5 | Report-visible scope | PASS | Plan Tasks 4.2/4.3 and task.md: `Source scope: <roots>` on header and every KPI card (auto, fallback, whole-project variants asserted); `source scope changed (was <old>, now <new>)` asserted for legacy-vs-auto. Nit: the plan's Task 4.3 trace omits STORY-VIA-294 AC12; task.md Task 4.2 comment "plan's line omits this" is now stale. |
| D6 | Story ACs measurable and consistent | FAIL (minor) | Present: 291 AC5, 293 AC6/AC7, 294 AC8-13 (default, override, fallback, opt-out, scope, safe_display); 286 AC4 now resolves. Remaining: (a) AC11 still says "Proposed (Morpheus to confirm)" and offers `--source all`; OQ-11 is still listed open although ADR-29-10 decided `--js-source .`. Close both and drop `--source all`. (b) AC10 wording mismatch (D4). (c) AC12 has no literal for `Source scope:`; quote the plan's. (d) 293 AC6 says "Final format owned by Morpheus", now decided; quote the contract. (e) Story header still "Draft, awaiting Smith Gate 1". (f) Trace gaps: Task 2.3 and Task 0.2a cite 294 AC1-4/AC6-7 only, not AC8-13; Task 4.3 omits AC12. Flag names (`--source`, `--js-source`, `--no-js`, `.`), `auto` tags, and ADR/AC numbers otherwise agree. |

### R1-R10 regression
No regression. R1, R2, R3, R4, R5, R6, R7, R9, R10 unchanged. R8 still holds: the Python-only baseline is now the explicit `--source .` run, and the `py_only` run asserts one `Detected:` line, one `Auto-detected Python sources:` line, `[1/4]..[4/4]`, and no JS banner, filter or n/a card. Cosmetic: Task 2.3 text repeats "and `--js-source` (JS only, default `auto`)" twice; dedupe.

### Verdict: APPROVE WITH CONDITIONS
No design or UX change is needed. Four text fixes, none blocking Mouse's board or Phase 0 start, but all must land before Task 1.0 and 0.2a tests are written, since they assert these strings:
1. Cypher: AC10 string equals the plan's Note; close AC11 and OQ-11 on `--js-source .`; quote literals in AC6/AC12; add trace IDs.
2. Morpheus/Mouse: remove the stale Task 1.0 sentence; add the literal hint assertion to Task 0.2a/2.2a; dedupe Task 2.3.
Task 4.4 real-browser sign-off stays.

---

## Final confirm (Smith, D4, D6, D2; character-for-character grep)

| # | Item | Result | Evidence |
|---|---|---|---|
| D4 | Fallback Note identical across plan, task.md, story AC10 | PASS | `Note: no <Python\|JS> sources auto-detected; measuring the whole project (use --source/--js-source to choose)` found once each in plan ADR-29-10 (line 100) and story AC10 (`grep -cF` = 1/1). task.md Tasks 0.2a and 2.2a assert the same string with `Python` substituted for the placeholder (verbatim assertion). Old "source directories detected ... Use --source" text: 0 hits in plan, task.md, story. |
| D6 | Story 294 closed and traceable | PASS | AC11 final (no "Proposed", no `--source all`); OQ-11 CLOSED (story line 142). AC6 literals (`Parse warnings: <N> file(s)`, `  <path>: <message>`, `syntax error near line <L>`, `file too large to parse`, `  +<M> more`) and AC12 literals (`Source scope: <roots>`, `Source scope: Python via; JS via/web/static`, `Source scope: whole project (fallback)`, `source scope changed (was <old>, now <new>)`) each present in plan and story, identical. Trace IDs on AC8-13 (Tasks 0.2a, 2.2a, 2.3, 2.5, 4.2, 4.3, C.4, 6.1) all exist in task.md. |
| D2 | Old Task 1.0 sentence deleted | PASS | `<path>: <error>` and `+M more`: 0 hits in plan and task.md; only the Output contract remains. |

### Verdict: APPROVE
No conditions remain. Task 4.4 real-browser sign-off stays at sprint close. Nit (non-blocking): task.md carries only the Python instance of the Note and not the `<Python|JS>` template; add a JS-instance assertion in Task 2.2a.

---

## R7 amendment re-gate (Smith, 2026-12-16; ADR-29-1 A1, Task 2.4, plan R7 row)

**Honest and measurable: yes.** The amendment replaces a unit that did not fit (percent of wall time) with the measured cause (about 6.6 ms per test, one `takePreciseCoverage` per test). It reports the failing case openly (+0.85 s, +39%) and states a mechanism. Task 2.4 has a command (`vitest run` vs the wrapper config, median of at least 3), requires recording plain, capture, per-test ms and script count, and keeps a hard +1.0 s ceiling on this repo (0.15 s of headroom). The 8 ms figure is a named regression guard, with a Phase 5 re-measure.

**Not a rubber stamp, with caveats.**
1. The per-test clause is an OR with the percent clause, and the 1.0 s ceiling applies only to this repo. For any other suite the budget is effectively 8 ms x tests; a 1000-test suite may pay about 8 s and still pass. That is acceptable only because the user is told (item 2). Say so in A1.
2. The ">500 tests" Note is the user-facing half of this decision, and it has no owner task, literal text or assertion in Task 2.4 or the Neo tasks. As worded ("per-test capture adds about 7 ms/test on jsdom suites") it states a rate but not the consequence or the escape. Required wording: `Note: <N> JS tests; per-test capture adds about 7 ms per test (about <S> s here). Use --no-js to skip JS or --js-arg <file> to scope the run.` Print it before the JS step starts (so the wait is explained), once, to the same stream as `Detected:`, and escape through `safe_display`. Add a test with a fixture of 501 tests (or a patched count) asserting the literal and that it is absent at 500. 500 tests is only about 3.5 s, so the threshold is reasonable.
3. Stale numbers: plan ADR-29-1 line 25 still says 109 tests and "whichever is larger"; unify on 129 and A1.
4. `--js-granularity file` is deferred; list it as a Sprint 30 backlog item with the 1000-test cost so the decision is traceable.

### Verdict: APPROVE WITH CONDITIONS
Conditions 2 (Note text, owner and test) and 3 (stale numbers) before Task 2.4 closes; 1 and 4 are one-line edits. Trin's recorded numbers on the real repo remain the pass/fail evidence.
