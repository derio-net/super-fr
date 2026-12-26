"""`fr debt` — what a repo owes, as one report (spec 2026-10-11-debt-engine, R1, R25).

`fr debt` itself is read-only, which is why `debt` is in
`fr.artifacts.trigger.READ_ONLY_COMMANDS`: it writes no registered artifact.
Exit 0 on a report, 2 on a usage error (a bad `.fr/debt.yaml` or `--stale-days`).

`fr debt issue` and `fr debt archive-pr` (R9-R12) are the weekly job's two forge
writes. Both preview unless `--yes`, and both write only to the repository the
origin remote names (`archive_followups.owed_identity`), never one a committed
file names.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, Any

import typer

from fr.artifacts.layout import layout_for
from fr.commands.common import resolve_repo_root
from fr.debt.render import BOT_LOGINS  # the one definition, shared with `fr triage`
from fr.forge_body import replace_hidden  # one predicate, shared with `read_failure`
from fr.git import git_env

if TYPE_CHECKING:
    from fr.archive import MergeEvidence
    from fr.debt.engine import DebtForge
    from fr.debt.model import DebtReport
    from fr.ghclient import GhClient

debt_app = typer.Typer(
    help="What this repo owes: acceptance, plans and owed actions (read-only).",
    invoke_without_command=True,
    no_args_is_help=False,
)


CONFIG_ERROR_LIMIT = 2000
"""A `DebtConfigError` is fr's own text and ends in the commands that fix it."""


def _now() -> datetime:
    """The clock, one seam for tests."""
    return datetime.now(UTC)


def _forge(root: Path) -> tuple[DebtForge | None, str]:
    """The repo's forge adapter and, when there is none, the reason why. Reads are never
    gated (R9): `forge.issues: off` stops `fr debt issue` writing, not this report reading.
    A repo that declares no tracker (`tracking: none`) has no issues to read."""
    from fr.settings import TRACKING_NONE, tracking_none

    if tracking_none(root, lenient=True):
        return None, TRACKING_NONE
    try:
        from fr import _hosts
        from fr.commands.archive_cmd import _make_gh_client
        from fr.debt.forge import ClientDebtForge

        slug = _hosts.origin_slug(root)
        if not slug:
            return None, "no origin remote to name the repository"
        return ClientDebtForge(_make_gh_client(), cwd=root, repo=slug), ""
    except Exception as e:
        return None, f"forge adapter unavailable ({type(e).__name__}: {e})"


def _identity(root: Path) -> str:
    """`owner/repo` of the origin remote, or a refusal (exit 1) saying why."""
    from fr.archive_followups import owed_identity

    slug, why = owed_identity(root, allow_nested=True)
    if slug is None:
        typer.echo(f"error: {_clean(why, 300)}", err=True)
        raise typer.Exit(1)
    return slug


def _client(root: Path) -> GhClient:
    """The forge adapter for this checkout (one seam for tests)."""
    from fr.hostclient import client_for

    return client_for(root)


def _compute(
    root: Path,
    client: GhClient,
    slug: str,
    stale_days: int | None,
    *,
    evidence: MergeEvidence | None = None,
) -> DebtReport:
    from fr.debt.engine import compute
    from fr.debt.forge import ClientDebtForge

    forge = ClientDebtForge(client, cwd=root, repo=slug)
    return compute(
        root,
        forge=forge,
        now=_now(),
        stale_days=stale_days,
        evidence=evidence,
        fetch=evidence is None,
    )


def _quiet_evidence(root: Path) -> MergeEvidence | None:
    """Fetch once, after the forge and URL guards but before checking the merged matrix."""
    from fr.archive import merge_evidence
    from fr.archive_followups import configured_origin
    from fr.artifacts.paths import QUIET, outside_repo

    if outside_repo(root) != QUIET:
        return None
    slug, why = configured_origin(root, allow_nested=True)
    if slug is None:
        typer.echo(f"error: {_clean(why, 300)}", err=True)
        raise typer.Exit(1)
    return merge_evidence(root, fetch=True)


