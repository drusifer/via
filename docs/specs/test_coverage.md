# Test Coverage & Quality Visualization

TL;DR: Run your pytest and Vitest tests with per-test coverage, then `via coverage report` for one HTML report. Playwright results import from `.via/js/playwright.json`. Use Coverage to inspect indexed symbols and the tests that cover them. Query execution links with `-Vcovered-by` or browse the web UI's Coverage view.

## Table of Contents

- [Running the Analysis](#running-the-analysis)
- [Adding Playwright to the report](#adding-playwright-to-the-report)
- [Reading the Coverage section](#reading-the-coverage-section)
- [Comparing runs over time](#comparing-runs-over-time)
- [Coverage breadth histogram](#coverage-breadth-histogram)
- [Reading the test quality audit](#reading-the-test-quality-audit)
- [Assertion smells](#assertion-smells-smelly-assert)
- [Capturing Coverage](#capturing-coverage)
- [Querying Coverage](#querying-coverage)
- [Web UI Coverage View](#web-ui-coverage-view)

---

## Running the Analysis

VIA never runs your tests. You run them the way your project needs, with per-test coverage, and VIA imports the output into the index and writes one HTML Test Quality Report for Python, JavaScript/TypeScript, or both.

```bash
via install                                   # once: Python source root and the Vitest capture setup
pytest --cov=<pkg> --cov-branch --cov-context=test --junitxml=junit.xml
task via:vitest                               # JavaScript, when the project has Vitest
via coverage report -o coverage/via-test-quality-report.html
```

`via coverage report` is the only step after your tests. It re-indexes first (the same pass as `via index .`, so contexts map onto current symbols and deleted files and removed symbols never reach the report), imports what your runs wrote, and writes the report. Name the Python data with `--coverage-file PATH` and the JUnit XML with `--junit PATH` when they are not at the default locations. Index runs never queue: a `via index` or report refresh that finds another run in progress, or one that finished less than 30 seconds ago, does nothing, prints `Index is already fresh` and exits 0. Delete `.via/index.db` (or run `via index --force`) to rebuild at once. `via index .` does the same on its own: it removes files that no longer exist or are newly excluded and re-parses any file whose size or modification time changed.

**Trust model.** Only your own test runs execute project code. VIA treats runner output and `.via/` and `.coverage*` artifacts as untrusted input. `via index`, `query`, `serve` and `coverage report` never launch the test runners. The generated HTML report is a data artifact.

**What is imported.** `coverage report` reads the Python `.coverage` file (or `coverage json --show-contexts` output) and an optional JUnit XML report, the Vitest data under `.via/js`, and Playwright results from `.via/js/playwright.json`, then prints what is missing. Set `COVERAGE_CORE=ctrace` when you run pytest yourself: the default `sysmon` core can silently record only some tests' contexts.

### Adding Playwright to the report

Run Playwright in your project with its JSON reporter and write the report to `.via/js/playwright.json` (for example `PLAYWRIGHT_JSON_OUTPUT_FILE=.via/js/playwright.json npx playwright test --reporter=json`). `via coverage report` then imports outcomes, durations and attempt details into the same results table as pytest and Vitest. Use **Runner** to find browser results or **Language** to find Python or JavaScript results. Result-only rows display **Not collected** for code coverage and stay out of code coverage classification. An unusable report is printed as a Note and nothing is imported.

### Reading the Coverage section

The report opens on **Coverage → Symbols**, with all runners and source languages selected. **Collector scopes** uses the eligible source inventories declared by the selected collectors. **Indexed production** shows the wider indexed inventory. Use **Runner** to choose whose results and execution links contribute, and **Source language** to limit the symbol inventory.

The numerator counts distinct indexed production symbols with admitted execution links across the selected tests. A symbol that several tests covered counts once. The denominator includes every eligible symbol inside the measured portion of the selected scope, including uncovered symbols. If the selection extends beyond measured coverage, the report shows how many eligible targets remain unavailable. Zero credit with a measured inventory is reported as zero. An empty inventory, unavailable coverage, and a stale capture have separate states.

Use the target search and **Covered targets** or **Uncovered targets** to inspect the same inventory behind the coverage totals. Select a target and follow a test link to the corresponding row in the shared audit table. Use **Find targets** on a test row with covered symbols for the reverse drill-down. A point in the current **Duration vs. Symbols Covered** chart also opens its test row. Sorting, search, and audit chips narrow the displayed rows while the selected coverage inventory stays fixed.

### Choosing what is measured

Your own test run decides what is recorded: `--cov` and `[run] source` for coverage.py, `coverage.include` for Vitest. VIA then applies its standard exclusions when it imports and reports. The import never counts `tests`, `.venv`/`venv`, `node_modules`, `.git`, `.via`, `build`, `dist`, `*.egg-info`, `.tox` and hidden directories. The Coverage section shows the availability of the selected collectors.

There are no source-root options: the scope is the whole project minus those exclusions, so the only way to narrow it is to narrow what your test run records.

**JS exclusions.** The JavaScript scope also omits test-named files (`*.test.*`, `*.spec.*`), a top-level `agents/`, hidden agent/skill directories, via's own harness files (`via_vitest_setup.mjs`, `via_v8_ranges.mjs`, by basename), and output directories including `htmlcov`, `playwright-report`, `test-results` and `storybook-static`. Ordinary `scripts/` source and a nested `src/agents/` stay eligible. The decision is [ADR-30-2](../DECISIONS.md#adr-30-2-shared-js-auto-exclusions-and-report-source-scope).

### Which JavaScript symbols count

The JS symbol safety net understands top-level functions and assigned arrows, classes and methods, plus functions in IIFE, UMD and revealing-module bodies. It also recognizes function-expression assignments (`const f = function () {}`), object literals containing methods and supported `exports.x =` / `module.exports =` assignments. Object containers are stored as `class` entities with subtype `object_literal`. Inside IIFE/UMD modules, one direct level of nested functions is counted with its enclosing function as parent (for example `initReport.renderHeader`). Ordinary ES-module nested functions keep their existing behavior.

Coverage attribution uses the same shared walker as indexing, matching executed lines against a symbol's executable body. A top-level identity takes precedence over module-scope duplicates, then the first matching module declaration wins; separate IIFEs declaring the same `init` do not get a merged body. Extraction has fixed depth, work and symbol budgets, so very large files can have incomplete symbol lists.

Callbacks, deeper nested functions, class-field arrows, generators, prototype assignments (`X.prototype.m = function`) and AMD `define()` remain outside this symbol model. Module-level constant values are not executable coverage symbols. Call edges, HTTP calls and string constants retain their existing top-level extraction behavior.

After an extraction upgrade, the index compares stored per-language parser versions and re-parses changed languages even when source mtimes are unchanged. If an individual file fails during that refresh, it can retain old symbols until it changes or you run `via index --force`. See [ADR-30-1](../DECISIONS.md#adr-30-1-shared-bounded-extraction-of-js-module-pattern-symbols) for bounds and identity rules.

### Comparing runs over time

The **Before** picker controls the baseline for **Before vs. After**, the **Test Pyramid**, and **Duration vs. Symbols Covered**. **After** always shows the latest capture for the selected cohort and source scope. If the project root has a valid checked-in `coverage-baseline.json`, the report selects it by default. Without a pin, it looks for the most recent retained capture with a compatible selection and measurement policy. The picker shows the actual selection and also lets you choose older retained runs.

Report generation reads the checked-in baseline and writes a separate candidate at `.via/coverage_baseline_candidate.json`. To advance the shared baseline deliberately, review the current report, copy the candidate over `coverage-baseline.json`, and commit that JSON change. Ordinary report generation leaves the checked-in file untouched.

VIA keeps up to 20 run summaries in `coverage-history.json` at the project root. It is checked in next to `coverage-baseline.json`, so every clone and every machine compares against the same runs; commit it with the report. A new capture appends a run, and rendering the same capture again changes nothing. Comparisons use the same target kind, runner and source selection, coverage unit, and measurement policy. Ordinary file revisions can be compared within a compatible scope. The duration trend includes compatible captures. The audit and lookup describe the latest capture. Coverage regression alerts and per-file deltas use the immediate previous capture when compatible detail is available.

The report shows **Before** as unavailable for incompatible scopes or policies while still showing **After**. Missing graph points or per-file detail affect those views even when a compatible summary is present. History and baseline files that are not in the current format are ignored. A standalone HTML file includes the history available when it was generated.

### Coverage breadth histogram

The **Test Pyramid** includes passing measured tests with at least one covered symbol in the selected inventory. The breadth score is `100 × √(symbol share × file share)`. Divide each test's distinct covered symbols by all measured eligible symbols in the selection, including uncovered ones. Divide its distinct covered source files by all files represented in that same symbol inventory. With all languages selected, both denominators use the combined inventory.

The **Tests** view sizes each five-point band by test count. **Time** sums recorded durations in the same bands and reports missing durations. Both views honor the same runner, source language, source scope, and compatible historical selection. **Duration vs. Symbols Covered** uses measured tests with a recorded duration, including measured-zero cases.

### Reading the test quality audit

The audit uses the same distinct covered-symbol sets as the coverage tally and charts. Efficiency is covered symbols per recorded second and requires a positive duration. Unique counts show symbols attributed only to that test among measured cases with the same eligible symbol inventory. Cases with outcomes only contribute results and durations, with coverage-dependent fields unavailable.

Overlap for a slow passing test is the share of its covered symbols also covered by its closest faster passing peer. Peers are ranked by shared symbols, then by the share of the combined set they share. The peer must have measured coverage over the same eligible symbol inventory. Different runners can qualify when the selected source slice gives both the same inventory. The audit marks full containment when the faster peer covers every symbol the test covered. Compare the assertions, setup, and inputs before merging tests, since matching symbols can include different paths through those symbols.

Python statement and branch statistics remain visible as labeled native diagnostics for applicable collector scopes. Audit flags and coverage comparisons use the selected indexed symbol sets.

### Parse warnings and `.tsx`

`.tsx` files with JSX are parsed with the TSX grammar (`.ts` keeps the plain TypeScript grammar), so React components index with their functions and classes. A file that still fails to parse is indexed with whatever symbols were recovered and listed once at the end of `via index` as `Parse warnings: <N> file(s)` followed by `  <path>: syntax error near line <L>`, at most 20 lines; the report header shows the same count. It does not change the exit code.

### Assertion smells (`smelly-assert`)

A test is classed `smelly-assert` when it has at least one smell: a pattern that lets it pass without checking anything. The report finds them with static AST analysis, per language: Python tests (pytest/unittest) and JavaScript tests (Vitest). The smells are language-neutral ideas, and each runner is matched by its own idiom:

| Badge | Meaning | Python | JavaScript |
| :--- | :--- | :--- | :--- |
| `TAUTOLOGY` | An assertion that is always true. | `assert True`, `x == x` | `expect(x).toBe(x)` |
| `BROAD RAISES` | A catch-all error check with no specific type or message. | `pytest.raises(Exception)` without `match=` | `toThrow(Error)` with no message |
| `SWALLOWED` | An assertion whose failure is caught and hidden. | assert inside a broad `try/except` | assert inside a `catch` that never rethrows |
| `NO ASSERTS` | The test makes no assertions. | no `assert` statements or helpers | no `expect` calls or assert helpers |
| `LOOP/IF ONLY` | Every assertion sits where it may never run. | inside `for`/`if`/`except` | inside `for`/`if`/`catch` or a callback that never runs |
| `MOCK ASSERTS` | The only assertions check mock calls, with no value checks. | `mock.assert_called*` | `toHaveBeenCalled*` |

Two smells exist only for JavaScript, because Python has no equivalent syntax:

- `NO MATCHER`: an `expect(...)` that never reaches a matcher call, so it asserts nothing (for example `expect(add(1, 2))` instead of `expect(add(1, 2)).toBe(3)`).
- `NOT-THROW ONLY`: every assertion in the test is `.not.toThrow()` (or `.not.toThrowError()`), which checks only that nothing was thrown.

Assertions in `beforeEach`/`beforeAll` hooks (JavaScript) and in local helper functions (both languages) are credited to the tests they apply to, so helper-based tests are not false positives.

Smelly-assert has the lowest precedence of the quality flags. A test that is also slow with zero or low coverage, slow with overlap, slow with no unique symbols, or mocks-only gets that flag instead, and its smells still show on the row. A slow zero-coverage test whose coverage comes from a shared fixture is classed `smelly-assert` if it has smells and `ok` otherwise. Use the `Smelly Asserts` filter chip to list every test with a smell regardless of its flag.

## Capturing Coverage

VIA can attribute test coverage to the *specific test* that produced it,
not just "the suite as a whole." This uses `coverage.py`'s dynamic-context
feature (`--cov-context=test`), so no test rewriting or per-process
isolation is needed even for large suites.

```bash
make test-coverage
```

This is two steps (see `Taskfile.yml`):

```bash
pytest --cov=via --cov-branch --cov-context=test -v tests/
via coverage report -o coverage/via-test-quality-report.html
```

- The import inside `coverage report` reads `.coverage` (including per-test subprocess coverage via `coverage.py`'s `patch = ["subprocess"]` and `conftest.py` context propagation), replaces stale `covered-by` edges and `test_runs` rows cleanly, and matches only executable body lines (skipping import-time `def`/`class` headers).
- Set `COVERAGE_CORE=ctrace` (or `[run] core = ctrace`) when you run pytest yourself. The default `sysmon` core can silently record only some tests' contexts. `coverage report` validates its inputs: if the results list tests that ran but the coverage file has no context for them, it names how many and how to record them. It never judges how much code is covered.
- Re-running `coverage report` without a JUnit report replaces the earlier status and duration rows and prints a Note with how many were removed; add `--junit PATH` to restore them.
- `via coverage report` writes a self-contained HTML **Test Quality Report** (`coverage/via-test-quality-report.html` by default, configurable via `-o`, `--slow-threshold`, and `--coverage-file`). When supplying Python coverage data, use branch collection (`--cov-branch` or `branch = true`) for Python's native diagnostics. Current code coverage, audit flags, and comparisons use the shared symbol measurement described above.

The import step of `coverage report` reads the coverage.py data file (`.coverage` by default, or `--coverage-file`)
and:
- Links every covered symbol to a synthetic `test` symbol per test id via
  the `covered-by` relationship (many-to-many — a symbol can be covered by
  several tests, a test covers many symbols).
- Upserts per-test run metadata (status, duration, last-run timestamp) into
  a `test_runs` table from a JUnit XML report: `--junit PATH`, else the first of `junit.xml`, `report.xml`,
  `junitxml.xml`, `test-results/junit.xml`, `reports/junit.xml`, `build/test-results/junit.xml`, `.via/junit.xml`
  (regular, non-symlink files only). With none, it prints a `Note:` (imported without pass/fail or duration) and
  continues. A `--junit` path that does not exist stops the import with `Missing:`.
- Prints a `Missing:` block (with `Why:` and `Fix:`) when an input is absent or unusable: no coverage file,
  or a coverage file with no per-test contexts. A test with no context of its own (a subprocess or end-to-end
  test, or one that only asserts on a shared class fixture) is not an error. There is no percentage and no
  pass/fail judgment of coverage.

Re-running `coverage report` replaces the prior pytest per-test data. Each
`covered-by` relationship identifies the specific test that exercised the symbol.

### Files the project must produce

VIA never runs your tests for an import. The project runs them (its own Task, make or CI), and VIA reads the
standard files they produce. If one is missing, `coverage report` names it and says how to produce it. VIA
validates its inputs; it does not judge how much is covered.

- **Python:** `.coverage` (or `coverage.json`) from `pytest --cov=<pkg> --cov-context=test` with
  `COVERAGE_CORE=ctrace` (for JSON, then `coverage json --show-contexts -o coverage.json`), and `junit.xml` from
  `pytest --junitxml=junit.xml`.
- **unittest:** run `coverage run -m unittest discover` with `[run] dynamic_context = "test_function"` and
  `COVERAGE_CORE=ctrace`. JUnit is optional (a non-blocking Note names the fix): `pip install unittest-xml-reporting`,
  then `python -m xmlrunner discover --output-file junit.xml`. Dotted names (`test_x.Class.test_y`) map to file ids
  by unique suffix against the index's test files; an unmatched or ambiguous name is never guessed (one Note).
  A class with `setUpClass` (or a file with `setUpModule`) is a **shared run**. Under pytest `--cov-context=test`
  its setup lines become one `file::Class::[shared run]` row, members show `asserts on a shared run: <group>`,
  and no member is credited with lines it did not run. On native unittest the setup lines land in the empty
  context, so VIA prints `Note: no measurable run for <Class>` with the fix (run under pytest with
  `--cov-context=test`, or record setup in its own context). Not grouped in v1: module-level data tests (a
  registry read), per-test `setUp`, `tearDownClass`, a `setUpClass` inherited from another file, pytest scoped
  fixtures and JS `beforeAll`.
- **JavaScript (Vitest) and Playwright:** the generated tasks produce them (`.via/js/cov/*.json`,
  `.via/js/results.json`, and `.via/js/playwright.json`); run them yourself.
  Run `via install` once (coverage is the default target). It regenerates `.via/js/via_vitest_setup.mjs`,
  `via_v8_ranges.mjs` and `Taskfile.via.yml` (tasks `via:pytest`, `via:vitest`, `via:playwright`), and adds one
  `includes:` entry to an existing `Taskfile.yml`. Add `setupFiles: ['./.via/js/via_vitest_setup.mjs']` to your
  Vitest config once. `coverage report` then imports Python, Vitest and Playwright in one run.

## Querying Coverage

Once captured, coverage is just another relationship — use it with the
normal `--via`/`-V` syntax (see
[Relationships & Container Filters](relationships_and_filters.md)):

```bash
# Which tests cover this function?
via -mg 'process_payment' -tf --via covered-by -mg '*'

# Which symbols does a specific test cover?
via -mg 'test_process_payment_success' -mg '*' --via covers -mg '*'

# Functions with zero test coverage despite a green suite
via -mg '*' -tf --sans covered-by -mg '*'
```

## Web UI Coverage View

The web UI (`via index -w`) has a **Coverage** nav toggle alongside the
normal query builder, with two sub-views:

- **Heatmap**: a navigable, zoomable icicle diagram (package → module →
  class → method/function). Leaf size = lines of code; leaf color = test
  coverage intensity (a colorblind-safe blue→orange scale, blue = gap,
  neutral = adequate, orange = duplication hotspot — never color alone,
  the exact percentage always shows in a tooltip). Leaves whose fan-in is
  statistically unusual vs. their peers (e.g. a method tested far more than
  comparable methods) get a separate dashed-border marker, independent of
  color. Clicking an ancestor node (package/module/class) zooms in;
  clicking a leaf (method/function) drills down to show its qualified
  name, signature, and docstring (re-extracted from source on demand).
- **Efficiency**: a sortable table of test duration vs. symbols covered
  (symbols-per-second), plus **Imported Covered** (`imported_module_covered_count`
  — how many `covered-by` symbols belong to project modules actually imported by
  that test) and **Mocks** (`mock_call_count` — static AST count of
  `unittest.mock.patch` / `Mock` / `MagicMock` / `AsyncMock` / `create_autospec`
  / `@patch` usages per test function). Tests that use mocks while covering **0**
  symbols in their imported project modules are flagged `mocks_only` (`mocks only`
  badge) so hollow mock-only tests stand out from healthy isolated unit tests.

Backing API: `GET /api/coverage/hierarchy`, `GET /api/coverage/test-efficiency`,
`GET /api/coverage/symbol?id=<id>`.
