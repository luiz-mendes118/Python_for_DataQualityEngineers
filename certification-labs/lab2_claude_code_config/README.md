# Lab 2 – Claude Code configuration

Open this folder as the project root in Claude Code (`cd lab2_claude_code_config && claude`).

| Exam skill | Where to look | How to verify |
|---|---|---|
| CLAUDE.md hierarchy | `CLAUDE.md`, `src/etl/CLAUDE.md`, `CLAUDE.local.md.example` | Run `/memory` – see which files loaded; `cd src/etl` work and confirm the ETL file is added |
| Path-specific rules | `.claude/rules/python-tests.md`, `sql.md` (`paths:` frontmatter) | Ask Claude to edit `queries.sql`, then a test file; the matching rule should load only then |
| Skill with `context: fork` | `.claude/skills/dq-review/SKILL.md` | Run `/dq-review src/etl/clean_orders.py` – should find the 3 planted smells and return only a report |
| Skill `allowed-tools` | same file | Ask the skill to edit a file – it must be unable to (no Edit/Write granted) |
| MCP server | `.mcp.json` → `../lab3_mcp_tools/server.py` | `/mcp` shows `dq-tools` connected; ask "what's the status of order 1001?" |

Experiments to run (write down what you observe):
1. Move a rule from `.claude/rules/` into `CLAUDE.md` – what changes in context usage (`/context`)?
2. Remove `context: fork` – does the skill's file reading now appear in the main conversation?
3. Add `Edit` to `allowed-tools` – what changes?
