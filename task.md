# Sprint 29 Task Board: Unified Python + JavaScript Test-Quality Analysis

*   **Goal**: One `via coverage run` report analysing Python (pytest) and JavaScript (Vitest) with per-test attribution, AST-based JS test analysis, per-language KPIs and a global language filter.
*   **Tier**: Tier 2 (Feature)
*   **Branch**: `main` (per `docs/SDLC.md` Section 6; commits only on explicit user authorization)
*   **Stories**: `agents/cypher/SPRINT29_USER_STORIES.md` (STORY-VIA-286..294; 293 `.tsx` defect and 294 source auto-detect added 2026-12-15)
*   **Architecture & Plan**: `agents/morpheus/SPRINT29_PLAN.md` (ADR-29-1..10, Gate 2 resolutions R1-R10 in its section 3b; delta since Gate 2 in its section 3c)
*   **Security design**: `agents/switch/SPRINT29_SECURITY_REVIEW.md` (conditions C1-C15, T-NOEXEC) — referenced below as `C<n>` / `F<n>`
*   **Gates Passed**: Sprint 29 story, architecture, per-phase and closeout gates completed; evidence remains with the checked tasks below and in `agents/chat_archive/CHAT_SPRINT_29.md`.
*   **Status**: Sprint 29 CLOSED (2026-12-17); scoped JS report-accuracy follow-up IN PROGRESS. The active follow-up checklist below tracks the existing work informally called Sprint 30; it does not reopen the completed Sprint 29 phases or authorize a release.
*   **Authoritative numbers**: Task 2.4 overhead budget (ADR-29-1 amendment A1): `<= max(10%, 0.5 s)` OR `<= 8 ms x tests + 0.2 s`, and always `<= +1.0 s` absolute on this repo's 129 tests (measured +0.85 s / 6.6 ms per test; earlier "+30% / +2 s" text is stale and ignored).
*   **Scope**: All phases (0-6) are in scope; Phase 5 (STORY-VIA-290) will be built (user decision 2026-12-15, no cut line).
*   **Standing Switch input**: `make security-scan-js` (eslint-plugin-security SAST, added by Tank) is run and attached for every Switch gate (0.3, 1.4a, 2.5, 3.4, 4.6, 5.4) and Task C.1; it must be green (or each warning triaged in CHAT) before a gate may pass.

---

## Stage 0: SDLC Gate (Blocker)

- [x] **Task 0.1:** Verify `docs/SDLC.md` exists and is current; record the sprint start date in `agents/CHAT.md`. (*Level: L1 | Owner: Mouse | Trace: N/A — sprint gate | Verification: `test -f docs/SDLC.md` (verified 2026-12-15); start date 2026-12-15 recorded in CHAT*)

---

## Sprint Execution Phases

*Sequencing: Phase 0 is parallel and non-gating. Phases 1 -> 2 -> 3 -> 4 are strictly sequential (each consumes the previous phase's artifacts). Phase 5 starts after Task 4.7 (Phase 4 UAT). Task 6.2 is stretch. Within a phase: tests/fixtures first (Trin), then implementation (Neo), then Switch/Morpheus/Smith reviews, then Trin UAT closes the phase.*

### Phase 0: Land pending pipeline work (does NOT gate Phases 1-4; may run in parallel)
*Phase goal: Review, security-check and (on explicit user authorization) commit the pending `via coverage run` diff (`STORY-VIA-286`).*

- [x] **Task 0.2:** Review pending diff (Makefile, conftest.py, pyproject.toml, coverage.py, coverage_report.py, pytest_plugin.py, test_coverage_run_pipeline.py); decide `.agents/.claude/.codex/.gemini` (gitignore vs commit) and `coverage/via-test-quality-report.html` (recommend: untrack + gitignore, regenerate on demand). (*Level: L2 | Owner: Morpheus | Trace: STORY-VIA-286 AC1-3 | Verification: `rubric LOOP_IMPL:` verdict in `agents/CHAT.md`*)
- [x] **Task 0.2a:** Implement (not decide) the user's FINAL decisions of ADR-29-10 on the already-built Python `--source auto` (`discover_source_packages`, `AUTO_SOURCE`, 2 tests; currently `--source` defaults to `[]` => whole project `.`, which this task changes): (1) **default becomes `auto`** (`--source` default `None`; omitted == `auto`; explicit `--source` overrides); (2) **whole-project fallback** (auto finds nothing, or explicit `--source .`) writes `.via/coveragerc` whose `[run] omit` = the user's resolved `run.omit` + standard excludes `tests/*`, `.venv/*`, `venv/*`, `node_modules/*`, `.git/*`, `.via/*`, `build/*`, `dist/*`, `*.egg-info/*`, `.tox/*`, only allow-listed `[run]` keys (C16) copied from the user's resolved config (so `patch=subprocess`, `parallel`, `sigterm`, `relative_files` are preserved) and is passed with `--cov-config`; (3) report module-coverage reader excludes the same paths in every mode (STORY-VIA-294 AC6); (4) discovered roots pass the C9 validator; (5) print `Auto-detected Python sources: <pkgs>` or the fallback Note (wording per ADR-29-10); (6) `--help` states the new default; (7) CHANGELOG entry (see Task C.4). **Acceptance carries (Switch delta, gate Task 0.3)**: **C16** rc generated from an allow-list of `[run]` keys only (`branch, parallel, patch, sigterm, relative_files, concurrency, omit, disable_warnings, timid, cover_pylib`); `source, source_pkgs, include, data_file, dynamic_context, command_line, context` dropped with a Note; `data_file` forced to `.coverage`; `plugins` copied only if the user's own config already lists them; written with `RawConfigParser`, NUL rejected, `%`/multi-line values safe. **C17** rc written with the C6 helper (refuse symlinked `.via`, unlink then `O_CREAT|O_EXCL|O_NOFOLLOW`, 0600, regular-file check, regenerated every run, never reused); user's config read only from `root/{.coveragerc,setup.cfg,tox.ini,pyproject.toml}`; `COVERAGE_RCFILE` honoured only if it resolves inside root. **C18** omit patterns: reject `\n`, `\r`, NUL, >512 chars, >256 entries; a match-all pattern (`*`, `**`, `*/*`) is ignored with a Note; standard excludes are fixed literals. **C19** `validate_source_root()` on every Python root before argv (reject `, : =`, whitespace, control chars, leading `-`; literal `.` allowed only as the whole-project form); `--source auto` mixed with other values is an error (exit 2). **C20** `discover_source_packages` queries `path LIKE '%/__init__.py' OR path = '__init__.py'` with `LIMIT 200000`, streams rows, opens the index read-only (`mode=ro`), realpath/commonpath-validates every candidate (symlink-out dropped), caps roots at 64 with the dropped count in the Note. **C24** all printed roots/Notes go through `safe_display()`. **[Review fixes landed: S1-S4, S6, S7, R1-R5; pipeline now in `via/commands/coverage_run.py`]** **Shared security helpers are BUILT HERE and reused later (N2, N4)**: `via/core/safe_write.py` (the C6 write helper: refuse symlinked `.via`, unlink then `O_CREAT|O_EXCL|O_NOFOLLOW`, 0600, regular-file check) and `via/core/safe_display.py` (C24 spec: Cc/Cf/Zl/Zp/DEL escaped, newlines collapsed, 200-char truncation, 8 KiB total bound). Tasks 1.0, 2.2 and 2.2a import them; none re-implements them. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-294 AC1-4, AC6-7, STORY-VIA-286 AC4, ADR-29-10, C9 | Verification: `bobp make test FILE=tests/unit/test_coverage_run_pipeline.py` green incl. new cases (omitted flag == auto; explicit `--source x` overrides; src-layout; nothing-found fallback prints Note and rc omits tests/.venv while preserving user `patch`; hostile root rejected); `via coverage run` on this repo prints `Auto-detected Python sources: via`; `via coverage run --help` shows default `auto`; hostile `index.db` rows (`../x/__init__.py`, absolute, backslash, symlink-out, 1M rows time-bounded); user rc with `source`, `data_file=/tmp/x`, `plugins`, multi-line and `%` values (output rc asserted; `.coverage` lands in root); pre-planted `.via/coveragerc` symlink and symlinked `.via` refused; omit with newline / 600-char / `*` handled; `--source auto --source x` rejected; directory named with ESC/CR/bidi printed escaped; asserts the fallback Note verbatim: `Note: no Python sources auto-detected; measuring the whole project (use --source/--js-source to choose)`; `COVERAGE_RCFILE` pointing outside the project root is rejected (ignored with an escaped Note; test sets it to a tmp file outside root); rc file mode is 0600 and a pre-existing regular file is replaced via unlink+`O_EXCL`; NUL in an rc value rejected; 257-entry omit list rejected; dropped keys (`source`, `data_file`, ...) each produce a Note (asserted); if the index query hits `LIMIT 200000` the Note says discovery was truncated; one parametrized `validate_source_root()` case per rejected character class (`,` `:` `=` space control `-`-prefix); `safe_display` unit tests (each category, truncation, 8 KiB bound)*)
- [x] **Task 0.2b:** Fix the 4 real findings (plus triage of 5 warnings) from the new JS SAST target `make security-scan-js`: `innerHTML` built from unescaped values in `via/web/static/app.js` at ~lines 185, 213, 456, 491 (`symbol_type`, `line_number`, `fmt()` output in the efficiency table) — escape via the existing `esc()` or switch to `textContent`/`setAttribute`. Triage the 5 `detect-object-injection` warnings; fix `map[type]` in `via/web/static/utils.js:50` for keys such as `constructor`/`__proto__` (use `Object.hasOwn`/`Map`/null-prototype lookup); every other warning is fixed or recorded as a justified suppression in CHAT. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-289 (C11 groundwork), Switch scan finding | Verification: new vitest tests with hostile values (`<img src=x onerror=...>`, `constructor`, `__proto__`) for each fixed site; a Playwright assertion in `bobp make test-e2e` rendering the efficiency table with hostile `symbol_type`/`line_number`/values asserts `window.__pwn` unset and values shown as literal text; `bobp make test-js` and `bobp make security-scan-js` green*)
- [x] **Task 0.2c:** Include Tank's `security-scan-js` addition in the Phase 0 reviewed/committed diff: `eslint.config.js`, `scripts/security-scan-js.mjs`, `Makefile`, `package.json`/`package-lock.json`, `docs/SDLC.md` (target table) and `.agents/skills/sec/references/scan-setup.md`; review that the lockfile change is minimal and `npm audit` stays clean. (*Level: L1 | Owner: Tank | Trace: Switch scan tooling, C13 | Verification: `git status` shows these files in the Phase 0 diff; `bobp make security-scan-js` and `bobp make security-scan-npm` green; `docs/SDLC.md` lists the target*)
- [x] **Task 0.3:** Security gate for the pending diff, **runs after Task 0.2a lands and before Task 0.4 commits**: subprocess construction in `run_pipeline`, `.via` writes, deletion of `.coverage*`, `discover_source_packages`/`--source` handling, `.via/coveragerc` generation; verifies C16-C20 and C24 against their carrying tests; also reviews Tasks 0.2b/0.2c and takes a green `make security-scan-js` as a standing input. (*Level: L1 | Owner: Switch | Trace: STORY-VIA-286 AC1, STORY-VIA-294, C16-C20, C24 | Verification: green `bobp make security-scan-js` output plus `security gate (phase 0): No blocking findings` in `agents/CHAT.md`*)
- [x] **Task 0.4:** Green baseline and commit after explicit user authorization. (*Level: L1 | Owner: Tank | Trace: STORY-VIA-286 AC1-2 | Verification: `bobp make test` green; `git log -1` shows commit*)
- [x] **Task 0.5:** Trin UAT of Phase 0 (pending pipeline works end to end on this repo, no regressions). (*Level: L1 | Owner: Trin | Trace: STORY-VIA-286 AC1-2 | Verification: `bobp make test` green and `rubric UAT:` verdict in `agents/CHAT.md`*)

### Phase 1: Language-adapter seam + schema v9 (no JS behaviour yet)
*Phase goal: Prove the seam is a pure refactor and make storage language-aware (ADR-29-4, -5).*

- [x] **Task 1.0:** `.tsx` grammar defect fix per ADR-29-9 (user-reported; note: `security-scan-js` covers `.js/.mjs` only today, TSX React rules such as `react/no-danger` are not yet linted; if TSX sources appear in this repo, Tank extends `eslint.config.js` with `eslint-plugin-react` `no-danger` for `.tsx`, see Phase 5; prerequisite for Task 2.0 fixtures, 2.2a and Phase 5). Route by extension: `.tsx` -> `language_tsx()` via a second lazily-initialised, class-cached parser (`_tsx_parser/_tsx_lang`, same ImportError/RuntimeError contract); `.ts/.mts/.cts` stay on `language_typescript()`; `.js/.jsx/.mjs/.cjs` stay on the JS grammar. `_language_for_path` returns `'tsx'`; `ParseResult.language` stays `'typescript'` for `.tsx` (no downstream schema change). Parse-error policy: unchanged non-fatal, but no longer silent; output contract in the acceptance carries below (ADR-29-9). Add public `get_tree_sitter_parser(path)` accessor for Task 5.2. Tests (new `tests/unit/test_javascript_parser_tsx.py`): `.tsx` component (typed props, generics, JSX, fragments) yields symbols and `parse_error is None`; same content parsed as `.ts` still reports error (documents why routing exists); `.ts` with `<T>x` assertion parses clean; `.jsx` clean; `.tsx` with real syntax error sets `parse_error` and still returns symbols; parser caches are per-grammar singletons; mixed `.ts/.tsx/.jsx` in one index run reports `Parse warnings` only for the broken file. **Acceptance carries**: **C24** `safe_display(s, limit=200)` (one shared helper, e.g. `via/core/safe_display.py`: escapes Unicode categories Cc, Cf, Zl, Zp and DEL as `\xNN`/`\uNNNN`, collapses newlines, truncates with an ellipsis; total Parse-warnings output <= 8 KiB) is applied to every path and error in `Parse warnings`; tests with files named `a\x1b[31mb.ts`, `x\ry.ts`, `\u202e.ts`. **C26** parser cache keyed only on the fixed set `{'javascript','typescript','tsx'}` (anything else `ValueError`), routing by extension only (never file content), existing max-size cap kept for `.tsx`. **Output contract (D2, asserted literally)**: zero warnings prints nothing; otherwise `Parse warnings: <N> file(s)` then one `  <path>: <message>` line per file (message is user-readable `syntax error near line <L>` taken from the first ERROR/MISSING node, or `file too large to parse`, never raw tree-sitter output), at most 20 lines, then `  +<M> more` when N > 20; exit code unchanged. Surface (closes the 293 AC6 open point): terminal at the end of `via index`, repeated in `via coverage run` step 1, and the same count in the report header (Task 4.3). **Reuse (N4, C26)**: imports `via/core/safe_display.py` from Task 0.2a (not created here). Extra tests: `_get_parser` with an unknown key raises `ValueError`; the grammar is chosen from the path extension only (a `.ts` file whose content looks like TSX still uses the TS grammar). (*Level: L2 | Owner: Neo | Trace: STORY-VIA-293 AC1-6, STORY-VIA-288 AC3, ADR-29-9 | Verification: `bobp make test FILE=tests/unit/test_javascript_parser_tsx.py` green; `via index` on a fixture `.tsx` prints no warning*)
- [x] **Task 1.1:** Characterization tests: golden payload of `build_test_quality_data` on a deterministic Python fixture + HTML smoke assertions, written BEFORE the refactor. **Mouse gate: 1.1 green before 1.2 starts.** (*Level: L2 | Owner: Trin | Trace: STORY-VIA-289 AC2, ADR-29-4 | Verification: `bobp make test FILE=tests/unit/test_coverage_report_golden.py`*)
- [x] **Task 1.2:** Add `via/commands/test_languages.py` (`TestLanguageAdapter`, `PythonAdapter` wrapping existing functions verbatim; `JavaScriptAdapter` stub raising `NotImplemented` until Phase 3/4); route `build_test_quality_data` and `get_test_efficiency` through it; payload additive keys (`lang`, `kpis_by_lang`, `languages`) default to Python-only values. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-289 AC2-3, ADR-29-4 | Verification: golden test unchanged + `bobp make test`*)
- [x] **Task 1.3:** Migration v9 (`test_runs.language`, index), store methods `clear_test_runs(language)`, `delete_test_symbols(language)`, `count_test_symbols(language)`, `upsert_test_run(..., language='python')`; `import_contexts(..., language='python')` with language-named shrink warning and per-language clear. **Acceptance carries C7 (store half)**: `delete_test_symbols` is parameterised SQL `symbol_type='test' AND language=?`; `language=None` (meaning "all") raises when called from the JS path; test injects non-test symbols and other-language rows and asserts they survive. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-288 AC4, ADR-29-5, C7 | Verification: `bobp make test FILE=tests/unit/test_coverage_import_language.py` (Python-only run does not delete injected JS rows and vice versa; v8->v9 migration test; non-test symbols survive; `language=None` raises on JS path; asserts literal `JavaScript: this import covers 12 tests, 100 were previously tracked`)*)
- [x] **Task 1.4:** Phase review (seam purity, schema). (*Level: L1 | Owner: Morpheus | Trace: ADR-29-4, -5 | Verification: `rubric LOOP_IMPL:` verdict in `agents/CHAT.md`*) *Ticked by Mouse at retro 2026-12-17 (board lag): Morpheus `rubric LOOP_IMPL:` Approve with nits in CHAT (Task 1.4 review).*
- [x] **Task 1.4a:** Security gate for Task 1.0 (`.tsx` routing and `Parse warnings` output): verifies C24 and C26. Runs before Phase 2 starts; green `make security-scan-js` is a standing input. (*Level: L1 | Owner: Switch | Trace: STORY-VIA-293 AC6, C24, C26 | Verification: green `bobp make security-scan-js` and `security gate (phase 1): No blocking findings` in `agents/CHAT.md`*) *Ticked by Mouse at retro 2026-12-17 (board lag): `security gate (phase 1): No blocking findings` (re-gate 2, 34aa81f) in CHAT.*
- [x] **Task 1.5:** Trin UAT of Phase 1 (Python-only behaviour unchanged; full suite green; v8 DB upgrades cleanly). (*Level: L1 | Owner: Trin | Trace: STORY-VIA-289 AC2-3, STORY-VIA-288 AC4 | Verification: `bobp make test` green and `rubric UAT:` verdict in `agents/CHAT.md`*)

### Phase 2: Per-test JS capture + `via coverage run` run matrix (287, 291 core)
*Phase goal: One command captures per-test line sets and status for all Vitest tests (ADR-29-1, -2, -8). Security-heavy phase: Switch conditions C1-C7, C12-C14 verified at Task 2.5.*

