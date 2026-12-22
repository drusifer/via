# Sprint 30 plan: JS module-pattern symbols (backlog 2) and auto-scope exclusions (backlog 3)

Author: Morpheus. Date: 2026-12-17. Status: READY FOR IMPLEMENTATION (no open user question).
Evidence: `agents/trin/SPRINT29_DOGFOOD.md` F2/F3. Backlog: `agents/cypher/BACKLOG.md` "Sprint 30 candidates (from Sprint 29 Task 6.2 dogfood)" items 2 and 3.
User decisions A and B are final and are implemented as written. Nothing below needs a user answer.

## 0. Findings that shape the design (code-verified)

1. **The JS report scope ignores roots today.** `coverage_unified._analyze` passes roots to `_compute_symbol_safety_net` for Python only (`roots=source_roots if lang == 'python' else None`), and `JavaScriptAdapter.module_coverage` calls the safety net with no roots. The JS headline (38/62) is therefore "every indexed JS symbol outside `JS_NON_SOURCE_DIRS` and hidden dirs", whatever `--js-source` says. This is why `via/data/js`, `agents/trin/...` and `scripts` counted. Excluding dirs at discovery alone would not move the headline; the report filter must change too, and explicit roots must reach it for "explicit bypasses auto exclusions" to be true.
2. **Hidden agent dirs are already excluded** in every JS layer (discovery `is_js_source_file`, importer `_excluded_by_location`, report `_is_javascript_test_path`, capture setup soft rule: any segment starting with `.`). So `.agents/`, `.claude/`, `.codex/`, `.continue/`, `.cursor/`, `.gemini/` already work. The real gap is the one non-hidden agent dir: `agents/` (the Bob layout, `agents/trin/sprint29_phase5_screenshots`, `agents/tools`).
3. **The harness** `via/data/js/via_vitest_setup.mjs` (18 symbols) and `vitest.via.config.mjs` (4 symbols, not caught by `_CONFIG_FILE` in the report filter, which only exists in discovery). Names are defined twice (`js_runner.SETUP_NAME/WRAPPER_NAME` and the files). The harness is loaded in the Vitest worker/config process before capture exists, so it can never show as covered.
4. **Symbol identity is `(name, symbol_type, file, parent_name)` with `get_symbol_id ... LIMIT 1`** (`via/db/store.py`) and the linker (`coverage._link_file_covered_symbols`) matches line sets against `js_body_ranges[(name, type, parent)]`. Two same-named symbols in one file, or parser and `js_body_ranges` disagreeing on a key, give permanently uncovered ghosts or wrong coverage. The parser and `js_body_ranges` are two parallel walkers today, pinned only by `SYMBOL_TABLE` in `tests/unit/test_coverage_import_js_hardening.py`.
5. **Grammar fact.** tree-sitter-javascript 0.25 names function expressions `function_expression` (and `generator_function`). The existing checks `value_node.type in ('arrow_function', 'function')` never match a function expression (`function` is the keyword token). That is why `const f = function () {}` is a global today. Neo must use `function_expression` and pin it with a test, not rely on this note.
6. **The Python side already has what it needs.** Python auto discovery only returns directories containing `__init__.py` and skips hidden dirs; `agents/` here has no `__init__.py`, so nothing under it is measured today. (Section 3.)

## 1. Part A: extract module-pattern symbols

### 1.1 What becomes a symbol (closed list)

A **module scope** is the statement list of: the program; the body of an IIFE; the body of a UMD factory; the body of a revealing-module IIFE. Inside any module scope these are symbols (new ones marked NEW):

