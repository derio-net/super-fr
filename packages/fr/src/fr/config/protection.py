"""Executable configuration behind verified protection (spec 2026-11-19-event-driven-a-la-carte
R7, §C).

Configuration that runs commands or decides merges (`.fr/candidate-install`, `.fr/ops.yaml`,
`.fr/ci.yaml`'s `gate_checks`, `tests` and `fast_tier` (`fr.run.ci_evidence.GUARDED_CI_KEYS`),
and the keys of `.fr/triage.yaml` that run a command or decide whose PRs are trusted or
merged, `GUARDED_TRIAGE_KEYS`) is read under `quiet` and `stealth`
from a configuration branch anyone able to push to the repository could write. fr runs or
gates on it only when the forge enforces, on that exact branch, a rule requiring a pull
request with at least one approving review that a later push cannot keep (the rule dismisses
stale approvals on push, or requires the most recent push to be approved), and blocks
force-pushes and deletion.

The limit, said wherever fr claims protection: fr reads the branch's effective rules, which
do not name a ruleset's bypass actors, so a ruleset that lets someone bypass it still reads
as enforced. The operator keeps the configuration branch's bypass lists empty. And fr
trusts what the branch already held when the rule was added: a commit pushed before the
ruleset existed (the configuration branch's first commit is a direct push) was never
reviewed.

`branch_protection` asks the forge once per command (`GET repos/<repo>/rules/branches/<b>`,
the effective rules) and answers `Enforced` or `NotEnforced(reason)`. The free-plan 403
(`fr.real_ghrestclient._plan_lacks_rulesets`), a 404, an empty or partial rule list, an
unreadable reply and a forge whose adapter cannot read rules (GitLab, Gitea) are
`NotEnforced`. Any other failure (network, auth, 5xx) is neither: `ProtectionReadError`.
The answer is kept in memory until `forget()` (each `fr triage collect`, so each driver pass,
starts afresh), never on disk.

`require_protected` is enforcement only: neither an owner grant nor a profile can vouch
for a dispatch pin, a CI label write or a settings sync. Guarded content may also come
from an independently verified quiet owner snapshot (`fr.config.trust`).
fr also runs exactly what was reviewed (review p3-r2): `fetch_tip` fetches the configuration
branch from the repository whose rules were read, `read_checked` reads a file at that tip,
and `fr.config.tip.export_checked` exports the tip's `.fr/` to a private directory a program
runs from; the configuration checkout's working tree is never run.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final, TypeGuard

from fr.settings import SettingsError

if TYPE_CHECKING:
    from pathlib import Path

    from fr.config.space import ConfigSpace

_REPO: Final = "repo"
_STEALTH: Final = "stealth"

REQUIRED_RULES: Final = {
    "pull_request": "no rule requires a pull request",
    "non_fast_forward": "force-pushes are not blocked",
    "deletion": "deletion is not blocked",
}
"""The rule types an enforced branch carries, and what is said when one is missing."""

GUARDED_TRIAGE_KEYS: Final = (
    "post_merge",
    "version",
    "mirrors",
    "generated",
    "pr_authors",
    "queue",
    "exit",
    "export",
)
"""The top-level keys of `.fr/triage.yaml` that run a command (`post_merge`, the `version`
commands, `mirrors`) or decide whose PRs are trusted or how they merge (`pr_authors`, the
merge `queue`, the `generated` files whose conflicts the queue resolves by regenerating them,
the `exit` gate remap, the `export` PR the driver lands). Read from an
unprotected configuration branch, they are ignored: each one's absence is the safe default.

`approvers` is not one of them. It says who may approve a merge, and leaving it out is the weaker
side: every login with write access could approve. So fr obeys it on an unprotected branch too."""


BYPASS_LIMIT: Final = (
    "fr reads the branch's rules and cannot see bypass actors, so keep the ruleset's bypass "
    "list empty"
)
"""What fr cannot check (review p3-r3), said with every fix and every claim of protection.

