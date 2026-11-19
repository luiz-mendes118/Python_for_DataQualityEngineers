"""Fake Anthropic client so every lab can be unit-tested offline."""
from __future__ import annotations

import itertools
from typing import Any, Callable

from anthropic.types import Message, TextBlock, ToolUseBlock, Usage

_ids = itertools.count(1)


def text(s: str) -> TextBlock:
    return TextBlock(type="text", text=s, citations=None)


def tool_use(name: str, input: dict, id: str | None = None) -> ToolUseBlock:
    return ToolUseBlock(type="tool_use", id=id or f"toolu_{next(_ids)}", name=name, input=input)


def message(stop_reason: str, *blocks) -> Message:
    return Message(
        id=f"msg_{next(_ids)}", type="message", role="assistant", model="fake",
        content=list(blocks), stop_reason=stop_reason,
        usage=Usage(input_tokens=1, output_tokens=1),
    )


class _Messages:
    def __init__(self, owner: "FakeClient"):
        self._owner = owner

    def create(self, **kwargs: Any):
        # deep-ish copy: the agent keeps mutating its message list after the call
        self._owner.calls.append({**kwargs, "messages": [dict(m) for m in kwargs.get("messages", [])]})
        r = self._owner.script
        nxt = r(kwargs) if callable(r) else r.pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt


class FakeClient:
    """`script` is a list of Messages/Exceptions, or a callable(kwargs) -> Message."""

    def __init__(self, script: list | Callable[[dict], Any]):
        self.script = script
        self.calls: list[dict] = []
        self.messages = _Messages(self)
