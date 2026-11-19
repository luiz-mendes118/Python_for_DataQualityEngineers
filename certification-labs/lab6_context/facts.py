"""Lab 6b – extract structured facts from verbose tool output; 6c – delegate to a subagent.

Verbose tool output (full logs, 500-row query results, whole files) should not live in the main
context. Two tools:
  * extract_facts: reduce raw output to the few structured facts the task needs, keeping the
    source pointer so the claim can be re-checked.
  * delegate_reading: a subagent reads the big material in ITS OWN context window and returns a
    short, cited summary; the main agent only ever holds the summary.
"""
from __future__ import annotations

from common import MODEL, call_tool

FACTS_TOOL = {
    "name": "record_facts",
    "description": "Record only the facts relevant to the stated goal. Omit anything irrelevant.",
    "strict": True,
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["facts", "unanswered"],
        "properties": {
            "facts": {"type": "array", "items": {
                "type": "object", "additionalProperties": False, "required": ["fact", "source"],
                "properties": {"fact": {"type": "string"},
                               "source": {"type": "string", "description": "line number, row id or file"}}}},
            "unanswered": {"type": "array", "items": {"type": "string"},
                           "description": "Parts of the goal the output could not answer"},
        },
    },
}


def extract_facts(client, goal: str, raw_output: str) -> dict:
    return call_tool(client, tool=FACTS_TOOL, model=MODEL,
                     system="You condense verbose tool output into the facts needed for a goal. "
                            "Never add facts that are not in the output.",
                     user=f"Goal: {goal}\n\n<tool_output>\n{raw_output}\n</tool_output>")


def delegate_reading(client, question: str, material: dict[str, str], max_words: int = 120) -> str:
    """Subagent with a fresh context: sees all the material, returns only a short cited answer."""
    body = "\n".join(f'<doc id="{k}">\n{v}\n</doc>' for k, v in material.items())
    resp = client.messages.create(
        model=MODEL, max_tokens=4000,
        system=f"Answer the question from the documents in at most {max_words} words. Cite doc ids like [id]. "
               "If the answer is not in the documents, say so.",
        messages=[{"role": "user", "content": f"{body}\n\nQuestion: {question}"}])
    return "".join(b.text for b in resp.content if b.type == "text")


def trim_log(lines: list[str], keep_patterns: tuple[str, ...] = ("ERROR", "WARN"), context: int = 1,
             max_lines: int = 40) -> list[str]:
    """Deterministic pre-filter (no LLM cost): keep matching lines +/- context, cap the total."""
    keep: set[int] = set()
    for i, line in enumerate(lines):
        if any(p in line for p in keep_patterns):
            keep.update(range(max(0, i - context), min(len(lines), i + context + 1)))
    out = [f"{i + 1}: {lines[i]}" for i in sorted(keep)]
    if len(out) > max_lines:
        out = out[:max_lines] + [f"... {len(out) - max_lines} more matching lines truncated"]
    return out
