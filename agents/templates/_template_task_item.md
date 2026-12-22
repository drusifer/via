<!--
One task file, saved as <folder>/<ID>.md under agents/tasks/. Owned by Mouse.
Remove this note and the check block in real files. Keep the file under about 40 lines.

ID: the file name without .md; letters, digits, dot, underscore, hyphen; 2-64 characters; no spaces;
unique across the active sprint, adhoc/ and backlog/ (ignoring case). Examples: S9-1.1, S9-C.1, FIX-1.

The file holds exactly one definition (its ID equals the file name) and one `bobp-handoff` fence.
Keep detail lines indented under the definition. Owner is one supported persona and must match the
handoff recipient; Level is L1-L4; all four metadata fields are required. Unfinished TODO[...] markers
fail `bobp handoff`. A backlog file needs the fence only once it is assigned.

Fence: "loop" is the loop ID and "kind" its installed skill (impl, fix, refactor, ...); "step" and
"output" are nonempty; "next" is the next gate or null. A standalone task has "loop": null,
"step": "standalone" and no "kind". "next" names a handoff boundary, not permission to do it.

Checkbox: [ ] or [x], the only completion status anywhere. No status narrative: evidence and verdicts
go to agents/CHAT.md and persona reports. A finished file may end with `## Result` of at most 5 lines.

Levels (scope and uncertainty, not urgency, duration or seniority; pick the lowest that fits and split
separable work at different levels):
  L1 bounded        one clear deliverable, known pattern, one component, no open design choice.
  L2 multi-step     connected steps in one bounded area, clear acceptance, established patterns.
  L3 cross-boundary several components or personas, external interface, real ambiguity or trade-off.
  L4 systemic       broad or high-impact, substantial uncertainty, migration or hard to reverse;
                    stage it and define rollback and evidence at each gate.
-->
- [ ] **TODO[ID]:** TODO[Concise scope, file boundaries, and guardrails].
  (*Owner: TODO[Persona] | Level: TODO[L1-L4] | Trace: TODO[STORY-ID / ADR-ID / user request] | Verification: TODO[exact command or concrete check]*)

```bobp-handoff
{"version": 2, "loop": "TODO[phase-n]", "kind": "TODO[impl]", "step": "TODO[1 - implementation]",
 "output": "TODO[expected evidence]", "next": "TODO[next gate]"}
```

<!-- RUBRIC-START -->
## Check — TASK

- [ ] **PASS** — One definition whose ID matches the file name, one fence, all four metadata fields filled, and a verification someone else can run.
- [ ] **FAIL** — Otherwise; name the field and the smallest correction.
<!-- RUBRIC-END -->
