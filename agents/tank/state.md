# Agent State

Keep this working-memory file current. Preserve exactly these three top-level sections; see the
State Management Protocol in `.agents/skills/bob-protocol/SKILL.md` for entry and exit steps.

## Context
- **Recent decisions & shipped commits (all on `origin/main`):**
  - `53ecc30`: Removed `.github/workflows/ci.yml` per user directive (local-only verification via `bobp make`; release-only `.github/workflows/publish.yml` retained). Updated `docs/SDLC.md` to match.
  - `86b47f7` (tag `v0.2.0`): Cut **`via-index 0.2.0`** (`via/__init__.py`, `via/core/constants.py`, `CHANGELOG.md`) after passing all Section 5 release gates (`pip-audit`: 0 vulns, `npm audit`: 0 vulns, `npm test`: 109 passed, `bobp make test-coverage`: 1,421 passed / 84% stmt+branch, `bobp make dist`: `twine check` PASSED, gitleaks staged clean).
  - Ran `bobp make release` -> created GitHub Release `https://github.com/drusifer/via/releases/tag/v0.2.0` -> `Publish to PyPI` Actions run `https://github.com/drusifer/via/actions/runs/45758333539` completed with **`success`**.
- **Key findings:**
  - `Makefile` `test-coverage` target is self-contained and idempotent (`rm -f .coverage .coverage.*` -> `via index .` -> `pytest --cov=via --cov-branch --cov-context=test` -> `via coverage import-contexts` -> `via coverage report`).
  - Pre-existing gitleaks history finding in commit `9817f24` (`.continue/agents/config.yaml:10`) remains tracked in `docs/SDLC.md` §9 (not packaged in `dist/*`).
  - Uncommitted files at checkpoint: only `agents/CHAT.md`, `agents/neo/state.md`, `agents/tank/state.md`.

## Current Task
- **2026-12-15 (latest):** Added JS/TS SAST: `eslint.config.js`, `scripts/security-scan-js.mjs`, Makefile `security-scan-js` (in `security-scan`), devDeps pinned in package.json/lock, docs/SDLC.md + scan-setup.md updated. Baseline: 4 errors (real, unescaped innerHTML interpolations in via/web/static/app.js lines 185/213/456/491) + 5 object-injection warnings; gate red until Neo fixes. Not committed. Handed to Switch/Neo.
- **Status:** Completed
- **Assigned to:** Tank
- **Started:** 2026-11-25
- **Description:** Release `via-index 0.2.0` to PyPI via `bobp make release` and GitHub OIDC trusted publishing.
- **Progress:**
  - [x] Pre-release security scans (`pip-audit` 0, `npm audit` 0), JS tests (109), and `bobp make dist` (`twine check` PASSED)
  - [x] Bumped version to `0.2.0` in `via/__init__.py`, `via/core/constants.py`, `CHANGELOG.md` and pushed (`86b47f7`)
  - [x] Tagged `v0.2.0`, created GitHub Release, and verified PyPI publish workflow (`45758333539`) succeeded
- **Blockers:** None
- **Consultations:** Neo, Switch.

## Next Steps
- **Immediate cold-start resume plan:**
  1. Check `git status -s` (only checkpoint files `agents/CHAT.md`, `agents/neo/state.md`, `agents/tank/state.md` modified).
  2. Optionally verify PyPI artifact live (`python -m venv /tmp/v && /tmp/v/bin/pip install via-index==0.2.0 && /tmp/v/bin/via --version`) or publish to local Forgejo (`bobp make deploy-forgejo`) if requested.
  3. Stand by for Sprint 29 SDLC/DevOps tasks.
- **Waiting on:** User direction.

---
*Last updated: 2026-11-26*


## Sprint 29 Task 0.4 (2026-12-15)
- Green baseline: pytest 1567 passed/2 skipped, vitest 129 passed, make security + security-scan-js clean (0 findings), ruff clean.
- Local commits on main (no push/tag/release): feat(coverage-run), fix(web) XSS, chore(security) js sast, chore(agents) docs/state.
- Untracked leftovers: none expected; .continue/ untouched (leaked key, user to rotate).

## Sprint 29 Task 6.1 DevOps (2026-12-17)
- docs/SDLC.md: rewrote stale `test-coverage` row (now `via coverage run --source via ...`, JS on auto), added trust-model + optional Node/Vitest 4+ prerequisite note.
- `test-coverage-js` NOT added: task.md does not describe it and a forced `--js-only` run errors without Node/Vitest (not node-less safe). Makefile `help` has no stale pipeline text; no Makefile change.
- Next: Trin Task 6.3 UAT after Neo legend.

## Sprint 29 Task C.1 (2026-12-17)
- Gates all green: test 2780+1 skipped, test-js 206, pip-audit/npm audit clean, security-scan-js 17/56/0, dist twine PASSED, C13 wheel==repo (manual). Gap: no scripted wheel-vs-repo check in dist (proposal for Switch audit). docs/SDLC.md refreshed. v0.3.0 readiness in agents/tank/SPRINT29_C1_GATES.md; no release done.
- Next: await user decision on v0.3.0; Mouse C.3 retro; Oracle chat archive last.
