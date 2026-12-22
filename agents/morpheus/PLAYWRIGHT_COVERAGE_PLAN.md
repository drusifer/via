# Playwright in VIA’s test coverage model

**Status** — Architecture for Smith Gate 2, 2026-12-21. See the [approved sprint stories](../cypher/PLAYWRIGHT_COVERAGE_STORIES.md).

## Goal

Give the 35 existing Playwright cases ordinary test rows in VIA. Each test can carry its outcome, duration, measured source coverage and evidence about indexed HTML elements or named requirements. This model also lets a Python markup test verify part of a webpage when it has no measured code coverage. Keep the existing pytest and Vitest capture paths working through the transition.

## Test and evidence model

| Field or relationship | Meaning |
| --- | --- |
| Runner | `pytest`, `vitest` or `playwright`. Runner identifies the collector and its current result set. |
| Source language | The language of a source file or symbol. Playwright tests written in JS or TS use the existing JavaScript-family reporting convention. A runner does not determine which production languages it may cover. |
| Test identity | Keep existing IDs. Namespace Playwright IDs with the configured project, repository-relative spec path and unambiguous title path. Keep the source path separately navigable. Store retries under the logical case and distinguish configured repeats where applicable. |
| Test result | Reuse `test_runs` for the outcome and duration. Preserve native attempt outcomes, expected status and flaky status so retries and expected failures are visible. Report test cost as the sum of attempts, counting one logical case. |
| `covered-by` | Keep this relationship for measured execution. Link the indexed production symbol to the specific test whose capture proves execution. Record evidence availability independently so a passing result can show **Not collected**, **Unavailable**, or a measured result with zero matched symbols. |
| Indexed element | An ordinary VIA symbol for an eligible HTML source occurrence. Use the repository-relative file or template and a unique authored anchor when possible. Keep source span and structure as a revision-scoped fallback. IDs and class tokens are lookup attributes. A shared class can refer to many occurrences. |
| Test evidence | Use one typed association from an element or named requirement to an existing test, following the direction of `covered-by`. Record the evidence kind, its source, the assertion site when applicable, and the run or attempt that produced it. Existing markup tests and browser tests share this model. An assertion can support both an element and a behavior requirement. Measured source execution continues to use `covered-by`. |

Two current boundaries need attention. The Vitest importer replaces test records and synthetic test symbols by **language**, so importing Vitest again could erase Playwright’s JavaScript rows and edges. Also, the report assumes the JavaScript runner is Vitest and uses that assumption for status, coverage metrics and history. Backfill existing runner ownership and scope replacement by runner before adding Playwright records. Review query/API joins, the report and history together so ownership and coverage availability survive end to end. [Storage](/home/drusifer/Projects/via/via/db/store.py:2043) · [Vitest import](/home/drusifer/Projects/via/via/commands/coverage_js_import.py:518) · [Report assembly](/home/drusifer/Projects/via/via/commands/coverage_unified.py:427)

Use existing test identities for evidence even when a test has no execution links. Preserve replayable source identities across reindexing and mark evidence stale when the source match no longer holds. If only a whole-test outcome is available, a failed or partial run leaves its targets unverified. Attribute a failure to a specific assertion only when the recorded assertion outcome supports it.

## Implementation order

### 1. Import results into the existing test inventory

Add runner ownership through a backward-compatible migration. Preserve existing test IDs and edges. Teach both existing importers to replace only the runner they own. Scope replacement to a validated, complete run. For a filtered, sharded or interrupted run, keep the full-scope results and expose which selection was captured. A bad bundle or setup failure must leave earlier rows intact, with their freshness clearly indicated.