| Shape | Symbol |
|---|---|
| `function f() {}`, `export function f() {}`, `const f = () => {}` | `function f` (unchanged) |
| `const\|let\|var f = function () {}` / `function g () {}` / `async function () {}` (NEW; value type `function_expression`) | `function f`, subtype `function_expression` |
| `export const f = function () {}` (NEW, same rule through the export wrapper) | `function f` |
| `const api = { m() {}, n: function () {}, o: () => 1, p: 5, q: { x() {} } }` (NEW) | object entity `api` (stored as `class`, subtype `object_literal`) with methods `m`, `n`, `o`; `p` and the nested `q` are skipped |
| `module.exports = { m() {} }` (NEW) | object entity `module.exports` with methods |
| `export default { m() {} }` (NEW) | object entity `default` with methods |
| `exports.f = function () {}` / `exports.f = () => 1` / `module.exports.f = ...` / `root.f = ...` / `window.f = ...` / `this.f = ...` (NEW; LHS is `<ident or this or module.exports>.<ident>`, RHS a function expression or arrow) | `function f` (name is the last property) |
| `root.Api = { m() {} }`, `exports.Api = { m() {} }` (NEW) | object entity `Api` with methods |
| `module.exports = function named () {}` (NEW) | `function named`; anonymous gives `function module.exports` |
| IIFE: `(function () {...})()`, `(function () {...}())`, `(function () {...}).call(this)` / `.apply`, `!function () {...}()`, `void function () {...}()`, `(() => {...})()`, `(async () => {...})()` (NEW) | none itself; its body is a module scope |
| UMD: `(function (root, factory) {...}(this, function () {...}))` (NEW) | none itself; the wrapper body and every function-expression or arrow argument with a block body are module scopes (the factory is the real module) |
| Revealing module: `const M = (function () {...})()`, `module.exports = (function () {...})()`, `root.M = (function () {...})()` (NEW) | `M` stays a global as today; the IIFE body is a module scope |
| **One level of nesting, only inside a module scope entered through an IIFE/UMD/revealing-module** (NEW): a function declaration, arrow const or function-expression const that is a direct statement of the body of a function symbol of that scope | `function renderHeader` with `parent_name = initReport` (label `initReport.renderHeader` in the safety net) |

Why one nested level (decision, Morpheus): in `report.js` almost all code lives inside `initReport` (about 900 lines, about 30 inner `render*` functions). With function-level symbols only, every report test would cover `{initReport, helpers}`, the false "slow + 0 cov" flags would just turn into `slow + overlap` flags (the unsafe direction for "delete this test", the very over-reporting caveat the page already carries). One nested level gives tests distinct covered sets. It is limited to IIFE/UMD scopes so ordinary ES modules keep today's "nested functions are not symbols" rule and nothing changes for them. The enclosing function stays covered whenever any nested line runs (its body range spans the nested bodies), which is correct (it was entered).

Not symbols (documented limits, listed in `SAFETY_NET_NOTE`): callbacks (`items.forEach(function () {})`), functions nested deeper than one level, class-field arrows, generator functions, `X.prototype.m = function`, AMD `define([...], fn)` outside a UMD wrapper, anonymous returned objects (`return { a() {} }` inside a factory), module-level const values, any shape not in the table. Backlog candidates for later: prototype assignments, `define()`, returned inline objects.

### 1.2 Where it lives (one shared walker, no second source of truth)

New private module `via/parsers/_js_scopes.py` (pure, no DB, no I/O):

- `iter_module_scopes(root_node) -> Iterator[ScopeEntry]`: iterative work stack, yields `(statements, in_module_pattern)` for the program and every IIFE/UMD/revealing-module body found, depth-capped.
- `describe_module_pattern_symbols(node, in_module_pattern) -> list[Descriptor]`: for one statement, the NEW symbol shapes (function expressions, object literals, export assignments, nested level). `Descriptor` carries `kind` (`function` | `object`), `name`, `parent`, `subtype`, the declaration node (span) and the function-like node(s) (body range). One function, used by BOTH consumers.
- Constants (all pinned by tests): `MAX_SCOPE_DEPTH = 4` (IIFE inside IIFE...), `MAX_SCOPE_NODES = 100_000` (statement and member nodes inspected per file, same order of magnitude as `MAX_PATH_ELEMENTS`), `MAX_OBJECT_MEMBERS = 1_000`, `MAX_MODULE_SYMBOLS = 10_000`, `MAX_UNWRAP = 8` (parentheses, `!`/`void`/`+`/`-`, `.call`/`.apply` peeled while detecting an IIFE).

