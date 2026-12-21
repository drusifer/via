TL;DR: Use `*fix`, `*impl`, `*plan sprint` for full workflow chains. Use `*chat @Persona *command` for direct single-persona control. All triggers listed below.

# Shorthand Guide — Skill Triggers

## Session Lifecycle (Init, Pack & Unpack)

Formalized in `.agents/skills/bob-init/SKILL.md`, `.agents/skills/pack/SKILL.md`, & `.agents/skills/unpack/SKILL.md`.

| Command / Trigger | Action | Primary Handler |
|-------------------|--------|-----------------|
| `/bob-init`, `*init`, `*bob-init`, `/bob-protocol init` | Read chat/state, verify project setup, parallel warm-boot persona subagents, post initialization, and display quick reference | Bob (`*prompt`) |
| `/pack`, `*pack` (legacy: `*prep-clear`, `*checkpoint`) | Reconcile state, write unpack plan, prepare for `/clear` (never `/compact`) | Active persona |
| `/unpack`, `*unpack` (legacy: `*resume`) | Fast cold-start recovery from last `CHAT.md` checkpoint and `state.md` | Last active persona |
| `*startup`, `*chat init` | Startup protocol alias | Bob (`*prompt`) |

The `/` forms need a harness that offers `.agents/skills/` as slash commands. Claude Code does not, so type the `*` forms there.

---

## Bloop Commands (Bob Loops — Hierarchical SDLC Cycles)

Multi-persona automated workflow loops decomposed into two hierarchical tiers: **Planning Loops** (strategic scoping and specification) and **Work Loops** (tactical execution and verification). Grounded in canonical software engineering literature (Beck, Agans, Fowler, Singer, Patton, Schwaber & Sutherland, Humble & Farley).

### Planning Loops (Strategic Scoping & Specification)

| Command / Loop | Skill | Sequence | Primary Deliverables / Gates | Literature |
|----------------|-------|----------|------------------------------|------------|
| `*plan epic <name>` | `skills/epic` | Cypher → Smith → Morpheus → (Spikes) | Problem framing, appetite, `DOMAIN.md`, de-risking spikes | *Shape Up* (Singer) / *Inspired* (Cagan) |
| `*plan story <slice>` | `skills/story` | Cypher → [Smith Gate 1] → Morpheus → [Smith Gate 2] → Trin | Vertical slice, INVEST criteria, `ARCH.md` ADRs, `TEST_STRATEGY.md` | *User Story Mapping* (Patton) / *Agile Estimating* (Cohn) |
| `*plan sprint [tier1\|tier2]` | `skills/sprint` | Cypher → Smith → Morpheus → Smith → Switch → Mouse → Morpheus | Sprint goal, scoped stories, prioritized task folders with Work Loops | *The Scrum Guide* (Schwaber & Sutherland) |

### Work Loops (Tactical Execution & Verification)

| Command / Loop | Skill | Sequence | Core Invariant | Literature |
|----------------|-------|----------|----------------|------------|
| `*impl <task>` | `skills/impl` | Neo → Trin → Switch → Morpheus | Test-first (no code without failing test); acceptance verified | *TDD: By Example* (Beck) |
| `*fix <defect>` | `skills/fix` | Neo → Trin → Morpheus | Reproduce & diagnose first; confirm diagnosis before editing; zero regressions | *Debugging* (Agans) |
| `*refactor <target>` | `skills/refactor` | Morpheus → Trin → Neo → Trin → Morpheus | Two-Hats rule; zero behavioral change; green baseline before and after | *Refactoring* (Fowler) |
| `*spike <unknown>` | `skills/spike` | Oracle → Neo / Tank → Morpheus | Disposable exploration; zero production code; outputs finding/decision | *XP Installed* (Jeffries) / *Shape Up* |
| `*uat <phase>` | `skills/uat` | Trin → Smith → (Neo if defect) | End-to-end acceptance + UX heuristic evaluation; defect halts to `*fix` | *Agile Testing* (Crispin & Gregory) |
| `*deploy <target>` | `skills/deploy` | Tank → Trin smoke | Automated release via Makefile; live smoke test before pass | *Continuous Delivery* (Humble & Farley) |
| `*judge <persona-or-skill>` | `skills/judge` | Trin → Smith → Neo or Bob → Trin | Evaluate a fixed scenario with evidence, then verify a focused fix in a fresh run | Eval-driven development |
| `*qa <scope>` | `skills/qa` | Trin → Morpheus | Test suite execution & codebase health verification | *Working Effectively with Legacy Code* |
| `*review <target>` | `skills/lead` | Morpheus → Trin | Architectural alignment, maintainability, and quality review | *Clean Architecture* (Martin) |

---

## Direct Skill Triggers

Invoke a persona directly — bypasses `*chat` routing.

