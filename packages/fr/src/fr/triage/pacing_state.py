"""`pacing.json`: what the drive remembers between passes about the quota (spec
2026-10-12-quota-pacing R15).

It lives in the local state dir beside `facts.json` and is deliberately NOT in
`state_ref.REF_FILES`: a fresh or re-homed cloud session starts without it, and
so makes a full pass. A file fr cannot read is an empty state and a warning,
never a crash: pacing is an optimisation, and the pass it guards must still run.
"""

from __future__ import annotations

import json
from dataclasses import MISSING, asdict, dataclass, field, fields
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fr.artifacts.atomic import write_text_atomic
from fr.triage.batch_drive import Summary
from fr.utc_time import parse_as_utc

PACING_FILE = "pacing.json"

_TIMES = ("full_at", "essential_at", "wait_until", "next_pass_at", "planned_at")

# A quiet pass builds the drive's `Summary` from the recorded one (R9), so a record is
# usable only when it has exactly that shape (p2-r7).
_SUMMARY_FIELDS = frozenset(f.name for f in fields(Summary))
_SUMMARY_REQUIRED = frozenset(
    f.name for f in fields(Summary) if f.default is MISSING and f.default_factory is MISSING
)


@dataclass(frozen=True)
class PacingState:
    # {repo: {probe path: ETag}} — the ETags of the last successful collect (R11).
    etags: dict[str, dict[str, str]] = field(default_factory=dict)
    full_at: datetime | None = None
    # The last pass below the quota floor that read every live repo because a full one was due:
    # it stands for that one while the quota stays low.
    essential_at: datetime | None = None
    wait_until: datetime | None = None
    backoff: int = 0  # R4: consecutive secondary-limit responses
    next_pass_at: datetime | None = None  # R7: the essential-only stretch
    judgements_digest: str | None = None  # R9: of the last planned pass's judgements.yaml
    budget: dict[str, Any] | None = None  # the last budget read (R14's footer)
    # The last planned pass's summary counts: a quiet pass (R9) changes nothing, so it
    # reports, and ends or keeps the drive on, exactly what that pass did.
    summary: dict[str, int] | None = None
    # The last planned pass held its dispatches below the floor (R7): the first pass back
    # above it is never quiet, or the held dispatches would wait for the next full pass.
    held_for_quota: bool = False
    # When the last planned pass planned: a close-out deadline passed since then wakes a
    # quiet pass (R7 of spec 2026-11-27-queue-followups). None: unknown, which reads.
    planned_at: datetime | None = None
    # The repos whose release-only train the last planned pass left unfinished (#2181): read
    # by the next pass whatever its kind, since nothing on the forge need change meanwhile.
    releasing: tuple[str, ...] = ()
    # {repo: (its queue mark, the passes in a row at that mark that left its queue work to try
    # again)} (batch-driver-fixes R14a): read by the next pass whatever its kind while the count
    # is below `pacing.QUEUE_TRIES`. Kept here, not in the driver: the cloud's is a new process
    # on every pass.
    retrying: dict[str, tuple[str | None, int]] = field(default_factory=dict)
    # {repo: `probe.queue_marks`' digest} as of the last planned pass that read the repo: a
    # repo whose queue has another one now is read by the next pass (batch-driver-fixes R12).
    queue_marks: dict[str, str] = field(default_factory=dict)
    # {hold: (its repo, the planned passes since it was first seen)} of the last planned pass
    # (2026-12-batch-prerequisite-ancestry p2-r19): a hold is `batch\0kind\0finding`, and its
    # repo is read by the next pass while the count is below `pacing.QUEUE_TRIES`; one that
    # cleared is gone. Counted apart from *retrying*: neither uses up the other.
    holds: dict[str, tuple[str, int]] = field(default_factory=dict)


def _stamp(value: datetime | None) -> str | None:
    return None if value is None else value.astimezone(UTC).isoformat()


