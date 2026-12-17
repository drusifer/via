# Sprint 29 Security Design Gate (`*sec threat`)

**Author**: Switch | **Date**: 2026-12-15 | **Inputs**: `agents/morpheus/SPRINT29_PLAN.md` (ADR-29-1..8, section 5), `agents/cypher/SPRINT29_USER_STORIES.md`, `via/commands/coverage.py`, `via/commands/coverage_report.py`, `via/web/api/coverage.py`
**Verdict: APPROVE WITH CONDITIONS.** No design blocker. Nine conditions (C1-C9) must be written into the named tasks as acceptance criteria. Security re-gates stay at Tasks 2.5 and 3.4, and a new gate runs at Task 4.3.

## 1. Trust model (put this in README/`--help`, Task 6.1)

- `via coverage run` is **code execution of the project under analysis**: pytest imports `conftest.py`, plugins and tests; Vitest loads `vitest.config.*`, `setupFiles`, plugins and tests. via does not sandbox any of this. Run it only on code you would be willing to run with `pytest` or `npx vitest`.
- Everything under `.via/`, `.coverage*` and the Vitest output is **produced by that code**, so it is untrusted input to via's importer and report even though via wrote the directory.
- `index`, `query`, `serve`, `import-contexts`, and `report` on an existing DB never execute project code. Only `coverage run` does. Pin this with a test (see T-NOEXEC).
- The generated HTML report is a data artifact. Its content derives from project strings and must be safe to open and share.

## 2. Findings

Severity scale: High (blocks release if unmitigated), Medium (required before Phase gate), Low (fix or document).

