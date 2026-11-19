"""Lab 7a – when to escalate vs resolve autonomously.

ESCALATE immediately when:
  1. the customer explicitly asks for a human              (honour it; don't try to talk them out of it)
  2. the request is not covered by any policy              (policy gap - don't improvise)
  3. the agent cannot make progress                        (repeated tool failures / no relevant tool)
  4. the action is high-stakes AND outside the agent's authority (e.g. refund above limit)
RESOLVE autonomously when a policy clearly covers the case, even if the customer is frustrated:
  acknowledge, fix it, and escalate only if they then ask or the fix fails.
Sentiment alone is NOT a trigger; neither is a high ticket count overall (look per category).
"""
from __future__ import annotations

from dataclasses import dataclass, field

REFUND_LIMIT = 100.0
MAX_FAILED_ATTEMPTS = 2


@dataclass
class Case:
    asks_for_human: bool = False
    covered_by_policy: bool = True
    failed_attempts: int = 0
    refund_amount: float = 0.0
    frustrated: bool = False
    tools_available: bool = True


@dataclass
class Decision:
    action: str                       # "escalate" | "resolve"
    reasons: list[str] = field(default_factory=list)


def decide(case: Case) -> Decision:
    reasons = []
    if case.asks_for_human:
        reasons.append("customer_requested_human")
    if not case.covered_by_policy:
        reasons.append("policy_gap")
    if case.failed_attempts >= MAX_FAILED_ATTEMPTS or not case.tools_available:
        reasons.append("unable_to_progress")
    if case.refund_amount > REFUND_LIMIT:
        reasons.append("exceeds_authority")
    return Decision("escalate" if reasons else "resolve", reasons)