Consumers:
1. `via/parsers/javascript_parser.py`: `_extract_symbols` iterates scopes instead of only `root_node.children`; the existing handlers run unchanged on every statement of every scope; a new `_ExpressionStatementHandler` (export assignments) and the extended `_extract_var_declaration` call `describe_module_pattern_symbols`. Existing top-level output for ordinary modules must stay byte-identical (only exceptions: `const f = function () {}` moves from `globals` to `functions`; an object literal with function members moves from `globals` to an object `ClassEntity`; both are the intended change and listed in the CHANGELOG). Objects are emitted as `ClassEntity(symbol_subtype='object_literal')` so indexing, the class/method linker and the "class covered by its methods" deferral are reused. `FunctionEntity` gets an additive `parent_name: Optional[str] = None` (nested level only).
2. `via/commands/js_body_ranges.py`: iterates the same scopes and calls the same descriptor function, so `(name, 'function', parent)` and `(member, 'method', object)` keys are produced from one definition. Update the module docstring and `SAFETY_NET_NOTE`.
3. `via/services/indexing.py` `_store_function_symbols`: pass `parent_name=getattr(func, 'parent_name', None)` and `parent_class` to `_calculate_qualified_name`. `via/commands/coverage.py` `_iter_symbol_ranges`: yield `(func.name, 'function', getattr(func, 'parent_name', None), ...)`.
4. De-duplication (required, finding 4): symbols added by the new paths are dropped when `(kind, name, parent)` already exists in the result (first wins). Pre-existing top-level behaviour is not de-duplicated (no change to old outputs).

Calls, HTTP calls and string constants (`_extract_all_calls` and friends) stay top-level only for now. That is a known gap, not a regression; note it in the ADR consequences.

### 1.3 Bounds and parser safety (consistent with Phase 5)

- All walks are iterative (explicit stack/queue); no recursion on tree depth. IIFE detection peels at most `MAX_UNWRAP` wrapper nodes, so a 10,000-deep `((((...))))` costs a constant.
- The walker visits statements and object members only, never every AST node; `MAX_SCOPE_NODES` bounds it. When any cap is reached the walker stops adding module-pattern symbols and returns what it has (no exception, no `parse_error`, because the file is syntactically fine); a cap hit must be asserted by a test.
- Existing guards stay: parser `_MAX_SIZE` 10 MiB, `js_body_ranges.MAX_SOURCE_BYTES` 5 MiB, linker `MAX_LINK_SOURCE_BYTES`. Partial parse (ERROR nodes) still returns every valid symbol and sets `parse_error`; a syntax error inside an IIFE must not hide symbols outside it or crash the walker.
- Symbol names come from source text: names are only stored through the existing parameterised `insert_symbol`; printed names already go through `safe_display`; the new walker adds no new output channel. Names are bounded (`_node_text` slice capped at 256 characters in the descriptor; longer identifiers are skipped).
- No eval, no file reads, no new dependency.

## 2. Part B: auto scope exclusions

### 2.1 The closed lists (in `via/commands/source_roots.py`, the single owner)

```
AGENT_TOOL_DIRS = frozenset({
    'agents',                                   # the only non-hidden member; matched ONLY as the first path segment
    '.agents', '.claude', '.codex', '.continue', '.cursor', '.gemini',
    '.windsurf', '.aider', '.roo', '.cline', '.kiro',   # hidden: already excluded everywhere; listed so the closed list is explicit and pinned
})
HARNESS_SETUP_NAME = 'via_vitest_setup.mjs'      # js_runner.SETUP_NAME imports these (one definition)
HARNESS_WRAPPER_NAME = 'vitest.via.config.mjs'   # js_runner.WRAPPER_NAME imports these
TOOL_HARNESS_FILES = frozenset({HARNESS_SETUP_NAME, HARNESS_WRAPPER_NAME})   # matched by basename, any depth
JS_OUTPUT_DIRS_EXTRA = frozenset({'htmlcov', 'playwright-report', 'test-results', 'storybook-static'})
JS_NON_SOURCE_DIRS = <existing set> | JS_OUTPUT_DIRS_EXTRA
```

Decisions inside the lists:

