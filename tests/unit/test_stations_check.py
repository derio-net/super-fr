"""`fr.stations.check` over plain values (spec 2026-12-batch-station-bindings R2a, R5-R7, R9):
each refusal of R6 in a first binding and in a fallback, what is information and not a
refusal, and that each runner and model is asked once."""

from __future__ import annotations

from typing import Any

import pytest
from fr.stations.check import ModelAnswer, Repo, Report, check
from fr.stations.model import HostFile, RunnerFacts, Station, parse_host

SPACE = "example-org/demo"
FULL = frozenset({"git", "tests", "scm", "devcontainer"})
RUNNERS: dict[str, RunnerFacts | str] = {
    "herdr": RunnerFacts("herdr", True, FULL, frozenset({"claude-code", "opencode", "omp"})),
    "cncd": RunnerFacts("cncd", False, frozenset({"git", "tests", "scm"}), None),
    "plain": RunnerFacts("plain", True, FULL, None),
    "gitonly": RunnerFacts("gitonly", True, frozenset({"git"}), None),
}
GOOD = {"runner": "herdr", "harness": "opencode", "model": "prov/live"}


def _stations(**extra: Station) -> dict[str, Station]:
    return {
        "product-owner": Station(requires=("git",)),
        "developer": Station(requires=("git", "tests", "scm")),
        "engine": Station(requires=("git", "tests")),
        **extra,
    }


def _host(bindings: dict[str, list[dict[str, Any]]], **top: Any) -> HostFile:
    import yaml

    doc = {"schema_version": 1, "spaces": [SPACE], "profiles": ["dev"], **top}
    doc["bindings"] = bindings
    return parse_host(yaml.safe_dump(doc), "hosts.yaml")


class _Probe:
    def __init__(self, **states: ModelAnswer) -> None:
        self.states = states
        self.asked: list[tuple[str, str]] = []

    def __call__(self, harness: str, model: str) -> ModelAnswer:
        self.asked.append((harness, model))
        return self.states.get(model.replace("/", "_"), ModelAnswer("live"))


def _run(
    bindings: dict[str, list[dict[str, Any]]],
    *,
    repo: Repo | None = None,
    probe: _Probe | None = None,
    **top: Any,
) -> Report:
    asked: list[str] = []

    def runner(name: str) -> RunnerFacts | str:
        asked.append(name)
        return RUNNERS.get(name, f"runner `{name}` is not installed")

    report = check(
        repo or Repo(_stations(), space=SPACE), _host(bindings, **top), runner, probe or _Probe()
    )
    assert len(asked) == len(set(asked)), "each runner looked up once"
    return report


def _problems(report: Report, station: str, place: int) -> tuple[str, ...]:
    found = [v for v in report.bindings if (v.station, v.place) == (station, place)]
    assert len(found) == 1
    return found[0].problems


REFUSALS: list[tuple[str, dict[str, Any], str]] = [
    ("tester", GOOD, "not one this repo has"),
    ("developer", {**GOOD, "runner": "gone"}, "`gone` is not installed"),
    ("developer", {**GOOD, "runner": "cncd"}, "no SessionMessenger"),
    ("developer", {**GOOD, "harness": "hermes"}, "cannot start harness `hermes`"),
    ("developer", {**GOOD, "runner": "gitonly"}, "requires scm, tests"),
    ("developer", {**GOOD, "provides": ["git"]}, "requires scm, tests"),
    ("developer", {**GOOD, "model": "prov/dead"}, "no longer served"),
]


@pytest.mark.parametrize("place", [1, 2], ids=["first", "fallback"])
@pytest.mark.parametrize(
    ("station", "binding", "needle"),
    REFUSALS,
    ids=["station", "not-installed", "messenger", "harness", "runner-caps", "provides", "dead"],
)
def test_each_refusal_holds_for_the_first_binding_and_a_fallback(
    place: int, station: str, binding: dict[str, Any], needle: str
) -> None:
    chain = [binding, GOOD] if place == 1 else [GOOD, binding]
    report = _run({station: chain}, probe=_Probe(prov_dead=ModelAnswer("dead", "gone")))
    problems = _problems(report, station, place)
    assert report.refused and any(needle in p for p in problems), problems
    if station != "tester":
        assert _problems(report, station, 3 - place) == ()


