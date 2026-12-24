"""The next ticket of every live run of a repo, where it can start, and why not (spec
2026-12-batch-ready-tickets R1-R6, R9). It reads; it writes nothing.

`refresh` fetches, `host` reads what this host has, `published` what is published and which
runs are live, `judge` decides one run. Engine code: no `typer`, no `rich`, no `fr.commands`
(`tests/unit/test_run_writes_layering.py`).
"""

from __future__ import annotations

import time
from pathlib import Path

from fr.artifacts import paths
from fr.config.protection import settled
from fr.config.space import CONFIG_BRANCH
from fr.placement.live import MergedPrs
from fr.placement.merged import default_ref
from fr.placement.quiet import QUIET_BRANCH
from fr.run.ready import host, published
from fr.run.ready.judge import judge
from fr.run.ready.model import ORIGIN, READ_ERRORS, Listing, Reader, Row, Unreadable
from fr.run.ready.refresh import Refreshed, main_checkout
from fr.run.ticket_source import leaving_no_copy
from fr.settings import SettingsError

BRANCH_SECONDS = 60
"""How long the runs of one branch may take to judge, near a hundred times what one needs:
whoever can push a branch decides how much there is to parse on it."""


def listing(root: Path, forge: MergedPrs | None = None, got: Refreshed | None = None) -> Listing:
    """Every live run of the repository *root* is a checkout of. *forge* says which branches
    merged (None: the repo's own, `published.forge_of`); *got* is what the refresh before this
    read found. A placement branch or a default history that cannot be read raises
    (`SettingsError`); one run's problem is that run's `Unreadable`. No copy made for the read
    outlives it, nor does any answer about the configuration's protection or its tip."""
    got = got or Refreshed()
    with settled(got.tips), leaving_no_copy():
        return _listing(root, forge, got)


def _listing(root: Path, forge: MergedPrs | None, got: Refreshed) -> Listing:
    main = main_checkout(root)
    _refuse_unheld(main, got)
    placement = paths.outside_repo(main) or paths.REPO
    reader = Reader(Path(root), main, placement, got, forge or published.forge_of(main))
    for branch, why in got.blocked.items():
        if (placement, branch) == (paths.QUIET, QUIET_BRANCH):
            raise SettingsError(f"origin/{branch} {why}")
        reader.refuse(f"branch {branch}", why)
    for branch, why in got.unfetched.items():
        reader.lose(branch, why, transient=True)
    host.workspaces(reader)
    if placement == paths.QUIET:
        published.quiet(reader)
    else:
        published.repo(reader)
    published.stealth(reader)
    rows: list[Row] = []
    spent: dict[str, float] = {}
    try:  # by branch: the runs of one share a copy of it (`Reader.copied`)
        for run in sorted(reader.runs.values(), key=lambda r: (r.branch or "", r.id)):
            branch = run.branch or ""
            if branch in got.blocked:
                reader.refuse(run.id, f"its branch {branch} {got.blocked[branch]}")
                continue
            if spent.get(branch, 0) > BRANCH_SECONDS:
                why = f"the other runs of {branch} took more than {BRANCH_SECONDS} seconds"
                reader.refuse(run.id, f"it is not judged: {why}", transient=True)
                continue
            began = time.monotonic()
            try:
                judged = judge(reader, run)
            except READ_ERRORS as exc:
                judged = reader.refusal(run.id, exc)
            except Exception as exc:  # whoever can push writes the files a decision reads
                judged = reader.refusal(run.id, f"cannot be decided: {type(exc).__name__}: {exc}")
            spent[branch] = spent.get(branch, 0) + time.monotonic() - began
            if isinstance(judged, Unreadable):
                reader.unreadable.append(judged)
            else:
                rows.append(judged)
    finally:
        reader.close()
    rows = _one_of_each(reader, sorted(rows, key=lambda row: row.run))
    delivered = tuple(r for r in rows if r.unit.get("action") == "complete")
    waiting = tuple(r for r in rows if r not in delivered)
    return Listing(waiting, delivered, tuple(reader.unreadable))


def _refuse_unheld(main: Path, got: Refreshed) -> None:
    """The placement and what merged are read from `fr-config` and the default branch: one that
    does not hold what the origin reported says nothing of either."""
    if not got.blocked:
        return
    default = (default_ref(main)[0] or "").removeprefix(ORIGIN)
    for branch in (CONFIG_BRANCH, default):
        if branch in got.blocked:
            raise SettingsError(f"origin/{branch} {got.blocked[branch]}")


def _one_of_each(reader: Reader, rows: list[Row]) -> list[Row]:
    """*rows* without the live runs that share one id: a run's id names its work item, so each
    of them is named instead and none is offered."""
    held: dict[str, list[Row]] = {}
    for row in rows:
        held.setdefault(row.run, []).append(row)
    for run, same in held.items():
        for row in same if len(same) > 1 else ():
            others = ", ".join(_where(r) for r in same if r is not row)
            reader.refuse(run, f"the run of {_where(row)} shares its id with that of {others}")
    return [same[0] for same in held.values() if len(same) == 1]


def _where(row: Row) -> str:
    return f"{row.unit.get('branch')} ({row.placement})"