- **`agents/` is matched only as the first path segment** (project-relative). `src/agents/planner.js` (an LLM app's real code) stays measured. A top-level `agents/` is the deployed Bob/agent folder. This also means the capture setup file (`excluded_segments`, any-depth, `via/data/js/*.mjs`) and `SHA256SUMS` are NOT touched: the Python importer applies the top-level rule when it filters recorded files (any `agents/...` line a test happens to execute is dropped at import). No Switch re-review of the static harness is needed.
- **Harness by basename** (not by a `via/data/js` path): works wherever the package is vendored or the repo is dogfooded, and `scripts/` stays measured. A pin test ties `TOOL_HARNESS_FILES` to the `*.mjs` files shipped in `via/data/js`, so a new harness file cannot be forgotten.
- **Output dirs**: already excluded (`.via`, `coverage`, `build`, `dist`, `out`, `target`, every hidden dir such as `.nyc_output`, `.next`, `.turbo`). Gaps closed: `htmlcov` (Python coverage HTML ships a JS file), `playwright-report`, `test-results`, `storybook-static`. Because they go into `JS_NON_SOURCE_DIRS` they flow into `.via/js/config.json` and `js_runner._SKIP_DIRS` for free (the single-list rule).
- **The report never scans its own output**: default output `coverage/via-test-quality-report.html` lives under `coverage` (excluded), the run dir is `.via` (excluded), and the report is HTML (never indexed as JS). Pin test: the first segment of `DEFAULT_REPORT_PATH` is in `JS_NON_SOURCE_DIRS`. A custom `--output` dir cannot add JS to the index because the output is `.html`.
- `scripts/` stays measured (no change). `tests`, `test`, `__tests__`, `e2e`, `__mocks__` unchanged.

### 2.2 One predicate, used everywhere

`source_roots.is_js_auto_excluded(rel_path) -> bool`: True if any directory segment is in `JS_NON_SOURCE_DIRS` or hidden (starts with `.`), or the first segment is in `AGENT_TOOL_DIRS`, or the basename is in `TOOL_HARNESS_FILES`. Replace the four inline copies:

- `is_js_source_file` (discovery) keeps its extension / `.d.ts` / `.min.js` / test / `*.config.*` checks and calls the predicate for the rest.
- `coverage_js_import._excluded_by_location` roots-None branch.
- `coverage_report._is_javascript_test_path` (rename to `_is_javascript_production_path`, see 2.3).
- `js_runner._SKIP_DIRS` also includes `AGENT_TOOL_DIRS` (depth-1 project detection must not pick a vitest project inside `agents/`).

`ALWAYS_EXCLUDED = {node_modules, .via, .git}` and test-file names (`.test.`, `.spec.`) stay hard rules that no root can bypass (Phase 2 re-approval).

Include patterns from the user's own vitest `coverage.include` and tsconfig `include` keep using the unchanged `JS_NON_SOURCE_DIRS` check in `_pattern_to_root` (they are user intent, not auto detection); `agents/**` there is honoured. (A pattern that names an agent dir is not "dropped".)

### 2.3 Report scope plumbing (so explicit roots bypass and the headline moves)

- `coverage_run._javascript_run_info`: add `'roots': list(ctx.js_roots)` when not whole-project, and `'explicit': ctx.requested_js_sources != [AUTO_SOURCE]`. (Roots are final: after `_step_vitest` may replace them with `coverage.include`.)
- `coverage_unified.normalize_run_info`: keep `roots` for `javascript` (same `_clean_roots`, bounded and untrusted-input safe); add a bool `explicit` (False when absent). Python entries unchanged.
- `coverage_unified._analyze`: pass `roots` and `explicit` for both languages.
- `coverage_report._compute_symbol_safety_net(store, language, roots=None, explicit=False)`: JS branch becomes `_is_javascript_production_path(path, roots, explicit)`: hard rules always (test names, `node_modules`, `.via`, `.git`); if `roots` is given the file must be under one; unless `explicit`, `is_js_auto_excluded` also applies (this is what drops `agents/`, harness, outputs that sit inside a discovered root such as `src/build/`); if `roots` is None the auto predicate applies (report-only invocation, whole-project fallback). The Python branch is untouched.
- `TestLanguageAdapter.module_coverage(data_ref, index_root, roots=None, explicit=False)`: add the two optional parameters to the base class and both adapters; the Python adapter ignores them.
- Consequence to state in the CHANGELOG: JS symbol numbers are now scoped to the run's JS roots (Python D1 parity). Expect the JS headline on this repo to change (scope = `via/data/report`, `via/web/static`, `scripts`; harness and `agents/` gone, `report.js` symbols present).
- Note when auto skips agent folders (small, recommended): `DiscoveryResult` gets additive `agent_skipped: int = 0` (count of indexed JS files whose first segment is a non-hidden `AGENT_TOOL_DIRS` member); `resolve_js_roots` appends `Note: skipped N JS file(s) in agent folders (agents/); use --js-source to measure them`. This protects a project whose real code is under a top-level `agents/` (silent loss otherwise). Smith consult on the wording only (policy is the user's and is final).

### 2.4 Python: consistency answer

**Recommendation: no Python behaviour change in this sprint.** Reasons: (1) Python auto scope selects packages by `__init__.py`; `agents/tools/*.py` are scripts, not a package, and hidden agent dirs are already skipped, so the defect does not occur there (verified: no `__init__.py` under `agents/`); (2) `is_excluded_path` and `STANDARD_OMIT_PATTERNS` apply in every mode, so adding `agents` would silently stop `--source agents` and `--source .` from reporting a legitimate `agents` package, violating "explicit bypasses"; (3) a Python package named `agents` is a plausible product and Python has no discovery note; (4) the golden Python payload must not change. Pin the current behaviour with a test (below) and add one backlog item for the Python whole-project fallback (`--source .` or no packages found measures `agents/tools/*.py` today; low severity, separate decision). Neo must run `tests/unit/test_coverage_report_golden.py` and keep it byte-identical.

## 3. Tests first (order = implementation order; each slice red, then green; use `bobp make test FILE=<path>`)

**Slice 1: lists and predicate** (`tests/unit/test_js_source_roots.py`, `tests/unit/test_source_roots.py`)
1. `is_js_source_file` parametrised: `agents/trin/shots/a.js`, `agents/tools/x.mjs` False; `src/agents/planner.js` True; `.agents/x.js`, `.claude/x.js`, `.codex/x.js`, `.continue/x.js`, `.cursor/x.js`, `.gemini/x.js` False; `via/data/js/via_vitest_setup.mjs`, `via/data/js/vitest.via.config.mjs` False; `scripts/security-scan-js.mjs` True; `htmlcov/c.js`, `playwright-report/a.js`, `test-results/a.js`, `storybook-static/a.js` False.
2. `is_js_auto_excluded` has the same truth table and is the function the other layers call (assert via monkeypatch spy or by calling each layer with the same paths).
3. Pins (update the shared-list pin tests): `TOOL_HARNESS_FILES == {p.name for p in DATA_DIR.glob('*.mjs')}`; `{js_runner.SETUP_NAME, js_runner.WRAPPER_NAME} == TOOL_HARNESS_FILES`; `AGENT_TOOL_DIRS` equals the literal closed list; `JS_OUTPUT_DIRS_EXTRA <= JS_NON_SOURCE_DIRS`; `js_runner._SKIP_DIRS >= JS_NON_SOURCE_DIRS | AGENT_TOOL_DIRS`; `test_js_capture.py::test_config_json_carries_the_single_exclusion_list` still equals `sorted(JS_NON_SOURCE_DIRS)` (it now includes the four new dirs; `agents` is NOT in config.json); first segment of `coverage_report.DEFAULT_REPORT_PATH` is in `JS_NON_SOURCE_DIRS`; Python `NON_SOURCE_DIRS` and `STANDARD_OMIT_PATTERNS` are byte-for-byte unchanged (literal expected sets).
4. `discover_js_roots_ex` on an index containing `agents/trin/shots/a.js`, `via/data/js/*.mjs`, `scripts/s.mjs`, `via/web/static/app.js`: roots are `scripts` and `via/web/static` only; `agent_skipped == 1` and the Note text appears in `resolve_js_roots(...).notes`; no note when nothing was skipped.
5. Python pin: `discover_source_packages_ex` on an index with `agents/tools/x.py` (no `__init__.py`), `.agents/skills/p/__init__.py`, `pkg/__init__.py` returns `['pkg']` (documents section 2.4).

**Slice 2: importer and runner** (`tests/unit/test_coverage_import_js.py` or `test_coverage_import_js_hardening.py`, `tests/unit/test_js_capture.py`)
6. `resolve_covered_file` with `roots=None`: `agents/x.js` and the harness basename are rejected ("excluded directory"/"excluded file"); with explicit `roots=['agents/x']` accepted; `node_modules` and `.via` rejected under any roots (existing test stays).
7. `test_explicit_root_overrides_the_excluded_directory_rule` style test for `agents`: auto records nothing under `agents/`, explicit `--js-source agents/lib` records it.
8. Detection does not pick a vitest project under `agents/`.

**Slice 3: report scope** (`tests/unit/test_coverage_report_unified.py`, new `tests/unit/test_js_report_scope.py`)
9. `_compute_symbol_safety_net` JS with index rows under `via/web/static`, `scripts`, `agents/x`, `via/data/js/via_vitest_setup.mjs`, `src/build/y.js`, `tests/t.js`, and combinations: `roots=None` drops agents/harness/build/tests; `roots=['via/web/static']` keeps only that; `explicit=True, roots=['agents/x']` keeps `agents/x` rows; `explicit=True` still drops `node_modules`, `.via` and test-named files; `explicit=False, roots=['src']` drops `src/build/y.js`.
10. `normalize_run_info`: JS `roots` cleaned and bounded (hostile values dropped, same as Python), `explicit` coerced to bool, Python entry unchanged; missing keys degrade, never raise.
11. `_javascript_run_info` carries roots and explicit; `--js-source agents/x` run reports `explicit=True`.
12. Golden: `test_coverage_report_golden.py` unchanged and green (Python payload byte-identical); JS entries may differ and any updated JS expectation is listed in the Neo handoff.
13. `module_coverage` signature: Python adapter ignores `roots/explicit`; JS adapter result equals the safety net numbers with the same scope.

**Slice 4: parser** (new `tests/unit/test_javascript_parser_module_patterns.py`; real parses, no mocks)
14. One table-driven test per row of section 1.1 (IIFE forms: plain, `()` inside, `.call(this)`, `!`, `void`, arrow, async arrow; UMD with factory arg; revealing module; function-expression consts; objects; export assignments; `export default {}`), asserting names, types, subtypes, parents, line spans, and that other members/values are not symbols.
15. Negative table: callbacks, nested depth 2, `X.prototype.m = function`, generator, class-field arrow, `const o = { p: 5 }` (stays a global), `module.exports = factory()`, anonymous default function, IIFE inside a plain function body (not a module scope), non-function object members, nested object `q`.
16. Nested level: only inside an IIFE/UMD scope; ordinary top-level function with inner function is unchanged (explicit regression row).
17. De-duplication: same name twice in one scope and across scopes yields one symbol (first wins) and one DB identity; existing duplicate top-level behaviour unchanged.
18. Bounds: depth `MAX_SCOPE_DEPTH + 1` IIFEs stops at the cap; 20,000 sibling IIFEs and a 100,000-statement file stop at `MAX_SCOPE_NODES` with a result and no exception; an object with 5,000 members yields at most `MAX_OBJECT_MEMBERS`; 10,000-deep `((((...))))` and 10,000 nested `!function(){...}` do not raise `RecursionError` (iterative); runtime bounded (assert `< 10 s` like the other bounds tests); symbols per file `<= MAX_MODULE_SYMBOLS`.
19. Partial parse: syntax error inside an IIFE and inside an object literal still returns symbols from the rest of the file with `parse_error` set; no crash.
20. `.ts`/`.tsx`/`.mjs`/`.cjs` routing: the same IIFE and `module.exports` shapes parse in `.js`, `.cjs`, `.ts` (and a TSX component file is unchanged).
21. Existing parser, tsx and index tests unchanged and green (`test_javascript_parser_tsx.py`, `test_sprint11_c1.py`, `test_sprint16_c2.py`, `test_sprint17_c2.py`, `test_sprint18_c1.py`).

**Slice 5: ranges, indexing, linking** (`tests/unit/test_js_body_ranges.py`, `tests/unit/test_coverage_import_js_hardening.py`)
22. `SYMBOL_TABLE` (D2) updated and extended: `const a = function () { return 1; };` now yields `("a","function",None)`; `const o = { m() { return 1; } };` yields `("m","method","o")`; IIFE, UMD, export-assignment and nested-level rows; `test_function_expression_assigned_to_a_const_is_not_a_symbol` is inverted. The table keeps asserting `set(ranges) <= indexed` (parser and ranges agree).
23. Drift pin: for a corpus of module-pattern files (the fixtures of slice 4 plus the real `via/data/report/report.js`), `{keys of js_body_ranges}` equals the parser's keys for every symbol that has an executable body.
24. Indexing: a module-pattern fixture is indexed; nested symbol has `parent_name` and qualified name; same-name symbols in two scopes yield one row.
25. Linking: fixture with an IIFE module and synthetic per-test line sets: the test that executes only `b` covers `b` (and its enclosing function) and not `a`; an object method is covered by its test and the object `class` row is covered through its methods; a never-called nested function stays uncovered.
26. `SAFETY_NET_NOTE` updated; `test_the_javascript_adapter_exposes_the_safety_net_note_as_data` still passes (`callbacks`, `class-field arrows` remain in `not_symbols`; new kinds appear in `symbols`).
27. **Real-file pin** `tests/unit/test_js_report_symbols.py`: parse `via/data/report/report.js`: `parse_error is None`; symbols include `parseHash`, `bannerText`, `initReport`, `safeLang` and at least one `initReport.<nested>` symbol; at least 20 symbols in total; and parsing is deterministic and under 5 s.

**Slice 6: end to end** (extend an existing `test_js_capture.py` project fixture; only if the Vitest toolchain test fixtures already exist, which they do)
28. A tiny project with `src/mod.js` written as an IIFE and `tests/mod.test.js`: after capture + import the covered-symbol count of the test is > 0 (was 0), `via coverage run`-equivalent report data shows no `slow + 0 cov` for it.

**Slice 7 (optional, last; skippable without blocking acceptance): "symbols not extractable" fallback**
29. `_compute_symbol_safety_net` (JS) adds `unextractable_files` (sorted, at most 20): in-scope JS files that were measured but have zero function/method/class rows; report front end shows one line `N JS file(s) in scope have no extractable symbols (tests that only exercise them show 0 covered symbols): a.js, b.js` in the safety-net section; additive payload field, `report.js` DOM-only rendering (no `innerHTML`), new `tests/js/report.test.js` case and a unit test; Python payload and golden unchanged. Rationale for "optional": after Part A the only remaining false 0-cov signal comes from shapes outside the closed list; the note makes that residue honest.

## 4. Files to touch

Production: `via/commands/source_roots.py` (lists, predicate, `agent_skipped`, note), `via/commands/js_runner.py` (import harness names, `_SKIP_DIRS`), `via/commands/coverage_js_import.py` (roots-None branch uses predicate), `via/commands/coverage_report.py` (`_is_javascript_production_path`, `_compute_symbol_safety_net` signature), `via/commands/coverage_unified.py` (`normalize_run_info`, `_analyze`), `via/commands/coverage_run.py` (`_javascript_run_info`, help text for `--js-source`/`--source` mentioning agent folders), `via/commands/test_languages.py` (`module_coverage` signature on base and both adapters), `via/parsers/_js_scopes.py` (NEW), `via/parsers/javascript_parser.py`, `via/parsers/base.py` (`FunctionEntity.parent_name`), `via/commands/js_body_ranges.py` (walker, `SAFETY_NET_NOTE`, docstring), `via/commands/coverage.py` (`_iter_symbol_ranges`), `via/services/indexing.py` (`_store_function_symbols`). Slice 7 only: `via/data/report/report.js`. `via/data/js/*` and `SHA256SUMS` are NOT modified.

Tests: listed per slice above (new: `test_javascript_parser_module_patterns.py`, `test_js_report_symbols.py`, `test_js_report_scope.py`; updated: `test_js_source_roots.py`, `test_source_roots.py`, `test_js_capture.py`, `test_js_body_ranges.py`, `test_coverage_import_js_hardening.py`, `test_coverage_report_unified.py`).

## 5. Review gates and risks

- **Switch review: YES (scoped, one pass on the final diff, not on the plan).** Why: (a) the parser walks untrusted source (bounds, no recursion, partial parse) and the new caps need an adversarial check; (b) the exclusion predicate is a trust boundary (`node_modules`/`.via`/`.git` and test files must stay unbypassable under explicit roots); (c) `normalize_run_info` takes new untrusted `roots/explicit` into the report payload (injection and size); (d) untrusted names reach the index and printed notes. Scope the review to those four points; the harness `.mjs` is unchanged, so no re-review of C1-C26 capture hardening.
- **Smith: consult only** on the wording of the agent-folder Note and the `SAFETY_NET_NOTE` copy (policy itself is the user's, final).
- Risk 1: `class` rows for object literals appear in the "uncovered top 15" list with type `class`; acceptable, documented as `object_literal` subtype. If the web heatmap (`get_symbol_coverage_counts` without language) looks wrong for objects, Neo reports it, does not special-case it.
- Risk 2: JS symbol counts rise for every JS project (function-expression consts and objects are now symbols): CHANGELOG entry, no schema change (no migration; `parent_name` and `symbol_subtype` columns exist).
- Risk 3: after Part A, JS tests of `report.test.js` get covered symbols; whether the remaining JS flag count reaches the backlog target (<= 2) is measured by Trin in the dogfood rerun, not assumed. If more than 2 remain, report them with their flag types and stop; do not tune the thresholds.
- Risk 4: a project whose real code sits in a top-level `agents/` loses it from auto scope; mitigated by the Note, the explicit `--js-source agents`, and the CHANGELOG line.
- No new dependency, no new make target, no new language or runtime: no Tank Phase 0.

## 6. Acceptance list (for Neo and Trin)

A1. Every row of the section 1.1 table is a test and passes; every row of the negative table passes (slice 4 tests 14-16).
A2. Caps are constants with tests; adversarial inputs finish without exception and without recursion (test 18).
A3. `js_body_ranges` and the parser agree on every key (tests 22-23); linking behaves as in test 25.
A4. Real `via/data/report/report.js` yields at least 20 symbols including `initReport` and a nested one (test 27).
A5. `is_js_auto_excluded` is the only implementation of the auto rules; discovery, importer, report and runner all use it; the closed lists are pinned (tests 1-3, 6, 8).
A6. Explicit `--js-source` bypasses `agents/`, harness and output-dir exclusions in capture, import and report; `node_modules`, `.via`, `.git` and test-named files never bypass (tests 6-7, 9).
A7. On this repo `via/data/js/*.mjs` and `agents/**` no longer appear in discovery, in the JS symbol safety net or in the uncovered list; `scripts` still does (tests 4, 9).
A8. Python behaviour and golden payload unchanged (tests 5, 12, literal-set pins).
A9. Full gates: `bobp make test FILE=...` per slice while iterating; one full `bobp make test`, `bobp make lint`, JS unit tests (`tests/js`), and `bobp make security-scan` at the checkpoint (no push/tag/release).
A10. Trin dogfood rerun on this repo (one `via coverage run`) with before/after table: failed count (item 1 is separate), JS flagged 19 -> measured, JS symbols and coverage, no `slow + 0 cov` on `report.test.js`, harness and `agents/` absent from scope; reported, not tuned.
A11. Switch scoped review PASS on the final diff.

## 7. Items for Cypher (CHANGELOG `[Unreleased]` and docs)

Changed:
- "JavaScript symbol extraction now understands module patterns: IIFE, UMD and revealing-module files, function expressions assigned to a const, object literals with methods, `exports.x =` / `module.exports =` assignments, and one level of functions nested inside those modules. Files such as the report's own `report.js` no longer show as having zero symbols, so their tests no longer get the `slow + 0 cov` flag. JS symbol counts will rise on projects that use these patterns."
- "`via coverage run` auto scope no longer measures agent and skill folders (a top-level `agents/`, plus `.agents`, `.claude`, `.codex`, `.continue`, `.cursor`, `.gemini` and similar hidden folders), via's own Vitest harness files, or test/coverage output folders (`htmlcov`, `playwright-report`, `test-results`, `storybook-static`, in addition to `coverage`, `build`, `dist`). `--js-source DIR` still measures anything you name (except `node_modules`, `.via`, `.git` and test files). A `Note:` tells you when auto skipped files in `agents/`."
- "The JavaScript symbol coverage in the report is now limited to the run's JS source roots (as Python already was), so `--js-source` changes what the report counts."
- "Known limits (JS): callbacks, deeper nested functions, `X.prototype.m = function`, AMD `define()` and generator functions are still not symbols; JS symbol coverage is understated for them."

Docs: `docs/specs/test_coverage.md` (JS symbol list, exclusions, scope-in-report), `README.md`/user guide auto-scope paragraph if present, `via coverage run --help` text (code change in `coverage_run.py`). Oracle: record **ADR-30-1** (module-pattern symbols: shared walker, one nested level only inside IIFE/UMD scopes, caps, parent_name for nested functions, calls/strings still top-level only) and **ADR-30-2** (auto-scope exclusions: closed lists, `agents/` first-segment only, harness by basename, one predicate, report scope receives roots and `explicit`, Python unchanged and why) in `docs/DECISIONS.md`; update `via/commands/js_body_ranges.py` docstring and `docs/DOMAIN.md` glossary only if the "symbol" definition is stated there.

Backlog additions (Cypher): Python whole-project fallback measuring `agents/tools/*.py` (low); prototype assignments, AMD `define()` and returned inline objects; calls/HTTP/string extraction for module-scope symbols; nested symbols beyond one level only if dogfood shows a need.

## 8. Handoff

`@Neo *swe impl` slices 1 to 6 in order (tests first, targeted `FILE=` runs), slice 7 last and optional; then `@Trin *qa verify` plus the dogfood rerun (A10), `@Switch *sec review` (scoped, section 5), `@Smith *user consult` on the two wordings, `@Cypher *pm` for section 7, `@Oracle *ora record` ADR-30-1/2. Rules for Neo: activate `.venv`; make targets only through `bobp make`; no probes, no sleep loops; no commit of `.continue/`; no push/tag/release.
