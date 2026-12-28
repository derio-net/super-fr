"""What fr says about a session it has tokens but no dollars for (super-fr#2288).

One module owns every sentence, so `fr run cost`, the pull request's cost
section, `fr usage report` and the note `fr archive` prints cannot disagree
(spec R4 to R7). It prints nothing and imports no command.

Three things are said:

- **Why** (`reason_text`, `reason_label`): the reader's stored word
  (`fr.usage.model.MissingPrice`), or "no reason recorded" when the entry has
  none (an older fr, or a harness other than Claude Code).
- **Whether the price can still be found** (`recovery`, `recovery_text`): worked
  out when printing, from the host label of the capture and whether the
  transcript is on this host. Never stored, because it changes.
- **What the total covers** (`Coverage`, `coverage_text`, `BUDGET`): how many
  sessions have no price, and that a dollar budget cannot be checked against a
  record that leaves some out.

An unknown amount is never zero, and no price is ever computed from list rates.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

from fr.usage.file import SessionEntry

NO_REASON = "no reason recorded"

_LABELS: dict[str, str] = {
    "no-price-record": "no price record",
    "price-unusable": "price record unusable",
    "price-incomplete": "work after last price",
    "model-unpriced": "model the harness could not price",
}
"""Short words per reason, for a table cell or a count."""

_REASONS: dict[str, str] = {
    "no-price-record": (
        "The transcript holds no price record. fr cannot tell a session that was still "
        "open from one the harness never priced."
    ),
    "price-unusable": "The last price record in the transcript holds no usable total.",
    "price-incomplete": (
        "More work followed the last price record, so it covers only part of the "
        "session. The harness writes a new one when the session exits."
    ),
    "model-unpriced": "The harness could not price a model this session used.",
}

Recovery = Literal["later-capture", "recompute-here", "report-here", "original-host"]


def is_unpriced(entry: SessionEntry) -> bool:
    """Read from a harness's own record, with tokens and no dollars.

    fr classifies every message it reads, so such an entry has `activity`
    figures. One without them was carried over from an old run cursor (by the
    run 7 migration, or by `fr usage backfill` when no transcript was left): an
    attempt's figures, not a session anybody can still price (R10)."""
    if entry.unavailable is not None or not entry.models or not entry.activity:
        return False
    return all(m.usd is None for m in entry.models.values())


def is_priced(entry: SessionEntry) -> bool:
    return entry.unavailable is None and any(m.usd is not None for m in entry.models.values())


def reason_label(reason: str | None) -> str:
    return _LABELS.get(reason or "", NO_REASON)


def reason_text(reason: str | None) -> str:
    return _REASONS.get(reason or "", "No reason was recorded for the missing price.")


def recovery(*, same_host: bool, transcript_here: bool, run_names_it: bool) -> Recovery:
    """Whether the price can still be found. With no transcript here the host
    label does not matter: two containers may share a name, and one may change
    it, so "not on this host" rests on the transcript alone.

    `run_names_it`: would `--recompute` read this session? It reads only what
    the run's cursor or workspace names, never the session of a past caller."""
    if not transcript_here:
        return "original-host"
    if same_host:
        return "later-capture"
    return "recompute-here" if run_names_it else "report-here"


def recovery_text(gap: Gap, run_id: str) -> str:
    answer = gap.recovery
    if answer == "later-capture":
        return (
            "The transcript is on this host. A later capture here can add the price "
            "once the harness has written a complete one."
        )
    if answer == "recompute-here":
        return (
            "The transcript is on this host, but another host recorded the session. "
            f"`fr run cost {run_id} --recompute` here shows whatever price the harness "
            "has written by now."
        )
    if answer == "report-here":
        return (
            "The transcript is on this host, but another host recorded the session. "
            f"`fr usage report --session {gap.session} --harness {gap.harness}` here shows "
            "whatever price the harness has written by now."
        )
    return (
        "The transcript is not on this host. Only the host that ran the session can "
        "price it, and only while it keeps the transcript."
    )


def transcript_here(session: str, env: Mapping[str, str]) -> str | None:
    """The harness whose record of `session` is on this host, by its exact id.

    Never "the current session": an empty id (the no-session placeholder) is
    not looked up, because the Claude Code lookup falls back to the calling
    session. A database harness counts only when its reader finds the session
    in the database, not merely when the database exists."""
    if not session:
        return None
    from fr.usage.readers import READERS
    from fr.usage.sources import source_of

    for harness, reader in READERS.items():
        source = source_of(harness, session, env)
        if source is None or not source.is_file():
            continue
        if harness not in ("opencode", "hermes"):
            return harness
        if reader.read(source, session).unavailable is None:
            return harness
    return None