def _warn(msg: str) -> None:
    """A CI annotation: visible in the run, never a failure by itself."""
    typer.echo(f"::warning::{msg}")


@debt_app.callback()
def debt(
    ctx: typer.Context,
    json_out: Annotated[bool, typer.Option("--json", help="Print the report as JSON.")] = False,
    stale_days: Annotated[
        int | None,
        typer.Option("--stale-days", help="Days without activity before a plan is stale."),
    ] = None,
    offline: Annotated[
        bool, typer.Option("--offline", help="Do not touch the forge or the network.")
    ] = False,
) -> None:
    """Print the debt report (text, or JSON with --json)."""
    if ctx.invoked_subcommand is not None:
        return
    from fr.debt import render
    from fr.debt.engine import DebtConfigError, compute

    root = resolve_repo_root()
    try:
        forge, why = (None, "offline") if offline else _forge(root)
        report = compute(
            root, forge=forge, now=_now(), stale_days=stale_days, fetch=not offline, forge_why=why
        )
    except DebtConfigError as e:
        typer.echo(f"error: {_clean(e, CONFIG_ERROR_LIMIT)}", err=True)
        raise typer.Exit(2) from e
    typer.echo(report.model_dump_json(indent=2) if json_out else render.text(report))


ISSUE_LIMIT = 200


def _title(slug: str) -> str:
    return f"{slug.rsplit('/', 1)[-1]}: Technical debt"


def _is_zero(report: DebtReport) -> bool:
    """Zero debt that is also KNOWN: an unreadable source is never read as clean."""
    unreadable = any(v.state == "unavailable" for v in report.sources.values())
    return report.debt_total() == 0 and report.acceptance.available and not unreadable


