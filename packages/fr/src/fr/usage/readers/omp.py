"""omp: `<sessions>/.../<timestamp>_<uuid>.jsonl` + `<stem>/<AgentId>.jsonl` (spec
2026-12-15-omp-harness R15).

Everything is read through `fr.run.omp_store`, the one parser of omp's session file.
Tokens are each model call's own `usage` (an assistant message, or a `model_usage` side
call such as auto-thinking); dollars are the harness's own `usage.cost.total`, summed
over the session and the subagents it spawned (walked down the `<stem>/` folders). A
cache write splits by TTL when omp's `cttl.ephemeral1h` says so, the rest booked at the
5-minute rate. The total is `exact` only when EVERY model call, of the main file and of
every subagent, carries a price and every dispatched child has a file that was read; any
call without one, or a subagent that cannot be accounted for, leaves the dollars unknown
(`source: none`, as Hermes does for an unpriced row) — a partial sum would read as the
session's cost. Tokens stay real either way.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from fr.run import omp_store
from fr.usage.model import Cost, Message, Tokens, ToolCall, UsageRecord, unavailable

HARNESS: Final = "omp"

_TARGET_KEYS = ("command", "path", "file_path")


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def tokens_of(usage: Mapping[str, Any]) -> Tokens:
    cttl = usage.get("cttl")
    one_hour = _count(cttl.get("ephemeral1h")) if isinstance(cttl, Mapping) else 0
    written = _count(usage.get("cacheWrite"))
    one_hour = min(one_hour, written)
    return Tokens(
        input=_count(usage.get("input")),
        cache_write_5m=written - one_hour,
        cache_write_1h=one_hour,
        cache_read=_count(usage.get("cacheRead")),
        output=_count(usage.get("output")),
    )


def _dollars(usage: Mapping[str, Any]) -> float | None:
    cost = usage.get("cost")
    total = cost.get("total") if isinstance(cost, Mapping) else None
    return float(total) if isinstance(total, int | float) and not isinstance(total, bool) else None


def _target(item: omp_store.ToolItem) -> str:
    command = omp_store.bash_command(item)
    if command is not None:
        return command
    return next((item.input[k] for k in _TARGET_KEYS if isinstance(item.input.get(k), str)), "")


_MAX_DEPTH: Final = 8


def _messages(
    file: omp_store.OmpFile, agent: str, agent_id: str | None, by_model: dict[str, float]
) -> tuple[list[Message], float, bool]:
    """The file's messages, their priced total, and whether EVERY call was priced."""
    out: list[Message] = []
    total, complete = 0.0, True
    for entry in omp_store.usage_entries(file):
        out.append(
            Message(
                ts=entry.at,
                model=entry.model,
                tokens=tokens_of(entry.usage),
                tool_calls=tuple(ToolCall(name=i.tool, target=_target(i)) for i in entry.tools),
                agent=agent,
                agent_id=agent_id,
            )
        )
        dollars = _dollars(entry.usage)
        if dollars is None:
            complete = False
        else:
            total += dollars
            by_model[entry.model] = by_model.get(entry.model, 0.0) + dollars
    return out, total, complete


def read(source: Path, session: str | None = None) -> UsageRecord:
    """The session whose file is `source`. Never raises."""
    path = Path(source)
    try:
        file = omp_store.load(path)
        name = session or (file.session_id if file else None) or path.stem
        if file is None:
            return unavailable(name, HARNESS, f"unreadable omp session file: {path.name}")
        by_model: dict[str, float] = {}
        messages, total, complete = _messages(file, "main", None, by_model)
        briefs: dict[str, int] = {}
        seen: set[Path] = set()
        pending = [(file, 0)]
        while pending:
            parent, depth = pending.pop(0)
            rejected: set[str] = set()
            for dispatch in parent.dispatches():
                if parent is file:
                    briefs[dispatch.child] = len(dispatch.prompt)
                if parent.child_file(dispatch.child) is None:
                    rejected.add(dispatch.child)
                    complete = False  # a child spawned whose file cannot be accounted for
            if depth >= _MAX_DEPTH and parent.subagent_files():
                complete = False
                continue
            for sub in parent.subagent_files():
                loaded = omp_store.load(sub)
                if loaded is None:
                    return unavailable(name, HARNESS, f"unreadable omp subagent file: {sub.name}")
                if sub.stem in rejected:
                    continue  # Finding a readable file does not establish its parent.
                seen.add(sub.resolve())
                more, sub_total, sub_complete = _messages(loaded, "subagent", sub.stem, by_model)
                messages += more
                total += sub_total
                complete = complete and sub_complete
                pending.append((loaded, depth + 1))
        folder = path.with_suffix("")
        if folder.is_dir() and any(p.resolve() not in seen for p in folder.rglob("*.jsonl")):
            complete = False  # a transcript below the session this walk did not reach
        cost = (
            Cost(usd=total, source="exact", by_model=by_model) if complete and messages else Cost()
        )
        return UsageRecord(
            session=name, harness=HARNESS, messages=tuple(messages), cost=cost, briefs=briefs
        )
    except Exception as exc:  # noqa: BLE001 — a reader reports, it never raises
        return unavailable(session or path.stem, HARNESS, f"{type(exc).__name__}: {exc}")
