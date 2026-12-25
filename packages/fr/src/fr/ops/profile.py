"""Whether this process runs inside an ops profile (spec 2026-10-22-fr-ops R6).

`fr ops status` runs anywhere and only warns outside one; `apply`, `attest`,
`prove` and `seal` refuse, printing `refusal_route`. Container evidence is the shared helper
`fr.isolation.where.container_evidence` (also the edit gate's notion), injectable
for tests.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterable, Mapping
from pathlib import Path
from typing import Any

from fr.artifacts.layout import repo_rel
from fr.isolation.where import container_evidence

PROFILE_ENV = "FR_PROFILE"


class ProfilesUnreadError(Exception):
    """The declared profiles could not be read, so which are ops profiles is unknown: never
    "none is" (gh#2204)."""


def declared_profiles(repo_root: Path) -> dict[str, Any]:
    """The profiles `.fr/profiles.yaml` declares; a failed read is `ProfilesUnreadError`."""
    from fr.isolation.types import profiles_config

    try:
        return dict((profiles_config(repo_root) or {}).get("profiles") or {})
    except Exception as exc:  # noqa: BLE001 — whatever failed, the declaration is unread
        raise ProfilesUnreadError(f"the ops profiles cannot be read ({exc})") from exc


def ops_profiles(repo_root: Path) -> list[str]:
    """Names of the profiles declared `ops: true`; `ProfilesUnreadError` when unread."""
    return [
        name
        for name, entry in declared_profiles(repo_root).items()
        if isinstance(entry, dict) and entry.get("ops") is True
    ]


def gates_problem(entry: object) -> str | None:
    """Why an ops profile's `gates:` is malformed (gates-and-queue R29f), or None: absent, or
    a list of `ops-pre` / `ops-post[@<env>]` names."""
    from fr.gates import POST_MERGE_OPS_GATE, PRE_MERGE_GATE, GateInstance, gate_of

    if not isinstance(entry, dict) or "gates" not in entry:
        return None
    gates = entry["gates"]
    if not isinstance(gates, list) or not gates:
        return f"`gates:` must be a non-empty list of gate names, got {gates!r}"
    for name in gates:
        if name == PRE_MERGE_GATE:
            continue
        try:
            GateInstance.parse(str(name))
        except ValueError:
            return f"`gates:` names {name!r}, not ops-pre or ops-post[@<env>]"
        if gate_of(str(name)) != POST_MERGE_OPS_GATE:
            return f"`gates:` names {name!r}, not ops-pre or ops-post[@<env>]"
    return None


def serves(gates: Iterable[object], gate: str) -> bool:
    """Whether a profile's *gates* serve *gate* (review p3-r9): a gate named without an
    environment serves every environment of it (`ops-post` serves `ops-post@prod`); a named
    instance serves only itself."""
    from fr.gates import gate_of

    named = {str(g) for g in gates}
    return gate in named or gate_of(gate) in named


def unserved(
    profiles: Mapping[str, object], name: str, gate: str, *, any_env: bool = False
) -> str | None:
    """Why the ops profile *name* may not run *gate*'s ops (R29f), or None. A profile with no
    `gates:` serves every gate (today's meaning); one with `gates:` serves only those it
    names (an unscoped name serving every environment of its gate, `serves`); a malformed
    `gates:` serves none. *any_env*: *gate* is a gate's stage that every instance shares
    (the whole-stage run's stages 3 and 8), served by a profile naming any instance of it."""
    entry = profiles.get(name)
    if not isinstance(entry, dict) or "gates" not in entry:
        return None
    if (why := gates_problem(entry)) is not None:
        return f"ops profile {name!r}: {why}"
    if serves(entry["gates"], gate):
        return None
    if any_env and any(str(g).partition("@")[0] == gate for g in entry["gates"]):
        return None
    return (
        f"ops profile {name!r} serves {', '.join(map(str, entry['gates']))}, not {gate}; "
        "pass --profile naming the profile that serves it"
    )


def in_ops_profile(
    repo_root: Path | None = None,
    *,
    env: Mapping[str, str] | None = None,
    evidence: Callable[[], bool] = container_evidence,
) -> bool:
    """`FR_PROFILE` names a profile declared `ops: true` AND container evidence exists.
    `ProfilesUnreadError` when only the declaration could decide and it cannot be read."""
    name = (os.environ if env is None else env).get(PROFILE_ENV)
    if not name or not evidence():
        return False
    return name in ops_profiles(repo_root or Path.cwd())


def refusal_route(repo_root: Path, *, slug: str = "<slug>", base: str = "<ref>") -> str:
    """The ops-workspace route printed when a verb refuses outside an ops profile."""
    try:
        names, unread = ops_profiles(repo_root), ""
    except ProfilesUnreadError as exc:
        names, unread = [], f"\n{exc}, so name the ops profile yourself"
    profile = names[0] if names else "<ops-profile>"
    branch = f"chore/ops-{slug}"
    # The ops branch carries no run of its own, so the plan must be named.
    plan = f" --plan {repo_rel('plan', slug)}" if slug != "<slug>" else ""
    return (
        "not inside an ops profile; run it in an ops workspace:\n"
        f"  fr isolation up --profile {profile} --branch {branch} --base {base}\n"
        f"  fr isolation exec --branch {branch} -- fr ops …{plan}{unread}"
    )
