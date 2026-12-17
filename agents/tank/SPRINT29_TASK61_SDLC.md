# Sprint 29 Task 6.1 (Tank)
- docs/SDLC.md target table: `test-coverage` row rewritten; new note on trust model (project code executed, unsandboxed) and optional JS prerequisites (Node on PATH, Vitest 4+, auto-skip, `--no-js`).
- `test-coverage-js` skipped: forced `--js-only` errors when Node/Vitest absent (coverage_run._forced_js_error), so not node-less safe; task.md only says "optional". Ad hoc: `bobp make via ARGS="coverage run --js-only"`.
- Makefile `help` auto-generated from `##` comments; no stale text. No Makefile edits.
