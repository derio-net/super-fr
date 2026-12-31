"""`fr triage origins collect|check|render` (spec 2026-10-02-wave-driver, R10).

The same scope options as every `fr triage` verb; all state lives in the scope's
triage state directory (`origins-facts.json`, `origins.yaml` and the Origins page), so
`triage` stays in `READ_ONLY_COMMANDS`. Exit codes: 0 success (and always for
`check`); 2 usage (scope, `--since`), a forge failure, a missing `origins-facts.json`
(the message names the collect command) or an unreadable state file. The scope's
`facts.json` is read softly (`read_forge`): missing, unreadable or another scope's is a
reason the page and `check` show, never an error.
"""

from __future__ import annotations

import webbrowser
from collections.abc import Callable, Sequence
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
    resolve_state_dir,
    say_warning,
    triage_app,
)
from fr.triage.components import fragment_dir, page, pages_present, refresh_navs
from fr.triage.errors import NewerStateSchema, TriageError
from fr.triage.fragments import appended_notes, resolve_manifest
from fr.triage.model import Judgements, Scope, load_facts, load_judgements
from fr.triage.origins import (
    CLASSIFICATION_FILE,
    FACTS_FILE,
    GENERATED,
    ISSUE_LIMIT,
    PR_LIMIT,
    ForgeGap,
    ForgeRead,
    Origins,
    OriginsFacts,
    check_origins,
    collect_origins,
    forge_command,
    later_issues,
    load_origins,
    load_scope_origins_facts,
    parse_since,
    render_origins,
    write_facts,
)
from fr.triage.render import plural

origins_app = typer.Typer(
    name="origins",
    help="Defect origins: collect issues filed since a date, classify them, render the page.",
    no_args_is_help=True,
)
triage_app.add_typer(origins_app)


def _fail(message: str) -> typer.Exit:
    err_console.print(f"[red]error:[/red] {escape(message)}", soft_wrap=True)
    return typer.Exit(code=2)


def read_forge(target: Path, scope: Scope) -> ForgeRead:
    """The scope's `facts.json` in the state directory *target*, or why it answers nothing:
    missing, unreadable, or collected for another scope. Never raises (spec
    2026-12-batch-origins-freshness R4)."""
    path = target / "facts.json"
    if not path.exists():
        return ForgeGap("missing", f"no {path}")
    try:
        facts = load_facts(path)
    except TriageError as exc:
        return ForgeGap("unreadable", str(exc), again=not isinstance(exc, NewerStateSchema))
    if not facts.matches(scope):
        return ForgeGap(
            "another scope",
            f"{path} is for the {facts.kind} scope {facts.scope}, not the {scope.kind} "
            f"scope {scope.name}",
        )
    return facts


def _load(
    scope: Scope, dir_override: Path | None, workspace: Path | None
) -> tuple[Path, OriginsFacts, Origins]:
    target = resolve_state_dir(scope, dir_override, workspace)
    facts_path = target / FACTS_FILE
    if not facts_path.exists():
        flag = "org" if scope.kind == "org" else "repo"
        raise _fail(
            f"no origins facts at {facts_path}; run "
            f"`fr triage origins collect --{flag} {scope.target} --since YYYY-MM-DD` first"
        )
    try:
        facts = load_scope_origins_facts(facts_path, scope)
        return target, facts, load_origins(target / CLASSIFICATION_FILE)
    except TriageError as exc:
        raise _fail(str(exc)) from exc


@origins_app.command("collect")
def collect_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    since: Annotated[
        str, typer.Option("--since", help="Issues created on or after this date (YYYY-MM-DD).")
    ] = "",
    issue_limit: Annotated[
        int, typer.Option("--issue-limit", min=1, help="Issues listed per repo, newest first.")
    ] = ISSUE_LIMIT,
    pr_limit: Annotated[
        int, typer.Option("--pr-limit", min=1, help="PRs listed per repo, newest first.")
    ] = PR_LIMIT,
) -> None:
    """Read the issues created since a date and write origins-facts.json.

    A window one page of issues or PRs does not reach the start of is refused, never
    collected partially: narrow --since, or raise the limit it names (gh#888).
    """
    scope = triage_cmd._scope(repo, org)
    try:
        facts = collect_origins(
            triage_cmd.make_forge(),
            scope,
            since=parse_since(since),
            now=datetime.now(UTC),
            issue_limit=issue_limit,
            pr_limit=pr_limit,
        )
    except TriageError as exc:
        raise _fail(str(exc)) from exc
    out = resolve_state_dir(scope, dir_override, workspace) / FACTS_FILE
    write_facts(out, facts)
    for w in facts.warnings:
        err_console.print(f"[yellow]warning:[/yellow] {escape(w)}", soft_wrap=True)
    console.print(
        f"wrote {out} ({plural(len(facts.issues), 'issue')} since {facts.since})",
        markup=False,
        soft_wrap=True,
    )


