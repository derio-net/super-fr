"""`fr hosts` — this host's agent sessions (spec 2026-12-batch-station-bindings R7, R9).

`check` gathers the repo's stations and profiles, the host file, what each runner says about
itself and each model's probe, hands them to `fr.stations.check` and prints the report. No
rule lives here. `hosts` is in `fr.artifacts.trigger.READ_ONLY_COMMANDS`; `check` is
read-only, its probe writes only the model cache. Exit 0 when no binding is refused, 1 when
one is, 2 when a file is malformed or cannot be read safely. `capacity` and `release` are
`fr.commands.hosts_capacity_cmd`'s, `run` is `fr.commands.hosts_run_cmd`'s.

This module is `fr`'s fourth sanctioned soft point into `fr_dispatch`: imported inside a
function, behind `importlib.util.find_spec("fr_dispatch")`. Without it every runner is "not
installed".
"""

from __future__ import annotations

import functools
import importlib.util
import json
from typing import TYPE_CHECKING, Annotated, Any

import typer
import yaml

from fr.commands.common import resolve_repo_root
from fr.commands.hosts_capacity_cmd import capacity_cmd, release_cmd
from fr.commands.hosts_run_cmd import run_cmd
from fr.config.space import rel
from fr.forge_body import escape_hidden
from fr.stations.check import NO_SPACE
from fr.stations.reach import profiles_problem

if TYPE_CHECKING:
    from pathlib import Path

    from fr.stations.check import ModelAnswer, Report, RunnerLookup

hosts_app = typer.Typer(
    help="This host: who staffs a repo's stations, its count of agent sessions, and the CPUs "
    "its commands share.",
    no_args_is_help=True,
)
hosts_app.command("capacity")(capacity_cmd)
hosts_app.command("release")(release_cmd)
# its options end at the first word of the command: everything after it is the command's
hosts_app.command("run", context_settings={"allow_interspersed_args": False})(run_cmd)

_NO_DISPATCH = (
    "is not installed: fr_dispatch is not, so no runner is (uv tool install --with fr-dispatch fr)"
)


def _say(line: str = "") -> None:
    typer.echo(escape_hidden(line))


def _die(message: str) -> typer.Exit:
    typer.echo(escape_hidden(f"fr hosts: {message}"), err=True)
    return typer.Exit(2)


def _runners() -> RunnerLookup:
    """`fr_dispatch.registry.runner_facts`, a failure as its reason; every runner "not
    installed" without `fr_dispatch`."""
    from fr.stations.model import RunnerFacts

    if importlib.util.find_spec("fr_dispatch") is None:
        return lambda name: f"runner `{name}` {_NO_DISPATCH}"
    from fr_dispatch.registry import RunnerLoadError, runner_facts

    def look(name: str) -> RunnerFacts | str:
        try:
            return runner_facts(name)
        except RunnerLoadError as exc:
            return str(exc)

    return look


def _prober(*, fresh: bool) -> functools.partial[ModelAnswer]:
    from fr.bindings.probe import default_probe_cache

    return functools.partial(_probe, cache=default_probe_cache(), fresh=fresh)


def _probe(harness: str, model: str, *, cache: Any, fresh: bool) -> ModelAnswer:
    """One model through the binding probe and its cache: `unknown` and a harness with no
    probe are both `unprobed`, with the reason."""
    from fr import bindings
    from fr.stations.check import ModelAnswer

    prober = bindings.prober_for(harness)
    if prober is None:
        return ModelAnswer("unprobed", f"{harness} has no probe")
    result = cache.probe(prober, harness, model, fresh=fresh)
    if result.verdict == "unknown":
        return ModelAnswer("unprobed", result.detail or "the probe gave no verdict")
    return ModelAnswer(result.verdict, result.detail)


