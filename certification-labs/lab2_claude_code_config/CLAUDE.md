# Project: dq-pipeline (sample project for Claude Code configuration practice)

## Configuration hierarchy (what loads, in order of broad -> specific)
1. `~/.claude/CLAUDE.md`          user-level, applies to every project (personal preferences only)
2. `./CLAUDE.md` (this file)      project-level, committed, shared with the team
3. `./CLAUDE.local.md`            personal overrides for this project, git-ignored
4. `./src/etl/CLAUDE.md`          directory-level, loaded only when Claude works under that directory
5. `.claude/rules/*.md`           topic rules; rules with a `paths:` frontmatter load ONLY for matching files

Put team-wide conventions here; put file-type-specific conventions in `.claude/rules/`
so they do not consume context when irrelevant.

## Commands
- Run tests: `pytest -q`
- Lint: `ruff check .`

## Conventions
- Python 3.12, type hints on public functions.
- Never commit data files under `data/`; use fixtures in `tests/fixtures/`.
- Data-quality checks return a `CheckResult(name, passed, details)`; never raise for a failed check.

## Workflows
- To review a change for data-quality risks use the `/dq-review` skill.
- MCP: the `dq-tools` server (see `.mcp.json`) exposes order/customer lookup tools.
