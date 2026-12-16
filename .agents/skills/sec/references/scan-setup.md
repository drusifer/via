---
name: scan-setup
description: Build-time scan targets, the gitleaks secrets hook, and SAST scanners for each language. Use when adding, checking, or repairing security-scan targets or the secrets hook.
---

# Scan setup

Every project gets scans for the ecosystems it uses, fronted by `make` targets and run through `bobp make <target>`:

| Scan | Typical tool | Target |
|---|---|---|
| Committed secrets (git-aware, never `--no-git`) | `gitleaks detect --source .` | `security-scan-secrets` |
| Python dependencies | `pip-audit` on the exported lockfile | `security-scan-python` |
| JavaScript dependencies | `npm audit` on the lockfile | `security-scan-npm` |
| JavaScript/TypeScript SAST (this repo) | ESLint + `eslint-plugin-security` + `eslint-plugin-no-unsanitized` via `scripts/security-scan-js.mjs` | `security-scan-js` |
| Project source code (SAST) | the scanner matched to each language | `security-scan-sast` |
| Aggregate | all of the above | `security-scan` |

## Setup procedure
1. Detect ecosystems from manifests (`pyproject.toml`, `package.json`, `go.mod`, `Cargo.toml`); add a scan target for each, in the project `Makefile`.
2. Scan only lockfile-pinned versions so results are reproducible. If an ecosystem has no lockfile, report it as a gap rather than auditing an unpinned tree.
3. Run through `bobp make`, never an uncaptured command. If a scanner is not installed, say so and name the install step; do not skip silently.
4. Record the targets and the gate ("`security-scan` clean before release") in `docs/SDLC.md`. Tank owns that document: post `@Tank *devops sdlc <change and why>`, or include the SDLC edit for Tank's review.

## Gitleaks is always set up

Switch verifies this at the start of every review, audit, or scan, and fixes any gap. Tank owns the secret-scanning standards. A missing or disabled hook is reported as a finding.

- [ ] `gitleaks` is on `PATH` (`gitleaks version`); if not, give the install step and stop the secrets scan as "not run".
- [ ] `.githooks/pre-commit` exists, is executable, and runs `gitleaks git --pre-commit --staged --redact` (shows the banner; fails if gitleaks is missing).
- [ ] The Makefile has `install-hooks` (`git config core.hooksPath .githooks`) and `security-scan-secrets`.
- [ ] `git config core.hooksPath` returns `.githooks`; if not, run `bobp make install-hooks`.
- [ ] Scans are git-aware (`gitleaks detect --source .`); `--no-git` is never used and `.env` files are never allowlisted.
- [ ] `security-scan-secrets` also scans uncommitted changes (`gitleaks git --pre-commit --redact .`, and again with `--staged`), and all gitleaks runs add `--ignore-gitleaks-allow`.
- [ ] Prove it works once after setup: stage a fake key in an ignored scratch file and confirm the hook exits non-zero, then unstage and delete it.

## SAST target (Tank)

`security-scan-sast`, included in `security-scan`, runs one scanner per language: Python Bandit; JS/TS ESLint with `eslint-plugin-security`; Go gosec (`-tests`); Rails Brakeman; Java SpotBugs with Find Security Bugs; C/C++ Flawfinder; .NET SDK security analyzers; PHP Psalm taint analysis. Rust Clippy and ShellCheck are lint-only. A configured Semgrep or CodeQL also counts (CodeQL needs a paid licence for private code).

- Fail on findings, errors, skipped files, or a missing scanner. Needed for some: Flawfinder `--error-level=1`, Semgrep `--error`, Clippy `-- -D warnings`, ESLint `--max-warnings 0`, .NET `-warnaserror`. Bandit exits 0 on skipped files.
- Report suppressed findings without failing on them: `--ignore-nosec` (Bandit), `-nosec=true` (gosec), `--show-ignored` (Brakeman), `--no-inline-config` (ESLint).
- Installing a scanner needs the user's approval; the scan itself installs nothing. Never upload code without approval.
- Prove it fails once with a seeded flaw.
