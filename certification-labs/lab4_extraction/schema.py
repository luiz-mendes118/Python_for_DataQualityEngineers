"""Lab 4a – extraction schema.

Design rules practised:
* Fields the document may not contain are NULLABLE (["string","null"]). A required non-null
  field forces the model to invent a value when the source has none - the classic hallucination trap.
* Closed enums get an "other" escape hatch + a free-text detail field.
* Extract the grand total AND the line items separately; compare them in code (validate.py)
  instead of asking the model to "make them match".
* strict=True guarantees the tool input matches the schema (all properties required, no extras);
  "optional" is therefore expressed as nullable.
"""

INVOICE_TOOL = {
    "name": "record_invoice",
    "description": ("Record the data extracted from ONE invoice document. Use null for any field "
                    "that is not present in the document - never guess or compute missing values."),
    "strict": True,
    "input_schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["vendor", "invoice_number", "invoice_date", "currency", "currency_detail",
                     "line_items", "stated_total", "notes"],
        "properties": {
            "vendor": {"type": ["string", "null"]},
            "invoice_number": {"type": ["string", "null"]},
            "invoice_date": {"type": ["string", "null"], "description": "ISO 8601 date, YYYY-MM-DD"},
            "currency": {"type": ["string", "null"], "enum": ["USD", "EUR", "BRL", "GBP", "other", None]},
            "currency_detail": {"type": ["string", "null"], "description": "Only when currency is 'other'"},
            "line_items": {
                "type": "array",
                "items": {
                    "type": "object", "additionalProperties": False,
                    "required": ["description", "quantity", "amount"],
                    "properties": {
                        "description": {"type": "string"},
                        "quantity": {"type": ["number", "null"]},
                        "amount": {"type": "number", "description": "Line total as printed"},
                    },
                },
            },
            "stated_total": {"type": ["number", "null"], "description": "Grand total exactly as printed"},
            "notes": {"type": ["string", "null"], "description": "Anything ambiguous or illegible"},
        },
    },
}
