"""`fr usage backfill` — usage files for runs archived before usage existed
(spec `2026-09-25-lean-cost-aware-process-design.md` §5.B.5).

Run by the operator. It READS every archived run cursor
(`docs/fr/implemented/runs/*.yaml`, any version) and whatever
transcripts are still on this host, and writes a NEW
`implemented/usage/<run>.yaml` with one `at: backfill` capture. It never
writes a run cursor — archived artifacts are frozen history.

An archived run that already has a usage file is left alone, with one
exception (gh#756): a session this host captured with tokens but no dollars,
because it was still open when the capture ran (Claude Code writes a
session's cost only when it exits), is re-read, and replaced when the reading
now carries dollars. `backfill` is appended to that capture's `at`. A reading
that is unavailable or still unpriced changes nothing, so re-running is a
no-op once every session is priced.

Per run: when any session the cursor names is readable here, the capture is
those sessions, read (exact dollars where the harness keeps them). When none
is, the cursor's own figures — a v5/v6 attempt's `estimate`/`measured`, a
step's `main_session`, or a v1-v4 `accounting` map — are carried instead, with
`usd_source: none`, beside the sessions that could not be read.
"""

from __future__ import annotations

import datetime as _dt
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from fr.artifacts.layout import layout_for
from fr.artifacts.paths import KIND_DIRS
from fr.usage import features
from fr.usage.file import (
    NO_SESSION_FOUND,
    Capture,
    Figure,
    SessionEntry,
    UsageFile,
    archived_usage_path,
    current_usage_schema_version,
    dump_usage,
    load_usage,
    parse_usage,
    session_entry,
    unit_index,
    units_by_agent,
    upsert_capture,
    usage_path,
)
from fr.usage.model import unavailable
from fr.usage.rollup import windows_from_cursor
from fr.usage.sources import read_session, sessions_of
from fr.utc_time import parse_as_utc

ARCHIVED_RUNS_REL = Path(KIND_DIRS["run-archived"])


@dataclass
class BackfillReport:
    written: list[Path] = field(default_factory=list)
    refreshed: list[Path] = field(default_factory=list)
    """Archived usage files whose unpriced sessions now carry dollars."""
    skipped: list[str] = field(default_factory=list)
    """Runs that already had a usage file, left as they were."""
    failed: list[tuple[str, str]] = field(default_factory=list)
    dirty: list[str] = field(default_factory=list)
    """Runs whose usage file `refresh_archived`'s `skip` named, left as they were."""


@dataclass(frozen=True)
class _Archived:
    """One archived run cursor: the feature that owns it (`""` under `repo`), its id, its text
    and where its archived usage file is, or would be written."""

    feature: str
    run: str
    text: str
    target: Path
    usage_kind: str = "usage-archived"
    """The kind its usage file is of: a merged feature's run stays where it was written
    (quiet moves nothing, R25), so its usage file is the live `usage` one."""


def _archived_runs(repo_root: Path) -> list[_Archived]:
    """Every archived run cursor. Outside `repo` (R5) that is, for every feature, a cursor of
    `run-archived` and every run of a feature `merged_features` reports merged (quiet never
    moves a merged feature's run into an archive folder, so a merge is what archived means
    there), read through the view, each with its target in the owning feature's root of the
    placement worktree."""
    if features.outside(repo_root):
        from fr.artifacts.paths import space_for
        from fr.placement.merged import merged_features

        merged = {f.feature for f in merged_features(space_for(repo_root), repo_root).features}
        out: list[_Archived] = []
        layout = layout_for(repo_root)
        for kind, usage_kind in (("run-archived", "usage-archived"), ("run", "usage")):
            for fid, texts in features.every(repo_root, kind).items():
                if kind == "run" and fid not in merged:
                    continue
                out += [
                    _Archived(
                        fid,
                        name.removesuffix(".yaml"),
                        text,
                        layout.path(usage_kind, name.removesuffix(".yaml"), feature=fid),
                        usage_kind,
                    )
                    for name, text in texts.items()
                    if name.endswith(".yaml")
                    and "/" not in name
                    and not any(
                        o.feature == fid and o.run == name.removesuffix(".yaml") for o in out
                    )
                ]
        return out
    runs = layout_for(repo_root).path("run-archived")
    return [
        _Archived("", p.stem, p.read_text(), archived_usage_path(repo_root, p.stem))
        for p in (sorted(runs.glob("*.yaml")) if runs.is_dir() else ())
    ]


