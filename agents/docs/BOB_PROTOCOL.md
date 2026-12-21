TL;DR: BobProtocol is a reusable Agent Skills framework (`.agents/skills/`). Invoke personas with `*chat`, Bloop commands (`*fix`, `*impl`, `*plan sprint`), or direct skill triggers. State persists per-persona in `agents/[persona]/state.md`.

# BobProtocol: Multi-Persona AI Development Framework

A reusable multi-harness agent-skills framework that orchestrates a team of specialized AI personas. One LLM dynamically switches between 10 expert roles based on task context, with persistent state and structured handoffs across sessions.

## How It Works

Each persona is a harness subagent (**who** does the work) that points at one role skill (**how** each command runs: `swe`, `devops`, `qa`, `sec`, `lead`, `pm`, `sm`, `doc`, `user`, `prompt`). Both use standard YAML frontmatter for `name` and `description`:
- Persona subagents hold identity, values, sayings and handoff boundaries
- Role skills hold a command interface and a step-by-step procedure, with recovery, for every `*prefix command`
- State files in `agents/[persona]/` — the only memory that survives context clears and session restarts

All coordination flows through `agents/CHAT.md` — a shared team log that every persona reads on entry.

## The Team

| Persona | Role | Prefix | Responsibility |
|---------|------|--------|----------------|
| **Neo** | Senior SWE | `*swe` | Implementation, debugging, coding |
| **Morpheus** | Tech Lead | `*lead` | Architecture, design decisions, code review |
| **Trin** | QA Guardian | `*qa` | Testing, quality gates, coverage |
| **Oracle** | Knowledge Officer | `*ora` | Documentation, knowledge queries, decisions |
| **Mouse** | Scrum Master | `*sm` | Sprint tracking, coordination, velocity |
| **Cypher** | Product Manager | `*pm` | Requirements, user stories, PRDs |
| **Bob** | Prompt Engineer | `*prompt` | Agent creation, system improvement |
| **Smith** | HCI Expert | `*user` | Usability testing, HCI evaluation, sprint gates |
| **Tank** | DevOps Engineer | `*devops` | IaC, CI/CD, deployment automation, `mise`/`Task` build setup, `docs/SDLC.md` |
| **Switch** | Security Engineer | `*sec` | Security review, threat modeling, build scans, dependency triage |

## Skills & Workflow Loops

Bob Protocol organizes autonomous workflows into hierarchical loops and supporting capabilities:

### Planning Loops (Strategic Scoping & Specification)
| Skill / Trigger | Focus / Deliverable | Literature |
|-----------------|---------------------|------------|
| `epic` / `*plan epic` | Problem framing, appetite budget, domain model (`DOMAIN.md`) | *Shape Up* (Singer) / *Inspired* (Cagan) |
| `story` / `*plan story` | Vertical user story slicing, INVEST criteria, ADRs (`ARCH.md`), test strategy | *User Story Mapping* (Patton) / *Agile Estimating* (Cohn) |
| `sprint` / `*plan sprint` | Sprint planning, SDLC verification, Switch design gate, task board (`task.md` index, one file per task in `agents/tasks/`) with Work Loops | *The Scrum Guide* (Schwaber & Sutherland) |

### Work Loops (Tactical Execution Chains)
| Skill / Trigger | Execution Chain | Invariant / Literature |
|-----------------|-----------------|------------------------|
| `impl` / `*impl` | Neo TDD → Trin verify → Switch security review → Morpheus review | **Test-First**: failing test required before production code (*TDD* — Beck) |
| `fix` / `*fix` | Neo diagnose → User confirm → Neo fix → Trin test → Morpheus review | **Reproduce First**: diagnose & confirm before edits (*Debugging* — Agans) |
| `refactor` / `*refactor` | Morpheus plan → Trin baseline → Neo restructure → Trin parity → Morpheus | **Two Hats**: zero behavioral change, green before/after (*Refactoring* — Fowler) |
| `spike` / `*spike` | Oracle survey → Neo prototype → Morpheus decision/ADR | **Disposable**: timeboxed, zero prod commits (*XP Installed* / *Shape Up*) |
| `uat` / `*uat` | Trin acceptance matrix → Smith UX audit → Cypher sign-off | **Real-World Experience**: end-to-end evaluation (*Agile Testing* — Crispin) |
| `deploy` / `*deploy` | Tank Makefile deploy → Trin live smoke test | **Pipeline as Code**: automated release via SDLC Makefile (*Continuous Delivery*) |
| `bloop` / `*bloop` | Multi-persona work-loop conductor and catalog | Autonomous orchestration, state preservation, anti-loop guards |

