"""`fr pickup` CLI — output phase scope for an agent."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn

import typer
from rich.console import Console
from rich.markup import escape

from fr import parse
from fr.artifacts.layout import held_here, repo_rel
from fr.artifacts.paths import plan_id
from fr.commands.common import plan_folder, require_migrated_layout, resolve_repo_root
from fr.git import ref_exists, remote_name
from fr.parser import PlanSchemaError
from fr.run.closeout import (
    CloseoutNotReadyError,
    branch_closeout_brief,
    closeout_brief,
    devops_brief,
    devops_gated,
)
from fr.run.model import RunStateError, load_run_state, run_path, workflow_schema
from fr.run.verdict import Say
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.record.template import RecordBrief

console = Console()
err_console = Console(stderr=True)


def print_unit(root: Path, run: str) -> bool:
    from fr.run.ticket_source import checkout
    from fr.run.tickets import WAKE_PUBLICATION, project

    try:
        unit = project(checkout(root), run)
    except (RunStateError, SettingsError) as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(2) from error
    typer.echo(json.dumps({"unit": unit}, sort_keys=True))
    return bool(unit["wake"] == WAKE_PUBLICATION)


def pickup_command(
    plan_dir: Path | None = typer.Argument(None, callback=plan_folder, help="Path to plan folder."),
    phase: int | None = typer.Option(None, "--phase", help="Phase number to pick up."),
    as_json: bool = typer.Option(
        False, "--json", help="With --run, show its unit without advancing."
    ),
    run: str | None = typer.Option(
        None,
        "--run",
        help="Run id — print the closeout brief for a finished run's `fr pickup --run` "
        "handoff instead of a phase's scope. Mutually exclusive with a plan dir/--phase/--branch.",
    ),
    branch: str | None = typer.Option(
        None,
        "--branch",
        help="Branch name — print the close-out brief for this branch (no run cursor "
        "required). Mutually exclusive with a plan dir/--phase/--run.",
    ),
) -> None:
    """Output a phase's scope (markdown) for an agent, or a close-out brief
    for a run or a plain branch. No state mutation either way.

    Phase mode returns: phase title, all step text (full multi-line), PR
    title template, dependency reminder, pointer to `_prose.md` for
    plan-level context.

    `--run` mode (spec 2026-09-25-fr-goal-closeout-defects §3.D.1) returns a
    self-contained closeout brief for a run whose `deliver` step is done —
    read by a brand-new session that inherits none of the delivering
    session's context.

    `--branch` mode (spec 2026-09-28-closeout-always §D) returns the same
    brief with no run cursor at all, for a branch that resolves locally or as
    `<remote>/<branch>` — no fetch, so it never contacts the network.
    """
    if as_json:
        if not run or plan_dir is not None or phase is not None or branch is not None:
            raise typer.BadParameter("--json requires --run alone")
        print_unit(resolve_repo_root(), run)
        return
    require_migrated_layout()

    if run is not None:
        if plan_dir is not None or phase is not None or branch is not None:
            err_console.print(
                "[red]--run cannot be combined with a plan dir, --phase or --branch — "
                "pick one mode[/red]"
            )
            raise typer.Exit(2)
        repo_root = resolve_repo_root()
        path = run_path(repo_root, run)
        if not path.exists():
            repo_root, path = _feature_run(repo_root, run, path)
        if not path.exists():  # a present-but-unreadable file keeps its own error
            _missing_run_exit(repo_root, run, path)
        try:
            run_state = load_run_state(repo_root, run)
        except RunStateError as e:
            err_console.print(f"[red]{escape(str(e))}[/red]")
            raise typer.Exit(2) from e
        if run_state.cursor == "deliver" or "deliver" in run_state.steps:
            from fr.artifacts.layout import layout_for
            from fr.closeout import archive_branch_command
            from fr.placement.merged import merged_features
            from fr.run.early_merge import Snapshots, archive_target

            layout = layout_for(repo_root, read_only=True)
            home = layout.home_of(path) if not layout.archives else None
            if home is not None and (identity := layout.id_of(path)):
                merges = merged_features(layout, repo_root)
                feature = merges.get(home.feature)
                if feature is not None:
                    result = Snapshots(repo_root, layout, [feature]).closure(
                        merges, feature, identity[1]
                    )
                    if result:
                        note, recorded = result
                        if not recorded:
                            typer.echo(
                                f"{note.notice()} To close the run explicitly: "
                                f"{archive_branch_command(archive_target(layout, note))}",
                                err=True,
                            )
                            raise typer.Exit(2)
                        typer.echo(f"Closed after merge: {note.notice()}")
                        return
        if workflow_schema(run_state) == 2:
            if print_unit(repo_root, run):
                return
            if not run_state.handoff and run_state.steps[run_state.cursor].state != "done":
                return
        if run_state.handoff:
            from fr.run.solo import handoff_text

            typer.echo(handoff_text(run_state))
            if (
                run_state.paused
                or run_state.steps[run_state.cursor].state != "done"
                or "deliver" not in run_state.steps
            ):
                return
        try:
            if devops_gated(repo_root, run_state):  # spec 2026-10-22-fr-ops R16
                brief = devops_brief(repo_root, run_state)
            else:
                brief = closeout_brief(repo_root, run_state)
        except CloseoutNotReadyError as e:
            err_console.print(f"[red]{escape(str(e))}[/red]")
            raise typer.Exit(2) from e
        typer.echo(brief)
        return

    if branch is not None:
        if plan_dir is not None or phase is not None:
            err_console.print(
                "[red]--branch cannot be combined with a plan dir or --phase — pick one mode[/red]"
            )
            raise typer.Exit(2)
        repo_root = resolve_repo_root()
        _refuse_unresolvable_branch(repo_root, branch)
        typer.echo(branch_closeout_brief(repo_root, branch))
        return

    if plan_dir is None or phase is None:
        err_console.print("[red]pass a plan dir with --phase, or --run <run-id>[/red]")
        raise typer.Exit(2)

    try:
        plan = parse(plan_dir)
    except PlanSchemaError as e:
        err_console.print(f"[red]parse error:[/red] {escape(str(e))}")
        raise typer.Exit(2) from e

    matched = next((p for p in plan.phases if p.phase.number == phase), None)
    if matched is None:
        err_console.print(f"phase {phase} not found in plan")
        raise typer.Exit(2)

    total = len(plan.phases)
    lines: list[str] = []
    lines.append(
        f"# Phase {matched.phase.number}/{total}: {matched.phase.title} [{matched.phase.tag}]"
    )
    lines.append("")
    if matched.phase.depends_on:
        lines.append(
            f"**Depends on:** Phase(s) {', '.join(str(n) for n in matched.phase.depends_on)}"
        )
    else:
        lines.append("**Depends on:** —")
    lines.append("")
    lines.append("## PR title template (when you open the PR)")
    lines.append("")
    lines.append(
        f"`[{plan.meta.target_repo}] {plan.meta.plan} · "
        f"Phase {matched.phase.number}/{total} · {matched.phase.title}`"
    )
    lines.append("")
    lines.extend(_commit_template_lines(resolve_repo_root()))
    lines.append("## Tasks and steps")
    lines.append("")
    for task in matched.tasks:
        lines.append(f"### Task {task.number}: {task.title}")
        lines.append("")
        for step in task.steps:
            state = matched.state.steps[step.id].state
            mark = "x" if state == "x" else ("-" if state == "-" else " ")
            # Multi-line step text rendered as nested content under the
            # list item. 4-space indent is the markdown convention for
            # "continuation paragraph under a list item" — preserves
            # code-fence semantics for previewers and `gh issue view`.
            lines.append(f"- [{mark}] **{step.id}**")
            for sub in step.text.splitlines() or [""]:
                lines.append(f"    {sub}")
        lines.append("")
    lines.extend(_record_section(plan, phase))
    lines.append("---")
    lines.append("")
    # A local brief: a quiet or stealth plan sits outside the checkout the agent works
    # in, so it is named by the path the agent can read.
    inside = plan.repo_root is not None and plan.dir.resolve().is_relative_to(
        plan.repo_root.resolve()
    )
    prose_dir = plan.repo_relative_dir if inside else plan.dir
    lines.append(f"For plan-level context, read `{prose_dir}/_prose.md`.")
    # Disable Rich markup parsing — the PR title contains literal "[repo]"
    # which Rich would otherwise interpret as a tag and strip.
    typer.echo("\n".join(lines))


def _commit_template_lines(repo_root: Path) -> list[str]:
    """The repo's commit subject templates (spec 2026-11-04-repo-feature-settings R14):
    `fr push` refuses an unpushed commit whose subject does not match."""
    from fr.git_policy.templates import run_issue
    from fr.settings import load_settings

    commit = load_settings(repo_root).settings.git.commit
    issue = run_issue(repo_root)
    use = (
        f"`{commit.with_issue}` (this run records issue #{issue})"
        if issue is not None
        else f"`{commit.without_issue}`"
    )
    return [
        "## Commit subjects (`git.commit`)",
        "",
        f"Every commit subject matches {use}; merge commits are exempt. "
        f"Without an issue: `{commit.without_issue}`; with one: `{commit.with_issue}`. "
        "Push with `fr push` (`uv run fr push` in a worktree), never `git push`.",
        "",
    ]


def _feature_run(repo_root: Path, run_id: str, path: Path) -> tuple[Path, Path]:
    """The run's own checkout and its path there (`fr.run.closeout.run_checkout`), or
    *repo_root* and *path* unchanged."""
    from fr.run.closeout import RunElsewhereError, run_checkout

    try:
        checkout = run_checkout(repo_root, run_id)
    except RunElsewhereError as e:
        err_console.print(f"[red]{escape(str(e))}[/red]", soft_wrap=True)
        raise typer.Exit(2) from e
    return (checkout, run_path(checkout, run_id)) if checkout != repo_root else (repo_root, path)


def _missing_run_exit(repo_root: Path, run_id: str, path: Path) -> NoReturn:
    """Exit 2 explaining where the run went (`preserve.explain_missing`, the
    `fr run` load sites' answer) — after a best-effort fetch (gh#811). A
    close-out session starts in the base clone right after the merge, before
    anyone fetched, so without it the remote-tracking ref is as stale as the
    working tree and "it is on origin/main, pull it" could never be said. A
    failed fetch is not an error here: the explanation reads the local ref."""
    import subprocess

    from fr.archive import _fetch
    from fr.isolation.preserve import explain_missing

    remote = remote_name(repo_root)
    if isinstance(remote, str):
        try:
            _fetch(repo_root, remote)
        except subprocess.CalledProcessError, subprocess.TimeoutExpired, OSError:
            pass
    err_console.print(f"[red]{explain_missing(repo_root, run_id, path)}[/red]", soft_wrap=True)
    raise typer.Exit(2)


def _refuse_unresolvable_branch(repo_root: Path, branch: str) -> None:
    """Exit 2 when `branch` resolves neither locally nor as `<remote>/<b>`
    (spec 2026-09-28-closeout-always §D) — checked with NO fetch, unlike
    `fr archive --branch`'s `resolve_branch_refs`: this only decides whether
    to print a brief, never whether to move anything, so a network round trip
    buys nothing here."""
    if ref_exists(repo_root, branch):
        return
    remote = remote_name(repo_root)
    if not isinstance(remote, str):
        # Never guess a remote the repo may not have (review p4-r1): say why
        # the remote-tracking ref could not be consulted.
        why = "this repo has no remote" if remote is None else remote.reason
        err_console.print(
            f"branch {branch} does not resolve locally, and no remote-tracking ref "
            f"could be checked: {why}",
            soft_wrap=True,
        )
        raise typer.Exit(2)
    if ref_exists(repo_root, f"{remote}/{branch}"):
        return
    err_console.print(
        f"branch {branch} resolves neither locally nor as {remote}/{branch}",
        soft_wrap=True,
    )
    raise typer.Exit(2)


def _record_section(plan: object, phase: int) -> list[str]:
    """The phase's step record (spec 2026-09-25 §5.C.3), when a run on disk
    executes this plan: the in-progress record if one exists (a resumed
    session continues it), else the pre-filled template. Nothing when no run
    names the plan — the runner path has no cursor and uses the verbs."""
    try:
        found = _run_unit_record(plan, phase)
    except Exception:  # noqa: BLE001 — pickup never fails over its optional section
        return []
    if found is None:
        return []
    lines = ["## Step record", ""]
    if found.in_progress:
        lines += [found.in_progress, ""]
        if found.in_progress.startswith("record in progress:"):
            lines += ["Continue it; do not start a new one.", ""]
        return lines
    lines += [
        f"Fill `{found.path}` as you work:",
        "",
        "```yaml",
        found.template.rstrip(),
        "```",
        "",
    ]
    return lines


def _say(line: Say) -> None:
    # highlight=False: the drift warning used to print through run_cmd's console, which
    # never highlights, so a path or number in it stays uncoloured (spec 2026-11-27-run-verdict R9).
    err_console.print(
        line.text, markup=line.markup, soft_wrap=line.soft_wrap, style=line.style, highlight=False
    )


def _run_unit_record(plan: object, phase: int) -> RecordBrief | None:
    # The read-only resolver (spec 2026-10-05-run-upgrade-midflight §B): pickup
    # only reads the cursor, so a step drift is one warning naming `fr run
    # reshape`, not a refusal `_record_section` would swallow (gh#988).
    from fr.artifacts.layout import layout_for
    from fr.record.template import record_brief
    from fr.run.model import parse_run_state
    from fr.run.steps import resolve_manifest_for_read

    repo_root = getattr(plan, "repo_root", None)
    plan_root = getattr(plan, "artifact_root", None)
    plan_dir = getattr(plan, "dir", None)
    if repo_root is None or plan_root is None or plan_dir is None:
        return None
    # Under quiet or stealth the plan sits in the `fr` worktree or tracking clone, below
    # its feature root; the run that emitted it records it relative to that root, and is
    # read (and its brief built) from the product checkout whose artifact root it is. The
    # comparison asks with `create=False`, so an unrelated cwd is never touched; once it
    # matches, this checkout is the feature's own workspace, and reading its space as any
    # fr command there does (a stealth sync included) is what follows.
    try:
        here = resolve_repo_root()
        if layout_for(here, create=False).emitted("").resolve() == Path(plan_root).resolve():
            repo_root = here
    except Exception:  # noqa: BLE001, S110 — no checkout here: read beside the plan
        pass
    try:
        rel = Path(plan_dir).resolve().relative_to(Path(plan_root).resolve()).as_posix()
    except ValueError:
        return None
    if (pid := plan_id(Path(plan_dir))) != Path(plan_dir).name:
        rel = repo_rel("plan", pid)  # the clean layout: a run names its plan by its id
    for path in held_here(layout_for(repo_root, read_only=True), "run").values():
        try:
            state = parse_run_state(path.read_text())
        except Exception:  # noqa: BLE001, S112 — an unreadable cursor is not this plan's
            continue
        if not any(
            r.emitted and r.emitted.get("plan", "").rstrip("/") == rel for r in state.steps.values()
        ):
            continue
        manifest = resolve_manifest_for_read(repo_root, state, warn=_say)
        for group in manifest.steps:
            if manifest.schema_version == 2 and (state.cursor != group.id or not group.iterates):
                continue
            for member in group.steps or (group,):
                if "plan:ticks" in (member.emits or group.emits):
                    return record_brief(repo_root, state, member, group, f"phase/{phase}")
    return None