def _held_usage(repo_root: Path, run: _Archived, kind: str) -> bool:
    """A usage file of *kind* for *run*: in its feature's tree on the ref, or in the working
    tree (written, not yet committed)."""
    if not features.outside(repo_root):
        return False
    from fr.settings import SettingsError

    name = f"{run.run}.yaml"
    if name in features.every(repo_root, kind).get(run.feature, {}):
        return True
    try:  # a feature that is a link out of the features directory holds nothing
        return layout_for(repo_root).path(kind, run.run, feature=run.feature).exists()
    except SettingsError:
        return False


def _cursor_figures(raw: dict[str, Any]) -> list[SessionEntry]:
    """The figures a cursor itself kept, as usage entries — `[]` when none."""
    from fr.artifacts.run_usage_split import split_usage
    from fr.run.legacy import v4_to_v5

    data = raw
    if not any(isinstance(r, dict) and "units" in r for r in (raw.get("steps") or {}).values()):
        data = v4_to_v5(raw)
    _body, entries = split_usage(data)
    return entries


def _entries(raw: dict[str, Any], env: Mapping[str, str]) -> list[SessionEntry]:
    windows = windows_from_cursor(raw)
    units = units_by_agent(raw)
    read: list[SessionEntry] = []
    for harness, session in dict.fromkeys(sessions_of(raw)):
        try:
            record = read_session(harness, session, env)
        except Exception as e:  # noqa: BLE001 — one bad reader is one unavailable session
            record = unavailable(session, harness, f"reader failed: {type(e).__name__}")
        read.append(session_entry(record, windows, rekey=units))
    if any(e.unavailable is None for e in read):
        return read
    entries = _cursor_figures(raw) + read
    if not entries:
        # a cursor naming no session and keeping no figure: say so, never `[]` (#636)
        entries = [session_entry(unavailable("", _harness(raw), NO_SESSION_FOUND))]
    return entries


def _harness(raw: dict[str, Any]) -> str:
    return next((h for h, _ in sessions_of(raw)), "unknown")


def _now() -> str:
    return _dt.datetime.now(_dt.UTC).replace(microsecond=0).isoformat()


def _v1_steps(entry: SessionEntry) -> SessionEntry:
    """`entry` with `steps` figures reduced to usd and turns: an archived file
    still stamped version 1 is re-priced, never re-shaped."""
    steps = {name: Figure(usd=f.usd, turns=f.turns) for name, f in entry.steps.items()}
    return entry.model_copy(update={"steps": steps})


def refreshed_file(
    usage: UsageFile, raw: dict[str, Any], env: Mapping[str, str]
) -> UsageFile | None:
    """`usage` with this host's unpriced sessions re-read, or `None` when no
    reading now carries dollars (gh#756). Only this host's capture: one host
    never rewrites another's entry. Never trades a reading for an absence."""
    from fr.usage.capture import this_host, unpriced_sessions

    mine = usage.host(this_host(usage.run, env))
    stale = set(unpriced_sessions(mine)) if mine is not None else set()
    if mine is None or not stale:
        return None
    harness_of = {session: harness for harness, session in sessions_of(raw)}
    windows, units, index = windows_from_cursor(raw), units_by_agent(raw), unit_index(raw)
    sessions: list[SessionEntry] = []
    for entry in mine.sessions:
        if entry.session in stale:
            harness = harness_of.get(entry.session, mine.harness)
            try:
                record = read_session(harness, entry.session, env)
            except Exception:  # noqa: BLE001 — an unreadable session stays as recorded
                record = None
            if record is not None and record.unavailable is None and record.cost.usd is not None:
                # the split is re-priced, never lost; an entry without one stays so
                keep = index if (entry.steps_by_role or entry.units) else None
                entry = session_entry(record, windows, keep, rekey=units)
                if keep is None:
                    entry = _v1_steps(entry)
        sessions.append(entry)
    if tuple(sessions) == mine.sessions:
        return None
    at = mine.at if "backfill" in mine.at else (*mine.at, "backfill")
    return upsert_capture(
        usage,
        mine.model_copy(update={"sessions": tuple(sessions), "at": at, "captured_at": _now()}),
    )


def _existing_usage(repo_root: Path, run: _Archived) -> UsageFile | None:
    """The run's archived usage file: the working tree's when it has one (its own, newer),
    else, outside `repo`, the one on the ref."""
    found = load_usage(run.target)
    if found is not None or not features.outside(repo_root):
        return found
    text = features.every(repo_root, run.usage_kind).get(run.feature, {}).get(f"{run.run}.yaml")
    return parse_usage(text) if text is not None else None


