"""What a run cost — the rows behind `fr run cost` (spec
`2026-09-25-lean-cost-aware-process-design.md` §5.B.4).

Read from the run's usage file (`docs/fr/usage/<run>.yaml`, then
`implemented/usage/`), never from the cursor: run 7 moved the figures out of
it. Pure functions over `SessionEntry` values; the command is a thin printer.

**Which entries count.** No totals are stored, so readers sum on read — and
must not count one session twice:

- **Live captures supersede migrated ones — per session and per step, never
  wholesale** (p2-r22). A `migrated` capture holds the figures run 6 kept in
  the cursor (per-attempt subagent tokens, per-step main-session tokens). A
  migrated entry is ignored when a live capture READ its session, or when
  every step it names has live turns or dollars; one only partly covered keeps
  its uncovered steps and drops its token figures, which span the covered
  ones and cannot be apportioned. A live capture of an unrelated session (a
  closeout) therefore drops nothing. `fr run cost` says how many it ignored.
  The file itself is never rewritten: migrated briefs stay where they are.
- **Per session, a reading beats an absence**, and among readings the later
  capture wins: a host that could not read a session does not erase the host
  that could.

A figure nobody observed stays `None` and prints `—`, never `0`.
"""

from __future__ import annotations

import datetime as _dt
import re
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from fr.run.verdict import RunRefusal, Say
from fr.usage.file import (
    Capture,
    Figure,
    SessionEntry,
    UsageFile,
    load_usage,
    usage_paths,
)
from fr.usage.unpriced import (
    Gap,
    Recovery,
    coverage,
    is_unpriced,
    recovery,
    report_lines,
    total_text,
    transcript_here,
    unread_line,
)

if TYPE_CHECKING:
    from fr.run.model import Attempt, RunState

REPLAYED = ("migrated",)
"""Capture kinds that re-state figures rather than read transcripts."""


def replayed_capture(capture: Capture) -> bool:
    """A capture that only re-states figures (every event is a replay)."""
    return all(event in REPLAYED for event in capture.at)


@dataclass(frozen=True)
class StepRow:
    step: str
    usd: float | None
    turns: int | None
    main: Figure | None = None
    """The main thread's figure for the step (`steps_by_role.main`, R8)."""
    subagent: Figure | None = None
    """Its subagents' figure (`steps_by_role.subagent`)."""


@dataclass(frozen=True)
class PhaseRow:
    """One agentic phase (spec 2026-10-06-cost-evidence §E, R8)."""

    phase: int
    tier: str | None
    bound: str | None
    ran: str | None
    """What ran — shown only for an attempt that recorded `bound`: before run
    version 9 a subagent attempt's `model` held the binding (gh#637)."""
    mismatch: bool
    executor: Figure | None = None
    reviewer: Figure | None = None
    orchestrator: Figure | None = None


@dataclass(frozen=True)
class ModelRow:
    model: str
    input: int
    cache_write: int
    cache_read: int
    output: int
    usd: float | None
    sources: tuple[str, ...]


@dataclass
class Summary:
    steps: list[StepRow] = field(default_factory=list)
    models: list[ModelRow] = field(default_factory=list)
    read: int = 0
    unavailable: int = 0

    @property
    def total(self) -> float | None:
        priced = [m.usd for m in self.models if m.usd is not None]
        return sum(priced) if priced else None


def load_run_usage(repo_root: Path, run_id: str) -> UsageFile | None:
    """The run's usage file — active first, then archived. Raises on a bad one."""
    for path in usage_paths(repo_root, run_id):
        found = load_usage(path)
        if found is not None:
            return found
    return None


def _covers(figure: Figure) -> bool:
    return bool(figure.turns) or bool(figure.usd)


def carried_over(capture: Capture, entry: SessionEntry) -> bool:
    """`entry` holds an old run cursor's figures, not a reading of a session
    (super-fr#2288, R10), judged by what wrote its capture: the run 7 migration,
    or `fr usage backfill` with no transcript left. A backfill stores its own
    readings too, and those have `activity` figures. A later capture keeps what a
    backfill wrote, so the FIRST event says who began the entry's capture (a
    refresh appends `backfill`). Any other entry is a session, whatever it lacks."""
    if replayed_capture(capture):
        return True
    return capture.at[0] == "backfill" and entry.unavailable is None and not entry.activity


