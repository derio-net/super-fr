"""A change to an existing configuration branch goes through a pull request (spec
2026-11-19-event-driven-a-la-carte §B; plan decision p2-config-changes-by-pr).

fr creates `fr-config` (stealth: `<branch>-config`) directly, at the migration and at
`fr settings init`. Every later change is reviewed, as a change to repo configuration is
under `repo`: fr commits it on a branch `fr-config-change/<slug>` cut from the
configuration branch's tip, pushes that branch, and opens a pull request into the
configuration branch through the forge client. Under stealth the pull request goes to the
TRACKING repo, never the target. The legacy copy (R6) is not written then: once the pull
request merges, the next fr read brings it in step (`fr.placement.quiet._read`).

With the configuration app (spec 2026-12-09-quiet-cutover R21-R23) fr does not open the
pull request: it pushes the same change as `fr-config-proposal/<kind>-<hash>` and
dispatches the workflow `fr-config-change.yml`, which copies that tree onto
`fr-config-change/<kind>-<hash>` and opens the pull request as the app, so the operator can
approve it. fr never holds the app's key. A repo without the workflow or the repository
variable `FR_CONFIG_APP_ID` keeps the path above, under the operator's own credential.

The branch names the change's kind and the content's hash (`fr-config-change/<kind>-<hash>`),
so a retry of the same change reuses its branch. A change whose pull request is already
open is not proposed again (its URL is the answer), and one whose pull request was closed
unmerged refuses once, naming it, until the operator asks for it again with
`fr migrate artifacts --yes --repropose` (`FR_CONFIG_REPROPOSE=1`; review p4-r12).
"""

from __future__ import annotations

import hashlib
import os
import subprocess
import sys
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from fr._hosts import without_url_creds
from fr.git import git_env
from fr.settings import SettingsError

if TYPE_CHECKING:
    from fr.ghclient import GhClient

CHANGE_PREFIX: Final = "fr-config-change/"
"""The branch prefix of a pending configuration change (spec §B)."""

PROPOSAL_PREFIX: Final = "fr-config-proposal/"
"""The branch fr pushes for the configuration app to copy (R21)."""


@dataclass(frozen=True)
class Proposed:
    """A change fr proposed as a branch and handed to the configuration app: the workflow
    opens the pull request, so there is no URL yet (R21)."""

    branch: str
    pending: bool = False
    """fr dispatched this proposal earlier and the proposal branch is still at the commit it
    named, with no pull request from its change branch: the workflow run is still going, or
    it failed (review p6-r1)."""

    def __str__(self) -> str:
        if not self.pending:
            return f"`{self.branch}`, whose pull request the configuration app opens"
        head = f"{CHANGE_PREFIX}{self.branch.removeprefix(PROPOSAL_PREFIX)}"
        return (
            f"`{self.branch}`, sent to the configuration app earlier; no pull request from "
            f"`{head}` exists yet. If the repo's fr-config-change workflow run for it failed, "
            "fix what it names and send it again with `fr migrate artifacts --yes "
            f"--repropose` ({REPROPOSE_ENV}=1 for any other command)"
        )


Opened = str | Proposed
"""What `open_change` answers: the pull request's URL, or the proposal handed to the app."""

_TIMEOUT_S: Final = 60

OpenPr = Callable[[Path, str, str, str, str, str], str]
"""(product checkout, remote URL, head branch, base branch, title, body) -> the pull
request's URL."""


REPROPOSE_ENV: Final = "FR_CONFIG_REPROPOSE"
"""Set (by `fr migrate artifacts --repropose`): propose a change again although its pull
request was closed unmerged."""


def change_kind(rel: str) -> str:
    """The kind a change to *rel* names: its path below `.fr/`, `/` as `-`, without the
    suffix (`settings`, `models`, `workflows-mine`)."""
    from fr.config.space import SPACE_DIR

    below = rel.rsplit(f"{SPACE_DIR}/", 1)[-1]
    stem = below.rsplit(".", 1)[0] if "." in below.rsplit("/", 1)[-1] else below
    # lowercase ASCII letters, digits and hyphens: the app's workflow takes no other name
    kind = "".join(
        c if (c.isascii() and c.isalnum()) or c == "-" else "-"
        for c in stem.replace("/", "-").lower()
    )
    kind = "-".join(part for part in kind.split("-") if part)
    return kind.strip("-") or "config"