- [x] **Task 2.0:** Create the four fixture projects `tests/fixtures/coverage_projects/{py_only,js_only,mixed,node_missing}` first (R6). `js_only`/`mixed` contain at least one passing, one **failing** and one **skipped** Vitest test, a `.ts` module, a `.tsx` component with JSX and an `it.each`. Layout variants (ADR-29-10): `py_src_layout` (`src/pkg/`), `js_src_layout` (`src/` with colocated tests excluded), `monorepo` (`packages/a/src`, `packages/b/src`, each with its own `tests/`), plus `nothing_found` (flat scripts, exercises the fallback Note). `vitest` is provided by a symlink `node_modules -> <repo>/node_modules` created by a pytest fixture (never committed); `node_missing` has `vitest` in `package.json` and no `node_modules` (the R1 case) and is exercised with `node`/`npm` scrubbed from `PATH` only. Matrix tests `skipif` node is absent. Total fixture-suite runtime ceiling: **30 s**. (*Level: L2 | Owner: Trin | Trace: STORY-VIA-287 AC1, STORY-VIA-291 AC1-2, STORY-VIA-293, STORY-VIA-294, Smith #8 | Verification: `bobp make test FILE=tests/unit/test_coverage_fixtures.py` green, `--durations` total < 30 s*)
- [x] **Task 2.1:** Spike-to-product: ship `via/data/js/via_vitest_setup.mjs` and `vitest.via.config.mjs` generator (wrapper merges user config; function-style and object configs), V8->line-set normalisation, source-map fallback, test-id builder with `#n` duplicate rule, per-worker JSON output, JSON-reporter merge for skip/duration. Add to package data in `pyproject.toml`. **Acceptance carries**: **C5** static wrapper with zero variable content; paths passed via env (`VIA_USER_CONFIG`, `VIA_JS_OUT`) or `json.dumps()` + `pathToFileURL`, never raw interpolation; test with a fixture project directory name containing `"`, `'`, `$(...)`, backtick, `${x}`, space and unicode — capture still works and no side-effect file is created. **C9b** setup file records only paths whose realpath is inside root (test: out-of-root `file://` URL, e.g. imported sibling package, is dropped). **C12** worker files written as `<pid>-<random>.json.tmp` then `rename` to `^[0-9]+-[0-9a-f]+\.json$`; test ignores `*.tmp` and non-matching names. **C13** hash-pin unit test of the packaged `.mjs` setup file (hash recorded in test) plus static grep asserting no `child_process`, `net`, `http`, or `fs.write` outside `VIA_JS_OUT`; trace-mapping resolved lazily via `createRequire` from project root, only when a script carries `sourceMapURL`; never auto-installed. **C14 (data side)** test with a user config that overrides `setupFiles`. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-287 AC1-4, C5, C9b, C12, C13, C14 | Verification: `bobp make test FILE=tests/unit/test_js_capture.py` (requires node; `skipif` otherwise) against the `js_only` fixture (Task 2.0): failing test recorded `fail`, skipped test `skip`, `.ts` file lines correct, `it.each` ids stable; plus hostile-dirname, out-of-root-URL, hash-pin and static-grep tests*)
- [x] **Task 2.2:** `via/commands/js_runner.py`: detection (`Detected: ...` line), tool/version resolution, argv-list subprocess of `node_modules/.bin/vitest`, timeout, degradation messages, stale-artifact cleanup. **Acceptance carries**: **C1** resolve `node_modules/.bin/vitest` via `os.path.realpath` inside `<root>/node_modules` only; never `npx`, `npm install`, `npm exec`, `corepack` or any network command (the Fix line only *prints* `npm install`); test patches `subprocess.run`, asserts argv[0] is `node` (+ resolved bin) or the `.bin` path, and the module contains no `npx`/`npm` spawn; `node_missing` proves nothing is spawned. **C3** argv exactly `[node_bin, vitest_bin, "run", "--config", wrapper, ...]` (`run` mandatory, no watch mode); default timeout 600 s, overridable via env `VIA_JS_TIMEOUT` (optional `--js-timeout`); on timeout kill the process group, print notice, treat as run error, continue Python; child stdout/stderr inherit the terminal (no in-memory capture); test with a fake sleeping vitest asserts kill within timeout and clean degradation. **C4** env passed equals `os.environ` plus `VIA_JS_OUT` only; no `NODE_OPTIONS` modification; env never copied into artifacts/logs. **C6** `lstat` `.via` and `.via/js` before each run, refuse (error) if symlink, not owned by current user, or outside root after `realpath`; delete only regular files/dirs inside verified-real `.via/js` (never `rmtree` following links); write setup/wrapper via `open(..., 'xb')` after unlink (`O_EXCL|O_NOFOLLOW`), dir mode 0700 / files 0600; setup file copied from package data every run; tests with `.via/js` as symlink to a tmp dir and `vitest.via.config.mjs` as symlink to a victim file — refusal, victim untouched. **C7 (spawn/cleanup half)** `.coverage*` deletion limited to `^\.coverage(\..+)?$` regular files/links directly in root via `os.remove`, never `rmtree`; test: `.coverage-dir/` untouched. **C12** fresh run starts from emptied `.via/js/cov`; via-side temp files use `tempfile.mkstemp`/`TemporaryDirectory`. **C14** after the run, if no worker artifact appeared but tests ran per `results.json`, report "capture produced no data", not "0 coverage". **Reuse (N2, N7)**: imports the C6 write helper from Task 0.2a (not built here). **C4 env allow-list**: the only variables via adds to the child environment are `VIA_JS_OUT`, `VIA_JS_ROOTS` and `VIA_USER_CONFIG` (values validated, no secrets); test asserts the child env diff equals exactly this set. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-287 AC5, STORY-VIA-291 AC1-2, C1, C3, C4, C6, C7, C12, C14 | Verification: `bobp make test FILE=tests/unit/test_js_runner.py` (node_missing via PATH scrub; vitest_missing; jest-only; forced --js-only exits non-zero; **R1 case**: `vitest` in `package.json`, no `node_modules` => `Detected: ... JavaScript (vitest) - not runnable: ...` plus Fix line containing `npm install`, Python continues; plus the C1/C3/C4/C6/C7/C14 tests above)*)
- [x] **Task 2.2a:** Source-root resolution for both languages per ADR-29-10: `via/commands/source_roots.py` (shared exclusion list, C9 root validator, `discover_python_roots` moved/reused from Task 0.2a, `discover_js_roots`); JS roots from the index `files` table (language js/ts, `.tsx` now parsed correctly by Task 1.0) minus tests, configs, `node_modules`, `dist`, `build`, `coverage`, hidden dirs, `*.d.ts`, `*.min.js`; precedence `--js-source` > vitest `coverage.include` (read by the wrapper from the merged user config, written to `.via/js/roots.json`; unsupported glob forms fall through with a Note) > tsconfig `include` > index-derived > whole project with Note; setup file prunes by `VIA_JS_ROOTS` and the importer re-applies the same roots authoritatively; print lines per ADR-29-10 and STORY-VIA-294 AC3; whole-project fallback per language reuses Task 0.2a's omit mechanism for JS (tests/node_modules excluded). **Acceptance carries (Switch delta, gate Task 2.5)**: **C19-C20** as in Task 0.2a, shared `validate_source_root()`. **C21** realpath + `commonpath` against `realpath(root)`; explicit bad roots exit 2 with the value passed through `safe_display`; discovered bad roots dropped and counted; importer re-validates `roots.json` (C8 loader: <= 1 MiB, depth 3, <= 64 strings of <= 1024 chars) and `VIA_JS_ROOTS`. **C22** `coverage.include` accepts only literal path, `dir/**`, `**/*.ext`, `dir/**/*.ext` matching `^[A-Za-z0-9_@.\-/*]+$` (<= 256 chars, <= 64 patterns), converted by segment splitting + `fnmatch.fnmatchcase`/`endswith`, never a regex built from the pattern; every prefix goes through `validate_source_root()`; anything else falls through with an escaped Note; patterns naming `node_modules`, tests or `..` dropped. **C23** tsconfig parsed by a string-aware tokenizer (strings, `//`, `/* */`, trailing commas) then `json.loads`; <= 256 KiB, depth 32; `extends` followed only if relative, realpath inside root, depth <= 5, cycle-checked (package-name/absolute ignored with Note); `include` <= 64 strings resolved relative to the defining file; `exclude/files/references` ignored. **C25** every error echoing a user root uses `safe_display`. **D3** literal `.` is an accepted value for both `--source .` and `--js-source .` (whole-project opt-out per language; JS whole-project excludes tests, `node_modules`, build output). **C24 (N4)**: every string built from directory or file names (`Auto-detected JS sources`, the JS fallback Note, `Source scope:` text, rc/root-drop Notes) passes `safe_display`; test with root dirs named with ESC, CR and U+202E. **C25 test**: a `--js-source` value containing ESC is printed escaped in the error. **C22 additions (N5)**: bare `**/*` is rejected; pattern parsing happens in Python on the raw patterns (in `roots.json` and from tsconfig), never in the JS wrapper. **C23 additions**: absolute and package-name `extends` ignored with a Note. The importer-side re-validation test moved to Task 3.2. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-294 AC1-7, ADR-29-10, C9 | Verification: `bobp make test FILE=tests/unit/test_source_roots.py` on Task 2.0 fixtures (src layout, monorepo, `via/web/static`, nothing-found fallback, each precedence tier, hostile `--js-source ../x`, `/etc`, symlink-out all rejected) and E2E `via coverage run` listing both Python and JS roots; tests: `include` of `../**`, `{a,b}/**`, `!x`, 10 KiB pattern; tsconfig with `//` inside a string, trailing commas, cyclic `extends`, `extends: ../../outside.json`; `--js-source .` measures the whole JS project; asserts the fallback Note verbatim: `Note: no JS sources auto-detected; measuring the whole project (use --source/--js-source to choose)`*)
- [x] **Task 2.3:** CLI: `--no-js/--no-python/--python-only/--js-only` (mutual exclusion error), `--slow-threshold-js`, `--js-arg`, `--source` (Python only, default `auto`) and `--js-source` (JS only, default `auto`) with the one-line `--help` text from ADR-29-10 (asserted verbatim; `.` accepted by both: `--source . --js-source .` = whole project) and `--js-source` (JS only, default `auto`) per ADR-29-10 (explicit values of one never affect the other language; `--help` states this on one line); `run_pipeline` 6-step flow; Python-only path regression-tested. **Python-only no-regression criteria (R8, asserted)** on `py_only`: stdout has exactly one detect line `Detected: Python (pytest)` followed by exactly one `Auto-detected Python sources: <pkgs>` line (default is now `auto`, so the v0.2.0 whole-project number is NOT the regression baseline: the baseline is the explicit `--source .` run, asserted to reproduce v0.2.0 behaviour apart from the standard omits), steps `[1/4]..[4/4]`, no JS warning; generated HTML contains no language filter, no `JavaScript: not run` banner, no `n/a (JS)` card. **Node-less `make test-coverage` (R10)**: run with only the `node`/`npm` entries scrubbed from `PATH` (python/make kept); asserts the skip notice text and exit 0. `--help` documents that vitest now runs automatically and that `-- ...` is pytest-only and passed verbatim. **Acceptance carries**: **C2** always `shell=False` with list argv; wrapper args placed after `--config <wrapper>` and via's own flags; `--js-arg` deny-list rejects (error, `EXIT_ERROR`) `--config`, `-c`, `--root`, `-r`, `--dir`, `--outputFile`, `--reporter`, `--setupFiles`, `--pool`, `--isolate`, `--coverage*` in both `=` and space forms, while `--js-arg=--bail` is allowed; parametrized test asserts denied/allowed and that `subprocess.run` is called with a list and `shell` absent/False. **T-NOEXEC** test: `index`, `query`, `serve`, `import-contexts` and `report` entry points never call `subprocess`/`os.system` (patch and assert). (*Level: L2 | Owner: Neo | Trace: STORY-VIA-291 AC1-2, AC4, STORY-VIA-294 AC1-4, STORY-VIA-289 AC1, AC3, C2, T-NOEXEC | Verification: `bobp make test FILE=tests/unit/test_coverage_run_pipeline.py` + matrix tests (`py_only`, `js_only`, `mixed`, `node_missing`) + `PATH`-scrubbed `bobp make test-coverage` exit 0 + C2 parametrized test + T-NOEXEC test*)
- [x] **Task 2.4:** Overhead budget (R7): median of >= 3 runs of `vitest run` vs `vitest run --config .via/js/vitest.via.config.mjs` on this repo, recorded in CHAT; fails the task if over budget. (*Level: L1 | Owner: Trin | Trace: STORY-VIA-287 / Smith #8 | Verification: per ADR-29-1 amendment A1: delta <= max(10%, 0.5 s) OR <= 8 ms x tests + 0.2 s, and <= 1.0 s absolute on this repo's 129 tests; record plain, capture, per-test ms and script count*) **Large-suite Note (A1):** above 500 tests (`js_runner.LARGE_SUITE_TESTS`) one line is printed once, before capture when a previous run's count is known (else right after the first run): `Note: JS capture adds about <S> s for <N> tests (about 7 ms per test on jsdom suites). Use --no-js to skip JavaScript or --js-arg to narrow the run.` with `<S>` = N x 0.007 rounded (501 -> `4`).
- [x] **Task 2.4a:** Large-suite Note: after the vitest step print once, when tests run > 500, `Note: JS capture adds about <S> s for <N> tests (about 7 ms per test on jsdom suites). Use --no-js to skip JavaScript or --js-arg to narrow the run.` Tests: none at 500, exact text at 501, absent for Python-only/`--no-js`, present for `--js-only`. (*Level: L1 | Owner: Neo | Trace: STORY-VIA-287, ADR-29-1 A1, Smith R7 condition 3 | Verification: `bobp make test FILE=tests/unit/test_coverage_run_matrix.py`; final literal recorded here when Neo reports*)
- [x] **Task 2.5:** Security gate (phase 2): verify in code C1-C7, C12-C14, **C19-C23, C25** and C24 (JS-root lines of Task 2.2a) (each against its carrying test in Tasks 2.1-2.3) and T-NOEXEC; review process execution, config generation, path handling; green `make security-scan-js` is a standing input (new `.mjs` setup/wrapper files in `via/data/js/` are in scan scope). (*Level: L2 | Owner: Switch | Trace: STORY-VIA-287, -291, -294, C1-C7, C12-C14, C19-C23, C24, C25 | Verification: green `bobp make security-scan-js` and `security gate (phase 2): No blocking findings` in `agents/CHAT.md`*)
- [x] **Task 2.6:** Phase review. (*Level: L2 | Owner: Morpheus | Trace: ADR-29-1, -2, -8 | Verification: `rubric LOOP_IMPL:` verdict in `agents/CHAT.md`*)
- [x] **Task 2.7:** Trin UAT of Phase 2 (`via coverage run --js-only` on this repo and the four fixtures; failing/skipped captured; degradation messages as specified). (*Level: L1 | Owner: Trin | Trace: STORY-VIA-287 AC1-5, STORY-VIA-291 AC1-2 | Verification: `bobp make test` green and `rubric UAT:` verdict in `agents/CHAT.md`*)

### Phase 3: JS `covered-by` import (288)
*Phase goal: JS line sets become `covered-by` edges and `test_runs` rows through the existing linker (ADR-29-2, -5, -6, -7). Untrusted-input phase: Switch conditions C8, C9 verified at Task 3.4.*

- [x] **Task 3.1:** `_js_body_ranges(abs_path)` (tree-sitter) and per-extension dispatch replacing the hard-wired `_python_body_ranges`; TS/TSX/JSX covered; unit tests for declaration vs expression-bodied, exported vs bare function, class methods, import-time header execution. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-288 AC2-3 | Verification: `bobp make test FILE=tests/unit/test_js_body_ranges.py`*)
- [x] **Task 3.2:** `import_js_contexts` reading `.via/js/cov/*.json`, language-tagged `<test>` symbols and `test_runs` (status incl. `fail`/`skip`), per-language clear + shrink warning; `via query` answers "tests covering JS function" / "what a JS test covers" via existing syntax. **Acceptance carries**: **C8** shared hardened loader `load_untrusted_json(path, max_bytes)`, also applied to the existing `test_runs.json` import: `lstat` regular-file only (no symlinks); caps 16 MiB per file / 256 MiB aggregate / 5,000 files; reject `NaN`/`Infinity` via `parse_constant`; catch `ValueError`/`RecursionError`; strict schema (`test_id` str <= 1024 chars, no control chars/NUL; `status` in `{pass,fail,skip,todo}`; `lines` is `dict[str, list[int]]`, ints `1 <= n <= 10_000_000`, bool rejected, per-test cap 200,000 lines and 5,000 files; duration finite float >= 0); malformed/partial file skipped and reported as `N worker files ignored: <reason>` in terminal and report footer; validate ALL before clearing the language and import in a single transaction (DB unchanged on a rejected bundle); corpus tests: oversize, truncated, nesting depth 10k, NaN, wrong types, 1e9 line numbers, duplicate ids, 100k-test file. **C9a** pure path validator before any filesystem touch rejecting empty, NUL, backslash, leading `/`, drive letter (`^[A-Za-z]:`), `//`, any `..` or `.` segment, length > 4096; then `_resolve_under_root`, `os.path.isfile`, extension in supported set, `st_size` <= 5 MiB (skip with count), exclude `node_modules`, `.via`, `.git`; stored key is POSIX relative from realpath; parametrized hostile-path tests incl. symlink-to-outside (tmp) produce zero edges and zero reads outside root (patch `open`). **C12 (importer half)** importer ignores `*.tmp` and files not matching `^[0-9]+-[0-9a-f]+\.json$`. **C21 importer half (N3)**: the importer re-validates every entry of `roots.json` (via the C8 loader: <= 1 MiB, depth 3, <= 64 strings of <= 1024 chars, `.` allowed only as the whole-project form) and `VIA_JS_ROOTS` with `validate_source_root()`; a root that fails is dropped and counted in the footer, and the importer's results never depend on the setup file's own pruning. Tests: hostile `roots.json` (`../x`, absolute, backslash, symlink-out, oversize, depth 10, 65 entries) and hostile `VIA_JS_ROOTS`; per-test line sets outside the validated roots yield zero edges. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-288 AC1, AC4, AC5, C8, C9a, C12 | Verification: `bobp make test FILE=tests/unit/test_coverage_import_js.py` + one `via query` example in the test + C8 corpus tests + C9a hostile-path tests; hostile `roots.json`/`VIA_JS_ROOTS` corpus (C21) rejected by the importer*) **Review fixes (Morpheus/Switch/Trin, 2026-12-16)**: S-I surrogates rejected in all id/path/key validators and sqlite/Unicode errors give a clean `Error ... index is unchanged` + `Fix:` (both importers); S-J file read once from the checked fd (O_NOFOLLOW, size cap) in `link_covered_symbols`; S-K ids must be `<JS/TS path>::title` and `upsert_test_run` never changes another language's row; S-L caps `MAX_TOTAL_TESTS=1,000,000` / `MAX_TOTAL_LINES=20,000,000`, lines held as sorted `array('I')`; Python `test_runs.json` skips and counts bad entries, plugin writes `error` for unknown outcomes; `JavaScriptAdapter.safety_net_note` (data for Task 4.3 copy); `_js_body_ranges` moved to `via/commands/js_body_ranges.py` (symbol list documented and table-tested); expression-bodied arrows now get edges (setup file adds mid-line function starts, pins updated; `$` in app.js 2 -> 71 tests); bad `VIA_JS_ROOTS`/all-invalid `roots.json` fail closed with exit 1. **Round 2 (Trin D6/D1b, Switch S-N)**: tests no longer clear the real `pytest_plugin._TEST_RUNS` (monkeypatch + autouse guard in tests/conftest.py); expression-bodied arrows span from the line the arrow starts on to the end of the expression; `read_file_under` opens every path component with O_NOFOLLOW (dir_fd walk) when the linker reads JS sources.
- [x] **Task 3.3:** Phase verification on this repo: `via coverage run --js-only` yields covered-by edges for `via/web/static/*.js`; spot-check 5 symbols vs. known tests. (*Level: L1 | Owner: Trin | Trace: STORY-VIA-288 | Verification: `via query` outputs pasted in `agents/CHAT.md`*)
- [x] **Task 3.4:** Phase review + security gate (phase 3): verify C8, C9 (a) and **C21 (importer re-validation of `roots.json`/`VIA_JS_ROOTS`)** against their carrying tests; JSON from `.via/` treated as untrusted; green `make security-scan-js` is a standing input. (*Level: L1 | Owner: Morpheus & Switch | Trace: STORY-VIA-288, C8, C9, C21 | Verification: green `bobp make security-scan-js`, `rubric LOOP_IMPL:` and `security gate (phase 3): No blocking findings` in `agents/CHAT.md`*)
- [x] **Task 3.5:** Trin UAT of Phase 3 (import + `via query` round trip on fixtures and this repo; Python import unaffected by the shared loader). (*Level: L1 | Owner: Trin | Trace: STORY-VIA-288 AC1-5 | Verification: `bobp make test` green and `rubric UAT:` verdict in `agents/CHAT.md`*)

