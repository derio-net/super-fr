"""In-place replacement under hc (spec 2026-12-herdr-core-runner R7, R9; Test Plan 5).

hc is the same fake as `test_hc_restart.py`'s: each terminal a small state machine over the
captures under `tests/fixtures/hc/`, every typed line run through a REAL shell with stub
harness programs that record their argv. Here a launch also takes the harness's place in the
terminal, and a brief on the launch line starts its turn.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from fr_dispatch.protocols import ReplacementRequest, SessionReplacer
from fr_herdr import hc_replacement, hc_restart, hc_session, managed
from fr_herdr.hc_runner import HerdrCoreRunner
from fr_herdr.runner import agent_name

from tests.unit.test_hc_restart import OMP_SESSION, SESSION, Term, World, _omp_file, _transcript

BRIEF = 'Replace o/r/run/t50: "quoted" $HOME `tick` a_b\nsecond line; (x) <y> & *\n'


class ReplaceWorld(World):
    """A launch puts its own harness in front; a brief on the line starts the turn."""

    def _enter(self, term: Term) -> None:
        launched = len(term.launches)
        super()._enter(term)
        if len(term.launches) == launched or not term.launches[-1].get("ran"):
            return
        argv = term.launches[-1]["argv"]
        term.harness = Path(argv[0]).name
        if term.harness != "opencode" and "--" in argv:
            term.state = "working"


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, native_herdr_cache: Path) -> World:
    from fr_herdr import _hc

    w = ReplaceWorld(tmp_path)
    monkeypatch.setattr(_hc, "_run_hc", w)
    ticks = iter(range(10**6))
    for module in (hc_session, hc_restart):
        monkeypatch.setattr(module, "_sleep", lambda _s: None)
        monkeypatch.setattr(module, "_clock", lambda: float(next(ticks)))
    monkeypatch.setattr(hc_restart, "process_age", lambda pid: 3600.0)
    monkeypatch.setattr(hc_replacement, "stable_checkout", lambda p: p)
    monkeypatch.setattr(managed, "reconstruct", lambda d: BRIEF)
    monkeypatch.setattr(hc_replacement.opencode, "create_session", lambda m, c: "ses_new_1")
    monkeypatch.setenv("HC_TERMINAL_ID", "t-own")
    monkeypatch.delenv("HERDR_ENV", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    return w


def _ready(world: World, harness: str) -> Term:
    term = world.add(harness)
    term.d = term.d.model_copy(update={"name": agent_name(term.d.item)})
    managed.save(term.d)
    if harness == "claude":
        _transcript(term, world.tmp)
    if harness == "omp":
        _omp_file(term, world.tmp)
    return term


def _request(term: Term, **kw: Any) -> ReplacementRequest:
    d = term.d
    base: dict[str, Any] = {
        "item": d.item,
        "pane": term.address,
        "name": d.name,
        "branch": d.branch,
        "checkout": d.checkout,
        "old_harness": d.harness,
        "old_model": d.model,
        "harness": d.harness,
        "model": "sonnet" if d.harness == "claude" else "p/new",
        "attempt": "a1",
        "discard_draft": True,
    }
    base.update(kw)
    return ReplacementRequest(**base)


def _run(op: Any) -> Any:
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
        if result.ok:
            op.activate(success=True)
    return result


def _saves(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    seen: list[str] = []
    real = managed.save
    monkeypatch.setattr(managed, "save", lambda d: (seen.append(d.checkpoint), real(d))[1])
    return seen


def test_the_runner_is_a_session_replacer_and_hands_out_the_hc_operation(world: World) -> None:
    term = _ready(world, "claude")
    runner = HerdrCoreRunner()
    assert isinstance(runner, SessionReplacer)
    op = runner.replacement_session(_request(term))
    assert isinstance(op, hc_replacement.Operation)


@pytest.mark.parametrize("harness", ["claude", "opencode", "omp"])
def test_without_the_acknowledgement_each_harness_is_refused_naming_the_flag(
    world: World, harness: str
) -> None:
    term = _ready(world, harness)
    op = hc_replacement.Operation(_request(term, discard_draft=False))
    calls = len(world.calls)
    with op.ownership(), pytest.raises(managed.ManagedError, match="--discard-drafts"):
        op.inspect()
    assert world.key_calls == [] and len(world.calls) == calls  # refused before any hc call


def test_claude_is_replaced_in_its_own_terminal_on_a_new_model(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _ready(world, "claude")
    seen = _saves(monkeypatch)
    result = _run(hc_replacement.Operation(_request(term)))
    assert result.ok, result
    assert seen == [
        "prepared",
        "source-exited",
        "launch-started",
        "submission-started",
        "uptake-confirmed",
        "batch-committed",
        "active",
    ]
    assert [c for c in world.key_calls if "ctrl+c" in c] == [[term.address, "ctrl+c", "ctrl+c"]]
    assert [c for c in world.calls if c[0] in ("send", "run")] == []  # typed, never sent
    argv = term.launches[-1]["argv"]
    assert argv[:3] == ["claude", "--model", "sonnet"] and argv[3] == "--session-id"
    assert argv[4] != SESSION  # a fresh session, as classic replacement starts one
    assert argv[-2:] == ["--", BRIEF.rstrip("\n")]  # the brief, read from a file
    d = managed.load(term.address, "hc")
    assert d is not None and (d.harness, d.model, d.checkpoint) == ("claude", "sonnet", "active")
    assert d.session == argv[4] and d.pane == term.address
    assert not hc_restart.brief_file(term.address).exists()


def test_opencode_is_replaced_by_claude_in_the_same_terminal(world: World) -> None:
    term = _ready(world, "opencode")
    result = _run(hc_replacement.Operation(_request(term, harness="claude", model="sonnet")))
    assert result.ok, result
    assert [c[1:] for c in world.key_calls if "ctrl+c" in c] == [["ctrl+c"]]
    assert term.launches[-1]["argv"][:3] == ["claude", "--model", "sonnet"]
    d = managed.load(term.address, "hc")
    assert d is not None and (d.harness, d.old_harness) == ("claude", "opencode")


def test_claude_is_replaced_by_opencode_with_the_brief_in_its_box(world: World) -> None:
    term = _ready(world, "claude")
    result = _run(hc_replacement.Operation(_request(term, harness="opencode", model="p/m2")))
    assert result.ok, result
    argv = [ln for ln in term.launches if "argv" in ln][-1]["argv"]
    assert argv == ["opencode", "--session", "ses_new_1", "--auto", "--prompt", BRIEF.rstrip("\n")]
    assert world.key_calls[-1] == [term.address, "enter"]


def test_omp_is_restored_on_its_new_model_with_no_brief(world: World) -> None:
    term = _ready(world, "omp")
    result = _run(hc_replacement.Operation(_request(term)))
    assert result.ok, result
    assert term.launches[-1]["argv"] == ["omp", "--restore", OMP_SESSION, "--model", "p/new"]
    d = managed.load(term.address, "hc")
    assert d is not None and d.session == OMP_SESSION and d.model == "p/new"


@pytest.mark.parametrize(("old", "new"), [("omp", "claude"), ("claude", "omp")])
def test_omp_is_replaced_by_omp_only(world: World, old: str, new: str) -> None:
    term = _ready(world, old)
    model = "p/x" if new == "omp" else "sonnet"
    with pytest.raises(managed.ManagedError, match="omp is replaced on omp only"):
        hc_replacement.Operation(_request(term, harness=new, model=model))


def test_the_callers_own_terminal_is_refused(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    term = _ready(world, "claude")
    monkeypatch.setenv("HC_TERMINAL_ID", term.address)
    op = hc_replacement.Operation(_request(term))
    with op.ownership(), pytest.raises(managed.ManagedError, match="caller-self"):
        op.inspect()


def test_a_working_source_is_refused(world: World) -> None:
    term = _ready(world, "claude")
    term.state = "working"
    op = hc_replacement.Operation(_request(term))
    with op.ownership(), pytest.raises(managed.ManagedError, match="status working"):
        op.inspect()
    assert world.key_calls == []


def test_a_prepared_operation_is_pending_and_refuses_a_new_one(world: World) -> None:
    term = _ready(world, "claude")
    op = hc_replacement.Operation(_request(term))
    with op.ownership():
        op.inspect()
        op.prepare()
    pending = HerdrCoreRunner().replacement_pending(term.d.item, term.address)
    assert pending is not None
    assert (pending.attempt, pending.harness, pending.model) == ("a1", "claude", "sonnet")
    again = hc_replacement.Operation(_request(term, attempt="a2"))
    with again.ownership(), pytest.raises(managed.ManagedError, match="pending checkpoint"):
        again.inspect()


def test_repair_confirms_an_uptake_that_was_never_activated(world: World) -> None:
    term = _ready(world, "claude")
    op = hc_replacement.Operation(_request(term))
    with op.ownership():
        op.inspect()
        op.prepare()
        assert op.execute().ok
    repair = HerdrCoreRunner().replacement_session(
        HerdrCoreRunner().replacement_pending(term.d.item, term.address)  # type: ignore[arg-type]
    )
    with repair.ownership():
        result = repair.reconcile()
        assert result.ok and result.phase == "uptake-confirmed"
        repair.activate(success=True)
    d = managed.load(term.address, "hc")
    assert d is not None and d.checkpoint == "active"


def test_a_harness_that_will_not_exit_leaves_the_source_as_survivor(world: World) -> None:
    term = _ready(world, "claude")
    term.ignores_ctrl_c = True
    op = hc_replacement.Operation(_request(term))
    with op.ownership():
        op.inspect()
        op.prepare()
        result = op.execute()
        assert not result.ok and result.survivor == "source" and result.phase == "prepared"
        assert "repair owed" in result.detail
        op.activate(success=False)
    d = managed.load(term.address, "hc")
    assert d is not None and (d.harness, d.model, d.checkpoint) == ("claude", "haiku", "active")
    assert not [c for c in world.key_calls if c[1:2] == ["--"]]  # nothing typed


def test_a_shell_other_than_bash_or_zsh_types_nothing(world: World) -> None:
    term = _ready(world, "claude")
    term.shell = "fish"
    op = hc_replacement.Operation(_request(term))
    with op.ownership(), pytest.raises(managed.ManagedError, match="bash or zsh"):
        op.inspect()
    assert world.key_calls == []
