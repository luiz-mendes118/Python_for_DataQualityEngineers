import json

from testing import FakeClient, message, text, tool_use

from .agent import Session, ToolError, run_agent
from .coordinator import research
from .kb_tools import TOOLS, make_handlers

NOSLEEP = lambda s: None  # noqa: E731


def _run(client, tmp_path, handlers=None, **kw):
    return run_agent(client, model="fake", system="s", tools=TOOLS,
                     handlers=handlers or make_handlers(), session=Session("t", tmp_path),
                     user_message="hi", sleep=NOSLEEP, **kw)


def test_loop_runs_tool_then_ends(tmp_path):
    client = FakeClient([
        message("tool_use", tool_use("get_doc", {"doc_id": "doc-1"}, id="t1")),
        message("end_turn", text("done")),
    ])
    res = _run(client, tmp_path)
    assert (res.status, res.text, res.tool_calls) == ("done", "done", ["get_doc"])
    tool_result = client.calls[1]["messages"][-1]["content"][0]
    assert tool_result["tool_use_id"] == "t1" and "is_error" not in tool_result


def test_parallel_tool_calls_return_results_in_one_message(tmp_path):
    client = FakeClient([
        message("tool_use", tool_use("get_doc", {"doc_id": "doc-1"}, id="a"),
                tool_use("get_doc", {"doc_id": "doc-2"}, id="b")),
        message("end_turn", text("ok")),
    ])
    _run(client, tmp_path)
    last = client.calls[1]["messages"][-1]
    assert last["role"] == "user" and [r["tool_use_id"] for r in last["content"]] == ["a", "b"]


def test_transient_error_is_retried_inside_the_loop(tmp_path):
    client = FakeClient([
        message("tool_use", tool_use("search_kb", {"query": "fresh"}, id="t1")),
        message("end_turn", text("ok")),
    ])
    _run(client, tmp_path, handlers=make_handlers(flaky_first_n=2))
    result = client.calls[1]["messages"][-1]["content"][0]
    assert "is_error" not in result  # 2 failures, then success; the model never saw the blip


def test_non_retryable_error_reaches_model_as_structured_is_error(tmp_path):
    client = FakeClient([
        message("tool_use", tool_use("get_doc", {"doc_id": "nope"}, id="t1")),
        message("end_turn", text("sorry")),
    ])
    _run(client, tmp_path)
    r = client.calls[1]["messages"][-1]["content"][0]
    err = json.loads(r["content"])
    assert r["is_error"] and err["category"] == "not_found" and err["retryable"] is False


def test_invalid_input_and_unknown_tool_do_not_crash(tmp_path):
    client = FakeClient([
        message("tool_use", tool_use("get_doc", {"wrong": 1}, id="a"), tool_use("ghost", {}, id="b")),
        message("end_turn", text("ok")),
    ])
    res = _run(client, tmp_path)
    cats = [json.loads(r["content"])["category"] for r in client.calls[1]["messages"][-1]["content"]]
    assert res.status == "done" and cats == ["validation", "validation"]


def test_handler_bug_becomes_internal_non_retryable_error(tmp_path):
    def boom(_):
        raise RuntimeError("bug")
    client = FakeClient([message("tool_use", tool_use("get_doc", {"doc_id": "x"}, id="a")),
                         message("end_turn", text("ok"))])
    _run(client, tmp_path, handlers={"get_doc": boom, "search_kb": boom})
    err = json.loads(client.calls[1]["messages"][-1]["content"][0]["content"])
    assert err["category"] == "internal" and err["retryable"] is False


def test_max_turns_guard(tmp_path):
    loop_forever = lambda kw: message("tool_use", tool_use("get_doc", {"doc_id": "doc-1"}))  # noqa: E731
    res = _run(FakeClient(loop_forever), tmp_path, max_turns=3)
    assert res.status == "max_turns" and res.turns == 3


def test_truncated_and_refusal_statuses(tmp_path):
    assert _run(FakeClient([message("max_tokens", text("..."))]), tmp_path).status == "truncated"
    assert _run(FakeClient([message("refusal")]), tmp_path).status == "refused"


def test_session_persists_resumes_and_repairs_dangling_tool_use(tmp_path):
    # Run 1 "crashes" right after the assistant asked for a tool.
    s = Session("crash", tmp_path)
    s.add_user("q")
    s.add_assistant(message("tool_use", tool_use("get_doc", {"doc_id": "doc-1"}, id="t9")).content)

    resumed = Session("crash", tmp_path)  # new process, reads from disk
    assert len(resumed.messages) == 2
    client = FakeClient([message("end_turn", text("recovered"))])
    res = run_agent(client, model="fake", system="s", tools=TOOLS, handlers=make_handlers(),
                    session=resumed, sleep=NOSLEEP)
    sent = client.calls[0]["messages"]
    assert res.status == "done" and sent[-1]["content"][0]["tool_use_id"] == "t9"
    assert sent[-1]["content"][0]["is_error"] is True


def test_fork_is_independent(tmp_path):
    s = Session("a", tmp_path)
    s.add_user("hello")
    child = s.fork("b")
    child.add_user("more")
    assert len(s.messages) == 1 and len(Session("b", tmp_path).messages) == 2


# ---------------------------------------------------------------- coordinator
def _subagent_reply(task_text: str):
    topic = "fresh" if "freshness" in task_text else "complete"
    if "FAIL" in task_text:
        return message("max_tokens", text("..."))
    return message("end_turn", text(json.dumps(
        {"findings": [{"claim": f"{topic} claim", "source": "doc-3"}], "gaps": []})))


def test_coordinator_parallel_fanout_and_explicit_injection(tmp_path):
    synth_seen = {}

    def script(kw):
        if "research subagent" in kw["system"]:
            return _subagent_reply(kw["messages"][0]["content"])
        synth_seen["prompt"] = json.loads(kw["messages"][0]["content"])
        return message("end_turn", text("REPORT [doc-3]"))

    report, subs = research(
        FakeClient(script), model="fake", question="q",
        subtopics={"c": "completeness task", "f": "freshness task", "bad": "FAIL task"},
        tools=TOOLS, handlers=make_handlers(), session_dir=str(tmp_path))

    assert report == "REPORT [doc-3]"
    # the synthesizer saw the findings *in its prompt*, with citations intact
    sources = {f["source"] for f in synth_seen["prompt"]["findings"]}
    assert sources == {"doc-3"} and len(synth_seen["prompt"]["findings"]) == 2
    # the failed subagent became a visible coverage gap, not a crash
    gaps = synth_seen["prompt"]["coverage_gaps"]
    assert [g["subagent"] for g in gaps] == ["bad"] and gaps[0]["status"] == "failed"
    assert {s.name: s.status for s in subs} == {"c": "ok", "f": "ok", "bad": "failed"}
