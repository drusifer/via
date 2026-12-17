# Sprint 29: ESLint ignore for agents/** (Tank)

Trigger: Trin Phase 6 UAT noted security-scan-js 59 vs Switch baseline 56 warnings.

Cause: `agents/trin/sprint29_phase5_screenshots/shot.mjs` (Trin evidence script, c9fe6a4) was linted as the 18th file, adding 3 `detect-non-literal-fs-filename` warnings.

Change: added `'agents/**'` to the ignores in `eslint.config.js` (agent evidence scripts are team artifacts, not shipped source).

Verification (`bobp make security-scan-js`, exit 0): 17 files, 56 findings (0 errors, 56 warnings, 2 suppressed inline). Matches Switch's baseline.

No production coverage lost: `shot.mjs` is the only JS/TS file under `agents/` (find, tracked and untracked); package.json, scripts/ and Makefile reference no `agents/` JS. All 17 remaining files are outside `agents/`.