def change_branch(rel: str, text: str) -> str:
    """`fr-config-change/<kind>-<hash>`: the kind of *rel* and a hash of the path and the
    bytes (review p4-r12)."""
    digest = hashlib.sha256(f"{rel}\0{text}".encode()).hexdigest()[:10]
    return f"{CHANGE_PREFIX}{change_kind(rel)}-{digest}"


def describe(result: Opened) -> str:
    """How a caller says what `open_change` did: `opened <url>`, or `proposed <branch>...`
    for a change handed to the configuration app."""
    return f"proposed {result}" if isinstance(result, Proposed) else f"opened {result}"


def _forge_open_pr(product: Path, remote: str, head: str, base: str, title: str, body: str) -> str:
    """The default `OpenPr`: the forge client for *remote*, reusing an open pull
    request whose head *head* lives in the target repo itself (`open_pr_in_repo`, never a
    fork's same-named branch) and that merges into *base* (lens review l-security-r4, the
    same tests `_earlier_proposal` makes). One into another base refuses."""
    from fr._hosts import redact_url, slug_from_url
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS, client_for_remote

    slug = slug_from_url(remote) if "://" in remote or "@" in remote else None
    if not slug:
        raise SettingsError(
            f"fr cannot open a pull request on {redact_url(remote)}: it is no forge URL. The "
            f"change is pushed as `{head}`; open a pull request from it into `{base}` yourself"
        )
    refused: tuple[type[Exception], ...] = (*FORGE_ERRORS, UnsupportedForgeOperation)
    try:
        client = client_for_remote(remote, product)
        slug = slug.removesuffix(".git")
        found = client.open_pr_in_repo(slug, head)
        if found is not None:
            into = str(client.pr_view(slug, int(found["number"])).get("base_ref", ""))
            if into != base:
                raise SettingsError(
                    f"an open pull request from `{head}` ({found['url']}) merges into "
                    f"`{into}`, not `{base}`: close it, then run the command again"
                )
            return str(found["url"])
        made = client.create_pr(slug, head=head, base=base, title=title, body=body, draft=False)
    except refused as e:
        raise SettingsError(
            f"fr pushed `{head}` but the forge refused the pull request into `{base}` "
            f"({str(e).strip()}); open it yourself"
        ) from e
    return str(made["url"])


open_pr: OpenPr = _forge_open_pr
"""The forge seam (tests replace it; nothing here calls a forge in a test)."""

PrsForHead = Callable[[Path, str, str], list[dict[str, object]]]
"""(product checkout, remote URL, head branch) -> the pull requests from that head, any state, as
`{state: OPEN | CLOSED | MERGED, url, same_repo, base, head_oid}` records. `same_repo` is
True only when the head lives in the target repo itself (never a fork carrying the same
branch name); `base` is the branch the pull request merges into."""


def _forge_prs_for_head(product: Path, remote: str, head: str) -> list[dict[str, object]]:
    """The default `PrsForHead` (security review of p4-r12): `list_prs_by_head`, keeping
    only the pull requests whose head is in the target repo (`isCrossRepository` False,
    the same test `open_pr_in_repo` makes by head-repo full name), each read with `pr_view`
    for its base and head commit. A forge whose adapter cannot list them
    (`UnsupportedForgeOperation`) answers none (the change is then proposed, and `open_pr`
    still reuses an open pull request); any other forge error refuses (lens review
    l-errors-r3): "no earlier pull request" would re-propose one the operator closed."""
    from fr._hosts import slug_from_url
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS, client_for_remote

    slug = slug_from_url(remote) if "://" in remote or "@" in remote else None
    if not slug:
        return []
    slug = slug.removesuffix(".git")
    try:
        client = client_for_remote(remote, product)
        out: list[dict[str, object]] = []
        for pr in client.list_prs_by_head(slug, head):
            if pr.get("isCrossRepository") is not False:
                continue  # a fork's head, or one fr cannot place: never trusted
            view = client.pr_view(slug, int(pr["number"]))
            out.append(
                {
                    "state": str(pr.get("state", "")),
                    "url": str(pr.get("url", "")),
                    "same_repo": True,
                    "base": str(view.get("base_ref", "")),
                    "head_oid": str(view.get("head_oid", "")),
                }
            )
        return out
    except UnsupportedForgeOperation:
        return []
    except FORGE_ERRORS as e:
        raise SettingsError(
            f"fr cannot read the earlier pull requests from `{head}` ({str(e).strip()}), so "
            "it cannot tell whether this change was proposed and closed before; nothing was "
            "changed. Run the command again once the forge answers"
        ) from e


