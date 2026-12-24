# Agent State

## Context
- Build mechanism is mise.toml + Taskfile.yml + thin Makefile shim (BLD-1 done 2026-12-23; .task/ gitignored). Decisions: pip kept (not uv pip); lint-slow runs dead-code; `make setup` = mise install; help = task --list. Not run live: clean, install-system, ux-screenshots, test-all.
- SDLC checks passed for CIN-6.1, CAP-3.2, UT-2.2 (latest: py 3234, Vitest 246, Playwright 36 with VIA_PYTHON=.venv python, lint-fast, dist+twine, security-scan clean). docs/SDLC.md "Last verified" is 2026-12-23 (UT-2.2); only Tank edits it.
- Wheel must carry via_vitest_setup.mjs, via_v8_ranges.mjs, capture_install.py, missing_inputs.py; no SHA256SUMS/js-pins anymore. Host mise shim env vars (__MISE_SHIM*) can leak into tests.
- Commit 23bf20c pushed by the user. No release done. No push, tag, release or version bump without explicit user authorization.
- Standing: do not reopen the rejected wheel-equals-repo enforcement or the accepted .continue gitleaks fingerprint.

## Current Task
- Idle. Last completed: UT-2.2 sdlc-check PASS, handed to Morpheus for UT-2.3.

## Next Steps
- On the next assignment, run `bobp handoff`-supplied brief; for `*devops sdlc-check` run lint-fast, test, test-js, security-scan, dist (+twine) and test-e2e with VIA_PYTHON set, via `bobp make` (never pipe its output).
- Check the new third-party imports against pyproject.toml and the wheel contents; edit docs/SDLC.md only if something became false, then update its Last verified line.
- Hand off via bobp chat to the next persona named in the brief.