### Neo — Software Engineer
| Trigger | Action |
|---------|--------|
| `*swe impl <task>` | Implement a feature (TDD) |
| `*swe fix <issue>` | Diagnose and fix a bug |
| `*swe test <scope>` | Write and run tests |
| `*swe refactor <target>` | Refactor without changing behaviour |
| `*swe review <target>` | Peer review code |

### Morpheus — Tech Lead
| Trigger | Action |
|---------|--------|
| `*lead arch <topic>` | Architecture review or decision |
| `*lead plan <story>` | Create technical implementation plan |
| `*lead decide <choice>` | Make and record an architectural decision |
| `*lead guide <area>` | Provide technical guidance |
| `*lead refactor <target>` | Plan a refactoring strategy |
| `*lead review <target>` | Review code for architecture alignment |
| `*lead story <story>` | Shape a technical story |
| `*advise <conundrum>` | Recommend a design option with tradeoffs |

### Trin — QA Guardian
| Trigger | Action |
|---------|--------|
| `*qa test <scope>` | Run tests (`all`, `unit`, `integration`, or specific) |
| `*qa uat <phase>` | UAT — verify acceptance criteria for a phase |
| `*qa verify <feature>` | Verify a feature meets acceptance criteria |
| `*qa review <change>` | Code review for quality and correctness |
| `*qa report` | Summarise codebase health |
| `*qa repro <issue>` | Create a minimal reproduction of a bug |

### Oracle — Knowledge Officer
| Trigger | Action |
|---------|--------|
| `*ora ask <question>` | Query the knowledge base |
| `*ora record <type> <content>` | Log a decision, lesson, or finding |
| `*ora distill <file>` | Break down a large document with TL;DR + ToC |
| `*ora tldr [glob]` | Write/update TL;DR blocks in project files |
| `*ora groom` | Audit and organise the knowledge base |
| `*ora archive` | Archive old CHAT.md messages (>50-100 messages) |
| `*ora report <moniker>` | Archive the sprint chat and reset the current log through `bobp chat-report` |
| `*ora review <target>` | Review docs and templates |

### Cypher — Product Manager
| Trigger | Action |
|---------|--------|
| `*pm story <sprint or request>` | Write user stories and acceptance criteria for a sprint or feature |
| `*pm doc <topic>` | Create or update a PRD or product document |
| `*pm assess <topic>` | Assess value, feasibility and tradeoffs |
| `*pm prioritize` | Prioritize the backlog |
| `*pm update <artifact>` | Update product docs or stories after a scope change |
| `*pm review [target]` | Check delivered work against acceptance criteria |
| `*pm launch <sprint>` | Close sprint — announce, backlog retro feedback, update changelog |

### Mouse — Scrum Master
| Trigger | Action |
|---------|--------|
| `*sm plan sprint` | Break sprint into short phases (1-3 tasks each) |
| `*sm add <id> <desc>` | Register an active Bloop task in `agents/tasks/adhoc/` |
| `*sm update <task> <change>` | Update a task file when the plan changes |
| `*sm status` | Report current sprint progress |
| `*sm tasks` | List and audit tasks (`bobp tasks` prints the board) |
| `*sm next` | Identify the next task to work on |
| `*sm blocked` | Report and triage a blocker |
| `*sm done <task>` | Mark a task complete |
| `*sm assign <task> <persona>` | Assign a task to a persona |
| `*sm velocity` | Report team velocity metrics |
| `*sm review` | Audit board hygiene and closeout readiness |

### Smith — HCI Expert & UX Advocate
| Trigger | Action |
|---------|--------|
| `*user review <stories>` | Review user stories against HCI principles |
| `*user test <feature>` | Usability-test a feature by running the software |
| `*user consult <question>` | Quick, non-blocking UX opinion |
| `*user feedback <question>` | Deeper investigation of open UX/domain questions |
| `*user research <topic>` | Research comparable tools — ends with `@Oracle *ora record` |
| `*user story <id> <criteria>` | Co-author user-perspective acceptance criteria |
| `*user bug CMD:... \| EXPECTED:... \| ACTUAL:... \| UX ISSUE:...` | File a usability defect |
| `*user approve` | Approve a sprint review gate |
| `*user reject REASON:... \| FIX:...` | Block a sprint gate — both fields required |
| `*user blocked <reason>` | Signal gate cannot complete — escalates to Mouse |

### Bob — Prompt Engineer
| Trigger | Action |
|---------|--------|
| `*prompt <description>`, `*new <role>` | Create a new persona or role skill |
| `*reprompt <instructions>` | Update existing agent prompts |
| `*learn <lesson>` | Broadcast lesson to all agents |
| `*help` | Show full system reference |
| `*bob review <target>` | Review agent interactions and prompt effectiveness |