prs_for_head: PrsForHead = _forge_prs_for_head
"""The forge seam for earlier proposals (tests replace it)."""


def proven_change(
    cwd: Path, tip: str, base_sha: str, rel: str, *, executable: bool = False
) -> str | None:
    """The text of *rel* at the fetched commit *tip* when *tip* is exactly one change of
    *rel* made on *base_sha* or on one of its ancestors: a single parent reachable from
    *base_sha*, no other path differing from it, *rel* a regular file of the expected mode.
    None otherwise. Only an open pull request's reuse reads it (review D(i) of D28): a
    change proposed before the configuration branch moved stays the same pull request,
    and anything more than that one file never counts as fr's change."""
    from fr.git import GitUnavailableError, git_answer

    def ask(*args: str) -> str | None:
        try:
            done = git_answer(cwd, *args)
        except GitUnavailableError:
            return None
        return done.stdout if done.returncode == 0 else None

    parents = (ask("rev-list", "--parents", "-n", "1", tip) or "").split()
    if len(parents) != 2:  # noqa: PLR2004 — the commit and its one parent
        return None
    parent = parents[1]
    if ask("merge-base", "--is-ancestor", parent, base_sha) is None:
        return None
    changed = ask("diff-tree", "-r", "--no-renames", "--name-only", "--no-commit-id", parent, tip)
    if changed is None or changed.split("\n")[:-1] != [rel]:
        return None
    listed = (ask("ls-tree", tip, "--", rel) or "").split(maxsplit=2)
    if listed[:2] != ["100755" if executable else "100644", "blob"]:
        return None
    return ask("show", f"{tip}:{rel}")


def _earlier_proposal(
    cwd: Path,
    product: Path,
    remote: str,
    head: str,
    base: str,
    rel: str,
    base_sha: str,
    text: str,
    *,
    executable: bool = False,
) -> str | None:
    """The URL of an earlier OPEN pull request to reuse, or None (propose). A pull request
    counts only when its head is in the target repo and it merges into *base*; an open one
    also only when origin's *head* is exactly *rel* = *text* on the base or an ancestor of
    it (`proven_change`). One closed unmerged refuses, naming it and how to propose it
    again. Any other is ignored."""
    if os.environ.get(REPROPOSE_ENV):
        return None
    trusted = [
        pr
        for pr in prs_for_head(product, remote, head)
        if pr.get("same_repo") is True and str(pr.get("base", "")) == base
    ]
    opened = any(str(pr.get("state", "")).upper() == "OPEN" for pr in trusted)
    tip = _remote_tip(cwd, head) if opened else None
    for pr in trusted:
        if (
            str(pr.get("state", "")).upper() == "OPEN"
            and tip is not None
            and proven_change(cwd, tip, base_sha, rel, executable=executable) == text
        ):
            return str(pr.get("url", ""))
    for pr in trusted:
        if str(pr.get("state", "")).upper() == "CLOSED":
            raise SettingsError(
                f"the change to {rel} was proposed in {pr.get('url', '')} and that pull "
                "request was closed unmerged, so fr does not propose it again on every "
                "command. Reopen it, or propose it again with `fr migrate artifacts --yes "
                f"--repropose` ({REPROPOSE_ENV}=1 for any other command)"
            )
    return None


ForgeFor = Callable[[Path, str], "tuple[GhClient, str] | None"]
"""(product checkout, remote URL) -> (the forge client, the repository's slug), or None
when *remote* is no forge URL (a local path): the seam through which the app is looked for
and dispatched (tests replace it)."""


def _forge_for(product: Path, remote: str) -> tuple[GhClient, str] | None:
    from fr._hosts import slug_from_url
    from fr.hostclient import client_for_remote

    slug = slug_from_url(remote) if "://" in remote or "@" in remote else None
    if not slug:
        return None
    return client_for_remote(remote, product), slug.removesuffix(".git")


