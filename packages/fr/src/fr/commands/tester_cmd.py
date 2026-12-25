"""`fr tester gate --run <id>` — the tester gate's walker (spec 2026-11-29-tester-gate-walker
R9-R17).

The sequencer is `fr.tester.gate`; this module resolves the run and wires the real ports
exactly as `fr ops gate` does (`ops_gate_cmd`): `fr.triage.gitseam` runs git and this `fr` on
the harness host, the forge is the `GhClient` adapter, the operator's terminal is
`fr.ops.apply.TtyPrompt`. It refuses a non-interactive context, previews by default and acts
with `--yes`. Registered as the `tester` group in `fr.cli`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

from fr.commands.ops_gate_cmd import (
    HostCheckout,
    _forge,
    _prompt,
    _remote_gate,
    gate_mutation,
    locate,
    record_artifact_pin,
)

tester_app = typer.Typer(
    help="The tester gate: walk a delivered run's post-merge tester steps, or a planless "
    "fix's pre-merge ones.",
    no_args_is_help=True,
)


def _refuse(message: str) -> NoReturn:
    typer.echo(f"fr tester gate: {message}", err=True)
    raise typer.Exit(code=2)


def _interactive() -> bool:
    """An operator at a terminal (the artifact gate's predicate); a seam for tests."""
    from fr.artifacts.trigger import is_interactive

    return is_interactive()


def _planless(
    root: Path, state: Any, pr: int, yes: bool, pin: str | None, reset: int | None
) -> NoReturn:
    """The post-merge walk of a debug run with no plan (review p5-r1, `fr.tester.post`): its
    declared post-merge tester steps, recorded in its debug journal's `after-merge/` part,
    then the pass bound to the run. Under `repo` the record is committed in this checkout,
    so it never runs on the default branch."""
    from fr.artifacts import paths
    from fr.commands.gate_cmd import resolve_target
    from fr.ghclient import UnsupportedForgeOperation
    from fr.git import git_answer, remote_default_ref
    from fr.hostclient import FORGE_ERRORS
    from fr.ops.gate import unsupported_refusal
    from fr.run.followup import is_debug
    from fr.tester.post import PostWalk, PostWalkError, walk

    if not is_debug(state):
        _refuse(f"run {state.run} recorded no plan")
    if pin is not None or reset is not None:
        _refuse(f"run {state.run} has no plan: its walk keeps no pin and no step state")
    if yes and paths.outside_repo(root) is None:
        branch = git_answer(root, "branch", "--show-current").stdout.strip()
        default = remote_default_ref(root)
        if not branch or (isinstance(default, str) and default.split("/", 1)[-1] == branch):
            _refuse(
                "under the repo placement the outcomes are committed in this checkout: run it "
                f"in a workspace of its own (`fr isolation up --branch chore/archive-{state.run}`)"
            )
    repo, _ = resolve_target(None, None, root)

    def gate_pass(argv: list[str]) -> int:
        code, out = HostCheckout(root).fr(argv)
        if out.strip():
            typer.echo(out.rstrip())
        return code

    forge = _forge(root)
    if yes and (why := unsupported_refusal(forge)) is not None:
        _refuse(why)
    prompt = _prompt() if yes else None
    w = PostWalk(root=root, state=state, repo=repo, pr=pr, forge=forge, prompt=prompt,
                 say=typer.echo, gate_pass=gate_pass)  # fmt: skip
    refused: tuple[type[Exception], ...] = (
        PostWalkError, *FORGE_ERRORS, UnsupportedForgeOperation,
    )  # fmt: skip
    try:
        code = walk(w)
    except refused as exc:
        _refuse(str(exc))
    raise typer.Exit(code)


@tester_app.command("gate")
def gate(
    run: Annotated[
        str, typer.Option("--run", help="The delivered run whose tester gate this walks.")
    ],
    yes: Annotated[bool, typer.Option("--yes", help="Act; without it, preview.")] = False,
    phase: Annotated[str, typer.Option("--phase", help="pre-merge or post-merge.")] = "post-merge",
    reset_step: Annotated[
        int | None,
        typer.Option(
            "--reset-step", help="Forget this step's saved start time and probe snapshots."
        ),
    ] = None,
    stealth: Annotated[
        str | None,
        typer.Option(
            "--stealth",
            help="Find the run in this stealth tracking repo, as <repo>@<branch> "
            "(default: this workspace's own stealth tracking ref).",
        ),
    ] = None,
    artifact_pin: Annotated[
        str | None,
        typer.Option(
            "--artifact-pin",
            help="Under quiet or stealth, record this commit of the artifact branch as the "
            "run's artifact pin and exit; for a run whose stage 1 ran before it had one.",
        ),
    ] = None,
) -> None:
    """Walk the next held tester gate instance of a delivered run, or with --phase
    pre-merge a planless fix's pre-merge steps.

    A walk asks each step, then each row, passes the instance and publishes the evidence.
    Runs on the harness host at a terminal, from the base clone; previews without --yes.
    The walk resumes: a step recorded ran or n/a is skipped, an owed one is walked again.
    Each step asks one answer: `ran <evidence>`, `dev <deviation>`, `fail <what>`,
    `owed <why>`, `na <reason>`, `retry` or `stop`. Exit 0 when the walk is done or hands
    off to the next walker, 1 when it stopped or something is owed, 2 on a refusal. Under
    quiet or stealth, --artifact-pin <sha> records the artifact pin and exits."""
    from fr.commands.gate_cmd import resolve_target
    from fr.git import repo_root as git_repo_root
    from fr.ops import gate as ops_engine
    from fr.run.closeout import devops_gated, primary_checkout
    from fr.tester import gate as engine
    from fr.tester.state import HostTesterState, TesterStateError, tester_state_path

    if phase not in ("pre-merge", "post-merge"):
        _refuse("--phase is pre-merge or post-merge")
    if gate_mutation(yes, artifact_pin, reset_step) and not _interactive():
        _refuse(
            "the tester gate runs only at a terminal (no terminal on stdin and stdout, or "
            "CI is set); nothing done"
        )
    try:
        root = git_repo_root(Path.cwd())
    except Exception:  # noqa: BLE001 — any git failure means "not in a repo"
        _refuse("not inside a git repository")
    if phase == "pre-merge":
        from fr.git import GitUnavailableError
        from fr.isolation.where import HostSideError
        from fr.run.model import RunStateError
        from fr.settings import SettingsError
        from fr.tester.pre import walk

        if any(arg is not None for arg in (stealth, artifact_pin, reset_step)):
            _refuse("pre-merge uses this fix workspace; no reset, pin or stealth override")
        try:
            lines, passed = walk(root, run, _prompt() if yes else None)
        except (
            ValueError,
            OSError,
            HostSideError,
            SettingsError,
            RunStateError,
            GitUnavailableError,
        ) as exc:
            _refuse(str(exc))
        for line in lines:
            typer.echo(line)
        raise typer.Exit(0 if passed else 1)
    located = locate(root, run, stealth, _refuse)
    if artifact_pin is not None and (yes or reset_step is not None):
        _refuse("--artifact-pin records the pin and exits; it takes no --yes or --reset-step")
    state = located.state
    emitted = {k: v for r in state.steps.values() for k, v in (r.emitted or {}).items()}
    pr = ops_engine.pr_number(emitted.get("pr"))
    if pr is None:
        _refuse(f"run {run} recorded no PR: deliver it first")
    plan_rel = emitted.get("plan")
    if not plan_rel:
        _planless(root, state, pr, yes, artifact_pin, reset_step)
    repo, host = resolve_target(None, None, root)
    target = ops_engine.GateTarget(
        run=state,
        repo=repo,
        pr=pr,
        plan_rel=plan_rel,
        profile="",
        primary=primary_checkout(root),
        placement=located.placement,
        owner_branch=located.feature_branch,
        stealth_ref=located.stealth_ref,
        feature_root=located.feature_root,
    )
    forge = _forge(root)
    if yes and (why := ops_engine.unsupported_refusal(forge, engine.TesterForge)) is not None:
        _refuse(why)
    if reset_step is not None and not yes:
        _refuse("--reset-step changes the walker's state, so it needs --yes; nothing done")
    tester = HostTesterState(tester_state_path(target.primary, state.run))
    if reset_step is not None:
        try:
            tester.reset_step(reset_step)
        except TesterStateError as exc:
            _refuse(str(exc))
        typer.echo(f"step {reset_step}: start time and snapshots forgotten")
    try:
        devops = devops_gated(root, state)
    except engine.EXIT_ERRORS as exc:
        _refuse(f"the run's exit cannot be read: {exc}")
    prompt = _prompt()
    g = engine.TesterGate(
        target,
        HostCheckout(target.primary),
        forge,
        prompt,
        typer.echo,
        ops_engine.HostGateState(ops_engine.gate_state_path(target.primary, state.run)),
        _remote_gate(target.primary, prompt),
        root=root,
        ops_post=devops,
        tester=tester,
    )
    if artifact_pin is not None:
        record_artifact_pin(g, artifact_pin, _refuse)
        return
    if not yes:
        from fr.ghclient import UnsupportedForgeOperation
        from fr.hostclient import FORGE_ERRORS

        unread: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)
        try:
            lines = engine.preview(g)
        except ops_engine.StageFailed as exc:
            _refuse(exc.why)
        except unread as exc:
            _refuse(f"cannot read PR #{pr} of {repo} on {host}: {exc}; nothing done")
        for line in lines:
            typer.echo(line)
        return
    result = engine.run(g)
    raise typer.Exit(code=result.code)