def live_readings(file: UsageFile) -> list[tuple[str, SessionEntry]]:
    """`(host label, entry)`, one per session the run's captures read or could
    not read, without the figures carried over from a cursor (`carried_over`)."""
    return _best(file, lambda capture, entry: not carried_over(capture, entry))


def _best(
    file: UsageFile, counts: Callable[[Capture, SessionEntry], bool]
) -> list[tuple[str, SessionEntry]]:
    """One entry per session among those that count, by the rules above: a
    reading beats an absence, and among readings the later capture wins."""
    best: dict[str, tuple[str, SessionEntry]] = {}
    for capture in file.captures:
        for entry in (e for e in capture.sessions if counts(capture, e)):
            held = best.get(entry.session)
            if held is None or entry.unavailable is None or held[1].unavailable is not None:
                best[entry.session] = (capture.host, entry)
    return list(best.values())


def price_gaps(
    readings: Iterable[tuple[str | None, SessionEntry]],
    here: str,
    named: Collection[str],
    env: Mapping[str, str],
) -> list[Gap]:
    """Each unpriced session with its stored reason and whether its price can
    still be found. A host of `None` is a reading just taken on this host
    (`--recompute`), where a later capture is always the answer (R5). `here` is
    this host's label; `named` holds the sessions `--recompute` would read."""
    gaps: list[Gap] = []
    for host, entry in readings:
        if not is_unpriced(entry):
            continue
        answer: Recovery = "later-capture"
        harness: str | None = None
        if host is not None:
            harness = transcript_here(entry.session, env)
            answer = recovery(
                same_host=host == here,
                transcript_here=harness is not None,
                run_names_it=entry.session in named,
            )
        gaps.append(Gap(entry.session, entry.unpriced, answer, harness))
    return gaps


def price_notice(
    file: UsageFile | None,
    recomputed: Sequence[SessionEntry],
    total: float | None,
    run_id: str,
    repo_root: Path,
    state: RunState | None,
    env: Mapping[str, str],
) -> tuple[str, list[str]]:
    """`fr run cost`'s total cell, marked partial when it covers only some
    sessions, and the lines it prints after its tables: each unread session's
    line as before (so `--recompute` reads as the committed file does), then
    each unpriced session with its reason and recovery, the count and the
    budget line. `fr.usage.unpriced` owns the words.

    The sessions are `file`'s live readings, or, with no file, `recomputed`:
    readings just taken on this host. `state` is the run's cursor, when it reads."""
    from fr.usage.capture import this_host

    named: set[str] = set()
    if file is not None and state is not None:
        named = {s for _, s in run_evidence(state, repo_root)}
    readings: list[tuple[str | None, SessionEntry]] = (
        [(None, e) for e in recomputed] if file is None else list(live_readings(file))
    )
    entries = [entry for _host, entry in readings]
    cov = coverage(entries)
    lines = [unread_line(e) for e in entries if e.unavailable is not None]
    # the label a capture here gets: hashed from the file's own run id, which an
    # older name of the run (`run_id`) need not equal
    here = this_host(file.run if file is not None else run_id, env)
    gaps = price_gaps(readings, here, named, env)
    return total_text(usd_text(total), cov), lines + report_lines(gaps, cov, run_id)


def effective_entries(file: UsageFile) -> tuple[list[SessionEntry], bool, int]:
    """`(entries, replayed, ignored)` — each session counted once, by the rules
    above. `replayed` is True when no live capture read anything, so only
    migrated figures are shown; `ignored` counts the migrated entries a live
    reading wholly superseded."""
    live = _best(file, lambda capture, _entry: not replayed_capture(capture))
    best = {entry.session: entry for _host, entry in live}
    readings = [e for e in best.values() if e.unavailable is None]
    covered = {name for e in readings for name, f in e.steps.items() if _covers(f)}
    read_sessions = {e.session for e in readings}
    ignored = 0
    kept: list[SessionEntry] = []
    for capture in (c for c in file.captures if replayed_capture(c)):
        for entry in capture.sessions:
            if entry.unavailable is not None:
                continue
            if entry.session in read_sessions:
                ignored += 1
                continue
            steps = {n: f for n, f in entry.steps.items() if n not in covered}
            if entry.steps and not steps:
                ignored += 1
                continue
            if steps != entry.steps:
                # its tokens span a covered step and cannot be apportioned per
                # step: keep the uncovered steps, drop the models, never count twice
                entry = entry.model_copy(update={"steps": steps, "models": {}})
            kept.append(entry)
    replayed = bool(kept) and not readings
    return [*best.values(), *kept], replayed, ignored