A second limit sits beside it (lens review l-security-r1): fr reads the rules in force now,
not the history of the tip. Content that reached the branch before the ruleset was added
(the first commit is a direct push) is trusted as if it had been reviewed. The operator
reviews the branch's content once, when adding the ruleset."""

APPROVAL_MISSING: Final = "the pull-request rule requires no approving review"

STALE_APPROVAL: Final = (
    "the pull-request rule keeps an approval after a later push (it neither dismisses stale "
    "approvals on push nor requires the most recent push to be approved)"
)
"""Lens review l-security-r1: an approval a later push keeps lets an author merge what no
one reviewed."""


def fix_text(branch: str) -> str:
    """What to change (spec §C), with the limit of what fr checks."""
    return (
        f"protect {branch} with a ruleset requiring pull requests with at least one approving "
        "review, set to dismiss stale approvals on push or to require approval of the most "
        f"recent push (and blocking force-pushes and deletion); {BYPASS_LIMIT}; GitHub needs a "
        "public repo or a paid plan for a private one. `scripts/setup-config-app.sh "
        "<owner>/<repo>` creates this ruleset (docs/merge-protection.md)"
    )


@dataclass(frozen=True)
class Enforced:
    """The forge enforces an approved-pull-request rule on *branch* of *repo* (bypass actors
    unseen: `BYPASS_LIMIT`)."""

    repo: str
    branch: str


@dataclass(frozen=True)
class NotEnforced:
    """The forge does not, or cannot, enforce one; *reason* says which."""

    repo: str
    branch: str
    reason: str
    verified: bool = True
    """False when the rule's absence could not be established."""


Answer = Enforced | NotEnforced


class ProtectionError(SettingsError):
    """fr refuses an action on executable configuration from an unprotected branch."""


class ProtectionReadError(ProtectionError):
    """The forge's rules could not be read (network, auth, a 5xx): neither answer."""


_CACHE: dict[tuple[str, str | None, str, str], Answer] = {}
"""Answers by `(forge identity, host, repo, branch)`: one forge's answer never stands for
another's (a GitHub Enterprise host and github.com, or a glab client, with the same slug)."""


def _forge_identity(client: object) -> tuple[str, str | None]:
    """The adapter's class and host; a wrapper (triage's `ClientForge`) is seen through."""
    inner = getattr(client, "_client", None) or client
    kind = f"{type(inner).__module__}.{type(inner).__qualname__}"
    backend = getattr(inner, "backend", None)
    if isinstance(backend, str):
        kind = f"{kind}:{backend}"
    host = getattr(inner, "_host", None)
    return kind, host if isinstance(host, str) else None


_FETCHED: set[tuple[str, str]] = set()
"""`(git repo, ref)` pairs `fetch_tip` fetched this command (cleared by `forget`)."""

_SETTLED: ContextVar[Mapping[tuple[str, str], Path] | None] = ContextVar(
    "fr_config_settled_tips", default=None
)
"""The tips of the `settled` block this is in -> the checkout each was fetched in."""


def _shared_ref(repo: Path, ref: str) -> tuple[str, str]:
    """The worktrees of one repository share its remote-tracking refs."""
    from fr.artifacts.paths import _common_dir

    return str((_common_dir(repo) or repo).resolve()), ref


@contextmanager
def settled(tips: Iterable[tuple[Path, str]]) -> Iterator[None]:
    """A listing's read (spec 2026-12-batch-ready-tickets R8): each `(checkout, ref)` of *tips*
    was fetched for it, or was not to be, so nothing in this block fetches it again; every
    other check of `fetch_tip` and `trust.snapshot` holds. The rules are asked afresh inside,
    and nothing asked or fetched in the block answers for what runs after it."""
    answers, fetched = dict(_CACHE), set(_FETCHED)
    _CACHE.clear()
    _FETCHED.clear()
    token = _SETTLED.set({_shared_ref(repo, ref): repo for repo, ref in tips})
    try:
        yield
    finally:
        _SETTLED.reset(token)
        _CACHE.clear()
        _CACHE.update(answers)
        _FETCHED.clear()
        _FETCHED.update(fetched)


