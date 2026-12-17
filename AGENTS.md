# Project Agent Instructions

Read and follow [`agents/BOB_AGENTS.md`](agents/BOB_AGENTS.md) for all Bob Protocol operating rules, state management, persona roster, and core principles.

**Run init or resume at session start.** If my first message invokes `/resume` or `*resume`, read and follow [`.agents/skills/resume/SKILL.md`](.agents/skills/resume/SKILL.md) directly instead of full `init`. Otherwise, before answering my first message, read [`.agents/skills/init/SKILL.md`](.agents/skills/init/SKILL.md) and follow it, without waiting for me to type `*init`. Do this once per session, in the main conversation; persona subagents skip it. If my first message asks for work, do that work after init.

**I explicitly ask you to use the persona subagents** for persona work, on your own initiative, without waiting for me to ask. See "Delegate to Persona Subagents" there.

<!-- Installed by bobp and overwritten by `bobp update`. -->
