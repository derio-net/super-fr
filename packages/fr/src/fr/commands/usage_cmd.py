"""`fr usage collect|report|backfill` — what a session or run cost, and on what
(spec §5.A.5; `backfill` §5.B.5).

`collect` normalizes harness sessions (`fr.usage.readers`) into JSON under
`$HOME/.cache/fr/usage/` (`FR_USAGE_CACHE` overrides): `<harness>/<session>.json`,
plus `runs/<run>.json` naming a run's sessions. `report` renders a rollup as a
table or one self-contained HTML page.

Read-only with respect to registered artifacts: a run cursor is READ (for its
sessions and step windows), never written — which is why `usage` is in
`fr.artifacts.trigger.READ_ONLY_COMMANDS`. The one repo write is `backfill`'s,
and it only touches files under `implemented/usage/`, the archive no locator
reaches: it creates missing ones, and prices sessions an archived one captured
while they were still open (gh#756) — the same shape, one more `backfill`
capture event.

Exit codes: 0 success (an unreadable session is recorded as `unavailable` and
reported, not failed); 2 usage error (no session or run named, an unknown run,
an unknown harness).
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any

import typer
import yaml

from fr.run.model import run_paths
from fr.usage.model import UsageRecord
from fr.usage.readers import READERS
from fr.usage.render import render_html, render_table
from fr.usage.rollup import Window, rollup, windows_from_cursor
from fr.usage.sources import read_session, sessions_of

CACHE_ENV = "FR_USAGE_CACHE"

usage_app = typer.Typer(
    help="What harness sessions and runs cost, split by activity and step (read-only).",
    no_args_is_help=True,
)


@usage_app.callback()
def _usage_group() -> None:
    """What harness sessions and runs cost (read-only)."""


def _require_host(repo: Path | None) -> None:
    """Runs on the harness host (spec 2026-09-25 §5.B.6): refused from inside
    a devcontainer-mode workspace, whose transcripts are on the host. Checked
    against the repo the SUBCOMMAND operates on — its `--repo`, else the
    resolved repo root — not the group's cwd (p2-r30)."""
    from fr.commands.common import resolve_repo_root
    from fr.isolation.where import HostSideError, require_harness_host

    try:
        require_harness_host(repo.resolve() if repo else resolve_repo_root(), "usage")
    except HostSideError as e:
        typer.echo(str(e), err=True)
        raise typer.Exit(2) from e


def cache_root(env: Mapping[str, str]) -> Path:
    override = env.get(CACHE_ENV)
    return Path(override) if override else Path.home() / ".cache" / "fr" / "usage"


def _fail(message: str) -> typer.Exit:
    typer.echo(f"fr usage: {message}", err=True)
    return typer.Exit(2)


def _cursor(repo: Path, run: str) -> dict[str, Any]:
    for path in run_paths(repo, run):
        if path.is_file():
            data = yaml.safe_load(path.read_text())
            if isinstance(data, dict):
                return data
    raise _fail(f"no run cursor for {run!r} under {repo}")


def _run_sessions(repo: Path, run: str) -> list[tuple[str, str]]:
    return list(dict.fromkeys(sessions_of(_cursor(repo, run))))


def _check_harness(harness: str) -> None:
    if harness not in READERS:
        raise _fail(f"unknown harness {harness!r} (one of: {', '.join(sorted(READERS))})")


def _repo(repo: Path | None) -> Path:
    return (repo or Path.cwd()).resolve()


RunOpt = Annotated[list[str] | None, typer.Option("--run", help="A run id (repeatable).")]
SessionOpt = Annotated[
    list[str] | None, typer.Option("--session", help="A harness session id (repeatable).")
]
HarnessOpt = Annotated[
    str,
    typer.Option(
        "--harness", help="Harness of the --session ids: claude-code|opencode|hermes|omp."
    ),
]
RepoOpt = Annotated[
    Path | None, typer.Option("--repo", help="Repo holding the run cursors (default: cwd).")
]


@usage_app.command("collect")
def collect(
    run: RunOpt = None,
    session: SessionOpt = None,
    harness: HarnessOpt = "claude-code",
    repo: RepoOpt = None,
) -> None:
    """Normalize sessions into the usage cache (`$HOME/.cache/fr/usage/`)."""
    _require_host(repo)
    _check_harness(harness)
    if not run and not session:
        raise _fail("name at least one --run or --session")
    env = os.environ
    root = cache_root(env)
    wanted: list[tuple[str, str]] = [(harness, s) for s in session or ()]
    for run_id in run or ():
        pairs = _run_sessions(_repo(repo), run_id)
        index = root / "runs" / f"{run_id}.json"
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_text(json.dumps({"run": run_id, "sessions": pairs}, indent=1) + "\n")
        wanted += pairs
    missing = 0
    for harness_key, session_id in dict.fromkeys(wanted):
        record = read_session(harness_key, session_id, env)
        missing += record.unavailable is not None
        out = root / harness_key / f"{session_id}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(record.model_dump_json(indent=1) + "\n")
    count = len(dict.fromkeys(wanted))
    typer.echo(f"fr usage: collected {count} session(s), {missing} unavailable -> {root}")


