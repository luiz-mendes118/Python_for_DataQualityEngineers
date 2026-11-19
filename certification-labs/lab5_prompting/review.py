"""Lab 5b/5c – explicit review criteria + a multi-pass review architecture.

Why criteria: "find bugs / be thorough" produces false positives. Say exactly WHAT to report,
what NOT to report, and require evidence so findings can be mechanically checked.

Why multi-pass for big reviews: one giant prompt dilutes attention (shallow, inconsistent
comments) and can contradict itself across files. Instead:
  Pass 1  per-file local review     - focused, independent -> parallelisable
  Pass 2  cross-file integration    - sees only the *interfaces/summaries*, not every line
  Pass 3  verification              - a skeptical pass that must confirm each finding against
                                      the quoted evidence; unverified findings are dropped
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from common import MODEL, call_tool

CRITERIA = """Report ONLY:
1. Correctness bugs that produce wrong results or crashes on realistic input.
2. Security problems (injection, secrets in code, missing authz checks).
3. Data-loss / silent-failure behaviour (swallowed exceptions, dropped rows).

Do NOT report: style, naming, formatting, missing docstrings, personal preference, performance
micro-optimisations, or issues in lines this change did not touch.

Every finding needs: the exact quoted line as evidence, a one-sentence explanation of how it fails,
severity (high = wrong results/security; medium = fails on edge cases; low = minor), and a confidence
(0-1). If you are not confident the code is wrong, do not report it."""

FINDINGS_TOOL = {
    "name": "report_findings",
    "description": "Report review findings. Pass an empty list when there are none.",
    "strict": True,
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["findings"],
        "properties": {"findings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False,
            "required": ["file", "evidence", "problem", "severity", "confidence"],
            "properties": {
                "file": {"type": "string"}, "evidence": {"type": "string"}, "problem": {"type": "string"},
                "severity": {"type": "string", "enum": ["high", "medium", "low"]},
                "confidence": {"type": "number"}}}}},
    },
}

VERDICT_TOOL = {
    "name": "verdicts",
    "description": "For each candidate finding index, say whether the code really has that problem.",
    "strict": True,
    "input_schema": {
        "type": "object", "additionalProperties": False, "required": ["verdicts"],
        "properties": {"verdicts": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["index", "confirmed", "reason"],
            "properties": {"index": {"type": "integer"}, "confirmed": {"type": "boolean"},
                           "reason": {"type": "string"}}}}},
    },
}


def review_file(client, path: str, source: str) -> list[dict]:
    out = call_tool(client, tool=FINDINGS_TOOL, model=MODEL,
                    system="You are a meticulous code reviewer.\n" + CRITERIA,
                    user=f"<file path=\"{path}\">\n{source}\n</file>")
    return out["findings"]


def review_integration(client, interfaces: dict[str, str]) -> list[dict]:
    """Pass 2 sees only signatures/summaries (small!), looking for cross-file contract problems."""
    body = "\n".join(f"<interface file=\"{f}\">\n{s}\n</interface>" for f, s in interfaces.items())
    out = call_tool(client, tool=FINDINGS_TOOL, model=MODEL,
                    system="You review how files interact: mismatched signatures, types, error contracts, "
                           "ordering assumptions.\n" + CRITERIA, user=body)
    return out["findings"]


def verify(client, findings: list[dict], sources: dict[str, str], min_confidence: float = 0.5) -> list[dict]:
    """Pass 3: drop low-confidence findings, then have a skeptical pass re-check the rest."""
    cand = [f for f in findings if f["confidence"] >= min_confidence]
    cand = [f for f in cand if f["evidence"].strip() and f["evidence"].strip() in sources.get(f["file"], f["evidence"])]
    if not cand:
        return []
    listing = "\n".join(f"[{i}] {f['file']}: {f['problem']}  evidence: {f['evidence']}" for i, f in enumerate(cand))
    ctx = "\n".join(f"<file path=\"{p}\">\n{s}\n</file>" for p, s in sources.items() if any(f["file"] == p for f in cand))
    out = call_tool(client, tool=VERDICT_TOOL, model=MODEL,
                    system="You are a skeptical senior reviewer. Confirm a finding ONLY if the code shown "
                           "demonstrably has the problem. When in doubt, reject.",
                    user=f"{ctx}\n\nCandidate findings:\n{listing}")
    keep = {v["index"] for v in out["verdicts"] if v["confirmed"]}
    return [f for i, f in enumerate(cand) if i in keep]


def multipass_review(client, sources: dict[str, str], interfaces: dict[str, str]) -> list[dict]:
    with ThreadPoolExecutor(max_workers=min(8, len(sources))) as pool:      # pass 1, parallel
        per_file = [f for fs in pool.map(lambda kv: review_file(client, *kv), sources.items()) for f in fs]
    cross_file = review_integration(client, interfaces) if len(sources) > 1 else []   # pass 2
    return verify(client, per_file + cross_file, sources)                              # pass 3
