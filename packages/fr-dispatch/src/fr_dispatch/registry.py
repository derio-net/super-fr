"""Runner registry — the `fr.runners` entry-point group.

Adapters register their Runner factory under a short name; `fr apply
--to <name>` resolves through here. The cncd adapter registers `cncd`; a
future GitHub-Actions runner registers `gha`. Names feed the
`runner:<name>` label template, so they pass through the same bounded
machinery as plan/spec slugs.

`load_runner` is the one place a runner is BUILT outside its own bridge
(spec 2026-09-25-triage-batches §3.C): it loads the entry point and calls
the class's `from_env()`, because constructors differ (`CncdRunner` takes a
base URL, `HerdrRunner` a workspace id) and only `from_env` promises to need
nothing but the environment. A runner without it is refused, never guessed at.
"""

from __future__ import annotations

from importlib.metadata import entry_points
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from fr.stations.model import RunnerFacts

    from fr_dispatch.protocols import Runner

GROUP = "fr.runners"


def available_runners() -> dict[str, object]:
    """Registered runner names → entry points (unloaded)."""
    return {ep.name: ep for ep in entry_points(group=GROUP)}


def runner_names() -> list[str]:
    return sorted(available_runners())


class RunnerLoadError(Exception):
    """A runner name that cannot be turned into a runner here."""


def runner_units(name: str) -> frozenset[str] | None:
    """The units the runner registered as *name* declares, read off its class.

    Loads the entry point but never builds the runner, so it works for
    cncd, which has no `from_env`. `None` means the class declares no
    `units` (a runner written before the attribute existed) — the caller
    decides what that means; `fr apply --to` refuses it. Raises
    `RunnerLoadError` for a name nobody registers or a class that won't load.
    """
    units = getattr(_runner_class(name), "units", None)
    return frozenset(units) if units is not None else None


def _runner_class(name: str) -> object:
    """The class registered as *name*, loaded, never built; `RunnerLoadError` for a name
    nobody registers or a class that won't load."""
    runners = available_runners()
    if name not in runners:
        raise RunnerLoadError(f"runner `{name}` is not installed")
    try:
        return runners[name].load()  # type: ignore[attr-defined]
    except Exception as e:  # noqa: BLE001 — a broken adapter is reported, not raised raw
        raise RunnerLoadError(f"runner `{name}` failed to load: {e}") from e


def runner_facts(name: str) -> RunnerFacts:
    """What the runner registered as *name* says about itself, read off its class without
    building it (spec 2026-12-batch-station-bindings R10), so it answers outside the runner's
    own environment: whether it satisfies `SessionMessenger`, its `capabilities`, and the fr
    harness ids in its optional `harnesses` (None when it declares none). Raises
    `RunnerLoadError` as `runner_units` does."""
    from fr.stations.model import RunnerFacts

    from fr_dispatch.protocols import SessionMessenger

    cls = _runner_class(name)
    harnesses = getattr(cls, "harnesses", None)
    return RunnerFacts(
        name=name,
        messenger=isinstance(cls, type) and issubclass(cls, SessionMessenger),
        capabilities=frozenset(getattr(cls, "capabilities", ())),
        harnesses=None if harnesses is None else frozenset(harnesses),
    )


def load_runner(name: str) -> Runner:
    """Build the runner registered as *name* through its `from_env()` classmethod.

    Refuses a name no installed package registers, and a runner class without
    `from_env` ("cannot be constructed outside its own bridge" — `cncd`
    today).
    """
    runners = available_runners()
    if name not in runners:
        known = ", ".join(sorted(runners)) or "none"
        raise RunnerLoadError(
            f"runner `{name}` is not installed: no package registers it under the "
            f"{GROUP} entry points (installed: {known})"
        )
    cls = runners[name].load()  # type: ignore[attr-defined]
    factory = getattr(cls, "from_env", None)
    if not callable(factory):
        raise RunnerLoadError(f"runner `{name}` cannot be constructed outside its own bridge")
    return cast("Runner", factory())