def _declarations(root: Path) -> dict[str, Any]:
    """The profile declarations; a file fr cannot read or use is exit 2, never a crash."""
    from fr.isolation.types import profiles_config

    try:
        data: object = profiles_config(root)
    except (
        yaml.YAMLError, OSError, ValueError, TypeError, LookupError, AttributeError, RecursionError,
    ) as exc:  # fmt: skip
        # what the reader leaks on a file that is not text, or not YAML a value can come from
        raise _die(f"{rel('profiles.yaml')} cannot be read: {exc}") from exc
    if not isinstance(data, dict):
        raise _die(f"{rel('profiles.yaml')} is not a mapping")
    if (why := profiles_problem(data.get("profiles"))) is not None:
        raise _die(f"{rel('profiles.yaml')}: {why}")
    return data


def _gather(fresh: bool) -> tuple[Path, Report | None]:
    from fr.isolation.types import discover_profiles
    from fr.settings import SettingsError
    from fr.stations.check import Repo, check
    from fr.stations.model import StationsError
    from fr.stations.resolve import default_host_path, load_host, load_stations, space_name

    root = resolve_repo_root()
    path = default_host_path()
    try:
        stations = load_stations(root)  # first: a bad file is an error on every host
        host = load_host(path)
        if host is None:
            return path, None
        repo = Repo(
            stations=stations,
            profiles=tuple(discover_profiles(root)),
            declarations=_declarations(root),
            space=space_name(root),
        )
    except (StationsError, SettingsError) as exc:
        raise _die(str(exc)) from exc
    return path, check(repo, host, _runners(), _prober(fresh=fresh))


def _as_data(path: Path, report: Report | None) -> dict[str, Any]:
    if report is None:
        return {"host_file": str(path), "found": False}
    return {
        "host_file": str(path),
        "found": True,
        "space": report.space,
        "served": report.served,
        "refused": report.refused,
        "unstaffed": list(report.unstaffed),
        "bindings": [
            {
                "station": v.station,
                "place": v.place,
                "runner": v.binding.runner,
                "harness": v.binding.harness,
                "model": v.binding.model,
                "verdict": v.verdict,
                "model_state": None if v.model is None else v.model.state,
                "model_detail": None if v.model is None else v.model.detail,
                "problems": list(v.problems),
                "skipped": v.skipped,
            }
            for v in report.bindings
        ],
    }


def _print(path: Path, report: Report) -> None:
    _say(f"fr hosts check: {path}")
    for v in report.bindings:
        b = v.binding
        head = f"  {v.station} #{v.place}: {b.runner} / {b.harness} / {b.model} — {v.verdict}"
        if v.skipped is not None:
            _say(f"{head} ({v.skipped})")
            continue
        if v.model is not None and v.model.state == "unprobed":
            head += f" (model unprobed: {v.model.detail})"
        elif v.model is not None:
            head += f" (model {v.model.state})"
        _say(head)
        for problem in v.problems:
            _say(f"      - {problem}")
    if report.unstaffed:
        _say(f"unstaffed here: {', '.join(report.unstaffed)} (another host may staff them)")
    if report.space is None:
        _say(f"space: unknown ({NO_SPACE}), so `spaces:` cannot be compared")
    elif report.served:
        _say(f"space: {report.space} is one this host serves")
    else:
        _say(f"space: {report.space} is not in this host's `spaces:`")


@hosts_app.command("check")
def check_cmd(
    as_json: Annotated[bool, typer.Option("--json", help="Print the report as data.")] = False,
    fresh: Annotated[
        bool, typer.Option("--fresh", help="Probe every model again, bypassing the cache.")
    ] = False,
) -> None:
    """Name every binding and fallback on this host that cannot staff its station (exit 1).

    Reads the repo's stations (the shipped ones, its own over them, only from a protected
    configuration branch under quiet and stealth) and this host's `hosts.yaml`. A model that
    could not be probed is `unprobed`, never ok. Starts no session and writes no repo file."""
    path, report = _gather(fresh)
    if as_json:
        typer.echo(json.dumps(_as_data(path, report), indent=2))
    elif report is None:
        _say(f"fr hosts: no host file at {path}, so nothing is bound here")
    else:
        _print(path, report)
    if report is not None and report.refused:
        raise typer.Exit(1)