### Phase 4: Unified report (289)
*Phase goal: One HTML with per-language KPIs, global filter, banners, language badges (ADR-29-4, -7, Smith #3-#6). Security gate (phase 4) at Task 4.6 verifies C10, C11, C15; Smith UX gate at Task 4.4.*

- [x] **Task 4.1:** `JavaScriptAdapter` (parse_test_id, overlap_sets from line artifact, JS module/symbol coverage), `build_unified_quality_data`, per-language overlap pools/KPIs/thresholds, additive payload, `languages` status block. **Failed/skipped (R5)**: `_classify_test` gains flag `failed` (precedence over all quality flags; a failed test with line coverage is never `ok`) and `skipped` (excluded from slow/overlap/KPI averages, counted separately); both render with visible status text, `PY`/`JS` badge and path. **Assertion analysis honesty (R9)**: until Phase 5 ships, `JavaScriptAdapter.test_ast_info` returns `asserts=None` and the report shows `assertion analysis: not available for JS` on the test row and KPI card, never `0 assertions`, blank, or a clean smell count. **Acceptance carries**: **C11(b,d) Python half** `lang` validated against allow-list (`python`, `javascript`) at payload build time; `languages[].reason` is a closed enum plus sanitized detail (strip control chars, cap 200 chars, no raw stderr). **C4 (report half)** test greps report payload for a canary env var value — absent. **C15** report and footer use project-relative paths and tool versions only; test asserts report contains no `str(root)` and no `$HOME`. **C8 footer** `N worker files ignored: <reason>` surfaced from Task 3.2. **Phase 1 carry-forwards (Morpheus/Switch)**: make `get_test_efficiency_data`, `get_test_covered_symbol_ids`, `get_test_covered_file_counts` and `_compute_symbol_safety_net` language-aware (currently unfiltered); add `symbols[].lang` and `coverage_by_lang`; replace the single-adapter `build_test_quality_data` body with a looping `build_unified_quality_data`; re-add `parse_test_id` to the adapter ABC when the JS adapter needs it. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-289 AC2-4, C4, C8, C11b/d, C15 | Verification: `bobp make test FILE=tests/unit/test_coverage_report_unified.py` (JS never overlaps Python; per-language thresholds; golden Python payload unchanged; on `js_only` the report lists the failing and skipped tests with status text, badge and path; the `not available` text asserted; `lang` allow-list, reason sanitiser, canary-env, no-absolute-path tests)*)
- [x] **Task 4.2:** History/comparison: `by_lang` snapshot, mixed fingerprint, back-compat with legacy snapshot; record `source_scope` in the snapshot and show `source scope changed` when the recorded scope differs (ADR-29-10; the plan's Task 4.2 line omits this). **Source scope (D5)**: snapshot records `source_scope`; comparison shows `source scope changed (was <old>, now <new>)` when it differs. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-289 AC5, STORY-VIA-294 | Verification: `bobp make test FILE=tests/unit/test_coverage_history_mixed.py`; asserts the literal `source scope changed` for legacy-vs-auto*)
- [x] **Task 4.3:** Front end in `_HTML_TEMPLATE`: global filter `All/Python/JS` with counts, `aria-pressed`, keyboard operable, default All, applied to KPIs/tables/symbol lookup/charts/safety net/comparison (the report has no heatmap), URL-hash persistence, language badge text + path, per-language KPI cards with active threshold, sortable language column, tool-version footer. Self-contained/offline. Literal copy (R2, R4): banners per ADR-29-5 (`JavaScript: not run (<reason>)`, `... - showing results from <timestamp>`, `... - no data`; `role="status"`, above KPIs, `stale` markers); empty states (a) `No JavaScript results: JavaScript was not run (<reason>). Fix: <command>.`, (b) `No JavaScript tests were found. JavaScript ran and discovered 0 tests (include: <glob>).`, (c) `No tests match the current filters. Clear filters to see all <N> tests.`; overlap-section-header note `Overlap is computed within each language only; a Python test and a JS test never overlap.`; JS card text `stmts/branches: n/a (JS) - V8 provides no executable-line denominator`, headline labelled `symbol coverage`. **Mandatory E2E (R3)**, Playwright against generated `mixed`, `--no-js` and `node_missing` reports: `role="group"` with accessible name; three buttons reachable by Tab, operable by Space/Enter; `aria-pressed` toggles; labels `All (N) / Python (N) / JS (N)`; one global state changes KPIs, tables, symbol lookup and charts; `aria-live` announces count change; hash restored on reload; focus moves to the empty-state message when a filter yields zero rows; asserts all three banner variants, `role="status"`, `stale` markers, and the three empty-state strings. **Acceptance carries**: **C10** escape `<`, `>`, `&`, U+2028, U+2029 in the dumped JSON as `<`, `>`, `&`, ` `, ` ` (parse-identical), single `str.replace` on a sentinel that cannot occur after escaping; test payload with titles `</script><img src=x onerror=alert(1)>`, `<!--<script>`, `-->`, U+2028, `"`, `\`, backtick, `${x}`, parsed with an HTML parser: exactly one data script, `JSON.parse` of its text round-trips to the payload, no extra elements. **C11(a,c,e)** every new `innerHTML` interpolation goes through `esc()` or uses `textContent`/`setAttribute`; `lang` re-validated against the allow-list in JS before use as class/data attribute; `location.hash` parsed against the same allow-list, anything else falls back to All and is never inserted into the DOM; no `eval`, `Function`, `document.write`, `javascript:` URLs; test ids never placed in `href`; Playwright E2E with hostile test titles, path names and a hostile `#hash` asserts `window.__pwn` never set, no element with `onerror`, titles visible as literal text; static lint-style unit test over `_HTML_TEMPLATE` fails on any new `innerHTML` interpolation not wrapped in `esc(`. **Report notes (D2, D5)**: header and each KPI card carry `Source scope: <roots>`; header carries `Parse warnings: <N> file(s)` when N > 0. E2E fixture includes hostile root names (e.g. `<img onerror=1>`) so the `Source scope:` text is covered by C11 (N8). (*Level: L2 | Owner: Neo | Trace: STORY-VIA-289 AC2-3, AC6, C10, C11a/c/e | Verification: `bobp make test FILE=tests/unit/test_coverage_report_html.py` and `bobp make test-e2e` filter spec (required, not conditional), including hostile-title/hash fixture, C10 round-trip test and template lint test; asserts `Source scope:` on header and each card (auto, fallback, whole-project) and the Parse-warnings header line*)
- [x] **Task 4.4:** Smith UX gate: review of the generated mixed report (filter, badges, banners, empty states, WCAG badge text) with the named fixture projects from Task 2.0 (depends on R6). (*Level: L2 | Owner: Smith | Trace: STORY-VIA-289 AC6 / Smith #3-#6 | Verification: `rubric UAT:` verdict in `agents/CHAT.md`*)
- [x] **Task 4.5:** Phase review. (*Level: L2 | Owner: Morpheus | Trace: ADR-29-4, -7 | Verification: `rubric LOOP_IMPL:` verdict in `agents/CHAT.md`*)
- [x] **Task 4.6:** Security gate (phase 4) (new, per Switch section 6): verify C10, C11, C15 (and the C4/C8 report halves) against Tasks 4.1 and 4.3 tests, including HTML-parser round-trip and hostile E2E; green `make security-scan-js` (no remaining unescaped-`innerHTML` findings in `via/web/static/*.js`) is a standing input. (*Level: L2 | Owner: Switch | Trace: STORY-VIA-289, C10, C11, C15 | Verification: green `bobp make security-scan-js` and `security gate (phase 4): No blocking findings` in `agents/CHAT.md`*)
- [x] **Task 4.7:** Trin UAT of Phase 4 (full suite + `bobp make test-e2e`; mixed/py_only/node_missing/--no-js reports; Python-only report unchanged); on pass, Mouse posts `Phase 4 complete; Phase 5 GO` in `agents/CHAT.md`. (*Level: L1 | Owner: Trin (Mouse posts marker) | Trace: STORY-VIA-289 AC1-6 | Verification: `bobp make test && bobp make test-e2e` green, `rubric UAT:` verdict and `Phase 4 complete; Phase 5 GO` in `agents/CHAT.md`*)

### Phase 5: JS assertion-smell analysis (290)
*Phase goal: tree-sitter test analyzer with Python-parity smells (ADR-29-3). Starts after Phase 4 UAT (Task 4.7: `Phase 4 complete; Phase 5 GO`). If TSX sources or analyzer-adjacent JS appear, Tank extends `security-scan-js` with `react/no-danger`-style TSX rules.*

- [x] **Task 5.1:** Ratify smell parity list and fixture corpus design. (*Level: L1 | Owner: Trin & Morpheus | Trace: STORY-VIA-290 AC2 | Verification: list recorded in `tests/fixtures/js_smells/README.md`*)
- [x] **Task 5.2:** Fixture corpus (good + each smell) first (TDD), then `via/parsers/js_test_analyzer.py` + public parser accessor `get_tree_sitter_parser(path)` on `JavaScriptParser` (added by Task 1.0; 5.2 consumes it; fixtures include `.ts`/`.tsx` variants of every smell run against all three grammars plus a node-type-parity test, ADR-29-9); hook/helper attribution; `it.each` template matching; wire into `JavaScriptAdapter.test_ast_info` (replacing the `not available` text). **Acceptance carries (C11 follow-through)**: new smell/detail strings flow through the same allow-listed/escaped sinks; hostile smell-detail text covered by the Task 4.3 template lint (re-run). **C26 (N6)**: all analyzer tree walks are iterative (explicit stack, no Python recursion); test with a 10,000-deep nested fixture that completes without `RecursionError`; `get_tree_sitter_parser(path)` routes by extension only and never reads the language from file content. (*Level: L2 | Owner: Neo | Trace: STORY-VIA-290 AC1-4, STORY-VIA-293, C11 | Verification: `bobp make test FILE=tests/unit/test_js_test_analyzer.py` and `bobp make test FILE=tests/unit/test_coverage_report_html.py`*)
- [x] **Task 5.3:** Zero-false-positive run on this repo's ~188 Vitest tests (about 188 `it(` sites; was 109 when the story was written); any hit fixed or triaged in `tests/fixtures/js_smells/TRIAGE.md`. (*Level: L1 | Owner: Trin | Trace: STORY-VIA-290 AC5 | Verification: `bobp make test FILE=tests/unit/test_js_smells_repo.py` asserts every hit is listed in TRIAGE.md*)
- [x] **Task 5.4:** Phase review + security gate (phase 5): Switch verifies C26 (iterative walks, extension-only routing) against Task 5.2 tests; green `make security-scan-js` is a standing input. (*Level: L2 | Owner: Morpheus & Switch | Trace: ADR-29-3 | Verification: green `bobp make security-scan-js`, `rubric LOOP_IMPL:` verdict and `security gate (phase 5): No blocking findings` in `agents/CHAT.md`*) *Morpheus review half: APPROVED (5.2/5.3 + R1 fix 4622678, `rubric LOOP_IMPL: S/S/S/N->S/S`; diff re-check 3608e8d). Switch gate: `security gate (phase 5): No blocking findings` at 4f76a27 (SEC-P5-1..5 fixed, P5-4 verified; Info P5-6/P5-7 optional); ticked 2026-12-17.*
- [x] **Task 5.5:** Trin UAT of Phase 5. (*Level: L1 | Owner: Trin | Trace: STORY-VIA-290 AC1-5 | Verification: `bobp make test` green and `rubric UAT:` verdict in `agents/CHAT.md`*)

### Phase 6: Docs, Makefile, dogfood (291 AC3-4, 292 stretch)

- [x] **Task 6.1:** README and `docs/` coverage section (state that `via coverage run` now runs vitest automatically and that **`--source auto` is the new default (v0.2.0 measured the whole project; use `--source .` for that)**, with the fallback omit list; document `--source`/`--js-source`, `auto` default, precedence order, fallback Note, the `.tsx` fix and the `Parse warnings` line; release notes), **trust-model paragraph from the Switch review section 1** in README and `--help` (running `via coverage run` executes the project's pytest/Vitest code, unsandboxed; `.via/`, `.coverage*` and Vitest output are untrusted input; `index/query/serve/import-contexts/report` never execute project code; shared HTML report is a data artifact; inherited environment), `pyproject` docs for optional JS prerequisites, `docs/SDLC.md` target table; optional `test-coverage-js` (node-less check already proved in Task 2.3). (*Level: L1 | Owner: Oracle & Tank | Trace: STORY-VIA-291 AC3-4, Switch trust model | Verification: `grep -n "runs vitest automatically" README.md docs/*.md` hits, `grep -n -- "--js-source" README.md docs/*.md` hits and `grep -n -i "executes the project" README.md` hits*) *Done 2026-12-17: Cypher docs f9120d4 + 1c1d738, Tank SDLC 71861cf, Neo legend 7ead436; the three greps verified by Mouse; Trin `rubric UAT: PASS 6.3`.*
- [x] **Task 6.2:** (Stretch) Dogfood report on this repo; triage JS smells/uncovered symbols in `via/web/static/*.js` into `agents/cypher/BACKLOG.md`; record baseline numbers for retro. (*Level: L1 | Owner: Trin & Cypher | Trace: STORY-VIA-292 AC1-2 | Verification: report generated; backlog entries and numbers in `agents/CHAT.md`*) *Done 2026-12-17: Trin dogfood a0f90a3 (py 2779 / js 206 tests, flagged 149, 9 false failures traced to F1, fixed 5f2a901); Cypher backlog triage 2c9c6b8 (6 items, Sprint 30). agents/trin/SPRINT29_DOGFOOD.md.*
- [x] **Task 6.3:** Trin UAT of Phase 6 (docs claims match behaviour: `--help` text, README commands run as written). (*Level: L1 | Owner: Trin | Trace: STORY-VIA-291 AC3-4 | Verification: `rubric UAT:` verdict in `agents/CHAT.md`*)

---

## Stage 3: Sprint Closeout

- [x] **Task C.1:** SDLC conformance + full gates. **Carries C13**: `security-scan-python`, `security-scan-npm` and `security-scan-js` green; `npm audit` re-run if lockfile changed; wheel build check that the packaged `via/data/js/*` equals the repo copy (release rejected on mismatch, hash-pin test still green). (*Level: L2 | Owner: Tank | Trace: N/A — closeout, C13 | Verification: `bobp make test && bobp make test-js && bobp make security-scan-python && bobp make security-scan-npm && bobp make security-scan-js && bobp make dist`*) *Done 2026-12-17: Tank gates green at 2cf208a (test 2780+1 skip, test-js 206, security-scan-python/npm/js clean, dist OK, wheel==repo; C13 check manual, scripted check carried to Sprint 30). agents/tank/SPRINT29_C1_GATES.md.*
- [x] **Task C.2:** Groom docs, archive Sprint 29 chat, ADR entries to `docs/DECISIONS.md` (ADR-29-1..10; file does not exist yet, Oracle creates it). (*Level: L1 | Owner: Oracle | Trace: N/A — closeout | Verification: `bobp chat-report --moniker SPRINT_29 --summary "..."`; ADRs present in `docs/DECISIONS.md`*) *Part 1 done 2026-12-17: ADR-29-1..10 in `docs/DECISIONS.md` (f3dab68). Part 2 done 2026-12-17: `bobp chat-report --moniker SPRINT_29` wrote `agents/chat_archive/CHAT_SPRINT_29.md` and `.diagram.md`; `agents/CHAT.md` reset with pointer.*
- [x] **Task C.3:** Retro and backlog feed (Cypher backlog: JS callbacks/`const` symbols, `vi.mock` counting, Playwright E2E attribution, Jest/Mocha adapters, JS branch-level overlap; Switch residual risks). (*Level: L1 | Owner: Mouse | Trace: N/A — closeout | Verification: retro messages in `agents/CHAT.md`*) *Done 2026-12-17: retro posted (3 messages, cmd retro) in `agents/CHAT.md`; details and backlog feed in `agents/mouse/SPRINT29_RETRO.md`.*
- [x] **Task C.4:** Changelog (must include under `Changed`: "`via coverage run` now defaults to `--source auto` (auto-detected Python packages and JS/TS source dirs) instead of measuring the whole project; whole-project runs use `--source .` and omit tests, .venv, node_modules and build output; coverage numbers will differ from 0.2.0"; and under `Added`: automatic Vitest run, `--js-source`, `.tsx` parsing fix) + launch decision (v0.3.0 packaging is Tank/user decision). (*Level: L1 | Owner: Cypher | Trace: N/A — closeout | Verification: `*pm launch Sprint 29` in `agents/CHAT.md`*) *Done 2026-12-17: Cypher CHANGELOG literals + `*pm launch Sprint 29` at 2c9c6b8; v0.3.0 packaging is Tank/user decision. agents/cypher/SPRINT29_LAUNCH.md.*

---

## Active Follow-up: JS Report Accuracy and Focused Report Tests

*Scope resumed by the user on 2026-12-17. Plan: `agents/morpheus/JS_FALSE_POSITIVES_PLAN.md`; test restructuring: `agents/trin/REPORT_TESTS_REFACTOR.md`. Local commits on `main` only; no push, tag, version bump or release. Preserve report behavior, flagging/overlap logic, thresholds and every existing behavioral assertion. Root `task.md` remains the only task board.*

### Implementation

- [x] **Task F.1:** Extract JS module-pattern symbols and apply shared auto-scope exclusions/report roots. (*Level: L2 | Owner: Neo | Trace: plan slices 1-6 | Verification: commits `48532e2`, `de0fe8b`; implementation notes `agents/neo/JS_FALSE_POSITIVES_IMPL.md`*)
- [x] **Task F.2:** Fix P30-1/P30-2, related small Info items and D1 stale-index upgrade; verify the existing implementation. (*Level: L2 | Owner: Neo; verified by Switch and Trin | Trace: plan A1-A11 | Verification: code `ecc2d3b`; Switch re-gate `5ab2ba4`, no blocking findings; Trin `9ab90ca`, Python 3025 passed/1 skipped, JS 206 passed, stale index `report.js` 2 -> 62 symbols without `--force`, JS coverage 98/100, 20 remaining slow+overlap flags. See `agents/neo/JS_FALSE_POSITIVES_FIX2.md`, `agents/switch/JS_FALSE_POSITIVES_SECURITY_REVIEW.md`, `agents/trin/JS_FALSE_POSITIVES_UAT.md`.*)
- [ ] **Task F.3:** Add the requested additive `report.js` test seam, then restructure `report.test.js` around focused builders/helpers with clearly named integration tests. Keep all existing assertions, default three-argument rendering and report output unchanged. (*Level: L2 | Owner: Neo for seam, then Trin for test restructuring | Trace: `agents/trin/REPORT_TESTS_REFACTOR.md` | Verification: focused seam checks and `bobp make test-js`; record before/after test counts and retained behaviors.*) *In progress: Neo seam committed as `1f1aa36` (209 JS and 38 report HTML checks passed); Trin owns the remaining test restructuring.*

### Verification and Review

- [ ] **Task F.4:** Verify the final tree once: JS tests, lint and report E2E after the seam change; one dogfood run with before/after failed/error rows, JS symbol coverage, report-test slow+overlap counts and Python numbers. Preserve honest remaining flags; do not tune thresholds. Coordinate checkpoint runs with Tank so unchanged work is not rerun and `build/build.out` has one test owner at a time. (*Level: L2 | Owner: Trin | Trace: plan A8-A10 and report-test restructuring | Verification: `bobp make test-js`, `bobp make lint`, `bobp make test-e2e`, `bobp make test-coverage`; evidence in Trin's existing follow-up artifacts.*)
- [ ] **Task F.5:** Security-review the final seam/test diff and post the gate; retain the cleared parser/scope review as evidence for unchanged code. (*Level: L1 | Owner: Switch | Trace: plan A11, SDLC section 6 | Verification: applicable JS SAST and `security gate (JS follow-up): No blocking findings`, or a precise blocker.*)
- [ ] **Task F.6:** Review final implementation/test structure and preservation of default report behavior; obtain Smith's concise no-visible-change acceptance, expanding UX checks only if copy or behavior changed. (*Level: L1 | Owner: Morpheus, with Smith acceptance | Trace: plan section 5 and SDLC section 6 | Verification: final diff review, `rubric LOOP_IMPL:` and Smith acceptance verdict in chat.*)

### Closeout

- [ ] **Task F.C1:** Check SDLC conformance and complete applicable section 5 checkpoint gates, coordinating with Trin and reusing still-valid evidence for unchanged code/dependencies. Record exact commands, commits and results; do not repeat full suites already covered by final Trin validation or run release targets. (*Level: L1 | Owner: Tank | Trace: plan A9 and SDLC sections 5-6 | Verification: concise conformance verdict plus final gate evidence; no new build mechanism.*)
- [ ] **Task F.C2:** Groom JS symbol/scope documentation and record ADR-30-1/ADR-30-2; update `[Unreleased]` CHANGELOG with final shipped behavior and documented limits, including the parser-version re-index. (*Level: L1 | Owner: Oracle for decisions/docs; Cypher for CHANGELOG/backlog | Trace: plan section 7 | Verification: documented symbol kinds, auto exclusions/explicit override, roots in report, one-time JS re-index and known limitations agree with the final code; decision rubric recorded.*)
- [ ] **Task F.C3:** Record the brief scoped-close retrospective/completion handoffs, reconcile completed/deferred backlog entries and update this board. Reuse Sprint 29 closeout records for unchanged work; Oracle archives the follow-up chat last only if required by rolling archive policy and does not overwrite the Sprint 29 archive. (*Level: L1 | Owner: Mouse for retro/board, Cypher for completion/backlog, Oracle for archive | Trace: sprint close procedure | Verification: evidence-backed local follow-up completion and current checkpoints; no push/tag/release.*)

**Deferred, not blockers:** P30-5 (include-derived roots origin), P30-8 (retry failed re-parses before advancing a language stamp), P30-9 (forged deeply nested metadata), P30-10 (broader walker source guard), and optional slice 7 (no-extractable-symbol note). Line-level JS overlap and other Sprint 30 candidates remain backlog. The user declined scripted wheel-equals-repo enforcement after the historical C.1 manual check; it is not a follow-up task. The rotated `.continue` key and its single historical fingerprint are resolved as documented in `docs/SDLC.md`.

---

## Test Pyramid visualization sprint

*Goal:* Show the full spectrum of coverage breadth for the tests captured by VIA, from the narrowest to the broadest.

- [x] **P.1 — Define the coverage heuristic (L1, Morpheus).** Use existing in-scope symbol links and source files per language. Rank tests on a continuous breadth score and treat missing evidence separately.
- [x] **P.2 — Implement the report card (L2, Neo).** Show each language's ranked spectrum and per-test duration along the same order. Provide actual test details and samples of unclassified cases. State which runners are measured.
- [x] **P.3 — Verify and review locally (L2, Trin, Switch, Morpheus).** 232 JavaScript tests, 45 HTML/golden checks, and fast lint passed. JavaScript SAST exited successfully with 0 errors and 77 warnings. Trin, Switch, and Morpheus cleared the scoped review. The preview loaded with a saved VIA capture and preserved the selected test when switching to Time.
- [x] **P.4 — Record the result (L1, Bob).** The test coverage spec describes the ranking calculation, evidence requirements, and limits. The changelog records the feature.
- [x] **P.5 — Revise the visualization after user feedback (L2, Neo and Trin).** Centered bars show test count or recorded time across 20 breadth bands, narrow at the bottom and broad at the top. Individual test inspection and unclassified examples remain available. Verified with the saved VIA run and 233 JavaScript tests. JavaScript SAST completed with 0 errors and 70 warnings.
- [x] **P.6 — Integrate the histogram with the report run controls (L2, Neo and Trin).** One histogram shares the Before/After control and follows the report language filter. History and baseline candidates retain compact breadth bands. The rank slider was removed. The saved-run preview, 235 JavaScript tests, 165 focused Python tests, fast lint, Bandit, and JavaScript SAST passed. Switch cleared the scoped review.

**Coverage attribution follow-up.** Three CLI watcher assertions now share one test and one real subprocess invocation. A focused branch-coverage run attributed 6,014 production arc entries across 82 files to that test's run context. The saved full report remains the preview's data source.

**Sprint close remains open.** Tank's scoped conformance review passed. Browser acceptance is reserved for the user. The full-suite and conformance gates for formal close still need current-tree evidence.

---

## Sprint Test Quality Cleanup

**Goal** — Reduce avoidable time in the highest-cost low-coverage tests while preserving their regression checks, and trace real child-process execution to the report rows it supports.

**Tier and branch** — Tier 2 maintenance on `main` under [SDLC §§5–6](docs/SDLC.md).

**Sources** — [Stories](agents/cypher/TEST_CLEANUP_USER_STORIES.md), [architecture and ranked dispositions](agents/morpheus/TEST_CLEANUP_ARCH.md), [287-row audit](agents/trin/REPORT_UNCLASSIFIED_287.md), and the [archived 02:21 UTC report](coverage/test-cleanup-2026-12-21/before-02-21-utc.html).

**Sprint constraints** — Use the archive for historical rank, flags and inventory. Use a contemporary pre-change capture with equivalent selection, collection settings and environment for timing comparisons. Preserve existing raw `.coverage*` files and `.via/test_runs.json` outside the repository root before focused test commands, and preserve the archive when regenerating the report. Coordinate one runner at a time for `build/build.out` and coverage outputs. Keep all real process contracts and scale oracles. Leave thresholds, flags, classification semantics, product interfaces, dependencies and build tooling unchanged. Report generated evidence without committing generated coverage files or releasing.

### Phase 0: SDLC and plan review

**Goal and acceptance** — Confirm the existing SDLC covers the approved scope and obtain the independent plan verdict. Smith's story and architecture approvals and Switch's design verdict are in team chat on 2026-12-21. The approved test-only design requires no environment bootstrap.

- [x] **TQC-0.1:** Confirm the applicable SDLC workflow and the completed story, architecture and security design gates. (*Owner: Mouse | Level: L1 | Trace: sprint SDLC gate and planning prerequisites | Verification: inspect docs/SDLC.md §§5–6, architecture §6 and the Smith and Switch approvals in agents/CHAT.md*)
- [x] **TQC-0.2:** Review sprint sequencing, ownership, traceability and verification for the parser, MCP, capture and watcher scopes and closeout. (*Owner: Morpheus | Level: L1 | Trace: architecture §§3–6 and PLAN rubric | Verification: record the PLAN rubric and explicit plan verdict in agents/CHAT.md*)

### Phase 1: Parser boundary, MCP attribution and capture savings

**Dependencies** — TQC-0.2 approval. Land and verify this slice before applying other fixture consolidation. Retain exact original test IDs or record a before/after ID mapping for every changed test.

**Acceptance** — The parser check isolates the node cap from the symbol cap, retains the 100,000 production budget pin and scale shapes, and detects the intended boundary under a changed cap. The same real MCP session remains usable with and without coverage. Attribute child-only server handler branch arcs and imported symbol links to the actual fixture-driving test's `<nodeid>|run` context. Snapshot-only siblings may lack those links. Measure the reduction from grouping independent roots into two equivalent real capture invocations.

- [x] **TQC-1.1:** Capture the focused pre-change timings and isolate the sibling-IIFE node boundary in `tests/unit/test_javascript_parser_module_patterns.py`. Use the approved test-local budget and exact expected names. Preserve the separate production-scale bound and parser cost checks, and document the wide sibling workload's surviving scale oracle or retain it. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CLEANUP-1 AC1–3 and architecture §§3–4 | Verification: run bobp make test FILE=tests/unit/test_javascript_parser_module_patterns.py with architecture §3's focused ARGS before and after, prove the changed cap admits expected additional names, then run the complete module-pattern and tests/unit/test_js_scopes_cost.py suites*)
- [x] **TQC-1.2:** Capture the MCP negative control and forward only `COVERAGE_PROCESS_CONFIG` when present from `mcp_session_snapshot` to the existing SDK transport in `tests/subprocess/test_sprint7_uat.py`. Preserve IDs, requests, real child, lifecycle and SDK defaults. Keep the config value out of logs. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CLEANUP-2 AC2–3 and architecture §§2–3,6 | Verification: run the architecture §3 focused bobp make test coverage selection with one isolated COVERAGE_FILE per control, check no-cov behavior, and compare exact child-only server handler arcs and normal-import links for the actual owning context and an unaffected sibling*)
- [x] **TQC-1.3:** Consolidate the three explicit-root capture variants in `tests/unit/test_js_capture.py` into one real project and one real Vitest invocation for each of auto and explicit modes. Assert the exact empty auto set, exact three explicitly captured files and retain separate hard `node_modules` coverage. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CLEANUP-1 AC2–4 and architecture §4 | Verification: run bobp make test FILE=tests/unit/test_js_capture.py with the explicit-root and hard-exclusion cases before and after, compare timings and mapped IDs, and verify the original independent exclusion and override conditions*)

### Phase 2: First-slice gates

**Dependencies and acceptance** — TQC-1.1 through TQC-1.3 complete. These gates close the Phase 1 work before the next slice. Review the parser oracle, MCP attribution evidence and equivalent capture results independently.

- [x] **TQC-2.1:** Verify the parser boundary, preserved scale shapes and repeatability. Verify MCP child-only arcs and report links with negative, positive and no-coverage controls, exact owner and unaffected sibling. Verify grouped capture retains all root assertions and saves measured work. (*Owner: Trin | Level: L2 | Trace: both cleanup stories and architecture §§3–4 | Verification: architecture §3 focused commands, test ID and timing comparisons, no-cov results, raw exact-context handlers and imported covered-by checks, and exact grouped capture sets*)
- [x] **TQC-2.2:** Review the MCP fixture trust boundary and remaining Phase 1 diff. (*Owner: Switch | Level: L1 | Trace: SDLC §§5–6 and security design gate 2b | Verification: inspect only-key forwarding, unchanged SDK defaults and log redaction, run applicable SDLC security checks, and record the phase security verdict with SAST scope*)
- [x] **TQC-2.3:** Review the first slice for scale-oracle preservation, exact child attribution, grouped capture equivalence and architecture alignment. (*Owner: Morpheus | Level: L1 | Trace: architecture §§2–4,6 and SDLC §6 | Verification: review Phase 1 diff and TQC-2.1/2.2 evidence and record explicit verdict*)

### Phase 3: Targeted watcher and MCP snapshot candidates

**Dependencies and acceptance** — TQC-2.3 approval. Proceed only when the original contract and equivalent baseline are identified. Record evidence and retain the cases if consolidation would obscure an original oracle or make attribution unverifiable. Measure any timing change separately from removal of duplicate snapshots. Keep the production-scale bounded-query checks and unrelated live watcher actions outside this slice.

- [x] **TQC-3.1:** Evaluate combining only the completed `TestUAT65_GracefulShutdown` snapshot pair in `tests/subprocess/test_sprint6_uat.py`. Establish the old owning context and actual shutdown arcs first. Preserve a real launch, readiness, SIGINT, exit code and stopped-message checks. (*Owner: Neo | Level: L2 | Trace: both cleanup stories and architecture §5 | Verification: run bobp make test FILE=tests/subprocess/test_sprint6_uat.py with the TestUAT65_GracefulShutdown selection and equivalent coverage before and after, check owning context and shutdown arcs, and map existing IDs or retain with evidence*)
- [x] **TQC-3.2:** Consolidate only the four completed `TestUAT73_McpServeStarts` and `TestUAT74_McpToolsCall` assertions in `tests/subprocess/test_sprint7_uat.py` if the merged owner preserves the Phase 2 child proof. Use the same module-scoped SDK session, executable, one-key environment rule, initialization, tool list, matching query, empty query and stdin-close lifecycle. Preserve server name `via`, successful SDK context exit after stdin closure, the response containing `MyClass` and the decoded empty `result` list. Keep `TestUAT75_SchemaMatchesToolsList` separately selectable. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CLEANUP-2 AC1–3 and architecture §§3,5 | Verification: run the architecture §3 focused MCP selection with equivalent coverage before and after, no-coverage and isolated schema comparator runs, map all four old IDs to the combined owner, and compare exact child handler arcs and imported symbol links after normal collection*)

