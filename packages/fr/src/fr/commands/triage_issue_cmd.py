"""`fr triage issue show <ref>` (spec 2026-11-30-forge-text-redaction R8, §F).

Read-only: prints one issue with what outside authors wrote withheld
(`fr.triage.issue_show.render_issue`). The reference is `owner/repo#n`, the issue's https
URL, or `n --repo owner/repo`. It reads through the forge client `fr triage admit` uses
(the issue, its comments, the viewer and `.fr/triage.yaml` from the default branch) and
fails closed: any read that fails, or a forge that cannot list comments, exits 2 with the
forge's text masked and made visible (`fail_forge`), and nothing is printed from a partial
read. The reference is read by `fr.triage.issue_ref`, before any client is built. `triage`
is already exempt from the migration gate.
"""

from __future__ import annotations

import typer

from fr.commands.triage_admit_cmd import make_client as _admit_client
from fr.commands.triage_cmd import fail, fail_forge, triage_app
from fr.ghclient import GhClient, UnsupportedBatchOps
from fr.hostclient import FORGE_ERRORS
from fr.triage.batch_dispatch import visible
from fr.triage.collect import ClientForge, read_config_lenient
from fr.triage.errors import TriageError
from fr.triage.issue_ref import IssueRef, IssueRefError, parse_issue_ref
from fr.triage.issue_show import render_issue
from fr.triage.model import TriageConfig

_READ_ERRORS: tuple[type[BaseException], ...] = (TriageError, OSError, *FORGE_ERRORS)
"""Any read that fails: the command exits 2 and prints nothing from a partial read."""

issue_app = typer.Typer(
    name="issue",
    help="Read an issue with what outside authors wrote withheld.",
    no_args_is_help=True,
)
triage_app.add_typer(issue_app)


def make_client(url: str) -> GhClient:
    """The forge adapter for the repo *url* names. Tests replace this."""
    return _admit_client(url)


def _resolve(ref: str, repo_opt: str | None) -> tuple[IssueRef, str]:
    """*ref* read by the shared parser, and the URL its client is built for."""
    try:
        issue = parse_issue_ref(ref, repo=repo_opt)
    except IssueRefError as exc:
        fail(visible(str(exc)))
    infix = "/-" if issue.gitlab else ""
    as_url = ref.strip().startswith("https://")  # only the URL form parses with a scheme
    return issue, (
        f"https://{issue.host}/{issue.repo}{infix}/issues/{issue.number}"
        if as_url
        else f"https://{issue.host}/{issue.repo}"
    )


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
    issue, client_url = _resolve(ref, repo_opt)
    repo, number, host, key = issue.repo, issue.number, issue.host, issue.key
    client = make_client(client_url)
    if isinstance(client, UnsupportedBatchOps):
        fail(f"{key}: the forge {host} cannot list issue comments, so nothing can be shown")
    forge = ClientForge(client)
    try:
        raw = forge.issue_text(repo=repo, number=number)
        if "/pull/" in str(raw.get("url") or ""):
            fail(f"{key} is a pull request, not an issue")
        config, _ = read_config_lenient(forge, repo)
        config = config or TriageConfig()
        viewer = forge.viewer_login() or None
        record: dict[str, object] = {"number": number, **raw}
        if not record.get("authorAssociation"):
            # One read of this issue's association (p4-r1); an adapter without it leaves the
            # association unread, which intake treats as not eligible.
            read = getattr(client, "issue_association", None)
            found = str(read(repo, number) or "").upper() if read is not None else ""
            if found:
                record["authorAssociation"] = found
        comments = forge.list_issue_comments(repo=repo, number=number)
    except _READ_ERRORS as exc:
        fail_forge(key, exc)
    for line in render_issue(record, comments, config, viewer, key=key):
        typer.echo(line)