def test_every_problem_of_one_binding_is_reported() -> None:
    bad = {"runner": "cncd", "harness": "omp", "model": "prov/dead", "provides": ["git"]}
    report = _run({"developer": [bad]}, probe=_Probe(prov_dead=ModelAnswer("dead")))
    problems = _problems(report, "developer", 1)
    assert len(problems) == 3, problems  # messenger, capabilities, model


def test_provides_replaces_the_runners_capabilities() -> None:
    wider = {**GOOD, "runner": "gitonly", "provides": ["git", "tests", "scm"]}
    assert not _run({"developer": [wider]}).refused
    assert _run({"developer": [{**GOOD, "runner": "gitonly"}]}).refused


def test_a_runner_that_names_no_harnesses_is_not_refused_for_its_harness() -> None:
    assert not _run({"developer": [{**GOOD, "runner": "plain", "harness": "hermes"}]}).refused


def test_an_engine_binding_is_refused_and_engine_is_never_unstaffed() -> None:
    report = _run({"engine": [GOOD]})
    assert "runs the `engine` station's steps itself" in _problems(report, "engine", 1)[0]
    assert "engine" not in _run({"developer": [GOOD]}).unstaffed


def test_unstaffed_stations_are_information() -> None:
    report = _run({"developer": [GOOD]})
    assert report.unstaffed == ("product-owner",) and not report.refused


def test_a_binding_for_another_space_is_skipped_and_said() -> None:
    other = {**GOOD, "spaces": ["example-org/other"], "runner": "gone"}
    report = _run({"developer": [other], "tester": [{**GOOD, "spaces": ["example-org/other"]}]},
                  spaces=[SPACE, "example-org/other"])  # fmt: skip
    assert not report.refused
    skipped = [v for v in report.bindings if v.verdict == "skipped"]
    assert len(skipped) == 2 and "this repo is example-org/demo" in (skipped[0].skipped or "")
    assert "developer" in report.unstaffed


def test_a_repo_whose_space_is_unknown_says_which_remote_names_it() -> None:
    limited = {**GOOD, "spaces": [SPACE]}
    report = _run({"developer": [limited]}, repo=Repo(_stations(), space=None))
    skipped = report.bindings[0].skipped or ""
    assert "origin" in skipped and "under stealth its tracking repo" in skipped


def test_a_binding_for_this_space_is_checked() -> None:
    mine = {**GOOD, "spaces": ["Example-Org/Demo"]}
    report = _run({"developer": [mine]}, spaces=["Example-Org/Demo"])
    assert report.bindings[0].verdict == "ok" and report.served


@pytest.mark.parametrize(
    ("space", "served"), [(SPACE, True), ("example-org/x", False), (None, None)]
)
def test_the_served_line_compares_the_hosts_spaces(space: str | None, served: bool | None) -> None:
    report = _run({"developer": [GOOD]}, repo=Repo(_stations(), space=space))
    assert report.served is served and report.space == space


# --- profiles (R2a, R8) ----------------------------------------------------------------


def _profiled(
    station: Station, repo_profiles: tuple[str, ...], declarations: dict[str, Any], **top: Any
) -> tuple[str, ...]:
    repo = Repo(_stations(developer=station), repo_profiles, declarations, SPACE)
    return _problems(_run({"developer": [GOOD]}, repo=repo, **top), "developer", 1)


DEV = Station(requires=("git",), profile="dev")
ANY = Station(requires=("git",))


def test_a_named_profile_the_repo_has_and_the_host_lists_passes() -> None:
    assert _profiled(DEV, ("dev", "admin"), {}) == ()


