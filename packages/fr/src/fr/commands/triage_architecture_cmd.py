"""`fr triage architecture render` (spec 2026-10-02-wave-driver, R11;
2026-12-batch-origins-freshness R11-R15).

The same scope options as every `fr triage` verb. It reads the scope's state directory
(`facts.json`, `judgements.yaml`, `subsystems.yaml`, the definition record `definitions/`,
`architecture/manifest.yaml` and the fragments it names) and the git checkout it measures.
It writes the Architecture page beside them and, when `subsystems.yaml` changed since the
record's last entry (or the record is empty), one new entry in `definitions/`: the
definitions alone the first time, and with each later change the files and lines of the
measured commit under the previous and the new definitions. It never changes or removes an
entry. A change it cannot measure is not recorded, and the page says so. `triage` stays in
`READ_ONLY_COMMANDS`. Exit codes: 0 success (a manifest entry with no file is reported, and
shown on the page, but is not a failure); 2 usage, a missing `facts.json` (the message names
the collect command), an unreadable state file, a subsystems.yaml with two subsystems of one
name or one named Other, or a malformed fragment (nothing is written).
"""

from __future__ import annotations

import webbrowser
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated

import typer
from rich.markup import escape

import fr.commands.triage_cmd as triage_cmd
from fr.artifacts.atomic import write_text_atomic
from fr.commands.triage_cmd import (
    DirOpt,
    OrgOpt,
    PageWritten,
    RepoOpt,
    WorkspaceOpt,
    console,
    err_console,
    say_warning,
    triage_app,
)
from fr.triage.architecture import (
    GENERATED,
    MOVED,
    SUBSYSTEMS_FILE,
    Measurement,
    load_subsystems,
    measure,
    render_architecture,
)
from fr.triage.components import fragment_dir, page, pages_present, refresh_navs
from fr.triage.definitions import (
    Definitions,
    Record,
    canonical,
    load_record,
    measure_effect,
    write_entry,
)
from fr.triage.errors import TriageError
from fr.triage.fragments import appended_notes, moved_notes, resolve_manifest
from fr.triage.gitseam import Checkout, GitError
from fr.triage.model import Scope
from fr.triage.render import plural

architecture_app = typer.Typer(
    name="architecture",
    help="The architecture page: measured sections plus authored fragments.",
    no_args_is_help=True,
)
triage_app.add_typer(architecture_app)


def _fail(message: str) -> typer.Exit:
    err_console.print(f"[red]error:[/red] {escape(message)}", soft_wrap=True)
    return typer.Exit(code=2)


def write_architecture(
    scope: Scope,
    target: Path,
    *,
    now: datetime,
    warn: Callable[[str], None] = say_warning,
    checkout: Checkout | Path | None = None,
    now_ref: str = "HEAD",
    measurement: Measurement | None = None,
    measure_code: bool = True,
) -> PageWritten:
    """Render the Architecture page into the state directory *target* with *now* as the
    render time (spec 2026-11-18-triage-pages-ux §C), and record a definition change.

    Line counts are measured through *checkout* (a `Checkout`, or a path to a clone; None is
    the current directory's) at *now_ref*, unless *measurement*, an earlier one, counted the
    now commit under the current definitions: then no git call is made and its time is kept.
    One taken under other definitions is never shown (R15), and one that failed is taken
    again. With *measure_code* False nothing is measured and no clone, nor the current
    directory, is read: the page shows dashes. The measurement used is on the result. A clone
    that cannot be read is a warning and an unmeasured page. Raises `TriageError` for a
    broken subsystems file or manifest."""
    _, facts, judgements = triage_cmd._load_state(scope, target, None, read_only=True)
    subsystems_file = target / SUBSYSTEMS_FILE
    defined = subsystems_file.is_file()
    subsystems = load_subsystems(subsystems_file)
    folder, _ = fragment_dir(target, "architecture")
    resolved = resolve_manifest(folder, GENERATED, MOVED)
    current = canonical(subsystems.subsystems)

    used: Measurement | None = None
    kept = measurement is not None and measurement.total and measurement.definitions == current
    if measure_code and kept:
        used = measurement
    elif measure_code and defined:
        try:
            clone = (
                Checkout.at(checkout)
                if checkout is None or isinstance(checkout, Path)
                else checkout
            )
            used = measure(clone, subsystems, now_ref=now_ref, at=now)
        except GitError as exc:
            warn(f"not measured: {exc}")

    record = load_record(target)
    unwritten: str | None = None
    if defined:
        try:
            record = _recorded(target, record, current, used, now)
        except OSError as exc:  # the page is a view: it renders without the entry
            unwritten = f"the subsystem definitions are not recorded: {exc}"
    notes = [f"manifest entry {name} has no file in {folder.name}/" for name in resolved.missing]
    notes += moved_notes(resolved) + appended_notes(resolved)
    notes += [f"not measured: {why}" for why in (used.failed if used else ())]
    notes += [
        f"{name} cannot be read ({why}); no definition change is recorded"
        for name, why in record.unreadable
    ]
    notes += [unwritten] if unwritten else []
    for note in notes:
        warn(note)
    out = target / page("architecture").file
    write_text_atomic(
        out,
        render_architecture(
            facts,
            judgements,
            subsystems=subsystems,
            measurement=used,
            record=record,
            defined=defined,
            resolved=resolved,
            notes=notes,
            present=pages_present(target, "architecture"),
            rendered_at=now,
        ),
    )
    refresh_navs(target, "architecture", warn=triage_cmd.warn_nav)
    return PageWritten(
        out,
        f"{out} ({plural(len(subsystems.subsystems), 'subsystem')}, "
        f"{plural(len(resolved.fragments), 'fragment')})",
        measured=used,
    )


