# Sprint 29 Task C.1 - SDLC conformance and full gates (Tank, 2026-12-17)

Machine quiet before start: no pytest/vitest/playwright processes (only the harness MCP server); stale `/tmp/pytest-of-drusifer` (3 dirs from 14:00-14:06) removed; removed again after the run. `.continue/` untouched.

## Gate results

| Gate | Command | Result |
|---|---|---|
| Python tests | `bobp make test` | PASS: 2780 passed, 1 skipped, 273 warnings, 173.77s; TOTAL 88% (matches Neo's expected 2780 + 1) |
| JS tests | `bobp make test-js` | PASS: 4 files, 206 tests |
| Python dep audit | `bobp make security-scan-python` | PASS: pip-audit, no known vulnerabilities |
| npm dep audit | `bobp make security-scan-npm` | PASS: `npm audit --audit-level=high`, 0 vulnerabilities |
| JS SAST | `bobp make security-scan-js` | PASS: 17 files, 56 findings (0 errors, 56 warnings, 2 suppressed inline) - exactly the expected 17/56/0 |
| Build | `bobp make dist` | PASS: sdist + wheel built, `twine check` PASSED on both |
| npm audit re-run | (lockfile) | `package-lock.json` last changed in `bdcfc0c` (2026-12-15) and is unchanged in the working tree; the audit above was run anyway and is clean |
| Secrets | `security-scan-secrets` | Not run (not in the C.1 verification list). Known accepted finding `.continue/agents/config.yaml:10` unchanged and not packaged |

## C13 wheel check (packaged JS equals repo copy)

Compared sha256 of every file under `via/data/` and `via/web/static/` in `dist/via_index-0.2.0-py3-none-any.whl` to the repo copy: all 6 identical (`via_vitest_setup.mjs`, `vitest.via.config.mjs`, `report.js`, `template.html`, `app.js`, `utils.js`). Both packaged `.mjs` also equal the `SHA256SUMS` pins (`ac97e905...`, `82478666...`), and the sdist copies of both match the repo. Hash-pin test `test_packaged_js_matches_the_pinned_digests` is green (inside the 2780).

Gap (not fixed, needs a Switch audit before it touches the release path): no `dist`/`release` step performs this wheel-vs-repo comparison automatically, so "release rejected on mismatch" is currently enforced only by the repo-vs-pin unit test plus this manual check. `SHA256SUMS` is not packaged (package-data lists only `data/js/*.mjs`). Recorded in `docs/SDLC.md` section 9; proposal: a small script run by `dist` that fails on any wheel/repo digest difference. Hand to `@Switch *sec audit` then Neo/Tank if wanted for Sprint 30.

## SDLC conformance (`docs/SDLC.md` section 10)

Every make target named in section 3 exists in `Makefile`; `.githooks/pre-commit` executable and `core.hooksPath=.githooks`; `.venv/`, `node_modules/`, `.mcp.json`, `.via/`, `dist/`, `build/` ignored; no CI workflow other than release-only `publish.yml`. `docs/SDLC.md` updated: stale "gate is red" SAST baseline replaced with the Sprint 29 result, C13 gap added to section 9, `Last verified` refreshed.

## v0.3.0 packaging readiness (facts for the user's decision; nothing done)

- Version today: `via/__init__.py` `__version__ = "0.2.0"` (pyproject reads it dynamically; `core/constants.py` no longer holds a version). Latest tag `v0.2.0`.
- Built artifacts (local only, gitignored, not committed): `dist/via_index-0.2.0.tar.gz` (293,939 B) and `dist/via_index-0.2.0-py3-none-any.whl` (325,419 B). They carry the 0.2.0 name because the version was not bumped, so they contain Sprint 29 code under the old version number.
- `CHANGELOG.md`: Sprint 29 entries are under `## [Unreleased]` (Added / Changed incl. the `--source auto` default behavior change / Fixed). A release needs them renamed to `## [0.3.0] - <date>`.
- A 0.3.0 release would need, in order: (1) user authorization and version bump in `via/__init__.py` (minor bump is warranted by the `--source auto` default change); (2) CHANGELOG `[Unreleased]` -> `[0.3.0]`; (3) commit; (4) `bobp make dist` re-run so artifacts are named 0.3.0, re-check C13; (5) push `main` (`make release` requires HEAD == `origin/main`, branch `main`, clean package files; HEAD is currently 36 commits ahead of `origin/main`); (6) `bobp make release` tags `v0.3.0`, pushes the tag and creates the GitHub Release, triggering `publish.yml` (OIDC, requires reviewer approval on the `pypi` environment). PyPI versions are immutable. Optional: `bobp make deploy-forgejo` for the local registry.
- Pre-release security gate per Tank/Switch standard: scans are green today; Switch `*sec audit` is requested before changing release pipelines (not needed for a plain release).
- None of the above has been done: no version bump, no tag, no push, no publish.
