# Project Agent Instructions

Read and follow [`agents/BOB_AGENTS.md`](agents/BOB_AGENTS.md) for all Bob Protocol operating rules, state management, persona roster, and core principles.

**Run bob-init or unpack at session start.** If my first message invokes `/unpack` (or `*unpack` / `*resume`), read and follow [`.agents/skills/unpack/SKILL.md`](.agents/skills/unpack/SKILL.md) directly instead of full `bob-init`. Otherwise, before answering my first message, read [`.agents/skills/bob-init/SKILL.md`](.agents/skills/bob-init/SKILL.md) and follow it, without waiting for me to type `/bob-init` or `*init`. Do this once per session, in the main conversation; persona subagents skip full `bob-init`. If my first message asks for work, do that work after `bob-init`.

**I explicitly ask you to use the persona subagents** for persona work, on your own initiative, without waiting for me to ask. See "Delegate to Persona Subagents" there.

<!-- Installed by bobp and overwritten by `bobp update`. -->