### Phase 4: Final QA, security and code review

**Dependencies and acceptance** — TQC-3.1 and TQC-3.2 have evidence-backed outcomes. Complete TQC-4.0 before retrying TQC-4.1. Reconcile all 287 historical IDs and compare against a current normal VIA run without new failures or skips. Track expected removals as ID mappings: two from the pre-sprint watcher merge, one from the dedicated Sprint 6 shutdown pair if demonstrated, and three MCP snapshot rows if demonstrated. Explain other changes in flags, timings, IDs, coverage and attribution separately. Use comparable focused repeats for uncertain timing deltas. Keep an evidence-backed ledger of each changed or retained test and its surviving regression.

- [x] **TQC-4.1:** Run the normal report, reconcile ranked slow-low changes and every historical unclassified row, and verify affected cases and both child-process proofs. (*Owner: Trin | Level: L3 | Trace: all acceptance criteria in both cleanup stories and architecture §§4–6 | Verification: bobp make test-coverage plus affected focused checks, archived-report inventory, reproducible timing ledger, production symbol and Python branch coverage comparison, and explicit QA verdict*)
- [x] **TQC-4.2:** Review Phase 3 changes and the final sprint diff, including TQC-4.0, under the approved threat model. (*Owner: Switch | Level: L1 | Trace: SDLC §§5–6 and security design gate 2b | Verification: record phase security verdict and applicable SAST evidence after checking final test and capture boundaries, including SDK environment, live watcher actions and the histogram test seam*)
- [x] **TQC-4.3:** Review final results against the design and both stories, including retained scale and process oracles and attribution limits. (*Owner: Morpheus | Level: L2 | Trace: both cleanup stories, architecture §§4–6 and SDLC §6 | Verification: final diff and TQC-4.1/4.2 evidence review with explicit verdict*)

### Phase 5: Closeout verification

**Dependencies and acceptance** — TQC-4.3 passes. Apply the repository SDLC closeout gates, sharing valid current-code evidence. Verify maintenance documentation and real-report acceptance.

**TQC-5.1 blocker** — The required npm audit reports high-severity advisory GHSA-wp8c-jm64-5g84 for `parse5` through `jsdom`. Switch confirmed the installed `jsdom` 26 dependency range cannot resolve a patched `parse5`. Clear the audit before closing TQC-5.1. Tank's Python audit, distribution build and Twine validation passed, as did all 35 Playwright cases with the existing `VIA_PYTHON` override. [Tank’s conformance evidence](agents/tank/TQC_SDLC_CONFORMANCE.md)

- [ ] **TQC-5.1:** Verify current-tree SDLC conformance and closeout checks, coordinating reusable current evidence with Trin and Switch. (*Owner: Tank | Level: L2 | Trace: SDLC §§5 and 10, closeout | Verification: devops sdlc-check with current Python, JavaScript, Playwright, dependency and security gates, package check, hooks and ignores documented*)
- [ ] **TQC-5.2:** Groom documentation and sprint evidence links, and review the SDLC artifact rubric and mirrors. (*Owner: Oracle | Level: L1 | Trace: SDLC §6, sprint closeout | Verification: verify archived report and evidence paths, story and design references, documentation and mirror accuracy, and post rubric verdict*)
- [ ] **TQC-5.3:** Verify the regenerated report through the maintainer workflow with Trin's QA evidence. Inspect ranked case dispositions and examples of real child coverage, skips and genuinely unlinked rows. (*Owner: Smith | Level: L2 | Trace: both cleanup stories, sprint acceptance | Verification: inspect current report and reproducible evidence, verify truthful attribution and report outcomes, and post explicit user test verdict*)

### Phase 6: Retrospective, local launch and archive

**Dependencies and acceptance** — TQC-5.1 through TQC-5.3 pass. Record lessons, local completion and sprint evidence in order. Preserve earlier work and archives on this board.

- [ ] **TQC-6.1:** Record the retrospective and sprint log, reconcile dispositions and route remaining ideas to the backlog. (*Owner: Mouse | Level: L1 | Trace: sprint retrospective | Verification: match every task to evidence, record complexity tally and a concrete retrospective action in agents/mouse/sprint_log.md and CHAT*)
- [ ] **TQC-6.2:** Record the local product completion decision and maintenance outcome without a release operation. (*Owner: Cypher | Level: L1 | Trace: both cleanup stories, sprint launch | Verification: pm launch verdict in CHAT reconciles approved outcomes and evidence-backed deferrals*)
- [ ] **TQC-6.3:** Archive sprint chat after the local launch and link the result. (*Owner: Oracle | Level: L1 | Trace: sprint closeout | Verification: bobp chat-report --moniker TEST_QUALITY_CLEANUP produces the sprint archive and diagram without overwriting an earlier archive*)

## Active Work / Bloops

- [x] **TQC-4.0:** Fix the 5,000-row histogram test timeout in `tests/js/report_spectrum.test.js`. Pass optional initialization options through its local mount helper. Use the existing `deferRender` and `api.units.renderSpectrum` only for the large fixture, preserving the Time click, exact 20 bins and `5999.000s` assertion. Keep the small fixture's full mount and the existing five-second timeout. Limit the diff to this test file. Record the measured duration and release the shared runner to Trin before TQC-4.1 retries. (*Owner: Neo | Level: L1 | Trace: STORY-VIA-CLEANUP-1 AC3–4 and Morpheus recovery design in CHAT at 18:05:05 | Verification: bobp make test-js passes with the original timeout and both large and small fixture assertions, with baseline timeout and passing timings recorded*)

## Sprint Playwright and DOM Coverage Integration

**Goal** — Put Playwright in VIA's test inventory, track which requirements and indexed page elements have passing assertion evidence, and pilot attributable Chromium JavaScript execution.

**Tier and branch** — Tier 1 integration on `main`. [Stories](agents/cypher/PLAYWRIGHT_COVERAGE_STORIES.md) · [Architecture](agents/morpheus/PLAYWRIGHT_COVERAGE_PLAN.md) · [SDLC](docs/SDLC.md)

**Sprint constraints** — Keep existing pytest and Vitest identities, behavior and default workflow. Use runner for test ownership and source language for production grouping. Use one test inventory, source element index and typed evidence model. Run the existing local Playwright and installed Chromium with project Python. Serialize browser runs sharing port 18765 or the /tmp database as well as runs using the shared build log. Prior sprint work stays on its existing board entries. The previous npm audit blocker remains separate from this design and mandatory closeout audits still apply.

### Phase 0: SDLC and plan review