@dataclass
class _ModelAcc:
    input: int = 0
    cache_write: int = 0
    cache_read: int = 0
    output: int = 0
    usd: float | None = None
    sources: dict[str, None] = field(default_factory=dict)


def _plus_usd(a: float | None, b: float | None) -> float | None:
    if b is None:
        return a
    return b if a is None else a + b


def _plus_turns(a: int | None, b: int | None) -> int | None:
    if b is None:
        return a
    return b if a is None else a + b


def _plus_int(a: int | None, b: int | None) -> int | None:
    return _plus_turns(a, b)


def plus_figure(a: Figure | None, b: Figure | None) -> Figure | None:
    """`a + b`, field by field; a field neither observed stays `None`."""
    if b is None:
        return a
    if a is None:
        return b
    return Figure(
        usd=_plus_usd(a.usd, b.usd),
        turns=_plus_int(a.turns, b.turns),
        input=_plus_int(a.input, b.input),
        cache_write=_plus_int(a.cache_write, b.cache_write),
        cache_read=_plus_int(a.cache_read, b.cache_read),
        output=_plus_int(a.output, b.output),
    )


def summarize(entries: Iterable[SessionEntry], step_order: Sequence[str] = ()) -> Summary:
    from fr.usage.split import MAIN, SUBAGENT

    summary = Summary()
    steps: dict[str, StepRow] = {name: StepRow(name, None, None) for name in step_order}
    models: dict[str, _ModelAcc] = {}
    for entry in entries:
        if entry.unavailable is not None:
            summary.unavailable += 1
            continue
        summary.read += 1
        for name, figure in entry.steps.items():
            row = steps.get(name, StepRow(name, None, None))
            steps[name] = replace(
                row, usd=_plus_usd(row.usd, figure.usd), turns=_plus_turns(row.turns, figure.turns)
            )
        for name, figure in entry.steps_by_role.get(MAIN, {}).items():
            row = steps.get(name, StepRow(name, None, None))
            steps[name] = replace(row, main=plus_figure(row.main, figure))
        for name, figure in entry.steps_by_role.get(SUBAGENT, {}).items():
            row = steps.get(name, StepRow(name, None, None))
            steps[name] = replace(row, subagent=plus_figure(row.subagent, figure))
        for model, m in entry.models.items():
            acc = models.setdefault(model, _ModelAcc())
            acc.input += m.input
            acc.cache_write += m.cache_write
            acc.cache_read += m.cache_read
            acc.output += m.output
            acc.usd = _plus_usd(acc.usd, m.usd)
            acc.sources[m.usd_source] = None
    summary.steps = list(steps.values())
    summary.models = [
        ModelRow(
            model=model,
            input=acc.input,
            cache_write=acc.cache_write,
            cache_read=acc.cache_read,
            output=acc.output,
            usd=acc.usd,
            sources=tuple(acc.sources),
        )
        for model, acc in models.items()
    ]
    return summary


_PHASE_UNIT = re.compile(r"^phase/(\d+)/(implement-phase|review-phase)$")


