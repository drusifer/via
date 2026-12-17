# Sprint 29 Task 6.1: what Cypher changed and what is handed off

## Done by Cypher (prose only, uncommitted; Bob commits)
- CHANGELOG.md [Unreleased]: new Added (vitest automatic, JS assertion analysis incl. NO MATCHER / NOT-THROW ONLY, --source/--js-source, Parse warnings), Changed (`--source auto` default flip from v0.2.0 whole-project, `--source .` / `--js-source .` restore), Fixed (.tsx JSX), Security (trust model). Stale "assertion analysis: not available for JS" reworded.
- README.md: Features bullet, new "Test Coverage Analysis" section (runs vitest automatically, flags, default flip, optional JS prerequisites, trust model), Requirements line.
- docs/specs/test_coverage.md (the docs/ coverage section): "Running the Full Analysis" (trust model, JS prerequisites, --source/--js-source table, precedence, fallback Note and omit list, Source scope, Parse warnings and .tsx, JS smells). docs/USER_GUIDE.md index entry 8.
- pyproject.toml: comment above the `coverage` extra listing the optional JS prerequisites (Node.js on PATH, Vitest 4+ local; no coverage provider package needed).
- via/commands/coverage_run.py `RUN_EPILOG` (a help string): trust-model paragraph in `via coverage run --help`. `tests/unit/test_coverage_run_matrix.py` passes (105).
- task.md Task 5.3 and SPRINT29_USER_STORIES.md STORY-VIA-290 AC5 (+ context line): "109" -> "~188".

## To @Neo (code): report legend and Agent Instructions 1.5
agents/cypher/SPRINT29_TASK61_LEGEND_COPY.md (exact HTML copy A and B, tests to add).

## To @Tank: docs/SDLC.md target table
1. `test-coverage` row is stale. The Makefile recipe is now `python -m via coverage run --source via -o coverage/via-test-quality-report.html -- -v tests/` (self-contained pipeline: index, pytest per-test coverage, optional vitest, import, report), not the clean + index + pytest + import-contexts + report list. Rewrite the Runs/Notes cells. Note: because `--source auto` is now the default and this recipe passes `--source via`, JavaScript stays on auto, so vitest runs on this repo too.
2. Add a short note that `via coverage run` executes project code (trust model) and that the optional Node/Vitest 4+ prerequisite is auto-skipped when absent (`--no-js`).
3. Optional (Task 6.1 text): a `test-coverage-js` target; Task 2.3 already proved the node-less path, so only add it if you want a JS-only convenience target (`via coverage run --no-python`). If added, add the table row and a `.PHONY` entry.
4. Check `help` target text in the Makefile for the same stale pipeline description.

## To @Oracle: groom
Task 6.1 does not require grooming; optional: link docs/specs/test_coverage.md "Running the Full Analysis" from docs/DOMAIN.md glossary if "source scope" / "per-test coverage" terms exist, and archive agents/cypher/SPRINT29_PHASE4_DECISIONS.md at sprint close. Only if you have capacity; not a gate.

## Pending
@Trin Task 6.3 UAT after Neo (legend) and Tank (SDLC) land.