- [x] **PWC-0.1:** Check the platform and governance prerequisites with Tank and record Smith's story/design approvals and Switch's design gate. (*Owner: Mouse | Level: L1 | Trace: sprint Stage 0 and SDLC §§5–6 | Verification: inspect docs/SDLC.md and the 19:30:53 through 19:33:09 reviews in agents/CHAT.md*)
- [x] **PWC-0.2:** Review execution sequence, story traceability, runner safety and gated verification for Phases 0–2. (*Owner: Morpheus | Level: L1 | Trace: approved Playwright plan and PLAN rubric | Verification: record the PLAN rubric and explicit verdict in agents/CHAT.md*)
- [x] **PWC-0.3:** Review Phases 3–14 for sequencing, story traceability, evidence retention, runner safety and gated verification. (*Owner: Morpheus | Level: L1 | Trace: approved Playwright plan and PLAN rubric | Verification: record the PLAN rubric and explicit verdict for Phases 3–14 in agents/CHAT.md before starting Phase 3*)

### Phase 1: Runner ownership migration and coexistence

**Dependencies and acceptance** — PWC-0.2 approval. A fresh, upgraded or repeatedly initialized database preserves the global test ID key, existing IDs, synthetic symbol row IDs and existing edges. An import affects its runner only. Same-language records of another runner survive and stay out of current Vitest counts, outcome, efficiency and overlap. Existing report payload and language filters remain compatible. This slice keeps existing selection and artifact rules. Playwright launch, reporter, partial-run rules and UI follow later.

- [x] **PWC-1.1:** Add the next migration for ownership on `test_runs` and synthetic test symbols in `via/db/schema.py` and `via/db/store.py`. Backfill JS-family as Vitest and Python or legacy unspecified as pytest. Preserve the global test ID key, symbol row IDs and edges. Add explicit runner scopes for deletion and counts, keep existing language readers and reject cross-runner ID claims. Create indexes after columns exist on legacy databases. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-1 AC2 and architecture first implementation slice items 1–2 | Verification: bobp make test FILE=tests/unit/test_coverage_import_language.py proves real v9 upgrade, fresh and repeated init, preserved IDs/links and collision rejection*)
- [x] **PWC-1.2:** Carry runner through both existing importer transactions, shrink check and synthetic symbol insertion, and scope test-side adapter, report, store and web API metrics by runner. Keep existing report payload and production grouping by language. Prove a same-language record and edge from another runner survive Vitest refresh without entering its metrics. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-1 AC2 and architecture first implementation slice items 2–3 | Verification: bobp make test for test_coverage_import_language.py, test_coverage_phase3_invariants.py, test_coverage_import_js.py, test_coverage_language_filters.py, test_coverage_report_unified.py and test_coverage_report_golden.py*)

### Phase 2: Runner ownership gates

**Dependencies and acceptance** — PWC-1.1 and PWC-1.2 complete. Clear these gates before ingesting Playwright rows.

- [x] **PWC-2.1:** Verify runner ownership and isolation independently, including transaction rollback, pre-migration data and same-language survival with unchanged legacy metrics. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-PW-1 AC2 and first-slice regression proof | Verification: execute or audit first-slice focused commands and record explicit QA verdict and unchanged report golden*)
- [x] **PWC-2.2:** Review runner migration and import transactions for safe ownership, bounded mutation and rollback. (*Owner: Switch | Level: L1 | Trace: security design gate 2b and SDLC §§5–6 | Verification: inspect migrated IDs, atomic import changes, rejected cross-runner claims and applicable security checks, then post phase verdict*)
- [x] **PWC-2.3:** Review migration and coexistence against the approved design and confirm the existing query/report contract. (*Owner: Morpheus | Level: L2 | Trace: architecture first implementation slice and SDLC §6 | Verification: review diff and PWC-2.1/PWC-2.2 evidence and record explicit verdict*)

### Phase 3: Playwright result import

**Dependencies and acceptance** — PWC-0.3 plan approval and PWC-2.3 implementation approval. One complete Chromium run makes 35 ordinary test rows. Only a validated complete capture replaces the full inventory, and complete captures with test failures are useful. Filtered, sharded or interrupted results retain a separate selection/status alongside the last full capture. Invalid bundles and setup failures leave stored rows and evidence intact.

- [x] **PWC-3.1:** Import bounded Playwright JSON results into the shared inventory. Validate project-relative spec paths, full title path, project and repeat identity, native attempts/outcomes, expected and flaky status, duration sum and result digest. Keep raw attachments, browser content and logs out of the payload; cap record sizes and reject invalid fields before writes. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-1 AC1–4 | Verification: bobp make test FILE=tests/unit/test_playwright_results.py using real reporter-format fixtures including failure, retry, repeat, path rejection and missing browser*)
- [x] **PWC-3.2:** Implement atomic complete and partial capture handling. Preserve the full-scope results on filtered, sharded, interrupted or rejected runs and expose freshness and selection. Reuse stable synthetic test symbols for result-only cases. Replace only owned measured edges on refresh and ensure existing non-execution relation kinds are preserved or replayed in the same transaction. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-1 AC1–4 | Verification: bobp make test FILE=tests/unit/test_playwright_results.py for complete replacement, partial isolation, rollback, stable IDs, other runner and typed edge preservation*)

### Phase 4: Playwright result import gates

**Dependencies and acceptance** — PWC-3.1 and PWC-3.2 complete. Use the preceding work's acceptance criteria and verify 35 rows, outcomes and durations, rejected or partial isolation, existing-runner and typed-edge preservation.

- [x] **PWC-4.1:** Verify one real reporter capture imports 35 logical cases, then verify rejected, partial and failed run behavior and typed evidence retention. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-PW-1 AC1–4 and SDLC §6 | Verification: capture with bobp make test-e2e E2E_ARGS=--reporter=json under the existing project Python, import the resulting JSON into a scratch index, run the importer fixtures, and post an explicit QA verdict*)
- [x] **PWC-4.2:** Review the new data, execution and mutation boundaries in the preceding changes against the approved threat model. (*Owner: Switch | Level: L2 | Trace: STORY-VIA-PW-1 AC1–4 and SDLC §6 | Verification: Inspect affected trust boundaries, run applicable SDLC security checks and record phase verdict with SAST scope*)
- [x] **PWC-4.3:** Review design alignment, regression preservation and the independently verified acceptance for the preceding changes. (*Owner: Morpheus | Level: L2 | Trace: STORY-VIA-PW-1 AC1–4 and SDLC §6 | Verification: Review final diff and QA and security evidence, then post explicit approval or findings*)

### Phase 5: Shared runner report and opt-in collection

**Dependencies and acceptance** — PWC-4.3 approves the prior slice. Runner filtering controls result counts and time. Code unavailable is distinct from a measured zero; result-only cases stay outside code flags and overlap. Runner scope and validated result digest control history comparisons. Show latest partial, failed-setup or unavailable capture status beside the last complete inventory. Use authoritative repeat indexes for repeated selections and reject ambiguous capture identity without replacing complete results. Default collection and the standalone E2E entry point keep working.

- [x] **PWC-5.1:** Expose runner, Playwright outcomes, attempt summaries and availability in existing report rows, runner filters and history. Scope and version comparisons with runner scope and result digest while retaining legacy runs. Use escaped bounded display fields. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-1 AC5–6 | Verification: bobp make test FILE=tests/unit/test_coverage_report_unified.py and bobp make test-js, including result-only metrics, historical digest and incompatible-scope cases*)
- [x] **PWC-5.2:** Add explicit Playwright collection to via coverage run using the existing local installation and project Python. Keep import, report, index and query free of subprocess launches. Distinguish unavailable Chromium, server setup and test failure, and keep bounded diagnostics. Review command and environment handling with Tank. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-1 AC5–6 | Verification: bobp make test FILE=tests/unit/test_coverage_run_matrix.py and bobp make test-e2e with existing project Python, plus one normal explicit Chromium capture and default-path checks*)

### Phase 6: Shared runner report and opt-in collection gates

**Dependencies and acceptance** — PWC-5.1 and PWC-5.2 complete. Use the preceding work's acceptance criteria and verify runner result/report/history behavior, safe opt-in process, standalone and default collection.

- [x] **PWC-6.1:** Verify the preceding implementation against its story criteria and record evidence for failure, unavailable and existing-data behavior. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-PW-1 AC5–6 and SDLC §6 | Verification: Inspect the implementation task commands and linked artifacts, exercise unmet story criteria and post an explicit QA verdict*)
- [x] **PWC-6.2:** Review the new data, execution and mutation boundaries in the preceding changes against the approved threat model. (*Owner: Switch | Level: L2 | Trace: STORY-VIA-PW-1 AC5–6 and SDLC §6 | Verification: Inspect affected trust boundaries, run applicable SDLC security checks and record phase verdict with SAST scope*)
- [x] **PWC-6.3:** Review design alignment, regression preservation and the independently verified acceptance for the preceding changes. (*Owner: Morpheus | Level: L2 | Trace: STORY-VIA-PW-1 AC5–6 and SDLC §6 | Verification: Review final diff and QA and security evidence, then post explicit approval or findings*)

### Phase 7: Typed requirement assertion evidence

**Dependencies and acceptance** — PWC-6.3 approves the prior slice. One requirement record can reference distinct static and browser assertions. Report Missing test, Not run, Failed and Verified with stale and flaky states. A whole-test outcome leaves assertion targets unverified for failing or partial data unless a specific assertion outcome is available.

- [x] **PWC-7.1:** Add a single typed test evidence association for requirement and later element targets. Retain assertion site, evidence source, run or attempt and stale target context. Verify refresh/reindex preserve related evidence or replay it atomically from durable identities. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-2 AC1–3 | Verification: bobp make test FILE=tests/unit/test_playwright_evidence.py for stable identities, refresh/reindex retention, stale revisions and no duplicate assertions*)
- [x] **PWC-7.2:** Map the scoped Query Run markup/result, report keyboard filter and focus ring requirements to existing tests and display their verification status and navigable test links. Keep requirement totals deduplicated when static and browser evidence both apply. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-PW-2 AC1–3 | Verification: bobp make test FILE=tests/unit/test_coverage_report_unified.py and bobp make test-js for all statuses, scoped inventory and static/browser rollup*)

### Phase 8: Typed requirement assertion evidence gates

**Dependencies and acceptance** — PWC-7.1 and PWC-7.2 complete. Use the preceding work's acceptance criteria and verify single requirement identity, typed evidence, freshness and status, refresh resilience.

- [x] **PWC-8.1:** Verify the preceding implementation against its story criteria and record evidence for failure, unavailable and existing-data behavior. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-PW-2 AC1–3 and SDLC §6 | Verification: Inspect the implementation task commands and linked artifacts, exercise unmet story criteria and post an explicit QA verdict*)
- [x] **PWC-8.2:** Review the new data, execution and mutation boundaries in the preceding changes against the approved threat model. (*Owner: Switch | Level: L2 | Trace: STORY-VIA-PW-2 AC1–3 and SDLC §6 | Verification: Inspect affected trust boundaries, run applicable SDLC security checks and record phase verdict with SAST scope*)
- [x] **PWC-8.3:** Review design alignment, regression preservation and the independently verified acceptance for the preceding changes. (*Owner: Morpheus | Level: L2 | Trace: STORY-VIA-PW-2 AC1–3 and SDLC §6 | Verification: Review final diff and QA and security evidence, then post explicit approval or findings*)

### Phase 9: Indexed HTML and asserted DOM coverage

**Dependencies and acceptance** — PWC-8.3 approves the prior slice. Derive eligible occurrences from indexed report HTML and the embedded web-app template, including controls without a test. Count distinct source occurrences in the numerator and denominator. Show uncovered, measured-zero, empty or unavailable states and separate unmapped, stale and interaction evidence.

- [x] **PWC-9.1:** Index HTML elements with IDs or classes plus semantic controls and landmarks from the owned sources without executing templates. Use document-scoped occurrence identity and navigable spans, with class tokens for lookup. Map tested static and runtime targets only when scope and revision establish a unique source occurrence. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-3 AC1–4 | Verification: bobp make test FILE=tests/unit/test_html_element_index.py for owned templates, repeated classes, source positions, scope and no execution*)
- [x] **PWC-9.2:** Report asserted DOM coverage and a controls-only view from the existing typed evidence model. Credit only passing current assertions, deduplicate repeated instances and static/browser evidence, show uncovered and unmapped occurrences, and preserve separate requirement totals. Accept optional evidence adapters only if they satisfy the common evidence contract. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-3 AC1–4 | Verification: bobp make test FILE=tests/unit/test_playwright_evidence.py and bobp make test-js for unnamed controls, repeated instances, passive presence, clicks, stale/ambiguous evidence and available-state distinctions*)

### Phase 10: Indexed HTML and asserted DOM coverage gates

**Dependencies and acceptance** — PWC-9.1 and PWC-9.2 complete. Use the preceding work's acceptance criteria and verify source denominator and occurrence identity, proper assertion credit, ambiguous/unavailable display, passive parser safety.

- [x] **PWC-10.1:** Verify the preceding implementation against its story criteria and record evidence for failure, unavailable and existing-data behavior. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-PW-3 AC1–4 and SDLC §6 | Verification: Inspect the implementation task commands and linked artifacts, exercise unmet story criteria and post an explicit QA verdict*)
- [x] **PWC-10.2:** Review the new data, execution and mutation boundaries in the preceding changes against the approved threat model. (*Owner: Switch | Level: L2 | Trace: STORY-VIA-PW-3 AC1–4 and SDLC §6 | Verification: Inspect affected trust boundaries, run applicable SDLC security checks and record phase verdict with SAST scope*)
- [x] **PWC-10.3:** Review design alignment, regression preservation and the independently verified acceptance for the preceding changes. (*Owner: Morpheus | Level: L2 | Trace: STORY-VIA-PW-3 AC1–4 and SDLC §6 | Verification: Review final diff and QA and security evidence, then post explicit approval or findings*)

### Phase 11: Measured Chromium JavaScript pilot

**Dependencies and acceptance** — PWC-10.3 approves the prior slice. An opt-in real Query case links to verified local JavaScript symbols and an unrelated control inherits none. Coexisting Vitest links never double count an aggregate production symbol. Unverified, third-party and standalone inline assets stay unavailable, and measured zero is observable.

- [x] **PWC-11.1:** Collect per-test Chromium JavaScript ranges from before navigation, retain needed navigation captures, and use existing JavaScript range semantics with exact local source identity. Preserve zero-count nested ranges, associate verified symbols only to the collecting test, and keep result-only and measured-zero states distinct. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-4 AC1–3 | Verification: bobp make test FILE=tests/unit/test_playwright_browser_coverage.py for navigation, nested zero ranges and third-party, stale and inline asset rejection*)
- [x] **PWC-11.2:** Exercise the real Query pilot and unrelated control with a shared Vitest-covered production symbol. Confirm standard covered-by query and report drill-down and de-duplicated aggregate grouping. Keep the pilot opt-in. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-PW-4 AC1–3 | Verification: bobp make test-e2e with the Query pilot/control and project Python, plus an ordinary covered-by query and report link check*)

### Phase 12: Measured Chromium JavaScript pilot gates

**Dependencies and acceptance** — PWC-11.1 and PWC-11.2 complete. Use the preceding work's acceptance criteria and verify exact mapped local assets, independent contexts through navigation, shared runner symbol rollup and excluded sources.

- [x] **PWC-12.1:** Verify the preceding implementation against its story criteria and record evidence for failure, unavailable and existing-data behavior. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-PW-4 AC1–3 and SDLC §6 | Verification: Inspect the implementation task commands and linked artifacts, exercise unmet story criteria and post an explicit QA verdict*)
- [x] **PWC-12.2:** Review the new data, execution and mutation boundaries in the preceding changes against the approved threat model. (*Owner: Switch | Level: L2 | Trace: STORY-VIA-PW-4 AC1–3 and SDLC §6 | Verification: Inspect affected trust boundaries, run applicable SDLC security checks and record phase verdict with SAST scope*)
- [x] **PWC-12.3:** Review design alignment, regression preservation and the independently verified acceptance for the preceding changes. (*Owner: Morpheus | Level: L2 | Trace: STORY-VIA-PW-4 AC1–3 and SDLC §6 | Verification: Review final diff and QA and security evidence, then post explicit approval or findings*)

### Phase 13: Closeout verification

**Dependencies and acceptance** — PWC-12.3 approves. Apply SDLC closeout using current evidence, including the integrated 3,395-row report, and resolve applicable mandatory gate failures. Tank owns the shared Make runner. Documentation review and acceptance can proceed in parallel against the existing report without using the runner. Verify user acceptance for the shared test, requirement, DOM and pilot interfaces.

**PWC-13.1 blocker** — Both required dependency audits failed. npm reports high-severity `parse5` through `jsdom` (GHSA-wp8c-jm64-5g84). The Python audit reports `docutils==0.23` through Twine and `readme-renderer` (CVE-2026-144963 and CVE-2026-144966). The integrated native suites, security, lint, distribution/Twine and static conformance checks passed. Complete PWC-DEP.1 before the conformance recheck. [Tank’s conformance evidence](agents/tank/PWC_SDLC_CONFORMANCE.md)

- [ ] **PWC-13.1:** Verify current-tree SDLC conformance and outstanding executable gates. (*Owner: Tank | Level: L2 | Trace: sprint closeout and SDLC §§5–6,10 | Verification: devops sdlc-check documents current Python, JavaScript, browser, dependency, security, package, hook and ignore evidence*)
- [x] **PWC-13.2:** Groom docs and evidence links for the integrated behavior, data constraints and migration, and review the SDLC artifact rubric and mirrors. (*Owner: Oracle | Level: L1 | Trace: sprint closeout and SDLC §§5–6,10 | Verification: Inspect docs, mirrors and evidence links and publish rubric verdict*)
- [x] **PWC-13.3:** Verify the end-to-end maintainer workflow with the Trin reports, covering all four stories and their empty, unavailable, missing and failure states. (*Owner: Smith | Level: L2 | Trace: sprint closeout and SDLC §§5–6,10 | Verification: Inspect current report, source navigation and ordinary query links; post explicit user test verdict*)

#### Dependency audit remediation

- [ ] **PWC-DEP.1:** Resolve the confirmed `jsdom`/`parse5` and Twine/`readme-renderer`/`docutils` audit findings using the smallest durable development-dependency changes. Update the relevant manifests and npm lockfile, verify the resolved versions on development install and preserve pytest, Vitest, Playwright, report and package-check behavior. Record the resolved versions, compatibility and checks, then release the shared runner to Tank for PWC-13.1. Work locally with no commit or publication. (*Owner: Switch | Level: L2 | Trace: PWC-13.1 and agents/tank/PWC_SDLC_CONFORMANCE.md | Verification: bobp make security-scan-npm, bobp make security-scan-python, bobp make test-js, affected Python/runner and Playwright smoke checks, and bobp make dist with Twine*)

### Coverage domain model correction

[Common coverage architecture](agents/morpheus/UNIFIED_COVERAGE_ARCH.md)

**Goal and acceptance** — Deliver one Coverage section and one existing test table backed by one typed target and evidence model. Execution symbols, DOM assertions and requirement assertions use shared identities, filtering and test links with a meaningful denominator for each kind. Code coverage defaults to distinct indexed production symbols and a common calculation for Python, Vitest and Chromium. Language and runner filter the same model. Use the same scoped symbol sets for breadth, efficiency and overlap where comparable capture exists, retain branch data as diagnostics, and distinguish partial, unavailable, empty and measured zero. Keep old databases, reports and history readable. Scope or version comparisons when the new metrics cannot compare to old ones. Preserve prior sprint verification and the independent PWC-13.1 audit findings. Every modern report section uses the same selected test cohort and source scope. Test Pyramid (coverage breadth distribution), Duration / Symbols Covered, Before vs After trends and drill-down must default to all eligible runners and use the shared projection, with language and runner applied only as filters. Use no Python-primary fallback in the modern view. Use polymorphism at the boundaries: runner/language producers implement a common adapter protocol consumed by generic metrics, and target kinds may provide their evidence policy through a common protocol. Modern metric policy has no dispatch on runner or language.

#### Implementation