def test_a_named_profile_the_repo_lacks_is_refused() -> None:
    assert "not one this repo has" in _profiled(DEV, ("admin",), {})[0]


def test_a_profile_the_host_does_not_list_is_refused() -> None:
    assert "does not list profile `dev`" in _profiled(DEV, ("dev",), {}, profiles=["admin"])[0]


def test_no_profile_takes_the_default_else_the_only_one() -> None:
    assert _profiled(ANY, ("admin", "dev"), {"default": "dev"}) == ()
    assert _profiled(ANY, ("dev",), {}) == ()
    assert "does not list profile `admin`" in _profiled(ANY, ("admin",), {})[0]


def test_no_profile_and_no_default_to_tell_is_refused() -> None:
    why = _profiled(ANY, ("admin", "dev"), {"default": "gone"})[0]
    assert "default cannot be told" in why and "default:" in why


def test_a_repo_with_no_profiles_needs_none() -> None:
    assert _profiled(ANY, (), {}, profiles=[]) == ()


def test_a_worktree_host_staffs_no_station_that_names_a_profile() -> None:
    """gh#2069: such a host enters no profile, even one its `profiles:` lists."""
    why = _profiled(DEV, ("dev",), {}, isolation="worktree")
    assert len(why) == 1 and "`isolation: worktree`" in why[0] and "`dev`" in why[0]
    assert _profiled(ANY, ("dev", "admin"), {}, isolation="worktree", profiles=[]) == ()
    assert _profiled(DEV, ("dev",), {}, isolation="devcontainer") == ()


def test_a_malformed_reach_on_the_stations_profile_is_refused() -> None:
    bad = {"profiles": {"dev": {"reach": ["*.example.com:443"]}}}
    why = _profiled(DEV, ("dev",), bad)
    assert len(why) == 1 and "profile `dev`" in why[0] and "*.example.com:443" in why[0]
    good = {"profiles": {"dev": {"reach": ["api.example.com:443"]}}}
    assert _profiled(DEV, ("dev",), good) == ()


def test_every_profile_problem_is_reported_at_once() -> None:
    bad = {"profiles": {"dev": {"reach": ["*:1", "http://x"]}}}
    why = _profiled(DEV, ("dev",), bad, profiles=[])
    assert len(why) == 2 and "does not list profile `dev`" in why[0]
    assert "'*:1'" in why[1] and "'http://x'" in why[1]


def test_a_spaces_branch_is_compared_exactly_and_its_repo_is_not() -> None:
    repo = Repo(_stations(), space="example-org/track@main")
    assert _run({"developer": [GOOD]}, repo=repo, spaces=["Example-Org/Track@main"]).served
    assert _run({"developer": [GOOD]}, repo=repo, spaces=["example-org/track@Main"]).served is False


# --- models (R7) -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("answer", "verdict"),
    [
        (ModelAnswer("live"), "ok"),
        (ModelAnswer("dead", "ProviderModelNotFoundError"), "refused"),
        (ModelAnswer("unprobed", "the probe gave no verdict"), "unprobed"),
        (ModelAnswer("unprobed", "claude-code has no probe"), "unprobed"),
    ],
    ids=["live", "dead", "unknown", "no-prober"],
)
def test_a_models_answer_decides_its_verdict(answer: ModelAnswer, verdict: str) -> None:
    report = _run({"developer": [GOOD]}, probe=_Probe(prov_live=answer))
    found = report.bindings[0]
    assert found.verdict == verdict and found.model == answer
    assert report.refused is (verdict == "refused")


def test_each_harness_and_model_is_probed_once() -> None:
    probe = _Probe()
    _run({"developer": [GOOD, GOOD], "product-owner": [GOOD, {**GOOD, "harness": "omp"}]},
         probe=probe)  # fmt: skip
    assert sorted(probe.asked) == [("omp", "prov/live"), ("opencode", "prov/live")]