forge_for: ForgeFor = _forge_for

_DEGRADED_SAID: list[bool] = []


def reset_said() -> None:
    """Forget that the degraded notice was printed (the tests' seam)."""
    _DEGRADED_SAID.clear()


def _say_degraded() -> None:
    if _DEGRADED_SAID:
        return
    _DEGRADED_SAID.append(True)
    print(
        "fr: this repo has no configuration app (its default branch lacks "
        "fr-config-change.yml, or the variable FR_CONFIG_APP_ID is unset), so fr opens the "
        "pull request under your own credential and executable configuration stays "
        "degraded until a second reviewer approves it; see docs/merge-protection.md and "
        "scripts/setup-config-app.sh",
        file=sys.stderr,
    )


def _app_client(product: Path, remote: str) -> tuple[GhClient, str] | None:
    """The forge client and slug when the configuration app serves *remote*, else None."""
    from fr.config.app import app_available
    from fr.hostclient import FORGE_ERRORS

    try:
        found = forge_for(product, remote)
        if found is not None and app_available(*found):
            return found
    except FORGE_ERRORS:
        return None
    return None


def _timed(argv: list[str], **kw: Any) -> subprocess.CompletedProcess[str]:
    """`subprocess.run(argv, timeout=_TIMEOUT_S)`, a timeout refused as a `SettingsError`
    that says nothing was changed (lens review l-errors-r4), never a traceback."""
    try:
        done = subprocess.run(
            argv, capture_output=True, text=True, timeout=_TIMEOUT_S, check=False, **kw
        )
        done.stderr = without_url_creds(done.stderr or "")
        return done
    except subprocess.TimeoutExpired as e:
        shown = " ".join(a for a in argv if not a.startswith("safe.directory="))
        raise SettingsError(
            f"`{shown}` timed out after {_TIMEOUT_S}s; the configuration branch was not "
            "changed: check the remote, then run the command again"
        ) from e


def _run(cwd: Path, *args: str, env: dict[str, str] | None = None, stdin: str | None = None) -> str:
    from fr.git import git_argv

    done = _timed(
        git_argv(cwd, *args),
        cwd=cwd,
        env=git_env({"GIT_TERMINAL_PROMPT": "0"}, env),
        input=stdin,
    )
    if done.returncode != 0:
        raise SettingsError(
            f"`git {' '.join(args)}` failed: {(done.stderr or done.stdout).strip()}"
        )
    return done.stdout.strip()


def _commit_on(
    cwd: Path, base_sha: str, rel: str, text: str, message: str, *, executable: bool = False
) -> str:
    """A commit whose parent is *base_sha* and whose tree is *base_sha*'s with *rel* =
    *text*, made with plumbing in a private index: no working tree is touched."""
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _run(cwd, "read-tree", base_sha, env=env)
        blob = _run(cwd, "hash-object", "-w", "--stdin", stdin=text)
        mode = "100755" if executable else "100644"
        _run(cwd, "update-index", "--add", "--cacheinfo", f"{mode},{blob},{rel}", env=env)
        tree = _run(cwd, "write-tree", env=env)
        return _run(cwd, "commit-tree", tree, "-p", base_sha, "-F", "-", stdin=message)


def pr_policy(product: Path) -> str:
    """`git.pr` of the product checkout's settings (`auto` | `ask`): the same setting `fr
    pr create` honours, read where the run is (under stealth, the target's workspace).
    Under stealth it is the tracking file's own value, never the forced `ask`: these PRs
    are on the tracking repo, not the target (alacarte R8)."""
    from fr.settings import load_settings

    eff = load_settings(product)
    return str(eff.config_pr if eff.config_pr is not None else eff.settings.git.pr)