@origins_app.command("check")
def check_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
) -> None:
    """List issues with no classification, classifications for issues not in the facts, the
    classification's date and the issues filed in the window that are not collected yet.

    Exits 0 whatever it lists, and prunes nothing; 2 when its facts are missing or a state
    file is unreadable. A missing, unreadable or other-scope facts.json is a reason it
    prints, never an error.
    """
    from fr.commands.triage_kanban_cmd import scope_args

    scope = triage_cmd._scope(repo, org)
    target, facts, origins = _load(scope, dir_override, workspace)
    result = check_origins(facts, origins)
    stamp = origins.classified_at
    console.print(
        "[bold]classification[/bold] "
        + (stamp.isoformat() if stamp else "never (origins.yaml has no classified_at)")
    )
    console.print(f"[bold]unclassified ({len(result.unclassified)})[/bold] — filed, no origin yet")
    for i in result.unclassified:
        console.print(f"  {escape(i.key)}  {escape(i.title or '(title withheld)')}", soft_wrap=True)
    console.print(
        f"[bold]not in the facts ({len(result.unknown)})[/bold] — classified, "
        "but the facts do not hold the issue; never pruned"
    )
    for key in result.unknown:
        console.print(f"  {escape(key)}", soft_wrap=True)
    console.print(
        f"[bold]duplicate target outside the window ({len(result.duplicate_outside)})[/bold]"
        " — `duplicate_of` names an issue the facts do not hold"
    )
    for key in result.duplicate_outside:
        console.print(f"  {escape(key)}", soft_wrap=True)
    forge = read_forge(target, scope)
    later = later_issues(facts, forge)
    console.print(
        f"[bold]not collected yet ({'—' if later.count is None else later.count})[/bold] — "
        f"in facts.json, filed since {facts.since}, not in the origins facts; facts.json holds "
        "open and judged issues only"
    )
    if later.unknown is not None:
        console.print(f"  not known: {escape(later.unknown)}", soft_wrap=True)
        if isinstance(forge, ForgeGap):
            console.print(f"  {escape(forge.detail)}", soft_wrap=True)
        if later.again:
            again = forge_command(scope_args(repo, org, dir_override, workspace))
            console.print(f"  to read the forge facts again: {escape(again)}", soft_wrap=True)
        if later.issues:
            console.print("  what facts.json holds:")
    for new in later.issues:
        console.print(
            f"  {escape(new.key)}  {escape(new.title or '(title withheld)')}", soft_wrap=True
        )


def write_origins(
    scope: Scope,
    target: Path,
    *,
    now: datetime,
    scope_args: Sequence[str],
    warn: Callable[[str], None] | None = None,
) -> PageWritten:
    """Render the Origins page into the state directory *target* with *now* as the render
    time (spec 2026-11-18-triage-pages-ux §C); *scope_args* are the scope options its refresh
    commands carry (the command's own, or the driver's). Raises `TriageError` for missing or
    unreadable origins facts or a broken manifest."""
    say = warn or say_warning
    facts_path = target / FACTS_FILE
    if not facts_path.exists():
        flag = "org" if scope.kind == "org" else "repo"
        raise TriageError(
            f"no origins facts at {facts_path}; run "
            f"`fr triage origins collect --{flag} {scope.target} --since YYYY-MM-DD` first"
        )
    facts = load_scope_origins_facts(facts_path, scope)
    origins = load_origins(target / CLASSIFICATION_FILE)
    judgements = _judgements(target)
    folder, _ = fragment_dir(target, "origins")
    resolved = resolve_manifest(folder, GENERATED)
    notes = [f"manifest entry {name} has no file in {folder.name}/" for name in resolved.missing]
    notes += appended_notes(resolved)
    forge = read_forge(target, scope)
    if isinstance(forge, ForgeGap) and forge.reason != "missing":
        notes.append(forge.detail)
    for note in notes:
        say(note)
    out = target / page("origins").file
    present = pages_present(target, "origins")
    write_text_atomic(
        out,
        render_origins(
            facts,
            origins,
            judgements,
            resolved,
            notes,
            present=present,
            scope=scope.name,
            forge=forge,
            scope_args=scope_args,
            rendered_at=now,
        ),
    )
    refresh_navs(target, "origins", warn=triage_cmd.warn_nav)
    return PageWritten(out, f"{out} ({plural(len(facts.issues), 'issue')})")


@origins_app.command("render")
def render_command(
    repo: RepoOpt = None,
    org: OrgOpt = None,
    dir_override: DirOpt = None,
    workspace: WorkspaceOpt = None,
    open_: bool = typer.Option(False, "--open", help="Open the page in a browser."),
) -> None:
    """Write the Origins page from origins-facts.json, origins.yaml, facts.json when present and
    (for links) judgements.yaml, with the fragments `origins/manifest.yaml` places among the
    sections. It neither collects nor classifies."""
    from fr.commands.triage_kanban_cmd import scope_args

    scope = triage_cmd._scope(repo, org)
    target, _, _ = _load(scope, dir_override, workspace)
    try:
        written = write_origins(
            scope,
            target,
            now=datetime.now(UTC),
            scope_args=scope_args(repo, org, dir_override, workspace),
        )
    except TriageError as exc:
        raise _fail(str(exc)) from exc
    console.print(f"wrote {written.detail}", markup=False, soft_wrap=True)
    if open_:
        webbrowser.open(written.path.resolve().as_uri())


def _judgements(target: Path) -> Judgements | None:
    """The batches the conclusion links to; none when there is no readable judgements.yaml."""
    path = target / "judgements.yaml"
    if not path.exists():
        return None
    return load_judgements(path)
