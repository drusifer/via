# Test Coverage & Quality Visualization

TL;DR: Run `via coverage run` for the full pytest + vitest analysis in one report, or capture per-test coverage via `via coverage import-contexts`, query it like any other relationship (`-Vcovered-by`), and browse it visually in the web UI's Coverage view (intensity heatmap, efficiency table, leaf drill-down).

## Table of Contents

- [Running the Full Analysis](#running-the-full-analysis-via-coverage-run)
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

**Trust model (read this first).** `via coverage run` executes the project's own test code: pytest imports `conftest.py`, plugins and tests, and Vitest loads `vitest.config.*`, `setupFiles`, plugins and tests. via does not sandbox any of it, and the tests inherit your environment variables. Run it only on code you would be willing to run with `pytest` or `npx vitest`. Everything under `.via/`, `.coverage*` and the Vitest output is produced by that code, so via treats it as untrusted input even though via wrote the directory. `via index`, `query`, `serve`, `import-contexts` and `report` never execute project code; only `coverage run` does. The generated HTML report is a data artifact that is safe to open and share.

**JavaScript runs automatically.** `via coverage run` runs vitest automatically when it finds it (`vitest` in `package.json` or a `vitest.config.*`) and the tools are present; use `--no-js` to skip it. It uses `node` from `PATH` and the project's own `node_modules/.bin/vitest` (Vitest 4 or newer; no coverage provider package is needed); it never calls `npx` or `npm` and never installs anything. If Node or Vitest is missing, the run prints the cause and the command to fix it (for example `npm install`) and carries on with Python. Jest, Mocha, Node's test runner, Playwright E2E and Dart tests are not analyzed. JavaScript coverage is symbol-level (V8 reports no statement or branch figures), and JS and Python tests never count as overlapping each other.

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

When nothing narrower is found for a language, via measures the whole project for that language and prints `Note: no <Python|JS> sources auto-detected; measuring the whole project (use --source/--js-source to choose)`. The whole-project fallback (and `--source .`) always omits: `tests`, `.venv`/`venv`, `node_modules`, `.git`, `.via`, `build`, `dist`, `*.egg-info`, `.tox` and hidden directories (JavaScript also `*.d.ts` and `*.min.js`). A project-local vendor directory is not on this list: it is excluded only when auto narrows to real source roots, and it stays measured in the whole-project fallback and under `--source .`. The report header and every KPI card show `Source scope: ...`, and the comparison with the previous run says `source scope changed (was ..., now ...)` when the scope differs.

**JS auto exclusions.** Auto scope also omits a top-level `agents/`, hidden agent/skill directories, via's own harness files (`via_vitest_setup.mjs`, `vitest.via.config.mjs`, by basename), and output directories including `htmlcov`, `playwright-report`, `test-results` and `storybook-static`. Ordinary `scripts/` source and a nested `src/agents/` stay eligible. When discovery skips agent files it prints `Note: skipped N JS file(s) in agent folders`. The report's JavaScript symbol coverage and module counts use the run's JS roots, so choosing `--js-source` also changes what the report counts.

An explicit `--js-source DIR` bypasses these auto exclusions within the roots you name, allowing real code in `agents/` or an output-named directory to be measured. `.git`, `.via`, `node_modules` and test-named files remain excluded. Roots taken from Vitest `coverage.include` or tsconfig do **not** receive this explicit override: the report still applies auto exclusions even if the importer recorded such files. Use `--js-source agents` when you intend to include a top-level `agents/` source directory. Python exclusion behavior is unchanged. The implementation decision and this known narrowing are [ADR-30-2](../DECISIONS.md#adr-30-2-shared-js-auto-exclusions-and-report-source-scope).

### Which JavaScript symbols count

The JS symbol safety net understands top-level functions and assigned arrows, classes and methods, plus functions in IIFE, UMD and revealing-module bodies. It also recognizes function-expression assignments (`const f = function () {}`), object literals containing methods and supported `exports.x =` / `module.exports =` assignments. Object containers are stored as `class` entities with subtype `object_literal`. Inside IIFE/UMD modules, one direct level of nested functions is counted with its enclosing function as parent (for example `initReport.renderHeader`). Ordinary ES-module nested functions keep their existing behavior.

Coverage attribution uses the same shared walker as indexing, matching executed lines against a symbol's executable body. A top-level identity takes precedence over module-scope duplicates, then the first matching module declaration wins; separate IIFEs declaring the same `init` do not get a merged body. Extraction has fixed depth, work and symbol budgets, so very large files can have incomplete symbol lists.

Callbacks, deeper nested functions, class-field arrows, generators, prototype assignments (`X.prototype.m = function`) and AMD `define()` remain outside this symbol model. Module-level constant values are not executable coverage symbols. The safety net therefore understates coverage for unsupported shapes. Call edges, HTTP calls and string constants retain their existing top-level extraction behavior. JS overlap still compares covered-symbol sets rather than executed lines and can over-report overlap; inspect the neighboring test before deleting one.

After an extraction upgrade, the index compares stored per-language parser versions and re-parses changed languages even when source mtimes are unchanged. Legacy JS indexes are refreshed once; Python is unchanged by this upgrade. If an individual file fails during that refresh, it can retain old symbols until it changes or you run `via index --force`. See [ADR-30-1](../DECISIONS.md#adr-30-1-shared-bounded-extraction-of-js-module-pattern-symbols) for bounds, identity rules and migration details.

### Comparing runs over time

Run `via coverage run` once to generate the report. In this repository, `bobp make test-coverage` runs the same pipeline with the project's source scope. When the project root contains a valid, checked-in `coverage-baseline.json`, the report selects **Checked-in baseline** as **Before** and uses the latest run as **After**. The baseline picker also offers retained local runs. Without a pinned baseline, the report uses the previous run when available. Check the scope notice when the source scopes differ.

Report generation reads the checked-in baseline and writes a separate candidate at `.via/coverage_baseline_candidate.json`. To advance the shared baseline deliberately, review the current report, copy the candidate over `coverage-baseline.json`, and commit that JSON change. Ordinary report generation leaves the checked-in file untouched.

VIA keeps up to 20 run summaries in the project's `.via/coverage_history.json`. The graph can show a historical baseline when its per-test points are available. Older summaries without those points remain available in the comparison table and trend. The test table and symbol lookup describe the latest run, and coverage regression alerts compare it with the immediately previous run. Standalone HTML includes the history available when the report was generated. Legacy runs without a recorded date appear as undated.

### Coverage breadth histogram

The histogram includes passing tests with at least one usable coverage link to an in-scope function, method, or class. The breadth score is `100 × √(symbol share × file share)`. The denominators are the language's full symbol inventory, including uncovered symbols, and the source files represented in that inventory. The vertical bands span five score points each, with narrow coverage at the bottom and broad coverage at the top. The language filter selects Python, JavaScript, or a combined view that adds the bands after measuring breadth within each language.

The **Tests** view sizes each bar by test count. The **Time** view sizes each bar by the sum of recorded durations in the same band. It omits missing durations from the sum and reports their count. Both runs use the same width scale for the selected measure and language. The calculation excludes VIA's own pytest bookkeeping. Playwright coverage is outside the report's measurement.

The shared run picker selects the **Before** histogram. **After** shows the latest run. Run history and baseline candidates retain the compact histogram totals, so historical bars remain available when per-test graph points age out. Runs saved before histogram totals were recorded display an unavailable state. When source scope changes between runs, interpret the shapes in the context of each run's measured scope.

### Reviewing `SUB` overlap results

`SUB` means the named faster test covers every measured element of the flagged test. Compare the setup, inputs, action, and assertions before merging. If the two tests perform the same action from the same state, run it once and keep each distinct assertion. Keep different scenarios as separate cases, using parameterization or a shared setup helper where appropriate. For JavaScript, VIA compares covered symbols, so even equal coverage sets can hide different paths through a function.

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
- `via coverage report` requires branch coverage (`--cov-branch` / `branch = true` in `.coverage`; fails loudly otherwise) and writes a self-contained HTML **Test Quality Report** (`coverage/via-test-quality-report.html` by default, configurable via `-o`, `--slow-threshold`, and `--coverage-file`) with a duration-vs-coverage scatter plot, ranked slow/low-coverage/high-overlap audit table (branch-arc Jaccard/subset overlap), static AST assertion counts, and slowest test-file rollup.

`import-contexts` reads the coverage.py data file (`.coverage` by default)
and:
- Links every covered symbol to a synthetic `test` symbol per test id via
  the `covered-by` relationship (many-to-many — a symbol can be covered by
  several tests, a test covers many symbols).
- Upserts per-test run metadata (status, duration, last-run timestamp) into
  a `test_runs` table, if `.via/test_runs.json` is present (written by the
  project's `conftest.py` pytest hook).

**Breaking import, not additive**: re-running `import-contexts` replaces
prior per-test data outright (no accumulation of stale runs). There is no
separate "whole-suite aggregate" mode — `covered-by` always means "covered
by this specific test."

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