@dataclass(frozen=True)
class Gap:
    """One unpriced session: its id, stored reason and recovery answer, and the
    harness whose record of it is on this host, if any."""

    session: str
    reason: str | None
    recovery: Recovery
    harness: str | None = None


@dataclass(frozen=True)
class Coverage:
    priced: int = 0
    unpriced: int = 0
    unread: int = 0

    @property
    def missing(self) -> int:
        return self.unpriced + self.unread

    @property
    def complete(self) -> bool:
        return self.missing == 0


def coverage(entries: Iterable[SessionEntry]) -> Coverage:
    priced = unpriced = unread = 0
    for entry in entries:
        if entry.unavailable is not None:
            unread += 1
        elif is_priced(entry):
            priced += 1
        elif is_unpriced(entry):
            unpriced += 1
    return Coverage(priced=priced, unpriced=unpriced, unread=unread)


def _sessions(n: int) -> str:
    return f"{n} session" if n == 1 else f"{n} sessions"


BUDGET = "A dollar budget cannot be checked against this record."


def total_text(text: str, cov: Coverage) -> str:
    """The total's cell, marked partial when it covers only some sessions."""
    return text if cov.complete or text == "—" else f"{text} (partial)"


def coverage_text(cov: Coverage) -> str:
    """How many sessions have no price, and what that does to the total."""
    parts = []
    if cov.unpriced:
        parts.append(f"{cov.unpriced} read with tokens but no dollars")
    if cov.unread:
        parts.append(f"{cov.unread} could not be read")
    whole = cov.priced + cov.missing
    head = f"No price for {cov.missing} of {_sessions(whole)}: {', '.join(parts)}."
    if cov.priced:
        return f"{head} The total covers only the priced {_sessions(cov.priced)}."
    return head


def unread_line(entry: SessionEntry) -> str:
    """An unread session's own line: what the file stores, so `--recompute`
    reads as the committed file does (`unavailable: no session found`)."""
    who = f"{entry.session}: " if entry.session else ""
    return f"  {who}unavailable: {entry.unavailable}"


def report_lines(gaps: Iterable[Gap], cov: Coverage, run_id: str) -> list[str]:
    """`fr run cost`'s lines after its tables: each unpriced session with its
    reason and recovery, then the count and the budget line. Empty when every
    session is priced."""
    if cov.complete:
        return []
    lines: list[str] = []
    for gap in gaps:
        lines.append(f"  {gap.session}: no price. {reason_text(gap.reason)}")
        lines.append(f"    {recovery_text(gap, run_id)}")
    lines += [coverage_text(cov), BUDGET]
    return lines


def pr_note(entries: Iterable[SessionEntry]) -> str:
    """The pull request's note under the cost table: counts per reason, never a
    session id. Empty when every session is priced."""
    readings = list(entries)
    cov = coverage(readings)
    if cov.complete:
        return ""
    counts = Counter(reason_label(e.unpriced) for e in readings if is_unpriced(e))
    if cov.unread:
        counts["could not be read"] = cov.unread
    rows = "\n".join(f"- {label}: {n}" for label, n in counts.items())
    return (
        f"\n\n_{coverage_text(cov)} {BUDGET}_\n\n{rows}\n\n"
        "_Only the host that ran a session can add its price later, and only while it "
        "keeps the transcript._"
    )


def archive_note(run_id: str, entries: Iterable[SessionEntry]) -> str:
    """What `fr archive` says about the sessions its closeout capture could not price."""
    gaps = [e for e in entries if is_unpriced(e)]
    if not gaps:
        return ""
    named = "; ".join(f"{e.session} ({reason_label(e.unpriced)})" for e in gaps)
    return (
        f"fr archive: run {run_id} has no price for {_sessions(len(gaps))}: {named}. "
        "Once the harness has written a complete price, the next `fr archive` here will "
        f"price {'it' if len(gaps) == 1 else 'them'} (or run `fr usage backfill`)."
    )


__all__ = [
    "BUDGET",
    "NO_REASON",
    "Coverage",
    "Gap",
    "Recovery",
    "archive_note",
    "coverage",
    "coverage_text",
    "is_priced",
    "is_unpriced",
    "pr_note",
    "reason_label",
    "reason_text",
    "recovery",
    "recovery_text",
    "report_lines",
    "total_text",
    "transcript_here",
    "unread_line",
]