### Supporting Protocol & Tool Skills
- **Session Lifecycle**: `bob-init` (session startup & parallel team warm-boot), `pack` (packing state before `/clear`), `unpack` (fast cold-start recovery after `/pack` + `/clear`), `judge` / `*judge` (persona, skill, and tool evaluation)
- **Protocol & Operations**: `bob-protocol` (routing & state protocol), `bob-tools` (`bobp` CLI operations), `build-env` (`mise.toml`/`Taskfile.yml`/thin `Makefile` & `docs/SDLC.md`), `chat` (team logging), `linter` (code analysis), `make` (captured target runner), `make-discover` (target self-discovery), `personas` (specialist switching), `render` (cloud deployment), `test-runner` (bounded tests)

## Invoking Agents

### Autonomous Workflow Loops (Recommended)
```bash
# Strategic Planning Loops
*plan epic <name>        # Cypher framing → Smith gate → Morpheus domain → (Spikes)
*plan story <slice>      # Cypher story → Smith gate 1 → Morpheus arch → Smith gate 2 → Trin test
*plan sprint             # Cypher → Smith gate → Morpheus → Smith gate → Switch → Mouse task board

# Tactical Work Loops
*impl <task>             # Neo TDD (red-green-refactor) → Trin verify → Switch → Morpheus review
*fix <bug>               # Neo repro/diagnose → confirm → surgical fix → Trin regression sweep
*refactor <target>       # Morpheus plan → Trin baseline → Neo restructure → Trin parity
*spike <topic>           # Oracle survey → Neo prototype → Morpheus decision / ADR
*uat <scope>             # Trin scenario matrix → Smith UX evaluation → Cypher sign-off
*deploy <env>            # Tank Makefile deploy → Trin live smoke test
```

### `*chat` — auto-select a persona for a single task
```
*chat fix the authentication bug in auth.py
*chat what's the current sprint status?
```

### `*chat @Persona` — direct single-persona invocation
Directly invoke a persona using Gemini's `@` syntax or the internal `@Persona` trigger.

```
*chat @neo *fix authentication bug in auth.py
@neo *fix authentication bug in auth.py
*chat @trin *test all
*chat @oracle *ora ask What's our pattern for error handling?
*chat @smith *user review the sprint stories
```

> **Note on Direct Invocation**: Personas are subagents, not skills. Ask for one by name (for example, "use the neo subagent to fix this"); Claude Code and Gemini CLI also accept an `@` mention. Role skills are invoked as skills where the harness supports it (for example, `$swe` in Codex). If you are invoked directly as a persona, you MUST log the invocation to `agents/CHAT.md` immediately upon entry if it has not already been logged.


### Direct skill triggers — bypass chat routing
```
*swe impl Add input validation to the API
*qa test all
*ora ask Where is the database schema defined?
```

## Project Structure

```
AGENTS.md                    # Full Bob Protocol operating rules (overwritten on update)
CLAUDE.md                    # Claude Code @AGENTS.md import stub (overwritten on update)
GEMINI.md                    # Gemini CLI @AGENTS.md import stub (overwritten on update)
.agents/skills/              # 34 real skill directories (10 role skills + 24 workflow/tool skills)
.claude/agents/              # 10 compiled Claude Code persona subagents (*.md; generated by bobp)
.codex/agents/               # 10 compiled OpenAI Codex persona subagents (*.toml; generated by bobp)
.gemini/agents/              # 10 compiled Gemini CLI persona subagents (*.md; generated by bobp)
```

