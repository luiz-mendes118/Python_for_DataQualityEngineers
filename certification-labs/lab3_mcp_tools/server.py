"""Lab 3c – the MCP server (stdio).  Run:  python server.py

Errors are returned as CallToolResult(is_error=True) with the structured payload, so the model
can read the category / retryable flag. Tool annotations (readOnlyHint / destructiveHint) are
HINTS for clients (e.g. to skip confirmation for read-only tools) - never a security boundary,
so treat annotations from servers you do not control as untrusted.
"""
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from mcp.server.mcpserver import MCPServer  # noqa: E402
from mcp.types import CallToolResult, TextContent, ToolAnnotations  # noqa: E402

from lab3_mcp_tools.core import run_tool  # noqa: E402
from lab3_mcp_tools.specs import TOOL_SPECS  # noqa: E402

mcp = MCPServer("dq-tools")


def _result(name: str, args: dict) -> CallToolResult:
    payload, is_error = run_tool(name, args)
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(payload))], is_error=is_error)


# Explicit typed signatures: MCPServer derives the input schema from them.
# Descriptions/annotations come from specs.py so there is ONE source of truth.
def get_order(order_id: str) -> CallToolResult:
    return _result("get_order", {"order_id": order_id})


def search_orders(customer_email: str, status: str | None = None, limit: int = 10) -> CallToolResult:
    return _result("search_orders", {"customer_email": customer_email, "status": status, "limit": limit})


def get_shipment_status(tracking_number: str) -> CallToolResult:
    return _result("get_shipment_status", {"tracking_number": tracking_number})


def cancel_order(order_id: str) -> CallToolResult:
    return _result("cancel_order", {"order_id": order_id})


_FUNCS = {f.__name__: f for f in (get_order, search_orders, get_shipment_status, cancel_order)}

for _spec in TOOL_SPECS:
    mcp.add_tool(_FUNCS[_spec["name"]], name=_spec["name"], description=_spec["description"],
                 annotations=ToolAnnotations(**_spec["annotations"]))

if __name__ == "__main__":
    mcp.run()