def is_settled(repo: Path, ref: str) -> bool:
    """Whether this is in a `settled` block that names *ref* of *repo*, fetched from the origin
    *repo* itself names (a linked worktree may have remotes of its own)."""
    fetched_in = (_SETTLED.get() or {}).get(_shared_ref(repo, ref))
    if fetched_in is None:
        return False
    urls = [_git_out(where, "remote", "get-url", "origin") for where in (repo, fetched_in)]
    return urls[0] is not None and urls[0] == urls[1]


def forget() -> None:
    """Drop every cached answer and exported tip: the next ask reads the forge (and
    fetches) again."""
    from fr.config import degraded
    from fr.config.tip import drop_exports
    from fr.triage import config_trust

    config_trust.forget()
    degraded._TIP_FILES.clear()
    degraded._LACKS.clear()
    _CACHE.clear()
    _FETCHED.clear()
    drop_exports()


def _chain(exc: BaseException) -> list[BaseException]:
    out: list[BaseException] = []
    seen: BaseException | None = exc
    while seen is not None and seen not in out:
        out.append(seen)
        seen = seen.__cause__ or seen.__context__
    return out


def _text(exc: BaseException) -> str:
    return f"{exc} {getattr(exc, 'stderr', '') or ''} {getattr(exc, 'stdout', '') or ''}"


_HTTP_404 = re.compile(r"\bHTTP 404\b")


def _classify(exc: BaseException, repo: str, branch: str) -> NotEnforced | None:
    """The enforcement answer a failed rules read implies, if defined."""
    from fr.ghclient import HostRefusedError, UnsupportedForgeOperation
    from fr.real_ghrestclient import FREE_PLAN_RULESETS_NOTICE

    chain = _chain(exc)
    if any(isinstance(e, HostRefusedError) for e in chain):
        return None
    for e in chain:
        if isinstance(e, UnsupportedForgeOperation):
            return NotEnforced(
                repo,
                branch,
                f"the {e.backend} forge adapter cannot read branch rules",
                verified=False,
            )
    for e in chain:
        text = _text(e)
        if "HTTP 403" in text and FREE_PLAN_RULESETS_NOTICE in text:
            return NotEnforced(
                repo,
                branch,
                "GitHub does not enforce rulesets on a private repository on the free plan "
                "(HTTP 403)",
            )
    for e in chain:
        if _HTTP_404.search(_text(e)):
            return NotEnforced(
                repo,
                branch,
                "the forge answered HTTP 404 for its rules (no such repository, or no access)",
                verified=False,
            )
    return None


_BAD_RULES = "the forge's rules answer is not a list of rules"


def _rules_list(reply: object) -> TypeGuard[list[dict[str, Any]]]:
    return isinstance(reply, list) and all(
        isinstance(r, dict) and isinstance(r.get("type"), str) for r in reply
    )


def _judge(reply: list[dict[str, Any]]) -> str | None:
    """Why the forge's rules are not enforced, None when they are."""
    if not reply:
        return (
            "no ruleset on this branch (classic branch protection is not read; protect it "
            "with a ruleset)"
        )
    types = {r.get("type") for r in reply}
    missing = [said for kind, said in REQUIRED_RULES.items() if kind not in types]
    if "pull_request" in types and not any(_approving(r) for r in reply):
        counted = any(_counts_an_approval(r) for r in reply)
        missing.append(STALE_APPROVAL if counted else APPROVAL_MISSING)
    return "; ".join(missing) if missing else None