def _load(harness: str, session: str, env: Mapping[str, str]) -> UsageRecord:
    """The cached copy when it has dollars. Otherwise a live reading, priced or
    not: a cache written by an older fr has no reason, and one taken before a
    resume has an old one (super-fr#2288, R7). The cache is kept only when the
    session can no longer be read."""
    path = cache_root(env) / harness / f"{session}.json"
    cached: UsageRecord | None = None
    if path.is_file():
        try:
            cached = UsageRecord.model_validate_json(path.read_text())
        except ValueError:
            cached = None
    if cached is not None and cached.unavailable is None and cached.cost.usd is not None:
        return cached
    live = read_session(harness, session, env)
    return cached if cached is not None and live.unavailable is not None else live


@usage_app.command("report")
def report(
    run: RunOpt = None,
    session: SessionOpt = None,
    harness: HarnessOpt = "claude-code",
    repo: RepoOpt = None,
    fmt: Annotated[str, typer.Option("--format", help="table | html")] = "table",
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Write here instead of stdout.")
    ] = None,
) -> None:
    """Render collected usage (reading live any session not collected yet, or without a price)."""
    _require_host(repo)
    _check_harness(harness)
    if fmt not in ("table", "html"):
        raise _fail(f"unknown --format {fmt!r} (table | html)")
    if not run and not session:
        raise _fail("name at least one --run or --session")
    env = os.environ
    pairs: list[tuple[str, str]] = [(harness, s) for s in session or ()]
    windows: list[Window] = []
    runs = list(run or ())
    for run_id in runs:
        cursor = _cursor(_repo(repo), run_id) if _has_cursor(_repo(repo), run_id) else None
        index = cache_root(env) / "runs" / f"{run_id}.json"
        if not index.is_file() and cursor is None:
            raise _fail(f"run {run_id!r}: no cursor under {_repo(repo)} and never collected")
        # the union: the cached index keeps sessions of a cursor that has since
        # gone, the live cursor adds sessions attached after the last collect
        if index.is_file():
            pairs += [(str(h), str(s)) for h, s in json.loads(index.read_text())["sessions"]]
        if cursor is not None:
            pairs += list(dict.fromkeys(sessions_of(cursor)))
        for window in windows_from_cursor(cursor) if cursor is not None else ():
            step = window.step if len(runs) == 1 else f"{run_id}:{window.step}"
            windows.append(Window(step=step, start=window.start, end=window.end))
    records = [_load(h, s, env) for h, s in dict.fromkeys(pairs)]
    result = rollup(records, windows=windows)
    text = render_table(result) if fmt == "table" else render_html(result)
    if output is None:
        typer.echo(text, nl=False)
        return
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text)
    typer.echo(f"fr usage: wrote {fmt} report for {len(records)} session(s) -> {output}")


def _has_cursor(repo: Path, run: str) -> bool:
    return any(p.is_file() for p in run_paths(repo, run))


@usage_app.command("backfill")
def backfill_cmd(repo: RepoOpt = None) -> None:
    """Write a usage file for every archived run that has none:
    `implemented/usage/<run>.yaml` under repo, the merged feature's
    `after-merge/usage/<run>.yaml` under quiet and stealth.

    It also prices an archived file's sessions that were still open when it was
    captured (spec §5.B.5, gh#756). It reads archived cursors and this host's
    transcripts, and never writes a run cursor. Re-running is a no-op."""
    from fr.artifacts.layout import layout_for
    from fr.usage.backfill import backfill

    _require_host(repo)
    root = _repo(repo)
    report = backfill(root, os.environ)
    for run_id, error in report.failed:
        typer.echo(f"fr usage: {run_id}: not backfilled — {error}", err=True)
    typer.echo(
        f"fr usage: {len(report.written)} backfilled, {len(report.refreshed)} refreshed, "
        f"{len(report.skipped)} already had usage, {len(report.failed)} failed"
    )
    layout = layout_for(root, read_only=True)
    for path in (*report.written, *report.refreshed):
        typer.echo(f"  {layout.name_of(path)}")


@usage_app.command("compare")
def compare_cmd(
    before: Annotated[
        str,
        typer.Option(
            "--before", help="ISO date or timestamp (runs started before it) or a run id."
        ),
    ],
    after: Annotated[
        str,
        typer.Option(
            "--after", help="ISO date or timestamp (runs started at or after it) or a run id."
        ),
    ],
    repo: RepoOpt = None,
    steps: Annotated[
        bool,
        typer.Option(
            "--steps",
            help="Also print, per set, the main session's turns, tokens, cost and $/turn per step.",
        ),
    ] = False,
) -> None:
    """Compare two sets of runs: phases, turns, main/subagent tokens, cost,
    review findings per phase and re-opened findings (read-only, deterministic).
    Runs are read from live and archived usage files, cursors and plan journals."""
    from fr.usage.compare import (
        load_run_inputs,
        mark_shared,
        render_compare,
        render_steps,
        run_row,
        select_runs,
        step_table,
    )

    _require_host(repo)
    root = _repo(repo)
    try:
        inputs = [
            [load_run_inputs(root, r) for r in select_runs(root, sel, before=is_before)]
            for sel, is_before in ((before, True), (after, False))
        ]
    except ValueError as e:
        raise _fail(str(e)) from e
    rows = [mark_shared([run_row(i) for i in group]) for group in inputs]
    typer.echo(render_compare(*rows), nl=False)
    if steps:
        for label, group in zip(("before", "after"), inputs, strict=True):
            typer.echo("\n" + render_steps(label, step_table(group)), nl=False)