@debt_app.command("issue")
def issue_cmd(
    yes: Annotated[bool, typer.Option("--yes", help="Write to the forge (else preview).")] = False,
    stale_days: Annotated[int | None, typer.Option("--stale-days")] = None,
) -> None:
    """Keep the one open `<repo>: Technical debt` issue current (R9-R11)."""
    from fr.debt import render
    from fr.debt.engine import DebtConfigError
    from fr.ghclient import ListingCapped, UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS
    from fr.services import ServicesError
    from fr.settings import forge_block

    root = resolve_repo_root()
    if yes:
        from fr.placement.stealth import refuse_forge_writes
        from fr.settings import SettingsError

        try:
            refuse_forge_writes(root, "`fr debt issue --yes`")  # R24, review p4-r5
        except SettingsError as e:
            typer.echo(f"error: {e}", err=True)
            raise typer.Exit(2) from e
    try:
        off = forge_block(root, "issues")
        comments_off = forge_block(root, "comments")
        evidence = _quiet_evidence(root) if off is None else None
        if evidence is not None:
            # The same fetch can advance fr-config. A newly disabled write
            # must stop here too, before issue lookup or a closing comment.
            off = forge_block(root, "issues")
            comments_off = comments_off or forge_block(root, "comments")
    except ServicesError as e:
        typer.echo(f"error: nothing written — {_clean(e, 300)}", err=True)
        raise typer.Exit(2) from e
    if off is not None:
        # R9: the leftover debt stays in the repo's own files; `fr debt` still reports it.
        typer.echo(f"skipped: no debt issue is written — {off}")
        return
    slug = _identity(root)
    title = _title(slug)
    try:
        client = _client(root)
        report = _compute(root, client, slug, stale_days, evidence=evidence)
        for source, status in report.sources.items():  # R8: the reason a body never carries
            if status.state == "unavailable":
                typer.echo(f"unavailable: {source}: {_clean(status.why, 300)}", err=True)
        capped = False
        try:
            found = client.list_open_issues_with_body(
                slug, search=(render.MARKER, LEGACY_MARKER), limit=ISSUE_LIMIT
            )
        except ListingCapped as e:
            found, capped = e.issues, True
            _warn(f"partial: only the first {e.limit} open issues were scanned for the debt issue")
        found = _trusted(client, found, root, slug)
        zero = _is_zero(report)
        body = render.markdown(report)
        number = _number(found[0]) if found else None
        if len(found) > 1:
            others = ", ".join(f"#{_number(i)}" for i in found[1:])
            _warn(f"several debt issues are open; using the oldest (#{number}); also {others}")
        if number is None and zero:
            typer.echo("No technical debt, and no open debt issue: nothing to do.")
            return
        if number is None and capped:
            typer.echo(
                "error: the issue listing was capped, so an existing debt issue may be unseen; "
                "refusing to open a duplicate",
                err=True,
            )
            raise typer.Exit(1)
        if zero and number is not None:
            from fr.ghclient import require_closable

            require_closable(client, slug, number)
        verb = "close" if zero else "create" if number is None else "refresh"
        typer.echo(f"{verb}: {title}" + (f" (#{number})" if number is not None else ""))
        if not yes:
            typer.echo("(preview; re-run with --yes to write)")
            typer.echo(body)
            return
        if number is None:
            typer.echo(
                _clean(client.create_issue(slug, title=title, body=body, labels=frozenset()), 300)
            )
        elif zero and comments_off is not None:
            # R9: no comment under `forge.comments: off`; the close is a bare state change
            client.edit_issue_state(slug, number, state="CLOSED", reason="completed")
        elif zero:
            client.close_issue(
                slug, number, "No technical debt as of this run; closing. `fr debt` has the report."
            )
        else:
            client.edit_issue(slug, number, title=title, body=body)
    except DebtConfigError as e:
        typer.echo(f"error: {_clean(e, CONFIG_ERROR_LIMIT)}", err=True)
        raise typer.Exit(2) from e
    except UnsupportedForgeOperation as e:
        typer.echo(f"error: this forge cannot do `{_clean(e.op)}` ({_clean(e)})", err=True)
        raise typer.Exit(1) from e
    except FORGE_ERRORS as e:
        typer.echo(f"error: the forge refused: {_clean(e, 300)}", err=True)
        raise typer.Exit(1) from e


LEGACY_MARKER = "<!-- fr-acceptance-digest -->"


def _clean(value: object, limit: int = 120) -> str:
    """A forge-returned string made safe to echo: no control characters."""
    from fr.debt.render import redact

    return replace_hidden(redact(str(value)), "?")[:limit]


def _login(issue: dict[str, Any]) -> str:
    a = issue.get("author")
    return str(a.get("login") or "") if isinstance(a, dict) else str(a or "")


def _trusted(
    client: GhClient, found: list[dict[str, Any]], root: Path, slug: str
) -> list[dict[str, Any]]:
    """The marker-bearing issues fr may edit, rename or close: written by the viewer, by
    the workflow's own bot or by a login of the repo's `pr_authors` (its reviewed
    `.fr/triage.yaml`, `trusted_accounts`), compared by account type (`logins.matches`). A
    marker anyone can paste selects nothing by itself; any other match is named and left
    alone."""
    from fr.triage.config_trust import trusted_accounts
    from fr.triage.logins import matches, record_is_bot

    viewer = ""
    try:
        viewer = client.authenticated_login()
    except Exception as e:  # any failure: trust the bot accounts and pr_authors only
        import os

        # In Actions, the workflow's GITHUB_TOKEN may not read `/user` (403): the
        # viewer is then the workflow bot, which BOT_LOGINS already trusts.
        text = str(e).lower()
        if not (
            os.environ.get("GITHUB_ACTIONS") == "true"
            and ("403" in text or "resource not accessible" in text)
        ):
            _warn(
                f"cannot tell who the viewer is ({_clean(type(e).__name__)}); trusting the "
                "bots and pr_authors only"
            )
    accounts, unread = trusted_accounts(client, slug, root, viewer)
    if unread is not None:
        _warn(_clean(unread, CONFIG_ERROR_LIMIT))  # whole: its end says what follows from it
    allowed = BOT_LOGINS | accounts
    out = []
    for i in found:
        if not _marked(i):
            continue
        author = i.get("author")
        if matches(_login(i), record_is_bot(author) if isinstance(author, dict) else None, allowed):
            out.append(i)
        else:
            _warn(
                f"ignoring issue #{_clean(i.get('number'))} by {_clean(_login(i))}: it carries "
                "the debt marker but was not written by this account, a pr_authors login or "
                "the workflow's bot"
            )
    return out