def phase_rows(state: RunState, entries: Iterable[SessionEntry]) -> list[PhaseRow]:
    """One row per agentic phase, in phase order (spec §E).

    Tier, bound and ran come from the phase's latest non-synthesized
    `implement-phase` attempt; the mismatch mark compares ran and bound by
    `fr.models.model_family`, and an unobserved `ran` is never a mismatch.
    Figures sum `units` across `entries`; the phase's orchestrator is the sum
    over its implement and review units."""
    from fr.models import model_family

    phases: set[int] = set()
    latest: dict[int, Attempt] = {}
    for record in state.steps.values():
        for key, unit in (record.units or {}).items():
            match = _PHASE_UNIT.match(key)
            if match is None:
                continue
            n = int(match.group(1))
            phases.add(n)
            if match.group(2) == "implement-phase":
                real = [a for a in unit.attempts if not a.synthesized]
                if real:
                    latest[n] = real[-1]
    figures: dict[tuple[int, str], Figure | None] = {}
    for entry in entries:
        if entry.unavailable is not None:
            continue
        for key, roles in entry.units.items():
            match = _PHASE_UNIT.match(key)
            if match is None:
                continue
            n = int(match.group(1))
            phases.add(n)
            for role in ("executor", "reviewer", "orchestrator"):
                if role in roles:
                    figures[n, role] = plus_figure(figures.get((n, role)), roles[role])
    rows: list[PhaseRow] = []
    for n in sorted(phases):
        attempt = latest.get(n)
        tier = attempt.tier if attempt is not None else None
        bound = attempt.bound if attempt is not None else None
        ran = attempt.model if attempt is not None and bound is not None else None
        rows.append(
            PhaseRow(
                phase=n,
                tier=tier,
                bound=bound,
                ran=ran,
                mismatch=(
                    ran is not None
                    and bound is not None
                    and model_family(ran) != model_family(bound)
                ),
                executor=figures.get((n, "executor")),
                reviewer=figures.get((n, "reviewer")),
                orchestrator=figures.get((n, "orchestrator")),
            )
        )
    return rows


# --- shared formatting: `fr run cost` and the PR body's `## Cost` -------------

DASH = "—"


def usd_text(value: float | None) -> str:
    return DASH if value is None else f"${value:,.2f}"


def count_text(value: int | None) -> str:
    return DASH if value is None else f"{value:,}"


def _compact(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f}M"
    if n >= 10_000:
        return f"{n / 1_000:.0f}k"
    if n >= 1_000:
        return f"{n / 1_000:.1f}k"
    return str(n)


def compact_tokens(figure: Figure | None) -> str:
    """`cache-read / output`, compacted (`1.2M / 34k`); `—` when neither was
    observed."""
    if figure is None or (figure.cache_read is None and figure.output is None):
        return DASH
    read = DASH if figure.cache_read is None else _compact(figure.cache_read)
    out = DASH if figure.output is None else _compact(figure.output)
    return f"{read} / {out}"


def figure_cells(figure: Figure | None) -> tuple[str, str, str]:
    """`(turns, cache-read / output, dollars)` for one figure."""
    if figure is None:
        return DASH, DASH, DASH
    return count_text(figure.turns), compact_tokens(figure), usd_text(figure.usd)


def ran_text(row: PhaseRow) -> str:
    """The model that ran, `≠`-marked when its family differs from `bound`."""
    if row.ran is None:
        return DASH
    return f"{row.ran} ≠" if row.mismatch else row.ran


FIGURE_COLUMNS = ("turns", "cache-read / output", "cost")
STEP_ROLES = ("main", "subagent")
PHASE_ROLES = ("executor", "reviewer", "orchestrator")


def cost_cursor(repo_root: Path, run_id: str) -> RunState | None:
    """The run's cursor for `fr run cost`, live or archived, so a closed-out run
    keeps its per-phase table. `None` when none reads, or it says it is another
    run (`fr.run.cursors.find_run`, #2046): the step table is printed alone."""
    from fr.run.cursors import RunLookupError, find_run

    try:
        return find_run(repo_root, run_id)
    except RunLookupError:
        return None


def recompute_cursor(repo_root: Path, run_id: str) -> RunState | None:
    """The cursor `--recompute` reads, live or archived; `None` when there is
    none. One that cannot be read or says it is another run is refused: its
    sessions would be charged to this run."""
    from fr.run.cursors import RunLookupError, RunNotFoundError, find_run

    try:
        return find_run(repo_root, run_id)
    except RunNotFoundError:
        return None
    except RunLookupError as e:
        raise RunRefusal((Say(str(e), markup=False, soft_wrap=True),)) from e


