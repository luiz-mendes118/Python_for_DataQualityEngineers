"""Lab 4c – extraction with a validation-retry loop.

Flow: extract -> validate (schema is guaranteed by strict mode; semantics checked in code)
      -> on failure send the SPECIFIC errors back as a tool_result(is_error) and let the model
      correct itself -> after max_retries, stop and flag for human review.

When retrying is pointless: if the information is simply absent from the document, retrying
makes the model guess. The prompt therefore says "report the discrepancy in notes / use null",
and a persistent mismatch is routed to review rather than looped on.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

from common import MODEL

from .schema import INVOICE_TOOL
from .validate import validate_invoice

SYSTEM = (
    "Extract invoice data by calling `record_invoice`. Copy values exactly as printed. "
    "Use null when a field is not in the document. Do not compute or correct numbers: if the "
    "printed total disagrees with the line items, keep both as printed and mention it in notes."
)


@dataclass
class Extraction:
    data: dict | None
    errors: list[str] = field(default_factory=list)
    attempts: int = 0
    needs_review: bool = False


def extract_invoice(client, document: str, *, model: str = MODEL, max_retries: int = 2) -> Extraction:
    messages = [{"role": "user", "content": f"<document>\n{document}\n</document>"}]
    last_data, errors = None, []
    for attempt in range(1, max_retries + 2):
        resp = client.messages.create(
            model=model, max_tokens=8000, system=SYSTEM, tools=[INVOICE_TOOL],
            tool_choice={"type": "auto"}, messages=messages)
        call = next((b for b in resp.content if b.type == "tool_use" and b.name == "record_invoice"), None)
        if call is None:
            return Extraction(None, ["model did not call record_invoice"], attempt, needs_review=True)
        last_data, errors = call.input, validate_invoice(call.input)
        if not errors:
            return Extraction(last_data, [], attempt)
        # Retry with specific feedback. Pass the assistant turn back unchanged, then the results.
        messages.append({"role": "assistant", "content": [b.model_dump(mode="json", exclude_none=True) for b in resp.content]})
        messages.append({"role": "user", "content": [{
            "type": "tool_result", "tool_use_id": call.id, "is_error": True,
            "content": "Validation failed:\n- " + "\n- ".join(errors) +
                       "\nRe-read the document and call record_invoice again. If the document itself is "
                       "inconsistent, keep the printed values and explain in notes."}]})
    return Extraction(last_data, errors, max_retries + 1, needs_review=True)