def _marked(issue: dict[str, Any]) -> bool:
    """The marker stands on a line of its own, so an issue merely quoting it
    (a bug report about the digest) is never taken for the debt issue."""
    from fr.debt import render

    lines = {ln.strip() for ln in str(issue.get("body") or "").splitlines()}
    return render.MARKER in lines or LEGACY_MARKER in lines


def _number(issue: dict[str, Any]) -> int:
    """An issue number that is plain ASCII digits, or a refusal (argv safety)."""
    n = str(issue.get("number", ""))
    if not (n.isascii() and n.isdigit()):
        typer.echo(f"error: the forge returned an unusable issue number {_clean(n)!r}", err=True)
        raise typer.Exit(1)
    return int(n)


PUSH_REMEDY = "The token cannot push; set FR_DEBT_TOKEN to a token with contents:write."
REFUSAL_REMEDIES = (
    "enable Settings > Actions > General > 'Allow GitHub Actions to create and approve "
    "pull requests', or set the FR_DEBT_TOKEN secret to a token that may open pull requests"
)


def _git(
    root: Path,
    *args: str,
    check: bool = True,
    env: dict[str, str] | None = None,
    secret: str = "",
) -> str:
    import subprocess

    done = subprocess.run(
        ["git", "-C", str(root), *args],
        capture_output=True,
        text=True,
        check=False,
        env=git_env(source=env),
    )
    if check and done.returncode != 0:
        said = (done.stderr or done.stdout).strip()
        if secret:
            said = said.replace(secret, "***")
        raise RuntimeError(f"git {args[0]} failed: {said}")
    return done.stdout.strip()


# Each forge's own token variable, and the user name its token authenticates as over HTTPS.
_FORGE_TOKEN_ENV = {"github": "GH_TOKEN", "gitlab": "GITLAB_TOKEN", "gitea": "GITEA_TOKEN"}
_FORGE_GIT_USER = {"github": "x-access-token", "gitlab": "oauth2", "gitea": "oauth2"}


_SAAS_HOST = {"github": "github.com", "gitlab": "gitlab.com"}


def _forge_host(root: Path, forge: str) -> str | None:
    """The forge host fr resolved for this checkout, the only host a token may go to
    (l-security-r2): a declared `forge.host`, else origin's own host when the forge TYPE
    was declared (a self-hosted instance the operator named), else the backend's SaaS
    domain. A type guessed from an unrecognised origin is no vouching for that origin."""
    from fr.services.resolve import resolve_forge

    svc = resolve_forge(root, lenient=True)
    if svc.host and (
        svc.host_source in ("declared", "legacy") or svc.source in ("declared", "legacy")
    ):
        return svc.host
    return _SAAS_HOST.get(forge)


