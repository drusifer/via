# SDLC Language Profile: JavaScript / TypeScript

This is a language-specific insert for sections 1–4 and 10 of `_template_SDLC.md`, not a separate
SDLC document. Copy the relevant facts into the shared SDLC template and remove this insert. Use the
package manager and lockfile already present in the repository; never mix managers.

## Toolchain and setup facts

- **Runtime:** Node `{version}` (default to latest stable unless explicitly pinned); record `engines.node` in `package.json` if constrained.
- **Manifest:** `package.json`; list the actual package manager and its single committed lockfile (when generated).
- **Environment:** `node_modules/` (normally ignored).
- **Install:** `{manager-specific install command}` (prefer latest compatible deps). Examples:
  `npm install`, `pnpm install`, or `yarn install`. Frozen installs (`npm ci`,
  `--frozen-lockfile`, `--immutable`) are optional only when explicitly requested.
- **Local commands:** invoke project scripts from Makefile targets; record exact existing targets
  and script names in the shared SDLC. Do not invent target names.
- **Dependencies:** document the selected manager's add/remove commands and commit `package.json`
  (and its generated lockfile if used). Avoid global installs and hand-editing lockfiles.
- **Conformance:** verify install/test targets succeed from clean, `package.json` (and any single
  generated lockfile) is committed to git, and tool/runtime declarations agree.

<!-- RUBRIC-START -->
## Check — SDLC-JS

- [ ] **PASS** — The profile uses one manager, its matching install command, and any generated lockfile consistently.
- [ ] **PASS** — Runtime declaration, manifest scripts, Makefile targets, dependency commands, and conformance steps describe this repository.
- [ ] **FAIL** — Any manager/lockfile mismatch or unsupported command remains; correct the profile and shared SDLC references.
<!-- RUBRIC-END -->
