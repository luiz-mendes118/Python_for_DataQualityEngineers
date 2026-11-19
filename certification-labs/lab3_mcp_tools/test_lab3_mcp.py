import asyncio
import json

import pytest

from . import core
from .specs import API_TOOLS, TOOL_SPECS


def test_every_description_says_when_to_use_and_when_not():
    for spec in TOOL_SPECS:
        d = spec["description"]
        assert len(d) > 150, f"{spec['name']} description too thin"
        assert "Use " in d or "Use when" in d, f"{spec['name']}: no 'when to use'"
        assert "Do NOT" in d or "Do not" in d, f"{spec['name']}: no sibling disambiguation"


def test_similar_tools_reference_each_other():
    by = {t["name"]: t["description"] for t in TOOL_SPECS}
    assert "search_orders" in by["get_order"] and "get_order" in by["search_orders"]
    assert "get_shipment_status" in by["get_order"] and "get_order" in by["get_shipment_status"]


def test_schemas_are_strict_and_annotations_present():
    for t in TOOL_SPECS:
        assert t["input_schema"]["additionalProperties"] is False
    assert [t["name"] for t in TOOL_SPECS if t["annotations"].get("destructiveHint")] == ["cancel_order"]
    assert all("annotations" not in t for t in API_TOOLS)


@pytest.mark.parametrize("name,args,category,retryable", [
    ("get_order", {"order_id": "12"}, "validation", False),           # the "400"
    ("get_order", {"order_id": "ORD-9999"}, "not_found", False),      # the "404"
    ("get_shipment_status", {"tracking_number": "ORD-1001"}, "validation", False),
    ("cancel_order", {"order_id": "ORD-1001"}, "business", False),
])
def test_errors_are_structured_with_category_and_retryable(name, args, category, retryable):
    payload, is_error = core.run_tool(name, args)
    assert is_error and payload["error"] is True
    assert (payload["category"], payload["retryable"]) == (category, retryable)
    assert payload["message"]


def test_transient_error_is_the_only_retryable_one(monkeypatch):
    monkeypatch.setattr(core, "TRANSIENT_FAILURES_LEFT", 1)  # the "503"
    payload, is_error = core.run_tool("get_order", {"order_id": "ORD-1001"})
    assert is_error and payload["category"] == "transient" and payload["retryable"] is True
    payload, is_error = core.run_tool("get_order", {"order_id": "ORD-1001"})  # retry succeeds
    assert not is_error and payload["status"] == "shipped"


def test_empty_search_is_success_not_error():
    payload, is_error = core.run_tool("search_orders", {"customer_email": "nobody@example.com"})
    assert not is_error and payload == {"count": 0, "orders": []}


def test_cancel_unshipped_order(monkeypatch):
    monkeypatch.setitem(core.ORDERS, "ORD-2000", {"customer_email": "x@y.z", "status": "processing",
                                                  "total": 1.0, "tracking_number": None})
    payload, is_error = core.run_tool("cancel_order", {"order_id": "ORD-2000"})
    assert not is_error and payload["status"] == "cancelled"


def test_mcp_server_returns_is_error_through_the_protocol():
    pytest.importorskip("mcp")
    from . import server
    result = asyncio.run(server.mcp.call_tool("get_order", {"order_id": "ORD-9999"}))
    assert result.is_error is True
    assert json.loads(result.content[0].text)["category"] == "not_found"
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    assert tools["cancel_order"].annotations.destructive_hint is True
    assert tools["get_order"].annotations.read_only_hint is True