def _ci_server_hosts() -> list[tuple[str, int | None]]:
    """The `(hostname, port)` of the CI server this job runs on, when it runs in CI:
    GitLab's `CI_SERVER_HOST` (with `CI_SERVER_PORT`), and the host of
    `GITHUB_SERVER_URL` (GitHub and Gitea Actions) or `GITEA_SERVER_URL`. That server
    is the forge, so its own host may receive the token even when `forge:` is not
    declared (R12, R13)."""
    import os
    from urllib.parse import urlsplit

    hosts: list[tuple[str, int | None]] = []
    gl = os.environ.get("CI_SERVER_HOST", "").strip()
    if gl:
        port = os.environ.get("CI_SERVER_PORT", "").strip()
        hosts.append((gl.lower(), int(port) if port.isdigit() else None))
    for var in ("GITHUB_SERVER_URL", "GITEA_SERVER_URL"):
        raw = os.environ.get(var, "").strip()
        if not raw:
            continue
        try:
            parts = urlsplit(raw)
            if parts.hostname:
                hosts.append((parts.hostname.lower(), parts.port))
        except ValueError:
            continue
    return hosts


def _is_ci_server(hostname: str, port: int | None) -> bool:
    """Same hostname; the port is compared only when both sides name one."""
    return any(
        h == hostname.lower() and (p is None or port is None or p == port)
        for h, p in _ci_server_hosts()
    )


def _remote_auth(root: Path) -> tuple[str, dict[str, str] | None, str]:
    """What the two remote git calls of `archive-pr` run against (R11): `(remote, env,
    token)`. With a token (FR_DEBT_TOKEN, else the forge's own variable) the remote is
    origin's URL with its user-info stripped and the credential rides in the environment
    as an `http.<url>.extraheader`, so it is in no argv and in no `.git/config`. Without
    one, for a non-HTTP origin, or for an origin on neither the forge's host nor the host
    of the CI server the job runs on, it is plain `origin` and no environment."""
    import base64
    import os
    import sys
    from urllib.parse import urlsplit, urlunsplit

    from fr._hosts import detect_backend

    forge = detect_backend(root)
    token = (
        os.environ.get("FR_DEBT_TOKEN", "").strip()
        or os.environ.get(_FORGE_TOKEN_ENV[forge], "").strip()
    )
    if not token:
        return "origin", None, ""
    parts = urlsplit(_git(root, "remote", "get-url", "origin"))
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return "origin", None, ""
    expected = _forge_host(root, forge)
    on_forge = expected is not None and parts.hostname.lower() == expected.lower()
    if not on_forge and not _is_ci_server(parts.hostname, parts.port):
        print(
            f"warning: origin's host {_clean(parts.hostname)!r} is not the {forge} host "
            f"{_clean(expected or 'unknown')!r}; pushing without the token",
            file=sys.stderr,
        )
        return "origin", None, ""
    host = parts.hostname if ":" not in parts.hostname else f"[{parts.hostname}]"
    netloc = host + (f":{parts.port}" if parts.port else "")
    url = urlunsplit((parts.scheme, netloc, parts.path, parts.query, ""))
    basic = base64.b64encode(f"{_FORGE_GIT_USER[forge]}:{token}".encode()).decode()
    env = dict(os.environ)
    n = int(env.get("GIT_CONFIG_COUNT", "0") or 0)
    key = f"http.{url}.extraheader"
    # The empty value first resets the multi-valued list: a header actions/checkout
    # persisted in .git/config would otherwise ride along with ours, and GitHub refuses
    # two Authorization headers ("Duplicate header", l-errors-r2).
    env["GIT_CONFIG_COUNT"] = str(n + 2)
    env[f"GIT_CONFIG_KEY_{n}"] = key
    env[f"GIT_CONFIG_VALUE_{n}"] = ""
    env[f"GIT_CONFIG_KEY_{n + 1}"] = key
    env[f"GIT_CONFIG_VALUE_{n + 1}"] = f"AUTHORIZATION: basic {basic}"
    return url, env, token


def _held(root: Path, name: str) -> list[str]:
    """R19's reason lines for a plan the Test Plan hold keeps, else []."""
    from fr.archive import outcome_hold
    from fr.parser import PlanSchemaError, parse

    rel = Path(layout_for(root).rel("plan", name))
    try:
        return outcome_hold(root, parse(root / rel), rel)
    except PlanSchemaError, OSError, ValueError, KeyError, TypeError:
        # A plan fr cannot read has no hold to report here; `fr archive` itself
        # then refuses it and the sweep lists it as not archived.
        return []


