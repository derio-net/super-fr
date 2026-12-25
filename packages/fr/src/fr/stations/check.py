"""`fr hosts check`'s rules (spec 2026-12-batch-station-bindings R2a, R5-R7, R9). Pure: the
repo's side, the host file, a runner lookup and a model prober in, a `Report` out.

Every binding of a station, the first and each fallback alike, is checked against this repo
unless its `spaces:` leave this repo out (then it is skipped, and said). Each refusal is one
small function returning what to change, or nothing; every problem of every binding is reported.
A model that could not be probed is `unprobed`, never ok, and is not by itself a refusal.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, Final, Literal

from fr.config.space import rel
from fr.stations.model import Binding, HostFile, RunnerFacts, Station, same_space
from fr.stations.reach import reach_problem

ENGINE: Final = "engine"
"""The station whose steps fr runs itself: never bound, never unstaffed."""
NO_SPACE: Final = "its origin, or under stealth its tracking repo, has no forge name"
"""Why a repo's space is unknown."""


@dataclass(frozen=True)
class ModelAnswer:
    """A probe's answer about one model: `unprobed` when there was no verdict to have."""

    state: Literal["live", "dead", "unprobed"]
    detail: str = ""


@dataclass(frozen=True)
class Repo:
    """This repo's side: its stations (shipped, its own over them), its profiles (the
    `.devcontainer/<profile>/` directories `fr isolation up` can enter), its profile
    declarations as read, and its space (None: no forge name)."""

    stations: Mapping[str, Station]
    profiles: tuple[str, ...] = ()
    declarations: Mapping[str, Any] = field(default_factory=dict)
    space: str | None = None


@dataclass(frozen=True)
class Verdict:
    """One binding: its station, its place in the list (1 is the first), its problems, its
    model's answer (None when skipped) and why it was skipped here (None: checked)."""

    station: str
    place: int
    binding: Binding
    problems: tuple[str, ...] = ()
    model: ModelAnswer | None = None
    skipped: str | None = None

    @property
    def verdict(self) -> Literal["skipped", "refused", "unprobed", "ok"]:
        if self.skipped is not None:
            return "skipped"
        if self.problems:
            return "refused"
        return "unprobed" if self.model is not None and self.model.state == "unprobed" else "ok"


@dataclass(frozen=True)
class Report:
    bindings: tuple[Verdict, ...]
    unstaffed: tuple[str, ...]
    """Stations of this repo no checked binding staffs here (information: another host may)."""
    space: str | None
    served: bool | None
    """Whether the host's `spaces:` lists this repo's space (None: the space is unknown)."""

    @property
    def refused(self) -> bool:
        return any(v.verdict == "refused" for v in self.bindings)


RunnerLookup = Callable[[str], RunnerFacts | str]
"""A runner's facts, or why there are none (not installed, cannot be loaded)."""
Prober = Callable[[str, str], ModelAnswer]
"""`(harness, model)` to its answer."""


# --- the refusals: each says what to change ---------------------------------------------


def _unknown_station(station: str, repo: Repo) -> str | None:
    if station in repo.stations:
        return None
    return (
        f"station `{station}` is not one this repo has ({', '.join(sorted(repo.stations))}); "
        f"declare it in {rel('stations')}, or give the binding `spaces:` that leave this repo out"
    )


def _engine(station: str) -> str | None:
    if station != ENGINE:
        return None
    return (
        "fr runs the `engine` station's steps itself, so no session staffs it; remove the binding"
    )


def _runner(binding: Binding, facts: RunnerFacts | str) -> list[str]:
    if isinstance(facts, str):
        return [f"{facts}; install it, or bind a runner this host has"]
    problems = []
    if not facts.messenger:
        problems.append(
            f"runner `{facts.name}` cannot message its sessions (no SessionMessenger); "
            "bind a runner that can"
        )
    if facts.harnesses is not None and binding.harness not in facts.harnesses:
        problems.append(
            f"runner `{facts.name}` cannot start harness `{binding.harness}` (it starts "
            f"{', '.join(sorted(facts.harnesses)) or 'none'}); pick one of those or another runner"
        )
    return problems


