"""fr isolation grant — the worker asks, the operator signs (spec R4, R5).

`request` runs in the Cloud worker and gives no authority: it prints what a grant would
name. `sign` runs on the operator's own machine, in a clone of the repo; it refuses a
request that differs from the session and branch the operator names, another repo than the
clone's, and a commit no origin branch contains, then shows every field and signs only after
the confirmation is typed at the terminal device. With no terminal it refuses, so an agent
cannot sign. The key's path goes to ssh-keygen; fr never reads the key.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import typer

from fr.isolation import grant
from fr.isolation.branchrefs import run_network
from fr.isolation.runner import subprocess_runner
from fr.isolation.types import IsolationError
from fr.ops.apply import TtyPrompt
from fr.ops.mask import strip_control

grant_app = typer.Typer(
    name="grant",
    help="Worker grants: a signed statement that one Cloud session may use its checkout.",
    no_args_is_help=True,
)

CONFIRMATION = "sign"
# Module seams: tests type at a pty instead of /dev/tty, and record every git call.
_prompt = TtyPrompt()
_runner = subprocess_runner


def _fail(message: str) -> None:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(2)


@grant_app.command()
def request(repo: Path = typer.Option(Path("."), help="The checkout (default: cwd).")) -> None:
    """Print what a grant for this checkout would name; it gives no authority."""
    try:
        req = grant.request_for(grant.facts(repo, os.environ, _runner))
    except grant.GrantError as err:
        _fail(str(err))
        return
    typer.echo(grant.request_text(req))


def _shown(g: grant.Grant, signer: str) -> str:
    return "\n".join(
        [
            "Sign this worker grant?",
            *(f"  {name}: {value}" for name, value in g.request.__dict__.items()),
            f"  signer: {signer}",
            f"  lasts: {(g.expires - g.issued) // 3600} hours, until "
            f"{time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(g.expires))}",
            f"Type `{CONFIRMATION}` to sign it",
        ]
    )


def _contained(root: Path, revision: str) -> bool:
    """Whether a branch on origin, freshly fetched, contains *revision*."""
    done = run_network(_runner, root, ["git", "fetch", "--quiet", "--no-tags", "origin"])
    if done.returncode != 0:
        raise IsolationError("cannot fetch origin, so fr cannot tell which commits it holds")
    listed = _runner(
        [
            "git",
            "for-each-ref",
            "--contains",
            revision,
            "--format=%(refname)",
            "refs/remotes/origin/",
        ],
        cwd=root,
        timeout=30,
    )
    return listed.returncode == 0 and bool((listed.stdout or "").strip())


@grant_app.command()
def sign(
    request_word: str = typer.Option(..., "--request", help="The worker's request word."),
    key: Path = typer.Option(..., "--key", help="Your SSH private key (handed to ssh-keygen)."),
    session: str = typer.Option(..., "--session", help="The session you launched."),
    branch: str = typer.Option(..., "--branch", help="The branch you launched it on."),
    signer: str = typer.Option("operator", "--signer", help="Your name in .fr/worker-signers."),
    hours: int = typer.Option(grant.DEFAULT_HOURS, "--hours", help="How long it lasts (1-72)."),
    repo: Path = typer.Option(Path("."), help="Your clone of the repo (default: cwd)."),
) -> None:
    """Sign a worker's request at your terminal and print the one line to paste back."""
    from fr.isolation.grant_signers import origin_repo

    if not 0 < hours <= grant.MAX_HOURS:
        _fail(f"--hours must be from 1 to {grant.MAX_HOURS}, not {hours}")
    try:
        req = grant.Request.from_word(request_word)
    except grant.GrantError as err:
        _fail(f"the request does not parse: {err}")
        return
    if not grant.same_session(req.session, session):
        _fail(f"the request is for session {req.session!r}, not the session you named")
    if req.branch != branch:
        _fail(f"the request is for branch {req.branch!r}, not {branch!r}")
    root = repo.resolve()
    clone = origin_repo(root, {})
    if clone is None:
        _fail(f"{root} has no github.com origin, so fr cannot tell which repo it is")
    if req.repo != clone:
        _fail(f"the request is for repo {req.repo}, and this clone's origin is {clone}")
    try:
        if not _contained(root, req.revision):
            _fail(f"no branch on origin contains the commit {req.revision}")
    except IsolationError as err:
        _fail(str(err))
    if not _prompt.has_terminal():
        _fail("no terminal: a grant is signed only by a person typing at one")
    g = grant.Grant.issue(req, hours=hours, now=int(time.time()))
    answer = _prompt.ask(strip_control(_shown(g, signer)))
    if answer != CONFIRMATION:
        _fail("not signed: the confirmation was not typed")
    try:
        signed = grant.sign_text(g.text, key, signer)
    except grant.GrantError as err:
        _fail(str(err))
        return
    typer.echo(f"Paste this into the worker's session as `--grant`:\n{grant.encode(signed)}")