def _parsed(value: object) -> datetime | None:
    if not isinstance(value, str):
        return None
    when = parse_as_utc(value)
    if when is None:
        raise ValueError(f"not a time: {value!r}")
    return when


def _parsed_or_none(value: object) -> datetime | None:
    """A time whose bad value is unknown, never a reset of the whole state (R7)."""
    try:
        return _parsed(value)
    except ValueError, TypeError:
        return None


def _is_try(value: object) -> bool:
    return (
        isinstance(value, list)
        and len(value) == 2
        and (value[0] is None or isinstance(value[0], str))
        and type(value[1]) is int
    )


def _from_json(data: object) -> PacingState:
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    etags = data.get("etags", {})
    if not isinstance(etags, dict) or not all(
        isinstance(v, dict) and all(isinstance(e, str) for e in v.values()) for v in etags.values()
    ):
        raise ValueError("etags: expected {repo: {path: etag}}")
    backoff = data.get("backoff", 0)
    if not isinstance(backoff, int) or isinstance(backoff, bool):
        raise ValueError("backoff: expected an integer")
    if backoff < 0:
        raise ValueError("backoff: expected a non-negative integer")
    releasing = data.get("releasing", [])
    if not isinstance(releasing, list) or not all(isinstance(r, str) for r in releasing):
        raise ValueError("releasing: expected a list of repos")
    retrying = data.get("retrying")  # an unusable one is none: the full pass reads them
    retrying = retrying if isinstance(retrying, dict) else {}
    marks = data.get("queue_marks")  # an unusable one is no mark: its repo is read once
    marks = marks if isinstance(marks, dict) else {}
    holds = data.get("holds")  # an unusable one is none: the next hold counts afresh
    holds = holds if isinstance(holds, dict) else {}
    digest = data.get("judgements_digest")
    budget = data.get("budget")
    summary = data.get("summary")
    if summary is not None and not (
        isinstance(summary, dict)
        and all(isinstance(v, int) and not isinstance(v, bool) for v in summary.values())
        and _SUMMARY_REQUIRED <= summary.keys() <= _SUMMARY_FIELDS
    ):
        summary = None  # an unusable record is no record: the next pass plans (p2-r7)
    return PacingState(
        etags={r: dict(v) for r, v in etags.items()},
        full_at=_parsed(data.get("full_at")),
        essential_at=_parsed_or_none(data.get("essential_at")),
        wait_until=_parsed(data.get("wait_until")),
        backoff=backoff,
        next_pass_at=_parsed(data.get("next_pass_at")),
        judgements_digest=digest if isinstance(digest, str) else None,
        budget=budget if isinstance(budget, dict) else None,
        summary=dict(summary) if summary is not None else None,
        held_for_quota=data.get("held_for_quota") is True,
        planned_at=_parsed_or_none(data.get("planned_at")),
        releasing=tuple(releasing),
        retrying={r: (t[0], t[1]) for r, t in retrying.items() if _is_try(t)},
        queue_marks={r: m for r, m in marks.items() if isinstance(m, str)},
        holds={h: (t[0], t[1]) for h, t in holds.items() if _is_try(t) and t[0] is not None},
    )


def load(state_dir: Path) -> tuple[PacingState, str | None]:
    """The state in *state_dir* and a warning when the file was there but unusable."""
    path = state_dir / PACING_FILE
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return PacingState(), None
    except (OSError, ValueError) as exc:  # ValueError: not UTF-8
        return PacingState(), f"{path}: unreadable, starting from an empty pacing state ({exc})"
    try:
        return _from_json(json.loads(text)), None
    except (ValueError, TypeError) as exc:
        return PacingState(), f"{path}: not usable, starting from an empty pacing state ({exc})"


def save(state_dir: Path, state: PacingState) -> None:
    data = asdict(state)
    for key in _TIMES:
        data[key] = _stamp(getattr(state, key))
    state_dir.mkdir(parents=True, exist_ok=True)
    write_text_atomic(state_dir / PACING_FILE, json.dumps(data, indent=2, sort_keys=True) + "\n")
