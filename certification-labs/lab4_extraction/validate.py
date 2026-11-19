"""Lab 4b – semantic validation (what a JSON schema cannot express)."""
from __future__ import annotations

import datetime as dt


def validate_invoice(inv: dict, tol: float = 0.01) -> list[str]:
    errors: list[str] = []
    if inv.get("invoice_date"):
        try:
            dt.date.fromisoformat(inv["invoice_date"])
        except ValueError:
            errors.append(f"invoice_date '{inv['invoice_date']}' is not a valid YYYY-MM-DD date")
    if inv.get("currency") == "other" and not inv.get("currency_detail"):
        errors.append("currency is 'other' but currency_detail is empty")
    items = inv.get("line_items") or []
    total = inv.get("stated_total")
    if items and total is not None:
        s = round(sum(i["amount"] for i in items), 2)
        if abs(s - total) > tol:
            errors.append(f"line items sum to {s} but stated_total is {total}")
    return errors
