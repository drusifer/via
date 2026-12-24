# VIA (`via-index`) — SDLC

How this project is built, tested, changed and released — the source of truth for change
management across the whole project. **Owned by Tank**; to change anything here,
ask `@Tank *devops sdlc <what and why>` — the mechanism and this document change together.

## 1. Toolchain

| | Python | JavaScript (Web UI tests) |
|---|---|---|
| Runtime version | `>=3.10` supported; project pinned to Python 3.15 (`mise.toml`, `.python-version`, venv created with `uv venv --python 3.15`; CI builds on 3.12) | Node.js `^22.22.2`, `^24.15.0`, or `>=26.0.0`; `mise.toml` pins Node.js 24.24.0 (npm 11.21.3 verification baseline) |
| Manifest | `pyproject.toml` | `package.json` |
| Lockfile | None — dependencies use minimum version pins in `pyproject.toml` | `package-lock.json` (committed) |
| Package manager | `pip` inside the uv-created `.venv` | `npm` |
| Local environment | `.venv/` (gitignored) | `node_modules/` (gitignored) |

Build mechanism: `mise.toml` declares the toolchain, `Taskfile.yml` holds every build task, and the `Makefile` is a thin shim that forwards `make <target>` and `bobp make <target>` to `task <target>`. Optional inputs (`FILE`, `ARGS`, `E2E_ARGS`, `DIR`, `PORT`, `PI_PATCH`) reach the tasks as environment variables set on the make command line. `mise.toml` pins `python = "3.15"`, `node = "24.24.0"` and tracks `task`, `uv` and `gitleaks` at `latest`. Python packages still install with `pip` (not `uv pip`) so installs behave as before; `uv` only creates the venv.