def _archive_one(root: Path, name: str, env: dict[str, str]) -> tuple[bool, str]:
    """`fr archive <plan-dir>` as a subprocess; (ok, last stderr/stdout line)."""
    import subprocess

    from fr.safe_spawn import fr_argv, safe_fr_env

    done = subprocess.run(
        fr_argv("archive", layout_for(root).rel("plan", name)),
        cwd=root,
        env=safe_fr_env(env),
        capture_output=True,
        text=True,
        check=False,
    )
    text = (done.stderr or done.stdout or "").strip()
    return done.returncode == 0, (text.splitlines() or [""])[-1]


@debt_app.command("archive-pr")
def archive_pr_cmd(
    yes: Annotated[
        bool, typer.Option("--yes", help="Push and open the PR (else preview).")
    ] = False,
    stale_days: Annotated[int | None, typer.Option("--stale-days")] = None,
) -> None:
    """Open or refresh the one draft PR archiving long-merged plans under repo; under
    quiet and stealth nothing is archived by PR, so it skips (R12)."""
    import os

    from fr.archive import merge_evidence
    from fr.debt import sweep as sw
    from fr.debt.engine import DebtConfigError
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS

    root = resolve_repo_root()
    from fr.artifacts.paths import outside_repo

    if (placement := outside_repo(root)) is not None:
        # The weekly job runs this on every repo: under quiet and stealth an archive moves
        # nothing (merged status is recorded on the artifact branch by the close-out, R8,
        # R25), so there is no sweep to push and no PR to open. A no-op, not a refusal.
        typer.echo(
            f"skipped: nothing to archive by pull request under placement {placement}: a "
            "merged feature is recorded on the artifact branch when it closes out"
        )
        return
    slug = _identity(root)
    token = os.environ.get("FR_DEBT_TOKEN", "").strip()
    if token:
        # The forge writes below (PR, owed issues) act with the dedicated token.
        os.environ["GH_TOKEN"] = token
        os.environ["GITLAB_TOKEN"] = token
    try:
        client = _client(root)
        report = _compute(root, client, slug, stale_days)
    except DebtConfigError as e:
        typer.echo(f"error: {_clean(e, CONFIG_ERROR_LIMIT)}", err=True)
        raise typer.Exit(2) from e
    except FORGE_ERRORS as e:
        typer.echo(f"error: the forge refused: {_clean(e, 300)}", err=True)
        raise typer.Exit(1) from e
    chosen = sw.select(report)
    if not chosen:
        typer.echo(
            f"No plan has been merged and unarchived for more than {report.stale_days} days."
        )
        return
    result = sw.Sweep()
    for plan in chosen:
        why = _held(root, plan.name)
        if why:
            result.held.append((plan, why))
        else:
            result.archived.append(plan)
    for plan, why in result.held:
        typer.echo(f"{sw.HELD_REASON}: {plan.name}")
        for line in why[1:]:
            typer.echo(line)
    if not result.archived:
        typer.echo("Every selected plan is held; nothing to archive.")
        return
    typer.echo("archive: " + ", ".join(p.name for p in result.archived))
    if not yes:
        typer.echo("(preview; re-run with --yes to push the branch and open the draft PR)")
        return

    if _git(root, "status", "--porcelain", "--untracked-files=no") or _git(
        root, "status", "--porcelain", "--untracked-files=all", "--", "docs"
    ):
        typer.echo("error: the checkout has uncommitted changes; refusing to sweep", err=True)
        raise typer.Exit(1)
    ev = merge_evidence(root, fetch=False)
    if ev.ref is None or not sw.SAFE_REF.match(ev.ref.ref):
        typer.echo(f"error: the default branch is unknown ({_clean(ev.ref_error, 300)})", err=True)
        raise typer.Exit(1)
    start = _git(root, "rev-parse", "--verify", "--end-of-options", f"{ev.ref.ref}^{{commit}}")
    came_from = _git(root, "rev-parse", "--abbrev-ref", "HEAD")
    if came_from == "HEAD":
        came_from = _git(root, "rev-parse", "HEAD")
    base = ev.ref.ref.split("/", 1)[-1]
    entered = False
    try:
        _git(root, "switch", "-C", sw.BRANCH, start)
        entered = True
        env = dict(os.environ)
        landed: list[Any] = []
        for plan, _ in [(p, None) for p in result.archived]:
            ok, last = _archive_one(root, plan.name, env)
            if ok:
                landed.append(plan)
            else:
                result.failed.append((plan, last))
        result.archived = landed
        for plan, last in result.failed:
            typer.echo(f"not archived: {plan.name}: {_clean(last, 300)}")
        _git(root, "add", "-A", "--", "docs")
        if not result.archived or not _git(root, "diff", "--cached", "--name-only"):
            typer.echo("Nothing was archived; no branch pushed.")
            return
        _commit(root)
        try:  # R6 (push-settings-gate): whether a PR exists decides what may ask
            existing = client.open_pr_in_repo(slug, sw.BRANCH)
        except FORGE_ERRORS as e:
            _warn(f"cannot read {slug}'s PRs: {_clean(e, 300)}; nothing pushed")
            return
        if not _approve_sweep(root, open_pr=existing is None):
            return
        try:
            _push(root)
        except RuntimeError as e:
            _warn(f"could not push {sw.BRANCH}: {_clean(e, 300)}. {PUSH_REMEDY}")
            return
        _open_or_refresh(
            root, client, slug, base, result, report.stale_days, bool(token), existing=existing
        )
    except typer.Exit:  # a click Exit is a RuntimeError: the gate's exit 2 stays 2
        raise
    except RuntimeError as e:
        typer.echo(f"error: {_clean(e, 300)}", err=True)
        raise typer.Exit(1) from e
    except UnsupportedForgeOperation as e:
        _warn(
            f"this forge cannot do `{e.op}`; the branch {sw.BRANCH} is pushed, open the PR by hand"
        )
    except FORGE_ERRORS as e:
        detail = _clean(" ".join(str(e).split()), 300)
        if _is_pr_permission_refusal(str(e)):
            _warn(
                f"the forge refused to open the archive PR: {detail}. "
                f"Remedies: {REFUSAL_REMEDIES}. The branch {sw.BRANCH} is pushed."
            )
        else:
            _warn(
                f"the forge failed to open the archive PR (forge error): {detail}. "
                f"The branch {sw.BRANCH} is pushed."
            )
    finally:
        if entered:
            _leave(root, came_from)


