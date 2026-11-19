from testing import FakeClient, message, text, tool_use

from . import facts
from .scratchpad import Scratchpad


def test_scratchpad_survives_restart_and_is_idempotent(tmp_path):
    p = tmp_path / "SCRATCHPAD.md"
    sp = Scratchpad(p)
    sp.add("Goal", "Find why nightly load is late")
    sp.add("Facts", "Load starts 02:10 [log:14]")
    sp.add("Facts", "Load starts 02:10 [log:14]")  # duplicate after restart: ignored
    sp.add("Todo", "Check upstream export time")
    reloaded = Scratchpad(p)                          # "new session"
    out = reloaded.render()
    assert out.count("Load starts 02:10") == 1 and "Check upstream export time" in out
    reloaded.complete_todo("Check upstream export time")
    assert "- DONE: Check upstream export time" in reloaded.render()
    assert "- Check upstream export time\n" not in reloaded.render().split("## Decisions")[0]  # no longer in Todo
    assert reloaded.render().rstrip("\n").endswith("## Todo\n</scratchpad>")


def test_trim_log_keeps_matches_with_context_and_line_numbers():
    lines = [f"INFO row {i}" for i in range(100)]
    lines[50] = "ERROR load failed"
    out = facts.trim_log(lines)
    assert out == ["50: INFO row 49", "51: ERROR load failed", "52: INFO row 51"]
    many = ["ERROR x"] * 100
    assert facts.trim_log(many)[-1].startswith("... ")


def test_extract_facts_returns_compact_structured_result_with_sources():
    payload = {"facts": [{"fact": "load failed", "source": "line 51"}], "unanswered": ["root cause"]}
    client = FakeClient([message("tool_use", tool_use("record_facts", payload))])
    raw = "x" * 10_000
    out = facts.extract_facts(client, "why failed?", raw)
    assert out == payload and len(str(out)) < len(raw) / 20


def test_delegate_keeps_big_material_out_of_the_callers_context():
    client = FakeClient([message("end_turn", text("Freshness uses SLA windows [doc-3]."))])
    answer = facts.delegate_reading(client, "q", {"doc-3": "long " * 5000})
    assert answer == "Freshness uses SLA windows [doc-3]." and len(answer) < 100
    assert "doc-3" in client.calls[0]["messages"][0]["content"]