Other required tools:
- `mise` — installs the toolchain above (https://mise.jdx.dev); the shim puts its shims on `PATH`, so no `mise activate` is needed
- `gh` — GitHub CLI, required by `make release` to create GitHub Releases (not managed by mise)
- `bobp` — Bob Protocol CLI wrapper (`bobp make <target>`, `bobp chat`)

## 2. Setup

From a clean checkout:

```sh
make setup        # mise install: python, uv, node, task, gitleaks
make install-dev
make install-hooks
npm ci
make test
make test-js
```

Prerequisites outside `make setup` are `mise` itself and `gh` for releases. All installs go through make/Task targets. For `make test-e2e`, install Chromium with `npx playwright install chromium`, and run it with `VIA_PYTHON="$PWD/.venv/bin/python"` set: the report specs shell out to `python` and fail with `No module named 'via'` when the default interpreter is not the project venv.

## 3. Make targets

The [Makefile](../Makefile) is a thin shim: every target below is a task in [Taskfile.yml](../Taskfile.yml), reached by `make <target>`, `bobp make <target>` or `task <target>`. Agents run these targets through `bobp make <target>`. `make` with no target runs `help`, which prints `task --list`. A task that fails exits non-zero through the shim (make exit 2). `run: once` keeps shared prerequisites (for example `install-dev`) from running twice per invocation.

| Target | Runs | Notes |
|---|---|---|
| `setup` | `mise install` | installs the `mise.toml` toolchain (python 3.15, uv, node 24.24.0, task, gitleaks) |
| `all` | `install` + `test` | installs runtime package and runs full pytest suite |
| `venv` | `uv venv --seed --python 3.15 .venv` | creates `.venv/` via `.venv/venv.stamp` |
| `install` | `.venv/bin/python -m pip install -e .` | idempotent; installs runtime package |
| `install-dev` | `pip install -e ".[dev]"` | installs runtime + dev/build/lint/test/audit extras (including `pip-audit`) |
| `install-hooks` | `git config core.hooksPath .githooks` | enables gitleaks pre-commit hook |
| `install-system` | `pipx install --editable . --force` | optional global editable `via` CLI install |
| `test` | `pytest $(or $(FILE),tests/) $(ARGS)` | full Python suite or targeted `FILE=... ARGS=...` |
| `coverage` | `pytest --cov=via --cov-report=lcov:coverage/lcov.info` | terminal + LCOV export |
| `test-coverage` | `python -m via coverage run --source via -o coverage/via-test-quality-report.html -- -v tests/` (in `.venv`) | self-contained pipeline: index, pytest per-test coverage (branch-aware `covered-by` + `test_runs`), optional Vitest, import, and `coverage/via-test-quality-report.html`. Passes `--source via`, so JavaScript stays on `--source auto` and Vitest runs here when Node and local Vitest 4+ are present (otherwise it is skipped with a note; `--no-js` opts out). Executes project test code: see the trust-model note below |
| `test-js` | `npm test` | Vitest + jsdom unit tests for `via/web/static/` |
| `test-e2e` | `npx playwright test $(E2E_ARGS)` | Playwright browser E2E suite for the web UI; optional selection, e.g. `bobp make test-e2e E2E_ARGS=tests/e2e/report.spec.js`. Omitted `E2E_ARGS` runs the full suite as before |
| `ux-screenshots` | `UX_SNAPSHOTS=1 npx playwright test` | Playwright run that also writes UX review screenshots; Smith review aid, not a gate |
| `test-all` | `test` + `test-js` + `test-e2e` | runs all three suites sequentially |
| `lint-fast` | `ruff check via/ --select F401,F841,ERA` | fast hygiene check (~1s) |
| `lint` | `fix` + `ruff check` + `bandit -r via/` | medium hygiene + security check |
| `lint-slow` | `duplicates` + `security` + `dead-code` + `ruff` + `pylint` + `bandit` | full static analysis (the old Makefile named a nonexistent `vulture` prerequisite; it now runs `dead-code`) |
| `fix` | `ruff check --fix via/` | auto-fix ruff findings |
| `duplicates` | `pylint via/ --disable=all --enable=duplicate-code` | duplicate code check |
| `security` | `bandit -r via/ -c pyproject.toml` | Python Bandit static security scan |
| `security-scan-secrets` | `gitleaks detect --source . --no-banner` | git-aware secret scan across history |
| `security-scan-python` | `pip-audit` (in `.venv`) | audits installed Python dependencies; fails fast if `pip-audit` is missing |
| `security-scan-npm` | `npm audit --audit-level=high` | audits JS dev dependencies against `package-lock.json`; fails fast if `npm` is missing |
| `security-scan-js` | `node scripts/security-scan-js.mjs` (ESLint + `eslint-plugin-security` + `eslint-plugin-no-unsanitized`, config in `eslint.config.js`) | JS/TS/JSX/TSX SAST; fails on error-level findings, parse errors, or ZERO files scanned; fails with a `npm ci` message if deps are missing (never installs) |
| `security-scan` | `security-scan-secrets` + `security-scan-python` + `security-scan-npm` + `security-scan-js` | runs all build-time security scans (secrets, Python deps, npm deps, JS/TS SAST) |
| `dead-code` | `vulture via/ --min-confidence 80` | dead code detection |
| `via` | `.venv/bin/via $(ARGS)` | run project `via` CLI in `.venv` |
| `via-watch` | `via index -w $(DIR) --port $(PORT)` | watch mode + web UI (default port 7891) |
| `via-mcp-serve` | `via mcp serve $(DIR) --port $(PORT)` | MCP stdio server + watch + web UI |
| `dist` | `python -m build && twine check dist/*` | builds sdist + wheel into `dist/` |
| `release` | `dist` + tag `v<version>` + `git push` + `gh release create` | triggers GitHub Actions OIDC PyPI publish (`via-index` on `drew.gs.works`) |
| `deploy-forgejo` | `$(PI_PATCH)/cluster/scripts/forgejo-publish.sh pypi dist` | publishes wheel/sdist to private pi-patch Forgejo PyPI |
| `clean` | removes `.via/`, `.venv/`, `__pycache__`, `.pytest_cache`, `.coverage`, `htmlcov`, `coverage` | destructive clean (also removes `.venv/`) |
| `help` | `task --list` | default goal; lists each task with its `desc` |

**`test-coverage` trust model.** The Make target runs pytest and includes Vitest when Node.js and local Vitest 4+ are available. Managed Playwright is opt-in through `via coverage run` and also launches the configured web server. Run these commands only with trusted project tests, configuration and setup code, which execute unsandboxed with the inherited environment. VIA treats runner output, `.via/` and `.coverage*` as untrusted input. The generated HTML is a data artifact. `via index`, `query`, `serve`, `coverage import-contexts` and `coverage report` never execute project code. See [Running the Full Analysis](specs/test_coverage.md#running-the-full-analysis-via-coverage-run) for runner options and prerequisites.

Standard targets deliberately absent:
- `format` — formatting is handled through `make fix` (`ruff check --fix via/`).
- `distclean` — `make clean` already removes `.venv/` alongside build/test caches.

## 4. Dependencies

- **Add (Python):** add runtime packages to `[project].dependencies` or dev tools to `[project.optional-dependencies].dev` in `pyproject.toml`, then run `bobp make install-dev`.
- **Upgrade / remove (Python):** edit `pyproject.toml` and re-run `bobp make install-dev`.
- **Add / update (JS test tools):** run `npm install --save-dev <pkg>` / `npm uninstall <pkg>` so `package.json` and `package-lock.json` stay in sync.
- **Dev-only tools:** Python dev/lint/build tools live in `[project.optional-dependencies].dev`; JS test/E2E tools live in `package.json` `devDependencies`.
- **Commit afterwards:** `pyproject.toml` (Python); `package.json` + `package-lock.json` (JS).
- **Who:** Neo adds and bumps application dependencies. Switch owns vulnerability-driven dependency changes. A new package manager, language, or runtime version is a mechanism change — Tank's.

## 5. Quality gates

| Gate | Target | Required before |
|---|---|---|
| Python tests | `bobp make test` | every handoff to Trin; sprint close |
| JS unit tests | `bobp make test-js` | changes to `via/web/static/` or `via/web/template.py`; sprint close |
| Browser E2E tests | `bobp make test-e2e` | Smith usability review for web UI changes; sprint close |
| Fast lint | `bobp make lint-fast` | pre-handoff self-validation on touched files |
| Static security (Bandit) | `bobp make security` | security-relevant Python changes |
| Secret scan | `bobp make security-scan-secrets` (and `.githooks/pre-commit`) | every commit (staged) and before release (history) |
| Python dependency audit | `bobp make security-scan-python` | Python dependency changes; before release; sprint close |
| JS dependency audit | `bobp make security-scan-npm` | JS dependency changes; before release; sprint close |
| JS/TS SAST | `bobp make security-scan-js` | JS/TS source changes; before release; sprint close |
| Aggregate security scan | `bobp make security-scan` | before every PyPI / Forgejo release |
| Package build & check | `bobp make dist` | every PyPI / Forgejo release |

## 6. Change management

This document is the project's source of truth for how a change gets from request to done.
Where another document, skill or habit disagrees with it, this one wins — and the disagreement
is reported to Tank so one of them gets fixed.

### Change classes

| Class | Examples | Proposed by | Approved by | Must pass | Recorded in |
|---|---|---|---|---|---|
| Routine | feature, fix, refactor, docs, dependency bump via Section 4 | User / Cypher story | Trin UAT + Switch security gate + Morpheus review (+ Smith UX gate when user-facing) | Section 5 gates | `task.md`, `agents/CHAT.md`, commit |
| Mechanism | toolchain, manifest layout, make targets, gates, CI, this document | anyone via `@Tank *devops sdlc` | Tank + User | clean verification + Section 5 gates | `docs/SDLC.md`, `agents/CHAT.md`, commit |
| Release / deploy | version bump, PyPI or Forgejo publish | User / Tank | User (including GitHub `pypi` environment reviewer approval) | `bobp make dist` + applicable Section 5 gates | `via/__init__.py`, `CHANGELOG.md`, git tag + GitHub Release |
| Emergency | hotfix outside a sprint | User | User (may be reviewed post-hoc) | `bobp make test` at minimum | `agents/CHAT.md`, reviewed at next sprint close |

### Flow

1. **Request** — User initiates work; multi-step work uses Bob Protocol planning loops (`*plan sprint`) tracked in root `task.md`.
2. **Branch** — Default branch is `main`; work proceeds directly on `main` unless the user requests a feature branch.
3. **Implement** — Run build/test/lint commands through `bobp make <target>`; tests accompany behavior changes (TDD).
4. **Gate** — Applicable Section 5 gates pass before handoff.
5. **Review** — Trin verifies acceptance criteria, Switch runs security review, Morpheus approves architecture/code quality, and Smith tests user-facing UX.
6. **Integrate** — Agents commit, push, or tag only when directed by the user (or during an explicitly user-authorized `bobp make release`). Commit messages use Conventional Commits (`feat:`, `fix:`, `build:`, `docs:`, `chore:`).
7. **Record** — Update `task.md`, persona `state.md`, `agents/CHAT.md`, user docs (`docs/`, `README.md`), and `CHANGELOG.md` at sprint close.

### Rules

- Agents commit, push, or tag only when explicitly authorized by the user.
- Never commit secrets, `.venv/`, `.mcp.json`, `.via/`, `dist/`, `build/`, or generated coverage files.
- **Rollback:** back out an integrated bad change with `git revert <sha>`; PyPI releases are immutable, so fix forward with a new version bump.
- **Changing this document:** only Tank edits `docs/SDLC.md`; every edit updates the *Last verified* line.

## 7. Versioning and release

- **Version lives in:** `via/__init__.py` (`__version__`), read dynamically by `pyproject.toml` (`[tool.setuptools.dynamic]`).
- **Bumped:** by Tank/Cypher on explicit user release authorization (SemVer; PyPI versions are immutable).
- **Artifact:** `bobp make dist` produces `dist/via_index-<version>.tar.gz` and `dist/via_index-<version>-py3-none-any.whl` and validates both with `twine check dist/*`.
- **Public PyPI release:** `bobp make release` tags `v<version>`, pushes the tag, and creates a GitHub Release on `drusifer/via`. That triggers `.github/workflows/publish.yml`, which builds, smoke-tests the wheel in an isolated venv, and publishes `via-index` to PyPI (`drew.gs.works`) via OIDC trusted publishing after required reviewer approval on the `pypi` GitHub environment. `via-index 0.1.0` was published and verified on 2026-11-24.
- **Private Forgejo release:** `bobp make deploy-forgejo` publishes `dist/` to the local pi-patch Forgejo PyPI registry.

## 8. CI / deploy

- **Local-only verification (no push/PR CI workflow):** Tests, linting, and security scans run locally via `bobp make` before committing (plus `.githooks/pre-commit` for staged secrets). There is no push/PR GitHub Actions CI workflow.
- **`.github/workflows/publish.yml`** — runs on `release: [published]`. Uses least-privilege `permissions: { contents: read }` at top level, SHA-pinned actions, builds sdist + wheel, runs `twine check dist/*`, smoke-tests installing the wheel in a fresh venv (`via --help`), and publishes via `pypa/gh-action-pypi-publish` inside the `pypi` environment (`id-token: write`, required reviewer `drusifer`).

## 9. Known deviations

- **No Python lockfile:** `pyproject.toml` declares minimum version bounds without a committed `uv.lock` or `requirements.lock`; `make install-dev` resolves latest compatible versions with `pip`, and `make security-scan-python` (`pip-audit`) audits the installed `.venv` rather than an exported lockfile.
- **JS/TS SAST (`security-scan-js`):** security rules only (no style). Tool: ESLint 10 flat config + `eslint-plugin-security` + `eslint-plugin-no-unsanitized` (project sanitiser `esc()` registered as an accepted escape method) + `typescript-eslint` parser, so `.ts`/`.tsx`/`.jsx` are scanned too. Chosen over Semgrep because it is a pinned npm devDependency (lockfile-reproducible, no Python/binary install, no network at scan time). Output line: `SAST: JS/TS: eslint-plugin-security, <N> files, <M> findings`; `N = 0` is a gap and fails. `detect-object-injection` is warn-level (noisy, reported not gating); everything else is error. Inline suppressions are counted in the report and must carry a justification comment. Known limits: no taint tracking, and React `dangerouslySetInnerHTML` is not covered by these plugins (revisit when Sprint 29 adds TSX; consider `eslint-plugin-react` `react/no-danger`). Baseline at Sprint 29 close (2026-12-17): green, 17 files, 56 warnings (all `detect-object-injection`), 0 errors; the 4 `innerHTML` findings in `via/web/static/app.js` were fixed in Task 0.2b.
- **Accepted gitleaks history finding:** `.gitleaksignore` holds exactly one fingerprint, the `generic-api-key` that commit `9817f24` (2026-02-07) added at `.continue/agents/config.yaml:10`. The key was invalid and has since been rotated, and the `.continue/` folder was removed in `0454698`; history was deliberately not rewritten. `make security-scan-secrets` is green with it. This is the only suppression: no inline `gitleaks:allow`, no `.gitleaks.toml` and no CI bypass. A new finding must be fixed, not added to `.gitleaksignore`.
- **Accepted packaging validation:** the packaged `via/data/js/*.mjs` (`via_vitest_setup.mjs`, `via_v8_ranges.mjs`) are no longer digest-pinned (`SHA256SUMS` and `js-pins` were removed in the Capture Setup sprint). `dist`/`release` do not compare the built wheel against the repo copy; the user declined scripted wheel-equals-repo enforcement on 2026-12-17, and that decision stands.
- **`make clean` removes `.venv/`:** there is no separate `distclean` target; `make clean` performs a full environment clean.

## 10. Conformance check

Run by Tank at sprint close (`*devops sdlc-check`):

1. Verify `bobp make test` (Python), `bobp make test-js` (JS), and `bobp make test-e2e` (Playwright) pass against current code.
2. Verify `bobp make dist` builds sdist + wheel cleanly and passes `twine check dist/*` with zero unintended files in `dist/`.
3. Inspect `pyproject.toml` `[project].dependencies` vs. runtime imports in `via/` — confirm every third-party import is declared.
4. Confirm every target listed in Section 3 exists in `Taskfile.yml` (`task --list-all`), that `Makefile` is still only the forwarding shim, and that `mise.toml` pins match Section 1.
5. Confirm `.githooks/pre-commit` is executable and `git config core.hooksPath` returns `.githooks`.
6. Confirm `.venv/`, `node_modules/`, `.mcp.json`, `.via/`, `dist/`, and `build/` remain ignored in `.gitignore`.
7. Confirm Sprint changes followed Section 6 (proper gates, recorded in `task.md`, `agents/CHAT.md`, and docs).

---
*Last verified: 2026-12-23 by Tank (UT-2.2). `lint-fast`, Python 3234 passed, Vitest 246, Playwright 36 (with `VIA_PYTHON`), `dist` + Twine, `security-scan` all green; no new third-party import, manifests unchanged; wheel carries `via_vitest_setup.mjs`, `via_v8_ranges.mjs`, `capture_install.py`, `missing_inputs.py`. Build mechanism: mise + Task + Makefile shim (BLD-1).*
