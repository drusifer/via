# Project Capabilities

via: enabled

## Code Rules (override generic skill guidance)

- **One way, one mode.** Each behavior has exactly one implementation and one mode of operation. No legacy modes, no backward compatibility, no compatibility shims, and no flags, options or parameters that select between behaviors or that nothing needs.
- **Replace, don't add.** When a mechanism is replaced, delete the old code, its wrappers and its tests in the same change. Never keep both "for now".
- **Compose, don't copy.** Two pieces of code doing the same job become one abstraction that callers compose. Delete aliases and wrappers that only forward to another function.
- **Tests follow behavior.** Deleting a behavior deletes its tests. The refactor work-loop's "tests unchanged" parity rule does not apply to removing a mode; it applies to the behavior that remains.

## MCP Tool

Use `mcp__via__via_query` to query the indexed codebase instead of Grep/Glob/Read where possible.
The via index covers all Python, JavaScript, TypeScript, and Markdown files in this project.

## Quick Reference

| Task | Args |
|------|------|
| Find a class | `["-mg", "*ClassName*", "-tc"]` |
| Find a function | `["-mg", "*func_name*", "-tf"]` |
| Find a file | `["-mg", "*filename*", "-tF"]` |
| Find a markdown section | `["-mg", "*SectionName*", "-tH"]` |
| Find subclasses of X | `["-mg", "*", "-tc", "--via", "inherits-from", "-mg", "X", "-tc"]` |
| Find callers of X | `["-mg", "*", "-tf", "--via", "calls", "-mg", "X", "-tf"]` |
| Find files declaring X | `["-mg", "*", "-tF", "--via", "declares", "-mg", "X"]` |

Relationship stages filter the initial result stage. A query for “symbols declared in file” is not a relationship shortcut here; use result-stage-first queries, or a future task-language helper when available.
