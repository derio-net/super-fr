#!/usr/bin/env python3
"""Print the quiet history ruleset offline or audit it with read-only GitHub requests.

See docs/fr-writer-trust.md. Exit 0: verified; 1: policy gap or extra constraints;
2: invalid invocation or evidence unavailable. There is deliberately no apply mode.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from fnmatch import fnmatchcase
from typing import Any

REPO = re.compile(
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?/(?!\.{1,2}$)[A-Za-z0-9_.-]{1,100}"
)
REF = {"include": ["refs/heads/fr"], "exclude": []}
FLOOR = {"deletion", "non_fast_forward"}
PROPOSAL = {
    "name": "protect-fr-history",
    "target": "branch",
    "enforcement": "active",
    "conditions": {"ref_name": REF},
    "rules": [{"type": kind} for kind in sorted(FLOOR)],
    "bypass_actors": [],
}


class EvidenceError(Exception):
    """Evidence missing or contradictory. Only local diagnostic text is safe to show."""


class HiddenBypassError(EvidenceError):
    """A second independent floor can prove protection despite this omission."""


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise EvidenceError("duplicate field in GitHub evidence")
    return obj


def _get(repo: str, path: str, *, pages: bool = False) -> Any:
    args = ["gh", "api", "--hostname", "github.com", "--method", "GET"]
    if pages:
        args.extend(["--paginate", "--slurp"])
    try:
        response = subprocess.run(
            [*args, f"repos/{repo}/{path}"], capture_output=True, timeout=30, check=True
        )
        return json.loads(response.stdout, object_pairs_hook=_unique_object)
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError) as error:
        raise EvidenceError(f"cannot read {path}; check gh, access and the fr branch") from error


def _kind(rule: Any) -> str:
    kind = rule.get("type") if isinstance(rule, dict) else None
    if not isinstance(kind, str) or not re.fullmatch(r"[a-z][a-z0-9_]*", kind):
        raise EvidenceError("malformed rule type")
    return kind


def _effective(repo: str, protected: bool) -> tuple[dict[int, set[str]], set[str]]:
    pages = _get(repo, "rules/branches/fr", pages=True)
    if not isinstance(pages, list) or not pages:
        raise EvidenceError("missing effective rules pages")
    repo = repo.lower()
    owner = repo.partition("/")[0]
    local: dict[int, set[str]] = {}
    owners: dict[int, tuple[str, str]] = {}
    extra: set[str] = set()
    for page in pages:
        if not isinstance(page, list):
            raise EvidenceError("malformed effective rules page")
        if page and not protected:
            raise EvidenceError("fr is marked unprotected despite effective rules")
        for rule in page:
            kind = _kind(rule)
            rid = rule.get("ruleset_id")
            scope = rule.get("ruleset_source_type")
            source = rule.get("ruleset_source")
            if (
                type(rid) is not int
                or rid <= 0
                or not isinstance(source, str)
                or not source
                or scope not in ("Repository", "Organization", "Enterprise")
            ):
                raise EvidenceError("missing or malformed effective ruleset identity")
            source = source.lower()
            if scope == "Organization" and source != owner:
                raise EvidenceError("effective rules name a different organization")
            identity = (scope, source)
            if owners.setdefault(rid, identity) != identity:
                raise EvidenceError(f"conflicting sources for ruleset {rid}")
            if kind not in FLOOR:
                extra.add(kind)
            if scope == "Repository":
                if source != repo:
                    raise EvidenceError("effective rules name a different repository")
                local.setdefault(rid, set()).add(kind)
    return local, extra


def _matches_fr(patterns: list[str]) -> bool:
    # A definite match settles the whole list, regardless of selector order.
    # A glob can explain an effective rule but never proves the dedicated floor.
    for pattern in patterns:
        glob = pattern.removeprefix("refs/heads/").removeprefix("**/")
        if pattern == "~ALL" or fnmatchcase("fr", glob):
            return True
    if "~DEFAULT_BRANCH" in patterns:
        raise EvidenceError("cannot confirm a default-branch condition on fr")
    return False


def _valid_bypass_actor(actor: Any) -> bool:
    if not isinstance(actor, dict):
        return False
    kind = actor.get("actor_type")
    if not isinstance(kind, str) or not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", kind):
        return False
    if actor.get("bypass_mode", "always") not in ("always", "pull_request", "exempt"):
        return False
    actor_id = actor.get("actor_id")
    # These bypasses identify a class of actors, not an individual team, app or role.
    if kind in ("DeployKey", "OrganizationAdmin", "EnterpriseOwner") and actor_id is None:
        return True
    return type(actor_id) is int and actor_id > 0


def _candidate(repo: str, rid: int, effective: set[str]) -> str | None:
    """A reason this pair is insufficient, or None for a proven floor."""
    detail = _get(repo, f"rulesets/{rid}")
    if (
        not isinstance(detail, dict)
        or type(detail.get("id")) is not int
        or detail["id"] != rid
        or detail.get("source_type") != "Repository"
        or not isinstance(detail.get("source"), str)
        or detail["source"].lower() != repo.lower()
        or detail.get("target") != "branch"
        or detail.get("enforcement") != "active"
        or not isinstance(detail.get("rules"), list)
        or {_kind(rule) for rule in detail["rules"]} != effective
    ):
        raise EvidenceError(f"ruleset {rid} detail contradicts the effective rules")
    conditions = detail.get("conditions")
    ref = conditions.get("ref_name") if isinstance(conditions, dict) else None
    if (
        not isinstance(ref, dict)
        or any(
            not isinstance(ref.get(key), list) or not all(isinstance(s, str) for s in ref[key])
            for key in REF
        )
        or not ref["include"]
    ):
        raise EvidenceError(f"ruleset {rid} has incomplete branch conditions")
    if "bypass_actors" in detail:
        actors = detail["bypass_actors"]
        if not isinstance(actors, list) or not all(_valid_bypass_actor(a) for a in actors):
            raise EvidenceError(f"ruleset {rid} has malformed bypass actors")
    if ref != REF:
        if not _matches_fr(ref["include"]) or _matches_fr(ref["exclude"]):
            raise EvidenceError(f"ruleset {rid} branch conditions contradict effective rules")
        return f"ruleset {rid} is not dedicated to refs/heads/fr"
    if "bypass_actors" not in detail:
        raise HiddenBypassError(f"ruleset {rid} bypass actors unavailable")
    if detail["bypass_actors"]:
        return f"ruleset {rid} has bypass actors"
    return None


def audit(repo: str) -> tuple[int, str]:
    branch = _get(repo, "branches/fr")
    protection = branch.get("protection") if isinstance(branch, dict) else None
    if (
        not isinstance(protection, dict)
        or branch.get("name") != "fr"
        or type(branch.get("protected")) is not bool
        or type(protection.get("enabled")) is not bool
    ):
        raise EvidenceError("missing fr branch or classic protection evidence")
    local, extra = _effective(repo, branch["protected"])
    if not branch["protected"] and protection["enabled"]:
        raise EvidenceError("fr is marked unprotected despite active protection")
    constraints = ["classic protection"] if protection["enabled"] else []
    if extra:
        constraints.append("extra effective rules: " + ", ".join(sorted(extra)))
    suffix = "; check direct writes: " + "; ".join(constraints) if constraints else ""
    gaps = []
    hidden = None
    verified = None
    for rid, types in local.items():
        if not FLOOR <= types:
            continue
        try:
            gap = _candidate(repo, rid, types)
        except HiddenBypassError as error:
            hidden = str(error)
            continue
        if gap is None:
            verified = rid
        else:
            gaps.append(gap)
    if verified is not None:
        return int(bool(constraints)), f"history floor verified by ruleset {verified}{suffix}"
    if hidden:
        raise EvidenceError(hidden + suffix)
    return 1, ("; ".join(gaps) or "no repository ruleset supplies both history rules") + suffix


def main(args: list[str]) -> int:
    if args == ["--proposal"]:
        print(json.dumps(PROPOSAL, indent=2))
        return 0
    if len(args) != 1 or not REPO.fullmatch(args[0]):
        print("usage: check-fr-history.py OWNER/REPO | --proposal", file=sys.stderr)
        return 2
    try:
        code, reason = audit(args[0])
    except EvidenceError as error:
        print(f"unknown: {error}", file=sys.stderr)
        return 2
    print(reason)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
