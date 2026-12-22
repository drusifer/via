---
name: legacy-board
description: Single-file task.md boards and how to convert them. Use when root task.md has no bobp-board fence.
---

# Legacy single-file board

A root `task.md` without a `bobp-board` fence is a legacy board. It keeps working: keep using it.
`bobp install` and `bobp update` never create, move or edit `task.md` or `agents/tasks/`.

## Maintaining it

- Tasks are checkbox definitions in `task.md`, each
  `- [ ] **<ID>:** <scope>. (*Owner: <Persona> | Level: L1-L4 | Trace: <source> | Verification: <check>*)`.
- Add ad-hoc work under `## Active Work / Bloobs`. Phase context and acceptance criteria stay as
  shared text in the board.
- The board holds one `bobp-handoff` fence, version 1, with an exact-ID entry for every task that is
  handed off:

```bobp-handoff
{"version": 1,
 "loops": {"PHASE-1": {"kind": "impl"}},
 "tasks": {"Task 1.1": {"loop": "PHASE-1", "step": "1 - implementation",
                        "output": "Implementation and test evidence", "next": "Task 1.2 QA"}}}
```

  A standalone task uses `"loop": null` and `"step": "standalone"`.

## Converting to task folders

Convert only at a sprint boundary or when the user asks, never mid-task on your own initiative.

1. Copy `task.md` verbatim to `docs/sprints/TASK_<sprint>.md` (an unused name) and confirm the copy is
   byte-identical before changing anything.
2. Create one file per unchecked task under `agents/tasks/backlog/` (or a new sprint's phase folders),
   keeping its ID where it is a valid file name. For an ID with spaces, pick a new one and record the
   mapping in `agents/CHAT.md`. Add a version 2 fence only to tasks being assigned.
3. Put constraints those tasks still need in that folder's `phase.md`. Do not carry history or status
   narrative forward; the archive holds it.
4. Replace `task.md` with the index from `agents/templates/_template_task.md`.
5. Check with `bobp tasks`.
