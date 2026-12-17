TL;DR: Init runs automatically at session start (main conversation only; persona subagents skip it). Read CHAT.md and PROJECT.md, load your persona's state.md, then continue with the user's request if their first message asks for work — otherwise wait for direction. If resuming mid-task, continue from state.md's Next Steps.

# BobProtocol: LLM Startup Instructions

At session start, the main conversation reads `.agents/skills/bob-init/SKILL.md` automatically before answering the user's first message (once per session; persona subagents skip it). Read `.agents/skills/pack/SKILL.md` before clearing context or switching personas, and `.agents/skills/unpack/SKILL.md` to recover after `/pack` → `/clear`.

## On Startup (Fresh Session)

1. Read `agents/CHAT.md` — last 10-20 messages for current team context
2. Load the active persona's `agents/[persona]/state.md`
3. Read `agents/PROJECT.md` for the project's stack, commands and working rules
4. If skills or `agents/PROJECT.md` are missing, ask the user to run `bobp update <project>`
5. Post Bob's initialization message and start-of-day prompt to `agents/CHAT.md`, then parallel warm-boot all persona subagents (on harnesses with resumable subagents, unless quiet start) and record their subagent IDs for reuse
6. Display the quick reference below
7. Wait for user direction — do not auto-execute unrequested tasks. If init ran automatically at session start and the user's first message already asks for work, continue with that request instead.

## Cold Start Recovery (After Context Clear or Session Restart)

If you were mid-task when context was lost:

1. Read the bottom of `agents/CHAT.md` — find the last handoff message
2. Identify which persona was active and what command was pending
3. Load that persona's state file:
   - `agents/[persona]/state.md`
4. Post an unpack message:
   ```bash
   bobp chat "Unpacking <task> from last session." --persona <Name> --cmd unpack
   ```
5. Continue from the `## Next Steps` section of `state.md` — do not restart from scratch

If `CHAT.md` has no clear handoff, ask the user: *"I'm unpacking — what should I pick up?"*

---

## Quick Reference

### Planning Loops (Strategic Scoping & Specification)
```
*plan epic <name>    → Cypher shape → Smith gate → Morpheus domain → (Spikes)
*plan story <slice>  → Cypher story → Smith gate 1 → Morpheus arch → Smith gate 2 → Trin test
*plan sprint         → Cypher → Smith gate → Morpheus → Smith gate → Switch → Mouse task board
```

### Work Loops (Tactical Execution Chains)
```
*impl <task>         → Neo TDD (red-green-refactor) → Trin verify → Switch → Morpheus review
*fix <bug>           → Neo repro/diagnose → confirm → surgical fix → Trin regression → Morpheus review
*refactor <target>   → Morpheus plan → Trin baseline → Neo restructure → Trin parity → Morpheus review
*spike <topic>       → Oracle prior art → Neo prototype → Morpheus decision/ADR
*uat <scope>         → Trin scenario matrix → Smith UX evaluation → Cypher business sign-off
*deploy <env>        → Tank Makefile deploy → Trin live smoke test
```

### `*chat` Routing
```
*chat <message>                      # auto-select persona
*chat @<Persona> *<command> <args>   # direct invocation
@<Persona> <message>                 # Gemini-style direct invocation
```

**Note on Direct Invocations**: Personas are subagents, not skills. Ask for one by name (for example, "use the neo subagent to fix this"); Claude Code and Gemini CLI also accept an `@` mention. Role skills are invoked as skills where the harness supports it (for example, `$swe` in Codex). If you are invoked directly as a persona, you MUST log the invocation to `agents/CHAT.md` immediately upon entry if it has not already been logged.

### Direct Skill Triggers
```
*swe impl / *swe fix / *swe test               # Neo
*qa test / *qa verify / *qa uat / *qa review   # Trin
*lead arch / *lead decide                      # Morpheus
*ora ask / *ora record / *ora groom            # Oracle
*sm status / *sm plan / *sm blocked            # Mouse
*pm story / *pm doc / *pm assess / *pm launch  # Cypher
*user review / *user test / *user approve      # Smith
*prompt / *reprompt / *learn                   # Bob
*devops deploy / *devops infra / *devops sdlc  # Tank
*sec review / *sec threat / *sec deps          # Switch
*judge <persona-or-skill>                      # Evaluate and improve a persona, skill, or tool
```

### Make Targets (Single Front Door via bobp make)
```bash
bobp make help                       # list all project targets
bobp make test                       # run tests (captured to build/build.out)
bobp make -vvv test                  # run tests (full output live)
bobp chat "..." --persona ... --cmd ... --to ...  # post to CHAT.md
```

See **[SHORTHAND_GUIDE.md](SHORTHAND_GUIDE.md)** for the full command reference.
