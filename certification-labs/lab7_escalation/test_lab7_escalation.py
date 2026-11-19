import random

import pytest

from .policy import Case, decide
from .router import Item, accuracy_by_category, calibrate, route


@pytest.mark.parametrize("case,action,reasons", [
    (Case(asks_for_human=True), "escalate", ["customer_requested_human"]),
    (Case(covered_by_policy=False), "escalate", ["policy_gap"]),
    (Case(failed_attempts=2), "escalate", ["unable_to_progress"]),
    (Case(tools_available=False), "escalate", ["unable_to_progress"]),
    (Case(refund_amount=250), "escalate", ["exceeds_authority"]),
    (Case(frustrated=True, covered_by_policy=True, refund_amount=20), "resolve", []),  # sentiment != trigger
    (Case(), "resolve", []),
])
def test_escalation_decisions(case, action, reasons):
    d = decide(case)
    assert (d.action, d.reasons) == (action, reasons)


def test_human_request_wins_even_when_policy_covers_it():
    assert decide(Case(asks_for_human=True, covered_by_policy=True)).action == "escalate"


def _labelled():
    items = []
    # "invoices" are reliable at high confidence; "handwritten" is bad even when confident.
    for i in range(40):
        items.append(Item(f"i{i}", "invoice", 0.6 + i * 0.01, correct=(i > 8)))
        items.append(Item(f"h{i}", "handwritten", 0.6 + i * 0.01, correct=(i % 2 == 0)))
    return items


def test_overall_accuracy_hides_a_weak_category():
    acc = accuracy_by_category(_labelled())
    overall = sum(i.correct for i in _labelled()) / len(_labelled())
    assert acc["invoice"] > 0.75 and acc["handwritten"] == 0.5 and 0.6 < overall < 0.7


def test_calibration_gives_per_category_thresholds():
    th = calibrate(_labelled(), target_accuracy=0.95)
    assert th["invoice"] < 1.0           # some confidence level is safe to auto-approve
    assert th["handwritten"] > 1.0       # never reaches target -> always human review


def test_routing_tiers_and_qa_sampling():
    th = {"invoice": 0.9}
    rng = random.Random(0)
    assert route(Item("a", "invoice", 0.95), th, qa_sample_rate=0, rng=rng) == "auto_approve"
    assert route(Item("b", "invoice", 0.7), th, rng=rng) == "human_review"
    assert route(Item("c", "invoice", 0.3), th, rng=rng) == "human_review_low_confidence"
    assert route(Item("d", "never_seen", 0.99), th, rng=rng) == "human_review"   # unknown category: don't trust
    sampled = sum(route(Item(str(i), "invoice", 0.99), th, qa_sample_rate=0.1, rng=random.Random(i)) ==
                  "auto_approve_qa_sample" for i in range(1000))
    assert 50 < sampled < 150