Under `.agents/skills/`:
```
.agents/skills/
├── [role]/SKILL.md          # Role skill: command procedures (swe/, devops/, qa/, sec/, lead/, pm/, sm/, doc/, user/, prompt/)
├── epic/                    # Strategic epic planning (*plan epic)
├── story/                   # User story slicing & ADRs (*plan story)
├── sprint/                  # Sprint planning & cadence container (*plan sprint)
├── impl/                    # Feature TDD work-loop (*impl)
├── fix/                     # Defect diagnosis & surgical fix work-loop (*fix)
├── refactor/                # Behavior-preserving refactoring work-loop (*refactor)
├── spike/                   # Disposable research spike work-loop (*spike)
├── uat/                     # End-to-end acceptance & UX audit work-loop (*uat)
├── deploy/                  # Automated delivery & live smoke work-loop (*deploy)
├── bloop/                   # Work-loop conductor & catalog (*bloop)
├── bob-init/                # Session initialization & parallel warm-boot (/bob-init, *init)
├── pack/                    # Context packing before /clear (/pack, *pack)
├── unpack/                  # Cold-start recovery after /clear (/unpack, *unpack)
├── judge/                   # Agent & prompt optimization loop (*judge)
└── ...                      # Supporting tool skills (make, chat, build-env, linter, etc.)
agents/
├── CHAT.md                  # Shared team communication log
├── CHAT.diagram.md          # Auto-generated Mermaid view of CHAT.md (derived, don't edit)
├── PROJECT.md               # Project facts and rules (created from its template when missing)
├── [persona]/state.md       # Per-persona working memory (Context, Current Task, Next Steps)
└── templates/               # Document and build templates (ARTIFACTS.md, rubrics)
```

