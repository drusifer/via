---
name: dependencies
description: Triage, safe fixes, and expiring risk acceptance for vulnerable dependencies. Use when a dependency audit reports a finding or an accepted risk needs checking.
---

# Vulnerable dependencies

## Triage
1. Identify whether it is **direct** or **transitive**, its **scope** (runtime or dev/tooling), the advisory, and whether the vulnerable code path is reachable here.
2. Rate severity for *this project*, not only the advisory score. A dev-only tool with denial-of-service risk differs from a runtime package parsing untrusted input.
3. Choose the least disruptive fix, in order:
   1. **Upgrade** to the patched release of the same package.
   2. **Override or pin** a patched transitive version (npm `overrides`, uv constraints) when the parent has not caught up.
   3. **Swap** to a maintained alternative with equivalent behavior.
   4. **Remove** the dependency if it is unused or trivial to replace.
4. **Never "fix" with a downgrade** to a much older or unrelated release (for example a tool's suggested `--force` fix that installs an ancient major version). Report it instead.

## Apply the change safely
- Make one dependency change at a time, using the ecosystem's own tool (`uv add`/`uv remove`/`uv lock`, `npm install`/`npm uninstall`), so the lockfile updates with the manifest.
- Run `bobp make test` and the relevant scan before and after; the change is done when the scan is clean and tests still pass.
- If an API change breaks application code, stop: give Neo the failing tests and a proposed patch.
- Escalate to the user before: a major-version jump that changes behavior, removing a package the product depends on, or accepting a finding that has no fix.
- Record every finding and dependency change in `agents/switch/findings/` using `agents/templates/_template_SECURITY_FINDING.md`, including advisory ID, old and new versions, test result, and the Next Action table.

## Accepting risk

Secrets have no acceptance path (see Gotchas in the `sec` skill). Dependency advisories (npm and Python) may be accepted, **only by the user**, always with an expiry. The preferred fix is still to upgrade, swap, or remove the package.

- `tools/audit_gate.py` backs both `security-scan-npm` and `security-scan-python`. Python advisories count as blocking (pip-audit gives no severity) until fixed or accepted. Never add `--ignore-vuln` or an ignore file outside the gate.
- **Every acceptance has an expiration date** (`expires`, YYYY-MM-DD, at most 90 days after it is granted; default 90). After that date it no longer counts: the gate blocks again until the user renews it with a fresh review or the risk is fixed. Switch warns 14 days ahead, lists expired acceptances as open blocking findings in every review, and never records an acceptance without an expiry.
- Record an accepted advisory (match by GHSA, PYSEC, or CVE id) in `agents/switch/accepted-risks.json` (id, package, finding, who and when, reason, `expires`, re-check trigger); the gate then notes it instead of failing, and any new advisory still blocks.
- Record the accepted finding with its reason, scope, and a re-check trigger (for example, "re-run when the upstream package publishes a release that bumps the affected dependency"). An accepted High finding stays visible in `agents/switch/state.md`.