- [x] **PWC-CM.1:** Implement the shared scoped target and evidence projection and use it for default symbol coverage, breadth, efficiency and overlap, and supply the projected data for Test Pyramid, Duration / Symbols Covered, Before vs After and every modern report section. Use polymorphic adapters to normalize runner- and language-specific evidence at the edges for runner- and language-independent metrics. Allow polymorphic target-kind evidence policies. Use the same selected cohort and source scope throughout, with no Python-primary fallback. Deduplicate symbol identity across runners, preserve comparable peer eligibility, and prevent unavailable or result-only observations from supplying measured credit. Keep Python branch diagnostics and preserve distinct DOM and requirement denominators and evidence policies. (*Owner: Neo | Level: L3 | Trace: user correction and STORY-VIA-PW-1 through PW-4 | Verification: bobp make test for tests/unit/test_coverage_report_unified.py, tests/unit/test_coverage_breadth.py and tests/unit/test_playwright_evidence.py with shared-symbol, comparable-scope, mixed-capture and unavailable/partial/zero regression proof*)
- [x] **PWC-CM.2:** Use the shared projection for one Coverage section, with target-kind, Runner and source-language selection, and keep one test table with stable evidence links. Show Test Pyramid, Duration / Symbols Covered, Before vs After and all other modern sections from the same default all-runners projection, honoring the same cohort and source filters without a Python-primary fallback. Preserve historical payloads and version or scope new comparisons. Remove separate visible coverage metric paths made redundant by the common projection. (*Owner: Neo | Level: L3 | Trace: unified coverage architecture §5, user correction and STORY-VIA-PW-1 AC5, PW-2 AC1–3, PW-3 AC2–4 | Verification: bobp make test FILE=tests/unit/test_coverage_report_golden.py and bobp make test-js for one section/table, filters, drill-down, freshness and legacy/current comparison states*)

#### Independent verification and review

**Recovery verification** — Preserve the first integrated capture. Finish targeted regression checks on accepting missing or line-only Python capture and requiring definition of all script lookup IDs, including the two generated coverage IDs. Verify the accompanying presentation corrections before transferring the shared runner from Neo to Trin. Then run one clean integrated capture and inspect the native pytest, Vitest and Chromium outcomes as well as the resulting HTML.

- [x] **PWC-CM.3:** Verify the shared calculations and actual integrated report. Prove one symbol shared by Vitest and Chromium counts once, comparable code peers use one metric policy, and each target kind keeps its own denominator and evidence links. Independently cross-check Test Pyramid, Duration / Symbols Covered, Before vs After and all modern sections against the same projected cohort and source scope under the default and changed filters, with no Python-primary fallback. Record availability, partial, measured zero and legacy comparison behavior. (*Owner: Trin | Level: L3 | Trace: unified coverage architecture acceptance checks 5–6, user correction, all Playwright and DOM stories | Verification: bobp make via with coverage run --playwright-js --source via and explicit report output, inspect native results and use focused regression checks and legacy/current report comparisons*)
- [x] **PWC-CM.4:** Review common projection and report boundaries for safe scope joins, escaped display fields, source freshness and isolation of measured from asserted evidence. (*Owner: Switch | Level: L2 | Trace: user correction and SDLC §§5–6 | Verification: review final diff, run applicable Bandit and JavaScript SAST, and post explicit security verdict*)
- [x] **PWC-CM.5:** Review architecture against the accepted common model. Verify the common runner/language input adapter protocol keeps parsing at the edges, and any target-kind policy is polymorphic. Confirm modern metrics never dispatch their policy by runner or language, code metrics derive from shared scoped sets, DOM and requirements have meaningful typed denominators, and legacy/history paths and branch diagnostics are preserved. (*Owner: Morpheus | Level: L2 | Trace: user correction and SDLC §6 | Verification: inspect model and report call paths and PWC-CM.3 and PWC-CM.4 evidence, then record review verdict*)

#### User acceptance

- [x] **PWC-CM.6:** Verify one Coverage section and one test table in the integrated report. Use target-kind, Runner and source filters, open links to the same test rows, and verify Test Pyramid, Duration / Symbols Covered, Before vs After and the rest of the modern report all default to all eligible runners and honor the same selected cohort and source scope. Verify visible scope, partial, unavailable and measured-zero states and honest legacy comparisons. (*Owner: Smith | Level: L2 | Trace: user correction and STORY-VIA-PW-1 through PW-4 | Verification: inspect integrated native and focused report evidence and post explicit user acceptance verdict*)

#### Documentation consistency

- [x] **PWC-CM.7:** Update `docs/specs/test_coverage.md` to match the implemented common projection. Correct the scope and denominator for modern breadth, the symbol-based audit and overlap rules, and eligibility for cross-runner peers with comparable source scope. Retain labeled native branch diagnostics and legacy history behavior. This work may run alongside QA using existing evidence and requires no code changes or shared Make runner. (*Owner: Oracle | Level: L1 | Trace: user correction and unified coverage architecture §§3–5 | Verification: inspect the current projection, generated HTML and spec language for consistency, and record an explicit documentation verdict*)

### Phase 14: Retrospective, local launch and archive

**Dependencies and acceptance** — PWC-13.1 through PWC-13.3 pass and the coverage domain model correction clears PWC-CM.3 through PWC-CM.7. Record local completion and archive the relevant work without overwriting earlier sprints.

- [ ] **PWC-14.1:** Record the retrospective and complexity tally, reconcile the board and route remaining backlog ideas. (*Owner: Mouse | Level: L1 | Trace: sprint closeout and SDLC §§5–6,10 | Verification: Match task evidence and record one retrospective action in agents/mouse/sprint_log.md and CHAT*)
- [ ] **PWC-14.2:** Record local product completion with outcomes and approved deferrals. (*Owner: Cypher | Level: L1 | Trace: sprint closeout and SDLC §§5–6,10 | Verification: Post pm launch verdict in CHAT following user release authorization rules*)
- [ ] **PWC-14.3:** Archive sprint chat following local completion and link the evidence. (*Owner: Oracle | Level: L1 | Trace: sprint closeout and SDLC §§5–6,10 | Verification: bobp chat-report --moniker PLAYWRIGHT_DOM_COVERAGE generates the sprint archive and diagram*)

## Sprint Coverage Inputs

**Goal** — Import test coverage and results from standard files the project's own test run produced (coverage.py SQLite or JSON with per-test contexts, JUnit XML) instead of depending on VIA running the tests, and say what is missing and how to produce it on every surface that shows coverage.

**Status** — CLOSED 2026-12-23; archive agents/chat_archive/CHAT_COVERAGE_INPUTS.md; no release.

**Tier and branch** — Tier 2 on `main`; commits only on explicit user authorization. [Story and architecture](docs/sprints/USER_STORIES_COVERAGE_INPUTS.md) · [SDLC](docs/SDLC.md)

**Sprint constraints** — Per-test attribution only (no Cobertura or LCOV). `via coverage run` stays an optional convenience. No new third-party dependency. Guidance wording lives only in `via/commands/coverage_inputs.py`. Unreviewed phase-1 implementation already exists in the working tree (`coverage_inputs.py`, `coverage.py`, `tests/unit/test_coverage_inputs.py`); CIN-1.1 adopts it and Phase 2 gates it. This board stays in legacy single-file form because earlier sprint work on it is still open. Serialize browser runs sharing port 18765; the open npm/pip audit blocker (PWC-DEP.1, TQC-5.1) is separate and mandatory closeout audits still apply.

### Phase 0: Gate and plan review

- [x] **CIN-0.1:** Confirm `docs/SDLC.md` exists and the Stage 0 prerequisites hold, and record that the story and architecture document is registered. (*Owner: Mouse | Level: L1 | Trace: sprint Stage 0 and SDLC §§5–6 | Verification: inspect docs/SDLC.md and post the confirmation in agents/CHAT.md*)
- [x] **CIN-0.2:** Review the story and architecture document, and the wording of the existing Missing/Note guidance, for clarity and tone (Gates 1 and 2). (*Owner: Smith | Level: L1 | Trace: STORY-VIA-CIN-2 AC1–5 | Verification: record explicit verdict and any wording changes in agents/CHAT.md*)
- [x] **CIN-0.3:** Review phase sequencing, story traceability and the security surface of the plan with the already-written importer in view. (*Owner: Morpheus | Level: L1 | Trace: PLAN rubric and approved story document | Verification: record the PLAN rubric and explicit verdict in agents/CHAT.md before Phase 3*)

### Phase 1: Adopt and harden the standard-file importer

**Dependencies and acceptance** — CIN-0.2 and CIN-0.3 approved. Existing behavior: content-detected `.coverage` or JSON, `--junit PATH`, candidate discovery, blocking and non-blocking guidance, bounded and DTD-free XML parsing. Any wording changes from CIN-0.2 are applied. Known gaps found by Neo are fixed or recorded.

- [x] **CIN-1.1:** Adopt the uncommitted importer: review it against STORY-VIA-CIN-1 and CIN-2 AC1–3, fill test gaps (symlink, oversize, DTD, malformed, unmatched-id, content-vs-extension detection), apply Smith's wording fixes W1–W6 (agents/smith/state.md "CIN-0.2 Gate 1/2"; one test asserting each), apply Morpheus's security findings S1–S4 (agents/morpheus/CIN_PLAN_REVIEW.md; S1 UTF-16 DOCTYPE/ENTITY bypass of the byte regex, using an expat handler or encoding rejection with UTF-16 LE/BE and billion-laughs tests; S2 explicit --junit and coverage paths must reach the symlink check unresolved; S3 route the is_json_file sniff through the O_NOFOLLOW/O_NONBLOCK regular-file gate and state the SQLite residual risk; S4 filter classname parts with no separator, NUL or empty segment), and align `import-contexts --help`. Ship wording and security fixes as separate commits if committed. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-CIN-1 AC1–4, STORY-VIA-CIN-2 AC1–3 and AC5 | Verification: bobp make test FILE=tests/unit/test_coverage_inputs.py ARGS="-k 'coverage or junit'" plus the other touched test files passes with a test per W1–W6 and S1–S4, and bobp make lint is clean for the touched files*)

### Phase 2: Importer gates

**Dependencies and acceptance** — CIN-1.1 complete. CIN-2.3 also decides, from Trin's CIN-2.1 evidence, whether a rerun of import without JUnit results should keep earlier test runs or warn that it wipes them, and records the decision for CIN-1.2.

- [x] **CIN-2.1:** Run acceptance on the importer, including a real end-to-end on a throwaway pytest project run with `--cov-context=test --junitxml`, plus each missing-input case (no file, no contexts, no JUnit, tests without a coverage context). (*Owner: Trin | Level: L3 | Trace: STORY-VIA-CIN-1 AC1–3, STORY-VIA-CIN-2 AC2–3 | Verification: record commands, real-run row counts and an explicit QA verdict in agents/CHAT.md*)
- [x] **CIN-2.2:** Review the new untrusted XML and JSON parsing surface (Gate 5a): entity and DTD handling, size and path caps, symlink refusal, error leakage. (*Owner: Switch | Level: L2 | Trace: sprint security surface and SDLC §5 | Verification: run bobp make security-scan and record findings and an explicit verdict in agents/CHAT.md*)
- [x] **CIN-2.3:** Review the importer code against the module boundary and the approved architecture. (*Owner: Morpheus | Level: L2 | Trace: architecture section of the story document | Verification: review the diff and CIN-2.1 and CIN-2.2 evidence and record an explicit verdict*)

### Phase 2a: Complete per-test contexts (Trin finding F1)

**Dependencies and acceptance** — CIN-2.1 through CIN-2.3 pass, including Switch's CIN-2.2 verdict; CIN-1.3 verifies CIN-1.2 before Phase 3. coverage.py's default sysmon core silently drops some per-test contexts (Trin's default run kept 2 of 4; `COVERAGE_CORE=ctrace` kept all 4). CIN-4.3 reviews this change with the surface changes.

- [x] **CIN-1.2:** Prevent silent partial context sets and harden two inputs. (a) Fix lines, docs text and `import-contexts --help` tell users to set `COVERAGE_CORE=ctrace`. (b) Import validates its input: tests in the results that ran (not skipped) but have no per-test coverage context produce `Missing: per-test coverage for N of the M tests in the results`, with Why and Fix lines and no percentage; VIA does not judge coverage, so there is no id-mismatch or percentage warning. (c) `via coverage run` always pins COVERAGE_CORE=ctrace unless it is already set; the project requires Python 3.15 or later, so there are no version conditionals. (d) A test for each, plus the rerun-without-JUnit decision from CIN-2.3. (e) CIN-S5: ASCII-only digit line keys of at most 9 characters, so `int()` cannot raise on "²" or a 5000-digit key, with regression tests. (f) CIN-S6: cap JUnit element count or lower the byte cap so 8 MB of tiny elements cannot use about 250 MB, with a test. Details in agents/switch/state.md. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CIN-2 AC1 and AC3, STORY-VIA-CIN-1 AC4, Trin finding F1, Switch findings CIN-S5 and CIN-S6 | Verification: bobp make test FILE=tests/unit/test_coverage_inputs.py with a test for each of (a) to (f), existing coverage tests pass, and bobp make lint is clean for the touched files*)
- [x] **CIN-1.3:** Verify CIN-1.2: the unit tests for (a) to (d), the CIN-S5 and CIN-S6 regression tests, and a real end-to-end on Python 3.15 with the default coverage core (expect the Missing count of tests without a context) and with `COVERAGE_CORE=ctrace` (full context set), and confirm `via coverage run` sets the core. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-CIN-2 AC1 and AC3, Trin CIN-2.1 finding F1, CIN-S5 and CIN-S6 | Verification: bobp make test FILE=tests/unit/test_coverage_inputs.py plus the other touched test files, the two real-run results with context counts, and an explicit QA verdict in agents/CHAT.md*)

### Phase 3: Guidance on report and web surfaces

**Dependencies and acceptance** — CIN-2.1 through CIN-2.3, CIN-1.2 and CIN-1.3 pass. `via coverage report` and the web coverage API and UI empty state show the same Missing/Note guidance, rendered from `coverage_inputs.MissingInput`, when per-test data or results are absent. Existing report output and golden data are unchanged when inputs are complete.

- [x] **CIN-3.1:** Surface the guidance in `via coverage report` when there is no coverage data, no per-test contexts or no results. Add one shared function in `coverage_inputs` that returns the missing-input list from index state (no covered-by edges, no test runs), with Fix text ending in the `via coverage import-contexts` step, so the CLI import, report and web differ only in input. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CIN-2 AC4 | Verification: bobp make test FILE=tests/unit for the report path shows each guidance case and an unchanged report when inputs are complete*)
- [x] **CIN-3.2:** Return the guidance as `missing_inputs` from the web coverage API and render it in the existing coverage empty state without a new endpoint. Use the shared builder from CIN-3.1; add `MissingInput.to_dict()` carrying the fields and the pre-rendered `text`, and have the UI set `textContent` (no innerHTML) without re-implementing labels in JavaScript. (*Owner: Neo | Level: L3 | Trace: STORY-VIA-CIN-2 AC4–5 | Verification: bobp make test for the handler and the Vitest and Playwright coverage empty-state cases; the payload is byte-identical to the golden when inputs are complete, and `missing_inputs` is omitted or [] only when nothing is missing, with both asserted*)

### Phase 4: Surface gates

**Dependencies and acceptance** — CIN-3.1 and CIN-3.2 complete. Escape guidance text in the UI; no new endpoint or untrusted input path.

- [x] **CIN-4.1:** Verify report and web empty states and the unchanged complete-input output, in a browser for the web surface. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-CIN-2 AC4 | Verification: run the focused Python, Vitest and Chromium checks and record an explicit QA verdict*)
- [x] **CIN-4.2:** Review the web payload and UI rendering of guidance for escaping and information exposure (Gate 5a). Also recheck the CIN-S5 and CIN-S6 patches: ASCII-digit line keys of at most 9 characters, and the MAX_JUNIT_MARKUP cap of 1,500,000 '<' characters applied before parsing. (*Owner: Switch | Level: L1 | Trace: sprint security surface and SDLC §5 | Verification: inspect the API field and DOM insertion, run bobp make security-scan and record an explicit verdict*)
- [x] **CIN-4.3:** Review report and web changes for one source of guidance wording and no duplicated logic. (*Owner: Morpheus | Level: L2 | Trace: architecture section of the story document | Verification: review the diff and CIN-4.1 and CIN-4.2 evidence and record an explicit verdict*)

### Phase 5: Documentation

**Dependencies and acceptance** — Phase 4 passes. Docs describe only the implemented behavior: accepted files and how to produce them, the optional status of `via coverage run`, the guidance messages, and the removed dependence on running tests.

- [x] **CIN-5.1:** Update `docs/specs/test_coverage.md`, `docs/USER_GUIDE.md` and `CHANGELOG.md` and confirm `import-contexts --help` matches. (*Owner: Oracle | Level: L2 | Trace: STORY-VIA-CIN-3 AC1 | Verification: each documented command and message is checked against actual output and recorded with a doc rubric verdict in agents/CHAT.md*)

### Phase 6: Conformance and acceptance

**Dependencies and acceptance** — Phases 0 through 5 pass.

- [x] **CIN-6.1:** Run SDLC conformance. (*Owner: Tank | Level: L1 | Trace: SDLC §§5–6,10 | Verification: devops sdlc-check verdict with the audit evidence in agents/CHAT.md*)
- [x] **CIN-6.2:** Run the SDLC doc rubric and mirror check. (*Owner: Oracle | Level: L1 | Trace: SDLC §§5–6,10 | Verification: rubric verdict in agents/CHAT.md*)
- [x] **CIN-6.3:** Run final acceptance as a user without VIA-run tests: import a project's own coverage and JUnit files and read each missing-input message. (*Owner: Smith | Level: L2 | Trace: STORY-VIA-CIN-1 and CIN-2 | Verification: user test verdict in agents/CHAT.md*)
### Phase 7: Retrospective, launch and archive

**Dependencies and acceptance** — CIN-6.1 through CIN-6.3 pass.

- [x] **CIN-6.4:** Record the retrospective and sprint log with the complexity tally. (*Owner: Mouse | Level: L1 | Trace: sprint closeout | Verification: match task evidence in agents/mouse/sprint_log.md and CHAT*)
- [x] **CIN-6.5:** Record local product completion with outcomes and deferrals, without a release operation unless the user authorizes it. (*Owner: Cypher | Level: L1 | Trace: sprint closeout | Verification: pm launch verdict in CHAT*)
- [x] **CIN-6.6:** Archive sprint chat and link the result. (*Owner: Oracle | Level: L1 | Trace: sprint closeout | Verification: bobp chat-report --moniker COVERAGE_INPUTS generates the archive and diagram*)

