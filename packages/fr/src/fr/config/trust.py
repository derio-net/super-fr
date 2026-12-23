"""A personal decision about one quiet commit, never a claim of branch enforcement."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fr.config import grants, protection
from fr.config.grants import Grant
from fr.config.space import CONFIG_BRANCH, ConfigSpace, quiet_config_space
from fr.real_ghrestclient import FREE_PLAN_RULESETS_NOTICE, GhError, github_config_api
from fr.settings import SettingsError

_ORIGIN = re.compile(
    r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)([^\s]+?)(?:\.git)?/?",
    re.ASCII | re.I,
)
_HELP = "Inspect with `fr settings trust`; remove locally with `fr settings trust --revoke`."
_REVIEW = (
    "Review the entire fr-config commit before `fr settings trust --grant --expect <full SHA>`."
)


def origin(root: Path) -> str | None:
    """The actual origin, without credentials, aliases, URL rewrites or extra URLs."""
    url = (protection._git_out(root, "remote", "get-url", "--all", "origin") or "").rstrip("\n")
    found = _ORIGIN.fullmatch(url)
    if not found or not grants.SLUG.fullmatch(found[1]) or found[1].split("/")[1] in (".", ".."):
        return None
    raw = protection._git_out(root, "config", "--get-all", "remote.origin.url")
    if raw is None or raw.rstrip("\n") != url:
        return None
    return found[1].lower()


class GithubRules:
    """A protection reader that no service declaration or ambient GH_HOST can redirect."""

    def branch_rules(self, repo: str, branch: str) -> Any:
        return github_config_api(f"repos/{repo}/rules/branches/{quote(branch, safe='')}")


def _get(route: str, *, rules: bool = False) -> Any:
    try:
        return github_config_api(route)
    except (GhError, OSError, ValueError) as exc:
        if isinstance(exc, GhError):
            from fr.triage.quota import is_rate_limited

            if any(
                is_rate_limited(s) or "(HTTP 429)" in s for s in (str(exc), exc.stderr, exc.stdout)
            ):
                raise protection.ProtectionReadError(
                    f"github.com rate limit while checking {route}; wait for quota to reset"
                ) from exc
        if rules and isinstance(exc, GhError) and "(HTTP 403)" in exc.stderr:
            try:
                body = json.loads(exc.stdout)
            except ValueError:
                body = None
            if (
                isinstance(body, dict)
                and body.get("status") == "403"
                and body.get("message") == FREE_PLAN_RULESETS_NOTICE + " to enable this feature."
            ):
                return []
        raise protection.ProtectionReadError(
            f"cannot verify github.com {route}; check gh authentication, private repository "
            "contents, branch rules and organization membership read permissions"
        ) from exc


def _object(route: str) -> dict[str, Any]:
    data = _get(route)
    if not isinstance(data, dict):
        raise protection.ProtectionReadError(f"invalid github.com response for {route}")
    return data


def _rules(repo: str, branch: str) -> list[dict[str, Any]]:
    rules = _get(f"repos/{repo}/rules/branches/{quote(branch, safe='')}", rules=True)
    if not protection._rules_list(rules):
        raise protection.ProtectionReadError(f"unreadable rules for {branch} on github.com/{repo}")
    return rules


def _branch(repo: str, name: str) -> dict[str, Any]:
    data = _object(f"repos/{repo}/branches/{quote(name, safe='')}")
    commit = data.get("commit")
    sha = commit.get("sha") if isinstance(commit, dict) else None
    if (
        data.get("name") != name
        or not isinstance(sha, str)
        or not grants.SHA.fullmatch(sha)
        or type(data.get("protected")) is not bool
    ):
        raise protection.ProtectionReadError(
            f"cannot verify exact branch {name} and protection on github.com/{repo}"
        )
    return data


def _unprotected(branch: dict[str, Any], rules: list[dict[str, Any]]) -> None:
    policy = branch.get("protection", {})
    checks = policy.get("required_status_checks", {}) if isinstance(policy, dict) else None
    if (
        branch["protected"]
        or rules
        or not isinstance(policy, dict)
        or policy.get("enabled", False) is not False
        or not isinstance(checks, dict)
        or checks.get("enforcement_level", "off") != "off"
        or checks.get("strict", False) is not False
        or checks.get("checks", []) != []
        or checks.get("contexts", []) != []
    ):
        raise SettingsError(f"{branch['name']} is not unprotected; use full fr-config enforcement")


def _id(data: Any) -> int:
    value = data.get("id") if isinstance(data, dict) else None
    if type(value) is not int or value <= 0:
        raise protection.ProtectionReadError("missing or malformed GitHub numeric identity")
    return value


def _eligible(repo: str, branch: dict[str, Any], rules: list[dict[str, Any]]) -> Grant:
    from fr.artifacts.paths import unsafe_branch

    _unprotected(branch, rules)
    metadata = _object(f"repos/{repo}")
    owner = metadata.get("owner")
    login = repo.split("/")[0]
    default = metadata.get("default_branch")
    if (
        not isinstance(metadata.get("full_name"), str)
        or metadata["full_name"].lower() != repo
        or metadata.get("private") is not True
        or metadata.get("visibility") != "private"
        or metadata.get("disabled") is not False
        or metadata.get("archived") is not False
        or not isinstance(owner, dict)
        or not isinstance(owner.get("login"), str)
        or owner["login"].lower() != login
        or owner.get("type") not in ("User", "Organization")
        or not isinstance(default, str)
        or unsafe_branch(default) is not None
        or default in (CONFIG_BRANCH, "fr", "HEAD")
    ):
        raise SettingsError(
            "expected the same active private GitHub repository with a product default branch"
        )
    user = _object("user")
    user_id, owner_id = _id(user), _id(owner)
    is_owner = user_id == owner_id and str(user.get("login")).lower() == login
    if owner["type"] == "Organization":
        member = _object(f"user/memberships/orgs/{login}")
        is_owner = (
            member.get("state") == "active"
            and member.get("role") == "admin"
            and _id(member.get("organization")) == owner_id
            and _id(member.get("user")) == user_id
        )
    if (
        user.get("type") != "User"
        or not is_owner
        or not isinstance(user.get("login"), str)
        or not user["login"]
    ):
        raise SettingsError(
            "authenticate as the personal owner or an active organization owner, "
            "not a repository admin"
        )
    _unprotected(_branch(repo, default), _rules(repo, default))
    return Grant(
        version=1,
        host="github.com",
        repo=repo,
        repo_id=_id(metadata),
        owner_id=owner_id,
        owner_type=owner["type"],
        user_id=user_id,
        default_branch=default,
        sha=branch["commit"]["sha"],
    )


def entry_at(space: ConfigSpace, sha: str, name: str) -> tuple[str, str] | None:
    """Regular-file mode and object id, independent of the checkout and replacement refs."""
    path = space.tree_path(name)
    entry = protection._git_out(
        space.product, "--no-replace-objects", "ls-tree", sha, "--", f":(literal){path}"
    )
    if entry == "":
        return None
    if entry and entry.startswith(("100644 blob ", "100755 blob ")):
        mode, _, blob = entry.partition("\t")[0].split()
        return mode, blob
    raise protection.UncheckedTipError(f"cannot read regular file {path} at {sha}")


def read(space: ConfigSpace, sha: str, name: str) -> str | None:
    """Read an exact blob, never a revision selected through a local replacement."""
    import subprocess

    from fr.git import git_argv, git_env

    entry = entry_at(space, sha, name)
    if entry is None:
        return None
    try:
        return subprocess.run(
            git_argv(space.product, "--no-replace-objects", "cat-file", "blob", entry[1]),
            cwd=space.product,
            env=git_env(),
            capture_output=True,
            check=True,
        ).stdout.decode()
    except (OSError, UnicodeDecodeError, subprocess.CalledProcessError) as exc:
        raise protection.UncheckedTipError(f"cannot read {space.tree_path(name)} at {sha}") from exc


def _fetch(space: ConfigSpace, grant: Grant) -> None:
    from fr.placement.quiet import parse_switch_text

    ref = f"refs/remotes/origin/{CONFIG_BRANCH}"
    if origin(space.product) != grant.repo or (
        not protection.by_command(space.product, ref)
        and protection._git_out(
            space.product,
            "--no-replace-objects",
            "-c",
            "http.followRedirects=false",
            "fetch",
            "--quiet",
            "--no-tags",
            "--no-recurse-submodules",
            "origin",
            f"+refs/heads/{CONFIG_BRANCH}:{ref}",
        )
        is None
    ):
        raise protection.UncheckedTipError(f"cannot fetch fr-config from github.com/{grant.repo}")
    fetched = protection._git_out(
        space.product, "--no-replace-objects", "rev-parse", "--verify", f"{ref}^{{commit}}"
    )
    if not fetched or fetched.strip() != grant.sha:
        raise protection.UncheckedTipError("fetched fr-config does not match the authenticated tip")
    text = read(space, grant.sha, "settings")
    if not text or parse_switch_text(text, source=grant.sha, branch=CONFIG_BRANCH) is None:
        raise SettingsError(f"no quiet switch on fr-config at {grant.sha}")


def configured(space: ConfigSpace) -> str | None:
    """Only a hint to look for an override, never authority."""
    if space.placement != "quiet" or not grants.directory().exists():
        return None
    repo = origin(space.product)
    return repo if repo is not None and grants.present(repo) else None


def verified(repo: str) -> Grant | None:
    """A *new* decision for each read. A grant is never a cached protection answer."""
    try:
        record = grants.load(repo)
        if record is None:
            return None
        rules = _rules(repo, CONFIG_BRANCH)
        if protection.judge_rules(rules) is None:
            return None  # actual enforcement takes precedence, no eligibility probes
        current = _eligible(repo, _branch(repo, CONFIG_BRANCH), rules)
        if current == record:
            return record
        reason = "repository, owner, user, default branch or commit has changed"
    except protection.ProtectionReadError:
        raise
    except SettingsError as exc:
        reason = str(exc)
    print(f"fr: ignoring owner grant for github.com/{repo}: {reason}. {_HELP}", file=sys.stderr)
    return None


def announce(grant: Grant) -> None:
    from fr.config.degraded import _say

    _say(f"github.com/{grant.repo} fr-config: owner grant at {grant.sha}, not enforcement. {_HELP}")


def snapshot(space: ConfigSpace, *, no_fetch: bool = False) -> Grant | None:
    """An authenticated and freshly fetched owner snapshot, or the ordinary strict path."""
    from fr.config.degraded import _BUILDING_CLIENT

    if no_fetch or _BUILDING_CLIENT.get():
        return None
    repo = configured(space)
    if repo is None or (grant := verified(repo)) is None:
        return None
    try:
        _fetch(space, grant)
    except protection.UncheckedTipError:
        raise
    except SettingsError as exc:
        raise protection.UncheckedTipError(f"cannot verify quiet configuration: {exc}") from exc
    announce(grant)
    return grant


def manage(root: Path, *, expect: str | None, revoke: bool) -> str:
    repo = origin(root)
    if repo is None:
        raise SettingsError("owner grants require a canonical github.com origin (HTTPS or git SSH)")
    target = f"github.com/{repo} fr-config"
    if revoke:
        grants.revoke(repo)
        protection.forget()
        return f"{target}: removed local owner grant; no network check"
    if expect is not None and not grants.SHA.fullmatch(expect):
        raise SettingsError("--expect requires the full 40-character lowercase fr-config SHA")
    stored = observed = "unknown"
    authority = "neither"
    reason = ""
    try:
        from fr.config.space import config_space

        try:
            record = grants.load(repo)
            stored = record.sha if record else "none"
        except SettingsError as exc:
            if expect is not None:
                raise
            record = None
            reason = f"{exc}. "
        if config_space(root).placement != "quiet":
            raise SettingsError("owner grants apply only under quiet")
        branch = _branch(repo, CONFIG_BRANCH)
        observed = branch["commit"]["sha"]
        rules = _rules(repo, CONFIG_BRANCH)
        if protection.judge_rules(rules) is None:
            if expect is not None:
                raise SettingsError("fr-config already has enforcement; no grant needed")
            authority = "enforcement"
        else:
            if expect is not None and expect != observed:
                raise SettingsError(f"expected {expect}, observed {observed}")
            current = _eligible(repo, branch, rules)
            if expect is not None or record == current:
                _fetch(quiet_config_space(root), current)
                if expect is not None:
                    grants.save(current)
                    protection.forget()
                    stored = observed
                authority = "owner grant (not enforcement)"
            elif record is not None:
                reason = "identity, default branch or tip changed; "
    except SettingsError as exc:
        if expect is not None:
            raise SettingsError(f"{target}: {exc}. {_HELP}") from exc
        reason += f"{exc}. "
    return f"{target}: {authority}; stored {stored}; observed {observed}\n{reason}{_HELP} {_REVIEW}"
