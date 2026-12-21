---
name: language-conventions
description: Per-language manifest, environment, and task conventions. Use when creating or changing a language-specific build environment.
---

## Language conventions

### Python

| Concern | Convention |
|---|---|
| Manifest | `pyproject.toml` with a PEP 621 `[project]` table. Tool config (`[tool.pytest.ini_options]`, `[tool.ruff]`, ...) goes in the same file. |
| Environment | `.venv/` at the repo root. |
| Package manager | `uv` for new Python projects. Preserve an existing project's chosen manager unless migration is explicitly requested; keep `poetry`/`pdm`/`hatch` when already established. |
| Dev dependencies | `[dependency-groups].dev` for new uv projects; preserve the existing project's dependency layout. |
| Install | `uv sync` (creates `.venv` and installs dependencies from `pyproject.toml`, preferring latest compatible versions; frozen/locked installs are optional only when explicitly requested). |
| CLI entry points | `[project.scripts]`, so `make install` puts the command in `.venv/bin/`. |
| Runtime version | `requires-python` in the manifest (prefer latest stable unless explicitly pinned). |
| Lockfile | Commit `uv.lock` when generated alongside `pyproject.toml` so the package list in git provides reproducibility; refresh it with `uv lock` when dependencies change. |

Notes:
- Use `uv run <command>` for project commands so they run in the managed environment.
- A Debian/Ubuntu/Raspberry Pi OS system Python may reject global `pip install` (PEP 668).
  Use the project environment; do not override the system guard.
- Create the venv with `--system-site-packages` only when a dependency is realistically available
  only from the OS package manager (hardware bindings, some GUI/GPU stacks). Record which
  packages depend on that, because the project is then not reproducible from the manifest alone.
- `sudo` drops the environment: a target that needs root must call the venv interpreter by path
  (`sudo .venv/bin/python ...`), never `sudo python3`.

```toml
# mise.toml
[tools]
task = "latest"
python = "latest"
uv = "latest"
gitleaks = "latest"
```

```yaml
# Taskfile.yml (fronted by a thin Makefile shim)
version: '3'

env:
  PATH: '{{.HOME}}/.local/share/mise/shims:{{.HOME}}/.local/bin:/snap/bin:{{.PATH}}'

tasks:
  default:
    aliases: [help]
    desc: Show available tasks
    silent: true
    cmds:
      - task --list

  install:
    desc: Sync the project environment from pyproject.toml
    cmds:
      - uv sync

  test:
    desc: Run the test suite
    cmds:
      - uv run pytest {{.CLI_ARGS}}

  distclean:
    desc: Remove build outputs and the virtualenv
    deps: [clean]
    cmds:
      - rm -rf .venv .task
```

### JavaScript / TypeScript

| Concern | Convention |
|---|---|
| Manifest | `package.json`. Tasks live in its `scripts`; `Taskfile.yml` calls those scripts rather than duplicating their commands. |
| Environment | `node_modules/` at the repo root. |
| Package manager | Whichever lockfile is present: `package-lock.json` → npm, `pnpm-lock.yaml` → pnpm, `yarn.lock` → yarn, `bun.lock`/`bun.lockb` → bun. If none, npm. Honour a `packageManager` field if set. |
| Dev dependencies | `devDependencies`. |
| Install | Standard manifest install: `npm install`, `pnpm install`, `yarn install` (prefer latest compatible deps). Frozen installs (`npm ci`, `pnpm install --frozen-lockfile`, `yarn install --immutable`) are optional only when explicitly requested. |
| CLI entry points | `bin` in `package.json`; run local tools with `npx`/`pnpm exec`, never a global install. |
| Runtime version | `engines.node` in the manifest when needed (prefer latest stable unless explicitly pinned). |
| Lockfile | Commit the generated lockfile alongside `package.json` so the package list in git provides reproducibility. |

```yaml
# Taskfile.yml (fronted by a thin Makefile shim)
tasks:
  install:
    desc: Install dependencies from package.json
    cmds:
      - npm install

  test:
    desc: Run the test suite
    cmds:
      - npm run test -- {{.CLI_ARGS}}

  lint:
    desc: Static checks
    cmds:
      - npm run lint
```

### Go

| Concern | Convention |
|---|---|
| Manifest / lockfile | `go.mod` / `go.sum`, both committed. |
| Environment | The module cache is managed by the toolchain; nothing project-local to create. |
| Install | `go mod download` (and `go mod tidy` when the manifest is first written). |
| Tasks | `go test ./...`, `go vet ./...`, `gofmt -l .`, `go build ./...`. |
| Runtime version | The `go` directive in `go.mod` (prefer latest stable unless explicitly pinned). |

### Rust

| Concern | Convention |
|---|---|
| Manifest / lockfile | `Cargo.toml` / `Cargo.lock` (commit the lockfile for binaries; for libraries follow the repo's existing choice). |
| Environment | `target/`, gitignored. |
| Install | `cargo fetch`. |
| Tasks | `cargo test`, `cargo clippy -- -D warnings`, `cargo fmt`, `cargo build --release`. |
| Runtime version | `rust-toolchain.toml` if an explicit toolchain selection is needed (otherwise default to latest stable). |

### Anything else

Answer five questions from the language's official documentation, then fill in the same table:
what is the manifest, is there a lockfile, where does a project-local environment live, what is
the canonical install command, and how the runtime version is declared (defaulting to latest stable unless explicitly pinned). If the ecosystem has
competing tools and the repo gives no hint, choose the one the language's own docs present first
and state that in the handoff.
