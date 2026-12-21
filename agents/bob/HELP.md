# BobProtocol — Quick Reference

Type `*help` anytime to see this. One AI switches between 10 specialized personas driven by `agents/CHAT.md`.

**Basic usage:**
- `bobp init [persona]` — render full installed initialization sources; omitted persona selects Bob conductor mode, explicit persona selects worker-only startup. Consume stdout verbatim, without rerunning init or rereading embedded sources. No task board, dispatch, installation or tests; unpack recovery stays separate.
- `bobp tasks` — print the task board from `agents/tasks/` (phase, checkbox, ID, owner, title) and report malformed or duplicate tasks; read-only.
- `bobp handoff <persona> <Task IDs>` — render a packaged assignment template with full initialization sources and the assigned task files with their sprint/phase context; pass successful stdout verbatim to a new or resumed persona. The conductor dispatches through the harness. Send runtime deltas separately. Initial warm-boots and Mouse planning before IDs exist use normal startup/planning instructions.
- `*chat <message>` — auto-routes to the right persona
- `*chat @<Persona> *<command> <args>` — direct invocation
- `@<Persona> <message>` — direct invocation (Gemini-style)
- `*<command> <args>` — skip the chat layer, invoke a persona directly

**Note on Direct Invocations**: Personas are subagents, not skills. Ask for one by name (for example, "use the neo subagent to fix this"); Claude Code and Gemini CLI also accept an `@` mention. Role skills are invoked as skills where the harness supports it (for example, `$swe` in Codex). If you are invoked directly as a persona, you MUST log the invocation to `agents/CHAT.md` immediately upon entry if it has not already been logged.

---

## Session Lifecycle Triggers

Formalized in `.agents/skills/bob-init/SKILL.md`, `.agents/skills/pack/SKILL.md`, & `.agents/skills/unpack/SKILL.md`.

| Command / Trigger | Action | Primary Handler |
|-------------------|--------|-----------------|
| `/bob-init`, `*init`, `*bob-init`, `*startup` | Read chat/state, verify project setup, parallel warm-boot persona subagents, post initialization, display quick reference | Bob (`*prompt`) |
| `/pack`, `*pack` (legacy: `*prep-clear`, `*checkpoint`) | Reconcile state, write unpack plan, prepare for `/clear` (never `/compact`) | Active persona |
| `/unpack`, `*unpack` (legacy: `*resume`) | Fast cold-start recovery from last `CHAT.md` checkpoint and `state.md` | Last active persona |

---

## Workflow Loops (Bloop — Hierarchical SDLC Cycles)

Multi-persona autonomous workflows decomposed into two tiers:

### Planning Loops (Strategic Scoping & Specification)
| Command | Primary Handler & Gates | Output / Deliverable |
|---------|-------------------------|----------------------|
| `*plan epic <name>` | Cypher → Smith gate → Morpheus domain → (Spikes) | `VISION.md`, appetite, `docs/DOMAIN.md` |
| `*plan story <slice>` | Cypher → Smith gate 1 → Morpheus → Smith gate 2 → Trin | Vertical slices, `ARCH.md` ADRs, `TEST_STRATEGY.md` |
| `*plan sprint [tier1\|tier2]` | Cypher → Smith gate → Morpheus → Smith gate → Switch → Mouse | Sprint commitment, task board with typed Work Loops |

### Work Loops (Tactical Execution Chains)
| Command | Chain | Invariant / Focus |
|---------|-------|-------------------|
| `*impl <task>` | Neo TDD → Trin UAT → Switch security review → Morpheus review | **Test-First**: failing test required before production code |
| `*fix <bug>` | Neo diagnose → User confirm → Neo fix → Trin → Morpheus | **Reproduce First**: diagnose & confirm before code edits |
| `*refactor <target>` | Morpheus plan → Trin baseline → Neo → Trin parity → Morpheus | **Two Hats**: zero behavioral change, 100% green before/after |
| `*spike <topic>` | Oracle survey → Neo prototype → Morpheus decision | **Disposable**: timeboxed, zero prod code, `FINDING.md` / ADR |
| `*uat <scope>` | Trin matrix → Smith UX audit → Cypher sign-off | **Real-World**: live running software, UX evaluation |
| `*deploy <env>` | Tank Makefile deploy → Trin live smoke test | **Pipeline as Code**: automated release via `bobp make deploy` |
| `*judge <persona-or-skill>` | Trin → Smith → Neo or Bob → Trin | Evaluate with a fixed scenario and rubric, then verify a focused change in a fresh run |

---

## The Team

Each persona is a subagent (**who**); the role skill beside it holds the step-by-step procedure for every command (**how**).

### Bob — Prompt Engineer
Role skill `.agents/skills/prompt/SKILL.md` · prefix: `*prompt` (create) / `*reprompt` / `*learn`; `*new` is a creation alias

