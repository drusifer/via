# Sprint 29 Phase 6 UAT (Task 6.3) - Trin

Date: 2026-12-17. HEAD 7ead436 (f9120d4 Cypher docs, 71861cf Tank SDLC, 7ead436 Neo legend). venv active, make targets only via `bobp make`, nothing pushed, `.continue/` untouched. Every command that executes project code ran on scratch copies of `tests/fixtures/coverage_projects/*` under the session scratchpad, never on the repo. Evidence in `agents/trin/sprint29_phase6_evidence/`.

## Verdict: initial run FAIL on D1 (superseded). RE-CHECK at 38b38f4: PASS. `rubric UAT: PASS 6.3` (see Re-check section at the end)

D1 is deterministic and small; after Neo's fix (or a Cypher doc correction, owner's choice) 6.3 can close with a re-check of the single item.

## D1 (blocking 6.3): Python symbol safety net ignores the source scope the docs and the report promise

Docs claim (README "`--source auto` is the default ... omits tests, `.venv`, `node_modules`, hidden and build directories"; docs/specs/test_coverage.md omit list incl. `.venv`/`venv`, `build`, `dist`, `*.egg-info`, `.tox`, hidden dirs; CHANGELOG "so test files and vendored code no longer appear as measured targets"; ADR-29-10 purpose names the symbol safety net). The report header and every KPI card print `Source scope: calc`.

Observed (default auto run on a scratch `mixed` copy; `Auto-detected Python sources: calc`): the Python Coverage safety net card shows `2/12 syms` and the Uncovered symbols table lists PY symbols from `.hidden/`, `.tox/`, `.venv/`, `build/`, `scripts/`, `test/`, `vendor_x/`, `venv/`, `x.egg-info/` (calc itself has 3 functions). The module coverage table is correctly scoped; only the symbol safety net is not. A whole-project run (`--source . --js-source .`) also lists `.hidden/` and `vendor_x/` symbols, so the documented omit list is not applied to symbols either. JS is correct (`web/lib` is only listed because auto-detection picked it as a JS root).

Cause: `via/commands/coverage_report.py` `_compute_symbol_safety_net`, python branch, filters only the `tests/` prefix, `conftest.py` and the `<test>/<coverage>/<external>` pseudo files; the JS branch has `_is_javascript_test_path` (non-source and hidden dirs) and the roots, the Python branch has no equivalent. Repro: `agents/trin/sprint29_phase6_evidence/D1_repro.txt`.

Routing:
- @Neo `*swe fix` (preferred): scope the Python safety net (denominator, covered count, uncovered list) to the resolved Python roots and apply `NON_SOURCE_DIRS`/hidden/`*.egg-info` omits; for whole-project, apply the omits. Deterministic unit test (pyramid, no e2e): build a small index with symbols in `calc/` (one covered, one not) and in `vendor_x/`, `.venv/`, `build/`, `.hidden/`, `scripts/`; call `_compute_symbol_safety_net(store, 'python')` with scope `calc` and assert 2 symbols counted and none from the other dirs; second case whole-project asserts only the standard omits drop.
- Fallback (@Cypher `*pm update`, if the owner prefers not to change code): narrow the docs to "measured modules and coverage links", and state that the symbol safety net lists all indexed Python symbols outside `tests/`; the `Source scope:` label on that card would still mislead, so the code fix is better.

## Suites
| Check | Result |
|---|---|
| `bobp make test` | 2759 passed, 2 skipped, 176.5 s, exit 0 (was 2756 at Phase 5; +3 are Neo's legend tests) |
| `bobp make test-e2e` | 35 passed, 29.6 s, exit 0 |
| `bobp make security-scan-js` | exit 0, 18 files, 59 warnings, 0 errors |

`security-scan-js` 59 vs Switch's 56 is fully explained, no code regression: the extra file is my own committed Phase 5 UAT script `agents/trin/sprint29_phase5_screenshots/shot.mjs` (commit c9fe6a4, added after Switch's baseline): 3 `detect-non-literal-fs-filename` warnings on its `writeFileSync` calls. Linting with that directory ignored gives 17 files / 56 warnings, exactly the baseline. Neo's "no JS changed" is correct. Suggest @Tank add `agents/**` to the ESLint ignores (or delete that script); this sprint's new scripts are kept as `.txt` to avoid repeating it. Not a gate.

## Claims checked (each run as written on scratch copies unless noted)