def _is_pr_permission_refusal(message: str) -> bool:
    """GitHub's refusal when Actions may not create PRs (403 / "not permitted to
    create or approve pull requests"): the only error the remedies fit."""
    m = message.lower()
    return "not permitted to create" in m or "403" in m


def _leave(root: Path, came_from: str) -> None:
    """Back to where the run started, discarding what a failed sweep left staged
    or untracked under docs/ (the tree was verified clean on entry), and saying so
    when the switch back fails."""
    detached = re.fullmatch(r"[0-9a-f]{40}", came_from) is not None
    _git(root, "reset", "-q", "--hard", check=False)
    _git(root, "clean", "-fdq", "--", "docs", check=False)
    try:
        _git(root, "switch", *(["--detach"] if detached else []), came_from)
    except RuntimeError as e:
        _warn(f"could not switch back to {_clean(came_from)}: {_clean(e, 200)}")


def _commit(root: Path) -> None:
    ident: list[str] = []
    if not _git(root, "config", "user.email", check=False):
        ident = ["-c", "user.name=fr-debt", "-c", "user.email=fr-debt@users.noreply.invalid"]
    from fr.git_policy.templates import fr_message

    message = fr_message(root, "chore(fr): archive merged plans (debt sweep)")
    _git(root, *ident, "commit", "-q", "-m", message)


