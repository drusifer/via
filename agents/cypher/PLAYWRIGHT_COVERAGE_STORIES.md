# Sprint User Stories — Playwright Coverage and Assertion Evidence

- **Branch** — `main` under the project SDLC
- **Source** — Owner request on 2026-12-21 and the [Playwright coverage plan](../morpheus/PLAYWRIGHT_COVERAGE_PLAN.md)
- **Status** — Draft for Smith Gate 1

## Goal

VIA users can find browser cases alongside their existing test results and understand the evidence each case produced. They can identify unchecked webpage behaviors and elements, and opt into a scoped experiment that measures Chromium JavaScript execution by test.

## Assumptions made for the owner

- Use the current 35 Chromium cases as the baseline. Start assertion mapping with the Query, Coverage and Test Quality Report flows in the existing specs.
- Deliver runner results first. Requirement and DOM outcomes share test identities and evidence, and can be verified without the optional JavaScript pilot.
- Keep the current pytest and Vitest workflow as the default. The browser pilot is opt-in and limited to verified local JavaScript assets.

## STORY-VIA-PW-1 — Browse browser and existing runner results together

**As a** VIA contributor, **I want** ordinary Playwright result rows in the report **so that** I can find failures and see the time spent on browser checks alongside the rest of the suite.

### Acceptance Criteria

1. A complete run of the existing Chromium suite imports 35 logical cases. Each row carries its runner, project, navigable repository-relative spec path, full title path, recorded result and duration. Repeated configured cases remain distinguishable, while retry attempts appear under the logical case and contribute their total time once.
2. Reimporting pytest, Vitest or Playwright preserves the other runners’ rows, existing IDs and coverage links. A database created before runner ownership can still be opened and reimported. Legacy report runs remain usable.
3. A completed run with failed tests supplies current rows. Skipped, timed-out, interrupted, flaky and expected-failure outcomes remain distinguishable. Filtered, sharded or interrupted captures identify their selection and retain the completed full-run inventory.
4. Malformed or unsafe imports and missing-browser or server setup failures leave earlier results intact and distinguishable from current results. Out-of-project paths are rejected. Raw attachments, logs and browser content stay outside the report payload. `@Switch`
5. The Runner filter shows which results contribute to test counts and time. Result-only cases show coverage availability without contributing zero-coverage flags, overlap or breadth. A changed result is detectable in history even if source coverage is unchanged, and comparisons specify compatible runner scope.
6. An explicit coverage-run option imports the local Playwright results. The default pytest/Vitest workflow and the standalone E2E entry point remain usable. `@Tank` `@Switch`

## STORY-VIA-PW-2 — See which webpage requirements have current evidence

**As a** maintainer, **I want** to trace each reviewed webpage requirement to the tests that assert it **so that** I can find behavior we still need to verify.

### Acceptance Criteria

1. The scoped inventory distinguishes declaring the Query Run control, rendering a matching result after Run, keyboard operation of the report language filter, and the placement of its focus ring. Each requirement links to the relevant ordinary test rows and identifies assertion evidence where available.
2. Static and browser assertions can support the same requirement, which counts once in requirement totals. A static markup check can supply requirement evidence even without measured code coverage.
3. Fixtures exercise **Missing test**, **Not run**, **Failed** and **Verified**, with stale evidence and flaky execution visible. A failed or partial run with only a whole-test outcome leaves its targets unverified and displays an assertion-specific failure only when an assertion outcome supports it.

## STORY-VIA-PW-3 — Find page elements without a verified assertion

**As a** maintainer, **I want** page-level asserted DOM coverage based on indexed source elements **so that** controls missing from every test remain visible as gaps.

### Acceptance Criteria

1. Open the report HTML or the embedded web-app template in VIA. Eligible indexed elements include elements with IDs or classes and semantic controls or landmarks, with navigable source locations. Indexing reads the owned sources without executing them. A fixture demonstrates two source elements sharing a class claim separate source occurrences. `@Switch`
2. The selected page or template shows the number of distinct eligible occurrences with a current passing assertion and the total number of eligible occurrences, including a fixture control absent from every test. A controls-only selection applies the same calculation. The report shows uncovered elements and distinguishes unavailable coverage, empty scope and measured zero.
3. Repeated rendered instances and multiple assertions of the same source occurrence add at most one to the numerator. A static markup assertion and a browser assertion use the same source identity when verified. Test evidence can support an element and a requirement, with separate DOM and requirement totals.
4. A passive DOM observation, click or locator alone earns no assertion credit. A markup or visibility assertion can provide credit for the element it checks. Clicking Run and checking the results can verify the query behavior, with element credit assigned to the results that were asserted. Failed, stale, ambiguous and runtime-only evidence earns no current credit. The report exposes unmapped and stale evidence with its available context.

## STORY-VIA-PW-4 — Measure Chromium JavaScript execution by test in an opt-in pilot

**As a** VIA contributor, **I want** evidence that browser code execution belongs to a particular test **so that** I can trust browser `covered-by` links alongside Vitest links.

### Acceptance Criteria

1. In the opt-in pilot, one real Query test acquires ordinary `covered-by` links to verified local JavaScript symbols, and an unrelated control acquires none of those links. The links are observable through the existing query and report drill-down. An affected scenario retains attributable capture through any navigation it requires.
2. An ordinary Vitest case and the browser test can both link to the same production symbol. Both test associations are queryable and aggregate source coverage counts that symbol once.
3. An executed outer range with an unexecuted nested range gives the nested code no credit. Third-party assets, stale or unverifiable assets, and standalone inline code without validated mapping produce no unsupported links. The report distinguishes missing capture from measured capture with zero matching symbols. `@Switch`

## Out of Scope

- Browser source capture for CSS, Python server execution, standalone inline code without validated mapping, or browsers beyond the Chromium pilot.
- Broad expansion of the requirement inventory or a dependency on an external assertion tracker. Any optional adapter must meet the same evidence criteria.
- The prior sprint’s watcher attribution, dependency-audit remediation and release work.

## Open Questions

- None for story review. Architecture review owns the capture and evidence choices within these outcomes.