| Claim | How checked | Result |
|---|---|---|
| `via coverage run --help` trust-model epilog | read live help: epilog states executes pytest/Vitest code (conftest, plugins, vitest.config, setupFiles, tests), your environment, no sandbox; `.via/`, `.coverage*`, Vitest output untrusted; index/query/serve/import-contexts/report never execute project code. Matches README, spec, CHANGELOG and docs/SDLC.md wording | PASS |
| `--source auto` is the default; `--source` Python only, `--js-source` JS only; `.` = whole project | help text, plus runs: default prints `Auto-detected Python sources: calc` and `Auto-detected JS sources: web/src (from index)`; `--source . --js-source .` prints `Python sources (--source): .` / `JS sources (--js-source): .`, report scope `whole project (--source .)` | PASS (nit N1) |
| Flags table and validation | `--source /etc`, `../x`, `nonexist`, symlink to `/etc`, `--source auto --source calc`, `--js-source /etc` all exit 2 with clear errors ("absolute source roots are not allowed", "resolves outside the project", "cannot be combined") | PASS |
| Fallback Note and omit list | `nothing_found` fixture prints exactly `Note: no Python sources auto-detected; measuring the whole project (use --source/--js-source to choose)`; JS twin string exists in `source_roots.py:222`; `STANDARD_OMIT_PATTERNS` and `NON_SOURCE_DIRS` match the documented list for coverage measurement | PASS for measurement; D1 for symbols |
| JS precedence order | `--js-source` > Vitest `coverage.include` > tsconfig > index > whole project matches ADR-29-10 and the resolver tags; only the `from index` tag exercised by me, others covered by the Phase 2 suites | PASS (not re-run) |
| No coverage provider package needed (README, pyproject) | scratch `node_modules` built without `@vitest/coverage-v8`; `via coverage run` captured JS per-test coverage and wrote the report | PASS |
| Node/Vitest missing: prints cause and fix, continues with Python; never installs | PATH without node: `JavaScript skipped: node was not found on PATH. Fix: install Node.js (https://nodejs.org), then run: npm install. Continuing Python-only.`; no `node_modules`: `vitest is not installed (node_modules/.bin/vitest not found). Fix: npm install. Continuing Python-only.`; forced `--js-only` without node errors `JavaScript cannot run: node was not found...` (matches the SDLC.md reason for skipping `test-coverage-js`) | PASS |
| README commands | `via coverage run`, `-- -v tests/` (pytest verbose output seen), `--no-js` (banner `JavaScript: not run (disabled by --no-js)`), `--no-python`, `--source . --js-source .`, spec's `--js-arg tests/math.test.ts --js-timeout 300` (only that file ran, exit 0) | PASS (N2) |
| `Parse warnings` format and cap | scratch `bad.ts`: `Parse warnings: 1 file(s)` then `  web/src/bad.ts: syntax error near line 1`; exit code 0; report header `Parse warnings: 1 file(s) (run via index . to list them)`; `file too large to parse` message exists in `core/parse_warnings.py` | PASS (N3) |
| `.tsx` claim | scratch `App.tsx` with JSX: function and class indexed, no warning; `.ts` with `<string>x` angle-bracket assertion parses clean; `.tsx` fixtures index in the coverage runs | PASS |
| JS smell names vs report labels | scratch Vitest file: `TAUTOLOGY` (`expect(x).toBe(x)` and `expect(true).toBe(true)`), `SWALLOWED` (catch that never rethrows), `BROAD RAISES` (`toThrow(Error)`), `NO ASSERTS`, `LOOP/IF ONLY`, `MOCK ASSERTS` (`toHaveBeenCalledTimes`), `NO MATCHER`, `NOT-THROW ONLY` (both `.not.toThrow()` and `.not.toThrowError()`); all labels equal `SMELL_META` and the CHANGELOG/spec/README names; clean tests (incl. hook-credited) show OK | PASS |
| CHANGELOG wording | stale "assertion analysis: not available for JS" line removed from Changed (the string remains only as the conditional per-row/KPI note when analysis is unavailable, verified Phase 5); Added/Changed/Fixed/Security text matches behaviour above; `source scope changed (was ..., now ...)` string exists in `coverage_history.py` | PASS |
| `109` -> `~188` | task.md 5.3 and `agents/cypher/SPRINT29_USER_STORIES.md` AC5 updated, no stray `109`; my count of `it`/`test` sites in `via/web/static/tests` + `tests/js` is 192 ("~188" holds; vitest reports 206 including `it.each` expansions, per Neo) | PASS |
| docs/SDLC.md `test-coverage` row vs Makefile | row recipe equals Makefile line 66 (`python -m via coverage run --source via -o coverage/via-test-quality-report.html -- -v tests/`); the row omits the `install-dev` prerequisite and `. ${VENV_ACTIVATE}` (written "in .venv"), fine; trust-model note matches; `test-coverage-js` skipped with a correct reason; Makefile `help` auto-generated, no stale text; Makefile comment block above the target does not describe the old pipeline | PASS (run by recipe text only; not executed via make, per the `bobp make` rule and because it runs project code) |
| Task 6.1 verification greps | `runs vitest automatically` hits README/USER_GUIDE/spec; `--js-source` hits README/USER_GUIDE; `executes the project` hits README/spec/SDLC | PASS |
| Legend in a real report | scratch `mixed` report in headless Chromium: console errors 0, network requests 0; Agent Instructions card contains `NO MATCHER` and `NOT-THROW ONLY` with the new wording in step 1 item 5 and step 2 item 2, and the badge names `SWALLOWED` / `LOOP/IF ONLY` now match the rows; the "Copy Instructions" button copies the new text (clipboard check); `legend_playbook.png` / `.txt` | PASS (N4) |