Start with Playwright’s JSON reporter and the existing local suite. Capture outcome, project, spec path, title, attempts and durations. Import only bounded, validated fields. Reject paths outside the project and keep raw attachments, browser content and logs out of the report payload. A completed run containing assertion failures still provides useful rows. A browser or server setup failure needs its own diagnostic. [Playwright reporter](https://playwright.dev/docs/test-reporters#json-reporter) · [Test results](https://playwright.dev/docs/api/class-testresult)

Show Playwright rows in the same test table with an additive Runner filter. Include outcomes and durations in test totals, and mark code-dependent flags, overlap and breadth unavailable until code capture exists. Version or scope report comparisons when runner selection changes, and include the validated result digest in history so a changed Playwright run is detectable. Default to the existing pytest and Vitest workflow. Once import works, add an explicit Playwright option to `via coverage run` using the existing local runner and browser installation. Keep `make test-e2e` independent. Confirm existing interpreter, fixture asset and shared port/database requirements before claiming the combined command can run offline or concurrently. [Current Playwright config](/home/drusifer/Projects/via/playwright.config.js)

#### First implementation slice — runner ownership (PW-1 AC2)

1. In `via/db/schema.py` and `via/db/store.py`, add the next schema migration for runner ownership on `test_runs` and synthetic `test` symbols. Backfill existing JavaScript-family tests as `vitest` and Python and legacy unspecified tests as `pytest`. Store runner on synthetic test symbols so their ownership is available even when no `test_runs` row exists. Preserve the global `test_id` key, legacy IDs, symbol row IDs, and existing edges. Create runner indexes after the migration adds their columns. The initializer currently executes the generic index statements before incremental migrations.
2. In `via/db/store.py`, add explicit runner scopes for deleting and counting test results and synthetic symbols. Preserve existing language readers and their default behavior. Reject an upsert that tries to claim another runner's existing test ID. Carry runner through `via/commands/coverage.py` and `via/commands/coverage_js_import.py` into both importer transactions, including the shrink check and synthetic test symbol insertion. Keep source parsing and production coverage grouping by language. The first slice retains the current artifact and selection contracts for existing commands. Implement the Playwright complete, partial and rejected-bundle rules with its importer in the next slice.
3. In `via/commands/test_languages.py`, `via/commands/coverage_unified.py`, `via/db/store.py`, and `via/web/api/coverage.py`, keep existing pytest and Vitest test-side counts, efficiency and overlap reads scoped to their runner. Source-side coverage remains grouped by indexed production symbols. Confirm that a JavaScript record owned by a different runner cannot appear as a Vitest outcome or enter its overlap calculations. Preserve existing report payloads in this slice.

**Regression proof** — Extend `tests/unit/test_coverage_import_language.py` with a real v9 database upgrade, fresh and repeated initialization, preserved symbol IDs and links, collision rejection, and a same-language Playwright record and edge that survive Vitest reimport. Keep the Python and JavaScript transaction checks in `test_coverage_phase3_invariants.py` and `test_coverage_import_js.py`. Use `test_coverage_language_filters.py`, `test_coverage_report_unified.py`, and `test_coverage_report_golden.py` for the original query and report contracts. Add the Playwright reporter, execution and UI in later slices after these checks pass.

Before adding assertion evidence, give outcome-only tests the same reusable test symbol identity as tests with execution links. Reloading one capture must replace only its `covered-by` links and preserve other relation kinds. Deleting a test symbol cascades through every relationship today. Preserve the symbol or replay other evidence from durable test and source identities in the same transaction. The opt-in Playwright process launch belongs to the coverage-run path. Keep import, report, index and query read paths free of subprocess launches and retain the existing no-spawn regression around them.

### 2. Map current assertions to webpage requirements

Start with the Query and Test Quality Report flows. Keep a small reviewed inventory of expected behaviors and page states. Link requirements to existing Playwright tests through annotations, and to selected pytest or Vitest checks through the same evidence model. Use separate requirement IDs for assertions that answer different questions.

| Requirement | Existing evidence |
| --- | --- |
| Query markup declares the Run control | Python `test_has_run_btn` checks its ID in the template. [Test](/home/drusifer/Projects/via/tests/unit/test_web_template.py:44) |
| Clicking Run renders a matching query result | Playwright fills the pattern, clicks Run and checks the visible result. [Test](/home/drusifer/Projects/via/tests/e2e/app.spec.js:65) |
| The report language filter works by keyboard | Playwright checks Tab, Space and Enter, then verifies the filter survives reload. [Test](/home/drusifer/Projects/via/tests/e2e/report.spec.js:52) |
| Focus ring appears inside the report filter button | A static CSS test and a Chromium assertion provide two kinds of evidence for the same requirement. [Static test](/home/drusifer/Projects/via/tests/unit/test_coverage_report_html.py:321) · [Browser test](/home/drusifer/Projects/via/tests/e2e/report.spec.js:31) |

Display requirement status in the same report with links back to ordinary test rows. Separate **Missing test**, **Not run**, **Failed**, and **Verified**, and expose stale evidence and flaky results. Count each requirement once. Use the existing app, Coverage view and report specs first. Add a test only when the inventory exposes a missing assertion.

### 3. Index HTML and report DOM assertion coverage

Reuse VIA’s source index and parser pipeline. Index elements with an ID or class and semantic controls or landmarks without either. Start with the report HTML and the web app’s embedded `HTML_TEMPLATE`. Read the owned template sources without executing them and preserve their source locations. IDs are looked up within their document or template. Class tokens help find elements and can support a match when the scoped selection resolves unambiguously. Neither attribute is a global element identity. Scope runtime matches to the page or template and its source revision. Map repeated rendered instances to their source occurrence where the match can be proved. Keep runtime-only or ambiguous targets visible as unmapped evidence.

Report **asserted DOM coverage** as the number of distinct eligible indexed elements with a verified passing assertion divided by the number of eligible indexed elements in the selected page or template scope. The denominator comes from indexed source, including eligible elements that no test visits or names. Count each source occurrence once, even when it renders many times or has both static and browser assertions. Use the same calculation for a controls-only filter. Show the underlying counts and uncovered elements, and distinguish an unavailable capture or empty scope from a measured zero. Presence and interactions remain visible as separate evidence. Credit an element only if the assertion actually checks it. A test that clicks Run and asserts on the results can verify the query requirement, while the assertion on results maps to the results element. An indexed-source DOM percentage and a requirement verification percentage answer distinct questions.

Confirm the model with the existing Run-button markup test and browser query flow, plus a fixture with a control no test names. Use explicit Playwright assertions or reviewed annotations with a recorded passing result as the reference. Evaluate [Playwright Coverage Reporter](https://github.com/doomedramen/playwright-coverage-reporter) and [UI Coverage Tool](https://github.com/Nikita-Filonov/ui-coverage-tool-js) as optional evidence suppliers. The reporter’s default selector discovery starts from test files, and UI Coverage Tool records explicit tracking calls. Accept an adapter only if it can preserve the test identity, relevant page state, target and evidence kind. Treat an action as interaction evidence and a selector as a locator. Keep VIA’s indexed denominator and test evidence contract even if a tool supplies its own score. [Cypress UI Coverage](https://docs.cypress.io/ui-coverage/faq) is a comparison point for interactive-element coverage.

### 4. Add optional measured browser source coverage

Pilot per-test Chromium JavaScript capture with one real query test and one unrelated control. Collect from the test page before navigation, and preserve capture across navigations where the scenario requires it. Convert executed V8 ranges with the existing JavaScript coverage semantics and match only verified local assets to indexed source. Preserve zero-count nested ranges and use exact content identity. Attach verified symbol hits through ordinary `covered-by` links. Include another test that exercises the same symbol from Vitest to prove the two runners coexist without double-counting the symbol in aggregate source coverage. [Playwright Coverage API](https://playwright.dev/docs/api/class-coverage)

The app serves JavaScript assets, while the report specs exercise generated standalone HTML with inline code. Keep standalone inline coverage unavailable until VIA can verify source and offset mapping. Leave CSS usage out of the initial pilot. Python server coverage would require its own per-test capture through the server boundary. A shared server, or a test that mocks its response, cannot supply that attribution by itself.

## Acceptance checks

- Import the 35 cases in the existing Chromium configuration as 35 ordinary test rows. Running or reimporting any one runner preserves the others’ rows and links. Old databases and reports remain usable.
- Verify failed, skipped, timed-out and interrupted cases, a flaky retry and expected-failure behavior. A partial run does not remove the full inventory. A missing browser leaves earlier results distinguishable from current ones.
- Verify that result-only Playwright rows do not add zero-coverage flags or alter code breadth and overlap. A current result with an unchanged source capture still updates the result history.
- Verify that a static markup assertion and a browser assertion can contribute to the same requirement without double-counting it. Exercise a missing requirement and an existing mapped test that fails or does not run.
- Verify the DOM numerator and denominator with a control absent from every test, a repeated rendered element, and two source elements that share a class. Confirm that markup and browser assertions can credit one element without counting it twice, that a presence observation or click alone earns no assertion credit, and that failed, stale or ambiguous evidence earns no current credit. Verify that any optional tool passes the same acceptance checks through the common evidence model.
- In the browser pilot, the query test links to verified browser source symbols and the unrelated control does not inherit those links. Confirm ordinary `covered-by` queries and report drill-down. Test that unmapped inline, third-party and stale assets produce no unsupported links.

## Boundaries and review

This is a plan using the repository’s existing Playwright, Node and Python stack. Have Tank review any future command or build changes, Smith review the report behavior and Trin verify the import and browser evidence. Keep the known shared watcher attribution gap as distinct work, and resolve the open dependency-audit blocker independently of this design.
