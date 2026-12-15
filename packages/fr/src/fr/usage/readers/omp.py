"""omp: `<sessions>/.../<timestamp>_<uuid>.jsonl` + `<stem>/<AgentId>.jsonl` (spec
2026-12-15-omp-harness R15).

Everything is read through `fr.run.omp_store`, the one parser of omp's session file.
Tokens are each model call's own `usage` (an assistant message, or a `model_usage` side
call such as auto-thinking); dollars are the harness's own `usage.cost.total`, summed
over the session and the subagents it spawned. A cache write splits by TTL when omp's
`cttl.ephemeral1h` says so, the rest booked at the 5-minute rate. A session with no
`cost` anywhere has `source: none`: its tokens are real, its dollars unknown.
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


def _messages(
    file: omp_store.OmpFile, agent: str, agent_id: str | None, by_model: dict[str, float]
) -> tuple[list[Message], float, bool]:
    out: list[Message] = []
    total, priced = 0.0, False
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
        if dollars is not None:
            priced = True
            total += dollars
            by_model[entry.model] = by_model.get(entry.model, 0.0) + dollars
    return out, total, priced


def read(source: Path, session: str | None = None) -> UsageRecord:
    """The session whose file is `source`. Never raises."""
    path = Path(source)
    try:
        file = omp_store.load(path)
        name = session or (file.session_id if file else None) or path.stem
        if file is None:
            return unavailable(name, HARNESS, f"unreadable omp session file: {path.name}")
        by_model: dict[str, float] = {}
        messages, total, priced = _messages(file, "main", None, by_model)
        briefs: dict[str, int] = {}
        for dispatch in file.dispatches():
            briefs[dispatch.child] = len(dispatch.prompt)
        for sub in file.subagent_files():
            loaded = omp_store.load(sub)
            if loaded is None:
                return unavailable(name, HARNESS, f"unreadable omp subagent file: {sub.name}")
            more, sub_total, sub_priced = _messages(loaded, "subagent", sub.stem, by_model)
            messages += more
            total += sub_total
            priced = priced or sub_priced
        cost = Cost(usd=total, source="exact", by_model=by_model) if priced else Cost()
        return UsageRecord(
            session=name, harness=HARNESS, messages=tuple(messages), cost=cost, briefs=briefs
        )
    except Exception as exc:  # noqa: BLE001 — a reader reports, it never raises
        return unavailable(session or path.stem, HARNESS, f"{type(exc).__name__}: {exc}")
