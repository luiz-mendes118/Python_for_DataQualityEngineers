import json
from types import SimpleNamespace as NS

import jsonschema

from testing import FakeClient, message, text, tool_use

from . import batch
from .extract import extract_invoice
from .schema import INVOICE_TOOL
from .validate import validate_invoice

GOOD = {"vendor": "Acme", "invoice_number": "A-1", "invoice_date": "2026-01-31", "currency": "USD",
        "currency_detail": None, "line_items": [{"description": "x", "quantity": 2, "amount": 10.0},
                                                {"description": "y", "quantity": None, "amount": 5.5}],
        "stated_total": 15.5, "notes": None}
BAD_TOTAL = {**GOOD, "stated_total": 99.0}


def test_schema_allows_nulls_for_missing_fields():
    sparse = {**GOOD, "vendor": None, "invoice_number": None, "invoice_date": None, "currency": None,
              "stated_total": None}
    jsonschema.validate(sparse, INVOICE_TOOL["input_schema"])


def test_schema_is_strict_compatible():
    s = INVOICE_TOOL["input_schema"]
    assert INVOICE_TOOL["strict"] and s["additionalProperties"] is False
    assert set(s["required"]) == set(s["properties"])  # strict: every property required (optional == nullable)


def test_validate_catches_sum_mismatch_bad_date_and_other_currency():
    errs = validate_invoice({**BAD_TOTAL, "invoice_date": "2026-13-45", "currency": "other"})
    assert len(errs) == 3
    assert validate_invoice(GOOD) == []


def test_validation_retry_succeeds_on_second_attempt():
    client = FakeClient([message("tool_use", tool_use("record_invoice", BAD_TOTAL, id="t1")),
                         message("tool_use", tool_use("record_invoice", GOOD, id="t2"))])
    r = extract_invoice(client, "doc")
    assert r.data == GOOD and r.attempts == 2 and not r.needs_review
    feedback = client.calls[1]["messages"][-1]["content"][0]
    assert feedback["is_error"] and "line items sum to 15.5 but stated_total is 99.0" in feedback["content"]
    assert feedback["tool_use_id"] == "t1"


def test_persistent_failure_goes_to_human_review_after_bounded_retries():
    client = FakeClient(lambda kw: message("tool_use", tool_use("record_invoice", BAD_TOTAL)))
    r = extract_invoice(client, "doc", max_retries=2)
    assert r.needs_review and r.attempts == 3 and len(client.calls) == 3 and r.errors


def test_no_tool_call_is_flagged():
    r = extract_invoice(FakeClient([message("end_turn", text("I can't"))]), "doc")
    assert r.needs_review and r.data is None


# ---------------------------------------------------------------- batches
def _result(cid, kind, data=None, err_type=None):
    if kind == "succeeded":
        res = NS(type="succeeded", message=NS(content=[NS(type="tool_use", input=data)]))
    elif kind == "errored":
        res = NS(type="errored", error=NS(type=err_type))
    else:
        res = NS(type=kind)
    return NS(custom_id=cid, result=res)


class FakeBatches:
    def __init__(self, rounds):
        self.rounds, self.created = rounds, []

    def create(self, requests):
        self.created.append([r["custom_id"] for r in requests])
        return NS(id=f"b{len(self.created)}")

    def retrieve(self, bid):
        return NS(processing_status="ended")

    def results(self, bid):
        return self.rounds[int(bid[1:]) - 1]


def test_batch_resubmits_only_failed_documents_and_keys_by_custom_id():
    rounds = [
        [_result("d3", "succeeded", GOOD), _result("d1", "errored", err_type="overloaded_error"),
         _result("d2", "succeeded", BAD_TOTAL), _result("d4", "expired")],   # out of order on purpose
        [_result("d1", "succeeded", GOOD), _result("d2", "succeeded", GOOD), _result("d4", "expired")],
        [_result("d4", "expired")],
    ]
    client = NS(messages=NS(batches=FakeBatches(rounds)))
    ok, still_failing = batch.run_with_resubmit(client, {f"d{i}": "t" for i in range(1, 5)}, rounds=2,
                                                sleep=lambda s: None)
    created = client.messages.batches.created
    assert created[0] == ["d1", "d2", "d3", "d4"]
    assert sorted(created[1]) == ["d1", "d2", "d4"] and created[2] == ["d4"]   # never resend the whole set
    assert sorted(ok) == ["d1", "d2", "d3"] and list(still_failing) == ["d4"]


def test_build_requests_has_unique_custom_ids_and_tool():
    reqs = batch.build_requests({"a": "x", "b": "y"}, model="fake")
    assert [r["custom_id"] for r in reqs] == ["a", "b"] and reqs[0]["params"]["tools"][0]["name"] == "record_invoice"