def judge_rules(reply: object) -> str | None:
    """Why the effective rules *reply* (`GET repos/<repo>/rules/branches/<b>`, parsed) do not
    enforce an approved-pull-request rule, None when they do: the one check, for a caller that
    read the forge itself (`fr release protection --from-json`)."""
    return _judge(reply) if _rules_list(reply) else _BAD_RULES


def blocks_force_push(reply: object) -> bool:
    """Whether the effective rules *reply* (`GET repos/<repo>/rules/branches/<b>`, parsed) block
    force-pushes. A reply that is not a list of rules says nothing, so it does not. Bypass
    actors are unseen (`BYPASS_LIMIT`), and so is classic branch protection."""
    return _rules_list(reply) and any(r["type"] == "non_fast_forward" for r in reply)


def _counts_an_approval(rule: dict[str, Any]) -> bool:
    """A `pull_request` rule that needs at least one approving review (review p3-r3); a count
    that is not a positive integer is none."""
    if rule.get("type") != "pull_request":
        return False
    params = rule.get("parameters")
    count = params.get("required_approving_review_count") if isinstance(params, dict) else None
    return isinstance(count, int) and not isinstance(count, bool) and count >= 1


def _approving(rule: dict[str, Any]) -> bool:
    """A `pull_request` rule that needs at least one approving review which a later push
    cannot keep: `dismiss_stale_reviews_on_push` or `require_last_push_approval` is exactly
    `true` (lens review l-security-r1). Every rule the forge returns applies, so one such rule
    is enough."""
    if not _counts_an_approval(rule):
        return False
    params = rule["parameters"]
    return (
        params.get("dismiss_stale_reviews_on_push") is True
        or params.get("require_last_push_approval") is True
    )


def branch_protection(client: object, repo: str, branch: str) -> Answer:
    """Whether the forge enforces a pull-request rule on *branch* of *repo* (R7).

    *client* is any forge adapter with `branch_rules(repo=, branch=)` (a `GhClient`, or
    triage's `ClientForge`); one without it cannot read rules. Raises `ProtectionReadError`
    on a failed read, which is never cached."""
    key = (*_forge_identity(client), repo.lower(), branch)
    if key in _CACHE:
        return _CACHE[key]
    answer = _ask(client, repo, branch)
    _CACHE[key] = answer
    return answer


def _ask(client: object, repo: str, branch: str) -> Answer:
    reader = getattr(client, "branch_rules", None)
    if reader is None:
        return NotEnforced(
            repo, branch, "this forge client cannot read branch rules", verified=False
        )
    reply: Any
    try:
        reply = reader(repo=repo, branch=branch)
    except ValueError:  # the reply did not parse as JSON: an unreadable answer
        reply = None
    except Exception as exc:  # noqa: BLE001 — every backend's error, classified here
        answer = _classify(exc, repo, branch)
        if answer is None:
            raise ProtectionReadError(
                f"the rules of {branch} on {repo} could not be read: {exc}"
            ) from exc
        return answer
    if not _rules_list(reply):
        return NotEnforced(repo, branch, _BAD_RULES, verified=False)
    why = _judge(reply)
    return Enforced(repo, branch) if why is None else NotEnforced(repo, branch, why)


# --- the configuration branch of a space ------------------------------------------------


def _origin_slug(root: Path) -> str | None:
    from fr._hosts import origin_slug

    return origin_slug(root)


def _target(space: ConfigSpace) -> tuple[str, str] | NotEnforced:
    """`(repo, branch)` the forge is asked about, or why no forge can enforce it."""
    from fr.config.space import CONFIG_BRANCH, CONFIG_SUFFIX

    if space.placement == _STEALTH:
        from fr._hosts import slug_from_url
        from fr.placement.stealth import is_local, parse_ref

        assert space.tracking is not None
        ref = parse_ref(space.tracking)
        branch = f"{ref.branch}{CONFIG_SUFFIX}"
        slug = None if is_local(ref.repo) else slug_from_url(ref.repo)
        if slug is None:
            return NotEnforced(
                ref.repo, branch, "the tracking repository is a local path, which no forge protects"
            )
        return slug.removesuffix(".git"), branch
    slug = _origin_slug(space.product)
    if slug is None:
        return NotEnforced(
            str(space.product), CONFIG_BRANCH, "origin is not a forge repository fr can ask"
        )
    return slug, CONFIG_BRANCH