def _worth_reading(usage: UsageFile, env: Mapping[str, str], max_age_days: int | None) -> bool:
    """This host has an unpriced session in `usage`, captured within the bound."""
    from fr.usage.capture import this_host, unpriced_sessions

    mine = usage.host(this_host(usage.run, env))
    if mine is None or not unpriced_sessions(mine):
        return False
    if max_age_days is None:
        return True
    at = parse_as_utc(mine.captured_at)
    if at is None:
        return True
    return _dt.datetime.now(_dt.UTC) - at <= _dt.timedelta(days=max_age_days)


def refresh_archived(
    repo_root: Path,
    env: Mapping[str, str],
    *,
    skip: Callable[[Path], bool] | None = None,
    max_age_days: int | None = None,
    feature: str | None = None,
) -> BackfillReport:
    """Re-read the unpriced sessions of every EXISTING archived usage file whose
    run cursor is archived (gh#756). Only refreshes — never writes a new file.
    A file `skip` returns True for is reported in `dirty`, not rewritten; a
    per-run exception lands in `failed`. The cursor is parsed only once the usage
    file has an unpriced session of this host's; `max_age_days` leaves alone a
    file whose this-host capture is older than that (the harness has pruned the
    transcript by then), so a permanently unpriced session is not re-read forever.

    *feature* (a feature id, outside `repo`) limits it to that feature's runs: the
    close-out of one feature reprices its own runs and writes nothing of another's (R12).
    Every target is held below its owning feature's root before a byte is written."""
    from fr.artifacts.atomic import write_text_atomic

    report = BackfillReport()
    for archived in _archived_runs(repo_root):
        if feature is not None and archived.feature != feature:
            continue
        run_id, target = archived.run, archived.target
        if archived.feature and not _below_owner(repo_root, archived):
            report.failed.append((run_id, f"{target} is not below feature {archived.feature}"))
            continue
        if not target.exists() and not _held_usage(repo_root, archived, archived.usage_kind):
            continue
        try:
            usage = _existing_usage(repo_root, archived)
            fresh = None
            if usage is not None and _worth_reading(usage, env, max_age_days):
                raw = yaml.safe_load(archived.text)
                fresh = refreshed_file(usage, raw, env) if isinstance(raw, dict) else None
            if fresh is not None and skip is not None and skip(target):
                report.dirty.append(run_id)
                continue
            if fresh is not None:
                write_text_atomic(target, dump_usage(fresh))
        except Exception as e:  # noqa: BLE001 — one unreadable run is that run's failure
            report.failed.append((run_id, f"{type(e).__name__}: {e}"))
            continue
        if fresh is None:
            report.skipped.append(run_id)
        else:
            report.refreshed.append(target)
    return report


def _below_owner(repo_root: Path, run: _Archived) -> bool:
    """*run*'s usage target lies below the root of the feature that owns the run (R12): a
    run name or feature id read from the unreviewed placement branch never writes anywhere
    else."""
    home = layout_for(repo_root).home_of(run.target.resolve())
    return home is not None and home.feature == run.feature and not home.after_merge


def backfill(repo_root: Path, env: Mapping[str, str]) -> BackfillReport:
    from fr.artifacts.atomic import write_text_atomic
    from fr.usage.capture import this_host

    report = refresh_archived(repo_root, env)
    for archived in _archived_runs(repo_root):
        run_id, target = archived.run, archived.target
        if target.exists() or _held_usage(repo_root, archived, archived.usage_kind):
            continue
        live = (
            _held_usage(repo_root, archived, "usage")
            if features.outside(repo_root)
            else usage_path(repo_root, run_id).exists()
        )
        if live:
            report.skipped.append(run_id)
            continue
        try:
            raw = yaml.safe_load(archived.text)
            if not isinstance(raw, dict):
                raise ValueError("not a run cursor")
            capture = Capture(
                host=this_host(run_id, env),
                harness=_harness(raw),
                mode="host-worktree",
                captured_at=_now(),
                at=("backfill",),
                sessions=tuple(_entries(raw, env)),
            )
            text = dump_usage(
                UsageFile(
                    schema_version=current_usage_schema_version(), run=run_id, captures=(capture,)
                )
            )
        except Exception as e:  # noqa: BLE001 — one unreadable run is that run's failure
            report.failed.append((run_id, f"{type(e).__name__}: {e}"))
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(target, text)
        report.written.append(target)
    return report


__all__ = ["ARCHIVED_RUNS_REL", "BackfillReport", "backfill", "refresh_archived", "refreshed_file"]
