# JS assertion-smell corpus (Sprint 29, Task 5.1)

Status: **RATIFIED by Morpheus 2026-12-17 (Task 5.1; decisions in section 8)**. Neo implements Task 5.2 against it; acceptance list in `agents/morpheus/SPRINT29_TASK51_RATIFY.md`.
Author: Trin. Traces: STORY-VIA-290 AC1-5, ADR-29-3 (analyzer is `via/parsers/js_test_analyzer.py`, report-time, tree-sitter only, no regex scraping), ADR-29-9 (grammar routing), C11 (output sinks), C26 (iterative walks).

`manifest.json` is the **oracle** (one row per test: assertion count, smell codes in order, shared helpers). The `.test.*` files are inputs only; they are never executed by Vitest (`vitest.config.ts` includes only `tests/js/**`), never collected by pytest, and are skipped by `security-scan-js` (`**/fixtures/**`). `tests/js_smell_corpus.py` is the loader; `tests/unit/test_js_smell_corpus.py` (already green, 133 tests) proves the corpus parses with the real grammars. No analyzer code exists yet.

## 1. Smell parity list (Python -> JS)

Python source of truth: `via/commands/coverage_report.py` (`_inspect_test_ast`, `_detect_tautology`, `_try_swallows_assert`, `_is_broad_raises`, `_collect_assert_helpers`, `_resolve_shared_fixture_attribution`). The report renders smells from a closed allow-list (`SMELL_META` in `via/data/report/report.js`), so JS **reuses the Python codes wherever the smell is the same** (AC4 "same presentation") and adds two new codes.