def config_target(space: ConfigSpace) -> tuple[str, str] | None:
    """The `(repo, branch)` holding *space*'s configuration; None when no forge holds it."""
    found = _target(space)
    return None if isinstance(found, NotEnforced) else found


def _default_client(space: ConfigSpace) -> object:
    if space.placement == _STEALTH:
        from fr.hostclient import client_for_url
        from fr.placement.stealth import parse_ref

        assert space.tracking is not None
        url = parse_ref(space.tracking).repo
        if "://" not in url and ":" in url:  # scp-like: git@host:owner/repo.git
            host, _, path = url.partition(":")
            url = f"https://{host.rpartition('@')[2]}/{path}"
        return client_for_url(url)
    from fr.hostclient import client_for

    return client_for(space.product)


def protection_of(space: ConfigSpace, client: object | None = None) -> Answer | None:
    """*space*'s configuration branch's answer; None under `repo` (nothing is asked).

    *client* is the product repo's forge client, used under quiet (where `fr-config` lives on
    the product's origin). Under stealth the branch lives in the tracking repo, possibly on
    another forge, so a given client is never asked: the tracking repo's own is built (a
    product client's answer never stands for the tracking repo's rules)."""
    if space.placement == _REPO:
        return None
    found = _target(space)
    if isinstance(found, NotEnforced):
        return found
    repo, branch = found
    from fr.config import degraded, trust

    # A legitimate profile can select another service host. That service cannot
    # attest to protection on the product origin, even for a later pin check.
    if space.placement == "quiet" and trust.origin(space.product) == repo.lower():
        from fr.config.grants import present

        reader = trust.GithubRules()
        if present(repo):
            return _ask(reader, repo, branch)
        return branch_protection(reader, repo, branch)
    if client is None or space.placement == _STEALTH:
        token = degraded._BUILDING_CLIENT.set(True)
        try:
            client = _default_client(space)
        except Exception as exc:  # noqa: BLE001 — a client fr cannot build is a failed read
            raise ProtectionReadError(
                f"the rules of {branch} on {repo} could not be read: {exc}"
            ) from exc
        finally:
            degraded._BUILDING_CLIENT.reset(token)
    return branch_protection(client, repo, branch)


def setup_notice(root: Path) -> str | None:
    """A line naming `scripts/setup-config-app.sh` when *root*'s configuration branch is
    unprotected on a forge, else None. A notice for `fr settings check`, never a problem:
    an unprotected quiet consumer is not failed by it. Anything fr cannot read says nothing."""
    try:
        from fr.config.space import config_space

        space = config_space(root)
        if space.placement == _REPO:
            return None
        found = config_target(space)
        answer = protection_of(space)
    except Exception:  # noqa: BLE001 — a notice never fails a check
        return None
    if found is None or not isinstance(answer, NotEnforced):
        return None
    repo, branch = found
    return (
        f"notice: {branch} on {repo} is not protected ({answer.reason}); "
        f"run `scripts/setup-config-app.sh {repo}` (docs/merge-protection.md)"
    )


def require_protected(space: ConfigSpace, client: object | None, what: str) -> None:
    """The one guard (R7): return when *space* is `repo`, or its configuration branch is
    enforced; otherwise refuse *what* (`ProtectionError`, or `ProtectionReadError` when the
    forge could not be read), naming the reason and the fix."""
    try:
        answer = protection_of(space, client)
    except ProtectionReadError as exc:
        raise ProtectionReadError(f"fr will not {what}: {exc}") from exc
    if answer is None or isinstance(answer, Enforced):
        return
    raise _not_protected(answer, what)


