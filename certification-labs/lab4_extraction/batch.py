"""Lab 4d – Message Batches API: submit many documents, collect, resubmit only the failures.

Batch API facts to remember: 50% cheaper, async (usually < 1h, max 24h), NOT for anything that
blocks a user/merge. Results come back in ANY order -> always key by custom_id. A multi-turn
validation-retry loop cannot run inside one batch; instead run the pass again for the failures.
"""
from __future__ import annotations

import time

from anthropic.types.message_create_params import MessageCreateParamsNonStreaming
from anthropic.types.messages.batch_create_params import Request

from common import MODEL

from .extract import SYSTEM
from .schema import INVOICE_TOOL
from .validate import validate_invoice


def build_requests(docs: dict[str, str], model: str = MODEL) -> list[Request]:
    return [Request(custom_id=doc_id, params=MessageCreateParamsNonStreaming(
        model=model, max_tokens=8000, system=SYSTEM, tools=[INVOICE_TOOL],
        tool_choice={"type": "auto"},
        messages=[{"role": "user", "content": f"<document>\n{text}\n</document>"}]))
        for doc_id, text in docs.items()]


def wait(client, batch_id: str, poll_s: float = 30, sleep=time.sleep):
    while True:
        b = client.messages.batches.retrieve(batch_id)
        if b.processing_status == "ended":
            return b
        sleep(poll_s)


def collect(client, batch_id: str) -> tuple[dict[str, dict], dict[str, str]]:
    """Returns (ok, failed): ok = {custom_id: data}; failed = {custom_id: reason}."""
    ok: dict[str, dict] = {}
    failed: dict[str, str] = {}
    for r in client.messages.batches.results(batch_id):
        t = r.result.type
        if t != "succeeded":
            failed[r.custom_id] = t if t != "errored" else f"errored:{r.result.error.type}"
            continue
        call = next((b for b in r.result.message.content if b.type == "tool_use"), None)
        if call is None:
            failed[r.custom_id] = "no_tool_call"
            continue
        errs = validate_invoice(call.input)
        if errs:
            failed[r.custom_id] = "invalid:" + "; ".join(errs)
        else:
            ok[r.custom_id] = call.input
    return ok, failed


def run_with_resubmit(client, docs: dict[str, str], *, rounds: int = 2, poll_s: float = 30, sleep=time.sleep):
    """Submit all docs; resubmit ONLY failed ones (not the whole 10k) up to `rounds` extra times.
    Documents that still fail go to the human-review list."""
    ok: dict[str, dict] = {}
    pending = dict(docs)
    reasons: dict[str, str] = {}
    for _ in range(rounds + 1):
        if not pending:
            break
        batch = client.messages.batches.create(requests=build_requests(pending))
        wait(client, batch.id, poll_s, sleep)
        good, bad = collect(client, batch.id)
        ok.update(good)
        reasons = bad
        pending = {i: docs[i] for i in bad}
    return ok, reasons  # reasons = still-failing docs -> human review / chunking
