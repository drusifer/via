---
name: judge
description: Work-loop to evaluate and improve agent skills, personas, and tools. Use when running bobp eval CLI harness workspaces or auditing usage traces (*judge bob, *judge via) to diagnose and fix prompt defects.
compatibility: Requires the bobp CLI on PATH (install with uv tool install bobp or pip install bobp).
---

Work-loop for evaluating the effectiveness of a target skill, tool, or persona, using repeatable evidence to identify behavior defects, improve prompts or code, and verify the fix without tuning to a single output.

TLDR:
    The loop runs: Trin (runs `bobp eval` scenarios or compiles a valid tool trace) → Smith (validates failures and catalogs defects) → Neo (fixes harness/tool bugs) or Bob (updates prompts/skills) → Trin (fresh verification run).
    Keep scenarios/rubrics fixed while fixing the target; change them only when evidence proves they are invalid.

# Judge — Agent, Skill & Tool Quality Work-Loop

## Triggers

`*judge`

## Requires

`bob-protocol`, `chat`, `make`

```
Trin (Usage Run) → Smith (UX/Token/Compliance Review & Bug log) → Neo (Bug Fixes) → Bob (Prompt/Skill Updates) → Trin (Verification Run)
```

`*judge` is the quality loop for agent skills and tools in the Bloop catalog. For packaged persona/template
workflows, `bobp eval` (the zero-extra-dependency CLI harness runner) is the runner; Trin owns the run and
evidence review, Smith validates the interpretation, and Bob or Neo makes the corresponding change. For targets
without a `bobp eval` scenario, use the applicable real workflow and trace-annotation path below.

---

## Target-Specific Contexts

When executing `*judge <target>`, the loop evaluates the specified target (e.g., `chat`, `make`, `trin`):
- **`chat`**: Focuses on message length, correct persona and recipient fields, and handoffs that name the next action.
- **`make`**: Focuses on use of Makefile targets, avoidance of raw commands, captured logs, and verbosity flags.
- **`trin`** (or other personas): Focuses on adherence to persona role, handoff instructions, State Management Protocol compliance, and coordination clarity.
- **Persona/template workflow (`bobp eval`)**: Check prerequisites with `uv run bobp eval setup`; provision an isolated `build/eval/<run>/` workspace with `uv run bobp eval prepare`, run `--dry-run`, an offline `--cmd` stub, or an owner-approved subscription CLI harness (`--harness claude|codex|gemini`), then run `uv run bobp eval score --workspace <path>` and `uv run bobp eval report --dir <dir>`. Keep offline stub runs distinct from real CLI harness runs, and do not use Claude transcript TES as a substitute for workflow verification.
- **Workflow Loops (`impl`, `fix`, `refactor`, `spike`, `uat`, `deploy`, `epic`, `story`, `sprint`, `bloop`)**: Evaluates loop execution against the canonical Loop Effectiveness Rubrics (`LOOP_<TARGET>`) defined in each loop's `SKILL.md` and indexed in `agents/templates/ARTIFACTS.md`.
- **Other tools/skills**: Focuses on correct parameter passing, error handling, avoidance of failure loops, and optimal token utilization.

---

## `bobp eval` Workflow Evaluation Path

Use this path when evaluating packaged persona/template workflows (zero optional extras; run `uv run bobp eval setup` to check `claude`, `codex`, `gemini`, `uv`, and `git`).

1. **Trin — Prepare and run the workspace.** Run `uv run bobp eval prepare --dir build/eval/<run> --label <label>` (optionally `--source <path>` or `--rev <ref>`, and `--prompt`/`--prompt-file`). Then run `uv run bobp eval run --workspace build/eval/<run> --harness claude|codex|gemini` (using existing personal subscription logins — never API keys; pass `--dry-run` to preview argv/cwd) or `--cmd '<json-argv>'` for offline deterministic stubs (`shell=False`). Record the workspace path and `eval_logs/` artifacts.
2. **Trin — Score and triage evidence.** Run `uv run bobp eval score --workspace build/eval/<run>` and `uv run bobp eval report --dir build/eval` (optionally `--json-out build/eval/report.json`). Check `Correctness`, `Quality` (4-rule `python-ast-v1` AST scan), `Chat`, `Tasks`, `Tokens`, `Time (s)`, and `Notes`, and inspect `eval_logs/{stdout.log,stderr.log,run_meta.json,score.json}` directly. Distinguish target/prompt defects from harness bugs, missing `solution.py` (`MISSING`), or absent metrics (`N/A`/`null`). Do not diagnose from a summary table alone without checking the underlying logs.
3. **Smith — Validate the failure.** Confirm that the failure criterion is relevant, observable, and supported by the workspace logs and prompt. Do not weaken checks to make a run pass; note differences in source revision, harness mode, or prompt.
4. **Neo or Bob — Make one focused change.** Neo fixes workspace provisioning, CLI runner, subprocess, AST scanner, or packaging defects (`bobp/eval/`). Bob updates packaged `bobp/templates/` instructions for prompt-behavior defects (and syncs via `uv run bobp update .`). Keep the prompt and checks fixed during target fixes; preserve the before `build/eval/<run>/` directory.
5. **Trin — Verify in a fresh workspace.** Prepare, run, and score a fresh `build/eval/<run-after>/` workspace after the change. Compare before/after reports explicitly (keeping offline `--cmd` stub evidence separate from real CLI harness runs). A rerun without a target or validated harness change is not progress.
6. **Close or escalate.** On pass, record before/after report paths, specific behavior change, and remaining limits. If the same failure persists for two focused fix-and-verify iterations, stop, post the evidence, consult Oracle, and ask the user before another attempt, following the shared anti-loop rule.