### Switch — Security Engineer
| Trigger | Action |
|---------|--------|
| `*sec review <target>` | Security review of a diff, file, or feature |
| `*sec threat <feature>` | Lightweight threat model |
| `*sec deps` | Dependency & supply-chain audit |
| `*sec scan` | Run build-time security scans |
| `*sec help` | Show Switch's commands |
| `*sec audit <area>` | Secrets, permissions, CI/config hardening review |
| `*sec triage <finding>` | Severity & proposed fix |

### Tank — DevOps Engineer
| Trigger | Action |
|---------|--------|
| `*devops deploy` | Orchestrate deployment |
| `*devops infra` | Declarative IaC management |
| `*devops ci` | Maintain CI/CD pipelines |
| `*devops env` | Environment hygiene & secrets |
| `*devops bootstrap <lang>` | Setup build environment (`mise.toml`, `Taskfile.yml`, thin `Makefile` shim, manifest) |
| `*devops sdlc [change]` | Create or update docs/SDLC.md |
| `*devops sdlc-check` | Sprint-close conformance check |
| `*devops monitor <target>` | Health checks and runbooks |
| `*devops review <target>` | Review infrastructure changes |

---

## `*chat` Routing Syntax

```
*chat <message>                      # auto-select persona
*chat @<Persona> *<command> <args>   # direct invocation
@<Persona> <message>                 # Gemini-style direct invocation
```

### Note on Direct Invocations
Personas are subagents, not skills. Ask for one by name (for example, "use the neo subagent to fix this"); Claude Code and Gemini CLI also accept an `@` mention. Role skills are invoked as skills where the harness supports it (for example, `$swe` in Codex). If you are invoked directly as a persona, you MUST log the invocation to `agents/CHAT.md` immediately upon entry if it has not already been logged.

**Rule**: If you are invoked directly via such a command, you MUST log the invocation to `agents/CHAT.md` immediately upon entry if it has not already been logged. This ensures the shared team context is complete.
```
*chat fix the bug in parser.py
*chat @neo *swe fix bug in parser.py line 42
*chat @trin *qa test all
*chat @oracle *ora ask What's our DB pattern?
*chat @morpheus *lead decide REST vs GraphQL
*chat @cypher *pm story users need CSV export
*chat @mouse *sm status
*chat @bob *reprompt Neo needs to know about the new cache layer
*chat @smith *user review sprint stories
*chat @smith *user test the export command
```

---

## Sprint Cycle Quick Reference

```
*plan sprint (or *plan epic / *plan story)
  → Cypher *pm story <sprint>
  → [Smith *user approve]         ← gate
  → Morpheus *lead arch sprint
  → [Smith *user approve]         ← gate
  → Switch *sec threat <sprint>   ← gate
  → Mouse *sm plan sprint (task board with typed Work Loops)
  → Morpheus *lead review sprint plan

Per task / phase (execute typed Work Loops):
  → *impl <task>          (Neo TDD → Trin verify → Switch → Morpheus review)
  → *fix <defect>         (Neo diagnose/fix → Trin test → Morpheus review)
  → *refactor <target>    (Neo restructure → Trin parity → Morpheus review)
  → *spike <unknown>      (Oracle survey → Neo prototype → Morpheus decision)
  → *uat <phase>          (Trin acceptance → Smith UX evaluation)
  → *deploy <target>      (Tank automated deploy → Trin smoke)

Sprint close:
  → Tank *devops sdlc-check
  → Oracle *ora groom
  → Smith *user test + *user feedback
  → All *sprint retro             ← feeds backlog
  → Cypher *pm launch <sprint>
```

---

## Coordination Commands

These are `bobp` subcommands, not `make` targets — bob never installs or owns
a `Makefile`:

```bash
bobp tldr                              # TL;DR from all project files
bobp chat "..." --persona X --cmd Y    # post to CHAT.md
bobp chat-diagram                      # regenerate CHAT.diagram.md
bobp merge [PATH]                      # resolve Git conflicts in timestamped Markdown docs (--help for opt-in Git driver)
```

## Running Your Own Make Targets

If your project has its own `Makefile`, run it through `bobp make` for output
captured to `build/build.out` and a status post to CHAT.md:

```bash
bobp make test                       # captured, silent on pass
bobp make -vvv test                  # full output live
```

Installing/updating/pulling/diffing/cleaning a Bob Protocol install is done
with the `bobp` CLI, not make:

```bash
bobp diff <path>          # diff framework files with a project
bobp update <path>        # push framework updates to a project (--dry-run to preview)
bobp pull <path>          # pull framework updates from a project (--dry-run to preview)
bobp install <path>       # fresh install into a project
bobp clean --yes          # reset state files and CHAT.md (--dry-run to preview; exits 2 without --yes)
```
