# Sprint Log

## Sprint Coverage Inputs (CIN) - 2026-12-23

Closed 2026-12-23 with no release (the user authorizes releases).

Tasks: CIN-0.1 to CIN-6.4 done (Tier 2, 7 phases). Complexity tally: L1 x10, L2 x9, L3 x4 (includes the added CIN-1.2 and CIN-1.3). Final gates: tests 3195, js 245, e2e 36, scans clean.

### Went well
- VIA now imports standard files (coverage.py SQLite or JSON, JUnit XML) and prints Missing/Note guidance on import, report and web.
- Security review found real defects early (UTF-16 DOCTYPE bypass, symlink and FIFO handling, digit parsing, JUnit memory) and all were fixed.
- Trin's real end-to-end run on a throwaway project found the Python 3.14 context loss.

### Went wrong
- VIA judged coverage: a 50% partial-context warning and a "none match" warning that nobody asked for. A QA suggestion was relayed and never challenged at any gate; both were later removed.
- The same agents repeatedly broke the edit-tools-only rule.
- Scope kept growing until the user said "stop adding things".
- Python 3.14 conditionals were added though the project requires 3.15.

### Process lessons
- Gates check "does it work"; add "is this VIA's job" to story and architecture reviews.
- Relay QA suggestions to the user before turning them into scope.
- Keep one config.

### Backlog carried forward
- BLD-1 (mise and Task behind a make shim) and BKL-CAPTURE-1 (including the seeded `[tool.via.coverage]` config).
- 12 existing C901 complexity warnings.
- `bobp update` drift.

## Sprint Capture Setup (CAP) - 2026-12-23

Closed 2026-12-23 with no release (the user authorizes releases). Tasks: CAP-0.1 to CAP-4.2 done. Final: tests 3207 passed and 1 skipped, JS green, lint-fast clean.

### Went well
- One config, and much deleted: wrapper, pins, config.json, roots hint, per-run copy. User steering towards less worked.

### Went wrong
- I sequenced Trin's end-to-end before CAP-2.2, so it could not test the import.
- Neo defaulted bare `via install` to every target including MCP; the conductor caught it.
- Taskfile detection without a YAML library is exact-shape only.
- Six repeated edit-rule slips earlier.

### Process lessons
- Put "is this VIA's job" in story and architecture reviews.
- Sequence verification after the implementation it checks.
- A default means the thing the user named, not everything.

### Backlog carried forward
- Empty Playwright project (D2 limit): reword or accept.
- Install does not name tasks (N3).
- 12 existing C901 warnings.
- pipx `via` 0.1.0 symlink warning.

## Sprint Unittest Support (UT) - 2026-12-23

Closed 2026-12-23 with no release (the user authorizes releases). Tasks: UT-0.1 to UT-3.2 done. Gates: tests 3234, JS 246, e2e 36, scans clean; understudy report 659 tests, 30 flagged after the assertion rule was narrowed to `assert(_|[A-Z])`.

### Went well
- The user's direction to group tests that share one run and keep per-test numbers honest.
- Diagnosis before fixing; one dotted-id function shared by JUnit and coverage.
- The real-project check on ../understudy found a false alarm, a stale-index effect, and a global assertion-counting bug that had flagged every unittest test.

### Went wrong
- We claimed VIA already handled shared fixtures without reading the code; it only reads pytest `@fixture`.
- A per-test "ran with no context" warning shipped with a hidden false positive and was removed.
- Neo broke the edit-tools-only rule again (a heredoc) and added a new MissingInput field right after one was removed.
- Smith's approved wording was reworked three times because the story promised more than v1 built.

### Process lessons
- Read the code before claiming a capability.
- Verify on a real project before the gate.
- The first message to the user states what is verified and what is inferred.

### Backlog carried forward
- Drop `MissingInput.repair` (always "Fix"; put "To add them" in the how text of `missing_results`); move the remaining builders into `core/missing_inputs.py`.
- Not covered in v1: pytest scoped fixtures and JS `beforeAll` groups; native unittest `setUpClass` attribution (empty context); per-test `setUp`, `tearDownClass`, inherited `setUpClass`, import-time data tests.
- 12 existing C901 warnings; pipx `via` symlink warning.
- A Playwright report from a config without `projects[]` is not imported.