| # | Python smell | JS code | Decision | JS definition (details in section 3) |
|---|---|---|---|---|
| 1 | `no-asserts` | `no-asserts` | ADOPT | no assertion counted in the test body or in hooks that apply to it |
| 2 | `tautology` (`assert True`, `x == x`, `len(x) >= 0`) | `tautology` | ADOPT | `expect(<literal>)` with a trivially-true matcher; `expect(x).toBe(x)`; `expect(x.length).toBeGreaterThanOrEqual(0)` |
| 3 | `swallowed-assert` (assert in `try` whose handler never re-raises) | `swallowed-assert` | ADOPT | assertion in a `try` block whose `catch` has no `throw` |
| 4 | `broad-raises` (`pytest.raises(Exception)` without `match`) | `broad-raises` | ADOPT, narrowed | `toThrow(Error)` / `toThrowError(Error)` (base class only, no message/pattern). Bare `toThrow()` is NOT flagged (idiomatic; Python has no equal) |
| 5 | `conditional-only` (all asserts inside `if`/`for`/`except`) | `conditional-only` | ADOPT, extended | all assertions inside `if`/`switch`/`catch`/loop over a non-literal/**empty-literal loop**/**never-invoked callback** (AC2 items) |
| 6 | `mock-only-asserts` (only `assert_called*`) | `mock-only-asserts` | ADOPT | every assertion is a mock matcher (`toHaveBeenCalled*`, `toHaveBeenLastCalledWith`, `toHaveReturned*`, ...) |
| 7 | (none) | `no-matcher` | NEW (AC2 "`expect(...)` with no matcher call") | `expect(x)` chain that never reaches a matcher call; needs a new `SMELL_META` entry |
| 8 | (none) | `not-throw-only` | NEW (AC2 "`.not.toThrow`-only") | every counted assertion is `.not.toThrow()`/`.not.toThrowError()`; needs a new `SMELL_META` entry |
| 9 | fixture attribution (`_resolve_shared_fixture_attribution`) | hook/helper attribution, not a smell | ADOPT as analogue (AC3) | see section 3.7 |
| - | `_is_fixture_func` exemption, pytest fixture graph, `@pytest.mark` | n/a | NOT APPLICABLE | Python-only mechanism (story: fixture attribution is out except the hooks analogue) |
| - | missing `await` on `expect(...).resolves/rejects` | n/a | NOT APPLICABLE (deferred) | needs control/type flow; syntactic AST cannot tell a floating promise from an intentionally returned one |
| - | `toBeTruthy` on non-literal, `toBeDefined` on a variable, `.toBe(true)` on a call | n/a | NOT APPLICABLE | weak but not provably trivial; flagging them would breach zero-false-positive (AC5) |
| - | `expect(f()).toBe(f())` (calls on both sides) | n/a | NOT APPLICABLE (deliberate non-flag) | Python flags it; JS side effects/idempotence tests are common, so calls never count as self-compare |
| - | skipped/todo tests (`it.todo`, no body) | n/a | NOT APPLICABLE | not analyzed; no entry (the runner's `skipped` flag is a separate R5 concern) |

New-code obligations for Task 5.2: add `no-matcher` and `not-throw-only` to `SMELL_META` (labels `NO MATCHER`, `NOT-THROW ONLY`, class `b-low`), keep the closed allow-list, and re-run the Task 4.3 template lint (C11).

## 2. Counting rules (assertion count = what the report prints)

Counted, each call site = 1 (static count, not runtime iterations):
- a matcher call terminating an `expect(...)` / `expect.soft(...)` / `expect.poll(...)` chain; modifiers `.not`, `.resolves`, `.rejects` are transparent;
- `expect.assertions(n)` and `expect.hasAssertions()` (ADR-29-3; also the guard in 3.5);
- `expectTypeOf(...)...` and `assertType<...>(...)` matcher calls;
- `assert(...)` and `assert.<anything>(...)` (node:assert, chai assert), whatever it was imported from;
- chai chains: `expect(x).to.be.a('number')` (ends in a call) and `expect(x).to.be.true` (ends in a chai property; see 3.3);
- a call to a **local assertion helper** (3.7) or to an unresolved name matching `^(assert|expect|verify|check)([A-Z_]|$)` (analogue of Python's `assert_` prefix, covers imported helpers).

Not counted: text in comments or strings (tree-sitter nodes only), an `expect(x)` with no matcher (that is `no-matcher`), `vi.fn`/`expect.any`/`expect.objectContaining` asymmetric matchers used as arguments.

Result tuple (parity with Python's 4-tuple, `JavaScriptAdapter.test_ast_info`): `(asserts, smell_codes, detail, shared_helpers)`. `smell_codes` order is walk order for in-body smells, then summary smells in this order: `no-asserts`, `conditional-only`, `mock-only-asserts`, `not-throw-only`. Duplicates collapse (first detail kept), like Python. `detail` is `; `-joined, each part at most 60 characters of source, passed through `safe_display` (no Cc/Cf/Zl/Zp characters, total at most 80 characters).
`no-asserts` is suppressed when `no-matcher` fired (the dangling `expect` is the more specific diagnosis).

## 3. Detection rules (what the fixtures pin down)

3.1 **no-asserts**: count is 0 after adding hook assertions (3.7). A test with a callback body is analyzed; `it.todo(...)` / a call with no function argument produces no entry. `it.skip` with a body is analyzed normally; `it.fails` is analyzed like any test.

3.2 **tautology** (never for negated chains; never when either side contains a call, `new`, `await`, `++/--`, or assignment):
- `expect(<literal>).toBe|toEqual|toStrictEqual(<same literal>)`;
- `expect(<truthy literal>).toBeTruthy()`, `expect(<falsy literal>).toBeFalsy()`, `expect(null).toBeNull()`, `expect(undefined).toBeUndefined()`, `expect(<non-undefined literal>).toBeDefined()`;
- `expect(E).toBe|toEqual|toStrictEqual|toBeLessThanOrEqual|toBeGreaterThanOrEqual(E)` where both `E` are structurally identical identifier/member chains or literals (compare node types and leaf text, iteratively);
- `expect(<member chain ending in .length>).toBeGreaterThanOrEqual(0)`.

3.3 **no-matcher**: an `expect(...)`/`expect.soft(...)` call whose chain ends with no matcher call: bare `expect(x);`, `expect(x).not;`, `expect(x).resolves;`, or a property named like a vitest matcher without parentheses (`expect(x).toBeTruthy;`, a classic typo). A chai-language property chain (`.to`, `.be`, `.been`, `.is`, `.that`, `.which`, `.and`, `.has`, `.have`, `.with`, `.at`, `.of`, `.same`, `.but`, `.does`, `.still`, `.also` anywhere in the chain) is a valid assertion, not `no-matcher`.

3.4 **swallowed-assert / broad-raises / not-throw-only / mock-only-asserts**: as in the table. Mock matcher set: `toHaveBeenCalled`, `toHaveBeenCalledTimes`, `toHaveBeenCalledWith`, `toHaveBeenLastCalledWith`, `toHaveBeenNthCalledWith`, `toHaveReturned`, `toHaveReturnedTimes`, `toHaveReturnedWith`, `toHaveLastReturnedWith`, `toHaveNthReturnedWith`, and the legacy `toBeCalled*`/`lastCalledWith`/`nthCalledWith` aliases, with or without `.not`. A single value assertion anywhere clears `mock-only-asserts`.

3.5 **conditional-only**: an assertion is "conditional" inside `if`/`else`, `switch` cases, `while`/`do`, `for`/`for-in`/`for-of` whose iterable is not a non-empty array literal, a `catch` clause, an array-iteration callback (`forEach/map/some/every/filter/reduce/flatMap`) on a non-literal receiver, anything under an **empty literal** (`for (x of [])`, `[].forEach(cb)`), and a function body whose binding is **never invoked** in the test (declared with `function f` or `const f = () =>`, and the name appears nowhere else as a callee, argument, return value or spread). Callbacks passed to unknown calls (`run4(cb)`, `.then(cb)`, event handlers) are assumed invoked (zero-false-positive bias). Ternary and `&&`/`||` are NOT treated as conditional. Smell only when every counted assertion is conditional; `expect.assertions(n)`/`expect.hasAssertions()` is itself a top-level assertion, which is exactly the Vitest guard idiom.

3.6 **Discovery and structure** (all grammars): `describe`/`suite` and `it`/`test` with modifiers `.skip .only .todo .concurrent .sequential .fails .skipIf(c) .runIf(c)`; `.each(table)(title, fn)`, `.each` tagged template, `.for(table)(title, fn)`; title is a string literal or a template literal without substitutions; callback is the last function argument (so `(title, fn, 1000)` and `(title, {timeout}, fn)` both work); the suite path is the chain of enclosing `describe` titles. Key = `(suite path, title template, occurrence)`.
- **Runtime match** (test id = `path::suite > ... > title`, `#n` suffix for the n-th repeat of an id, per `coverage_js_import.py`): strip `#n`, then (a) exact title, (b) template -> anchored regex (`%s %d %i %f %j %o %O %#` and `%%`, `$name`, `$a.b`, `$#`), the template with the most literal characters wins, (c) a tie is **ambiguous: return no entry, never guess**. `describe.each` suite titles use the same rule per path segment. **Placeholder typing (ratified 5.2 review):** `%d %i %f %#` match a number only; `%s` matches a number only when the `.each`/`.for` table is a flat array of number literals (what `%s` prints for a number is always numeric text, so this is exact, not a heuristic), otherwise any text; `%j %o %O %c` and `$name`/`$a.b`/`$#` match any text. This is what makes `titles > nonexistent` / `titles > not written yet` resolve to no entry while `it.each([3])('%s')` still matches `titles > 3`. A wider table inference (const-bound tables, negative numbers, nested rows) is out of scope; it only ever widens to "any text", which resolves to no entry or ambiguous, never to a wrong attribution. `manifest.json` `lookups` pins 22 runtime ids.
- Hooks: `beforeEach/afterEach/beforeAll/afterAll` at file level apply to every test in the file; inside a `describe` they apply to that describe and nested ones, never to siblings.

3.7 **Helpers and hooks (AC3, analogue of Python's `_collect_assert_helpers` + shared fixtures)**:
- *Local helper* = a function declaration or `const f = (...) =>`/`function` expression at module or enclosing-`describe` scope, not itself a test/hook, whose body directly contains an assertion. Each call to it adds 1 (like Python). A helper with no assertion never rescues a test.
- *Hook attribution*: assertions in a hook (directly or via a helper call) are added to `asserts` of every test the hook applies to, so a test that only relies on its `beforeEach` is neither `no-asserts` nor shown as `0 assertions`.
- `shared_helpers` (4th tuple element, feeds the existing `_resolve_shared_fixture_attribution` provenance for `cov == 0` tests) = the **once-per-scope hooks only**: `beforeAll` / `afterAll`, named `<hook>@<describe path joined with " > ">` (file level: `<hook>@(file)`; a second hook of the same kind in the same scope gets `#2`). `beforeEach`/`afterEach` run per test, so they are the test's own setup and are not shared.

## 4. Fixture corpus (exact list for Task 5.2; all already created)

Layout: `js/` canonical, `ts/` and `tsx/` typed variants of the **same titles and same expected results**, `extras/` one-offs. Every `js/` file is also copied to `.ts` and `.tsx` at test time (`tests/js_smell_corpus.sweep_copy`), the **grammar sweep**, so each smell is analyzed five ways (js, js-as-ts, js-as-tsx, ts typed, tsx typed).

| Base name (`<name>.test.{js,ts,tsx}` in `js/`, `ts/`, `tsx/`) | Kind | Rows | Pins down |
|---|---|---|---|
| `good_assertions` | good | 19 | every counted assertion shape: plain/negated/resolves/rejects/soft/`toThrow`/bare `toThrow`/node assert/chai method + property chain/`expectTypeOf`/non-empty literal loops/mock + value/different refs/rethrowing try/expression-bodied arrow; ts: `expect<number>(x)`, `as`, `satisfies`, `!`; tsx: JSX in a test body |
| `good_helpers_hooks` | good | 9 | local helper (declaration and arrow), unresolved `assert*` helper, `beforeEach`/`afterEach` attribution, nested describe inheritance, `beforeAll` -> `shared_helpers` |
| `good_titles` | good | 27 | `it`/`test`/template-literal titles, duplicate title (`#2`, first has 1 assert, second 2), `it.each` array/object/tagged-template, `test.each`, `it.for`, `%d%%`, `.skip/.concurrent/.skipIf/.runIf/.fails`, timeout 3rd arg, options 2nd arg, `describe.each`, nested/skip/`suite`; `it.todo` -> absent; ts: `it.each<[number, number, number]>` |
| `no_asserts` | smell | 9 | empty body, helper without assertion, comment/string text, hook scoping vs sibling describe |
| `tautology` | smell | 13 | 8 trivial forms + next to a real assertion; 4 controls (calls on both sides are NOT flagged) |
| `no_matcher` | smell | 7 | bare expect, matcher without call, negation only, dangling next to a real one, awaited resolves; chai property control |
| `not_throw_only` | smell | 5 | `.not.toThrow`, `.not.toThrowError`, `resolves.not.toThrow`; plus-value and positive controls |
| `swallowed_assert` | smell | 8 | empty/logging/binding-less catch, awaited try, swallowed tautology (two codes); rethrow/finally/catch+unconditional controls |
| `conditional_only` | smell | 15 | if, loop over variable, forEach over variable, empty-literal loop and forEach, catch-only, switch-only, never-invoked arrow and declaration; `expect.assertions`/`hasAssertions` guards, non-empty literal, invoked, passed-on, mixed controls |
| `mock_only` | smell | 7 | each mock matcher alone, two mock matchers; mock + value and `mock.calls` controls |
| `broad_raises` | smell | 8 | `toThrow(Error)`, `toThrowError(Error)`, `rejects.toThrow(Error)`; message/class/pattern/instance/bare controls |

Extras (`extras/`): `empty.test.js` (no tests -> no entries), `broken_syntax.test.ts` (parse error -> no entries, no exception; warning is Task 1.0's job), `hostile_detail.test.js` (C11: HTML/script text, U+202E and U+2028 in titles and in the expression text; detail must pass `safe_display`; titles are returned raw as data and escaped only at the sinks).

Totals: 127 rows x 5 grammar runs, 8 smell codes each flagged at least once, 10+ controls, 33 committed fixture files + 3 extras.

## 5. C26 deep nesting (generated, not committed)

`tests/js_smell_corpus.build_deep(kind, depth=10000)` returns one-line sources: `nested_if`, `nested_describe`, `nested_parens`, `member_chain_selfcompare`, `nested_callbacks`, `long_binary`. The corpus test already proves tree-sitter parses all six at 10,000 depth without error (so the walks, not the parser, are the risk). Task 5.2 must: run the analyzer on each (written to `tmp_path/<kind>.test.ts`), complete without `RecursionError` (also temporarily lowering `sys.setrecursionlimit(300)` around the call to make a recursive walk fail fast), and return the `deep.kinds` expectations in `manifest.json` (`member_chain_selfcompare` additionally proves the structural compare is iterative; `nested_describe` expects no entry at all: 10,000 levels is past the analyzer's hard suite-depth cap of 256, SEC-P5-5, and a cap hit means "no entry", never an exception). Source review: no function in `js_test_analyzer.py` may call itself or a peer in a cycle.

## 6. Tests Task 5.2 must write (`tests/unit/test_js_test_analyzer.py`)

1. For each `iter_cases()` row set: analyzer output equals the manifest for `(asserts, smells, shared)` (set equality of keys, order of smells exact).
2. Grammar sweep: for every base name, same expectations for `js`, `sweep_copy(.ts)`, `sweep_copy(.tsx)`, committed `ts/`, committed `tsx/`; node-type parity: every node type the analyzer queries exists in all three grammars (ADR-29-9).
3. `lookups.resolve` table (runtime id -> row id, `None`, `"ambiguous"` -> no entry).
4. Extras and deep cases (section 5); hostile detail rule; `get_tree_sitter_parser(path)` routes by extension only (a `.ts` file with TSX content parses with errors, the analyzer returns no entries).
5. `JavaScriptAdapter.test_ast_info` returns real tuples and the `assertion analysis: not available for JS` text is shown only when there is no entry; the report renders the two new codes (`tests/unit/test_coverage_report_html.py`, `tests/js/report.test.js` if `SMELL_META` changes); Task 4.3 template lint re-run with hostile detail.

## 7. Notes for Task 5.3 (zero-false-positive check on this repo)

- The repo has about 188 `it(` call sites in `tests/js/*.test.js` (grep), not 109; the story's figure is stale, so `test_js_smells_repo.py` must use the live count and list every hit in `TRIAGE.md`.
- Predicted true hits to triage (verified by reading, not by running): `coverage-view.test.js` "fetches both endpoints and renders both views" and `dom.test.js` runQuery POST test (mock-only), `coverage-view.test.js` "efficiency table does not throw on non-numeric numeric fields" (`not-throw-only`). Each is a real weak assertion; fix (add a value assertion) or accept with a reason in `TRIAGE.md`.
- Everything else in the suite is expected clean; any other hit is a candidate analyzer false positive and fails 5.3 until fixed or triaged.

## 8. Decisions (Morpheus, 2026-12-17: all five ratified as recommended by Trin)

1. **`mock-only-asserts` included.** Parity with Python and already in `SMELL_META` (AC4 "same presentation"); ADR-29-3's shorter list was a non-binding sketch. Cost: about 2 triage entries in 5.3.
2. **Two new codes `no-matcher` and `not-throw-only`** (not folded into `no-asserts`). AC2 names both; the detail text is more actionable. Task 5.2 adds both to `SMELL_META` in `via/data/report/report.js`: `'no-matcher': { label: 'NO MATCHER', cls: 'b-low', rank: 3 }`, `'not-throw-only': { label: 'NOT-THROW ONLY', cls: 'b-low', rank: 5 }` (ranks tie with `no-asserts` / `mock-only-asserts`, which they never combine with or rank equally with; ties are fine, `smellRank` takes the minimum). The allow-list stays closed (C11).
3. **`broad-raises` narrowed to `toThrow(Error)` / `toThrowError(Error)`**. Bare `toThrow()` stays clean: it is idiomatic and Python has no equal. The narrow definition keeps AC5 zero-false-positive.
4. **`shared_helpers` = `beforeAll` / `afterAll` only**; `beforeEach`/`afterEach` are per-test setup (not shared). Hook assertions are added to `asserts` of every test in scope.
5. **`conditional-only` over non-literal loops/callbacks counts** (Python parity, `_inspect_test_ast` flags every `for`/`if`/`except`). A guard (`expect.assertions(n)` / `hasAssertions()`) or any top-level assertion clears it, and a loop over a non-empty array literal is not conditional. Fallback if 5.3 shows noise: narrow section 3.5 to empty-literal and never-invoked only (a one-clause change); do not add heuristics (const-bound table lookups) in 5.2.

Consistency checks: ADR-29-3 (report-time, tree-sitter only, no regex, `get_tree_sitter_parser`): met. ADR-29-9 (extension-only routing, three grammars, node-type parity): met by the corpus design (js/ts/tsx plus the sweep). C11 and C26: carried into the 5.2 acceptance list. STORY-VIA-290 AC1-5: AC2's list is a floor, not a ceiling ("parity where meaningful"); wording gaps are noted for Cypher (no code change needed).
6. **`%s` numeric-table rule confirmed (Morpheus, 5.2 review).** Neo's implementation (`numeric_title`, `via/parsers/js_test_ids.py`) is required by the oracle `lookups` (the README regex wording alone would let `it.each([3])('%s')` swallow `nonexistent`) and is the exact inverse of how the runner prints a number. Section 3.6 amended.