`bobp` never installs or generates a `Makefile` — yours stays yours. The one exception: `update` removes
the files that releases before 0.1.0 put in the project root (`Makefile.bob`, its `include` line, or
bobp's own `Makefile`, restoring `Makefile.prj`). See "Running Your Own Make Targets" below.

## Installing into a Project

`bobp` requires Python 3.15 or newer.
Install `bobp` from PyPI (`uv tool install --python 3.15 bobp`, or `pip install bobp` on Python 3.15+) or from a source checkout:

```bash
cd /path/to/bob_protocol
uv tool install --editable .
```

Installing, updating, pulling, diffing, and cleaning a Bob Protocol install
are `bobp` subcommands, not `make` targets:

```bash
# First install
bobp install /path/to/your/project

# Later, once installed
bobp update /path/to/your/project    # refresh skills/templates, preserving state (--dry-run to preview)
bobp pull /path/to/another/project   # pull framework updates from a peer project (--dry-run to preview)
bobp diff /path/to/your/project      # compare the template against an install
bobp clean --yes                     # reset state files and CHAT.md (--dry-run to preview; exits 2 without --yes)
```

## Project Setup (after install)

Fill in `agents/PROJECT.md`: what the project is, its stack, commands, working rules and what not to touch. `bobp install` creates it from `agents/templates/_template_PROJECT.md` when missing and never overwrites it.

### Harness discovery (skills, subagents, and `AGENTS.md`)

`bobp install` and `bobp update` place 34 real skill directories in `.agents/skills/`, compile 30 harness-native persona subagents (10 personas × 3 harnesses), and write root `AGENTS.md` plus `CLAUDE.md`/`GEMINI.md` import stubs with **no symlinks**:

- **Harness-native persona subagents (shared working memory):** `.claude/agents/<persona>.md` (Claude Code), `.codex/agents/<persona>.toml` (OpenAI Codex), and `.gemini/agents/<persona>.md` (Gemini CLI). Every subagent across all three harnesses reads and writes the exact same `agents/<persona>/state.md` and `agents/CHAT.md` (no harness-private memory), letting you switch between Claude, Codex, and Gemini mid-task. Tracked in `agents/.bobp-inventory` so custom user agents stay untouched.
- **Skills (`.agents/skills/`):** discovered automatically by Codex, Gemini CLI, Cursor, and Copilot. Claude Code discovers the 10 personas natively in `.claude/agents/` and reads shared workflow skills from `.agents/skills/` on demand.
- **Root instructions (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`):** `bobp install` and `bobp update` write the full Bob Protocol operating rules into root `AGENTS.md` and install `@AGENTS.md` import stubs at root `CLAUDE.md` (Claude Code) and `GEMINI.md` (Gemini CLI), overwriting whatever is there (put project facts in `agents/PROJECT.md`). Codex, Cursor, and Copilot read `AGENTS.md` natively; Claude Code and Gemini CLI expand `@AGENTS.md` automatically at session start.
- **Compact-blocking hooks:** `bobp install` and `bobp update` non-destructively merge project-local hook configs into `.claude/settings.json` (`PreCompact` → `bobp block-compact` and `Stop` → `bobp block-compact --on-stop`), `.gemini/settings.json` (`PreCompress` → `bobp block-compact` and `compressionThreshold: 0.99`), and `.codex/hooks.json` (`PreCompact` → `bobp block-compact`) so `/compact` is blocked in favor of `/pack` → `/clear` → `/unpack`. Unrelated user settings are preserved and these files are excluded from `agents/.bobp-inventory`.
- **bobp permission allow rules:** `bobp install` and `bobp update` also merge `Bash(bobp *)` and `PowerShell(bobp *)` into `permissions.allow` of the per-user, git-ignored `.claude/settings.local.json` (never the shared `.claude/settings.json`). The file is created if missing; existing keys and allow/deny/ask entries are kept, rules are never duplicated, and a file that is not valid JSON is left unchanged with a warning. It is not inventoried, diffed, or removed by `bobp update`.

## Team Coordination Commands

These are `bobp` subcommands, not `make` targets — bob never touches your `Makefile`:

```bash
bobp tldr                             # show TL;DR from all project files
bobp chat "..." --persona X --cmd Y   # post a message to CHAT.md
bobp chat-diagram                     # regenerate CHAT.diagram.md on demand
bobp merge [PATH]                     # resolve Git conflicts in timestamped Markdown logs (see --help for opt-in Git driver)
```

## Running Your Own Make Targets

If your project has its own `Makefile` (test, lint, build — whatever you already
use), run it through `bobp make` instead of bare `make` to get output captured to
`build/build.out` and a pass/fail status posted to CHAT.md:

```bash
bobp make test         # silent — exit code + 10-line tail on finish
bobp make -vvv test    # full output live
```

See the `make` skill for the full contract.

## State Management and Cold Start Recovery

State files in `agents/[persona]/state.md` are your working memory — the only state that survives context clears and session restarts.

Every persona follows the strict State Management Protocol:
- **ENTRY**: Read `agents/CHAT.md` (last 10–20 messages) → load `agents/[persona]/state.md`
- **WORK**: Update working memory with progress, blockers, and findings
- **EXIT (Mandatory Hard Gate)**:
  1. Follow `.agents/skills/pack/SKILL.md` before `/clear` or persona switch — flush Context, Current Task progress %, and Next Steps cold-start unpack plan to `state.md` (restore via `/unpack` / `.agents/skills/unpack/SKILL.md`).
  2. Post handoff message: `bobp chat "<summary> @NextPersona *command" --persona <Name> --cmd handoff --to <next>`.
  3. Never switch personas or clear context without completing both steps.

If recovering after a context clear with no memory:
1. Run `/unpack` (or `*unpack`) to read the bottom of `agents/CHAT.md` and find the last checkpoint or handoff
2. Load that persona's `state.md`
3. Continue immediately from its `## Next Steps` section

See **[WALKTHROUGH.md](WALKTHROUGH.md)** for a complete step-by-step tutorial building a restaurant reservation app, and **[docs/PERSONA_EVALUATION.md](PERSONA_EVALUATION.md)** for setting up, running, and reviewing persona eval suites.
See **[STARTUP.md](STARTUP.md)** for LLM startup instructions.
See **[SHORTHAND_GUIDE.md](SHORTHAND_GUIDE.md)** for the full trigger/command reference.
