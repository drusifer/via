<!--
mise.toml project toolchain template.
Owned by Tank (DevOps Engineer) — see .agents/skills/devops/SKILL.md and .agents/skills/build-env/SKILL.md.
Instantiate the fenced TOML block below as `mise.toml` at the repository root.
Replace `{placeholders}`, uncomment only the tools this repository actually uses, and remove this note, the Markdown wrapper, and the check block when creating the real `mise.toml`.
-->
# Template: `mise.toml` (Project Toolchain)

Declares project runtimes and CLI tools (defaulting to `"latest"` unless explicitly pinned) installed via `mise install` without system-wide installs or `sudo`. Reproducibility comes from committing `mise.toml` and the language package list/manifest (and generated lockfile if used) to git.

```toml
# Project toolchain for {Project}. Run `mise install` to install project runtimes and CLI tools.
# Install any OS-managed tools not managed by mise (e.g. {gcloud, ansible-playbook, or "None"})
# separately per docs/SDLC.md.

[tools]
task = "latest"
gitleaks = "latest"
# Language runtimes & package managers (uncomment what this project uses; default to "latest" unless explicitly pinned):
# python = "latest"
# uv = "latest"
# node = "latest"
# go = "latest"
# Infrastructure / ops CLIs (uncomment what this project uses; default to "latest" unless explicitly pinned):
# terraform = "latest"
# packer = "latest"
```

<!-- RUBRIC-START -->
## Check — MISE

- [ ] **PASS** — `PINS` (Are required tools declared with latest-by-default?): Declares `task` and `gitleaks` plus every project runtime and CLI tool that `mise` can manage, defaulting to `"latest"` unless the user explicitly requested a version pin (no backward-compat pinning).
- [ ] **PASS** — `PARITY` (Do tool declarations agree across the repo?): Every runtime and tool entry in `mise.toml` matches `docs/SDLC.md` and the language manifest (`requires-python`, `engines.node`, `go.mod`, etc.); any explicit pin is intentional and documented.
- [ ] **PASS** — `SCOPE` (Only real dependencies, zero secrets?): Contains only tools this project actually uses, with no commented-out boilerplate left over, no secrets/tokens, and no machine-local paths.
- [ ] **PASS** — `EXTERNAL` (Are non-mise prerequisites documented?): Any tool `mise` cannot install (OS packages, cloud SDKs) is noted in comments and in `docs/SDLC.md` Setup prerequisites.
- [ ] **PASS** — `CLEAN` (Does clean install work?): On a clean checkout, `mise install` succeeds without `sudo` and makes `task` and `gitleaks` available via `mise` shims.
- [ ] **FAIL** — Any required PASS condition is unmet or unsupported; cite the missing evidence and smallest correction.
<!-- RUBRIC-END -->
