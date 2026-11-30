"""`fr triage issue show <ref>` (spec 2026-11-30-forge-text-redaction R8, §F).

Read-only: prints one issue with what outside authors wrote withheld
(`fr.triage.issue_show.render_issue`). The reference is `owner/repo#n`, the issue's https
URL, or `n --repo owner/repo`. It reads through the forge client `fr triage admit` uses
(the issue, its comments, the viewer and `.fr/triage.yaml` from the default branch) and
fails closed: any read that fails, or a forge that cannot list comments, exits 2 with the
reason redacted, and nothing is printed from a partial read. `triage` is already exempt
from the migration gate.
"""

from __future__ import annotations

import re
from typing import NoReturn

import typer
from rich.markup import escape

from fr.commands.triage_admit_cmd import _KEY_RE, _URL_RE, DEFAULT_HOST
from fr.commands.triage_admit_cmd import make_client as _admit_client
from fr.commands.triage_cmd import err_console, triage_app
from fr.debt.render import redact
from fr.ghclient import GhClient, UnsupportedBatchOps
from fr.triage.collect import ClientForge, _with_association, read_config_lenient
from fr.triage.errors import TriageError
from fr.triage.intake import intake_trusted
from fr.triage.issue_show import render_issue
from fr.triage.model import TriageConfig

issue_app = typer.Typer(
    name="issue",
    help="Read an issue with what outside authors wrote withheld.",
    no_args_is_help=True,
)
triage_app.add_typer(issue_app)


def make_client(url: str) -> GhClient:
    """The forge adapter for the repo *url* names. Tests replace this."""
    return _admit_client(url)


def _fail(message: str) -> NoReturn:
    err_console.print(f"[red]error:[/red] {escape(redact(message))}", soft_wrap=True)
    raise typer.Exit(2)


def _resolve(ref: str, repo_opt: str | None) -> tuple[str, int, str, str]:
    """`(repo, number, host, client url)` of *ref*."""
    text = ref.strip()
    url = _URL_RE.match(text)
    if url is not None:
        host, repo, number = url["host"], url["repo"], int(url["number"])
        infix = "/-" if url["infix"] else ""
        return repo, number, host, f"https://{host}/{repo}{infix}/issues/{number}"
    key = _KEY_RE.match(text)
    if key is not None:
        repo, number = key["repo"], int(key["number"])
    elif re.fullmatch(r"[1-9]\d*", text) and repo_opt:
        repo, number = repo_opt, int(text)
    elif re.fullmatch(r"[1-9]\d*", text):
        _fail(f"{ref}: a bare number needs --repo owner/repo")
    else:
        _fail(f"{ref!r} is not an issue: give owner/repo#n, its https URL, or n --repo owner/repo")
    if not re.fullmatch(r"[\w.-]+/[\w.-]+", repo):
        _fail(f"--repo {repo_opt!r} is not owner/repo")
    return repo, number, DEFAULT_HOST, f"https://{DEFAULT_HOST}/{repo}"


@issue_app.command("show")
def show_command(
    ref: str = typer.Argument(
        ..., help="The issue, as owner/repo#n, its https URL, or a number with --repo."
    ),
    repo_opt: str | None = typer.Option(None, "--repo", help="owner/repo for a bare number."),
) -> None:
    """Print an issue, its labels, author and intake verdict; outside text is withheld.

    Exits 2 on an unreadable issue, a pull request, or a forge that cannot list comments.
    """
    repo, number, host, client_url = _resolve(ref, repo_opt)
    key = f"{repo}#{number}"
    client = make_client(client_url)
    if isinstance(client, UnsupportedBatchOps):
        _fail(f"{key}: the forge {host} cannot list issue comments, so nothing can be shown")
    forge = ClientForge(client)
    try:
        raw = forge.view_issue(repo=repo, number=number)
        if "/pull/" in str(raw.get("url") or ""):
            _fail(f"{key} is a pull request, not an issue")
        config, _ = read_config_lenient(forge, repo)
        config = config or TriageConfig()
        viewer = forge.viewer_login() or None
        record = _with_association(
            forge, repo, {"number": number, **raw}, intake_trusted(config, viewer), 500, {}
        )
        comments = forge.list_issue_comments(repo=repo, number=number)
    except (TriageError, OSError) as exc:
        _fail(f"{key}: {exc}")
    for line in render_issue(record, comments, config, viewer, key=key):
        typer.echo(line)
