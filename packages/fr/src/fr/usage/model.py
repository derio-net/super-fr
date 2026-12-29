"""The normalized shape every harness reader produces (spec §5.A).

Frozen, closed-world pydantic models, like the rest of fr. A `UsageRecord` is
per SESSION: its `messages` are the deduplicated assistant messages of that
session (main thread and, where the harness keeps them apart, its subagents),
and its `cost` is the harness's own figure for the whole session.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Literal

from pydantic import BaseModel, ConfigDict, model_validator

WEIGHTS: dict[str, float] = {
    "input": 1.0,
    "cache_write_5m": 1.25,
    "cache_write_1h": 2.0,
    "cache_read": 0.1,
    "output": 5.0,
}
"""Price RATIOS relative to base input — the only pricing fr knows (spec §5.A.2).

They split a harness's dollar figure across messages; they never produce a
dollar figure of their own, so no list price is ever invented."""


class Tokens(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    input: int = 0
    cache_write_5m: int = 0
    cache_write_1h: int = 0
    cache_read: int = 0
    output: int = 0

    def weighted(self, weights: Mapping[str, float] | None = None) -> float:
        """Price-weighted units: the share of a model's dollars this message earns."""
        ratios = WEIGHTS if weights is None else weights
        return float(sum(getattr(self, key) * ratio for key, ratio in ratios.items()))


class ToolCall(BaseModel):
    """One tool invocation: its name and the command or path it acted on."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    target: str = ""


class Message(BaseModel):
    """One assistant message, counted once however many records carried it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ts: str | None = None
    model: str
    tokens: Tokens
    tool_calls: tuple[ToolCall, ...] = ()
    agent: str = "main"
    """`main` for the session's own thread, else the subagent's type."""
    agent_id: str | None = None
    """The producing subagent's id (Claude Code: the `agent-<id>.jsonl` stream
    name; OpenCode and Hermes: the child session id); `None` on the session's
    own thread. The id a run cursor records as `Attempt.agent`."""


MissingPrice = Literal["no-price-record", "price-unusable", "price-incomplete", "model-unpriced"]
"""Why a session fr read tokens for has no dollars (super-fr#2288). Only the
Claude Code reader names one: its transcript holds no price record; its last
price record has no usable total; work follows that record; or the harness
flagged a model it could not price."""


class Cost(BaseModel):
    """The harness's dollar figure. `none` means no figure — rendered `—`, never 0."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    usd: float | None = None
    source: Literal["exact", "estimated", "none"] = "none"
    by_model: dict[str, float] = {}
    """Per-model harness dollars, when the harness splits them — what `rollup`
    divides by price-weighted tokens. Empty means only the total is known."""
    missing: MissingPrice | None = None
    """Why there are no dollars, when the reader can tell. Never set beside a figure."""

    @model_validator(mode="after")
    def _missing_only_without_dollars(self) -> Cost:
        if self.missing is not None and (self.usd is not None or self.source != "none"):
            raise ValueError("a missing-price reason goes only with a cost that has no figure")
        return self


class UsageRecord(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    session: str
    harness: str
    """The harness key (`fr.usage.readers.READERS`), or — on an `unavailable`
    record — whatever harness the cursor named, even one fr has no reader for."""
    role: Literal["main", "subagent"] = "main"
    messages: tuple[Message, ...] = ()
    cost: Cost = Cost()
    unavailable: str | None = None
    """Why this session could not be read. Set means: nothing here is a measurement."""
    briefs: dict[str, int] = {}
    """Dispatch-brief sizes in characters — the prompt this session handed each
    subagent it dispatched, measured, never kept — keyed by the dispatched
    agent's harness id (the id a run cursor's attempt records as `agent`), or
    by the dispatch's own call id when no agent id is attributable."""
    attribution: Literal["exact", "coarse"] = "exact"
    """`coarse` when the harness keeps too little per message to split usage
    by tool call faithfully (Hermes: one token count per message)."""


def unavailable(session: str, harness: str, reason: str) -> UsageRecord:
    """A record that says it could not be read — never a record of zeros."""
    return UsageRecord.model_validate(
        {"session": session, "harness": harness, "unavailable": reason}
    )