def _approve(product: Path, head: str, request_head: str) -> Path | None:
    """Under `git.pr: ask`, the operator's verified approval for the pull request from
    *head*, exactly as `fr pr create` asks (`fr.git_policy.ask.require_approval`, recorded
    in the run's own journal); the git dir whose request `consume` clears after the PR is
    open. None under `auto`. A missing approval refuses BEFORE anything is pushed."""
    if pr_policy(product) != "ask":
        return None
    from fr.commands.push_cmd import approval_journal
    from fr.git_policy import ask

    git_dir = Path(_run(product, "rev-parse", "--absolute-git-dir"))
    try:
        ask.require_approval(
            product,
            kind="pr",
            branch=head,
            head=request_head,
            journal=approval_journal(product),
            git_dir=git_dir,
            still_current=True,
        )
    except ask.AskRefusedError as e:
        raise SettingsError(
            f"git.pr: ask: the configuration change's pull request from `{head}` waits for "
            f"the operator ({e}). Nothing was pushed; run the same command again once it is "
            "approved"
        ) from e
    return git_dir


def open_change(
    cwd: Path,
    *,
    product: Path,
    remote: str,
    base_branch: str,
    base_ref: str,
    rel: str,
    text: str,
    message: str,
    executable: bool = False,
    head: str | None = None,
) -> Opened:
    """Propose *rel* = *text* on *base_branch* (its last fetched tip *base_ref* in the
    clone *cwd*): commit it on `change_branch(rel, text)`, push that branch to origin
    (plain, never forced; a branch already holding the same change is reused), and open
    a pull request into *base_branch*. Returns the pull request's URL, or, when the repo has
    the configuration app, a `Proposed`: the change is pushed as `fr-config-proposal/...`
    and the app's workflow is dispatched to open the pull request (R21). *product* is the
    checkout whose `git.pr` applies (decision p2-config-pr-honours-git-pr): under `ask`
    the operator's approval comes first, as for `fr pr create`, and nothing is pushed
    without it. *head* names the change branch instead of `change_branch(rel, text)` (a
    caller whose change keeps one pull request across texts it treats as the same)."""
    base_sha = _run(cwd, "rev-parse", "--verify", f"{base_ref}^{{commit}}")
    head = head or change_branch(rel, text)
    # Every commit fr pushes here is fr-written: the template seam renders its subject and
    # adds the `Fr-Commit` trailer (idempotent, so a caller that already rendered is fine).
    from fr.config.space import CONFIG_BRANCH
    from fr.git_policy.templates import fr_message

    message = fr_message(product, message)
    commit = _commit_on(cwd, base_sha, rel, text, message, executable=executable)
    expect = (base_sha, _run(cwd, "rev-parse", f"{commit}^{{tree}}"))
    earlier = _earlier_proposal(
        cwd, product, remote, head, base_branch, rel, base_sha, text, executable=executable
    )
    if earlier:
        return earlier
    proposal = f"{PROPOSAL_PREFIX}{head.removeprefix(CHANGE_PREFIX)}"
    app = _app_client(product, remote) if base_branch == CONFIG_BRANCH else None
    if app is None:
        if base_branch == CONFIG_BRANCH:
            _say_degraded()
    elif _sent(cwd, proposal):
        return Proposed(proposal, pending=not _has_pr(product, remote, head, base_branch))
    approved = _approve(product, head, f"{base_sha[:12]}+{head.rsplit('-', 1)[-1]}")
    target = head if app is None else proposal
    pushed = _timed(
        ["git", "push", "--quiet", "origin", f"{commit}:refs/heads/{target}"],
        cwd=cwd,
        env=git_env({"GIT_TERMINAL_PROMPT": "0"}),
    )
    tip = commit
    if pushed.returncode != 0:
        # A branch of that name is already there. It is fr's only when it is exactly the
        # change fr builds: the base's child with the whole expected tree. Anything else
        # (another file, another parent) is someone else's content, and the app would open
        # it as fr's request (finding p6-sec-1).
        held = _remote_tip(cwd, target)
        # the commit checked is the commit dispatched: no second read between (p6-r2)
        if held is None or not _holds_tip(cwd, held, expect):
            why = (
                f"`{target}` already exists and is not the change fr built (its parent and "
                "tree differ); nothing was forced or sent: delete that branch or change the "
                "file again"
                if held is not None
                else "Nothing was forced; the configuration branch is unchanged"
            )
            raise SettingsError(
                f"origin refused the push of `{target}`: "
                f"{(pushed.stderr or pushed.stdout or 'git push failed').strip()}. {why}"
            )
        tip = held
    if app is not None:
        _dispatch(cwd, app, proposal, tip)
        if approved is not None:
            from fr.git_policy import ask

            ask.consume(approved, "pr", head)
        return Proposed(proposal)
    subject = message.splitlines()[0] if message.strip() else f"chore(fr): change {rel}"
    body = (
        f"fr proposes this change to `{rel}` on `{base_branch}` (spec "
        "2026-11-19-event-driven-a-la-carte §B: every change to repo configuration after "
        "its creation is reviewed). Once it merges, the next fr command brings the copy "
        "older fr reads in step."
    )
    url = open_pr(product, remote, head, base_branch, subject, body)
    if approved is not None:
        from fr.git_policy import ask

        ask.consume(approved, "pr", head)
    return url


