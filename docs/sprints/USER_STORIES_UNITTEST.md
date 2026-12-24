# UT-1: Native `unittest` support, and one approach for tests that share a run (Tier 2: story + architecture)

Status: reworked per user direction (supersedes the class-credit design); for Morpheus re-review, then Smith. VIA reports, the owner judges. Per-test numbers stay honest: a test is never credited with lines it did not run. No new dependency, no config beyond `[tool.via.coverage]`.

## User story

As an owner with `unittest` tests (or any test that asserts on a run set up once for many tests), I import my own coverage run and see honest per-test coverage, plus the shared run reported as its own row with its breadth, level and overlap, so I can judge where an end-to-end test is justified and what narrower tests already cover.

## Idea: one approach for shared-run tests

In-process shared-run tests (understudy `LedgerTests`: `setUpClass` calls `main([...])` once; 16 tests assert on `cls.records`, only the first has a context) and subprocess/e2e tests are the same kind: integration tests whose own body covers little. VIA treats a **group** (tests structurally sharing one run) as one row with the run's coverage. Subprocess tests already get their own context via existing context propagation: no change.

## Acceptance criteria

1. **unittest basics.** Dotted contexts and JUnit classnames (`test_household.Class.test_x`, relative to the discovery dir) map to file ids (`tests/python/test_household.py::Class::test_x`) by unique suffix match against the index's test files, via one function shared by both paths. Ambiguous or unmatched names are not guessed: one Note names the name, why, and the fix. pytest ids are unchanged.
2. **Inputs.** The owner runs `coverage run -m unittest discover` with `dynamic_context = "test_function"`; JUnit from `unittest-xml-reporting` is optional and, when absent, stays a non-blocking Note that names it. No new dependency in VIA.
3. **Grouping (v1: unittest only), from the index.** Tests sharing one run form a group when their class defines `setUpClass` or `setUpModule`. No data-flow, no resolving of `self.records`. pytest scoped fixtures and JS `beforeAll` are not grouped in v1 and keep today's behavior; per-test `setUp` is not a shared run.
4. **Honest rows.** When run under pytest `--cov-context=test`, the group row is built from the `|setup` lines of a class with `setUpClass`/`setUpModule` (the first test's `|setup` context), with its breadth. Members keep only their own `run` lines and are labelled "asserts on a shared run": not uncovered, not credited. Native unittest cannot attribute these lines (AC6).
5. **Level and overlap at group level.** The group row is classified by its measured breadth with the existing Test Pyramid (`coverage_breadth.py`), and its unique versus overlapping coverage uses the existing overlap analysis. The report shows what only the shared run covers and what narrower tests also cover. It does not say what is good.
6. **Stated limits, shown in docs and report.** Not grouped (stay as today: reported, not credited): module-level data tests built at import time (understudy's `STAGES` registry test), per-test `setUp`, `tearDownClass`, a `setUpClass` inherited from another file, and pytest/JS groups in v1. Per runner: pytest run = group row; native unittest = id mapping works, group row says "no measurable run"; Vitest and pytest scoped fixtures = not grouped; subprocess/e2e = unchanged. The "no measurable run" message is:
   `Note: no measurable run for <Class>.` / `Why: its setup lines landed in the empty coverage context, so VIA cannot say which test run they belong to.` / `Fix: run the same tests under pytest with --cov-context=test, or record setup in its own context.`
7. **Docs and changelog.** One short "unittest and shared runs" subsection in `docs/specs/test_coverage.md` (inputs, mapping, grouping, limits) and a CHANGELOG line. The no-context per-test warning stays removed.

## Scope

In: above. Out: class credit, call-graph/data-flow, a VIA-run unittest runner, new config keys or dependencies, judging coverage, other frameworks.

## Risks

- Where unittest records `setUpClass` lines under pytest (first test's `|setup`, measured on understudy) is confirmed by Trin; native unittest lands in the empty context (AC6 message).
- A group row adds one row per shared run to totals; label it so it is not counted as a test result.
- Suffix matching can collide on common module names; AC1 refuses to guess. `@Switch`: dotted names and paths are untrusted; reuse existing segment and length checks, no path joins outside the project.

## Architecture (Morpheus re-review 2026-12-23: APPROVE with the narrowing below; supersedes the proposal)

**Principle: one group row per shared setup, built from lines the coverage tool recorded; no credit, no data flow, no new key or dependency.** Facts below marked (verified) were read in code or the index; (spike) are the user-supplied understudy measurements; (inferred) need Trin to confirm.

**What VIA can and cannot attribute, per runner (state this plainly in docs and report)**
| Runner | Where `setUpClass` lines land | Group row |
|---|---|---|
| pytest (`pytest-cov --cov-context=test`) | first test's `\|setup` context (spike: 22 files, 1,011 lines, 15 of 16 members empty) | Yes: those lines become the group row |
| native unittest (`coverage run`, `dynamic_context=test_function`) | the empty context, not separable from import-time lines (spike) | No. Row shows "no measurable run", Fix: run the same tests under pytest, or record setup in its own context. Per-test mapping (AC1) still works |
| Vitest capture | `beforeAll` work is dropped by the baseline take (Task 2.6 review, inferred) | No; members labelled, same Note |
| subprocess/e2e | own context by existing propagation | Nothing new |

**(a) Detection: unittest only, from the index; pytest scoped fixtures and JS `beforeAll` are NOT index-detectable.**
- unittest: symbols `setUpClass` (method, `parent_name` = class) and `setUpModule` (function, no parent) are in the symbols table (verified schema `parent_name`). One store query at the top of `import_contexts`, the same read that supplies `test_files` for `dotted_to_test_id`.
- pytest `scope=` is an argument of the decorator, not stored in the index (verified: decorators emit only a `fixture` reference). It is read today from the test file AST by `_collect_fixture_graph` / `_fixture_scope` (`coverage_report.py`), at report time. JS `beforeAll` is a call expression found by `js_test_analyzer` (`_SHARED_HOOKS`), also report time.
- Decision: v1 groups only unittest classes (setUpClass/setUpModule). pytest scoped fixtures and JS keep today's behavior (owner test holds the lines, members get the existing `shared_fixture` label). Said plainly in AC6; extend later by adding a recognizer, not a mechanism.

**(b) Entering pyramid, overlap and `classify_test` without double counting**
- `_covered_lines_by_test` stops merging phases for grouped tests: in a context `base|phase`, when `phase == 'setup'` and `base`'s class (or module) is in the group set from the store query, the lines go to the id `file::Class::[shared run]`, not to `base`. Members therefore never hold those lines; each line is held once, by the group row.
- The group row is an ordinary test row: a `test_runs` row (status `pass` if all members pass else `fail`, duration 0), a `<test>` symbol and `covered-by` edges via the unchanged `link_covered_symbols`. `get_test_efficiency_data` is driven by `test_runs` (verified), so the row exists only if that row is written; the row is added to the `test_runs` dict before `_import_test_runs`. Pyramid (`coverage_breadth.py`) and `_nearest_faster_overlap` then include it by construction; no change to either. Duration 0 means it is never slow-flagged; its level comes from breadth.
- Counts: mark the row `group: True` and skip it where `skipped` rows are already skipped (`coverage_unified.py` file/KPI rollups, `counted`), so totals, averages and "tests" counts do not include it.

**(c) Smallest report change: reuse the existing members label, add one row.**
- `_analyze_test_file_ast` (coverage_report.py) returns `{'setUpClass'}` or `{'setUpModule'}` in the shared set of a test whose class/module defines it (a few lines beside `_collect_fixture_graph`). `_resolve_shared_fixture_attribution` then finds the group row as the `cov > 0` owner and sets the provenance string already shown by report.js (`cov via shared fixture: ...`); reword that one string to `asserts on a shared run: <group> (N syms)`. `classify_test(shared_fixture_cov=True)` already prevents `slow-zero` for such members. The group row needs an `ast_by_tid` entry `(None, [], '', {marker})` so it is owner, not an error.
- No own table, tab or schema change.

**(d) Honest per-test numbers.** Members keep only `run` (and own `teardown`) lines; nothing is credited to a test it did not run. The first test's own function-level `|setup` lines also go to the group (it cannot be split from `setUpClass`); documented, small. Whether pytest-run unittest `setUp` lands in `|run` or `|setup` is (inferred): Trin confirms on understudy.

**(e) NOT covered:** the limits listed in AC6 (the only place they are stated), plus a test whose shared run is not structurally visible.

**Files and functions to change**
- `via/commands/coverage_inputs.py`: `dotted_to_test_id` (new), `_resolve_classname`, `parse_junit(path, root, test_files)`, Note/Missing text.
- `via/commands/coverage.py`: `import_contexts` (store read first; add group `test_runs` rows), `_covered_lines_by_test(data_file, info)` (dotted mapping, `|setup` routing), the `group` marker.
- `via/commands/coverage_report.py`: `_analyze_test_file_ast`, `_resolve_shared_fixture_attribution` (group row as owner), provenance text.
- `via/commands/coverage_unified.py`: skip `group` rows in rollups (as `skipped`); `via/web/static/report.js` or `via/data/report/report.js`: one label string.
- `via/core/missing_inputs.py`: `dynamic_context`, `unittest-xml-reporting` and "no measurable run" Fix text.
- Tests: `tests/unit/test_coverage_inputs.py`, new `tests/unit/test_coverage_unittest.py`, report tests for the row and label.

**Task split for Mouse**
| Phase | Task | Owner / Level | Scope |
|---|---|---|---|
| 0 | UT-0.1 design gate | Switch L1 | untrusted dotted names, group ids, store-derived paths |
| 1 | UT-1.1 unittest mapping, both paths, messages | Neo L2 | inputs, `import_contexts` store read, AC1, AC2 |
| 1 | UT-1.2 group row | Neo L2 | routing, `test_runs` row, marker, rollup skip, label (AC3-AC6) |
| 1a | gates | Trin L2 (pytest and native unittest on `../understudy`), Switch L2, Smith L2 (user test of the row and Note) | evidence in CHAT |
| 2 | UT-2.1 docs; UT-2.2 conformance and final review | Oracle L2; Tank L1, Morpheus L2 | |


## Verification plan

1. Unit: mapping (unique, ambiguous, unmatched, hostile names); group formation for unittest `setUpClass`/`setUpModule`; members never receive group lines; per-test `setUp`, import-time data tests, pytest fixtures and JS `beforeAll` stay ungrouped; pytest ids unchanged.
2. Real-world on `../understudy`, both runs: `unittest discover -s tests/python` and the pytest run. Expected: `LedgerTests` becomes one group row (about 22 source files, 1,011 lines) with 16 members labelled "asserts on a shared run" and honest zero or own-line coverage; the `STAGES` test stays ungrouped. Trin records counts. No VIA-run tests.
3. Gates: `bobp make test`, `lint-fast`, `security`; Switch on untrusted-name handling.

## Open question for the user

None required. Assumption to reverse if wrong: a group row appears in the test table as its own labelled row rather than only as a note on its members.
