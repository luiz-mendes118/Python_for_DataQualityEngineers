"""A tiny in-memory knowledge base used as the agents' tool surface."""
from __future__ import annotations

from .agent import ToolError

DOCS = {
    "doc-1": "Completeness checks verify that required columns contain no nulls.",
    "doc-2": "Uniqueness checks verify that key columns contain no duplicates.",
    "doc-3": "Freshness checks compare max(updated_at) with the expected SLA window.",
}

TOOLS = [
    {
        "name": "search_kb",
        "description": ("Keyword search over the data-quality knowledge base. Returns a list of "
                        "{id, snippet}. Use FIRST to find candidate documents; use get_doc only "
                        "when you already know a document id."),
        "input_schema": {"type": "object", "properties": {"query": {"type": "string"}},
                         "required": ["query"], "additionalProperties": False},
    },
    {
        "name": "get_doc",
        "description": "Fetch the full text of one knowledge-base document by exact id (e.g. 'doc-2').",
        "input_schema": {"type": "object", "properties": {"doc_id": {"type": "string"}},
                         "required": ["doc_id"], "additionalProperties": False},
    },
]


def make_handlers(*, flaky_first_n: int = 0):
    """`flaky_first_n` makes search_kb fail transiently N times - handy for demos/tests."""
    state = {"failures_left": flaky_first_n}

    def search_kb(args: dict):
        if state["failures_left"] > 0:
            state["failures_left"] -= 1
            raise ToolError("transient", "search backend timed out", retryable=True)
        q = args["query"].lower()
        return [{"id": i, "snippet": t[:60]} for i, t in DOCS.items() if q in t.lower()]

    def get_doc(args: dict):
        if args["doc_id"] not in DOCS:
            raise ToolError("not_found", f"No document '{args['doc_id']}'. Use search_kb to find ids.")
        return {"id": args["doc_id"], "text": DOCS[args["doc_id"]]}

    return {"search_kb": search_kb, "get_doc": get_doc}
