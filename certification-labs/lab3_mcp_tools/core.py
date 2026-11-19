"""Lab 3a – pure tool logic with structured error responses.

Error contract (what the model sees when a tool fails):
    {"error": true, "category": "...", "retryable": bool, "message": "...", "hint": "..."}

category   retryable  meaning / what the agent should do
---------  ---------  -----------------------------------------------------------
validation   false     bad input format -> fix the argument, don't repeat unchanged
not_found    false     valid request, nothing there -> tell the user / try search_orders
permission   false     caller may not do this -> escalate, never retry
business     false     rule violation (e.g. order already shipped) -> explain to the user
transient    true      timeout / 503 -> retry the same call (with backoff)

Note the 400 / 404 / 503 mapping from the exam: ALL of them are returned as tool results with
is_error=True (the model must be able to read and react to them). JSON-RPC protocol errors are
reserved for protocol-level problems (unknown tool, malformed request), not business outcomes.
"""
from __future__ import annotations

import re
from typing import Any

ORDERS = {
    "ORD-1001": {"customer_email": "ana@example.com", "status": "shipped", "total": 59.90,
                 "tracking_number": "TRK-778899"},
    "ORD-1002": {"customer_email": "ana@example.com", "status": "processing", "total": 120.00,
                 "tracking_number": None},
    "ORD-1003": {"customer_email": "bob@example.com", "status": "delivered", "total": 15.00,
                 "tracking_number": "TRK-112233"},
}
SHIPMENTS = {
    "TRK-778899": {"carrier": "DHL", "state": "in_transit", "eta": "2026-11-16"},
    "TRK-112233": {"carrier": "FedEx", "state": "delivered", "eta": None},
}

_ORDER_ID = re.compile(r"^ORD-\d{4,}$")
_TRACKING = re.compile(r"^TRK-\d{6,}$")


class ToolFailure(Exception):
    def __init__(self, category: str, message: str, retryable: bool = False, hint: str = ""):
        super().__init__(message)
        self.payload = {"error": True, "category": category, "retryable": retryable,
                        "message": message, "hint": hint}


# Test hook: make the next N calls fail transiently (simulates a 503 from a backend).
TRANSIENT_FAILURES_LEFT = 0


def _maybe_fail_transiently():
    global TRANSIENT_FAILURES_LEFT
    if TRANSIENT_FAILURES_LEFT > 0:
        TRANSIENT_FAILURES_LEFT -= 1
        raise ToolFailure("transient", "Order service unavailable (503).", retryable=True,
                          hint="Retry the same call after a short delay.")


def get_order(order_id: str) -> dict:
    if not _ORDER_ID.match(order_id or ""):
        raise ToolFailure("validation", f"'{order_id}' is not an order id.", hint="Format is ORD-1234.")
    _maybe_fail_transiently()
    if order_id not in ORDERS:
        raise ToolFailure("not_found", f"No order {order_id}.",
                          hint="Use search_orders with the customer's email to find the right id.")
    return {"order_id": order_id, **ORDERS[order_id]}


def search_orders(customer_email: str, status: str | None = None, limit: int = 10) -> dict:
    if "@" not in (customer_email or ""):
        raise ToolFailure("validation", "customer_email must be an email address.")
    _maybe_fail_transiently()
    rows = [{"order_id": k, "status": v["status"], "total": v["total"]}
            for k, v in ORDERS.items()
            if v["customer_email"] == customer_email.lower() and (status is None or v["status"] == status)]
    return {"count": len(rows), "orders": rows[:limit]}  # empty list is a SUCCESS, not an error


def get_shipment_status(tracking_number: str) -> dict:
    if not _TRACKING.match(tracking_number or ""):
        raise ToolFailure("validation", f"'{tracking_number}' is not a tracking number.",
                          hint="Format is TRK-123456. Order ids (ORD-...) are not tracking numbers; "
                               "get_order returns the tracking_number.")
    _maybe_fail_transiently()
    if tracking_number not in SHIPMENTS:
        raise ToolFailure("not_found", f"Unknown tracking number {tracking_number}.")
    return {"tracking_number": tracking_number, **SHIPMENTS[tracking_number]}


def cancel_order(order_id: str, caller_role: str = "agent") -> dict:
    if caller_role != "agent":
        raise ToolFailure("permission", "Only the support agent role may cancel orders.")
    order = get_order(order_id)
    if order["status"] in ("shipped", "delivered"):
        raise ToolFailure("business", f"Order {order_id} is already {order['status']} and cannot be cancelled.",
                          hint="Offer a return instead.")
    ORDERS[order_id]["status"] = "cancelled"
    return {"order_id": order_id, "status": "cancelled"}


FUNCTIONS = {
    "get_order": lambda a: get_order(a.get("order_id")),
    "search_orders": lambda a: search_orders(a.get("customer_email"), a.get("status"), a.get("limit", 10)),
    "get_shipment_status": lambda a: get_shipment_status(a.get("tracking_number")),
    "cancel_order": lambda a: cancel_order(a.get("order_id")),
}


def run_tool(name: str, args: dict[str, Any]) -> tuple[dict, bool]:
    """Returns (payload, is_error). Never raises."""
    try:
        return FUNCTIONS[name](args), False
    except ToolFailure as e:
        return e.payload, True
    except KeyError:
        return ToolFailure("validation", f"Unknown tool {name}").payload, True
