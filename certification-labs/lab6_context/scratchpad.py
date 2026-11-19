"""Lab 6a – scratchpad file for long sessions.

Long sessions lose early details when context is compacted or a new session starts. Keep the
durable state (goal, decisions, verified facts, open TODOs) in a small file the agent re-reads at
the start of each session/phase. Rules: append decisions as they are made; store *conclusions
with sources*, not raw tool output; keep it short enough to inject whole.
"""
from __future__ import annotations

from pathlib import Path

SECTIONS = ["Goal", "Decisions", "Facts", "Todo"]


class Scratchpad:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        if not self.path.exists():
            self.path.write_text("".join(f"## {s}\n\n" for s in SECTIONS))

    def _sections(self) -> dict[str, list[str]]:
        out, cur = {s: [] for s in SECTIONS}, None
        for line in self.path.read_text().splitlines():
            if line.startswith("## "):
                cur = line[3:].strip()
            elif cur in out and line.strip():
                out[cur].append(line.removeprefix("- ").strip())
        return out

    def _write(self, sec: dict[str, list[str]]) -> None:
        self.path.write_text("".join(f"## {s}\n" + "".join(f"- {i}\n" for i in sec[s]) + "\n" for s in SECTIONS))

    def add(self, section: str, item: str) -> None:
        sec = self._sections()
        if item not in sec[section]:          # idempotent: re-adding after a restart is harmless
            sec[section].append(item)
        self._write(sec)

    def complete_todo(self, item: str) -> None:
        sec = self._sections()
        sec["Todo"] = [t for t in sec["Todo"] if t != item]
        sec["Decisions"].append(f"DONE: {item}")
        self._write(sec)

    def render(self) -> str:
        """Inject this at the start of a new session / after compaction."""
        return "<scratchpad>\n" + self.path.read_text().strip() + "\n</scratchpad>"
