"""Lab 1b – coordinator + subagents, and passing context between them.

Rules this file demonstrates (all are exam favourites)
------------------------------------------------------
1. Subagents never talk to each other. The coordinator receives each result and
   *explicitly injects* it into the next agent's prompt - subagents do not see the
   coordinator's history, so anything not in their prompt does not exist for them.
2. Independent subagents run in parallel (here: a thread pool; with the Agent SDK it is
   several Task calls in one coordinator turn).
3. Each subagent gets a small, relevant tool set (4-5 max) instead of every tool.
4. Subagents return STRUCTURED results (claim + source) so citations survive synthesis.
5. Error boundary: a subagent resolves what it can locally (transient retries happen in
   `execute_tool`); what it cannot resolve comes back as a structured failure with
   partial results, so the coordinator can note a coverage gap instead of crashing.
"""
from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field

from .agent import AgentResult, Session, run_agent

SUBAGENT_SYSTEM = (
    "You are a research subagent. Use your tools to answer ONLY the assigned subtopic.\n"
    "When finished, reply with a single JSON object and nothing else:\n"
    '{"findings": [{"claim": "...", "source": "<doc id or url>"}], "gaps": ["..."]}\n'
    "Every claim must carry the source it came from. If you found nothing, return an empty "
    "findings list and explain in gaps - do not invent facts."
)

SYNTH_SYSTEM = (
    "You write the final report from the findings you are given. Use ONLY those findings. "
    "Cite the source id after every claim, e.g. [doc-3]. If a coverage gap is listed, say so "
    "explicitly in a 'Limitations' section."
)


@dataclass
class SubagentResult:
    name: str
    status: str  # ok | partial | failed
    findings: list[dict] = field(default_factory=list)
    gaps: list[str] = field(default_factory=list)
    error: str | None = None


def _parse_json(text: str) -> dict | None:
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


def run_subagent(client, *, name: str, task: str, tools: list[dict], handlers: dict,
                 model: str, session_dir: str = "sessions", sleep=None) -> SubagentResult:
    """Fresh, isolated context (its own Session) -> structured SubagentResult."""
    try:
        kwargs = {"sleep": sleep} if sleep else {}
        res: AgentResult = run_agent(
            client, model=model, system=SUBAGENT_SYSTEM, tools=tools, handlers=handlers,
            session=Session(f"sub-{name}", session_dir), user_message=task, **kwargs)
    except Exception as e:  # API outage etc. - report, don't crash the coordinator
        return SubagentResult(name, "failed", error=f"{type(e).__name__}: {e}")

    if res.status != "done":
        return SubagentResult(name, "failed", error=f"subagent ended with status={res.status}")
    data = _parse_json(res.text)
    if data is None:
        return SubagentResult(name, "partial", gaps=["subagent returned unparseable output"], error=res.text[:200])
    status = "ok" if data.get("findings") else "partial"
    return SubagentResult(name, status, data.get("findings", []), data.get("gaps", []))


def research(client, *, question: str, subtopics: dict[str, str], tools: list[dict],
             handlers: dict, model: str, session_dir: str = "sessions") -> tuple[str, list[SubagentResult]]:
    """Fan out one subagent per subtopic (parallel), then synthesize.

    `subtopics` maps a subagent name to its task text. Returns (report, subagent_results).
    """
    # 1. Parallel fan-out - the subtasks are independent.
    with ThreadPoolExecutor(max_workers=len(subtopics)) as pool:
        futures = {n: pool.submit(run_subagent, client, name=n, task=t, tools=tools,
                                  handlers=handlers, model=model, session_dir=session_dir)
                   for n, t in subtopics.items()}
        results = [f.result() for f in futures.values()]

    # 2. Explicit context injection: everything the synthesizer needs is IN its prompt.
    payload = {
        "question": question,
        "findings": [{"from": r.name, **f} for r in results for f in r.findings],
        "coverage_gaps": [{"subagent": r.name, "status": r.status, "gaps": r.gaps, "error": r.error}
                          for r in results if r.status != "ok" or r.gaps],
    }
    synth = client.messages.create(
        model=model, max_tokens=16000, system=SYNTH_SYSTEM,
        messages=[{"role": "user", "content": json.dumps(payload, indent=2)}])
    report = "".join(b.text for b in synth.content if b.type == "text")
    return report, results


def as_dicts(results: list[SubagentResult]) -> list[dict]:
    return [asdict(r) for r in results]