_SENT_FILE: Final = "fr-config-dispatched"
"""A note in the clone's git dir, one proposal branch per line, of each workflow run the
forge accepted (never pushed, and no ref: a ref would read as product history to
`quiet._check_config_refs`): a retry after a refused run has no line and dispatches again."""


def _sent_path(cwd: Path) -> Path:
    path = Path(_run(cwd, "rev-parse", "--git-path", _SENT_FILE))
    return path if path.is_absolute() else cwd / path


def _sent(cwd: Path, proposal: str) -> bool:
    """The forge accepted the dispatch for the commit *proposal* holds on origin now (the
    note names the commit fr verified): sending it again would open nothing new. Another
    commit on that branch is not noted, so it is checked again. `--repropose` sends it
    again."""
    if os.environ.get(REPROPOSE_ENV):
        return False
    tip = _remote_tip(cwd, proposal)
    try:
        lines = _sent_path(cwd).read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    return tip is not None and f"{proposal} {tip}" in lines


def _dispatch(cwd: Path, app: tuple[GhClient, str], proposal: str, commit: str) -> None:
    """Ask the forge to run the app's workflow on *proposal*. A refusal says so and leaves
    the proposal branch for the retry."""
    from fr.config.app import WORKFLOW_FILE
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS

    errors: tuple[type[Exception], ...] = (UnsupportedForgeOperation, *FORGE_ERRORS)
    client, slug = app
    try:
        client.dispatch_workflow(
            slug, WORKFLOW_FILE, inputs={"proposal": proposal, "commit": commit}
        )
    except errors as e:
        raise SettingsError(
            f"fr pushed `{proposal}` but the forge refused the workflow run of "
            f"{WORKFLOW_FILE} ({str(e).strip()}). The proposal branch stays: run the same "
            "command again to dispatch it"
        ) from e
    with _sent_path(cwd).open("a", encoding="utf-8") as noted:
        noted.write(f"{proposal} {commit}\n")


def _remote_tip(cwd: Path, head: str) -> str | None:
    """The commit origin's *head* is at now, fetched, or None when there is none."""
    fetched = _timed(
        ["git", "-C", str(cwd), "fetch", "--quiet", "--no-tags", "origin", f"refs/heads/{head}"],
        env=git_env({"GIT_TERMINAL_PROMPT": "0"}),
    )
    if fetched.returncode != 0:
        return None
    shown = subprocess.run(
        ["git", "-C", str(cwd), "rev-parse", "--verify", "FETCH_HEAD^{commit}"],
        env=git_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    return shown.stdout.strip() if shown.returncode == 0 else None


def _has_pr(product: Path, remote: str, head: str, base: str) -> bool:
    """A pull request from *head* (in the target repo) into *base* exists, in any state."""
    return any(
        pr.get("same_repo") is True and str(pr.get("base", "")) == base
        for pr in prs_for_head(product, remote, head)
    )


def _holds_tip(cwd: Path, tip: str, expect: tuple[str, str]) -> bool:
    """The fetched commit *tip* is exactly the change fr builds: a commit whose only parent
    is the base *expect*[0] and whose whole tree is *expect*[1]."""
    parents = subprocess.run(
        ["git", "-C", str(cwd), "rev-list", "--parents", "-n", "1", tip],
        env=git_env(),
        capture_output=True,
        text=True,
        check=False,
    ).stdout.split()
    tree = subprocess.run(
        ["git", "-C", str(cwd), "rev-parse", f"{tip}^{{tree}}"],
        env=git_env(),
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    return parents[1:] == [expect[0]] and tree == expect[1]