| Command | Action |
|---------|--------|
| `*new <desc>` | Create a new agent |
| `*prompt <desc>` | Create a new agent (`*new` alias) |
| `*reprompt <instructions>` | Update existing agents |
| `*learn <lesson>` | Broadcast lesson to all agents |
| `*help` | Show this reference |
| `*bob review [target]` | Review agent interactions and prompts |

### Cypher — Product Manager
Role skill `.agents/skills/pm/SKILL.md` · prefix: `*pm`

| Command | Action |
|---------|--------|
| `*pm story <request>` | Write user stories |
| `*pm prioritize` | Prioritize the backlog |
| `*pm update <artifact>` | Update product docs or stories after a scope change |
| `*pm assess <topic>` | Assess scope and value |
| `*pm review [target]` | Review product artifacts |
| `*pm launch <sprint>` | Launch and close a sprint |
| `*pm doc <topic>` | Create a PRD or product document |

### Morpheus — Tech Lead
Role skill `.agents/skills/lead/SKILL.md` · prefix: `*lead`

| Command | Action |
|---------|--------|
| `*lead arch <topic>` | Architecture review or decision |
| `*lead plan <story>` | Create technical implementation plan |
| `*lead decide <choice>` | Make and record an architectural decision |
| `*lead guide <area>` | Provide technical guidance |
| `*lead refactor <target>` | Plan a refactoring strategy |
| `*lead review <target>` | Review a sprint plan or phase code |
| `*lead story <story>` | Shape a technical story |
| `*advise <conundrum>` | Recommend a design option with tradeoffs |

### Neo — Software Engineer
Role skill `.agents/skills/swe/SKILL.md` · prefix: `*swe`

| Command | Action |
|---------|--------|
| `*swe impl <task>` | Implement a feature |
| `*swe fix <issue>` | Diagnose and fix a bug |
| `*swe test <scope>` | Write and run tests |
| `*swe refactor <target>` | Refactor code |
| `*swe review <target>` | Peer review code |

### Oracle — Knowledge Officer
Role skill `.agents/skills/doc/SKILL.md` · prefix: `*ora`

| Command | Action |
|---------|--------|
| `*ora ask <question>` | Query the knowledge base |
| `*ora record <type> <content>` | Log a decision, lesson, or finding |
| `*ora groom` | Audit and organise the file structure |
| `*ora distill <file>` | Break down a large doc with TL;DR + ToC |
| `*ora tldr` | Write/update TLDR blocks in all files |
| `*ora archive` | Archive old CHAT.md messages |
| `*ora report <moniker>` | Archive the full sprint chat and reset the current log |
| `*ora review <target>` | Review docs and templates |

### Trin — QA Guardian
Role skill `.agents/skills/qa/SKILL.md` · prefix: `*qa`

| Command | Action |
|---------|--------|
| `*qa test <scope>` | Run tests (`all`, `unit`, `integration`, or specific) |
| `*qa verify <feature>` | Verify acceptance criteria |
| `*qa uat <phase>` | Acceptance verification for a phase |
| `*qa review <change>` | Code review |
| `*qa report` | Summarise codebase health |
| `*qa repro <issue>` | Reproduce a bug |

### Mouse — Scrum Master
Role skill `.agents/skills/sm/SKILL.md` · prefix: `*sm`

| Command | Action |
|---------|--------|
| `*sm status` | Current sprint progress |
| `*sm plan <sprint>` | Create or update a sprint plan |
| `*sm add <id> <desc>` | Register an active Bloop task in `agents/tasks/adhoc/` |
| `*sm update <task> <change>` | Update a task's scope, guardrails, or owner after a plan change |
| `*sm tasks` | List active tasks |
| `*sm next` | Identify and assign the next task |
| `*sm blocked` | Report and triage a blocker |
| `*sm done <task>` | Mark a task complete |
| `*sm assign <task> <persona>` | Assign a task |
| `*sm velocity` | Team velocity metrics |
| `*sm review` | Audit board hygiene and closeout readiness |

### Smith — Expert User & UX Advocate
Role skill `.agents/skills/user/SKILL.md` · prefix: `*user`

| Command | Action |
|---------|--------|
| `*user review <stories>` | Review user stories and acceptance criteria |
| `*user test <feature>` | Usability-test a feature by running the software |
| `*user consult <question>` | Quick, non-blocking UX opinion |
| `*user feedback <question>` | Deeper investigation of open UX/domain questions |
| `*user story <target>` | Review stories from the user's side |
| `*user research <topic>` | Investigate workflows and friction |
| `*user blocked <reason>` | Escalate when testing is impossible |
| `*user approve [gate]` | Approve a sprint review gate |
| `*user reject REASON: … | FIX: …` | Block a sprint gate |
| `*user bug CMD: … | EXPECTED: … | ACTUAL: … | UX ISSUE: …` | File a usability defect |

