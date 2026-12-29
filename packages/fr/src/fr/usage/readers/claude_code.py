"""Claude Code: `<project>/<session>.jsonl` + `<session>/subagents/*.jsonl`.

Built on `fr.run.telemetry`'s transcript primitives rather than beside them:
`_read_records` (tolerant JSONL, explicit UTF-8), `message_groups` (the #597
dedupe — first record per `message.id` wins its usage, and the message's later
records still contribute their tool_use blocks) and `_is_real_model` (a
`<synthetic>` filler served nothing).

Dollars are the harness's own: the LAST `cost-state` record of the main
transcript (`totalCostUSD`, `modelUsage[*].costUSD`), which covers the whole
session, subagents included. Claude Code writes one when a session exits and
another after each resume. A price record carries no time, so "last" and
"after" are file order.

A session without such a price has `source: none` and names why
(`Cost.missing`, super-fr#2288): no `cost-state` at all (`no-price-record`);
a last one whose total is not a number (`price-unusable`); a new main-thread
message by a real model after it (`price-incomplete`: the record covers only
part of the session, and the next exit may price it); or the harness flagged a
model it could not price (`hasUnknownModelCost`, `model-unpriced`). A message id
first seen before the record is a copy, and a `<synthetic>` filler served
nothing: neither is work. Work only a subagent did after the record, with no
main-thread message after it, is not seen. Tokens are kept in full either way.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from fr.run import telemetry
from fr.usage.model import Cost, Message, Tokens, ToolCall, UsageRecord, unavailable

HARNESS: Final = "claude-code"

_TARGET_KEYS = ("command", "file_path", "path", "notebook_path")
"""The one input field a tool call acted on, in the order tools name it."""

_CONTEXT_SUFFIX = re.compile(r"\[[^\]]*\]$")


def normalize_model(model: str) -> str:
    """`claude-opus-5[1m]` -> `claude-opus-5`: cost-state keys carry the context
    window, message records do not, and the two must join."""
    return _CONTEXT_SUFFIX.sub("", model)


def _count(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def tokens_of(usage: Mapping[str, Any]) -> Tokens:
    """A Claude usage block as fr's five figures.

    The cache write splits by TTL when `cache_creation` says so; an older block
    without the split books the whole write at the 1-hour rate — the audit's
    convention, and the conservative reading (Claude Code's default TTL)."""
    split = usage.get("cache_creation")
    split = split if isinstance(split, Mapping) else {}
    one_h, five_m = split.get("ephemeral_1h_input_tokens"), split.get("ephemeral_5m_input_tokens")
    if one_h is None and five_m is None:
        one_h, five_m = usage.get("cache_creation_input_tokens"), 0
    return Tokens(
        input=_count(usage.get("input_tokens")),
        cache_write_5m=_count(five_m),
        cache_write_1h=_count(one_h),
        cache_read=_count(usage.get("cache_read_input_tokens")),
        output=_count(usage.get("output_tokens")),
    )


def _tool_calls(records: list[dict[str, Any]]) -> tuple[ToolCall, ...]:
    calls: list[ToolCall] = []
    for record in records:
        content = record["message"].get("content")
        for block in content if isinstance(content, list) else ():
            if not isinstance(block, Mapping) or block.get("type") != "tool_use":
                continue
            raw = block.get("input")
            inp: Mapping[str, Any] = raw if isinstance(raw, Mapping) else {}
            target = next((inp[k] for k in _TARGET_KEYS if isinstance(inp.get(k), str)), "")
            calls.append(ToolCall(name=str(block.get("name") or ""), target=target))
    return tuple(calls)


def _messages(
    records: list[dict[str, Any]], agent: str, agent_id: str | None = None
) -> list[Message]:
    out: list[Message] = []
    for first, usage, blocks in telemetry.message_groups(records):
        model = first["message"].get("model")
        if not telemetry._is_real_model(model):
            continue
        ts = first.get("timestamp")
        out.append(
            Message(
                ts=ts if isinstance(ts, str) else None,
                model=normalize_model(model),
                tokens=tokens_of(usage),
                tool_calls=_tool_calls(blocks),
                agent=agent,
                agent_id=agent_id,
            )
        )
    return out


def _work_after(records: list[dict[str, Any]], index: int) -> bool:
    """Does a new message by a real model start after `records[index]`?

    The same grouping and model test the token count uses: a group's first
    record is where its message id was first seen."""
    position = {id(record): i for i, record in enumerate(records)}
    return any(
        position[id(first)] > index and telemetry._is_real_model(first["message"].get("model"))
        for first, _usage, _blocks in telemetry.message_groups(records)
    )


def _cost(records: list[dict[str, Any]]) -> Cost:
    last = next(
        (i for i in range(len(records) - 1, -1, -1) if records[i].get("type") == "cost-state"),
        None,
    )
    if last is None:
        return Cost(missing="no-price-record")
    state = records[last]
    total = state.get("totalCostUSD")
    if not isinstance(total, int | float) or isinstance(total, bool):
        return Cost(missing="price-unusable")
    if _work_after(records, last):
        return Cost(missing="price-incomplete")
    if state.get("hasUnknownModelCost") is True:
        return Cost(missing="model-unpriced")
    by_model: dict[str, float] = {}
    usage = state.get("modelUsage")
    for model, figures in usage.items() if isinstance(usage, Mapping) else ():
        value = figures.get("costUSD") if isinstance(figures, Mapping) else None
        if isinstance(value, int | float) and not isinstance(value, bool):
            key = normalize_model(str(model))
            by_model[key] = by_model.get(key, 0.0) + float(value)
    return Cost(usd=float(total), source="exact", by_model=by_model)


def _agent_type(stream: Path) -> str:
    meta = stream.with_name(stream.name[: -len(".jsonl")] + ".meta.json")
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return "subagent"
    kind = data.get("agentType") if isinstance(data, dict) else None
    return kind if isinstance(kind, str) and kind else "subagent"


def _dispatch_prompts(records: list[dict[str, Any]]) -> dict[str, int]:
    """`{tool_use id: prompt chars}` for every dispatch in the main thread — any
    tool_use whose input carries a string `prompt` (`Agent`, formerly `Task`)."""
    sizes: dict[str, int] = {}
    for record in records:
        message = record.get("message")
        content = message.get("content") if isinstance(message, Mapping) else None
        for block in content if isinstance(content, list) else ():
            if not isinstance(block, Mapping) or block.get("type") != "tool_use":
                continue
            raw = block.get("input")
            prompt = raw.get("prompt") if isinstance(raw, Mapping) else None
            if isinstance(block.get("id"), str) and isinstance(prompt, str):
                sizes[block["id"]] = len(prompt)
    return sizes


def _stream_id(stream: Path) -> str | None:
    """`<id>` of a subagent stream `agent-<id>.jsonl`, else `None`."""
    if not stream.name.startswith("agent-"):
        return None
    return stream.name[len("agent-") : -len(".jsonl")]


def _tool_use_id(stream: Path) -> str | None:
    meta = stream.with_name(stream.name[: -len(".jsonl")] + ".meta.json")
    try:
        data = json.loads(meta.read_text(encoding="utf-8"))
    except OSError, ValueError:
        return None
    tool_use = data.get("toolUseId") if isinstance(data, dict) else None
    return tool_use if isinstance(tool_use, str) else None


def read(source: Path, session: str | None = None) -> UsageRecord:
    """The session whose main transcript is `source` (`session` is its file
    name; the argument exists for the shared protocol). Never raises."""
    path = Path(source)
    session = path.name.removesuffix(".jsonl")
    try:
        records = telemetry._read_records(path)
        if records is None:
            return unavailable(session, HARNESS, f"unreadable transcript: {path.name}")
        messages = _messages(records, "main")
        prompts = _dispatch_prompts(records)
        by_agent: dict[str, str] = {}
        subagents = telemetry.session_dir(path) / "subagents"
        for stream in sorted(subagents.glob("*.jsonl")) if subagents.is_dir() else ():
            sub_records = telemetry._read_records(stream)
            if sub_records is None:
                return unavailable(
                    session, HARNESS, f"unreadable subagent transcript: {stream.name}"
                )
            stream_id = _stream_id(stream)
            messages.extend(_messages(sub_records, _agent_type(stream), stream_id))
            tool_use = _tool_use_id(stream)
            if tool_use is not None and stream_id is not None:
                by_agent[tool_use] = stream_id
        briefs = {by_agent.get(call, call): size for call, size in prompts.items()}
        return UsageRecord(
            session=session,
            harness=HARNESS,
            messages=tuple(messages),
            cost=_cost(records),
            briefs=briefs,
        )
    except Exception as exc:  # noqa: BLE001 — a reader reports, it never raises
        return unavailable(session, HARNESS, f"{type(exc).__name__}: {exc}")