def _recorded(
    target: Path,
    record: Record,
    current: Definitions,
    used: Measurement | None,
    now: datetime,
) -> Record:
    """*record* after this render's one write, if it owes one (R11, R12): the first entry holds
    the definitions alone; a change is recorded only with a measurement of the now commit,
    whose counts give the effect. Nothing is written while an entry cannot be read."""
    latest = record.latest
    if record.unreadable or (latest is not None and latest.definitions == current):
        return record
    moved = None
    if latest is not None:
        if used is None or used.total is None:
            return record  # a change this render cannot measure: the page says so
        moved = measure_effect(
            latest.definitions, current, used.counts, ref=used.total.ref, commit=used.total.commit
        )
    write_entry(target, record, current, at=now, effect=moved)
    return load_record(target)


@architecture_app.command("render")
def render_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    checkout: Annotated[
        Path | None,
        typer.Option("--checkout", help="Clone to measure (default: this checkout's toplevel)."),
    ] = None,
    now_ref: Annotated[
        str, typer.Option("--now-ref", help="The ref 'now' is measured at.")
    ] = "HEAD",
    open_: bool = typer.Option(False, "--open", help="Open the page in a browser."),
) -> None:
    """Write the Architecture page from facts.json, judgements.yaml, subsystems.yaml and the
    clone's line counts, with the fragments `architecture/manifest.yaml` places among its
    sections, and record a change of subsystems.yaml in definitions/.

    The sections: the summary, the subsystem cards with Other (open issues no subsystem takes,
    by theme; files no subsystem matches, by directory), the size table and Definition changes.

    Line counts are measured with `git ls-tree` and `git grep` at each subsystem's
    `then_ref` and at --now-ref; every measurement names its commit, and a figure that
    cannot be measured is an em dash.

    A render also writes one file to `definitions/` in the state directory when
    `subsystems.yaml` differs from the record's last entry: the definitions alone the first
    time, and after a change the lines of the --now-ref commit under the previous and the
    new definitions. A change it cannot measure is not recorded; the page says so. No entry
    is ever changed or removed.
    """
    scope = triage_cmd._scope(repo, org)
    target, _, _ = triage_cmd._load_state(scope, dir_override, workspace)
    try:
        written = write_architecture(
            scope, target, now=datetime.now(UTC), checkout=checkout, now_ref=now_ref
        )
    except TriageError as exc:
        raise _fail(str(exc)) from exc
    console.print(f"wrote {written.detail}", markup=False, soft_wrap=True)
    if open_:
        webbrowser.open(written.path.resolve().as_uri())
