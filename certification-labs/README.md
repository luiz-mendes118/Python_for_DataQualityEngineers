# Claude Certification – hands-on labs

One small, runnable project per preparation exercise. Everything except the `demo`/`selection_eval`
scripts runs **offline** against a fake client (`testing.py`), so `pytest` needs no API key.

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q                                   # 50 offline tests
export ANTHROPIC_API_KEY=...                # only for the live scripts below
python -m lab1_agent.demo
python -m lab3_mcp_tools.selection_eval --runs 3
```

| Lab | Exercise | Key files | Exam domain(s) (see `../certification-preparation-questions.md`) |
|---|---|---|---|
| 1 | Agentic loop, error handling, sessions, subagents + context passing | `lab1_agent/agent.py`, `coordinator.py` | D1 (D1-Q01–Q16) |
| 2 | Claude Code config: CLAUDE.md hierarchy, `.claude/rules/`, skill (`context: fork`, `allowed-tools`), MCP | `lab2_claude_code_config/` | D3 |
| 3 | MCP tools: differentiated descriptions, structured errors (category + retryable), selection tests | `lab3_mcp_tools/` | D2 (D2-Q01–Q18) |
| 4 | Extraction: tool_use + JSON schema, nullable fields, validation-retry, Batches API | `lab4_extraction/` | D4 |
| 5 | Prompting: few-shot for ambiguous cases, explicit review criteria, multi-pass review | `lab5_prompting/` | D4 |
| 6 | Context: fact extraction, scratchpad file, subagent delegation | `lab6_context/` | D5 |
| 7 | Escalation rules and confidence-based human-review routing | `lab7_escalation/` | D5 |

## Things to do after reading the code (this is where the learning is)

1. **Lab 1** – kill `demo.py` mid-run and re-run: the session resumes (`Session.repair_dangling_tool_use`). Make a tool return a non-retryable error and watch the model's reaction.
2. **Lab 2** – open the folder in Claude Code and run the experiments in its README.
3. **Lab 3** – run `selection_eval`; weaken one description and see accuracy drop; fix it with "Do NOT use for…" or few-shot examples.
4. **Lab 4** – feed `extract_invoice` a document whose printed total is wrong: it should keep both values and flag review, not "fix" the number.
5. **Lab 5** – write 5 ambiguous tickets of your own and check whether the few-shot examples change the answer.
6. **Lab 7** – edit the labelled data in `test_lab7_escalation.py` until a category flips from "auto-approve" to "always review".

## Design notes / deliberate choices

* **Model**: `claude-opus-5-5` (override with `CLAUDE_MODEL`). Thinking is always on for it, so no `thinking` param is sent.
* **Forced `tool_choice` returns a 400 on this model.** The exam describes forcing a tool; here every structured-output call uses `tool_choice=auto` + an instruction + `strict: true` on the tool. On older models you could pin `{"type":"tool","name":...}` instead.
* **Lab 1 uses the Messages API directly** (manual loop) rather than the `claude-agent-sdk` package, so the loop mechanics the exam tests (`stop_reason`, tool_result batching, subagent isolation) are visible. A natural follow-up is porting `coordinator.py` to the Agent SDK's `query()` with `AgentDefinition` subagents; the concepts map 1:1 (coordinator needs the `Task` tool enabled, subagents get restricted `tools`, results are injected into the next prompt).
* **MCP** uses `mcp` 2.x (`MCPServer`, formerly `FastMCP`). If you pin `mcp<2`, import `FastMCP` from `mcp.server.fastmcp` instead.
