# Test Coverage & Quality Visualization

TL;DR: Run `via coverage run` for pytest and Vitest analysis in one HTML report. Add `--playwright` for browser outcomes or `--playwright-js` for outcomes and the VIA Chromium JavaScript pilot. Use Coverage to inspect indexed symbols, asserted DOM elements, or verified requirements and their tests. Query execution links with `-Vcovered-by` or browse the web UI's Coverage view.

## Table of Contents

- [Running the Full Analysis](#running-the-full-analysis-via-coverage-run)
- [Adding Playwright to the report](#adding-playwright-to-the-report)
- [Reading the Coverage section](#reading-the-coverage-section)
- [Reading UI requirement and DOM evidence](#reading-ui-requirement-and-dom-evidence)
- [Comparing runs over time](#comparing-runs-over-time)
- [Coverage breadth histogram](#coverage-breadth-histogram)
- [Reading the test quality audit](#reading-the-test-quality-audit)
- [Capturing Coverage](#capturing-coverage)
- [Querying Coverage](#querying-coverage)
- [Web UI Coverage View](#web-ui-coverage-view)

---

## Running the Full Analysis (`via coverage run`)

`via coverage run` is the one-command pipeline: index, per-test coverage capture, import, and the HTML Test Quality Report, for Python, JavaScript/TypeScript, or both in one report.

```bash
via coverage run                       # auto-detect languages and sources
via coverage run -- -v tests/          # arguments after -- go to pytest only
via coverage run --no-js               # Python only (also: --python-only)
via coverage run --no-python           # JavaScript only (also: --js-only)
via coverage run --js-arg tests/js/utils.test.js --js-timeout 300
```

**Trust model.** `via coverage run` executes project tests, runner configuration, plugins and setup code with your inherited environment. An explicit Playwright run also launches the configured web server. Run it only in projects whose code you trust. VIA treats runner output and `.via/` and `.coverage*` artifacts as untrusted input. `via index`, `query`, `serve`, `coverage import-contexts` and `coverage report` never launch the test runners. The generated HTML report is a data artifact.

**Vitest runs automatically.** `via coverage run` runs Vitest when it finds `vitest` in `package.json` or a `vitest.config.*` and the tools are present. Use `--no-js` to skip it. VIA uses `node` from `PATH` and the project's own `node_modules/.bin/vitest` (Vitest 4 or newer, with no coverage provider package needed). If either tool is missing, the run prints the cause and carries on with Python.

### Adding Playwright to the report

Managed collection uses Linux with a readable `/proc/self/environ`, Node.js on `PATH`, and the project's local Playwright and installed Chromium. For this repository, follow the [developer setup](../SDLC.md#2-setup), including `npm ci` and `npx playwright install chromium`. Activate `.venv` and run from the repository root with port 18765 free. The configured test server and fixtures use the project Python. The managed run installs no tools or browsers.

```bash
via coverage run --playwright --source via
via coverage run --playwright-js --source via
```

`--playwright` collects outcomes, durations and attempt details. `--playwright-js` implies `--playwright` and adds the Chromium pilot below. Arguments after `--` still apply only to pytest. Open `coverage/via-test-quality-report.html` or the `-o` path you selected. With all three runners captured, **All Runners** opens the same results table with pytest, Vitest and Playwright. Use **Runner** to find browser results or **Language** to find Python or JavaScript results. JavaScript can include both Vitest and Playwright. Result-only rows display **Not collected** for code coverage and stay out of code coverage classification. Completed runs retain failed outcomes in the report. If Playwright cannot publish a complete capture, the command writes the report with an availability notice and exits with an error. Partial or rejected captures preserve the last complete browser results.

The JavaScript pilot measures the Chromium project's two cases below in `tests/e2e/app.spec.js`, each at repeat index zero with a single initial attempt. It records V8 execution from before navigation and credits indexed symbols only for `http://localhost:18765/static/app.js`, backed by `via/web/static/app.js`. The served, live and indexed source bytes must agree. The source and each case's capture artifact are capped at 256 KiB, and admission allows up to eight source snapshots per case. A valid capture can measure zero symbols. A missing or stale capture for a pilot case is unavailable.

The pilot cases are **Query Flow › glob query returns matching result card** and **Status Bar › loads and shows indexed directory info**. The report's `runQuery` lookup and the normal `covered-by` relationship list the Query case and its Vitest peers under one production symbol. Status Bar is the control case and has no `runQuery` link. Everything outside the pilot remains result-only. [Chromium pilot and query evidence](../../agents/trin/PWC_CHROMIUM_INTEGRATED_QA.md)

Existing indexes migrate in place to schema v14 when opened by VIA's index or coverage workflow. The migration adds the indexed source digest used to validate pilot credit while retaining existing test identities and outcomes. Refreshing the indexed app source on a change or a forced rebuild retires the old pilot measurements. Run `via coverage run --playwright-js --source via` again to collect against the refreshed index.

### Reading the Coverage section

The report opens on **Coverage → Symbols**, with all runners and source languages selected. **Collector scopes** uses the eligible source inventories declared by the selected collectors. **Indexed production** shows the wider indexed inventory, and the `via/web/static/app.js` option narrows the report to the pilot file when available. Use **Runner** to choose whose results and execution links contribute, and **Source language** to limit the symbol inventory. With Playwright selected under **Collector scopes**, the symbol scope is the pilot asset.

The numerator counts distinct indexed production symbols with admitted execution links across the selected tests. A symbol that Vitest and Chromium both covered counts once. The denominator includes every eligible symbol inside the measured portion of the selected scope, including uncovered symbols. If the selection extends beyond measured coverage, the report shows how many eligible targets remain unavailable. Zero credit with a measured inventory is reported as zero. An empty inventory, unavailable coverage, and a stale capture have separate states.

Use the target search and **Covered targets** or **Uncovered targets** to inspect the same inventory behind the coverage totals. Select a target and follow an evidence link to the corresponding row in the shared audit table. Use **Find targets** on a test row with linked evidence for the reverse drill-down. A point in the current **Duration vs. Symbols Covered** chart also opens its test row. Sorting, search, and audit chips narrow the displayed rows while the selected coverage inventory stays fixed.

### Reading UI requirement and DOM evidence

In **Coverage**, switch **Target** to **Requirements** or **DOM elements** to see assertion evidence in the same section. These views retain the selected authored inventory when you change **Runner**, and credit current evidence from the selected runner. The outcome table and two-way evidence links stay available. Code-specific charts and metrics are shown under **Symbols**.

**Requirements** divides verified requirements by the reviewed requirements in the selection. Select a requirement to inspect the mapped tests and assertion sites. Current failure evidence takes precedence over passing evidence for the same requirement. A mapped pytest or Playwright assertion can verify a requirement even when its test supplies no production symbol coverage.

**DOM elements** divides asserted occurrences by the eligible authored occurrences in the selected indexed template. Tags with an ID or class, controls, and landmarks are eligible. Choose the template's **Controls only** scope for the controls denominator. Each source occurrence counts once, even if it renders many times or several tests assert it. Credit requires a passing assertion mapped to that current source occurrence. A click alone is interaction evidence. A runtime-generated element without a source mapping appears as unmapped.

### Choosing what is measured: `--source` and `--js-source`

**`--source auto` is the default** (v0.2.0 measured the whole project; use `--source .` to get that back). With no flags, via picks the real source code for each language and prints what it chose:

```text
Auto-detected Python sources: via
Auto-detected JS sources: src (from tsconfig include)
```

| Flag | Effect |
|---|---|
| `--source PKG` (repeatable) | Python roots only; replaces auto-detection for Python, JavaScript stays on auto |
| `--js-source DIR` (repeatable) | JS/TS roots only; replaces auto-detection for JavaScript, Python stays on auto |
| `--source auto` | the default; resolves both languages |
| `--source .` / `--js-source .` | measure the whole project for that language (restores the v0.2.0 behavior) |

Explicit roots must be inside the project (symlinks are resolved and checked); an invalid root exits with code 2. JavaScript precedence, highest first: `--js-source`, Vitest `coverage.include`, tsconfig `include`, directories derived from the via index, then the whole project.

When nothing narrower is found for a language, via measures the whole project for that language and prints `Note: no <Python|JS> sources auto-detected; measuring the whole project (use --source/--js-source to choose)`. The whole-project fallback (and `--source .`) always omits: `tests`, `.venv`/`venv`, `node_modules`, `.git`, `.via`, `build`, `dist`, `*.egg-info`, `.tox` and hidden directories (JavaScript also `*.d.ts` and `*.min.js`). A project-local vendor directory is excluded only when auto narrows to real source roots and stays measured in the whole-project fallback and under `--source .`. The Coverage section shows the roots and availability of the selected collectors.

**JS auto exclusions.** Auto scope also omits a top-level `agents/`, hidden agent/skill directories, via's own harness files (`via_vitest_setup.mjs`, `via_v8_ranges.mjs`, by basename), and output directories including `htmlcov`, `playwright-report`, `test-results` and `storybook-static`. Ordinary `scripts/` source and a nested `src/agents/` stay eligible. When discovery skips agent files it prints `Note: skipped N JS file(s) in agent folders`. The report's JavaScript symbol coverage and module counts use the run's JS roots, so choosing `--js-source` also changes what the report counts.

An explicit `--js-source DIR` bypasses these auto exclusions within the roots you name, allowing real code in `agents/` or an output-named directory to be measured. `.git`, `.via`, `node_modules` and test-named files remain excluded. Roots taken from Vitest `coverage.include` or tsconfig do **not** receive this explicit override: the report still applies auto exclusions even if the importer recorded such files. Use `--js-source agents` when you intend to include a top-level `agents/` source directory. Python exclusion behavior is unchanged. The implementation decision and this known narrowing are [ADR-30-2](../DECISIONS.md#adr-30-2-shared-js-auto-exclusions-and-report-source-scope).

### Which JavaScript symbols count

The JS symbol safety net understands top-level functions and assigned arrows, classes and methods, plus functions in IIFE, UMD and revealing-module bodies. It also recognizes function-expression assignments (`const f = function () {}`), object literals containing methods and supported `exports.x =` / `module.exports =` assignments. Object containers are stored as `class` entities with subtype `object_literal`. Inside IIFE/UMD modules, one direct level of nested functions is counted with its enclosing function as parent (for example `initReport.renderHeader`). Ordinary ES-module nested functions keep their existing behavior.

Coverage attribution uses the same shared walker as indexing, matching executed lines against a symbol's executable body. A top-level identity takes precedence over module-scope duplicates, then the first matching module declaration wins; separate IIFEs declaring the same `init` do not get a merged body. Extraction has fixed depth, work and symbol budgets, so very large files can have incomplete symbol lists.

Callbacks, deeper nested functions, class-field arrows, generators, prototype assignments (`X.prototype.m = function`) and AMD `define()` remain outside this symbol model. Module-level constant values are not executable coverage symbols. Call edges, HTTP calls and string constants retain their existing top-level extraction behavior.

After an extraction upgrade, the index compares stored per-language parser versions and re-parses changed languages even when source mtimes are unchanged. Legacy JS indexes are refreshed once; Python is unchanged by this upgrade. If an individual file fails during that refresh, it can retain old symbols until it changes or you run `via index --force`. See [ADR-30-1](../DECISIONS.md#adr-30-1-shared-bounded-extraction-of-js-module-pattern-symbols) for bounds, identity rules and migration details.

### Comparing runs over time

The **Before** picker controls the baseline for **Before vs. After**, the **Test Pyramid**, and **Duration vs. Symbols Covered**. **After** always shows the latest capture for the selected cohort and source scope. If the project root has a valid checked-in `coverage-baseline.json`, the report selects it by default. Without a pin, it looks for the most recent retained capture with a compatible selection and measurement policy. The picker shows the actual selection and also lets you choose older retained runs.

Report generation reads the checked-in baseline and writes a separate candidate at `.via/coverage_baseline_candidate.json`. To advance the shared baseline deliberately, review the current report, copy the candidate over `coverage-baseline.json`, and commit that JSON change. Ordinary report generation leaves the checked-in file untouched.

VIA keeps up to 20 run summaries in `.via/coverage_history.json`. Comparisons use the same target kind, runner and source selection, coverage unit, and measurement policy. Ordinary file revisions can be compared within a compatible scope. The duration trend includes compatible captures. The audit and lookup describe the latest capture. Coverage regression alerts and per-file deltas use the immediate previous capture when compatible detail is available.

Legacy reports remain readable and legacy pins remain selectable. The current report shows legacy values under their recorded units, separately from the modern deltas. It shows **Before** as unavailable for incompatible scopes or policies while still showing **After**. Missing graph points or per-file detail affect those views even when a compatible summary is present. A standalone HTML file includes the history available when it was generated.

### Coverage breadth histogram

The **Test Pyramid** includes passing measured tests with at least one covered symbol in the selected inventory. The breadth score is `100 × √(symbol share × file share)`. Divide each test's distinct covered symbols by all measured eligible symbols in the selection, including uncovered ones. Divide its distinct covered source files by all files represented in that same symbol inventory. With all languages selected, both denominators use the combined inventory. VIA's own pytest bookkeeping is excluded.

The **Tests** view sizes each five-point band by test count. **Time** sums recorded durations in the same bands and reports missing durations. Both views honor the same runner, source language, source scope, and compatible historical selection. **Duration vs. Symbols Covered** uses measured tests with a recorded duration, including measured-zero cases.

### Reading the test quality audit

The audit uses the same distinct covered-symbol sets as the coverage tally and charts. Efficiency is covered symbols per recorded second and requires a positive duration. Unique counts show symbols attributed only to that test among measured cases with the same eligible symbol inventory. Cases with outcomes only contribute results and durations, with coverage-dependent fields unavailable.

Overlap for a slow passing test is the share of its covered symbols also covered by its closest faster passing peer. Peers are ranked by shared symbols, then by the share of the combined set they share. The peer must have measured coverage over the same eligible symbol inventory. Different runners can qualify when the selected source slice gives both the same inventory. For example, select the pilot asset to compare eligible Vitest and Chromium tests there. The app-only Chromium capture and full Vitest scope have different inventories. The audit marks full containment when the faster peer covers every symbol the test covered. Compare the assertions, setup, and inputs before merging tests, since matching symbols can include different paths through those symbols.

Python statement and branch statistics remain visible as labeled native diagnostics for applicable collector scopes. Older reports can show their original branch-arc overlap values. Current audit flags and coverage comparisons use the selected indexed symbol sets.

### Parse warnings and `.tsx`

`.tsx` files with JSX are parsed with the TSX grammar (`.ts` keeps the plain TypeScript grammar), so React components index with their functions and classes. A file that still fails to parse is indexed with whatever symbols were recovered and listed once at the end of `via index` (and in step 1 of `via coverage run`) as `Parse warnings: <N> file(s)` followed by `  <path>: syntax error near line <L>`, at most 20 lines; the report header shows the same count. It does not change the exit code.

### JavaScript assertion smells

The report flags Vitest tests that can pass without checking anything, using the same badges as Python: `TAUTOLOGY`, `SWALLOWED`, `BROAD RAISES`, `NO ASSERTS`, `LOOP/IF ONLY` and `MOCK ASSERTS`, plus two JavaScript-only smells:

- `NO MATCHER`: an `expect(...)` that never reaches a matcher call, so it asserts nothing (for example `expect(add(1, 2))` instead of `expect(add(1, 2)).toBe(3)`).
- `NOT-THROW ONLY`: every assertion in the test is `.not.toThrow()` (or `.not.toThrowError()`), which checks only that nothing was thrown.

Assertions in `beforeEach`/`beforeAll` hooks and in local helper functions are credited to the tests they apply to, so helper-based tests are not false positives.

## Capturing Coverage

VIA can attribute test coverage to the *specific test* that produced it,
not just "the suite as a whole." This uses `coverage.py`'s dynamic-context
feature (`--cov-context=test`), so no test rewriting or per-process
isolation is needed even for large suites.

```bash
make test-coverage
```

This is a three-step pipeline (see `Makefile`):

```bash
pytest --cov=via --cov-branch --cov-context=test -v tests/
via coverage import-contexts .coverage
via coverage report -o coverage/via-test-quality-report.html
```

- `import-contexts` reads `.coverage` (including per-test subprocess coverage via `coverage.py`'s `patch = ["subprocess"]` and `conftest.py` context propagation), replaces stale `covered-by` edges and `test_runs` rows cleanly, and matches only executable body lines (skipping import-time `def`/`class` headers).
- Set `COVERAGE_CORE=ctrace` (or `[run] core = ctrace`) when you run pytest yourself. The default `sysmon` core can silently record only some tests' contexts. `via coverage run` sets it for you (a `COVERAGE_CORE` you already set is kept). `import-contexts` validates its inputs: if the results list tests that ran but the coverage file has no context for them, it names how many and how to record them. It never judges how much code is covered.
- Re-running `import-contexts` without a JUnit report replaces the earlier status and duration rows and prints a Note with how many were removed; add `--junit PATH` to restore them.
- `via coverage report` writes a self-contained HTML **Test Quality Report** (`coverage/via-test-quality-report.html` by default, configurable via `-o`, `--slow-threshold`, and `--coverage-file`). When supplying Python coverage data, use branch collection (`--cov-branch` or `branch = true`) for Python's native diagnostics. Current code coverage, audit flags, and comparisons use the shared symbol measurement described above.

`import-contexts` reads the coverage.py data file (`.coverage` by default)
and:
- Links every covered symbol to a synthetic `test` symbol per test id via
  the `covered-by` relationship (many-to-many — a symbol can be covered by
  several tests, a test covers many symbols).
- Upserts per-test run metadata (status, duration, last-run timestamp) into
  a `test_runs` table from a JUnit XML report: `--junit PATH`, else the first of `junit.xml`, `report.xml`,
  `junitxml.xml`, `test-results/junit.xml`, `reports/junit.xml`, `build/test-results/junit.xml`, `.via/junit.xml`
  (regular, non-symlink files only). Only if none exists does it fall back to the legacy
  `.via/test_runs.json`. With neither, it prints a `Note:` (imported without pass/fail or duration) and
  continues. A `--junit` path that does not exist stops the import with `Missing:`.
- Prints a `Missing:` block (with `Why:` and `Fix:`) when an input is absent or unusable: no coverage file,
  or a coverage file with no per-test contexts. A test with no context of its own (a subprocess or end-to-end
  test, or one that only asserts on a shared class fixture) is not an error. There is no percentage and no
  pass/fail judgment of coverage.

Re-running `import-contexts` replaces the prior pytest per-test data. Each
`covered-by` relationship identifies the specific test that exercised the symbol.

### Files the project must produce

VIA never runs your tests for an import. The project runs them (its own Task, make or CI), and VIA reads the
standard files they produce. If one is missing, `import-contexts` names it and says how to produce it. VIA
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
- **JavaScript (Vitest) and Playwright:** `via coverage run` produces them (`.via/js/cov/*.json`,
  `.via/js/results.json`, and `.via/js/playwright.json` with `--playwright`), or run the generated tasks yourself.
  Run `via install` once (coverage is the default target). It writes `[tool.via.coverage] source` in
  `pyproject.toml` (only if absent), regenerates `.via/js/via_vitest_setup.mjs`, `via_v8_ranges.mjs` and
  `Taskfile.via.yml` (tasks `via:pytest`, `via:vitest`, `via:playwright`), and adds one `includes:` entry to an
  existing `Taskfile.yml`. Add `setupFiles: ['./.via/js/via_vitest_setup.mjs']` to your Vitest config once.
  `import-contexts` then imports Python, Vitest and Playwright in one run; `--source PKG` overrides `source`.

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
