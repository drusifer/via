# Sprint 29 Phase 5 gate fixes (SEC-P5-1 Medium, P5-2 Low, P5-3 Info)

Tests first: `tests/unit/test_js_test_analyzer_bounds.py` (41 tests; 24 failed before the code, all pass after).
Full `make test` 2739 passed / 2 skipped, test-js, security (bandit 0), security-scan-js (56 warnings, unchanged baseline), lint all green.
Corpus (oracle, sweep), 5.3 repo test and 10,000-deep fixtures unchanged and green. Report JS untouched, so no e2e run.

## Caps (all documented in the module docstrings; a cap hit = "no entry" / "not available", never an exception)
`js_test_ids.py`
- `MAX_RUNTIME_ID` 4096 (existing), `MAX_TEMPLATE_CHARS` 8192 and `MAX_SUITE_DEPTH` 256: such a `suite > title` template is never tokenised and never matches.
- `MAX_PLACEHOLDERS` 32: more placeholders -> never matches (also with a valid expansion; documented trade-off).
- `MATCH_STEP_BUDGET` 200,000 per template, `LOOKUP_STEP_BUDGET` 1,000,000 per lookup (DP charges its work; over budget = no match / no entry).
- Numeric runs memoised per start position per lookup (`_Subject.number_ends`), so each `%d` token no longer re-runs `float()` on 32 slices per position (P5-1a).
- Prefilter by minimum length, first and last literal; adjacent literals merged; `lookup` memoised per runtime id (P5-1f).
- `tokenize_template` is linear (list buffer, no tuple-concat quadratic) (P5-1b).

`js_test_analyzer.py`
- `MAX_FILE_BYTES` 2 MiB (was 10 MiB): larger file -> `{}`.
- `MAX_PATH_ELEMENTS` 100,000: sum of `suite depth + 1` over keyed tests. Deviation from Switch's literal "skip tests deeper than 256": the 10,000-deep single-leaf fixture must stay green, so the cap is cumulative (depth-squared is what costs); 2,000 nested describes with a test per level keep ~446 shallow entries and drop the rest (P5-1c).
- Hook totals cached per scope from the nearest cached ancestor; `shared_helpers` is a frozenset shared by tests of one scope (P5-1d). Labels of `beforeAll`/`afterAll` name the suite path up to `MAX_LABEL_DEPTH` 16, deeper scopes get `(suite #N)` (unique, bounded).
- `_snippet` decodes at most 1024 bytes of the node (P5-1e).
- P5-2: `_read_regular_file`: `os.open(O_RDONLY|O_NONBLOCK|O_NOFOLLOW|O_CLOEXEC)`, `fstat` + `S_ISREG` (else `OSError`), read at most cap+1 bytes.

`via/commands/test_languages.py`
- P5-3: `_build_resolver` imports inside the try and catches `(OSError, ImportError, RuntimeError)`; the failure is cached as "no resolver" (report words it "not available").

## Switch's seven test requests
1 `%d`*300+Z vs 1000 digits; 2 200k-char / 100k `%%` / `%d` / `$a` titles; 3 2,000 nested describes (time, tracemalloc peak < 64 MB, entries bounded); 4 5,000 hooks x 5,000 tests; 5 `expect(f(` 10,000 deep; 6 FIFO (thread timeout, direct and via adapter), symlink, directory, /dev/null; 7 dispatch-aware call graph (follows `getattr(self, _DISPATCH...)` handler names; plus a self-check that it detects a cycle).
