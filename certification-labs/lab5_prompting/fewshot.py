"""Lab 5a – few-shot examples for ambiguous scenarios.

Few-shot works best on the AMBIGUOUS cases (where the label is not obvious from the wording),
and each example should show the reasoning that resolves the ambiguity, not only the answer.
Use varied examples that cover the boundaries between categories.
"""
from common import MODEL, call_tool

TRIAGE_TOOL = {
    "name": "triage",
    "description": "Record the triage decision for one support ticket.",
    "strict": True,
    "input_schema": {
        "type": "object", "additionalProperties": False,
        "required": ["category", "reasoning"],
        "properties": {
            "category": {"type": "string", "enum": ["billing", "account_access", "bug", "feature_request"]},
            "reasoning": {"type": "string", "description": "One sentence naming the deciding signal"},
        },
    },
}

# Each example is a BOUNDARY case: two categories look plausible.
EXAMPLES = [
    ("I was charged twice and now I can't log in.",
     "billing", "Two issues; the money problem is the root cause and has the stricter SLA, so billing wins."),
    ("The invoice PDF button does nothing.",
     "bug", "It mentions an invoice, but the failure is a broken UI element, not a charge question."),
    ("It would be great if I could download invoices as CSV.",
     "feature_request", "Mentions invoices but asks for new capability that does not exist."),
    ("My password reset email never arrives.",
     "account_access", "Can't sign in; the email delivery fault is a symptom, the user's goal is access."),
]

SYSTEM = (
    "You triage support tickets. When a ticket fits several categories, choose the one that "
    "describes the user's underlying goal or the highest-severity problem.\n\n<examples>\n"
    + "\n".join(f"<example>\nTicket: {t}\ncategory: {c}\nreasoning: {r}\n</example>" for t, c, r in EXAMPLES)
    + "\n</examples>"
)


def triage(client, ticket: str) -> dict:
    return call_tool(client, system=SYSTEM, user=f"Ticket: {ticket}", tool=TRIAGE_TOOL, model=MODEL)