## Non-blocking observations (no gate impact)
- N1: for JS whole-project the KPI card says `Source scope: whole project (--source .)`, not `--js-source .`. Cosmetic.
- N2: docs examples such as `Auto-detected JS sources: src (from tsconfig include)` and `--js-arg tests/js/utils.test.js` are illustrative of other projects; my runs printed `(from index)`. Fine.
- N3: the spec says Parse warnings print "at most 20 lines"; the code prints at most 20 files plus a `  +<M> more` line. Wording only.
- N4: Agent Instructions step 3.2 still describes the pipeline as index, pytest, import-contexts, report and does not mention the Vitest step. Accurate for Python, incomplete for JS; optional copy tweak for @Cypher.
- N5: `--no-js` after an earlier JS run still showed the 27-test total (earlier JS tests persist in the `.via` index and the report banners the language as not run). Not a docs claim; noting for Smith's end-of-sprint view.

## Handoff
FAIL 6.3 on D1 to @Neo `*swe fix` (code + unit test, spec above) or @Cypher doc narrowing at the owner's call; task.md 6.3 stays unticked. After the fix, Trin re-checks D1 (one scratch run plus the new unit test), then ticks 6.3 and hands to @Mouse.

## Re-check of D1 at 38b38f4 (Neo fix): PASS
Evidence: `agents/trin/sprint29_phase6_evidence/D1_recheck.txt`. Scratch copy of `mixed` with the same extra dirs (plus `dist/`), never the repo.

| Run | Result |
|---|---|
| Auto (`via coverage run`, `Auto-detected Python sources: calc`) | `Source scope: calc`; safety net 2/3 symbols covered (calc has add, divide, never_called); only `calc/ops.py` symbols; uncovered list = `never_called`. Before: 2/12 plus 9 foreign rows. Note: the handoff said "2 symbols, 1 covered"; the correct figure is 3 symbols, 2 covered. |
| Whole project (`--source . --js-source .`) | 5 symbols, 2 covered. `.hidden`, `.venv`, `venv`, `build`, `dist`, `x.egg-info`, `.tox`, `test` dropped. `scripts/` and `vendor_x/` remain. |
| `bobp make test FILE=tests/unit/test_coverage_python_scope.py` | 18 passed |
| `bobp make test` | 2777 passed, 2 skipped, exit 0 |

Docs vs behaviour: README, CHANGELOG and spec promise the standard omit list (tests, `.venv`/`venv`, `node_modules`, `.git`, `.via`, `build`, `dist`, `*.egg-info`, `.tox`, hidden dirs) for both auto and `--source .`, and "vendored code no longer appears" only in the auto-detection sentence. Whole-project behaviour matches that exact list; `scripts/` and `vendor_x/` are not in it, so no mismatch. Optional wording nit for @Cypher: the CHANGELOG phrase "so test files and vendored code no longer appear" could say "vendored code in omitted directories" to avoid implying arbitrary vendor directories are dropped in whole-project mode. Not a gate.

Final verdict: `rubric UAT: PASS 6.3`. task.md 6.3 ticked; handed to @Mouse.