### Eval Evidence and Scoring Guidance

- Candidate `solution.py` runs via `bobp/eval/checks.py` in a plain isolated Python subprocess (`-I -S`, clean env, bounded `64 KiB` output, default `5s` timeout) — a local benchmark harness, not a hostile-code sandbox.
- The 4-rule stdlib AST scanner (`python-ast-v1`) checks `dynamic-execution`, `shell-execution`, `unsafe-deserialization` (`high`, −20 each), and `bare-except` (`medium`, −5 each), starting at `100` and floored at `0`. It is syntax-only and does not replace repository security scans.
- Preserve unknown or missing metrics as `N/A` in tables and `null` in JSON (`schema_version: 1`) — never fabricate zeros.
- Keep offline `--cmd` (`harness: "custom"`) and `--dry-run` checks explicitly separate from real subscription CLI runs (`claude`, `codex`, `gemini`).
- See `docs/PERSONA_EVALUATION.md` for full CLI flags and exit codes (`0` success, `1` failure, `2` invalid usage/confirmation required).

`bobp eval` runs and records scenarios; `*judge` coordinates diagnosis, ownership, changes, and verification. A
failed result is feedback to inspect, not an instruction to edit until green. Keep evaluation logs under `build/`.

---

## Step 1 — Trin: Usage Run & Trace Compilation
```
Trin *qa judge <target>
```
- **Required tool — `bobp trace-annotate [--date YYYY-MM-DD] [--format html|md]`**: invoke this Bobp CLI directly; it does not require a target project Makefile. It parses Claude Code JSONL transcripts (`~/.claude/projects/<slug>/*.jsonl`) for the selected date and flags tool-use patterns using its built-in rules (or a custom `--rules <path>` file). Output defaults to `agents/trin/judge_tool_trace.html` (or `.md` with `--format md`).
- **Harness coverage:** this annotator currently reads Claude Code transcripts only. It does not capture Codex tool calls. If the session being judged ran in Codex, report that the tool trace is unavailable and do not issue a numeric TES from CHAT.md or state files; those records support process/protocol review only.
- **Do not hand-reconstruct a tool trace from `agents/CHAT.md`.** CHAT.md cannot show tool-call-level behavior and produces a systematically over-optimistic trace. Use `bobp trace-annotate` for Claude tool-use judging; use CHAT.md and persona state only for process/protocol adherence (chain sequencing, gate compliance, handoffs).
- **Manual review is still required after running the tool**: read the raw flags before scoring — the rule regexes are heuristics and can both over-flag (e.g. a `make <target> | tail` where the invocation wasn't actually via `bobp make`, so there's no build.out capture to be redundant with) and under-flag. Note any flag you're overriding and why in the trace report, per-flag, not as a blanket dismissal.
- Trin writes the analysis (raw counts + manual-review verdict per flag type + any additional scenario coverage the tool can't see) to `agents/trin/judge_<target>_trace.md`.
- **Trin's constraints**: Ensure that the target is exercised in realistic conditions representing typical developer/agent workflow.
- **Live vs. completed sessions**: `bobp trace-annotate` scores the JSONL transcript as it exists *right now*. If the `*judge` loop is run inside the same live session it's evaluating, every subsequent step of the loop (reading the trace, editing files, re-running the tool) appends more tool calls to that same transcript — the call/flag counts will keep growing across iterations, and a fresh Smith TES score at each iteration is not comparing like-for-like. Prefer running `*judge` on a session that has already ended. If run mid-session anyway, treat iteration 1's score as the baseline for defect-finding only, verify specific fixes by checking whether the specific previously-flagged entries are now absent (not by chasing a fresh 90+ on an ever-growing trace), and defer a real numeric re-score to the next `*judge` invocation on a completed session.

### Handoff:
```bash
bobp chat "[target] run complete. @Smith *user feedback judge <target>" --persona Trin --cmd "qa handoff" --to Smith
```

---

## Step 2 — Smith: Trace Evaluation & Scoring
```
Smith *user feedback judge <target>
```
- Smith reviews the execution trace to evaluate usability, correctness, and token efficiency.
- **Trace Effectiveness Score (TES) Rubric (Max: 100 points)**:
  - **Start at 100 points.**
  - **Correctness & Success**: Deduct **-5 points** for each scenario or action where the target failed to accomplish the goal or returned incorrect results.
  - **Resource Waste (Tokens / Commands)**:
    - Deduct **-5 points** for each redundant or fallback tool call (e.g., using `grep` or file reads when a targeted search or a simple `make` target could have succeeded, or invoking the same tool/command multiple times unnecessarily).
    - Deduct **-3 points** for each command returning overly verbose outputs due to lack of limits or poor formatting.
    - Deduct **-2 points** for failing to use standard project automation (e.g., executing raw pytest or shell commands instead of using the designated `make` target).
  - **Protocol & Persona Adherence**:
    - Deduct **-5 points** for any violation of the State Management Protocol (missing context files, incorrect summarizing, improper handoffs).
  - **Efficiency/Design Bonuses**:
    - Add **+2 points** (up to **+10 points** maximum) for highly efficient, precise usage patterns or elegant scripting.
- **Bug/Defect Cataloging**: If any command crashes, returns incorrect results, violates constraints, or behaves unexpectedly, Smith logs the details in `agents/smith/bugs.md` (or `bugs_<target>.md`).
- **Decision & Loop Control**:
  - Record the final score in `agents/smith/trace_eval.md` (or `trace_eval_[target].md`).
  - **Target Score**: **90 points** or higher is considered optimal.
  - **Branching**:
    - **If TES >= 90** and no bugs/anti-patterns remain: Hand off to Trin to finalize and exit.
    - **If TES < 90** or bugs/anti-patterns remain:
      - If code/script bugs exist: Hand off to Neo (`*swe fix judge <target>`).
      - If prompts/skills are sub-optimal but code is correct: Hand off to Bob (`*prompt update judge <target>`).

### Handoff (Bugs Found or TES < 90 with code/script issues):
```bash
bobp chat "Score: [TES]. Bugs cataloged in bugs.md. @Neo *swe fix judge <target>" --persona Smith --cmd "user feedback" --to Neo
```

### Handoff (No Bugs but TES < 90 with usage/query/prompt issues):
```bash
bobp chat "Score: [TES]. Sub-optimal patterns. @Bob *prompt update judge <target>" --persona Smith --cmd "user feedback" --to Bob
```

### Handoff (TES >= 90 & No Bugs):
```bash
bobp chat "Optimal score [TES] reached! No bugs. @Trin *qa done" --persona Smith --cmd "user feedback" --to Trin
```

---

## Step 3 — Neo: Bug Fixes & Test Verification
```
Neo *swe fix judge <target>
```
- Neo resolves the bugs or structural issues cataloged in `agents/smith/bugs.md` (or target bug file).
- Neo ensures any scripts, Makefiles, or codebase modules behave correctly.
- Neo runs the project tests (`bobp make test`) to ensure a completely green baseline.

### Handoff:
```bash
bobp chat "Bugs resolved and test suite verified green. @Bob *prompt update judge <target>" --persona Neo --cmd "swe handoff" --to Bob
```

---

## Step 4 — Bob: Prompt Tuning & Skill Optimization
```
Bob *prompt update judge <target>
```
- Bob extracts the optimal usage patterns identified by Smith and updates:
  - The universal customization skill guidelines under `.agents/skills/<target>/SKILL.md` (or the relevant skill/persona file).
  - Role skill instructions (`.agents/skills/<role>/SKILL.md`) to guide future agent interactions and prevent identified anti-patterns.
- Bob registers the updated skills/rules configurations.

### Handoff:
```bash
bobp chat "Agent prompts and target skill updated. @Trin *qa verify judge <target>" --persona Bob --cmd "prompt update" --to Trin
```

---

## Step 5 — Trin: Re-run & Loop Verification
```
Trin *qa verify judge <target>
```
- Trin re-executes the target scenarios/actions using the updated skills and prompts.
- Generates a new session trace report.
- **If verifying inside the same live session** (see the live-vs-completed note in Step 1): confirm the specific previously-cataloged bug entries are gone from the new trace and that no real detections were lost — do not require a fresh TES >= 90 on the now-larger trace before closing the loop.
- **Handoff to Smith for Re-scoring (Looping)**: Hand off to Smith to re-evaluate the new session trace. The loop continues (**Trin -> Smith -> [Neo ->] Bob -> Trin**) after a focused correction; if the same failure persists for two iterations, follow the shared anti-loop rule and stop for Oracle/user guidance. Do not use repeated unchanged runs to chase `TES >= 90`.

### Handoff (Trigger Next Scoring Iteration):
```bash
bobp chat "New run complete and trace generated. @Smith *user feedback judge <target>" --persona Trin --cmd "qa verify" --to Smith
```

### Handoff (Loop Complete - TES >= 90):
```bash
bobp chat "Verification complete. Optimal score reached and loop closed successfully." --persona Trin --cmd "qa done" --to all
```
