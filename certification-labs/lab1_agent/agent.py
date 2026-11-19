"""Lab 1a – a complete agentic loop: tool calling, error handling, sessions.

Exam concepts practised
-----------------------
* The loop is driven by `stop_reason`: keep going while it is "tool_use", stop on "end_turn".
* All tool_result blocks of one assistant turn go back in ONE user message.
* Tool failures are returned to the model as `is_error` results with a structured
  payload (category + retryable) - the loop itself never crashes on a tool error.
* Transient errors are retried inside the loop; everything else is surfaced to the model.
* Sessions are persisted after every message so a crashed run can resume with minimal
  data loss, and can be forked to explore an alternative path.
"""
from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import jsonschema

Handler = Callable[[dict], Any]


class ToolError(Exception):
    """Raise from a tool handler to return a *structured* error to the model.

    category: transient | validation | not_found | permission | business
    retryable: may the same call succeed if repeated unchanged?
    """

    def __init__(self, category: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.category, self.message, self.retryable = category, message, retryable

    def to_dict(self) -> dict:
        return {"error": True, "category": self.category, "message": self.message,
                "retryable": self.retryable}


# --------------------------------------------------------------------------- sessions
class Session:
    """Message history persisted to disk after every append (atomic write)."""

    def __init__(self, session_id: str, directory: str | Path = "sessions"):
        self.id = session_id
        self.path = Path(directory) / f"{session_id}.json"
        self.messages: list[dict] = []
        if self.path.exists():
            self.messages = json.loads(self.path.read_text())

    # -- persistence
    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, suffix=".tmp")
        with os.fdopen(fd, "w") as f:
            json.dump(self.messages, f)
        os.replace(tmp, self.path)  # atomic: a crash never leaves a half-written file

    def add_user(self, content: str | list[dict]) -> None:
        self.messages.append({"role": "user", "content": content})
        self.save()

    def add_assistant(self, content_blocks: list) -> None:
        # Store blocks exactly as returned (incl. thinking blocks) - pass back unchanged.
        self.messages.append({
            "role": "assistant",
            "content": [b.model_dump(mode="json", exclude_none=True) for b in content_blocks],
        })
        self.save()

    # -- resilience
    def repair_dangling_tool_use(self) -> bool:
        """If the process died between an assistant tool_use and our tool_results, the
        history is invalid (every tool_use needs a result). Close the gap with error
        results so the run can resume. Returns True if a repair was made."""
        if not self.messages or self.messages[-1]["role"] != "assistant":
            return False
        pending = [b for b in self.messages[-1]["content"] if b["type"] == "tool_use"]
        if not pending:
            return False
        self.add_user([
            {"type": "tool_result", "tool_use_id": b["id"], "is_error": True,
             "content": json.dumps({"error": True, "category": "transient", "retryable": True,
                                    "message": "Execution was interrupted; call this tool again."})}
            for b in pending
        ])
        return True

    def fork(self, new_id: str) -> "Session":
        """Branch the conversation (e.g. to try another approach) without touching the original."""
        child = Session(new_id, self.path.parent)
        child.messages = json.loads(json.dumps(self.messages))
        child.save()
        return child


# --------------------------------------------------------------------------- the loop
@dataclass
class AgentResult:
    status: str  # done | max_turns | truncated | refused | unexpected_stop
    text: str = ""
    turns: int = 0
    tool_calls: list[str] = field(default_factory=list)


def _error_result(tool_use_id: str, err: dict) -> dict:
    return {"type": "tool_result", "tool_use_id": tool_use_id, "is_error": True,
            "content": json.dumps(err)}


def execute_tool(block, tools: list[dict], handlers: dict[str, Handler], *,
                 max_retries: int = 2, sleep: Callable[[float], None] = time.sleep) -> dict:
    """Run one tool_use block and return its tool_result block. Never raises."""
    schema = next((t["input_schema"] for t in tools if t["name"] == block.name), None)
    handler = handlers.get(block.name)
    if schema is None or handler is None:
        return _error_result(block.id, ToolError("validation", f"Unknown tool '{block.name}'").to_dict())
    try:
        jsonschema.validate(block.input, schema)
    except jsonschema.ValidationError as e:
        return _error_result(block.id, ToolError("validation", f"Invalid input: {e.message}").to_dict())

    attempt = 0
    while True:
        try:
            result = handler(block.input)
            return {"type": "tool_result", "tool_use_id": block.id,
                    "content": result if isinstance(result, str) else json.dumps(result)}
        except ToolError as e:
            if e.retryable and e.category == "transient" and attempt < max_retries:
                sleep(0.5 * 2 ** attempt)  # exponential backoff
                attempt += 1
                continue
            return _error_result(block.id, e.to_dict())  # let the model decide what to do
        except Exception as e:  # a bug in our handler: don't crash the loop, don't invite retries
            return _error_result(block.id, ToolError("internal", f"{type(e).__name__}: {e}").to_dict())


def run_agent(client, *, model: str, system: str, tools: list[dict],
              handlers: dict[str, Handler], session: Session, user_message: str | None = None,
              max_turns: int = 12, max_tokens: int = 16000,
              sleep: Callable[[float], None] = time.sleep) -> AgentResult:
    """Run the loop until the model stops asking for tools."""
    session.repair_dangling_tool_use()
    if user_message is not None:
        session.add_user(user_message)

    result = AgentResult(status="max_turns")
    for turn in range(1, max_turns + 1):
        resp = client.messages.create(model=model, max_tokens=max_tokens, system=system,
                                      tools=tools, messages=session.messages)
        session.add_assistant(resp.content)
        result.turns = turn
        result.text = "".join(b.text for b in resp.content if b.type == "text")

        if resp.stop_reason == "end_turn":
            result.status = "done"
            return result
        if resp.stop_reason == "tool_use":
            calls = [b for b in resp.content if b.type == "tool_use"]
            result.tool_calls += [c.name for c in calls]
            # ONE user message with ALL results (keeps parallel tool calling healthy)
            session.add_user([execute_tool(c, tools, handlers, sleep=sleep) for c in calls])
            continue
        if resp.stop_reason == "pause_turn":
            continue  # server-side tool paused; just send the history back
        if resp.stop_reason == "max_tokens":
            result.status = "truncated"
            return result
        if resp.stop_reason == "refusal":
            result.status = "refused"
            return result
        result.status = "unexpected_stop"
        return result
    return result
