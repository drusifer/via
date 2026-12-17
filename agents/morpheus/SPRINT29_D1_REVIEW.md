# Sprint 29 Task 6.3 D1 fix: diff review (Morpheus), commit 38b38f4

Verdict: APPROVE. `rubric LOOP_IMPL: SCOPE=S TESTS=S QUALITY=A DOCS=A HANDOFF=S`

## Architecture
- Plumbing is the right shape: `coverage_run._python_run_info` (producer) -> `normalize_run_info` (trust boundary,
  `_clean_roots`) -> `build_unified_quality_data` -> `_analyze(source_roots=)` -> `_compute_symbol_safety_net(roots=)`.
  Run info stays the single channel for "what the run measured"; no new global or DB column. Fail-open on unusable
  roots (None = whole project minus standard omits) is acceptable: it only widens, never leaks outside omits.
- `is_in_python_roots` lives next to `is_excluded_path` in source_roots (one owner of scope semantics). Dir / `.py`
  module / dotted-name forms match what `--source` accepts. Boundary check uses `name + '/'`, so `app` does not match `app2/`.
- `is_excluded_path` is reused as-is, so the symbol table and the module table now agree on omits (that was the defect).
- Golden payload: standalone `via coverage report` / legacy runs have no run_info -> roots None -> omits only; golden
  and unified report tests green here. JS branch untouched (`roots if lang == 'python' else None` at the call site and
  in normalize).

## Nits (non-blocking, backlog)
1. `_clean_roots` in coverage_unified re-implements segment/char checks that `source_roots` owns
   (`_check_characters`/`_check_segments`). Prefer a small `sanitize_roots` in source_roots later so one module owns
   root validity. Different contract (drops instead of raises), hence acceptable now.
2. `_python_run_info` mutates after construction; fine, but the roots list is the resolved `cov_sources`, so a root
   that is itself an omitted path (e.g. `build/lib`) yields an empty net, consistent with the module table.

## Whole-project question (decision)
Code is right, no change: `vendor_x/` and `scripts/` are not in the documented standard omit set, so `--source .`
and the auto whole-project fallback keep them (README line 182 and CHANGELOG say "same standard omits"). The only
imprecise phrase is CHANGELOG line 20 "test files and vendored code no longer appear as measured targets": true for
`node_modules`/`.venv`/`site-packages`/`build` and for project-local vendor dirs only when auto finds narrower roots.
Route to @Cypher: reword to "tests and dependency/build directories (...)" and add that a project-local vendor
directory is excluded only when auto narrows to real source roots (or pass --source). Docs-only, no code.