def _not_protected(answer: NotEnforced, what: str) -> ProtectionError:
    return ProtectionError(
        f"fr will not {what}: {answer.branch} on {answer.repo} is not protected "
        f"({answer.reason}); {fix_text(answer.branch)}"
    )


class UncheckedTipError(ProtectionError):
    """fr cannot tell, or cannot read, the fetched, reviewed tip of the configuration branch."""


def fetch_tip(
    space: ConfigSpace, what: str, *, no_fetch: bool = False, command: str | None = None
) -> None:
    """Fetch *space*'s configuration branch into its remote-tracking ref, once per command
    (nothing under `repo`), so a read at `at_default` is of the tip origin has now (review
    p3-r2). The repo fetched from must be the one whose protection was read (`_target`):
    under quiet the product clone's `origin`, under stealth the configuration clone's
    `origin`, which must be the tracking repo; any other refuses, as does a failed fetch
    (`UncheckedTipError`). *no_fetch* (the command's own `--no-fetch`) skips the fetch and
    says the tip may be stale."""
    if space.placement == _REPO or space.ref is None:
        return
    repo = space.product if space.placement != _STEALTH else space.checkout
    ref = f"refs/remotes/{space.ref}"
    if (str(repo), ref) in _FETCHED:
        return
    if not (repo / ".git").exists():
        again = ""
        if space.tracking is not None:
            # The ref is named, not printed: its URL may hold a token, and a masked URL names
            # another clone.
            again = (
                "; `fr isolation up --branch <branch> --stealth <ref>` makes that clone again, "
                "where <ref> is `tracking.ref` in the workspace's `.fr-isolation`"
            )
        raise UncheckedTipError(
            f"fr will not {what}: {repo} does not exist, so {space.ref} cannot be read{again}"
        )
    _check_origin(space, repo, what)
    if is_settled(repo, ref):
        return
    if no_fetch:
        import sys

        print(
            f"fr: --no-fetch: {what} reads the last fetched {space.ref}, which may be stale",
            file=sys.stderr,
        )
    else:
        from fr.config import degraded

        _fetch(repo, space.ref.removeprefix("origin/"), ref, what, command)
        _FETCHED.add((str(repo), ref))
        degraded._TIP_FILES.clear()
        degraded._LACKS.clear()


def _check_origin(space: ConfigSpace, repo: Path, what: str) -> None:
    """*repo*'s `origin` is the repository whose rules were read, or `UncheckedTipError`:
    under quiet its `owner/repo` is the checked one (`_target` reads the product's origin);
    under stealth the configuration clone's origin is the tracking repo itself (the same URL,
    or the same host and `owner/repo`), which is the repo `_target` asked about."""
    found = _target(space)
    if isinstance(found, NotEnforced):  # no forge protects it: never fetch it
        raise _not_protected(found, what)
    checked, _ = found
    url = (_git_out(repo, "remote", "get-url", "origin") or "").strip()
    if space.placement == _STEALTH:
        from fr.placement.stealth import _same_repo, parse_ref

        assert space.tracking is not None
        tracking = parse_ref(space.tracking).repo
        same = bool(url) and (
            _same_repo(url, tracking)
            or (
                _host(url) is not None
                and (_host(url), _slug(url)) == (_host(tracking), _slug(tracking))
            )
        )
    else:
        slug = _origin_slug(repo)
        same = slug is not None and slug.removesuffix(".git").lower() == checked.lower()
    if same:
        return
    from fr._hosts import redact_url

    raise UncheckedTipError(
        f"fr will not {what}: the origin of {repo} ({redact_url(url) or 'none'}) is not the "
        f"repository whose protection fr read ({checked}), so its tip proves nothing; point "
        f"origin back at {checked} (`git -C {repo} remote set-url origin <url>`)"
    )


def _host(url: str) -> str | None:
    from fr._hosts import _REMOTE_HOST_RE

    m = _REMOTE_HOST_RE.match(url.strip())
    return m.group(1).lower() if m else None