def run_evidence(state: RunState, repo_root: Path) -> list[tuple[str, str]]:
    """The `(harness, session)` pairs `--recompute` reads: what the cursor
    records, and what was bound to the run's workspace while that was the run's
    own. A workspace is found by branch name alone, and a name is used again: so
    a run whose branch is no longer its own (`_branch_runs`) counts its cursor
    only, and any other no session first bound after its last step, after a later
    run of the branch started, or, when the branch had an earlier run, before
    this one started. What the cursor records always counts."""
    from fr.run.telemetry import parse_timestamp
    from fr.usage.capture import cursor_sessions, evidenced_sessions

    siblings = _branch_runs(state, repo_root)
    if siblings is None:
        return cursor_sessions(state)
    bounds: list[_dt.datetime] = []
    if state.cursor in state.steps and all(s.state == "done" for s in state.steps.values()):
        times = [t for s in state.steps.values() if (t := parse_timestamp(s.at))]
        if not times:
            return cursor_sessions(state)  # finished, and nothing says when
        bounds.append(max(times))
    started, since = parse_timestamp(state.started), None
    for other in siblings:
        at = parse_timestamp(other)
        if started is None or at is None or at == started:
            return cursor_sessions(state)  # which run came first cannot be told
        if at > started:
            bounds.append(at)
        else:
            since = started
    return evidenced_sessions(
        state, repo_root, bound_since=since, bound_by=min(bounds, default=None)
    )


def _branch_runs(state: RunState, repo_root: Path) -> list[object] | None:
    """When each other run of *state*'s branch started, or `None` when the
    branch is not the run's any more, or fr cannot tell: the run is archived, its
    feature is merged, or the branch is another feature's now."""
    from fr.artifacts.layout import layout_for
    from fr.placement.merged import merged_features
    from fr.run.model import run_path
    from fr.settings import SettingsError

    try:
        path = run_path(repo_root, state.run)
        if not path.exists():
            return None
        layout = layout_for(repo_root, read_only=True)
        home = layout.home_of(path)
        feature = home.feature if home is not None else ""
        if not layout.archives:
            view = merged_features(layout, repo_root)
            if home is None or view.ref is None or view.get(feature) is not None:
                return None
            if layout.feature_of_branch(state.branch) not in (None, feature):
                return None
        others = {
            other
            for kind in ("run", "run-archived")[: 2 if layout.archives else 1]
            for other in layout.held(kind, feature=feature).values()
            if other != path and other.is_file()
        }
        # the two keys every cursor version has: an old one need not parse as a run
        texts = [text for other in sorted(others) if state.branch in (text := other.read_text())]
        docs = [yaml.safe_load(text) for text in texts]
    except OSError, ValueError, SettingsError, yaml.YAMLError:
        return None  # ValueError: bytes that are no text, a date that is none
    return [
        doc.get("started")
        for doc in docs
        if isinstance(doc, dict) and doc.get("branch") == state.branch
    ]


def recompute_entries(
    repo_root: Path, state: RunState, env: Mapping[str, str]
) -> list[SessionEntry]:
    """Every session the run has evidence for, re-read from THIS host's
    transcripts — what a capture here would record, without writing it. Never
    the session of whoever runs it (spec 2026-10-02-opencode-observe-2 §C,
    #848); with none, the `NO_SESSION_FOUND` placeholder a capture writes."""
    from fr.usage.file import NO_SESSION_FOUND, session_entry, unit_index
    from fr.usage.model import unavailable
    from fr.usage.rollup import windows_from_cursor
    from fr.usage.sources import read_session

    windows = windows_from_cursor(
        {"started": state.started, "steps": {k: {"at": v.at} for k, v in state.steps.items()}}
    )
    index = unit_index(state.model_dump(mode="json"))
    out: list[SessionEntry] = []
    for harness, session in run_evidence(state, repo_root):
        try:
            record = read_session(harness, session, env)
        except Exception as e:  # noqa: BLE001 — one bad reader is one unavailable session
            record = unavailable(session, harness, f"reader failed: {type(e).__name__}")
        out.append(session_entry(record, windows, index))
    if not out:
        out.append(session_entry(unavailable("", "unknown", NO_SESSION_FOUND), windows, index))
    return out


__all__ = [
    "DASH",
    "FIGURE_COLUMNS",
    "PHASE_ROLES",
    "STEP_ROLES",
    "PhaseRow",
    "compact_tokens",
    "count_text",
    "figure_cells",
    "phase_rows",
    "plus_figure",
    "ran_text",
    "usd_text",
    "ModelRow",
    "StepRow",
    "Summary",
    "carried_over",
    "cost_cursor",
    "effective_entries",
    "live_readings",
    "load_run_usage",
    "price_gaps",
    "price_notice",
    "recompute_cursor",
    "recompute_entries",
    "run_evidence",
    "summarize",
]
