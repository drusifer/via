# BKL-CAPTURE-1: Simple capture setup and one all-language import (Tier 2: story + architecture)

Status: revised after Smith Gate 1 reject; architecture approved by Morpheus. Contract: "Files the project must produce" in `docs/specs/test_coverage.md`.

## User story

As a project owner, I run `via install` once (from my Task or mise setup) and get a small, safe set of VIA-owned files, so that my own pytest, Vitest and Playwright runs produce what VIA needs and a single import command reads them all, with clear guidance when something is missing.

## Acceptance criteria

1. `via install` installs the coverage target by default, next to `mcp` in `via/commands/install.py`. Running it twice leaves owner-edited files unchanged.
2. It writes `[tool.via.coverage]` in `pyproject.toml` with the single key `source`, only when the table is absent. `source` is seeded once from `[tool.coverage.run]` `source`/`source_pkgs`, else the build config's packages, else the index guess; if nothing seeds it, the import prints a Missing message telling the owner to set `source`. At runtime VIA reads only that table; an explicit CLI flag overrides it.
3. Each install regenerates the VIA-owned Vitest setup file, V8 range helper and `Taskfile.via.yml` in gitignored `.via/js/`. The Taskfile runs pytest (`--cov --cov-context=test --junitxml`, `COVERAGE_CORE=ctrace`), Vitest with the setup file, and Playwright with the JSON reporter.
4. With a `Taskfile.yml`, install adds one `includes:` line, only if absent; owner tasks are never edited. With none, install prints the commands and edits nothing.
5. Owner steps and guidance: the owner adds `setupFiles: ['./.via/js/via_vitest_setup.mjs']` to the Vitest config once (install prints the line each run). When the setup file is absent or the Vitest setup file has recorded no per-test data, the Missing/Note message says to run `via install` or add that line.
6. If install cannot write (read-only `pyproject.toml` or `.via/js/`) it exits non-zero with `Error: cannot write <path>: <reason>. Fix: make it writable, or set [tool.via.coverage] source by hand.`, leaving nothing half-written. An existing table is not a failure: `Note: [tool.via.coverage] already present, left unchanged.`
7. One import command reads every input it finds (Python, Vitest, Playwright) and prints Missing/Note guidance (what is missing, how to fix it) for each absent input. It validates inputs and never judges coverage.
8. Removed: `vitest.via.config.mjs`, `.via/js/config.json`, the roots hint and `VIA_JS_ROOTS`, the `SHA256SUMS` pins with their test and `make js-pins`, and the per-run `prepare_workspace` copy; importer exclusion defaults stay in code. CHANGELOG records the breaking `via coverage run` change: JS users run `via install` once and add the `setupFiles` line.

## Scope

In: items above; docs/specs/test_coverage.md "Files the project must produce" updated (Oracle review).
Out: manifest, wrapper config, extra config keys, version pins, DOM inventory changes, an exclude key, a DOM mapping/fixture, coverage judgment, Makefile/mise.toml editing (print commands only).

## Risks

- Removing pins drops integrity checks on generated JS; the files are now regenerated from the installed package, so the trust boundary is the installed version. Switch to confirm (`@Switch`).
- Editing `Taskfile.yml` (one `includes:` line) touches an owner file; must be idempotent and skipped if present (`@Tank`).
- Seeded `source` may be wrong for odd layouts; mitigated by owner edit and the Missing message.
- Generated files run in the owner's test process (existing trust model in SDLC section 3).

## Architecture (Morpheus 2026-12-23: APPROVE with simplifications; supersedes the proposal)

**Principle: fewest files, keys and steps.** Install writes into gitignored `.via/js/`; nothing tracked changes except by the owner.

