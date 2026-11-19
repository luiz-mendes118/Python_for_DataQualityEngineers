import json

from testing import FakeClient, message, tool_use

from . import fewshot, review

F = lambda **kw: {"file": "a.py", "evidence": "x = 1/0", "problem": "div by zero", "severity": "high",  # noqa: E731
                  "confidence": 0.9, **kw}


def test_fewshot_prompt_contains_boundary_examples_with_reasoning():
    assert fewshot.SYSTEM.count("<example>") == len(fewshot.EXAMPLES) >= 4
    assert {c for _, c, _ in fewshot.EXAMPLES} == {"billing", "bug", "feature_request", "account_access"}
    assert all(r for _, _, r in fewshot.EXAMPLES)


def test_triage_returns_structured_decision():
    client = FakeClient([message("tool_use", tool_use("triage", {"category": "billing", "reasoning": "r"}))])
    assert fewshot.triage(client, "charged twice")["category"] == "billing"
    assert client.calls[0]["tool_choice"] == {"type": "auto"}  # forced tool_choice is a 400 on Opus 5.5


def test_criteria_say_what_not_to_report():
    assert "Do NOT report" in review.CRITERIA and "style" in review.CRITERIA


def test_verification_pass_drops_low_confidence_unquoted_and_rejected_findings():
    sources = {"a.py": "x = 1/0\ny = 2\n"}
    findings = [
        F(),                                           # kept candidate 0
        F(confidence=0.2),                             # dropped: low confidence
        F(evidence="not in the file"),                 # dropped: evidence is not a real quote
        F(evidence="y = 2", problem="nit"),            # candidate 1, rejected by verifier
    ]
    client = FakeClient([message("tool_use", tool_use("verdicts", {"verdicts": [
        {"index": 0, "confirmed": True, "reason": "yes"}, {"index": 1, "confirmed": False, "reason": "fine"}]}))])
    kept = review.verify(client, findings, sources)
    assert [f["problem"] for f in kept] == ["div by zero"]
    prompt = client.calls[0]["messages"][0]["content"]
    assert "[0]" in prompt and "[1]" in prompt and "[2]" not in prompt


def test_multipass_runs_per_file_then_integration_then_verify():
    sources = {"a.py": "x = 1/0", "b.py": "def f(): pass"}
    seen = []

    def script(kw):
        tool = kw["tools"][0]["name"]
        seen.append(tool)
        if tool == "report_findings":
            if "b.py" in kw["messages"][0]["content"] and "<interface" not in kw["messages"][0]["content"]:
                return message("tool_use", tool_use(tool, {"findings": []}))
            if "<interface" in kw["messages"][0]["content"]:
                return message("tool_use", tool_use(tool, {"findings": []}))
            return message("tool_use", tool_use(tool, {"findings": [F()]}))
        return message("tool_use", tool_use("verdicts", {"verdicts": [{"index": 0, "confirmed": True, "reason": "ok"}]}))

    out = review.multipass_review(FakeClient(script), sources, {"a.py": "def a()", "b.py": "def f()"})
    assert [f["file"] for f in out] == ["a.py"]
    assert seen.count("report_findings") == 3 and seen[-1] == "verdicts"   # 2 file passes + 1 integration, then verify
