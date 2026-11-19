"""Lab 3b – tool descriptions that differentiate similar tools.

A good description answers: WHAT it does, WHEN to use it, WHEN NOT to use it (name the sibling
tool instead), the input FORMAT with an example, and what it RETURNS (incl. empty/error cases).
Minimal descriptions lose to the model's bias for generic tools - say why this tool is the right one.
"""

TOOL_SPECS = [
    {
        "name": "get_order",
        "description": (
            "Fetch ONE order by its exact order id (format ORD-1234, e.g. 'ORD-1001'). Returns status, "
            "total, customer_email and tracking_number. "
            "Use when the user (or an earlier tool result) gives you a specific order id. "
            "Do NOT use to look up a customer's orders by email - use search_orders. "
            "Do NOT use for live carrier tracking - use get_shipment_status with the tracking_number "
            "this tool returns. Fails with not_found if the id does not exist."),
        "input_schema": {"type": "object", "properties": {"order_id": {"type": "string", "description": "e.g. ORD-1001"}},
                         "required": ["order_id"], "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "search_orders",
        "description": (
            "List orders for a customer by email address, optionally filtered by status "
            "(processing, shipped, delivered, cancelled). Returns up to `limit` summaries "
            "(order_id, status, total); an empty list means the customer has no matching orders "
            "(not an error). "
            "Use when you have an email but no order id, or the user asks 'what orders do I have'. "
            "Do NOT use when you already have an order id - use get_order."),
        "input_schema": {"type": "object", "properties": {
            "customer_email": {"type": "string"},
            "status": {"type": "string", "enum": ["processing", "shipped", "delivered", "cancelled"]},
            "limit": {"type": "integer", "default": 10}},
            "required": ["customer_email"], "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "get_shipment_status",
        "description": (
            "Get live carrier status (carrier, state, ETA) for a shipment by TRACKING number "
            "(format TRK-123456). Use for 'where is my package' questions after you have the "
            "tracking_number from get_order. Do NOT pass an order id (ORD-...) - that is rejected "
            "with a validation error. Order status alone (processing/shipped) comes from get_order."),
        "input_schema": {"type": "object", "properties": {"tracking_number": {"type": "string"}},
                         "required": ["tracking_number"], "additionalProperties": False},
        "annotations": {"readOnlyHint": True},
    },
    {
        "name": "cancel_order",
        "description": (
            "PERMANENTLY cancel an order that has not shipped yet. Use only when the user explicitly "
            "asks to cancel. Fails with a business error if the order is already shipped or "
            "delivered (offer a return instead). Do NOT call to merely check whether cancellation is "
            "possible - read the status with get_order first."),
        "input_schema": {"type": "object", "properties": {"order_id": {"type": "string"}},
                         "required": ["order_id"], "additionalProperties": False},
        "annotations": {"destructiveHint": True, "readOnlyHint": False},
    },
]

# Anthropic API tool format (drops MCP-only `annotations`).
API_TOOLS = [{k: v for k, v in t.items() if k != "annotations"} for t in TOOL_SPECS]