- **One config key, `source`**, seeded only when the table is absent. The importer already discovers `.coverage`/`coverage.json` and JUnit; the JS dir is the fixed `.via/js`; the generated task chooses the Playwright JSON path.
- **Two Vitest files stay two** (`via_vitest_setup.mjs`, `via_v8_ranges.mjs`; the ranges file has its own unit test). Generated into `.via/js/` with `Taskfile.via.yml`. The wrapper is deleted.
- **No Taskfile:** print the commands and the `setupFiles` line; edit nothing. Otherwise one idempotent `includes:` line.
- **Task flags replace the wrapper:** `vitest run --pool=forks --isolate --reporter=default --reporter=json --outputFile.json=.via/js/results.json --coverage.enabled=false` (verify names in CAP-1.2). Vitest has no CLI flag for `setupFiles` (verify in CAP-1.2).
- **`config.json` can go:** `coverage_js_import._excluded_by_location` already enforces the hard rules, auto exclusions and roots authoritatively; the setup file's `config.json`/`VIA_JS_ROOTS` use is an early prune. Keep only its static hard rule (node_modules/.via/.git, test files). Remove the matching code in `via_vitest_setup.mjs`, `js_runner`, `coverage_js_import` (`_env_roots`, `_roots_json_patterns`, env/roots.json branches, `ROOTS_FIX`), `coverage_run._coverage_include_from_run` and the `coverage.py` help text. Roots then come from the run context, `source` or auto-detection.
- **`via coverage run`:** `prepare_workspace` only ensures `.via/js`, empties `cov/` and deletes `results.json`; `build_argv` drops `--config`; the setup file derives its output dir from its own location. It requires `via install` once; an empty `cov/` adds a Fix line (run `via install`, add the `setupFiles` line). Breaking: CHANGELOG.
- **`install.py`:** add `CoverageInstallTarget` to `INSTALL_TARGETS`; `via install` with no target runs both. No new framework.
- **Pins:** `SHA256SUMS` is read only by its test. Delete file, test, `js-pins` (Makefile and Taskfile) and SDLC section 9 text; keep the no-network/eval test. Trust boundary becomes the installed version (Switch confirms).

**Files to change (for Mouse)**
| Phase | Task | Owner / Level | Files |
|---|---|---|---|
| 1 | CAP-1.1 install target and config reader | Neo L2 | `via/commands/install.py`, new `via/commands/capture_install.py` (writer, Taskfile include, `load_capture_config`, source seeding), `pyproject.toml` read via `coverage_rc` tomllib helper; tests `tests/unit/test_capture_install.py` |
| 1 | CAP-1.2 generated artifacts and task | Neo L2 | `via/data/js/via_vitest_setup.mjs`, `via/data/js/via_v8_ranges.mjs` (templates), Taskfile template, delete `via/data/js/vitest.via.config.mjs`; `tests/js/v8-ranges.test.js` stays |
| 2 | CAP-2.1 remove wrapper path, pins, roots hint | Neo L2 | `js_runner.py`, `coverage_js_import.py`, `coverage_run.py`, `coverage.py` help, `source_roots.py` harness basenames, delete `SHA256SUMS`, pin test, `js-pins` targets; update `test_js_runner.py`, `test_js_capture.py`, `test_coverage_import_js*.py`, `test_js_report_scope.py`, `test_source_roots.py`, `test_js_source_roots.py`, `test_coverage_run_matrix.py` |
| 2 | CAP-2.2 one import prints all Missing/Note | Neo L2 | importer entry in `coverage.py`; Playwright/JS inputs reported with `MissingInput` |
| 3 | CAP-3.1 gates | Trin L2, Switch L2, Tank review | e2e on a throwaway project (pytest, Vitest, Playwright), security review of generated files and `Taskfile` include, SDLC/Taskfile cleanup; Oracle updates `docs/specs/test_coverage.md`, CHANGELOG |

**ADR:** none new needed; add one line to ADR-29-1 consequences in `docs/DECISIONS.md` when CAP-2.1 lands (wrapper and per-run copy superseded).

## Open question for the user

None required. Assumption to reverse if wrong: the owner adds one `setupFiles` line to their Vitest config by hand.
