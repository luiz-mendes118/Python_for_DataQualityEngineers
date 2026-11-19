"""Live demo (needs ANTHROPIC_API_KEY):  python -m lab1_agent.demo"""
from common import MODEL, get_client

from .agent import Session, run_agent
from .coordinator import research
from .kb_tools import TOOLS, make_handlers


def main() -> None:
    client = get_client()
    handlers = make_handlers(flaky_first_n=1)  # first search fails transiently -> loop retries

    # Single agent with a resumable session. Kill it mid-run and re-run: it resumes.
    session = Session("demo-agent")
    res = run_agent(client, model=MODEL, system="Answer using the knowledge base.",
                    tools=TOOLS, handlers=handlers, session=session,
                    user_message="What does a freshness check do?" if not session.messages else None)
    print(res.status, res.tool_calls, "\n", res.text)

    # Coordinator + parallel subagents + explicit context injection.
    report, subs = research(
        client, model=MODEL, question="Summarize the three kinds of data-quality checks.",
        subtopics={"completeness": "Find what completeness checks do.",
                   "uniqueness": "Find what uniqueness checks do.",
                   "freshness": "Find what freshness checks do."},
        tools=TOOLS, handlers=handlers)
    print(report)
    print([(s.name, s.status) for s in subs])


if __name__ == "__main__":
    main()