def _approve_sweep(root: Path, *, open_pr: bool) -> bool:
    """Whether the sweep may push its branch and, when *open_pr*, open its PR (spec
    2026-11-30-push-settings-gate R6). Under `ask` it asks on the terminal; with none it
    says why and returns False, so the scheduled job stays green (exit 0). A declined
    question or an unreadable settings file exits 2."""
    from fr.debt import sweep as sw
    from fr.git_policy.writer import RemoteWrite, RemoteWriteRefused, gate_for
    from fr.settings import SettingsError

    writes = [RemoteWrite("push", sw.BRANCH)]
    if open_pr:
        writes.append(RemoteWrite("pr", sw.BRANCH))
    try:
        gate = gate_for(root, on_no_terminal="skip")
        skipped = gate.approve(writes)
    except (RemoteWriteRefused, SettingsError) as e:
        typer.echo(f"error: {_clean(e, 300)}", err=True)
        raise typer.Exit(2) from e
    if skipped is None:
        return True
    asking = " (or ".join(dict.fromkeys(f"{w.setting}: ask" for w in writes if gate.asks(w)))
    typer.echo(
        f"fr debt: {asking}{')' if ' (or ' in asking else ''}: the sweep pushes and opens "
        "nothing unattended; run fr debt archive-pr --yes at a terminal"
    )
    return False


def _push(root: Path) -> None:
    """Force-push the bot-owned branch, leased on what the remote holds NOW."""
    from fr.debt import sweep as sw

    ref = f"refs/heads/{sw.BRANCH}"
    remote, env, token = _remote_auth(root)
    held = _git(root, "ls-remote", "--heads", remote, ref, env=env, secret=token)
    expect = held.split()[0] if held else ""
    _git(
        root,
        "push",
        f"--force-with-lease={ref}:{expect}",
        remote,
        f"{sw.BRANCH}:{ref}",
        env=env,
        secret=token,
    )


def _request_ci(root: Path, client: GhClient, number: object) -> None:
    """R8 (spec 2026-11-29-run-state-ci-cost): the sweep's PR, opened outside any run, is
    labelled at creation, and asked again at each refresh, so its CI runs. A failed request
    warns, naming `fr pr request-ci`: no CI witness follows (review p3-r6). The PR stays open."""
    from fr.ci_request import request_at_call_site

    if isinstance(number, int) and not isinstance(number, bool):
        request_at_call_site(
            root,
            lambda line: typer.echo(f"fr debt: {line}", err=True),
            pr=number,
            client=client,
            witness=False,
        )


def _open_or_refresh(
    root: Path,
    client: GhClient,
    slug: str,
    base: str,
    result: Any,
    stale_days: int,
    own_token: bool,
    *,
    existing: dict[str, Any] | None,
) -> None:
    from fr.debt import sweep as sw

    body = sw.pr_body(result, stale_days=stale_days, own_token=own_token)
    # *existing* is the open PR whose head is in THIS repo (`open_pr_in_repo`, read before
    # the push): only it is ever refreshed; a fork's PR on the same head name never is.
    if existing is None:
        made = client.create_pr(
            slug, head=sw.BRANCH, base=base, title=sw.PR_TITLE, body=body, draft=True
        )
        typer.echo(f"opened draft PR: {_clean(made.get('url') or made.get('number'), 300)}")
        _request_ci(root, client, made.get("number"))
        return
    number = existing.get("number")
    text = str(number)
    if not (text.isascii() and text.isdigit()):
        raise RuntimeError(f"the forge returned an unusable PR number {_clean(text)!r}")
    client.edit_pr(slug, int(text), body=body)
    typer.echo(f"refreshed draft PR #{int(text)}")
    _request_ci(root, client, int(text))
