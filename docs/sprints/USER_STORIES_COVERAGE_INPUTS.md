# Sprint Coverage Inputs: Standard Test-Data Imports (Tier 2 story + architecture)

Board prefix `CIN`. Tasks: root `task.md`, section "Sprint Coverage Inputs". Combined Cypher/Morpheus fast-track document (Tier 2); Smith reviews it at CIN-0.2 and Morpheus reviews the plan at CIN-0.3.

## Problem and decisions

VIA must not depend on being able to run every project's tests. It should import data the project's own tooling already produced, in standard file formats, and when something needed is absent say what is missing, why it matters and how to produce it.

User decisions (2026-12-22): per-test attribution only (no aggregate-only Cobertura or LCOV, since they cannot say which test covers which line); `via coverage run` stays as an optional convenience.

## Stories

### STORY-VIA-CIN-1: Import standard per-test coverage and results
As a maintainer of any Python project, I want `via coverage import-contexts` to read the files my own test run produced, so VIA never has to execute my tests.
- AC1: Accepts a `.coverage` SQLite file or coverage.py JSON (`coverage json --show-contexts`), detected by content, not extension.
- AC2: Reads JUnit XML (`--junit PATH` or discovered `junit.xml`) for per-test status and duration. VIA does not judge coverage quality: there is no id-mismatch warning, no percentage threshold, and no check that every test has a context (subprocess and end-to-end tests, and tests that only assert on a shared fixture, legitimately have none).
- AC3: Auto-discovers `coverage.json` and `junit.xml` candidates when no path is given.
- AC4: Untrusted input is bounded: size caps, DTD/ENTITY rejected, symlinks and non-regular files refused, ids rebuilt from classname/file, no code executed.

### STORY-VIA-CIN-2: Say what is missing and what to do
As a user without complete test data, I want a message naming what is absent and the exact command that produces it.
- AC1: Each message has `Missing:` or `Note:`, a `Why:` line and a `Fix:` line (command or config).
- AC2: Blocking cases write nothing: no coverage file, coverage without per-test contexts.
- AC3: Non-blocking cases import and print a note: no JUnit results (status and duration unknown).
- AC4: The same guidance appears on every surface that shows coverage: `import-contexts` (done), `via coverage report` (CIN-3.1), web coverage API and UI empty state (CIN-3.2). One source of wording: `coverage_inputs.MissingInput`.
- AC5: Wording is plain, names the files and commands, and does not blame the user (Smith review).

### STORY-VIA-CIN-3: Documented input contract
As a user I can read exactly which files VIA accepts and how to produce them (pytest `--cov-context=test --junitxml`, `coverage json --show-contexts`).
- AC1: `docs/specs/test_coverage.md`, `docs/USER_GUIDE.md`, `CHANGELOG.md` and `import-contexts --help` agree with the implemented behavior.

## Architecture

- `via/commands/coverage_inputs.py` is the single module for input readers and `MissingInput` guidance objects. `coverage.py` stays orchestration. XML/JSON readers import lazily so other commands do not load them.
- Input contract: per-test coverage = coverage.py contexts (SQLite or JSON). Results = JUnit XML. Identity key = pytest node id; JUnit node id is rebuilt from `classname`/`file`/`name`.
- Guidance is data (`what`, `why`, `fix`, `blocking`) rendered by one function so CLI, report and web share wording. The web path returns the objects in JSON (`missing_inputs`) and the UI renders them in the existing empty state; no new endpoints.
- Security: new untrusted parse surface (stdlib ElementTree with DTD/ENTITY pre-rejection, size caps; `json` with size cap). Gate by Switch plus `bobp make security-scan`. No new third-party dependency.
- Out of scope: Cobertura/LCOV, JS per-test inputs, changing `via coverage run`.

## Risks
- JUnit id mismatch across pytest versions/plugins (mitigated by the Missing count of tests without a coverage context, plus real end-to-end UAT).
- Python version: the project requires 3.15 or later, so there are no 3.14 conditionals; `via coverage run` always pins COVERAGE_CORE=ctrace unless the owner set it.
- Guidance becoming noisy in the web UI (Smith review).