| ID | Area | Severity | Finding | Required mitigation | Test carrier |
|---|---|---|---|---|---|
| F1 | Spawn: `npx` / auto-install | **High** | `npx vitest` without `--no-install` can fetch and run an arbitrary registry package (typosquat, dependency confusion). The plan already forbids it; the rule must be enforced, not just stated. | C1: resolve `node_modules/.bin/vitest` only, via `os.path.realpath` inside `<root>/node_modules`; never `npx`, `npm install`, `npm exec`, `corepack`. Never run a network-touching command. The Fix line only *prints* `npm install`. | Task 2.2: unit test asserts the argv's first element is `node` + resolved `.bin` target (or the `.bin` path), and the module contains no `npx`/`npm` spawn (patch `subprocess.run`, assert argv). `node_missing` fixture proves nothing is spawned. |
| F2 | Spawn: argv / `shell` | Medium | Existing code already uses argv lists and no `shell=True` (verified in `coverage.py`). New risk: `--js-arg` and pytest `--` passthrough values could be option-injected (`--js-arg --config=/tmp/evil.mjs`, `--reporter=./x.js`, `--root`, `--dir`) overriding the wrapper config, which silently disables or redirects the setup file and output dir. | C2: always `shell=False`, list argv. Wrapper args come **after** `--config <wrapper>` and via's own flags; reject (error, exit `EXIT_ERROR`) any `--js-arg` that is `--config`, `-c`, `--root`, `-r`, `--dir`, `--outputFile`, `--reporter`, `--setupFiles`, `--pool`, `--isolate`, `--coverage*` (prefix match, `=` or space form), since these defeat ADR-29-1. Pytest passthrough stays pytest-only; document that it is passed verbatim and that `-p`/`-c`/`--rootdir` are the user's own power (same trust as running pytest). Stringify values (no `Path` surprises); no `str.format` or f-string into a shell. | Task 2.3: parametrized test of denied js-args and `--js-arg=--bail` allowed; assert `subprocess.run` called with a list and `shell` absent/False. |
| F3 | Spawn: timeout, output bounds | Medium | Vitest can hang (watch mode, open handle) or flood output. `vitest` with no `run` subcommand enters **watch mode** on a TTY. | C3: argv is exactly `[node_bin, vitest_bin, "run", "--config", wrapper, ...]`; set `CI=1` equivalent not required, but `run` is mandatory. Bounded timeout (default 600 s, `--js-timeout` optional, overridable by env `VIA_JS_TIMEOUT`); on timeout kill the process group, print a notice, treat as run error, continue Python. Child stdout/stderr inherit the terminal (as pytest does today) and are not captured in memory, so no unbounded buffer. | Task 2.2: fake vitest script that sleeps; assert kill within timeout and clean degradation. |
| F4 | Env leakage | Low | Child inherits full env (including secrets such as tokens). This equals running pytest/vitest manually, so it is accepted. The risk is via **adding** env or echoing it into artifacts/report. | C4: add only `VIA_JS_OUT` (absolute `.via/js` path). Do not copy `os.environ` into any artifact, the HTML report, the footer, or logs; the footer lists tool versions only. Do not forward `NODE_OPTIONS` modifications (setting `--require`/`--import` there would be injection in via's own name). Document that env is inherited. | Task 2.2: assert env passed equals `os.environ` plus `VIA_JS_OUT` only. Task 4.1: grep report payload for a canary env var value. |
| F5 | Generated config: injection via path | **High** | The wrapper `.mjs` embeds the absolute path to the user's config. A path containing `"`, `\`, newline, `${`, or backtick breaks out of the string literal and yields code execution in the generator's name (project directory names are user/attacker influenced, e.g. a cloned repo path). | C5: never string-interpolate paths into JS source. Emit the path via `json.dumps()` (valid JS string literal) and import it with `pathToFileURL`. Preferably pass paths by **environment variable** (`VIA_USER_CONFIG`, `VIA_JS_OUT`) and have a static wrapper that reads `process.env`, so the generated file has zero variable content. Prefer the static-template route. | Task 2.1: fixture project whose directory name contains `"`, `'`, `$(…)`, backtick, `${x}`, space and unicode; capture still works and no side-effect file is created. |
| F6 | Generated artifacts: integrity and modes | Medium | Files under `.via/js/` are written by via then executed by node. A pre-existing `.via/js/` with attacker-planted symlinks (e.g. `vitest.via.config.mjs -> ~/.bashrc` or `cov -> /etc`) turns "write fresh" into an arbitrary file overwrite. A repo can ship `.via/` content. | C6: before each run, `lstat` `.via` and `.via/js`; refuse (error) if either is a symlink or not owned by the current user or is outside the root after `realpath`. Delete only regular files/dirs inside `.via/js/` with `os.unlink`/`shutil.rmtree` on a verified real dir (never `rmtree` following links). Write setup and wrapper via `open(..., 'xb')` after unlink (`O_EXCL|O_NOFOLLOW`), mode 0600/0700 dir. Copy setup from package data every run (never reuse an existing file). `cov/` per-worker files created by the child are untrusted (see F8). | Task 2.2: tests with `.via/js` as symlink to tmp dir, and `.via/js/vitest.via.config.mjs` as symlink to a victim file; assert refusal and victim untouched. |
| F7 | Deletion scope | Medium | Plan: cleanup limited to `.via/js/` and `.coverage*`. Existing code does `glob(root/.coverage*)` then `os.remove`, which follows nothing (remove deletes the link) but the glob also matches `.coverage-foo` dirs (error) and any name beginning `.coverage.`. Per-language `delete_test_symbols` could, if the language filter is dropped, wipe Python tests. | C7: delete only files matching `^\.coverage(\..+)?$` that are regular files or links (`os.remove`, never `rmtree`), directly in root. `delete_test_symbols(language)` is parameterised SQL with `symbol_type='test' AND language=?`; never callable with `None` meaning "all" from the JS path. | Task 1.3: injected non-test symbols and other-language rows survive; `language=None` raises for the JS path. Task 2.2: `.coverage-dir/` untouched. |
| F8 | Untrusted JSON: size, schema, caps | **High** | `.via/js/cov/*.json`, `results.json` and (existing) `test_runs.json` are written by project code. The current importer does `json.loads(read_text())` with no limits and indexes `run['status']` directly (KeyError, type confusion). Hostile or crashed-worker files: gigabyte files (memory DoS), deeply nested JSON (recursion), huge line arrays, NaN/Infinity, non-string keys, partial writes. | C8: shared hardened loader `load_untrusted_json(path, max_bytes)`: `lstat` regular-file only (no symlinks), size cap (default 16 MiB per file, 256 MiB aggregate, 5,000 files), reject `NaN`/`Infinity` via `parse_constant`, catch `ValueError`/`RecursionError`. Strict schema validation: `test_id` is str <= 1024 chars with no control characters and no NUL; `status` in `{pass, fail, skip, todo}`; `lines` is `dict[str, list[int]]` where each int is `1 <= n <= 10_000_000` (bool rejected), per-test cap 200,000 lines and 5,000 files, duration finite float >= 0. Malformed or partial file: skip that file, count and report "N worker files ignored: <reason>" in the terminal and report footer; never crash the pipeline or half-import (single transaction; validate all before clearing the language). Apply the same loader to `test_runs.json`. | Task 3.2 (and 3.4 re-gate): corpus tests for oversize, truncated, nested depth 10k, NaN, wrong types, 1e9 line numbers, duplicate ids, 100k-test file. Assert DB unchanged on a rejected bundle. |
| F9 | Path traversal / symlinks in coverage paths | **High** | Keys in `lines` are paths named by untrusted JSON. `..`, absolute paths, Windows drive and UNC paths, NUL bytes, backslashes, and symlinks pointing outside root would make `_link_covered_symbols` read and parse arbitrary files (information disclosure via symbol names and parse errors, and tree-sitter DoS on huge files) and link phantom symbols. Note existing `_resolve_under_root` is `realpath` + `commonpath`, which is correct but is applied after the path is formed; it does not reject absolute paths up front (`os.path.join(root, "/etc/passwd")` yields `/etc/passwd`, then rejected by commonpath: OK), and it does not bound file size. | C9a: validate with a pure function before any filesystem touch: reject empty, NUL, backslash, leading `/`, drive letter (`^[A-Za-z]:`), `//`, any `..` or `.` segment, length > 4096. Then `_resolve_under_root`, then require `os.path.isfile`, extension in the supported set, `st_size` <= 5 MiB (skip with count otherwise), and exclude `node_modules`, `.via`, `.git`. Normalise to POSIX relative from the realpath, so the stored key equals the symbols form. C9b: setup file also records only paths whose realpath is inside root (defence in depth; the importer never trusts it). | Task 3.2: parametrized hostile-path cases incl. symlink-to-outside (created in tmp), asserted to produce zero edges and zero reads outside root (patch `open`). Task 2.1: setup-file test for out-of-root `file://` URL (e.g. an imported sibling package) being dropped. |
| F10 | HTML embedding: `</script>` breakout | **High** | `render_test_quality_html` does `json.dumps(payload).replace('</', '<\\/')` then `str.replace('__REPORT_DATA__')`. `</` is covered, but `<!--` followed by `<script` inside the JSON enters the HTML "script data double escaped" state, after which the real `</script>` is swallowed and the report breaks or parses attacker markup following it. U+2028/2029 are valid in modern JS strings but should not be relied on. Also `ensure_ascii` default is on, so non-ASCII is already `\u` escaped: good. Test titles and file paths are now attacker-controlled by JS authors (and `describe`/`it.each` titles are runtime-expanded). | C10: replace `<`, `>`, `&`, U+2028, U+2029 in the dumped JSON with `<`, `>`, `&`, ` `, ` ` (valid inside JSON strings, so output stays parse-identical). Keep a single `str.replace` on a sentinel that cannot occur in the data after escaping. | Task 4.3 (html tests) plus Task 1.1 golden: payload with test titles `</script><img src=x onerror=alert(1)>`, `<!--<script>`, `-->`, ` `, `"`, `\`, backtick, `${x}`; parse the HTML with an HTML parser, assert exactly one data script, that `JSON.parse` of its text round-trips to the payload, and no extra elements. |
| F11 | HTML rendering: XSS in DOM sinks | **High** | The template builds DOM with `innerHTML` in 16 places, protected by `esc()` (escapes `& < > " '`). New fields (`lang`, JS titles, suite paths with ` > `, file paths, `reason`, `tool_version`, banner text, `#2` suffixes, `languages[].reason` carrying stderr-derived text from the failed run) are all project-controlled. `esc` is safe for element and quoted-attribute contexts only. Any sink using unquoted attributes, `href`/`src`/`on*`, `location.hash`, `style`, or template-literal-built selectors is a gap. The new URL-hash filter persistence (Task 4.3) is a **new source**: `location.hash` flows into state. | C11: (a) every new interpolation in `innerHTML` goes through `esc()` or is built with `textContent`/`setAttribute`; (b) `lang` is validated against an allow-list (`python`, `javascript`) at payload build time in Python and again in JS before use as a class name or data attribute; (c) the hash value is parsed against the same allow-list, anything else falls back to All, never inserted into the DOM; (d) the "not run" `reason` is a closed enum plus a sanitized detail (strip control chars, cap 200 chars, no raw stderr); (e) no `eval`, `Function`, `document.write`, `javascript:` URLs; test ids are never put into `href`. | Task 4.3: Playwright E2E fixture with hostile test titles, path names and a hostile `#hash`; assert `window.__pwn` never set, no element with `onerror`, titles visible as literal text. Static test: scan template for new `innerHTML` interpolations not wrapped in `esc(` (lint-style unit test over `_HTML_TEMPLATE`). |
| F12 | Temp files and partial-write races | Low | Per-worker `cov/<pid>.json` and `results.json` are written by node in a shared project dir. PID names can collide across runs or be pre-created by an attacker as symlinks. Python never uses `tempfile.mktemp`. | C12: fresh run starts from an emptied `.via/js/cov` (F6 rules); the setup file writes `<pid>-<random>.json.tmp` then `rename`; importer ignores `*.tmp` and files not matching `^[0-9]+-[0-9a-f]+\.json$`. Any via-side temp uses `tempfile.mkstemp`/`TemporaryDirectory`, never predictable names in `/tmp`. | Task 2.1/3.2: tmp-file and non-matching-name files ignored. |
| F13 | Supply chain | Medium | No new Python deps. `@jridgewell/trace-mapping` is transitive via `@vitest/coverage-v8`, and the source-map branch is "defensive" per the plan; the setup file `import`s it, so a missing or substituted copy is an arbitrary-code path inside the test process (already trusted). Risk is via **auto-fix** behaviour and version drift. | C13: never auto-install (the Fix line is text only). Resolve trace-mapping with `createRequire` from the project root, lazily only when a script carries `sourceMapURL`. Keep `security-scan-npm` and `security-scan-python` as closeout gates (Task C.1 already lists them); run `npm audit` after any lockfile change. The packaged `.mjs` setup file ships with a content hash test (hash recorded in the unit test) so unreviewed changes to the executed helper fail CI. Add `via/data/js/*` to `pyproject` package data only, and reject any release where the wheel's copy differs from the repo copy. | Task 2.1: hash-pin test and "no `child_process`, `net`, `http`, `fs.write` outside `VIA_JS_OUT`" static grep over the setup file. Task C.1: scans green. |
| F14 | Wrapper semantics and config merge | Low | The wrapper executes the user's config first (`import()`), then overrides `setupFiles`, `reporters`, `pool`. A hostile user config can disable the setup file; this only degrades data (cannot escalate). If the user's config is function-style it is already running arbitrary code. | Accept. Mitigation C14: after the run, if no worker artifact appeared but tests ran per `results.json`, report "capture produced no data" rather than "0 coverage". Treat per-test data as untrusted *content*, not as proof. | Task 2.1/2.2 test with a config that overrides `setupFiles`. |
| F15 | Info disclosure in report | Low | Absolute paths (`VIA_USER_CONFIG`, `.via/js` path, node binary path) and stderr can leak the username/home layout into a report that gets shared. | C15: the report and footer use project-relative paths only; tool versions only (no install paths). Terminal output may show absolute paths. | Task 4.1 test: report contains no `str(root)` or `$HOME`. |

## 3. Items checked and found acceptable

- Existing spawns in `via/commands/coverage.py` (lines 342, 354) use argv lists, `cwd=root`, no `shell`; `sys.executable` is used for Python, so no PATH lookup for Python. No change needed. (Phase 0 review will confirm for the pending diff.)
- `esc()` covers `& < > " '` (template line 1518); backtick is not escaped but is only dangerous in a template-literal context that the existing template does not build from data. Keep it that way (part of C11 lint).
- `ensure_ascii=True` default of `json.dumps` already escapes non-ASCII, including U+2028/2029 in current output; C10 makes that explicit and also covers `<`.
- Parameterised SQL (Sprint 28 gate) covers the new `language` column.
- Jest/Mocha are skipped, not executed: nothing runs for an unsupported runner.
- Deleting `.coverage*` is pre-existing behaviour; narrowed by C7.

## 4. Residual risks (accepted, documented)

- Executing project code (pytest and vitest): inherent, documented in the trust-model section above. No sandbox is promised.
- Environment is inherited by the child (secrets visible to test code, as with a manual run).
- A hostile project can falsify coverage data (claim tests cover everything) within the validated schema; the report reflects what the project reported. Not an integrity guarantee.
- Timeouts bound runtime but cannot stop a test from doing damage before it fires.

## 5. Conditions summary (mapped to plan tasks)

| Cond | Summary | Task |
|---|---|---|
| C1 | No `npx`/`npm`/network; resolve `.bin/vitest` inside root | 2.2 |
| C2 | Argv list, `shell=False`; deny-list for config-overriding `--js-arg`s | 2.3 |
| C3 | `vitest run` only (no watch), timeout and kill, no in-memory capture | 2.2 |
| C4 | Env: only `VIA_JS_OUT` added; no env in artifacts | 2.2, 4.1 |
| C5 | Static wrapper; paths via env or `json.dumps`, never raw interpolation | 2.1 |
| C6 | Refuse symlinked `.via`/`.via/js`; exclusive-create writes; fresh setup file every run | 2.2 |
| C7 | Deletion narrowed to `^\.coverage(\..+)?$` files and verified `.via/js`; `language` required | 1.3, 2.2 |
| C8 | Hardened JSON loader with size, depth, NaN, schema, count caps; atomic validate-then-import | 3.2, 3.4 |
| C9 | Pure path validator, then `_resolve_under_root`, isfile, size cap, excluded dirs | 3.2, 2.1 |
| C10 | Escape `< > & U+2028 U+2029` in embedded JSON | 4.3 (+1.1 golden) |
| C11 | `esc()`/`textContent` for all new sinks; `lang`/hash allow-listed; sanitised `reason`; E2E hostile fixture and template lint | 4.3 |
| C12 | Atomic worker writes, strict filename pattern | 2.1, 3.2 |
| C13 | No auto-install; hash-pinned setup file; scans at closeout | 2.1, C.1 |
| C14 | "Capture produced no data" state | 2.2 |
| C15 | No absolute paths or env in the report | 4.1 |

Extra: **T-NOEXEC** (Task 2.3): a test that `index`, `query`, `serve`, `import-contexts` and `report` entry points never call `subprocess`/`os.system` (patch and assert).

## 6. Security gates

- Phase 0 (Task 0.3): review pending diff per plan. Separate pass.
- Task 2.5: verify C1-C7, C12-C14 in code.
- Task 3.4: verify C8, C9.
- **New: Task 4.3 gate**: verify C10, C11, C15 (add to the task verification: `security gate (phase 4): No blocking findings`). Morpheus to add it; this review does not edit the plan.
- Closeout: `security-scan-python` and `security-scan-npm` green (Task C.1).

---

## 7. Delta review (2026-12-15): plan section 3c (ADR-29-9, ADR-29-10, Tasks 0.2a, 1.0, 2.2a) + `discover_source_packages`

Scope: only changes since sections 1-6. Verdict: **APPROVE WITH CONDITIONS C16-C26** (0 Critical, 3 High, 5 Medium, 3 Low). Design is sound; the C9 validator and the C5/C8 loaders already cover most of it. The gaps are (a) `.via/coveragerc` precedence, (b) config-derived patterns, (c) terminal output of untrusted strings, (d) the implemented `discover_source_packages` does not yet call a validator.

Trust note: vitest executes the user's `vitest.config.*` anyway (section 1), so reading `coverage.include` inside the wrapper from the already-merged config adds no new execution. Via's Python side must never import or execute it. tsconfig is data and must be parsed as data.

### 7.1 Findings

| ID | Area | Sev | Finding | Required mitigation | Carrier |
|---|---|---|---|---|---|
| F16 | `.via/coveragerc`: precedence and key copying | **High** | `--cov-config` replaces the user's config file, it does not layer. Copying "every other `[run]` key" carries over `plugins`, `source`, `source_pkgs`, `data_file`, `dynamic_context`, `include`, `command_line`, `concurrency` verbatim. Dangers: `[run] source`/`include` silently override the intended roots (or conflict with `--cov`); `data_file` redirects `.coverage` away from where the importer reads (or into a path outside root); `dynamic_context = test_function` conflicts with `--cov-context=test`; `plugins` loads arbitrary importable modules (same trust as running the user's own config, but now also injected into a file via wrote). Values come from a user file via tomllib/configparser, so re-serialisation must also handle multi-line values, `%` interpolation, and `[tool:...]` sections. | C16: generate from an **allow-list** of `[run]` keys: `branch, parallel, patch, sigterm, relative_files, concurrency, omit, disable_warnings, timid, cover_pylib, debug_file excluded`. Drop and Note on `source`, `source_pkgs`, `include`, `data_file`, `dynamic_context`, `command_line`, `context`. `plugins` copied only if the user's own resolved config sets it (same code that pytest would load anyway), never added by via. Always write `data_file = .coverage` (relative) explicitly. Use `configparser.RawConfigParser` (interpolation off) and reject any value containing NUL. Also carry `[paths]`/`[report] omit` only through the same allow-list. | 0.2a |
| F17 | `.via/coveragerc` file safety | **High** | Same class as F6 (C6): `.via` may be a symlink, or `.via/coveragerc` a pre-planted symlink to a user file (`~/.bashrc`, the user's real `.coveragerc`), so "write" overwrites it. The plan says "written under `.via/` only" but does not require the C6 write rules. Via also reads the user's rc and could be pointed at an rc outside root by `COVERAGE_RCFILE` or `--rcfile`. | C17: reuse the C6 helper (`refuse symlinked .via`, unlink then `O_CREAT|O_EXCL|O_NOFOLLOW`, mode 0600, regular-file check) for `.via/coveragerc`. Never read or write the user's rc beyond reading it; never edit it in place. Resolve the user's config only from `root/{.coveragerc,setup.cfg,tox.ini,pyproject.toml}` (and honour `COVERAGE_RCFILE` only if it resolves inside root, else Note and ignore). Delete `.via/coveragerc` after the run or overwrite each run (never reuse a stale one). | 0.2a, 2.2 |
| F18 | Omit patterns: user globs + fixed literals | Medium | User `run.omit` globs are re-emitted into an ini value. A pattern containing a newline adds keys/sections; a leading `[` section header injected via a value is possible with naive writers. Coverage treats omit as fnmatch globs (not regex), so ReDoS is not an issue, but a pattern like `*` or `**` will omit everything and produce an empty-but-"green" report. | C18: emit each pattern as one line of a multi-line value only after rejecting `\n`, `\r`, NUL, and any pattern longer than 512 chars or beyond a 256-entry cap. If the final omit matches the whole project (`*`, `**`, `*/*`) print Note and ignore the user pattern. Standard excludes are fixed literals and not user-extensible. | 0.2a |
| F19 | Source root values to argv | Medium | `--source` values reach pytest as `--cov=<v>`. Plan already rejects leading `-`. Residual: `--cov=` also accepts a **dotted module name**, and a value containing `,`/`:`/NUL is handled differently by pytest-cov. The currently implemented loop passes values through with no validation, and `discover_source_packages` returns `Path.as_posix()` of index rows with none either. | C19: apply `validate_source_root()` to every Python root before it is formatted into argv (discovered and explicit); additionally reject `,` `:` `=` whitespace and control chars. Keep `--cov=<v>` as a single argv element, never `shell`. `.` is allowed only when exactly equal to the whole-project form (fallback or explicit `--source .`). | 0.2a, 2.2a |
| F20 | Discovery from the index: traversal, symlinks, DoS | Medium | `discover_source_packages` trusts `files.path` rows. The index is project-local data under `.via/` (user-writable by the project), so a hostile or stale `.via/index.db` can contain `../..`, absolute, backslash or symlinked directories. It also does an unbounded `fetchall()` with `LIKE '%__init__.py'` (full table scan; millions of rows -> memory and time) and builds `Path` objects for each row. `Path.parts` filtering does not detect `..`. The sibling check `pkg.parent in pkg_dirs` is not symlink-aware: a symlinked package dir pointing out of root passes. | C20: (a) query with `path LIKE '%/__init__.py' OR path = '__init__.py'` plus `LIMIT 200000` and stream rows; cap resulting roots at 64 (C9) and the Note says how many were dropped. (b) every candidate goes through `validate_source_root()` (realpath inside project root, is a dir, no `..`/absolute/backslash/NUL, not `node_modules/.git/.via`). (c) a candidate whose realpath differs from the lexical path (symlink) is dropped unless the realpath is also inside root. (d) treat `.via/index.db` as untrusted: open read-only (`mode=ro` URI), parameterised SQL only. Note: `via coverage run` re-indexes at step 1, which rewrites it, so discovery must run after step 1 (it does). | 0.2a, 2.2a |
| F21 | User-supplied `--source` / `--js-source` roots | Medium | Explicit roots can be `../x`, `/etc`, a symlink to outside root, or huge counts. Plan covers via validator; a **symlink inside root pointing out** is the subtle case (realpath check required, not a lexical prefix check). Also on JS the Node side joins roots with file keys: `VIA_JS_ROOTS` must contain already-validated relative POSIX roots only. | C21: single `validate_source_root()` uses `os.path.realpath` and `commonpath` against `realpath(root)`; error exit 2 for explicit flags with a message that echoes the value escaped (C25), silently drop and count for discovered. The importer re-validates `roots.json` and `VIA_JS_ROOTS` values with the same function (C8 loader treats `roots.json` as untrusted: size cap 1 MiB, depth 3, list of <=64 strings each <=1024 chars). | 2.2a, 3.2 |
| F22 | `coverage.include` from the vitest config | Medium | Patterns are attacker-influenced (config is project-controlled) and flow into: roots (`dir/**` prefix extraction), a glob matcher in the importer/setup, and a Note. Risks: a prefix that is `../..`, absolute, or `**/*` causing whole-tree match; hand-rolled glob-to-regex conversion producing ReDoS or an unescaped `.`; patterns with `!` negation or brace expansion `{a,b}` that "understood forms" must not silently half-parse. | C22: accept only the three stated forms, strictly: literal path, `dir/**`, `**/*.ext` (and `dir/**/*.ext`), checked against `^[A-Za-z0-9_@.\-/*]+$` (no braces, no `!`, no `[`, `?`, backslash, spaces). Convert by **segment splitting and `fnmatch.fnmatchcase`/`str.endswith`**, never by building a regex from the pattern; if a regex is unavoidable, `re.escape` each literal segment and bound pattern length (256) and count (64). Every extracted directory prefix goes through `validate_source_root()`. Anything else -> fall through with the Note naming the form (escaped). A pattern that includes `node_modules`, tests or `..` is dropped. | 2.2a |
| F23 | tsconfig `include` and `extends` | Medium | tsconfig is JSON-with-comments and trailing commas, not JSON. Parsing it with `json.loads` fails; regex stripping of comments corrupts strings containing `//` or `/*` (e.g. `"include": ["src//*"]` or URLs), and a naive "strip" may be tricked into reading attacker-shaped keys. `extends` can be a relative path, an absolute path, or a package name resolving in `node_modules`, and chains can loop or point outside root (`../../../etc/passwd`). | C23: use a small **string-aware tokenizer** (state machine for strings, `//`, `/* */`, trailing commas) then `json.loads`; do not execute node/`ts` to read it. Cap file size 256 KiB and depth 32. Follow `extends` only if (a) it is a relative path, (b) the realpath is inside the project root, (c) chain depth <= 5, (d) visited-set cycle check; package-name and absolute `extends` are ignored with a Note. `include` must be a list of <=64 strings; apply F22's pattern rules; `exclude`, `files`, `references` ignored. `include` from an extended config is resolved relative to the **defining** file's directory, then validated against root. | 2.2a |
| F24 | Parse warnings: untrusted text to terminal | **High** | `Parse warnings` prints `  <path>: <error>` for each failing file. Path is attacker-chosen (file names may contain `ESC [`, `\r`, OSC-52 clipboard writes, `\x1b]0;` title changes, backspaces, bidi overrides U+202E, newlines forging extra "Parse warnings" or "Auto-detected sources" lines). `<error>` is built by via/tree-sitter from source text and can echo source snippets. The same text is "repeated" by `via coverage run` step 1 and may later be embedded in the report (F10/F11 surface). Printing raw control characters in a security-relevant quality tool is a terminal-injection vector. | C24: a single `safe_display(s, limit=200)` helper: replace every code point in Unicode categories Cc, Cf (bidi, zero-width), Zl, Zp, and DEL with `\xNN`/`\uNNNN` escapes (or `?`), collapse newlines, truncate with an ellipsis. Apply to path **and** error in `index`, `coverage run` step 1, `Auto-detected ...` lines, `Note:` lines, and every error message that echoes a user-supplied root. Bound output: first 20 entries then `+M more` (already planned), total <= 8 KiB. Tests: file named `a\x1b[31mb.ts`, `x\ry.ts`, `‮.ts` print escaped. If warnings are ever added to the HTML report they go through C11 (`esc()`/`textContent`, `reason` sanitiser). Warnings go to stderr or stdout consistently (not both). | 1.0, 2.2a, 4.3 |
| F25 | Report/term: root names in Notes and `--help` copy | Low | `Auto-detected ... sources: <pkgs>` and fallback Notes echo discovered directory names, which are untrusted filenames (same as F24). | Covered by C24; include in the same tests. | 0.2a, 2.2a |
| F26 | `.tsx` routing: parser DoS and supply chain | Low | `tree_sitter_typescript.language_tsx` ships in the already-pinned `tree_sitter_typescript` (no new dependency, confirmed in plan). Lazy second parser is a per-process singleton; the new risk is only the larger parse surface (malformed `.tsx` can be slow or deeply nested; tree-sitter is iterative and does not recurse on the Python stack). The existing `parse_error` non-fatal path is retained. Cache should not be keyed by user-controlled strings. | C26: key the parser cache on the fixed set `{'javascript','typescript','tsx'}` only (reject anything else with `ValueError`); keep the existing max-file-size cap for `.tsx`; walk the tree iteratively if Task 5.2 adds `get_tree_sitter_parser(path)` consumers (no unbounded recursion on depth). `get_tree_sitter_parser(path)` must route by extension only and never take the language name from file content. | 1.0, 5.2 |

### 7.2 Implemented code check (`via/commands/coverage.py`, uncommitted)

- `discover_source_packages`: parameterised-free but static SQL (no injection). Gaps = F20 (no validator, unbounded `fetchall`, lexical-only symlink handling, opened read-write through `DatabaseStore`) and F19 (output goes straight into `--cov=`).
- `run_pipeline`: argv list, `shell=False` (good). `--source` values are not validated and `--cov=-x` style values pass through (F19). Printing `Auto-detected source packages: ...` echoes unescaped names (F24). Also `cov_sources == [AUTO_SOURCE]` only matches a lone `auto`; `--source auto --source x` would pass the literal `auto` to `--cov=auto` (correctness, plus it is a surprising dotted-module lookup). Reject mixing `auto` with other values.
- `glob.glob(root/.coverage*)` + `os.remove` still pre-dates C7; carried by Task 2.2 (not new).

### 7.3 Items checked and acceptable

- Reading `coverage.include` inside the wrapper from the merged config: no new execution beyond what vitest already does (trust model). Via's Python side does not execute the config.
- Roots passed to Node via env `VIA_JS_ROOTS` only; importer re-applies authoritatively: correct, closes the "setup file lies" path. Keep the invariant that the importer's result never depends on the setup file's own pruning.
- No new dependency for `.tsx`.
- Dropping discovered invalid roots silently with a count, vs error for explicit flags: right split.
- Rc generated only in fallback mode: reduces blast radius; keep (do not generate in auto mode).

### 7.4 Mapping to tasks (add to verification text; Morpheus to edit plan, not this review)

| Cond | Summary | Task |
|---|---|---|
| C16 | `.via/coveragerc` allow-list of `[run]` keys; drop `source/include/data_file/dynamic_context`; force `data_file=.coverage`; `RawConfigParser`; no NUL | 0.2a |
| C17 | C6 write rules for the rc (no symlinked `.via`, O_EXCL/O_NOFOLLOW, 0600, regenerate each run); user rc only from inside root; `COVERAGE_RCFILE` honoured only inside root | 0.2a |
| C18 | Omit pattern hygiene (no newlines, length/count caps, neutralise match-all) | 0.2a |
| C19 | `validate_source_root()` on every Python root before argv; reject `, : = ` whitespace/control; reject `auto` mixed with others | 0.2a, 2.2a |
| C20 | Index discovery bounded (LIMIT, stream, cap 64), realpath validation, read-only open | 0.2a, 2.2a |
| C21 | Realpath/commonpath validator; importer re-validates `roots.json` and `VIA_JS_ROOTS`; `roots.json` through C8 loader | 2.2a, 3.2 |
| C22 | Strict whitelist for `coverage.include` forms; no regex-from-pattern; prefixes validated | 2.2a |
| C23 | String-aware tokenizer for tsconfig; `extends` relative+inside root, depth 5, cycle check; size caps | 2.2a |
| C24 | `safe_display()` for every untrusted string printed (paths, parse errors, roots); output bound | 1.0, 2.2a, 0.2a |
| C25 | Errors echoing user-supplied roots use `safe_display` too | 2.2a |
| C26 | Parser cache keyed on fixed language set; extension routing only; iterative tree walks | 1.0, 5.2 |

Required new tests (Mouse to track): hostile `.via/index.db` rows (`../x/__init__.py`, absolute, backslash, symlink-out, 1M rows time-bounded); user rc with `source`, `data_file=/tmp/x`, `plugins`, multi-line and `%` values (assert output rc and that `.coverage` lands in root); pre-planted `.via/coveragerc` symlink and symlinked `.via` refused; omit pattern with newline rejected; `vitest.config` `coverage.include` of `../**`, `{a,b}/**`, `!x`, 10 KiB pattern; tsconfig with `//` inside a string, trailing commas, cyclic `extends`, `extends` to `../../outside.json`; filenames with ESC, CR, bidi printed escaped; `--source auto --source x` rejected.

### 7.5 Security gates (additions)

- Task 0.2a code gate: verify C16-C20, C24 (adds to the existing Task 0.3 pass; the rc generator is the highest-risk new code).
- Task 1.0 code gate: verify C24, C26.
- Task 2.2a code gate (with Task 2.5/3.4): verify C19-C23, C25.
- Severity totals open from this delta: High F16, F17, F24; Medium F18-F23; Low F25, F26.

---

## 8. Final verify (2026-12-15): C16-C26 vs revised plan (section 3d, ADR-29-9/-10) and task.md

Method: read plan sections 1 (ADR-29-9, -10), 2 (Tasks 0.2a, 0.3, 1.0, 1.4a, 2.2a, 2.3, 2.5, 3.2, 3.4, 4.3, 5.2, 5.4), 3d, 5 and `task.md`. No code or plan edited. PASS = concrete acceptance item and named test exist in the carrying task, the gate precedes shipping, and the mechanism satisfies the mitigation. FAIL = a text gap that leaves part of the condition unowned (all fixable by editing plan/task text; no design change).

### 8.1 Per-condition result

| Cond | Result | Evidence / gap |
|---|---|---|
| C16 | **PASS** (note N1) | Task 0.2a: allow-list `branch, parallel, patch, sigterm, relative_files, concurrency, omit, disable_warnings, timid, cover_pylib`; drops `source/source_pkgs/include/data_file/dynamic_context/command_line/context`; `data_file` forced `.coverage`; `plugins` only if already in user config; `RawConfigParser`, NUL, `%`/multi-line. Test: user rc with `source`, `data_file=/tmp/x`, `plugins`, multi-line, `%`; `.coverage` lands in root. Gate 0.3. Gaps: NUL rejection and the "dropped with a Note" output are not named in a test. |
| C17 | **FAIL** (N2) | Mechanism correct (O_EXCL/O_NOFOLLOW, 0600, symlinked `.via` refused, regenerate each run, user rc only inside root, `COVERAGE_RCFILE` inside root). Defects: (a) the "C6 helper" is delivered in Task 2.2 (Phase 2) but required by Task 0.2a and gated at 0.3, so the helper does not exist when 0.3 runs; (b) no test for `COVERAGE_RCFILE` outside root, nor for mode 0600/O_EXCL, only the two symlink cases. |
| C18 | **PASS** | 0.2a rejects `\n \r` NUL, >512 chars, >256 entries; match-all (`*`, `**`, `*/*`) ignored with Note; fixed literals for standard excludes. Test: newline / 600-char / `*`. Gate 0.3. (Add a 257-entry case.) |
| C19 | **PASS** | 0.2a and 2.2a: validator rejects `, : =`, whitespace, control chars, leading `-`; `.` only as whole-project form; `auto` mixed with others exit 2; test `--source auto --source x`. Gates 0.3, 2.5. Name one parametrized case per rejected character class. |
| C20 | **PASS** (note) | 0.2a: `LIKE '%/__init__.py' OR path = '__init__.py'`, `LIMIT 200000`, streaming, `mode=ro`, realpath/commonpath, cap 64 with dropped count. Tests: `../x`, absolute, backslash, symlink-out, 1M rows time-bounded. Note: if LIMIT truncates, the Note should say so (silent truncation can hide packages). |
| C21 | **FAIL** (N3) | Validator half is carried by 2.2a. Importer half has no owner: Task 3.2 lists C8, C9a, C12 only; Task 3.4 gate text is "C8 and C9 (a)" only; the 2.2a test "hostile `roots.json`/`VIA_JS_ROOTS` rejected by the importer" cannot run, because the importer is built in Task 3.2 (after the 2.5 gate). Plan 3d and hand-off item 12 say gate 3.4, the task text does not. |
| C22 | **PASS** (note N5) | 2.2a: accepted forms only (literal, `dir/**`, `**/*.ext`, `dir/**/*.ext`), charset regex, <=256 chars, <=64 patterns, segment split + `fnmatch.fnmatchcase`/`endswith` (no regex from pattern), prefix through `validate_source_root()`, `node_modules`/tests/`..` dropped, escaped Note. Tests: `../**`, `{a,b}/**`, `!x`, 10 KiB. Gate 2.5 (see G1). Note: charset also admits bare `**/*`; the form check must reject it (add a test). State that pattern parsing happens in Python on raw patterns from `roots.json`, not in the JS wrapper. |
| C23 | **PASS** | 2.2a: string-aware tokenizer then `json.loads`, <=256 KiB, depth 32, `extends` relative + realpath in root + depth <=5 + cycle check, package/absolute ignored with Note, `include` <=64 resolved from the defining file, `exclude/files/references` ignored. Tests: `//` in a string, trailing commas, cyclic `extends`, `../../outside.json`. Add absolute and package-name `extends`. Never executes node/ts: confirmed. |
| C24 | **FAIL** (N4) | Helper spec is right (Cc, Cf, Zl, Zp, DEL; truncate; 8 KiB bound), and Task 1.0 tests ESC/CR/U+202E names. Defects: (a) `safe_display` is created in Task 1.0 (Phase 1) but Task 0.2a/gate 0.3 need it for `Auto-detected Python sources`, Notes and rc-drop Notes; Phase 0 is stated as non-gating/parallel, so ordering is undefined; (b) Task 2.2a carries C25 but has no C24 acceptance or test for `Auto-detected JS sources`, JS fallback Note or `Source scope:` strings built from hostile directory names. |
| C25 | **PASS** (note) | 2.2a: errors echoing user roots use `safe_display`; explicit bad roots exit 2. Add one test that a `--js-source` value containing ESC is printed escaped (current tests only assert rejection). |
| C26 | **FAIL** (N6, partial) | Task 1.0: fixed-key cache, `ValueError` otherwise, extension-only routing, size cap kept, gate 1.4a: good (add an explicit unknown-key `ValueError` test and a "language never taken from file content" test). Missing half: iterative tree walk for 5.2 consumers has no acceptance or test in Task 5.2, and 3d names "5.4" as its gate, but Task 5.4 is a Morpheus rubric review with no Switch security gate. |

### 8.2 Cross-cutting gate defects

- **G1 (blocking text fix):** Task 2.5 verification still reads "C1-C7 and C12-C14 ... and T-NOEXEC"; it must also list C19-C23, C25 and the C24 JS-root lines (2.2a). Phase 2 header and Trace field say the same. Task 3.4 must add C21 (importer). `task.md` has no traceability rows for C16-C26 (only C1-C15 and items 9-11); add them from plan 3d so Mouse tracks them.
- **G2:** Gate placement is otherwise correct: 0.3 (after 0.2a, before commit 0.4), 1.4a (before Phase 2), 2.5, 3.4. Recommend stating that no Phase >= 1 work is committed before 0.3 clears, because the 0.4 commit takes the whole tree.

### 8.3 Required text corrections (Morpheus/Mouse; I did not edit)

- **N1:** Task 0.2a item (2) and ADR-29-10 "Mechanism" still say "copies every other `[run]` key from the user's resolved config". That contradicts C16 (allow-list). Reword to "copies only allow-listed keys".
- **N2:** Move creation of the safe-write helper (C6) into Task 0.2a (shared module); Task 2.2 reuses it. Add tests for `COVERAGE_RCFILE` outside root and file mode/O_EXCL.
- **N3:** Add C21 importer re-validation (`roots.json` via C8 loader, `VIA_JS_ROOTS`) as an acceptance item with tests to Task 3.2, move the "rejected by the importer" test from 2.2a to 3.2, add C21 to Task 3.4 text.
- **N4:** Move `via/core/safe_display.py` creation to Task 0.2a (Task 1.0 reuses it) and add a C24 acceptance clause plus hostile-directory-name test to Task 2.2a.
- **N5:** C22 clarifications above.
- **N6:** Add the iterative-walk acceptance to Task 5.2 and either add a Switch gate line to Task 5.4 or move the C26 gate to 1.4a plus the C.1 closeout.
- **N7 (Low):** C4 text "only `VIA_JS_OUT` added" conflicts with `VIA_JS_ROOTS` (ADR-29-10) and `VIA_USER_CONFIG` (Task 2.1). Amend Task 2.2/C4 test to an allow-list of those three via-owned variables (values validated, no secrets).
- **N8 (Low):** Include hostile root names (`<img onerror=...>`) in the Task 4.3 E2E fixture so `Source scope:` is covered by C11.

### 8.4 C1-C15 re-confirmation against the new default and `--source .` / `--js-source .`

No weakening. Roots are a measurement-scope filter, not the trust boundary: path containment stays with C9a/C9b (realpath inside project root, excluded `node_modules/.via/.git`, size caps), which apply identically when the root is `.`. The importer re-applies roots and never trusts the setup file. `.` is accepted only via the validator's whole-project form. Auto-detection reads the index only (T-NOEXEC unaffected). C1-C3, C5, C6, C8, C10-C15 are unchanged. Two items to watch, neither a regression: (i) C7: the pre-existing `glob('.coverage*')` + `os.remove` still ships at 0.4 (carried by 2.2, as before); (ii) the new default means `via coverage run` runs `vitest.config.*` automatically, so the trust-model paragraph (Task 6.1, README and `--help`) is mandatory before release. C4 wording: see N7.

### 8.5 Verdict

**NOT YET CLEARED, text corrections only.** PASS: C16, C18, C19, C20, C22, C23, C25 (7). FAIL: C17, C21, C24, C26 (4), plus G1. Design is sound and no new vulnerability class was found; the failures are ownership or sequencing gaps in plan/task text. Once N1-N6 and G1 are applied, I will clear Task 0.3 prerequisites on a re-read; code gates 0.3, 1.4a, 2.5, 3.4 remain open. Severity of open items: High conditions with a gap: C17 (F17), C24 (F24); Medium: C21, C26.

---

## 9. Re-check (2026-12-15): final-verify failures C17, C21, C24, C26, G1, N1-N8

Method: re-read plan (ADR-29-10, Tasks 0.2a, 0.3, 1.0, 1.4a, 2.2, 2.2a, 2.5, 3.2, 3.4, 4.3, 5.2, 5.4, section 3c-2) and task.md (same tasks, traceability rows). No plan or code edited.

| Item | Result | Evidence |
|---|---|---|
| C17 (N2) | **PASS** | `via/core/safe_write.py` is built in Task 0.2a (Phase 0, before gate 0.3 and commit 0.4); Task 2.2 explicitly reuses it ("not built here"). New tests: `COVERAGE_RCFILE` outside root ignored with escaped Note, rc mode 0600, pre-existing regular file replaced via unlink+`O_EXCL`, plus the two symlink cases. |
| C21 (N3) | **PASS** | Task 3.2 now carries the importer half (`roots.json` via C8 loader: 1 MiB, depth 3, 64x1024; `VIA_JS_ROOTS` re-validated; failed roots dropped and counted; zero edges outside roots) with a hostile corpus test (`../x`, absolute, backslash, symlink-out, oversize, depth 10, 65 entries). Test moved out of 2.2a. Task 3.4 gate text lists C21. |
| C24 (N4) | **PASS** | `via/core/safe_display.py` built in 0.2a with its own unit tests; Task 1.0 imports it. Task 2.2a adds a C24 clause for `Auto-detected JS sources`, JS fallback Note, `Source scope:` and root-drop Notes, tested with ESC/CR/U+202E directory names; C25 ESC-in-`--js-source` test added. Order: 0.2a, then 1.0 (gate 1.4a), then 2.2a (gate 2.5). |
| C26 (N6) | **PASS** | Task 1.0: fixed-key cache, unknown key `ValueError` test, extension-only routing test. Task 5.2: iterative walks, 10,000-deep fixture without `RecursionError`, extension-only accessor. Task 5.4 now has a Switch gate (`security gate (phase 5)`). Note: if Phase 5 hits the cut line, the 5.2/5.4 half of C26 slides with it; the 1.4a half still gates. |
| G1 | **PASS** | Task 2.5 scope lists C1-C7, C12-C14, C19-C23, C25, C24 (JS-root lines), C4 allow-list, T-NOEXEC (plan and task.md). Task 3.4 adds C21. task.md traceability rows C16-C26 present with carriers and gates (0.3, 1.4a, 2.5, 3.4, 5.4). Plan also states no Phase >= 1 work is committed before 0.3 clears (G2). |
| N1 | **PASS** | "copies every other `[run]` key" no longer appears in plan or task.md; allow-list wording only. |
| N5 | **PASS** | Bare `**/*` rejected; pattern parsing in Python on raw patterns; absolute and package-name `extends` tested. |
| N7 | **PASS** | C4 env allow-list is `VIA_JS_OUT`, `VIA_JS_ROOTS`, `VIA_USER_CONFIG` with an exact env-diff test. |
| N8 | **PASS** | Task 4.3 E2E fixture includes hostile root names; Task 4.6 is the Switch gate for C10, C11, C15. |

Spot-check for regression: **C16 PASS** (allow-list, Note per dropped key, NUL, `%`/multi-line, `data_file` forced; tests named). **C19 PASS** (per-character-class parametrized validator case; `auto` mixed rejected). **C25 PASS** (now with an escape test). C18 (257-entry case) and C20 (LIMIT-truncation Note) gaps from 8.1 are also closed in 0.2a.

Residuals (non-blocking): the pre-existing `glob('.coverage*')` + `os.remove` (C7) still ships at 0.4 and is carried by Task 2.2; Task 6.1 trust-model text remains mandatory before release.

### Verdict: **CLEARED** (design/plan gate)

All of C16-C26 now have an owner task, a named test and a gate that follows the code, and helpers exist before their first user. Code gates 0.3, 1.4a, 2.5, 3.4, 4.6, 5.4 remain open and are not implied by this clearance.

---

## 10. Task 0.3 code gate (2026-12-15): Phase 0 diff (uncommitted tree)

Scope: `via/core/safe_display.py`, `via/core/safe_write.py`, `via/commands/source_roots.py`, `via/commands/coverage_rc.py`, `via/pytest_plugin.py`, `via/commands/coverage.py`, `coverage_report.py`, `Makefile`, `conftest.py`, `pyproject.toml`, `eslint.config.js`, `scripts/security-scan-js.mjs`, `package.json`/lock, `via/web/static/app.js`, `utils.js`. Unit tests for the new modules: 131 passed. No application code edited.

### 10.1 Scan results (SAST line per language)

| Language | Result |
|---|---|
| Secrets (gitleaks, `make security-scan`) | **1 finding, pre-existing**: `generic-api-key` at `.continue/agents/config.yaml:10`, commit `9817f24`. Not in this diff; never allowlisted; owner rotation still open. `make security-scan` exits 1 on it and so never reaches the remaining scans through the umbrella target (I ran them individually). |
| Python deps (pip-audit) / npm audit | Not re-run through the umbrella (stopped at gitleaks); last result 0/0 (Sprint 28). Package.json changed (eslint 10, plugins); `npm audit` to be re-run by Tank. Gap, not a pass. |
| Python SAST (bandit, `make security`) | **4 findings, all Low/High-confidence, 0 Medium/High; target exits 1**: B404 `coverage.py:18` (import subprocess), B603 `coverage.py:525` and `:543` (argv lists, `sys.executable`, no shell, roots validated), B112 `coverage_report.py:564` (try/except/continue in `_compute_module_coverage`, pre-existing pattern). |
| JS/TS SAST (`make security-scan-js`) | `SAST: JS/TS: eslint-plugin-security, 11 files, 0 findings (0 errors, 0 warnings, 1 suppressed inline)`. The one suppression is `app.js:274` (Mermaid svg, see S6). |
| Other languages | None present (no Dart/Go/Java scanned; none in tree). |

### 10.2 Per-condition result

| Cond | Result | Evidence |
|---|---|---|
| C6 safe_write | **PASS** (note S4) | Probed: symlinked `.via` -> refused; symlink at target (-> user file) -> refused, target content intact; directory at target -> refused; `..` part -> refused. Code: `lstat`, uid check, `realpath`+`commonpath`, unlink then `O_CREAT\|O_EXCL\|O_NOFOLLOW`, mode 0600 + `fchmod`, `fstat` regular check. |
| C7 baseline | **FAIL (S1, Medium)** | `run_pipeline` deletes with `glob.glob(str(root / ".coverage"))` / `".coverage.*"` + `os.remove`. Probed: (a) root path containing glob metacharacters is not escaped; root `.../pa*` matched and would delete `.../paXX/.coverage` in a sibling project; (b) a directory named `.coverage.d` raises `IsADirectoryError` (traceback, pipeline dies). C7 requires files matching `^\.coverage(\..+)?$` directly in root, regular files or links only. |
| C16 | **PASS** | Probed user rc with `plugins`, `source`, `source_pkgs`, `data_file=/tmp/x`, `dynamic_context`, `[evil]` section: only `plugins` (regex `[A-Za-z0-9_.-]+`, copied from user's own config as C16 allows), `branch`, `omit` survive; `data_file = .coverage` forced; one Note per dropped key; `plugins = a b;rm -rf` -> rejected; NUL rejected; `%` safe (RawConfigParser); TOML newline in omit rejected. |
| C17 | **PASS** | rc written only via `write_via_file`; `COVERAGE_RCFILE`: absolute outside, `../`, `~/.bashrc`, symlink-out all ignored with a safe_display Note and env var removed for the child; inside-root honoured. Mode 0600 asserted in test. |
| C18 | **PASS** | 257 entries, 600-char, `*`/`**` match-all, NUL all handled (probed 300 entries, 600 chars, NUL, `*`). |
| C19 | **PASS** | Probed `../x /etc esc(symlink to /etc) -x a,b a:b a=b "a b" NUL ESC .via node_modules C:x a\\b bidi "" 5000-char`: all rejected without echoing the value; `.` only as sole whole-project value; `auto` mixed -> exit 2 with message (probed). |
| C20 | **PASS** (note S5) | Hostile index probed: `esc/`(symlink out), `../x`, `/abs`, backslash, space, ESC names dropped and counted; 300 packages -> 64 kept, 243 dropped Note; 1M-row table 0.22 s; read-only URI; truncation Note present. |
| C24 / C25 | **PARTIAL (S2 Medium, S3 Low)** | Every new Phase 0 print (roots, Notes, rc errors, `--source` errors) goes through `safe_display`/`safe_display_list`; probed ESC/OSC/CR/LF/bidi/U+2028/DEL/NEL escaped. Gaps: raw untrusted print at `coverage.py:166` (path from the coverage data) and `:278/:281` (`data_file`, `db_path`); `safe_display` leaves lone surrogates (category Cs) in place, so `print(safe_display("bad\udcffname"))` raises `UnicodeEncodeError` (filenames with invalid UTF-8 arrive as surrogates on Linux). |
| JS XSS fixes | **PASS** | All former `innerHTML` templates in `renderList`, `renderTableBody`, `renderSymbolDetail`, `renderEfficiencyTableBody` now use `createElement` + `textContent` via `h()`; `className` only from the `BADGE_CLASSES` Map or literals. Remaining `innerHTML`: `= ''` clears, static strings, `:458` with `esc()` in text-node context, `:274` Mermaid svg. `ownValue` correct: `Object.getOwnPropertyDescriptor(Object(obj), key)?.value` returns `undefined` for `constructor`/`__proto__`/`toString`, null-safe; `Map.get` has no prototype lookup. |

### 10.3 Findings

| ID | Sev | Finding | Required fix (Neo) |
|---|---|---|---|
| S1 | **Medium** | C7: unescaped `glob` over the root path deletes outside root when the root name contains `* ? [`; directory named `.coverage.*` crashes the run. | Replace with `os.scandir(root)`; `re.fullmatch(r'\.coverage(\..+)?', name)`; skip anything where `entry.is_dir(follow_symlinks=False)`; `os.unlink` (never `rmtree`, never `glob`). Tests: root named `pa*` with sibling `paXX/.coverage` survives; `.coverage.d/` dir is skipped (and not deleted); symlink `.coverage.x` is unlinked but its target survives. |
| S2 | **Medium** | C24: `coverage.py:166` prints `file_path` (read from `.coverage`, written by the analysed project) raw; `:278`, `:281` print paths raw. | Wrap in `safe_display`; add one test with an ESC/CR/U+202E path in the data file. (Also add to Task 3.4 importer list.) |
| S3 | Low | `safe_display` lets lone surrogates through (`Cs`; also `Co`, `Cn`); `print` then raises `UnicodeEncodeError`. | Add `Cs` (and `Co`, `Cn`) to `_ESCAPED_CATEGORIES`, or encode with `backslashreplace`. One test with `'\udcff'`. |
| S4 | Low | Ordering: `run_pipeline` runs `via index .` and `unlink(.via/test_runs.json)` before any `.via` symlink check; the `.via` check runs only on the whole-project rc path. A repo shipping `.via -> ~/dir` gets index.db written through the link (pre-existing in `via index`) and `test_runs.json` unlinked in the target. `via/pytest_plugin.py` writes `.via/test_runs.json` with `Path.write_text` (follows symlinks, no mode). | Call a shared `ensure_via_dir(root)` (lstat/uid/realpath check, already in `safe_write`) at the top of `run_pipeline` for all modes; have the plugin write through `write_via_file` (rootdir fallback: skip with a warning on `UnsafePathError`). |
| S5 | Info | A project with a root-level `__init__.py` yields zero auto roots (every package has a package parent) and silently falls back to whole project. Safe, just surprising. | Optional Note. |
| S6 | Low | `app.js:274` suppression says Mermaid runs at `securityLevel: 'strict'` "by default", but `initialize()` does not set it, and `mermaid@10` / `d3@7` load from jsDelivr as floating tags with no SRI (pre-existing). | Set `securityLevel: 'strict'` explicitly in `mermaid.initialize`; pin exact CDN versions (+SRI) or vendor them (Tank/Neo, can follow in Phase 6). |
| S7 | Low | Bandit: `make security` exits 1 on 4 Low findings (B404, 2x B603 new in `coverage.py`, B112). | `# nosec B603` on the two `subprocess.run` calls with the one-line reason "argv list, sys.executable, validated roots, no shell"; `# nosec B404` on the import; B112 either log-and-continue or `# nosec B112` with reason. Do not lower the severity threshold in the Makefile. |

### 10.4 Verdict: **NOT CLEARED**

No High or Critical finding. Required before Task 0.4 commit: S1 and S2 (Medium), plus S7 so `make security` is green. S3, S4, S6 should land with them (small) or be recorded with an owner and date; none is a blocker on its own. After fixes I will re-run `make security`, `make security-scan-js`, and the S1/S2/S3 probes (scripts in the scratchpad). The gitleaks finding remains the pre-existing `.continue/agents/config.yaml:10` owner action and does not originate in this diff.

## 11. Task 0.3 re-gate (2026-12-15): Neo's fixes (uncommitted tree)

Probes were run in the scratchpad, not the repo. Targeted unit suites: 140 passed.

| ID | Result | Evidence |
|---|---|---|
| S1 | **PASS** | `_remove_stale_coverage_files` now uses `os.scandir` + `re.fullmatch(r'\.coverage(\..+)?')`, skips `is_dir(follow_symlinks=False)`, and uses `os.unlink`. Probe: root named `pa*` with sibling `paXX/.coverage`: sibling survived. A `.coverage.d/` directory was left alone with no crash. A symlink `.coverage.lnk` was unlinked and its target survived. A symlink to a directory was unlinked and the directory survived. `keep.txt` was untouched. |
| S2 | **PASS** | `coverage.py:144`, `:256`, `:259` use `safe_display`. The `:281` warning interpolates only integers. Every print in `coverage_run.py`, `source_roots.py`, and `coverage_rc.py` goes through `safe_display`/`safe_display_list`, or is a static string. `source_roots` raises messages that never echo the value. Plugin stderr prints `UnsafePathError` text built only from fixed names (`.via`, `test_runs.json`). |
| S3 | **PASS** | `_ESCAPED_CATEGORIES` now includes Cs, Co, Cn. Probe: `safe_display("bad\udcffname")` is `bad\udcffname` (escaped), and ESC/U+202E are escaped. |
| S4 | **PASS** | `_prepare_workspace` calls `ensure_via_dir` before indexing, in all modes. Probe: `.via` is a symlink to an outside dir, so the run is refused with a message, outside `test_runs.json` is intact, and no `index.db` was written. The plugin writes through `write_via_file` and degrades to a stderr warning on `UnsafePathError`. |
| S6 | **PASS** (residual) | `mermaid.initialize({... securityLevel: 'strict'})` at `app.js:617`. The CDN version pinning/SRI is still open (pre-existing, Phase 6, Tank/Neo). |
| S7 | **PASS** | `make security` exits 0 with 0 issues; 4 `# nosec` are justified inline (B404, 2x B603 in `coverage_run.py`, B112 in `coverage_report.py:565`). The severity threshold is unchanged. |

### Scans
| Scan | Result |
|---|---|
| `make security` (bandit) | exit 0, 0 findings, 4 justified nosec |
| `make security-scan-js` | `SAST: JS/TS: eslint-plugin-security, 11 files, 0 findings (0 errors, 0 warnings, 1 suppressed inline)` |
| `make security-scan-python` (pip-audit) | No known vulnerabilities |
| `make security-scan-npm` (high+) | 0 vulnerabilities |
| `make security-scan-secrets` (gitleaks) | **1 finding**: `.continue/agents/config.yaml:10` (key `apiKey`). Pre-existing, not new. |
| Other languages | None in tree, so nothing to scan and no gap. |

### .continue finding
`.continue/agents/config.yaml` is tracked in git (also `.continue/mcpServers/chat.yaml`), and first appeared in `9817f24` ("Sprint 5 complete?") so it remains in history. The flagged value under key `apiKey` is 35 characters and starts with `sk-`. That is a real-credential format, not an obvious placeholder, so the verdict is **unsure, treat as real**. The owner should verify and rotate it, then purge history. It is not new, so it is not a sprint blocker. It is not allowlisted.

### Verdict: **CLEARED** for Task 0.3 (Phase 0 may proceed to commit once the user authorizes).
Residuals: S5 (Info, optional Note), CDN pin/SRI (Phase 6), `.continue` key rotation (owner).

## 12. Task 1.4a gate (2026-12-15): Phase 1 (`743208e..HEAD`, committed)

Scope: `.tsx` grammar routing, `via/core/parse_warnings.py`, `_relative_warnings` in `index.py`, schema v9 and per-language store methods, `test_languages.py` adapter seam, golden tests. Probes ran in the scratchpad (`probe.py`, `sec14/`), not the repo.

### Scans
| Scan | Result |
|---|---|
| `make security` (bandit) | 0 issues |
| `make security-scan-js` | `SAST: JS/TS: eslint-plugin-security, 11 files, 0 findings` |
| `make security-scan-python` (pip-audit) | No known vulnerabilities |
| `make security-scan-npm` (high+) | 0 vulnerabilities |
| `make security-scan-secrets` | 1 finding, the accepted pre-existing `.continue` one. Count unchanged; nothing new. |

### Checks
| ID | Result | Evidence |
|---|---|---|
| C24 terminal hygiene | **PASS** | `format_parse_warnings` runs both path and message through `safe_display`. Probe with `ESC]0;t BEL`, U+202E, lone surrogate `\ud800`, and `ESC[2J` printed all as escaped literals. The message text is built from fixed strings plus an int line, so raw tree-sitter text never reaches output. |
| C25 warnings cap | **PASS** | 100001 warnings gave 22 lines (header + 20 + `+99981 more`) in <0.01s. Residual (Info): the `stats.parse_warnings` list is unbounded, but it holds only (path, short message) per file. `_relative_warnings` calls `resolve()` for every warning, not just the 20 shown. |
| C26 grammar key | **PASS** | Routing is by extension only. `_get_parser` allow-lists `javascript`, `typescript`, `tsx`, and `_get_parser('../x')` raises `ValueError`. Three class-level singletons; no content-derived key. |
| C25 iterative walks | **FAIL (S8, Medium)** | `_first_error_line` is iterative, but `_tree_has_error` (`javascript_parser.py:201-205`) is still recursive. A 5000-deep valid `.tsx`, `.js`, and JSX file raised `RecursionError` (traceback at line 205). `indexing.py:184` catches it, so there is no crash or rollback. The file counts as `failed_files` and never appears in `Parse warnings`. A hostile repo can hide a file from the index with no visible warning. The recursion pre-dates this diff (blame: initial JS support), but ADR-29-9 and C25 place it in scope. |
| SQL safety | **PASS** | `upsert_test_run`, `clear_test_runs`, `delete_test_symbols`, `count_test_symbols` all bind `language` as `?`. There is no f-string SQL. The last two reject empty or non-str language and cannot express "all languages". Residual (Info): values are not allow-listed to `{python, javascript}`. Callers pass constants and the value is only bound, so it is safe. Allow-listing would be defence in depth. |
| Migration v8 to v9 | **PASS** | Additive only: `ALTER TABLE ADD COLUMN` guarded by a `PRAGMA table_info` check, `CREATE INDEX IF NOT EXISTS`, and an `UPDATE` scoped to `symbol_type='test' AND language IS NULL`. No DROP or DELETE, no data loss, and the migration is idempotent. |
| Item 11 (plan section 5) | **PASS** | No dependency change (`pyproject.toml`, lockfiles and `package*.json` untouched). `language_tsx` comes from the existing `tree_sitter_typescript`. Warnings are bounded and escaped. |
| Golden fixtures | **PASS** | `tests/fixtures/golden/coverage_report_payload.json` is the only fixture. No secrets, tokens, home paths or absolute paths. The diff's 27 `test-finished-1.png` entries are deletions of stale test artifacts, none added. |

### S8 (Medium): recursive `_tree_has_error`
Patch for Neo: in `_tree_has_error`, use `return bool(node.has_error)` (tree-sitter's native flag, no Python recursion), or an explicit stack. Trin: a regression test parsing a 5000-deep `[`-nested `.tsx` and `.js` file that expects no `RecursionError` and a `parse_error` of None. Optional follow-up: count exception-failed files in `Parse warnings` as "could not be parsed" so they are not silent.

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 11 files, 0 findings; deps: pip-audit and npm audit, 0 vulnerabilities; secrets: gitleaks, 1 pre-existing accepted.
security gate (phase 1): Blocked SEC-S8 (Medium, small fix; clears on re-probe)
Severity: Medium | Verdict: Blocked | Owner: @Neo

## 13. Task 1.4a re-gate (2026-12-15): Neo's fix, commit `6cad8a1`

Probes ran in the scratchpad (`gen.py`, `rg/`, `dt/`), not the repo; the CLI path was `via index .`.

### Scans
| Scan | Result |
|---|---|
| `make security` (bandit) | 0 issues (Low/Medium/High: 0) |
| `make security-scan-js` | `SAST: JS/TS: eslint-plugin-security, 11 files, 0 findings` (1 suppressed inline, the reviewed Task 0.3 one) |
| `make security-scan-python` (pip-audit) | No known vulnerabilities |
| `make security-scan-npm` (high+) | 0 vulnerabilities |

### S8 verification: **PASS**
Mixed tree of 18 files through `via index`: for each of depth 5000 and 50000, valid `.js`, `.jsx`, `.ts`, `.tsx` with nested arrays and a deep call argument, a 50000-deep JSX-in-`.tsx`, a 50000-deep nested-call `.ts`, deep INVALID `.tsx` and `.js`, plus a shallow invalid `.ts` and a valid `.ts`.
- No `RecursionError`. `Failed files: 0`; all 18 files discovered and handled. Valid deep files raise no warning.
- `Parse warnings: 5 file(s)`: exactly the 4 deep-invalid files and `bad0.ts`, each `syntax error near line 1`. Correct and complete.
- Bounded: whole run 7.7s wall, peak RSS 109 MB for 18 files including ten 50000-deep inputs.
- Fix review: `_tree_has_error` now returns `bool(node.has_error)` (native flag, covers ERROR and MISSING). `_js_body.py` analyzers use an explicit stack in `collect()` with a `_visit` that returns children. Document order is preserved via `reversed`. The function-boundary pruning logic matches the old behavior (call_expression, string and XMLHttpRequest `new_expression` cases preserved).
- Recursion grep (AST-based self-call scan of `via/parsers/*.py`): `javascript_parser.py` has no recursive tree walk. Its `extract` hits are dispatcher method calls, one level per top-level node, not depth-recursive (`_ExportDeclarationHandler` goes one export wrapper deep; `export export ...` is not valid grammar and a deep chain is not reachable beyond the parser's own limits; probe showed no failure). `_js_body.py`: none. `via/core/parse_warnings.py`: none. Remaining recursive functions are Dart (below) and Python `_emit_annotation_ref` (pre-existing, outside Sprint 29, Python `ast` input is already bounded by CPython's own parser limits).

### Dart assessment (probe): Low, pre-existing, out of Sprint 29 scope, not a gate blocker
`dart_parser.py` `_first_descendant`, `_descendants`, `_call_sites`, `_type_identifiers_excluding_type_args` are recursive. Probe: 5000- and 50000-deep valid `.dart` (nested lists, nested calls) all raised `maximum recursion depth exceeded`. Behavior: no crash, no rollback; other files indexed normally (`Files indexed 1`, `Failed files 4`). The failure is NOT silent in the sense S8 was: the run prints `Failed files: 4`, an `ERROR: Failed to index <path>: maximum recursion depth exceeded` line per file, and `Warning: 4 files failed to index`. It is absent from the `Parse warnings` block, because that block is fed by `parse_error`, and the exception path bypasses it. Phase 1 code does not route Dart through new behavior beyond the generic `parse_error` to warnings path (Dart syntax errors do appear there). So the same skip-by-hostile-repo class exists for Dart but with visible failure counts. Recommendation: log as follow-up (Low) for a later sprint: convert the four Dart helpers to explicit stacks (or `has_error`-style flags) and add a deep-file regression test; optionally have `indexing.py` add exception-failed files to `Parse warnings` as "could not be parsed" for all languages (also closes the S8 optional follow-up). Not Sprint 29.

### idx_test_runs_language not in CREATE_INDEXES: **CORRECT**
`initialize_schema` runs `ALL_TABLES`, then `CREATE_INDEXES`, then `_apply_schema_migrations`. On a v8 DB `test_runs` already exists without `language`, so an index on that column in `CREATE_INDEXES` would raise `no such column` before `_migrate_v9` could ALTER. Placing it in `_migrate_v9` after the guarded ADD COLUMN is the right order. Empirically verified: a fresh DB gets the column and index (current_version 0 runs every migration, v9 included); a simulated v8 DB (index and column dropped, schema_version=8) upgrades, and running `initialize_schema` twice is idempotent. The v9 data `UPDATE` stays scoped to `symbol_type='test' AND language IS NULL`. Residual (Info): a DB already marked v9 that lost the index would not recreate it; that is a performance matter only, not security.

### Verdict: **CLEARED** for Task 1.4a. S8 closed. Residuals (Info/Low, none blocking): Dart recursion follow-up, unbounded `stats.parse_warnings` list, `language` not allow-listed, `.continue` key rotation (owner).

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 11 files, 0 findings; deps: pip-audit and npm audit, 0 vulnerabilities; Dart: GAP, no scanner (reviewed by hand and probed, Low recursion issue noted)
security gate (phase 1): No blocking findings
Severity: Low | Verdict: No blocking findings | Owner: @Morpheus

## 14. Task 1.4a re-gate 2 (2026-12-15): UAT fixes, commit `34aa81f`

Scope: `git show 34aa81f` only. Probes in the scratchpad (`hs/`): files named with ESC+OSC+BEL, CR, U+202E, ESC[2J, a lone-surrogate (invalid UTF-8) name, and a directory with ESC/BEL; every file has a syntax error with a valid prefix. NUL cannot occur in a POSIX filename; it is covered by `safe_display` (Cc class).

| Item | Result | Evidence |
|---|---|---|
| D2 escaping | **PASS** | Ran `via index` twice plus `-vvvv` (DEBUG). stdout, stderr and log output contain no raw control bytes except the fixed `\rDiscovering files` progress line (not path-derived), no raw U+202E, no raw surrogate. Warnings print as `a\x1b]0;PWN\x07.py`, `c‮evil.ts`, `dir\x1b[31mRED\x07/z.py`. The surrogate-named file fails to index (sqlite cannot encode it), is counted in `Failed files`, and its ERROR line is escaped (`d\udced...`). No crash. Residual (Info): `logger.exception` at `watch.py:156` logs a listener traceback unescaped, but it carries no path. |
| D1 partial-parse symbols | **PASS** | `_has_entities` gates storage; symbols come through the same `_store_parsed_file` path as fully parsed files, so the existing `DEFAULT_MAX_FILE_SIZE` cap bounds count and size, and SQL stays parameterised. No new print sink: names are printed (or not) exactly as for valid files. Valid-prefix symbols were stored for the broken files. Residual (Info): symbol names from hostile files are only as escaped as the pre-existing display paths. |
| D3 persisted warnings | **PASS** | `set_metadata` binds both values (`?`). Stored value is `json.dumps` of path to fixed-template message (733 bytes for 5 files); size scales with the number of broken files and is bounded by discovery. Read back with `json.loads`, type-checked (dict, str keys and values), and kept only if the path is still discovered and not re-indexed, so deleted or fixed files drop out. Tamper probe: I rewrote the stored value with ESC/BEL/U+202E and a 100000-char message plus a non-discovered path. The output was escaped and truncated (1.5 KB total) and the non-discovered path was dropped. Corrupt JSON: no crash. Residual (Info): corrupt stored JSON silently drops persisted warnings until `--force` re-parses; requires write access to the local DB. |
| D4 screenshots | **PASS** | Normal runs write to `tests/e2e/test-results/ux`, which `.gitignore:228` ignores; tracked baselines (8 files) are only refreshed with `UX_SNAPSHOTS=1`. Commit touches no PNGs. Makefile change is a new phony target with a fixed env var, no injection surface. |

Scans: `make security` 0 issues (Low/Medium/High 0); `make security-scan-js` 11 files, 0 findings (1 inline suppression, the reviewed one).

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 11 files, 0 findings; Dart: GAP, not in diff
security gate (phase 1, re-gate 2): No blocking findings
Severity: Info | Verdict: No blocking findings | Owner: @Morpheus

## 15. Task 2.5 gate (2026-12-16): Phase 2, commits `34aa81f..1aca159`

Scope: `js_runner.py`, `via/data/js/{vitest.via.config.mjs,via_vitest_setup.mjs}`, `source_roots.py` (JS half), `coverage_run.py`, `coverage.py` CLI, `safe_write.ensure_via_subdir`. Probes ran in the scratchpad (`t25/p1..p6.py`) against copies of the committed fixtures, using the repo's real vitest 5.1.1 and node v24. Nothing in the repo was edited.

### Scans
| Scan | Result |
|---|---|
| `make security` (bandit) | 0 issues (Low/Medium/High 0) |
| `make security-scan-js` | `13 files, 19 findings (0 errors, 19 warnings, 2 suppressed inline)`. All 19 are `eslint-plugin-security` warnings in the two new `.mjs` files; triaged below, none needs remediation |
| `make security-scan-python` (pip-audit) | No known vulnerabilities |
| `make security-scan-npm` (high+) | 0 vulnerabilities |
| `make security-scan-secrets` | 1 finding, the accepted pre-existing `.continue/agents/config.yaml:10` (owner action open, never allowlisted) |

JS warning triage (setup file): 4x `detect-non-literal-fs-filename` on `realpathSync` (inputs are `VIA_JS_OUT`/`cwd`, both set by via, or `fileURLToPath` of a V8 script URL that is then required to sit inside `ROOT`); 12x `detect-object-injection` on numeric loop indexes into arrays/maps built in the file; 1x on `lines[rel]` (see S-G); `openSync`/`renameSync` names are `<pid>-<hex>` under `COV_DIR` (O_EXCL|O_NOFOLLOW, 0600); wrapper `openSync` is the fixed `roots.json` under `VIA_JS_OUT`. Not suppressed and not baselined. Hygiene: Tank/Neo may add reviewed inline justifications so the gate stays low-noise; do not blanket-disable the rules.

### Conditions
| Cond | Result | Evidence |
|---|---|---|
| C1 | **PASS with Low (S-A)** | `grep` for `npx`/`npm` in `via/`: only fixed-text `Fix:` strings, never executed. Probes: `.bin/vitest` symlink to an outside file, to `/etc/passwd`, dangling, and `.bin` dir symlinked out: all rejected. `node_modules` itself symlinked to a directory outside the project root: **accepted** (`modules_real` is never checked against the root). PATH shadowing: `shutil.which` returns `./node` only when the user's own PATH holds `.`; PATH is not project-controlled (Info). |
| C2 | **PASS with Info (S-C)** | argv list, `shell=False`, `start_new_session`. Denied (probed): `--config`, `--config=x`, `--no-config`, `-c`, `-cfoo`, `-c=x`, `--root`, `--reporter`, `--pool`, `--outputFile` and `--output-file` (case/dash-insensitive), `--coverage*`, `--setupFiles`, `-w`, repeated flags, control chars, over-length, over-64 count. Not in the deny-list: grouped short flags (`-uc x`), dotted forms (`--outputFile.json=x`, `--poolOptions.*`, `--config.x`, `--browser.enabled`), `--api.host`, `--maxWorkers`, `--mode`. With the real vitest, `-uc other.config.mjs`, `--outputFile.json=/tmp/...` and `--browser.enabled=false` did NOT override via's config or write outside `.via/js` (results identical to baseline; no file at the target path); `--poolOptions` is rejected by vitest itself as unknown. Values come from the invoking user, so this is integrity, not a trust boundary. |
| C3 | **PASS with Low (S-B, S-D)** | `run` is hard-coded first; watch cannot be enabled (`--watch` denied, wrapper forces `watch=false`). Timeout probe: hung test plus a plain `spawn('sleep')` grandchild, 1 s limit: stopped in 1.0 s, whole process group killed, no leftover. KeyboardInterrupt path also kills the group. Gaps: a `detached` (own session) grandchild survives the timeout; a background child left by a test that exits normally survives (no sweep after a normal exit); `--js-timeout nan` makes `proc.wait` effectively unbounded. |
| C4 | **PASS with Info (S-E)** | Env is the whole parent environment plus `VIA_JS_OUT` (and `VIA_JS_ROOTS`/`VIA_USER_CONFIG` when set); a stale inherited `VIA_JS_OUT=/stale` is replaced. A canary secret in the parent env appears nowhere under `.via/` (results.json, roots.json, cov/*.json, setup, wrapper) and in no via output line. The plan text said "filtered"; the code is "parent env", same as the pytest path. Wording to fix in docs (below). |
| C5 | **PASS** | Wrapper and setup are static; nothing is interpolated. Paths travel only in argv or `VIA_JS_OUT`/`VIA_USER_CONFIG`/`json.dumps` `VIA_JS_ROOTS`. A project path containing `'`, `"`, backtick, `${process.exit(9)}`, a newline, `$(id)`, accents and CJK ran end to end with real vitest: 11 tests, 2 worker files, no breakout. |
| C6 | **PASS** | Probed: symlinked `.via`, `.via/js`, `.via/js/cov` all refused, nothing written to or removed from the targets. Pre-planted symlinks at the setup/wrapper names refused with the victim file intact. A hardlink at the setup name: unlink then O_EXCL create, victim content intact. A pre-planted regular file with hostile content is replaced; the SHA-256 of the written setup equals the packaged one. FIFO at `results.json` or at the setup name: refused (`non-regular`). |
| C7 | **PASS** | `_remove_generated` deletes regular files only and refuses other types; `cov/` cleanup unlinks regular files only. Note S-F. |
| C9a/b, C19-C23 | **PASS** | `validate_source_root(language='javascript')`: rejected `../outside`, `/etc`, `//server/x`, `C:/x`, `C:\x`, NUL, `src/../..`, symlink to outside (`resolves outside the project`), backslash, spaces, `, : =`, leading `-`, ESC, U+202E, `.` (without the flag), globs; an in-root symlink is allowed. Index discovery: read-only URI, `LIMIT 200000`, truncation Note, every candidate re-validated, cap 64. `coverage.include`: only literal, `dir/**`, `**/*.ext`, `dir/**/*.ext`; `**/*`, `../**`, `/etc/**`, `{a,b}/**`, `!x`, `src/(a+)+$`, 10 KiB, `*`x200, newline, `node_modules/**`, `tests/**`, non-strings all dropped, each in under 3 ms (no regex is built from a pattern; `path_matches_include` with 100000-char input: instant). tsconfig: comments, trailing commas, `//` and `/*` inside strings handled; cyclic, absolute, package-name, outside-root, symlink-to-outside `extends`, 6-deep (limit 5) all ignored; 4-deep works; 100000-deep brackets and 2000-deep `include` return nothing without `RecursionError` (0.02 s); 300 KiB file ignored; `strip_jsonc` is linear. Python never imports or executes `vitest.config.*`/`vite.config.*` (only `is_file()`); the wrapper loads the user config inside the node process, which is the intended trust model. Minor (Info, S-H): an unusable tier or an outside-root `extends` produces no Note in some paths. |
| C12-C14 | **PASS** | Setup writes `<pid>-<12 hex>.json.tmp` with O_EXCL|O_NOFOLLOW 0600 then renames; Python counts only `^[0-9]+-[0-9a-f]+\.json$` regular files (symlink, FIFO and `.tmp` are ignored, probed). "capture produced no data" path exists and is an error under `--js-only`. Hash pin: `test_packaged_setup_and_wrapper_match_their_pinned_hashes`; `pyproject` ships `via/data/js/*.mjs`; setup and wrapper are rewritten from the package each run. No `child_process`/`net`/`http` in either file. |
| C24/C25 | **PASS** | Every print of an untrusted string goes through `safe_display`/`safe_display_list`: roots, patterns, `extends`, `rel_dir`, `others`, `exc`, `result.reason`. Live: `--js-source $'\e[31mx\e]0;PWN\a'` printed as `\x1b[31mx\x1b]0;PWN\x07`; `--js-arg=$'--root\e[1m'` rejected without echo; a hostile `coverage.include` pattern note is escaped. Fix lines and `skipped_line` are fixed text. Both `Auto-detected JS sources` paths (pre-run, and post-run from `coverage.include`) use `safe_display_list`. Raw output that is NOT via's: vitest's own lines (for example `JSON report written to <path>`) and the project's test output stream to the terminal unescaped, the same as pytest. |
| T-NOEXEC | **PASS** | `strace -f -e execve,vfork,clone` over a project with vitest installed: `via index .`, `via ask`, `via stats`, `via coverage import-contexts`, `via mcp --help` each show exactly 1 `execve` (strace's own launch of python) and 0 forks. AST test `test_only_the_coverage_run_modules_can_spawn_processes` allows only `coverage_run.py` and `js_runner.py`; `coverage.py`/`coverage_report.py` mention `subprocess` only in text. |

### Source-map decoding (setup file): **PASS (Info)**
It never reads a `.map` file or any `sources` entry from disk: the map is the `data:` URL on the script or the worker's own in-memory module map, and only `mappings` is used (`srcIdx === 0` filter). No path traversal surface. Memory and time scale with the map, which is generated from the project's own code that is already executing; a deliberately huge map is no worse than a test with `while(true)`. Shift overflow in the VLQ loop yields Infinity, not a hang. If a map is missing or malformed the code falls back to raw V8 lines (Morpheus is tracking the silent fallback as a correctness item).

### Findings
| ID | Sev | Finding | Fix | Owner |
|---|---|---|---|---|
| S-A | Low | C1: `resolve_tooling` accepts a `node_modules` symlink that leaves the project root (only `.bin/vitest` is checked against `modules_real`). Hoisted monorepo layouts are a legitimate reason, so this is a policy call. | Either `commonpath([modules_real, root_real])` check, or record the exception and print a Note naming the resolved location. Test with a symlink to a sibling directory. | @Neo (decision @Morpheus) |
| S-B | Low | `--js-timeout nan` is not clamped; `proc.wait(timeout=nan)` never expires. | In `_timeout_seconds`, reject non-finite values (fall back to the default). Regression test for `nan`. | @Neo, @Trin |
| S-C | Info | Deny-list is by name; grouped short, dotted, and abbreviated forms are outside it (none overrode the config in tests). | Add tests pinning the observed behaviour with the pinned vitest, and a doc line that `--js-arg` is for filters and run options only. Consider denying any token with `.` after a denied stem. | @Trin, @Neo |
| S-D | Low | Process-tree cleanup covers only the timeout and interrupt paths. | After `proc.wait()` returns, `killpg` the group (ESRCH tolerant) before reading results. Document that tests that `setsid` escape the timeout. | @Neo |
| S-E | Info | Whole parent env reaches project test code. | Docs wording below; no code change. | @Oracle |
| S-F | Info | Stale non-regular entries (FIFO, symlink, directory) in `cov/` are skipped, not removed. | Safe today; the Phase 3 importer must use `lstat`+regular+strict-name (C12) and must not follow symlinks. Carry to the 3.4 gate. | @Neo (3.2), @Switch (3.4) |
| S-G | Info | `lines[rel]` in the setup file is a plain object; a module named `__proto__` would only drop its own data. | `Object.create(null)` or a `Map`. | @Neo |
| S-H | Info | When a vitest `coverage.include` tier is unusable, or a tsconfig `extends` resolves outside the root, the "falling through" Note is not printed. | Print collected notes in `_step_vitest` regardless of `roots`. | @Neo |

### Trust-model wording for the docs (for @Oracle)
"`via coverage run` executes your project's own test code. For JavaScript it runs the Vitest installed in your project's `node_modules`, with your environment variables, your vitest/vite config (which can run arbitrary code), and your test files, exactly as if you had typed `vitest run` yourself, plus via's coverage setup file. Only run it on projects you trust. via never runs `npx` or `npm`, never installs anything, and the commands that read or serve the index (`index`, `ask`, `stats`, `mcp`, `import-contexts`) never start another process. A timeout (default 600 s, `--js-timeout`) stops vitest and its process group, but a test that deliberately starts a detached process is not contained. Output written by your tests is shown as the tests print it. Generated files live in `.via/js/` and are rewritten on every run."

### Verdict: **CLEARED** for Task 2.5 (no High or Medium). Low items S-A, S-B, S-D to be fixed by Neo before Sprint 29 closeout; Info items optional. Phase 3 carries S-F.

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 13 files, 19 findings (0 errors, 19 warnings, all triaged as benign, 0 to fix; 2 suppressed inline); deps: pip-audit and npm audit, 0 vulnerabilities; secrets: gitleaks, 1 pre-existing accepted
security gate (phase 2): No blocking findings
Severity: Low | Verdict: No blocking findings | Owner: @Neo

## 16. Task 3.4 gate (2026-12-16): Phase 3 `33ec94f`, plus Phase 2 follow-ups `99b1185 fa8787c c1e0d2d 303defe`

Scope: `via/core/untrusted_json.py`, `via/commands/coverage_js_import.py`, `coverage.py` (`_js_body_ranges`, `_load_test_runs`, single-transaction import, `--language`), `store.py` language filters, `via_vitest_setup.mjs` (module-record fast path), `coverage_run.py` (`detect_python_tests`). Probes ran in the scratchpad (`t34/p1..p12.py`) against throwaway projects indexed with the real `via index`; nothing in the repo was edited.

### Scans
| Scan | Result |
|---|---|
| `make security` (bandit) | 0 issues |
| `make security-scan-js` | `13 files, 20 findings (0 errors, 20 warnings, 2 suppressed inline)`; +1 vs section 15 is the new `readFileSync(OUT/config.json)` at setup:21 (exclusion list from via, `Array` of strings capped at 256, can only narrow the capture; benign). Nothing to fix |
| `make security-scan-python` (pip-audit) | No known vulnerabilities |
| `make security-scan-npm` (high+) | 0 vulnerabilities |
| `make security-scan-secrets` | 1 finding, the accepted pre-existing `.continue/agents/config.yaml:10` |

### Conditions
| Cond | Result | Evidence |
|---|---|---|
| C8 loader | **PASS** | Rejected with DB unchanged: NaN, Infinity, `1e999`, 5000-digit int, 100000-deep nesting, UTF-8 BOM, invalid UTF-8, bool/float line numbers, list/dict type confusion, unhashable `test_id`, 1025-char and NUL ids, negative/bool duration, duplicate keys (last wins, harmless), 244,756 tests in 16 MiB (cap 200k). Oversize, symlink, FIFO, dir, hardlink, `.tmp`, uppercase/Unicode-digit/trailing-newline names: only strict `^[0-9]+-[0-9a-f]+\.json$` regular files read (hardlink accepted: JSON only, never echoed; Info). |
| C8 validate-before-write, all-or-nothing | **PASS** | Validation precedes the first write; the write phase is one `BEGIN`..`COMMIT` with `BaseException` rollback. A forced failure on the 2nd `upsert_test_run` (after `delete_test_symbols`, `clear_test_runs`, `insert_symbol`, edges) left `index.db` byte-identical and logically identical (p9, p10); `KeyboardInterrupt` rolls back; a competing write lock gives `database is locked` after 5 s with the file unchanged. No `commit()` escapes the transaction (`_in_transaction` honoured). **But see S-I (crash, not corruption).** |
| C9a/b | **PASS** | `../x`, `/etc/passwd`, `C:/x`, `c:x`, `//srv`, `src//x`, `src/./x`, `src/../src/x`, NUL, backslash, empty, 5000-char, trailing space, `node_modules/`, `.via/index.db`, case-mismatch, missing: 0 edges, 0 reads. Symlink to outside, symlinked directory, directory named `.js`, FIFO, 5 MiB+ file: 0 edges, 0 reads. In-root symlink and in-root hardlink resolve inside the project and are read (correct). **TOCTOU: see S-J.** |
| C12 | **PASS** | See C8; artefact names strict, `fullmatch`, `lstat`, `O_NOFOLLOW|O_NONBLOCK`, inode compare after open (S-F closed for the importer). Atomicity is the writer side (2.5). |
| C20/C21 | **PASS** | `resolve_import_roots`: explicit `../x`, `/etc`, symlink-to-outside, ctrl/ESC/NUL/drive: dropped and counted, "no valid source roots" Note, `roots=[]` so no path is accepted (fail closed); mixed list keeps the valid root; 65 roots truncated with a count. `VIA_JS_ROOTS`: not JSON, 5000-deep, non-strings, dict, 3 MB: ignored with a Note, never raises. `roots.json`: 2 MiB, deep, symlink to `/etc/passwd`, FIFO, non-list, control entries: ignored with a Note; hostile `coverage.include` patterns go through the whitelist parser. Info: an unusable `roots.json` falls through to "no restriction" (still bounded by C9a and exclusions, never outside the project); the 65-pattern case prints "not a list of strings" (wording only). |
| C24/C25 | **PASS** | The importer prints counts and fixed text only; every variable string (`reasons`, notes, `db_path`, missing-path warning) goes through `safe_display`. `--language` uses argparse `choices=("python","javascript")`: `JavaScript`, `javascript' OR 1=1--` and `$'\e]0;PWN\a'` are rejected with argparse's `%r` echo (ESC shown as `\x1b`). |
| SQL | **PASS** | All new store methods bind `language` with `?`; the only f-string (`get_symbol_coverage_counts_for`) interpolates literal clauses chosen by `==` against `'javascript'`, never the caller's text. `delete_test_symbols`/`clear_test_runs` filter by exact language. |
| Phase 2 follow-ups | **PASS (Info)** | `99b1185`: `infoFromVitest` does only `Map.get` on Vitest's in-memory module records keyed by `fileURLToPath(url)`; no fs access, no path used to open a file; every recorded path still passes `relativeSource` (`realpath` + `insideRoot` + exclusions). Errors fall back to the Debugger path. A test could forge `__vitest_worker__`, which is the same trust as writing the cov JSON directly (importer revalidates). `SHA256SUMS` verified. `fa8787c`: `detect_python_tests` is `os.walk` (no symlink following), 20,000-entry cap, hidden/vendored dirs skipped, executes nothing; Info: it reads a whole `pyproject.toml` before slicing 1 MB. `c1e0d2d`/`303defe`: output text only. Spot-verified earlier Lows: S-A (symlinked `node_modules` refused), S-B (`clamp_timeout(nan)` and `inf` rejected); S-D: `sweep_descendants` present (behaviour not re-probed). |
| T-NOEXEC | **PASS** | The importer imports no `subprocess`; `coverage_js_import.py` is outside the spawn allow-list and the AST test still holds. |

### Findings
| ID | Sev | Finding | Fix | Owner |
|---|---|---|---|---|
| S-I | **Medium** | Violates the C8 acceptance "never crash the pipeline". `is_clean_string` and `check_coverage_path` accept lone surrogates (`"a\ud800"` in `test_id`, a `lines` key, or a Python `test_runs.json` key). The failure surfaces at the sqlite bind inside the transaction: `UnicodeEncodeError` traceback from `import_js_contexts` and `via coverage import-contexts --language javascript` (rollback proven, DB unchanged). Same crash class for `sqlite3.OperationalError: database is locked` (5 s, MCP/web writer) which also tracebacks. Same precedent as S8 (crash on hostile input blocks the gate). | (1) Reject surrogates in `is_clean_string` (`value.encode('utf-8')` in try) and in `check_coverage_path`. (2) Wrap the write phase: `except (sqlite3.Error, UnicodeError)` after rollback, print `Error: JavaScript import failed, the index is unchanged: <safe_display>`, `EXIT_ERROR`; same in `import_contexts`. (3) Tests: surrogate id, surrogate path, surrogate key in `test_runs.json`, locked DB; each asserts rc 1, no traceback, DB identical. | @Neo, @Trin |
| S-J | Low | `_link_file_covered_symbols` calls `Path(file_path).resolve()` and `abs_path.read_bytes()` again after validation: no `lstat`, no size cap, follows symlinks. Probed: swapping `src/math.js` for a symlink to an outside file after `_resolve_paths` made the importer read the outside file (twice, also in `_js_body_ranges`). A swap to a FIFO hangs it, to `/dev/zero` exhausts memory. Needs a live detached process of the project during import; only the symbols of the indexed path are linked, nothing is echoed, so no disclosure. Shared with the Python path. | Read once through a helper that opens `O_RDONLY|O_NOFOLLOW|O_NONBLOCK`, `fstat` regular, `st_size <= 5 MiB`, reads from the fd (`untrusted_json.read_regular_file` already does this); parse those bytes and give the same bytes to `_js_body_ranges`. Regression test with a patched `_build_registry` that swaps the file. | @Neo, @Trin |
| S-K | Low | `test_runs.test_id` is the primary key across languages and `upsert_test_run` does `ON CONFLICT(test_id) DO UPDATE SET language = excluded.language`. A JS id equal to an existing Python id (`tests/unit/test_x.py::test_y`) flips the Python row to `javascript` (probed, p5); the next JS import then deletes it. Duplicate `test` symbols with the same name are also created. Integrity only. | In the JS importer require the id to be `<validated test path>::<title>` (path with `.test|.spec` JS/TS suffix); in `upsert_test_run` skip the update when the stored language differs and count it. | @Neo |
| S-L | Low | Memory amplification: caps are per file (16 MiB, 200k tests, 200k lines per test) plus 256 MiB aggregate bytes, with no cap on total tests or lines. Measured: 64 MiB of dense line lists = 1.37 GB RSS and 8 s; the 256 MiB aggregate extrapolates to about 5.5 GB. A project can already exhaust memory itself, so this is hardening. | Aggregate caps across files (for example 1,000,000 tests and 20,000,000 line numbers) raising `BundleRejected`; build the per-file set from the list without keeping the list. | @Neo |
| S-M | Info | (a) Unusable `roots.json` widens to "no restriction" rather than failing closed (bounded by C9a). (b) `results.json` tests with control characters in the title are dropped without a count. (c) `via index` hangs on a FIFO named `*.js` in the project tree (indexer, pre-existing; hit while building the probe). (d) hardlinks to outside files are accepted in `cov/` and the project tree (JSON-only, never echoed; unavoidable without `st_nlink` checks). | (a) add a Note "roots.json unusable, scope is the whole project"; (b) count them in the footer; (c) `lstat` regular-file check in the indexer walk. | @Neo, @Tank |

### Phase 4 hand-off (what the report builder must escape; C10/C11)
Stored `test_id`, `symbol_name`, `file_path` and `last_run_at` are NOT sanitised beyond C0/DEL controls and 1024 characters. They may still contain `<`, `>`, `&`, quotes, `</script>`, `<!--`, U+2028/2029, C1 controls (U+0080-009F), bidi controls (U+202A-202E, U+2066-2069), zero-width characters, and NFC/NFD twins (`caf\u00e9` vs `cafe\u0301` are two ids, probed). Required in Task 4.3: (1) JSON embedded in `<script>`: serialize with `<`, `>`, `&`, U+2028 and U+2029 escaped as `\uXXXX`, `type="application/json"`, parse at runtime; (2) DOM insertion only via `textContent`/`createTextNode`, never `innerHTML`, never inline handlers or `href`/`src` built from ids; (3) attributes (`title`, `data-*`) set with `setAttribute` after the same escaping; (4) render control, bidi and C1 characters visibly (`\u202e`) in the id column and in any CSV/clipboard export, with a code-point-based truncation; (5) key rows by the raw id, never by the escaped or normalised text, and show a collision marker when two ids normalise equal; (6) keep the `Content-Security-Policy` / no-network posture from C10. Test with the hostile ids above in a real browser parse (`</script><img onerror=...>` must render as text).

### Verdict: **NOT CLEARED** for Task 3.4. No Critical/High. One Medium (S-I, small fix, same class as S8) blocks; S-J, S-K, S-L Low; S-M Info. C8, C9a/b, C12, C20, C21, C24, C25, SQL and S-F (importer) PASS. Re-gate after S-I; S-J/S-K/S-L before sprint closeout. Phase 4 must meet the escaping list above (gate 4.3).

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 13 files, 20 findings (0 errors, 20 warnings, all triaged benign, 0 to fix; 2 suppressed inline); Dart: GAP, not in diff; deps: pip-audit and npm audit, 0 vulnerabilities; secrets: gitleaks, 1 pre-existing accepted
security gate (phase 3): Blocked SEC-S-I
Severity: Medium | Verdict: Blocked | Owner: @Neo

## 17. Task 3.4 re-gate (2026-12-16): commit `c7e3e8b` (S-I, S-J, S-K, S-L fixes)

Probes in the scratchpad (`t34/q1..q7.py`, plus re-runs of `p2`, `p4`, `p12`); nothing in the repo edited.

### Scans
`make security` 0 issues; `make security-scan-js` `13 files, 25 findings (0 errors, 25 warnings, 2 suppressed inline)`; `make security-scan-python` no known vulnerabilities; `make security-scan-npm` 0 vulnerabilities; `make security-scan-secrets` 1 finding (the accepted `.continue/agents/config.yaml:10`).

New JS warnings (+5, all `detect-object-injection`, setup file lines 221, 236, 237 x2, 240): numeric indexes into `lineStarts` / `info.source` / `ranges` built in the same file inside `addMidLineFunctions` and `lineIndexOf`; no user-controlled key reaches an object property. Benign, 0 to fix.

### Verification
| Item | Result | Evidence |
|---|---|---|
| S-I | **FIXED** | Surrogate in `test_id`: whole file ignored ("invalid test id"), rc 1, DB unchanged. Surrogate in a `lines` key: path ignored, count printed, valid test imported. Python `test_runs.json` with a surrogate key: that entry dropped with a counted warning, others kept. Write lock held by a second connection: rc 1 after 5.3 s, `Error: ... the index is unchanged: database is locked` and a `Fix:` line, no traceback. Read-only `index.db`: rc 1, "attempt to write a readonly database" plus a Fix line. |
| S-J | **FIXED for the last component; residual Low (S-N)** | Swapping `src/math.js` for a symlink to an outside file after validation: "coverage path not readable (symlinks are not followed)", nothing read outside. Swap to a FIFO: refused, no hang. 6 MiB file: refused by the size cap. **Residual:** swapping the parent directory (`src` becomes a symlink to a directory outside the project) is still followed, because `O_NOFOLLOW` covers only the final component: the outside `src/math.js` was read and linked (probed). Same prerequisite as before (a live detached process of the project during import), no echo of content. |
| S-K | **FIXED** | Ids must be `<validated JS/TS path>::title`: `plain`, `tests/unit/test_x.py::test_y`, `../x.test.js::a` are rejected. A pre-existing python `test_runs` row with the same id as a JS test is left untouched (`1 test id(s) ignored: already recorded for another language`); efficiency join now also matches on language. |
| S-L | **FIXED** | 9 files of dense lines (19.8M numbers, under the 20M cap): imported, 255 MB RSS, 15 s. 10 files (22M): rejected `more than 20000000 line numbers`, 263 MB peak. 5 x 200k tests (1,000,000, at cap): imported, 481 MB, 31 s. 6 x 200k: rejected `more than 1000000 tests`, 519 MB, 23 s load. Before the fix the same shape was 5.5 GB at the byte cap. |
| Setup file / digests | **PASS** | `addMidLineFunctions` is pure arithmetic over V8 offsets and in-memory strings: no fs, no spawn, no path use; one anchored regex on a fixed 80-character slice (no ReDoS); output still capped by `MAX_LINES_PER_TEST`. `SHA256SUMS` verifies both files. |
| C8/C9/C12/C21/S-F spot-check | **PASS** | Path battery (`../`, absolute, drive, UNC, `//`, `.`, NUL, backslash, symlink out, symlinked dir, directory, FIFO, 5 MiB+, `node_modules`, `.via`): 0 edges, 0 outside reads; in-root symlink/hardlink read correctly. Artefact names: FIFO, symlink, directory, `.tmp`, bad names ignored. Roots now fail closed everywhere: explicit `../x`, ESC root, bad `VIA_JS_ROOTS`, hostile `roots.json` patterns each give rc 1, "index is unchanged", a `Fix:` line, DB identical; an oversize `roots.json` is ignored with a Note. Note: a project can now make the import fail by writing a bad `roots.json`; that is a denial of its own import, not a bypass. |
| Other changes | **PASS (Info)** | `pytest_plugin` unknown outcomes map to `error` (safer). `js_body_ranges` moved without behavioural change; reads use the checked bytes. `import-contexts --language javascript` rejecting an invalid `coverage_include` is consistent with fail-closed. |

### Remaining findings
| ID | Sev | Finding | Fix | Owner |
|---|---|---|---|---|
| S-N | Low | Parent-directory swap between validation and read is still followed (see S-J). | After opening, compare `os.path.realpath(f"/proc/self/fd/{fd}")` (Linux) or re-`realpath` the path and require it to be inside the root before parsing; or open per component with `dir_fd` and `O_NOFOLLOW`. Test by swapping `src` for a symlink via the patched registry hook. | @Neo (before closeout, not blocking) |
| S-M | Info | Unchanged: `via index` hangs on a FIFO named `*.js`; hardlinks accepted. | `lstat` regular-file check in the indexer walk. | @Tank / @Neo |

### Verdict: **CLEARED** for Task 3.4. S-I, S-J (final component), S-K, S-L verified fixed; no Critical, High or Medium open. Low S-N and Info S-M carry to closeout. Phase 4 escaping list (section 16) still applies at gate 4.3.

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 13 files, 25 findings (0 errors, 25 warnings, all triaged benign, 0 to fix; 2 suppressed inline); Dart: GAP, not in diff; deps: pip-audit and npm audit, 0 vulnerabilities; secrets: gitleaks, 1 pre-existing accepted
security gate (phase 3): No blocking findings
Severity: Low | Verdict: No blocking findings | Owner: @Morpheus

## 18. S-N check (2026-12-16): commit `d118216`

Probes: scratchpad `t34/r1.py`; nothing in the repo edited.

- `read_file_under(root, rel, max)` (`untrusted_json.py:107`): rejects empty, `.`, `..`, empty segments and absolute paths up front; opens the root, then each directory with `O_DIRECTORY|O_NOFOLLOW` via `dir_fd`, then the file with `O_NONBLOCK|O_NOFOLLOW`; `fstat` regular and size cap on the checked fd; all fds closed in `finally`. Direct probes: `../x`, `src/../src/math.js`, `/etc/passwd`, `src//math.js`, `src/./math.js`, `` refused; `lnk/x.js` (symlinked directory) and `src/f.js` (final symlink) refused; directory refused (not regular); missing file reported as not found.
- Swap in the validation-to-read window (hook in `build_registry`): `src` replaced by a symlink to an outside directory, intermediate `src/deep` replaced, final `math.js` replaced by a symlink, replaced by a FIFO: each gives a clean "coverage path not readable" warning, nothing read outside, no hang. A 6 MiB file is read (link cap is 10 MiB, `MAX_LINK_SOURCE_BYTES`; bounded, Info). S-J regression: none.
- Usage: `import_js_contexts` passes `root=root_real`; `_read_source` uses `read_file_under` for JavaScript and `read_regular_file` (final-component no-follow) for the Python path, which still resolves its path first (residual Info, same as before). `js_body_ranges` and `_python_body_ranges` receive the already-read bytes; their own `read_bytes` runs only when no content is given (no import caller). Artefact files use `load_untrusted_json` (`lstat` + `O_NOFOLLOW` + inode check) as before.
- D1b (`js_body_ranges.py`, tree-sitter ranges) and D6 (`tests/conftest.py` autouse guard): no I/O, no input trust change; test-only guard.
- Scans: `make security` 0 issues (6 existing `nosec`); `make security-scan-js` 13 files, 25 warnings (unchanged, all triaged in section 17). `bobp make` stalled in disk wait on this host, so both were run with `make` directly.

S-N: **FIXED**. Task 3.4 stays CLEARED.

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 13 files, 25 findings (0 errors, 25 warnings, benign, 0 to fix); Dart: GAP, not in diff
security gate (phase 3): No blocking findings
Severity: Info | Verdict: No blocking findings | Owner: @Morpheus

## 19. Phase 4 gate (Task 4.6, 2026-12-16): commits `39c4a91`, `7bc285e`, `e29aa93`, `9cf1ada`, `9664db0`, `e86fd59`, `5a5e05d`, `2624a15`

Method: source read of `via/data/report/report.js`, `template.html`, `coverage_report.py` (render path), `coverage_unified.py`, `coverage_history.py`, `pyproject.toml`; `make security`, `make security-scan-js`, and one test file (`tests/unit/test_coverage_report_html.py`, 29 passed). No probes written.

### Conditions
| Cond | Result | Evidence |
|---|---|---|
| C10 `</script>`/`<!--`/U+2028/2029 | **PASS** | `_script_safe_json` maps `<`, `>`, `&`, U+2028, U+2029 to `\uXXXX` after `json.dumps` (which is also `ensure_ascii`). One `str.replace('__REPORT_DATA__', ...)`; the sentinel is absent from `report.js` and `</script`/`<!--` are absent from it (asserted by `test_coverage_report_html.py` lines 95-97, and `__REPORT_JS__` is substituted first in a single pass, so data cannot re-enter the template). HTML-parser round-trip test (one script, `JSON.parse` equals payload, no extra elements) passes. |
| C11(a) no `innerHTML`, DOM APIs only | **PASS** | `report.js` has no `innerHTML`, `outerHTML`, `insertAdjacent*`, `document.write`, `eval`, `new Function`, `srcdoc`, `href`, `src` assignment, `createContextualFragment` (grep, plus a static test asserting `innerHTML` absent). Elements come from `el()`/`svg()` using `createElement`, `createTextNode`, `textContent`, and `setAttribute` with `String(v)`. Dynamic attribute names are code-literal; SVG attrs are numeric `toFixed`. |
| C11(b) `lang` allow-list | **PASS** | Python: `LANGUAGE_ALLOW_LIST`, `REASONS` closed enum. JS: `safeLang` re-validates every `t.lang`, `f.lang`, `s[3]`, `languages` filtered by `LANGS`; unknown falls back to `python` (never used raw as class/data attribute). |
| C11(c) hash | **PASS** | `parseHash` checks the value against `available`, else `all`; the only write is `hashFor` which emits `#lang=` plus an allow-listed value via `history.replaceState`; hash text never reaches the DOM (unit and E2E tests with `<img onerror>` and attribute-breakout hashes). |
| C11(d) reason/detail | **PASS** | `_clean_text` strips Cc/Cf/Zl/Zp/Cs (ESC, CR/LF, bidi U+202E, zero width), collapses whitespace, caps 200 (300 for notes), replaces project root and `$HOME`; notes capped at 10. Display is `textContent`. |
| C11(e) | **PASS** | No `javascript:` URLs, no ids in `href`, no template-literal selectors built from data. |
| C15 / C4 report half | **PASS** | Tool versions: names allow-listed (`TOOL_NAMES`), values must fullmatch `[0-9A-Za-z.+\-]{1,32}` else `unknown` (stricter than `safe_display`; no install paths). Notes and details have root and home replaced. Canary-env and no-`str(root)`/`$HOME` tests exist. Env is never read into the payload. |
| C8 footer | **PASS** | Import footer is `_clean_text`-ed, capped, text only. |
| Parse warnings | **PASS (Info)** | The report shows only the integer count (`len(warnings)`); path and error strings are never embedded. Terminal text paths use `safe_display` (`coverage_report.py`, `coverage_run.py`). The HTML path does not call `safe_display`; `_clean_text` is equivalent for HTML text, so no gap. |
| `pyproject.toml` package data | **PASS** | `data/report/*.html` and `data/report/*.js` added next to `data/js/*.mjs`; static, no wildcard widening beyond those two extensions; the template is read from the package directory at import (not user-writable path), no network. Content is inert at install. |
| `[hidden]` CSS and template split | **PASS** | `[hidden] { display: none !important }` only restores UA behaviour for elements the author styles with `display`; no data-driven selector, no remote CSS/`url()`, no external `<script>`/`<link>`/`<img>` (only inline `<style>` and one inline `<script>`). The split into `template.html` plus `report.js` is joined at import by exact-token `str.replace`; both files are repo-owned. |

### JS SAST: 25 to 59 warnings (0 errors; 2 suppressed inline)
17 files now scanned. All 59 are warnings; 34 new are `detect-object-injection` in `report.js` (the rest are the existing `via_vitest_setup.mjs` / config / test lines triaged in sections 14-17). Classification of every `report.js` hit (35 lines listed in the scan, 1 of them a pre-listed function-call form):

- **Benign, closed-key reads, 31:** lookups keyed by `lang` after `safeLang` or `LANGS`/`available` filtering (`LANG_NAME`, `FILTER_LABEL`, `LANG_BADGE`, `SLOW_FLAG`, `kpisByLang`, `covByLang`, `cmp.by_lang`, `c[lang]`, `scope[l]` with `l` from `LANGS`), array indexing by numeric loop index (`targets[i]`, `starts[i]`, `s.rgb[j]`, `[0,1,2]`), and `tests[i]` over server-produced integer ids (a bad index yields `undefined`, which is `filter(Boolean)`-ed).
- **Prototype-key reads, no write, 3 sites (Info P4-3):** `SMELL_META[x]` (lines 408, 435) and `FLAG_META[key]` (834) are keyed by payload strings, so a key such as `constructor` returns an inherited function. Effect is `undefined` text or a thrown `hexToRgb(undefined)` (report fails to draw), never injection. Source is the Python classifier (closed vocabulary) or, for the previous-run scatter, the local history file (see P4-1).
- **Writes:** the only dynamic-key write is `c[t.lang] += 1` (line 238), with `c` a fixed literal and `t.lang` already `safeLang`-ed. No `obj[k] = v` from payload keys, no `Object.assign`, no `__proto__`, no merge or deep-copy helper; spreads (`{...t}`, `{...u}`) copy own enumerable keys into fresh objects, which cannot pollute `Object.prototype`. A JSON key named `__proto__` inside the `const DATA = {...}` literal sets that one object's prototype only (local, not global).

Conclusion: **0 real prototype-pollution or injection risk; 0 to fix.** The 34 new warnings are the expected cost of keyed lookup tables. A cheap hygiene option (not required): `Object.hasOwn(META, k)` before the lookup, or `Object.create(null)` tables, which would clear the 3 Info sites.

Scans: `make security` (bandit): 0 issues. `make security-scan-js`: 17 files, 59 warnings, 0 errors. Dart: GAP, not in diff. (`bobp make` worked this time, both via `bobp make`.) pip-audit/npm audit/gitleaks: no dependency or lockfile change in these commits (`pyproject.toml` package-data only), so not rerun; last results (0 vulnerabilities) stand.

### Findings
| ID | Sev | Finding | Fix | Owner |
|---|---|---|---|---|
| P4-1 | Low | `.via/coverage_history.json` is untrusted (a repo can ship `.via/`) and is parsed with no size cap, no symlink check, and no schema check. `build_comparison` does `float()`/`int()`/`set()`/`.get()` on raw values: a non-numeric string raises `ValueError` (caught, clean error), but a list/dict/null raises `TypeError`/`AttributeError` (traceback, no report). `prev_scatter` is copied into the payload unvalidated, so a malformed point (`null`, flag `constructor`) makes the front end throw while drawing the ghost points (availability only; text is still `textContent`, no XSS). `hist_path.write_text` follows a symlinked history file (arbitrary overwrite with via's JSON). Pre-existing behaviour moved from `coverage_report.py` (not a regression), but Sprint 29 now adds `by_lang`/`source_scope` fields to the same trust surface. | Neo: use `lstat` regular-file and size cap (16 MiB) for the read, refuse a symlinked history on write (same helper as C6/C8); coerce or drop a bad previous snapshot to "no previous" on any `TypeError`/`ValueError`/`AttributeError`; validate `prev_scatter` entries (`[str, number, number, known-flag]`, cap 20000) before embedding. | @Neo `*swe fix` (carry, not blocking) |
| P4-2 | Info | The report has no CSP. Everything is already inert, so this is defense in depth for a file that gets shared. | Add `<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; img-src data:">` to `template.html` (re-run E2E; nothing external is loaded). | @Neo, optional |
| P4-3 | Info | `SMELL_META`/`FLAG_META` prototype-key lookups (see above). | `Object.hasOwn` guard. | @Neo, optional |

**Test requests for Neo (no probes run here):** (1) history with `scatter_points`: `[null]`, `[["a","x",1,"constructor"]]`, `total_dur: []`, `by_lang: {"python": 1}`, `covered_keys: [[1]]` produces no traceback and a "no previous" comparison; (2) `.via/coverage_history.json` as a symlink and a >16 MiB file are not followed/read; (3) payload `prev_scatter` entry shape is validated.

### Verdict: **CLEARED** for Task 4.6. No Critical, High or Medium open. C10, C11, C15, C4 and C8 report halves verified. Low P4-1 and Info P4-2, P4-3 carry to closeout (Task C.1).

SAST: Python: bandit, 0 findings; JS/TS: eslint-plugin-security, 17 files, 59 findings (0 errors, 59 warnings, benign, 0 to fix, 34 new object-injection reads classified above); Dart: GAP, not in diff
security gate (phase 4): No blocking findings
Severity: Low | Verdict: No blocking findings | Owner: @Neo (P4-1), @Morpheus