```bobp-handoff
{
  "version": 1,
  "loops": {
    "CIN-IMPORTER": {
      "kind": "impl"
    },
    "CIN-SURFACES": {
      "kind": "impl"
    },
    "TQC-FIRST-SLICE": {
      "kind": "refactor"
    },
    "TQC-FOLLOWUP-SLICE": {
      "kind": "refactor"
    },
    "TQC-HISTOGRAM-FIX": {
      "kind": "fix"
    },
    "PWC-OWNERSHIP": {
      "kind": "impl"
    },
    "PWC-RESULTS": {
      "kind": "impl"
    },
    "PWC-RUNNER-UX": {
      "kind": "impl"
    },
    "PWC-REQUIREMENTS": {
      "kind": "impl"
    },
    "PWC-DOM": {
      "kind": "impl"
    },
    "PWC-CHROMIUM": {
      "kind": "impl"
    },
    "PWC-COMMON-COVERAGE": {
      "kind": "impl"
    },
    "CAP-IMPL": {
      "kind": "impl"
    },
    "CAP-REMOVE": {
      "kind": "impl"
    },
    "UT-IMPL": {
      "kind": "impl"
    }
  },
  "tasks": {
    "TQC-0.1": {
      "loop": null,
      "step": "standalone",
      "output": "SDLC and design gate evidence",
      "next": "TQC-0.2 plan review"
    },
    "TQC-0.2": {
      "loop": null,
      "step": "standalone",
      "output": "PLAN rubric and verdict",
      "next": "TQC-1.1 through TQC-1.3 implementation"
    },
    "TQC-1.1": {
      "loop": "TQC-FIRST-SLICE",
      "step": "1 - parser test refactor",
      "output": "Parser boundary change, pre/post timings and scale evidence",
      "next": "TQC-1.2 MCP fixture scope"
    },
    "TQC-1.2": {
      "loop": "TQC-FIRST-SLICE",
      "step": "1 - MCP fixture change",
      "output": "One-key fixture pass-through and child attribution controls",
      "next": "TQC-1.3 capture fixture, then TQC-2.1 QA"
    },
    "TQC-1.3": {
      "loop": "TQC-FIRST-SLICE",
      "step": "1 - capture fixture refactor",
      "output": "Grouped capture with exact assertions and measured savings",
      "next": "TQC-2.1 QA"
    },
    "TQC-2.1": {
      "loop": "TQC-FIRST-SLICE",
      "step": "2 - QA",
      "output": "Parser, child attribution and grouped capture verdicts",
      "next": "TQC-2.2 security review"
    },
    "TQC-2.2": {
      "loop": "TQC-FIRST-SLICE",
      "step": "3 - security review",
      "output": "Scoped security verdict",
      "next": "TQC-2.3 code review"
    },
    "TQC-2.3": {
      "loop": "TQC-FIRST-SLICE",
      "step": "4 - code review",
      "output": "First-slice code review verdict",
      "next": "TQC-3.1 and TQC-3.2 snapshot candidates"
    },
    "TQC-3.1": {
      "loop": "TQC-FOLLOWUP-SLICE",
      "step": "1 - watcher snapshot candidate",
      "output": "Watcher consolidation or evidenced retention",
      "next": "TQC-3.2 MCP snapshot candidate"
    },
    "TQC-3.2": {
      "loop": "TQC-FOLLOWUP-SLICE",
      "step": "1 - MCP completed snapshot candidate",
      "output": "Four-to-one mapping or evidenced retention, unchanged SDK session and schema comparator, and exact child attribution",
      "next": "TQC-4.1 QA"
    },
    "TQC-4.0": {
      "loop": "TQC-HISTOGRAM-FIX",
      "step": "implementation after reproduced failure and approved recovery design",
      "output": "Scoped histogram fixture fix, preserved assertions, Vitest results and runner release",
      "next": "TQC-4.1 QA retry"
    },
    "TQC-4.1": {
      "loop": "TQC-FOLLOWUP-SLICE",
      "step": "2 - QA",
      "output": "Normal report, timing ledger, inventory and acceptance evidence",
      "next": "TQC-4.2 security review"
    },
    "TQC-4.2": {
      "loop": "TQC-FOLLOWUP-SLICE",
      "step": "3 - security review",
      "output": "Final scoped security verdict",
      "next": "TQC-4.3 code review"
    },
    "TQC-4.3": {
      "loop": "TQC-FOLLOWUP-SLICE",
      "step": "4 - code review",
      "output": "Final code review verdict",
      "next": "TQC-5.1 SDLC conformance"
    },
    "TQC-5.1": {
      "loop": null,
      "step": "standalone",
      "output": "SDLC conformance verdict",
      "next": "TQC-5.2 documentation evidence"
    },
    "TQC-5.2": {
      "loop": null,
      "step": "standalone",
      "output": "Documentation audit and rubric verdict",
      "next": "TQC-5.3 user acceptance"
    },
    "TQC-5.3": {
      "loop": null,
      "step": "standalone",
      "output": "Maintainer workflow acceptance verdict",
      "next": "TQC-6.1 retrospective"
    },
    "TQC-6.1": {
      "loop": null,
      "step": "standalone",
      "output": "Retro and sprint log",
      "next": "TQC-6.2 local launch"
    },
    "TQC-6.2": {
      "loop": null,
      "step": "standalone",
      "output": "Local launch decision",
      "next": "TQC-6.3 chat archive"
    },
    "TQC-6.3": {
      "loop": null,
      "step": "standalone",
      "output": "Sprint chat archive and diagram",
      "next": null
    },
    "PWC-0.1": {
      "loop": null,
      "step": "standalone",
      "output": "SDLC and design gate evidence",
      "next": "PWC-0.2 plan review"
    },
    "PWC-0.2": {
      "loop": null,
      "step": "standalone",
      "output": "PLAN rubric and verdict",
      "next": "PWC-1.1 and PWC-1.2 ownership implementation"
    },
    "PWC-0.3": {
      "loop": null,
      "step": "standalone",
      "output": "PLAN rubric and verdict for Phases 3\u201314",
      "next": "PWC-3.1 result import after PWC-2.3"
    },
    "PWC-1.1": {
      "loop": "PWC-OWNERSHIP",
      "step": "1 - storage migration",
      "output": "Backfilled runner ownership and stable identity evidence",
      "next": "PWC-1.2 refresh and metrics isolation"
    },
    "PWC-1.2": {
      "loop": "PWC-OWNERSHIP",
      "step": "1 - importer and reader isolation",
      "output": "Runner-scoped transactions and legacy report checks",
      "next": "PWC-2.1 QA"
    },
    "PWC-2.1": {
      "loop": "PWC-OWNERSHIP",
      "step": "2 - QA",
      "output": "Migration and coexistence verification",
      "next": "PWC-2.2 security review"
    },
    "PWC-2.2": {
      "loop": "PWC-OWNERSHIP",
      "step": "3 - security review",
      "output": "Ownership security verdict",
      "next": "PWC-2.3 code review"
    },
    "PWC-2.3": {
      "loop": "PWC-OWNERSHIP",
      "step": "4 - code review",
      "output": "Ownership implementation verdict",
      "next": "PWC-3.1 Playwright results ingestion"
    },
    "PWC-3.1": {
      "loop": "PWC-RESULTS",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for playwright result import",
      "next": "PWC-3.2 implementation"
    },
    "PWC-3.2": {
      "loop": "PWC-RESULTS",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for playwright result import",
      "next": "PWC-4.1 QA"
    },
    "PWC-4.1": {
      "loop": "PWC-RESULTS",
      "step": "2 - QA",
      "output": "Trin verdict for playwright result import",
      "next": "PWC-4.2 security review"
    },
    "PWC-4.2": {
      "loop": "PWC-RESULTS",
      "step": "3 - security review",
      "output": "Switch verdict for playwright result import",
      "next": "PWC-4.3 code review"
    },
    "PWC-4.3": {
      "loop": "PWC-RESULTS",
      "step": "4 - code review",
      "output": "Morpheus verdict for playwright result import",
      "next": "PWC-5.1 implementation"
    },
    "PWC-5.1": {
      "loop": "PWC-RUNNER-UX",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for shared runner report and opt-in collection",
      "next": "PWC-5.2 implementation"
    },
    "PWC-5.2": {
      "loop": "PWC-RUNNER-UX",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for shared runner report and opt-in collection",
      "next": "PWC-6.1 QA"
    },
    "PWC-6.1": {
      "loop": "PWC-RUNNER-UX",
      "step": "2 - QA",
      "output": "Trin verdict for shared runner report and opt-in collection",
      "next": "PWC-6.2 security review"
    },
    "PWC-6.2": {
      "loop": "PWC-RUNNER-UX",
      "step": "3 - security review",
      "output": "Switch verdict for shared runner report and opt-in collection",
      "next": "PWC-6.3 code review"
    },
    "PWC-6.3": {
      "loop": "PWC-RUNNER-UX",
      "step": "4 - code review",
      "output": "Morpheus verdict for shared runner report and opt-in collection",
      "next": "PWC-7.1 implementation"
    },
    "PWC-7.1": {
      "loop": "PWC-REQUIREMENTS",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for typed requirement assertion evidence",
      "next": "PWC-7.2 implementation"
    },
    "PWC-7.2": {
      "loop": "PWC-REQUIREMENTS",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for typed requirement assertion evidence",
      "next": "PWC-8.1 QA"
    },
    "PWC-8.1": {
      "loop": "PWC-REQUIREMENTS",
      "step": "2 - QA",
      "output": "Trin verdict for typed requirement assertion evidence",
      "next": "PWC-8.2 security review"
    },
    "PWC-8.2": {
      "loop": "PWC-REQUIREMENTS",
      "step": "3 - security review",
      "output": "Switch verdict for typed requirement assertion evidence",
      "next": "PWC-8.3 code review"
    },
    "PWC-8.3": {
      "loop": "PWC-REQUIREMENTS",
      "step": "4 - code review",
      "output": "Morpheus verdict for typed requirement assertion evidence",
      "next": "PWC-9.1 implementation"
    },
    "PWC-9.1": {
      "loop": "PWC-DOM",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for indexed html and asserted dom coverage",
      "next": "PWC-9.2 implementation"
    },
    "PWC-9.2": {
      "loop": "PWC-DOM",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for indexed html and asserted dom coverage",
      "next": "PWC-10.1 QA"
    },
    "PWC-10.1": {
      "loop": "PWC-DOM",
      "step": "2 - QA",
      "output": "Trin verdict for indexed html and asserted dom coverage",
      "next": "PWC-10.2 security review"
    },
    "PWC-10.2": {
      "loop": "PWC-DOM",
      "step": "3 - security review",
      "output": "Switch verdict for indexed html and asserted dom coverage",
      "next": "PWC-10.3 code review"
    },
    "PWC-10.3": {
      "loop": "PWC-DOM",
      "step": "4 - code review",
      "output": "Morpheus verdict for indexed html and asserted dom coverage",
      "next": "PWC-11.1 implementation"
    },
    "PWC-11.1": {
      "loop": "PWC-CHROMIUM",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for measured chromium javascript pilot",
      "next": "PWC-11.2 implementation"
    },
    "PWC-11.2": {
      "loop": "PWC-CHROMIUM",
      "step": "1 - implementation",
      "output": "Implementation and regression evidence for measured chromium javascript pilot",
      "next": "PWC-12.1 QA"
    },
    "PWC-12.1": {
      "loop": "PWC-CHROMIUM",
      "step": "2 - QA",
      "output": "Trin verdict for measured chromium javascript pilot",
      "next": "PWC-12.2 security review"
    },
    "PWC-12.2": {
      "loop": "PWC-CHROMIUM",
      "step": "3 - security review",
      "output": "Switch verdict for measured chromium javascript pilot",
      "next": "PWC-12.3 code review"
    },
    "PWC-12.3": {
      "loop": "PWC-CHROMIUM",
      "step": "4 - code review",
      "output": "Morpheus verdict for measured chromium javascript pilot",
      "next": "PWC-13.1 SDLC conformance"
    },
    "PWC-13.1": {
      "loop": null,
      "step": "standalone",
      "output": "Tank closeout verification evidence",
      "next": "PWC-13.2"
    },
    "PWC-DEP.1": {
      "loop": null,
      "step": "standalone",
      "output": "Durable development dependency changes, both passing audits, affected regression checks and runner release",
      "next": "PWC-13.1 Tank conformance recheck"
    },
    "PWC-13.2": {
      "loop": null,
      "step": "standalone",
      "output": "Oracle closeout verification evidence",
      "next": "PWC-13.3"
    },
    "PWC-13.3": {
      "loop": null,
      "step": "standalone",
      "output": "Smith closeout verification evidence",
      "next": "PWC-14.1 retrospective"
    },
    "PWC-14.1": {
      "loop": null,
      "step": "standalone",
      "output": "Mouse retrospective, local launch and archive evidence",
      "next": "PWC-14.2"
    },
    "PWC-14.2": {
      "loop": null,
      "step": "standalone",
      "output": "Cypher retrospective, local launch and archive evidence",
      "next": "PWC-14.3"
    },
    "PWC-14.3": {
      "loop": null,
      "step": "standalone",
      "output": "Oracle retrospective, local launch and archive evidence",
      "next": null
    },
    "PWC-CM.1": {
      "loop": "PWC-COMMON-COVERAGE",
      "step": "1 - shared projection and metrics",
      "output": "Shared typed coverage model and metric regression evidence",
      "next": "PWC-CM.2 report and history"
    },
    "PWC-CM.2": {
      "loop": "PWC-COMMON-COVERAGE",
      "step": "1 - report and history",
      "output": "One coverage section and test table with stable focus and comparison evidence",
      "next": "PWC-CM.3 QA"
    },
    "PWC-CM.3": {
      "loop": "PWC-COMMON-COVERAGE",
      "step": "2 - QA",
      "output": "Integrated report and independent metric QA verdict",
      "next": "PWC-CM.4 security review"
    },
    "PWC-CM.4": {
      "loop": "PWC-COMMON-COVERAGE",
      "step": "3 - security review",
      "output": "Coverage correction security verdict",
      "next": "PWC-CM.5 architecture review"
    },
    "PWC-CM.5": {
      "loop": "PWC-COMMON-COVERAGE",
      "step": "4 - architecture review",
      "output": "Common coverage model code and architecture verdict",
      "next": "PWC-CM.6 UX acceptance"
    },
    "PWC-CM.6": {
      "loop": "PWC-COMMON-COVERAGE",
      "step": "5 - UX acceptance",
      "output": "One coverage and test inventory UX verdict",
      "next": "PWC-14.1 after conformance and documentation"
    },
    "PWC-CM.7": {
      "loop": null,
      "step": "standalone",
      "output": "Coverage spec aligned with the current projection and documentation verdict",
      "next": "PWC-14.1 after conformance and acceptance"
    },
    "CIN-0.1": {
      "loop": null,
      "step": "standalone",
      "output": "SDLC gate confirmation",
      "next": "CIN-0.2 story review"
    },
    "CIN-0.2": {
      "loop": null,
      "step": "standalone",
      "output": "Smith Gate 1/2 verdict and wording changes",
      "next": "CIN-0.3 plan review"
    },
    "CIN-0.3": {
      "loop": null,
      "step": "standalone",
      "output": "PLAN rubric and verdict",
      "next": "CIN-1.1 implementation"
    },
    "CIN-1.1": {
      "loop": "CIN-IMPORTER",
      "step": "1 - implementation",
      "output": "Adopted importer, added tests, wording changes and test evidence",
      "next": "CIN-2.1 QA"
    },
    "CIN-2.1": {
      "loop": "CIN-IMPORTER",
      "step": "2 - QA",
      "output": "Real end-to-end and missing-input case verdict",
      "next": "CIN-2.2 security review"
    },
    "CIN-2.2": {
      "loop": "CIN-IMPORTER",
      "step": "3 - security review",
      "output": "XML and JSON parsing security verdict and scan result",
      "next": "CIN-2.3 code review"
    },
    "CIN-2.3": {
      "loop": "CIN-IMPORTER",
      "step": "4 - code review",
      "output": "Importer code review verdict",
      "next": "CIN-1.2 context completeness"
    },
    "CIN-1.2": {
      "loop": "CIN-IMPORTER",
      "step": "5 - follow-up implementation",
      "output": "Core guidance, Missing count of tests without context, run core setting, S5 and S6 fixes and tests for each",
      "next": "CIN-1.3 QA"
    },
    "CIN-1.3": {
      "loop": "CIN-IMPORTER",
      "step": "6 - QA",
      "output": "Unit, regression and real-run default/ctrace verdict",
      "next": "CIN-3.1 report guidance"
    },
    "CIN-3.1": {
      "loop": "CIN-SURFACES",
      "step": "1 - implementation",
      "output": "Report guidance implementation and test evidence",
      "next": "CIN-3.2 web guidance"
    },
    "CIN-3.2": {
      "loop": "CIN-SURFACES",
      "step": "1 - implementation",
      "output": "Web API and UI guidance implementation and test evidence",
      "next": "CIN-4.1 QA"
    },
    "CIN-4.1": {
      "loop": "CIN-SURFACES",
      "step": "2 - QA",
      "output": "Report and web empty-state verdict",
      "next": "CIN-4.2 security review"
    },
    "CIN-4.2": {
      "loop": "CIN-SURFACES",
      "step": "3 - security review",
      "output": "Web guidance exposure and escaping verdict",
      "next": "CIN-4.3 code review"
    },
    "CIN-4.3": {
      "loop": "CIN-SURFACES",
      "step": "4 - code review",
      "output": "Surface code review verdict",
      "next": "CIN-5.1 documentation"
    },
    "CIN-5.1": {
      "loop": null,
      "step": "standalone",
      "output": "Updated spec, user guide, changelog and help with rubric verdict",
      "next": "CIN-6.1 SDLC conformance"
    },
    "CIN-6.1": {
      "loop": null,
      "step": "standalone",
      "output": "Tank sdlc-check evidence",
      "next": "CIN-6.2"
    },
    "CIN-6.2": {
      "loop": null,
      "step": "standalone",
      "output": "Oracle rubric and mirror verdict",
      "next": "CIN-6.3"
    },
    "CIN-6.3": {
      "loop": null,
      "step": "standalone",
      "output": "Smith user test verdict",
      "next": "CIN-6.4 retrospective"
    },
    "CIN-6.4": {
      "loop": null,
      "step": "standalone",
      "output": "Retrospective and sprint log",
      "next": "CIN-6.5"
    },
    "CIN-6.5": {
      "loop": null,
      "step": "standalone",
      "output": "Cypher launch verdict",
      "next": "CIN-6.6"
    },
    "CIN-6.6": {
      "loop": null,
      "step": "standalone",
      "output": "Chat archive and diagram",
      "next": "BLD-1 build environment, after CIN closeout"
    },
    "BLD-1": {
      "loop": null,
      "step": "standalone",
      "output": "mise, Task and Makefile shim, per-target parity evidence and SDLC update",
      "next": "BKL-CAPTURE-1 story"
    },
    "BKL-CAPTURE-1": {
      "loop": null,
      "step": "standalone",
      "output": "Combined story and architecture for the capture setup, then Smith review",
      "next": "Planned as CAP-1.1"
    },
    "CAP-1.1": {
      "loop": "CAP-IMPL",
      "step": "1 - implementation",
      "output": "Install target and config reader with tests",
      "next": "CAP-1.2"
    },
    "CAP-1.2": {
      "loop": "CAP-IMPL",
      "step": "1 - implementation",
      "output": "Generated artifacts, Taskfile template and tests",
      "next": "CAP-1.4 security review"
    },
    "CAP-1.4": {
      "loop": "CAP-IMPL",
      "step": "2 - security review",
      "output": "Install writes and generated files verdict",
      "next": "CAP-2.1"
    },
    "CAP-2.1": {
      "loop": "CAP-REMOVE",
      "step": "1 - implementation",
      "output": "Wrapper, pins and roots hint removed with tests",
      "next": "CAP-2.2"
    },
    "CAP-2.2": {
      "loop": "CAP-REMOVE",
      "step": "1 - implementation",
      "output": "One import with all Missing/Note guidance",
      "next": "CAP-2.3 QA"
    },
    "CAP-2.3": {
      "loop": "CAP-REMOVE",
      "step": "2 - QA",
      "output": "Install verification and real end-to-end verdict",
      "next": "CAP-2.4 security review"
    },
    "CAP-2.4": {
      "loop": "CAP-REMOVE",
      "step": "3 - security review",
      "output": "Trust boundary verdict",
      "next": "CAP-2.5 code review"
    },
    "CAP-2.5": {
      "loop": "CAP-REMOVE",
      "step": "4 - code review",
      "output": "Final review verdict",
      "next": "CAP-3.1 documentation"
    },
    "CAP-3.1": {
      "loop": null,
      "step": "standalone",
      "output": "Updated spec section and changelog with rubric verdict",
      "next": "CAP-3.2"
    },
    "CAP-3.2": {
      "loop": null,
      "step": "standalone",
      "output": "Tank sdlc-check evidence",
      "next": "CAP-3.3"
    },
    "CAP-3.3": {
      "loop": null,
      "step": "standalone",
      "output": "Smith user test verdict",
      "next": "CAP-4.1"
    },
    "CAP-4.1": {
      "loop": null,
      "step": "standalone",
      "output": "Retrospective",
      "next": "CAP-4.2"
    },
    "CAP-4.2": {
      "loop": null,
      "step": "standalone",
      "output": "Chat archive and diagram",
      "next": null
    },
    "CAP-0.1": {
      "loop": null,
      "step": "standalone",
      "output": "Switch threat-model verdict",
      "next": "CAP-1.1 implementation"
    },
    "UT-1": {
      "loop": null,
      "step": "standalone",
      "output": "Combined story and architecture for unittest support",
      "next": "Planned as UT-0.1"
    },
    "UT-0.1": {
      "loop": null,
      "step": "standalone",
      "output": "Switch threat-model verdict",
      "next": "UT-1.1 implementation"
    },
    "UT-1.1": {
      "loop": "UT-IMPL",
      "step": "1 - implementation",
      "output": "Mapping, messages and tests",
      "next": "UT-1.2"
    },
    "UT-1.2": {
      "loop": "UT-IMPL",
      "step": "1 - implementation",
      "output": "Group row, rollup skip, label and tests",
      "next": "UT-1.3 QA"
    },
    "UT-1.3": {
      "loop": "UT-IMPL",
      "step": "2 - QA",
      "output": "Understudy pytest and unittest verdict",
      "next": "UT-1.4 security review"
    },
    "UT-1.4": {
      "loop": "UT-IMPL",
      "step": "3 - security review",
      "output": "Mapping and group id security verdict",
      "next": "UT-1.5 user test"
    },
    "UT-1.5": {
      "loop": "UT-IMPL",
      "step": "4 - user test",
      "output": "Group row and Note user verdict",
      "next": "UT-2.1 documentation"
    },
    "UT-2.1": {
      "loop": null,
      "step": "standalone",
      "output": "Spec subsection and changelog with rubric verdict",
      "next": "UT-2.2"
    },
    "UT-2.2": {
      "loop": null,
      "step": "standalone",
      "output": "Tank sdlc-check evidence",
      "next": "UT-2.3"
    },
    "UT-2.3": {
      "loop": null,
      "step": "standalone",
      "output": "Final review verdict",
      "next": "UT-3.1"
    },
    "UT-3.1": {
      "loop": null,
      "step": "standalone",
      "output": "Retrospective",
      "next": "UT-3.2"
    },
    "UT-3.2": {
      "loop": null,
      "step": "standalone",
      "output": "Chat archive and diagram",
      "next": null
    }
  }
}
```