def _capabilities(station: Station, binding: Binding, facts: RunnerFacts | str) -> str | None:
    if binding.provides is not None:
        provided, whose = set(binding.provides), "its `provides:`"
    elif isinstance(facts, RunnerFacts):
        provided, whose = set(facts.capabilities), f"runner `{facts.name}`"
    else:
        return None  # nothing to compare: the runner's own problem is said
    missing = sorted(set(station.requires) - provided)
    if not missing:
        return None
    return (
        f"the station requires {', '.join(missing)}, which {whose} does not provide; bind a "
        "runner that provides it, or list it in `provides:` only if the binding really has it"
    )


def _profile(station: str, declared: Station, repo: Repo, host: HostFile) -> list[str]:
    profile = declared.profile
    if profile is not None and profile not in repo.profiles:
        return [
            f"the station's profile `{profile}` is not one this repo has "
            f"({', '.join(repo.profiles) or 'none'}); fix `profile:` in {rel('stations')}"
        ]
    if host.isolation == "worktree":
        if profile is None:
            return []  # its session runs in a host worktree, which enters no profile
        return [
            f"the station runs in profile `{profile}`, and this host's `isolation: worktree` "
            "enters no profile; staff the station from a host that can"
        ]
    if profile is None:
        if not repo.profiles:
            return []  # a repo with no profiles: the station needs none
        default = repo.declarations.get("default")
        if isinstance(default, str) and default in repo.profiles:
            profile = default
        elif len(repo.profiles) == 1:
            profile = repo.profiles[0]
        else:
            return [
                f"`{station}` names no profile and this repo's default cannot be told "
                f"(profiles {', '.join(repo.profiles)}, no usable `default:`); set `profile:` "
                f"in {rel('stations')} or `default:` in {rel('profiles.yaml')}"
            ]
    problems = []
    if profile not in host.profiles:
        problems.append(
            f"this host does not list profile `{profile}` in `profiles:`; add it if this host "
            "can enter it, or staff the station from a host that can"
        )
    entries = repo.declarations.get("profiles")
    why = reach_problem(entries.get(profile) if isinstance(entries, dict) else None)
    if why is not None:
        problems.append(f"profile `{profile}`: {why}; fix it in {rel('profiles.yaml')}")
    return problems


def _model(binding: Binding, answer: ModelAnswer) -> str | None:
    if answer.state != "dead":
        return None
    detail = f" ({answer.detail})" if answer.detail else ""
    return (
        f"model `{binding.model}` is no longer served by its provider{detail}; "
        "bind a model it serves (`fr models check` lists offers)"
    )


# --- the check --------------------------------------------------------------------------


def _skipped(binding: Binding, space: str | None) -> str | None:
    if binding.spaces is None:
        return None
    only = ", ".join(binding.spaces)
    if space is None:
        return f"for {only} only, and this repo's space is unknown ({NO_SPACE})"
    if any(same_space(s, space) for s in binding.spaces):
        return None
    return f"for {only} only; this repo is {space}"


def check(repo: Repo, host: HostFile, runner: RunnerLookup, probe: Prober) -> Report:
    """Every binding of *host*, checked against *repo*. Each runner is looked up and each
    `(harness, model)` probed at most once."""
    facts: dict[str, RunnerFacts | str] = {}
    answers: dict[tuple[str, str], ModelAnswer] = {}
    verdicts: list[Verdict] = []
    for station, chain in host.bindings.items():
        for place, binding in enumerate(chain, 1):
            skipped = _skipped(binding, repo.space)
            if skipped is not None:
                verdicts.append(Verdict(station, place, binding, skipped=skipped))
                continue
            if (engine := _engine(station)) is not None:
                verdicts.append(Verdict(station, place, binding, (engine,)))
                continue
            if binding.runner not in facts:
                facts[binding.runner] = runner(binding.runner)
            found = facts[binding.runner]
            key = (binding.harness, binding.model)
            if key not in answers:
                answers[key] = probe(*key)
            problems = [_unknown_station(station, repo), *_runner(binding, found)]
            declared = repo.stations.get(station)
            if declared is not None:
                problems += [
                    _capabilities(declared, binding, found),
                    *_profile(station, declared, repo, host),
                ]
            problems.append(_model(binding, answers[key]))
            said = tuple(p for p in problems if p is not None)
            verdicts.append(Verdict(station, place, binding, said, answers[key]))
    staffed = {v.station for v in verdicts if v.skipped is None}
    unstaffed = tuple(s for s in repo.stations if s != ENGINE and s not in staffed)
    here = repo.space
    served = None if here is None else any(same_space(s, here) for s in host.spaces)
    return Report(tuple(verdicts), unstaffed, repo.space, served)