def _slug(url: str) -> str | None:
    from fr._hosts import slug_from_url

    slug = slug_from_url(url)
    return slug.removesuffix(".git").lower() if slug else None


def _fetch(repo: Path, branch: str, ref: str, what: str, command: str | None) -> None:
    from fr.placement.quiet import _default_network

    done = _default_network(repo)(
        ["git", "fetch", "--quiet", "--no-tags", "origin", f"+refs/heads/{branch}:{ref}"]
    )
    if done.returncode != 0:
        from fr.debt.render import redact

        remedy = f"; `{command} --no-fetch` reads the last fetched tip" if command else ""
        raise UncheckedTipError(
            f"fr will not {what}: cannot fetch {branch} from origin "
            f"({redact((done.stderr or 'git fetch failed').strip())}), so fr cannot tell which tip "
            f"was reviewed; check the remote (`git -C {repo} remote -v`){remedy}"
        )


def _git_out(where: Path, *args: str) -> str | None:
    from fr.git import GitUnavailableError, git_answer

    try:
        done = git_answer(where, *args)
    except GitUnavailableError:
        return None
    return done.stdout if done.returncode == 0 else None


def read_checked(
    space: ConfigSpace,
    client: object | None,
    name: str,
    what: str,
    *,
    guarded: Callable[[str], bool] = lambda text: True,
    guard_absence: bool = False,
    no_fetch: bool = False,
    command: str | None = None,
) -> str | None:
    """Configuration file *name* as the freshly fetched, reviewed tip has it (review p3-r2,
    decision p3-execute-the-exported-tip), never the configuration checkout's working tree:
    under `repo`, `at_default` as before. Under quiet and stealth the branch is fetched
    (`fetch_tip`) and, when the text is there and *guarded* says it holds something
    guarded, `require_protected` must pass. None: absent at the tip."""
    from fr.config import trust

    if space.placement == _REPO:
        return space.at_default(name)
    if no_fetch and trust.configured(space):
        require_protected(space, client, what)
    grant = trust.snapshot(space, no_fetch=no_fetch)
    if grant is not None:
        return trust.read(space, grant.sha, name)
    fetch_tip(space, what, no_fetch=no_fetch, command=command)
    text = space.at_default(name)
    if (text is None and guard_absence) or (text is not None and guarded(text)):
        require_protected(space, client, what)
    return text


def refusal_at(root: Path, client: object | None, what: str) -> str | None:
    """Guard collected triage actions at *root*. A local grant alone is not evidence
    for the selected values: they must still be this pass's exact authorized config."""
    from fr.config.space import config_space

    try:
        from fr.config import trust
        from fr.triage.config_trust import require_current

        space = config_space(root)
        grant = trust.snapshot(space)
        require_current(space, grant)
        if grant is None:
            require_protected(space, client, what)
    except SettingsError as exc:
        return str(exc)
    return None


# --- `.fr/triage.yaml`'s guarded keys --------------------------------------------------


def guarded_present(data: object) -> list[str]:
    """The `GUARDED_TRIAGE_KEYS` *data* (a parsed `.fr/triage.yaml`) sets."""
    if not isinstance(data, dict):
        return []
    return [k for k in GUARDED_TRIAGE_KEYS if k in data]


def without_guarded(data: object) -> object:
    """*data* with every guarded key removed (a non-mapping is returned as it is)."""
    if not isinstance(data, dict):
        return data
    return {k: v for k, v in data.items() if k not in GUARDED_TRIAGE_KEYS}


def ignored_line(keys: list[str], answer: NotEnforced, where: str) -> str:
    """The one line a reader says when it ignores *keys* of *where*."""
    return (
        f"ignoring {', '.join(keys)} in {where}: {answer.branch} on {answer.repo} is not "
        f"protected ({answer.reason}); {fix_text(answer.branch)}"
    )