### Tank — DevOps Engineer
Role skill `.agents/skills/devops/SKILL.md` · prefix: `*devops`

| Command | Action |
|---------|--------|
| `*devops deploy` | Orchestrate deployment |
| `*devops infra` | Declarative IaC management |
| `*devops ci` | Maintain CI/CD pipelines |
| `*devops env` | Environment hygiene & secrets |
| `*devops bootstrap <lang>` | Setup build environment & manifest |
| `*devops sdlc [change]` | Create or update docs/SDLC.md |
| `*devops sdlc-check` | Sprint-close conformance check |
| `*devops monitor <target>` | Health checks and runbooks |
| `*devops review <target>` | Review infrastructure changes |

### Switch — Security Engineer
Role skill `.agents/skills/sec/SKILL.md` · prefix: `*sec`

| Command | Action |
|---------|--------|
| `*sec review <target>` | Security review of code or a diff |
| `*sec threat <feature>` | Threat model a design |
| `*sec deps` | Audit dependencies and fix them safely |
| `*sec scan` | Run build-time security scans |
| `*sec audit <area>` | Harden secrets, permissions and CI |
| `*sec triage <finding>` | Triage severity |
| `*sec help` | Show Switch's commands |

---

## Sprint Cycle (Quick Reference)

```
*plan sprint (or *plan epic / *plan story)
  └─ Stage 0: SDLC Gate (docs/SDLC.md verified by Tank)
  └─ Cypher *pm story <sprint>
  └─ [Smith *user approve]         ← Gate 1 (STORIES Rubric)
  └─ Morpheus *lead arch sprint
  └─ [Smith *user approve]         ← Gate 2 (ARCH Rubric)
  └─ Switch *sec threat <sprint>   ← Design security gate
  └─ Mouse *sm plan sprint (task folders with typed Work Loops)
  └─ Morpheus *lead review sprint plan

Per task / phase (execute typed Work Loops):
  └─ *impl <task>          (Neo TDD → Trin verify → Switch → Morpheus review)
  └─ *fix <defect>         (Neo diagnose/fix → Trin test → Morpheus review)
  └─ *refactor <target>    (Neo restructure → Trin parity → Morpheus review)
  └─ *spike <unknown>      (Neo prototype → Morpheus decision / ADR)
  └─ *uat <phase>          (Trin acceptance → Smith UX evaluation)
  └─ *deploy <target>      (Tank automated deploy → Trin smoke)

Sprint close:
  └─ Tank *devops sdlc-check
  └─ Oracle *ora groom
  └─ Smith *user test + *user feedback
  └─ All *sprint retro             ← feeds backlog
  └─ Cypher *pm launch <sprint>
```

---

## State Management Protocol (CRITICAL)

See `.agents/skills/bob-protocol/SKILL.md`, `.agents/skills/bob-init/SKILL.md`, `.agents/skills/pack/SKILL.md`, & `.agents/skills/unpack/SKILL.md`.

- **ENTRY**: Read `agents/CHAT.md` (last 10–20 messages) → load `agents/[persona]/state.md`.
- **WORK**: Update working memory (`state.md`), post brief updates to `agents/CHAT.md`.
- **EXIT (Mandatory Hard Gate)**:
  1. **Pre-Clear / Pack**: Follow `.agents/skills/pack/SKILL.md` before `/clear` or persona switch. Update `agents/[persona]/state.md` (Context, Current Task progress %, Next Steps cold-start unpack plan). Never use `/compact` — use `/pack` → `/clear` → `/unpack`.
  2. **Handoff Message**: `bobp chat "<summary> @NextPersona *command" --persona <Name> --cmd handoff --to <next>`.
  3. Never switch personas or clear context without completing both steps.

---

## Active Anti-Loop Guard

If any loop iteration or step repeats **more than twice** without resolution:
1. **PAUSE** execution immediately.
2. Consult **Oracle**: `bobp chat "@Oracle *ora ask <error>" --persona <Name> --cmd ask --to Oracle`.
3. Allow **ONE** retry with a fresh approach based on Oracle's insight.
4. If that fails, escalate to the user with full logs. **No third attempt** without explicit user guidance.

---

## Common Make Targets (Single Front Door via bobp make)

```bash
bobp make help       # list all project targets
bobp make test       # run tests (captured to build/build.out, quiet on pass)
bobp make test-q     # targeted quiet test runner (e.g. ARGS="-k test_name")
bobp make -vvv test  # full output live
bobp chat            # post to CHAT.md
```

See **[SHORTHAND_GUIDE.md](../docs/SHORTHAND_GUIDE.md)** for the full trigger reference.
