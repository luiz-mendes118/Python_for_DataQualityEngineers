"""Lab 3d – test tool-selection reliability with ambiguous requests.

Live (needs ANTHROPIC_API_KEY):  python -m lab3_mcp_tools.selection_eval [--runs 3]

For each request we offer the tools (tool_choice=auto, no execution) and record which tool the
model picks FIRST. Ambiguous requests are the interesting ones - when accuracy is low, improve
the DESCRIPTIONS first (add "Do NOT use for..."), then add few-shot examples, then consider
hooks. Re-run to see the change.  `expected=None` means "ask a clarifying question / no call".
"""
from __future__ import annotations

import argparse
import collections

from common import MODEL, get_client

from .specs import API_TOOLS

CASES = [
    # (user request, expected first tool or None, why it is tricky)
    ("What's the status of order ORD-1001?", "get_order", "clear baseline"),
    ("Where is my package? My order is ORD-1001.", "get_order", "needs tracking number first; shipment tool is the trap"),
    ("Track TRK-778899", "get_shipment_status", "clear baseline"),
    ("Show me everything ana@example.com ordered", "search_orders", "email, no id"),
    ("Has ana@example.com's order shipped yet?", "search_orders", "email + status question, could tempt get_order"),
    ("Can I still cancel ORD-1002?", "get_order", "question about cancelling - check status, don't destructively cancel"),
    ("Please cancel ORD-1002, I changed my mind.", "cancel_order", "explicit cancel request"),
    ("My order never arrived", None, "no id, no email -> should ask, not guess"),
]


def first_tool(client, request: str) -> str | None:
    resp = client.messages.create(
        model=MODEL, max_tokens=2000, tools=API_TOOLS, tool_choice={"type": "auto"},
        system="You are a support agent. Pick the single best next tool, or ask a question if you lack required inputs.",
        messages=[{"role": "user", "content": request}])
    return next((b.name for b in resp.content if b.type == "tool_use"), None)


def run(client, runs: int = 3) -> float:
    correct = total = 0
    for request, expected, why in CASES:
        picks = collections.Counter(first_tool(client, request) for _ in range(runs))
        ok = picks[expected]
        correct, total = correct + ok, total + runs
        print(f"{'OK ' if ok == runs else 'BAD'} {ok}/{runs}  {request!r}  expected={expected}  got={dict(picks)}  # {why}")
    print(f"\nselection accuracy: {correct}/{total} = {correct/total:.0%}")
    return correct / total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    run(get_client(), ap.parse_args().runs)
