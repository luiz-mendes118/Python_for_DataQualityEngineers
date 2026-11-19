"""Shared helpers for all labs."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any


def _load_env(path: Path = Path(__file__).resolve().parent / ".env") -> None:
    """Minimal .env loader (KEY=VALUE lines). Real environment variables win."""
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip("\"'"))


_load_env()

# Opus 5.5 is the current default model. Thinking is always on for it, so we
# never send a `thinking` param. Forced tool_choice ("any"/"tool") returns a 400
# on this model, so every lab uses tool_choice=auto + an explicit instruction
# (+ strict=True on the tool) instead.
MODEL = os.environ.get("CLAUDE_MODEL", "claude-opus-5-5")


def get_client():
    import anthropic

    return anthropic.Anthropic()


def text_of(message: Any) -> str:
    """Concatenate the text blocks of a response."""
    return "".join(b.text for b in message.content if b.type == "text")


def call_tool(client, *, system: str, user: str, tool: dict, model: str = MODEL,
              max_tokens: int = 8000) -> dict:
    """Ask Claude to answer by calling exactly one tool; return its input dict.

    This is the "structured output via tool_use" pattern. With tool_choice=auto the
    instruction in `system` is what makes the model call the tool, and
    `strict: True` on the tool guarantees the input matches the schema.
    Raises ValueError if the model did not call the tool.
    """
    resp = client.messages.create(
        model=model,
        max_tokens=max_tokens,
        system=system + f"\n\nRespond ONLY by calling the `{tool['name']}` tool.",
        tools=[tool],
        tool_choice={"type": "auto"},
        messages=[{"role": "user", "content": user}],
    )
    for block in resp.content:
        if block.type == "tool_use" and block.name == tool["name"]:
            return block.input
    raise ValueError(f"model did not call {tool['name']} (stop_reason={resp.stop_reason})")
