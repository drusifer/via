# JS follow-up SDLC conformance

Author: Tank. Date: 2026-12-17. Scope: task.md F.C1.

## Verdict

Static mechanism conformance: PASS through `cfe8e2e`, including the additive report seam `1f1aa36`. Final F.C1 completion is pending Trin's final validation and the final Switch/Morpheus/Smith gates. This is a scoped check using valid existing evidence, not a new clean-environment rebuild or release readiness certification.

## Evidence

- `git diff 48532e2^..HEAD --stat -- Makefile pyproject.toml package.json package-lock.json .github/workflows .githooks .gitignore` is empty. The entire JS follow-up adds no manifest, lockfile, target, workflow, hook or ignore change.
- Added Python imports use existing VIA modules and standard-library `collections`, `dataclasses` and `typing`; tree-sitter remains an existing declared dependency. No new package manager, runtime, third-party import or installation path was introduced.
- `pyproject.toml` continues to discover `via*`, covering the new private parser module, and includes `data/report/*.js` and `data/report/*.html`; the report seam requires no packaging change.
- SDLC Section 3 target definitions still match the unchanged Makefile. `core.hooksPath` is `.githooks`; `.githooks/pre-commit` is executable and invokes staged, redacted gitleaks.
- `git check-ignore -v` confirms `.venv/`, `node_modules/`, `.mcp.json`, `.via/`, `dist/` and `build/` remain ignored. The only tracked workflow is release-only `.github/workflows/publish.yml`.
- Existing fix2 evidence: Python 3025 passed / 1 skipped, JS 206 passed, lint and Bandit green; Switch re-gate `5ab2ba4` cleared the unchanged parser/scope code. Trin re-check `9ab90ca` proved automatic stale-index recovery and a zero-failed dogfood report.
- Seam evidence `1f1aa36`: JS 209 passed and 38 Python report HTML/static-safety checks passed. Trin owns subsequent test restructuring and final test runs; Tank ran no overlapping tests, builds or scans.
- Unchanged dependency audit and packaging mechanism evidence remains in [Sprint 29 C.1](SPRINT29_C1_GATES.md). No release or fresh `dist` validation is claimed for this follow-up.

## Accepted decisions and remaining gate

The user rejected scripted wheel-equals-repo enforcement. Section 9 now records the accepted validation policy without a pending script or Switch-audit proposal. The rotated, invalid `.continue` key, removed folder and sole accepted historical fingerprint remain resolved; no history rewrite or additional suppression was introduced.

Before F.C1 is marked complete, attach final Trin JS/lint/E2E/test-coverage results and final Switch SAST/gate plus Morpheus and Smith verdicts. Reuse unchanged dependency evidence and do not run a redundant full suite or release target. Local commits only; no push, tag, version bump or publishing.

SDLC self-check: TRUE=PASS, WHOLE=PASS, CLEAN=PASS (existing clean-build evidence; no new mechanism), CLASS=PASS, CHECK=PASS, GAPS=PASS. Final runtime gate is explicitly pending above.

## Interrupted browser run and proposed bounded selection

Trin stopped the broad `bobp make test-e2e` run after repeated 30-second failures in `app.spec.js` and `coverage.spec.js`. Preserved log: gitignored `build/report-e2e-interrupted.out`. The log has test-level failures but no detailed exception/call stack, and failure directories contain no completed screenshots, error contexts or trace files. Server health readiness succeeded before 35 tests began. No port conflict, SQLite failure, browser-launch failure or navigation/CDN failure is proved by the persisted evidence.

Static findings: the app loads Google font stylesheets and dynamic jsDelivr D3/Mermaid scripts, while `report.spec.js` opens self-contained `file://` HTML. These are different test paths; a focused report run would directly validate the changed report. At inspection during the later dogfood run, `/tmp` used 3.0/4.0 GiB (76%), `/dev/shm` used 5.7 MiB/4.0 GiB (1%), `MemAvailable` was about 2.6 GiB, swap had 528 KiB free, and load was 6.94/11.00/6.23 on four cores. These current measurements do not establish the earlier failure cause. The kernel journal inspection found no matching OOM/Chromium crash entry in the run window. All browser/server children from the interrupted run were gone per Trin's process check.

### Proposal awaiting user approval

Classification: **Mechanism**, SDLC Section 6 (make-target behavior); requires Tank and user approval before applying. Tank recommends this optional argument forwarding so Trin can run the relevant report E2E without repeating unrelated failures. The default command remains unchanged. No dependency, server configuration or test assertion changes are proposed.

```diff
 test-e2e:
-	npx playwright test
+	npx playwright test $(E2E_ARGS)
```

After approval, use `bobp make test-e2e E2E_ARGS=tests/e2e/report.spec.js`. The existing target ignores this variable, so it must not be presented as working until the one-line patch is applied. Run only after Trin's current dogfood ends, with Trin retaining ownership of builds. A passing focused run would clear the report-specific browser check; it would not turn the interrupted broad app/coverage E2E run into a pass.

**Status:** Proposal only. Makefile unchanged; explicit user approval pending. No additional browser test, probe, server or scan was launched by Tank during diagnosis.