## Ad-hoc: Build environment on mise and Task (BLD)

**Goal** — Move VIA's own build to mise (`mise.toml`) and Task (`Taskfile.yml`) behind a thin Makefile forwarding shim (build-env skill), keeping every `make <target>` and `bobp make <target>` identical in output and exit codes. Not part of Sprint Coverage Inputs and not started until it is closed out, because the Makefile is what `bobp make test` runs. Only Tank edits `docs/SDLC.md`. No commit without explicit user authorization.

- [x] **BLD-1:** Bootstrap mise, Task and the forwarding Makefile shim (`*devops bootstrap`), then update `docs/SDLC.md` (`*devops sdlc`). Keep the existing uv venv (`uv venv --seed --python $(PYTHON_VERSION) .venv`, Python 3.15); pin Python 3.15 and uv in `mise.toml`; decide with Tank whether installs move to `uv pip install`; installs only through the make and Task targets. Record every target's output and exit code before changing anything and compare after, including the security-scan targets, test, test-js, release and deploy-forgejo (without a real release or deploy). (*Owner: Tank | Level: L3 | Trace: user decision 2026-12-22, build-env skill, SDLC §§5–6 | Verification: per-target output and exit codes match the baseline, bobp make test passes, and docs/SDLC.md describes mise, Task and the shim*)
  - Follow-up: Tank edited tests/unit/test_coverage_run_matrix.py to read Taskfile.yml instead of the Makefile; Trin or Neo should review that change.

## Sprint Capture Setup (CAP)

**Status** — CLOSED 2026-12-23; archive agents/chat_archive/CHAT_CAPTURE_SETUP.md; no release.

**Goal** — `via install` writes one `[tool.via.coverage]` config, generated Vitest setup files and an included Taskfile, so VIA depends on no wrapper config or pins, and one import reads every input. [Story and architecture](docs/sprints/USER_STORIES_CAPTURE.md) (Tier 2; Smith story gate and Morpheus architecture approved, so there is no Phase 0). Commits only on explicit user authorization.

**Sprint constraints** — Dropping the pins makes the installed package the trust boundary. Install writes only where a file is missing, never overwrites owner edits, and regenerates only VIA-owned artifacts. `via coverage run` changes in a breaking way (CHANGELOG). Architecture-table IDs: CAP-1.1, 1.2, 2.1 and 2.2 are as written there; its gate row CAP-3.1 is split into the gate tasks below. Known limitation (D2): a Playwright report from a config without `projects[]` prints a Why/Fix Note; Morpheus's three deletions were applied. Follow-up for Cypher: AC5's "Vitest data absent" wording is loose (Smith, non-blocking); tighten it in the story.

### Phase 0: Design gate

- [x] **CAP-0.1:** Threat-model the architecture section of docs/sprints/USER_STORIES_CAPTURE.md before implementation: install writes, generated files, the Taskfile include and the installed package as the trust boundary. (*Owner: Switch | Level: L1 | Trace: SDLC §5 design gate 2b | Verification: run *sec threat and record findings and an explicit verdict in agents/CHAT.md*)

### Phase 1: Install target and generated artifacts

**Dependencies and acceptance** — CAP-0.1 approved.

- [x] **CAP-1.1:** Add the coverage install target and the config reader: `via/commands/install.py`, new `via/commands/capture_install.py` (writer, Taskfile include, `load_capture_config`, source seeding), with `tests/unit/test_capture_install.py`. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CAPTURE AC1, AC2, AC4, AC6 (including the atomic write and the exact Error and Note text) | Verification: bobp make test FILE=tests/unit/test_capture_install.py passes and lint is clean*)
- [x] **CAP-1.2:** Add the generated artifacts and the Task: `via/data/js/via_vitest_setup.mjs` and `via_v8_ranges.mjs` templates, the Taskfile template, delete `via/data/js/vitest.via.config.mjs`; confirm the Vitest flag names in the architecture section. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CAPTURE AC3 and AC5 | Verification: bobp make test for the new and existing JS tests including tests/js/v8-ranges.test.js; lint clean*)

### Phase 1a: Install gate

**Dependencies and acceptance** — CAP-1.1 and CAP-1.2 complete. Install verification and Taskfile idempotency are covered by CAP-2.3 and CAP-3.2.

- [x] **CAP-1.4:** Review the install writes and generated files: paths, symlinks, overwrite rules and the installed package as the trust boundary. (*Owner: Switch | Level: L2 | Trace: SDLC §5 Gate 5a | Verification: run bobp make security-scan and record findings and an explicit verdict*)

### Phase 2: Remove the wrapper path and unify the import

**Dependencies and acceptance** — Phase 1a passes.

- [x] **CAP-2.1:** Remove the wrapper path, pins and roots hint: `js_runner.py`, `coverage_js_import.py`, `coverage_run.py`, `coverage.py` help, `source_roots.py` harness basenames; delete `SHA256SUMS`, the pin test and the `js-pins` targets; update the listed tests; add one line to ADR-29-1 consequences in `docs/DECISIONS.md`. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CAPTURE AC8 | Verification: bobp make test for the touched test files and the full suite at the checkpoint; lint clean*)
- [x] **CAP-2.2:** Make the one import print every Missing/Note item for all languages, with Playwright and JS inputs reported through `MissingInput`. The importer reads `source` through `load_capture_config`, the CLI flag overrides it, and a Missing message appears when `source` is unseeded or the setup file is absent. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-CAPTURE AC7, AC2 at runtime and AC5 Missing text | Verification: bobp make test FILE for the import tests covers each missing-input case, the importer reading `source` through load_capture_config, the CLI flag override, the Missing message when `source` is unseeded, and the AC5 Missing text for an absent setup file*)

### Phase 2a: Removal and import gates

**Dependencies and acceptance** — CAP-2.1 and CAP-2.2 complete.

- [x] **CAP-2.3:** Verify install in a throwaway project (write-once, no overwrite of owner edits, regeneration of VIA-owned artifacts, source seeding), then run a real end-to-end there with pytest, Vitest and Playwright output plus each missing-input case, and confirm behaviour on the existing repo is unchanged. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-CAPTURE ACs | Verification: record commands, counts and an explicit QA verdict in agents/CHAT.md*)
- [x] **CAP-2.4:** Review the removal of the pins and wrapper: nothing weakens the trust boundary, and the importer still bounds untrusted JSON. (*Owner: Switch | Level: L2 | Trace: SDLC §5 Gate 5a | Verification: run bobp make security-scan and record findings and an explicit verdict*)
- [x] **CAP-2.5:** Final code and architecture review of the whole change. (*Owner: Morpheus | Level: L2 | Trace: architecture section | Verification: review the diff and the gate evidence and record an explicit verdict*)

### Phase 3: Documentation and conformance

**Dependencies and acceptance** — Phase 2a passes.

- [x] **CAP-3.1:** Update the "Files the project must produce" section of docs/specs/test_coverage.md in place (no new spec file) and add a CHANGELOG line for the breaking `via coverage run` change. (*Owner: Oracle | Level: L2 | Trace: STORY-VIA-CAPTURE documentation | Verification: each documented command and message is checked against actual output, with a doc rubric verdict in agents/CHAT.md*)
- [x] **CAP-3.2:** Run SDLC conformance, and check the Taskfile include for idempotency (repeated installs, an existing Taskfile.yml left untouched, the other-build cases). (*Owner: Tank | Level: L1 | Trace: SDLC §§5–6,10 | Verification: devops sdlc-check verdict with audit evidence in agents/CHAT.md*)
- [x] **CAP-3.3:** Run a user test as a project owner: install, run the Task, import, and read each message. (*Owner: Smith | Level: L2 | Trace: STORY-VIA-CAPTURE ACs | Verification: user test verdict in agents/CHAT.md*)

### Phase 4: Retrospective and archive

**Dependencies and acceptance** — Phase 3 passes.

- [x] **CAP-4.1:** Record a short retrospective in agents/mouse/sprint_log.md. (*Owner: Mouse | Level: L1 | Trace: sprint closeout | Verification: match task evidence and record the tally and one lesson*)
- [x] **CAP-4.2:** Archive sprint chat and link the result. (*Owner: Oracle | Level: L1 | Trace: sprint closeout | Verification: bobp chat-report --moniker CAPTURE_SETUP generates the archive and diagram*)

## Sprint Unittest Support (UT)

**Status** — CLOSED 2026-12-23; archive agents/chat_archive/CHAT_UNITTEST_SUPPORT.md; no release.

**Goal** — Support native Python `unittest` alongside pytest: map dotted contexts to file ids, and show one group row per `setUpClass` or `setUpModule` shared run. [Story and architecture](docs/sprints/USER_STORIES_UNITTEST.md) (Tier 2; Smith story gate and Morpheus architecture approved, so the design gate is only Switch's). Do not touch ../understudy's pyproject or Makefile (uncommitted pytest workaround); Trin reads its real files only. Commits only on explicit user authorization.

### Phase 0: Design gate

- [x] **UT-0.1:** Threat-model untrusted dotted names, group ids and store-derived paths in the architecture section. (*Owner: Switch | Level: L1 | Trace: SDLC §5 design gate 2b | Verification: run *sec threat and record findings and an explicit verdict in agents/CHAT.md*)

### Phase 1: unittest mapping and group row

**Dependencies and acceptance** — UT-0.1 approved.

- [x] **UT-1.1:** Map unittest dotted contexts and JUnit classnames to file ids, on both paths, with the input messages and the one store read at the top of `import_contexts`. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-UNITTEST AC1 and AC2 | Verification: bobp make test FILE=tests/unit/test_coverage_inputs.py and tests/unit/test_coverage_unittest.py pass (unique, ambiguous, unmatched and hostile names); lint clean*)
- [x] **UT-1.2:** Add the group row: route `|setup` lines of unittest `setUpClass` and `setUpModule` to one `[shared run]` row, mark it `group`, skip it in rollups, and reuse the members label and the no-measurable-run Note. (*Owner: Neo | Level: L2 | Trace: STORY-VIA-UNITTEST AC3 to AC6 | Verification: bobp make test for the import, report and rollup tests; members never hold group lines, pytest ids unchanged; lint clean*)

### Phase 1a: Gates

**Dependencies and acceptance** — UT-1.1 and UT-1.2 complete.

- [x] **UT-1.3:** Verify on ../understudy with a pytest run and a native `unittest discover -s tests/python` run, reading the real files only (no VIA-run tests), plus the unit cases. (*Owner: Trin | Level: L2 | Trace: STORY-VIA-UNITTEST AC1 to AC6 | Verification: record commands, group-row and member counts and an explicit QA verdict in agents/CHAT.md*)
- [x] **UT-1.4:** Review the dotted-name mapping, group ids and store-derived paths. (*Owner: Switch | Level: L2 | Trace: SDLC §5 Gate 5a | Verification: run bobp make security-scan and record findings and an explicit verdict*)
- [x] **UT-1.5:** User test of the group row and the no-measurable-run Note. (*Owner: Smith | Level: L2 | Trace: STORY-VIA-UNITTEST AC4 to AC6 | Verification: user test verdict in agents/CHAT.md*)

### Phase 2: Documentation and conformance

**Dependencies and acceptance** — Phase 1a passes.

- [x] **UT-2.1:** Add the short "unittest and shared runs" subsection to docs/specs/test_coverage.md in place (inputs, mapping, grouping, limits) and a CHANGELOG line. (*Owner: Oracle | Level: L2 | Trace: STORY-VIA-UNITTEST AC7 | Verification: each documented command and message is checked against actual output, with a doc rubric verdict in agents/CHAT.md*)
- [x] **UT-2.2:** Run SDLC conformance. (*Owner: Tank | Level: L1 | Trace: SDLC §§5–6,10 | Verification: devops sdlc-check verdict with audit evidence in agents/CHAT.md*)
- [x] **UT-2.3:** Final code and architecture review of the whole change. (*Owner: Morpheus | Level: L2 | Trace: architecture section | Verification: review the diff and the gate evidence and record an explicit verdict*)

### Phase 3: Retrospective and archive

**Dependencies and acceptance** — Phase 2 passes.

- [x] **UT-3.1:** Record a short retrospective in agents/mouse/sprint_log.md. (*Owner: Mouse | Level: L1 | Trace: sprint closeout | Verification: match task evidence and record the tally and one lesson*)
- [x] **UT-3.2:** Archive sprint chat and link the result. (*Owner: Oracle | Level: L1 | Trace: sprint closeout | Verification: bobp chat-report --moniker UNITTEST_SUPPORT generates the archive and diagram*)

## Backlog (unscheduled, not part of Sprint Coverage Inputs)

- [x] **BKL-CAPTURE-1:** Planned as Sprint Capture Setup (CAP-1.1 to CAP-4.2); see the story and architecture in docs/sprints/USER_STORIES_CAPTURE.md.

- [x] **UT-1:** Planned as Sprint Unittest Support (UT-0.1 to UT-3.2); see the story and architecture in docs/sprints/USER_STORIES_UNITTEST.md.

---

## Switch Condition Traceability (C1-C15)

| Cond | Carried by (implementation / test) | Verified at |
|---|---|---|
| C1 | 2.2 | 2.5 |
| C2 | 2.3 | 2.5 |
| C3 | 2.2 | 2.5 |
| C4 | 2.2 (env), 4.1 (report canary) | 2.5, 4.6 |
| C5 | 2.1 | 2.5 |
| C6 | 2.2 | 2.5 |
| C7 | 0.3 (baseline), 1.3 (store), 2.2 (cleanup) | 2.5 |
| C8 | 3.2 (loader), 4.1 (footer) | 3.4, 4.6 |
| C9 | 2.1 (9b), 3.2 (9a) | 2.5, 3.4 |
| C10 | 4.3 | 4.6 |
| C11 | 0.2b (existing `app.js` sinks), 4.1 (b,d), 4.3 (a,c,e), 5.2 (re-lint) | 4.6 |
| C12 | 2.1, 2.2, 3.2 | 2.5, 3.4 |
| C13 | 2.1, C.1 | 2.5, C.1 |
| C14 | 2.1, 2.2 | 2.5 |
| C15 | 4.1 | 4.6 |
| T-NOEXEC | 2.3 | 2.5 |
| C16 | 0.2a | 0.3 |
| C17 | 0.2a (builds `safe_write.py`), 2.2 (reuses) | 0.3 |
| C18 | 0.2a | 0.3 |
| C19 | 0.2a, 2.2a | 0.3, 2.5 |
| C20 | 0.2a, 2.2a | 0.3, 2.5 |
| C21 | 2.2a (validator), 3.2 (importer re-validation) | 2.5, 3.4 |
| C22 | 2.2a | 2.5 |
| C23 | 2.2a | 2.5 |
| C24 | 0.2a (builds `safe_display.py`), 1.0, 2.2a | 0.3, 1.4a, 2.5 |
| C25 | 2.2a | 2.5 |
| C26 | 1.0, 5.2 | 1.4a, 5.4 |

### Switch hand-off items 9-11 (plan section 5; added by ADR-29-9/-10)

| Item | Subject | Carried by (implementation / test) | Verified at |
|---|---|---|---|
| 9 | Phase 0 pending diff incl. `discover_source_packages` / `--source auto` | 0.2a, 0.3 | 0.3 |
| 10 | Source roots: `validate_source_root()` (C9 extension) for discovered and user roots; `VIA_JS_ROOTS` env only (C5); importer re-applies roots; `.via/js/roots.json` via C8 loader; `--source` as `--cov=<value>` argv; **`.via/coveragerc` generation** (fallback mode) | 0.2a (Python roots, rc generation), 2.2a (JS roots, roots.json, `VIA_JS_ROOTS`), 2.3 (flag parsing), 3.2 (importer re-apply via C8/C9a) | 0.3 (rc, Python roots), 2.5 (JS roots, env, roots.json), 3.4 (importer) |
| 11 | Parser routing: no new dependency; `Parse warnings` output bounded and escaped | 1.0 | 2.5 (no Switch gate exists in Phase 1) |

---

## Prior Sprints (Completed)
- **Sprint 28:** CLOSED & LAUNCHED (2026-11-24) — GitHub Actions CI + `pip-audit`/`npm audit` scan targets, Ruff complexity to zero and `node_modules/` untracked, Coverage UI Efficiency empty-state + legend contrast, `docs/DOMAIN.md`. Board archived: `agents/mouse/SPRINT_28_TASKS.md`; stories: `docs/sprints/USER_STORIES_SPRINT28.md`.
- **Sprint 27 (Phase 1 & Phase 2):** CLOSED & LAUNCHED (2026-11-24, commit `676952f`) — per-test coverage capture, D3 zoomable-icicle intensity heatmap (LOC sizing, outliers, leaf drill-down), efficiency table + imported-module coverage & `mocks_only` signal, `docs/SDLC.md`, `via-index 0.1.0` live on PyPI. Archive: `agents/chat_archive/CHAT_SPRINT_27.md`.
- **Sprint 26:** CLOSED (2026-07-01) — CLI/executor registries, CTE query optimization, polymorphic relationship hierarchy (`blast`).
