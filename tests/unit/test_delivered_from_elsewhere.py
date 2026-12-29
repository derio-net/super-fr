"""A delivered run read from a checkout that is not its own is complete, and what is really
wrong with a run is still said there (spec 2026-12-batch-quiet-closeout-handoff R6-R8).

Every repo is a local sandbox with a bare origin; nothing reaches a forge.
"""

from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import fr
import pytest
import yaml
from fr.artifacts.layout import Home, layout_for
from fr.artifacts.paths import read_space
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.journal.model import append_journal_entry
from fr.placement import stealth
from fr.record.model import RECORD_SCHEMA_VERSION
from fr.run import tickets
from fr.run.model import StepRecord, load_run_state, save_run_state
from fr.run.ticket_source import checkout

from tests.unit.settings_repo import feature_id_of, git, make_repo
from tests.unit.shipped_env import defaults_root
from tests.unit.stealth_repo import stealth_home
from tests.unit.test_closeout_quiet import _entry
from tests.unit.test_placement_merged_archive import _complete_plan
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch
from tests.unit.test_quiet_reads_write_nothing import state
from tests.unit.test_run_cli import _brief_of, _invoke, _write_shape
from tests.unit.test_solo_publication import workspace

__all__ = ["stealth_home"]

SHAPE = """workflow: solo
schema: 2
unit: run
steps:
  - {{id: work, kind: agent, station: developer, skill: craft, emits: [{0}]}}
  - {{id: deliver, kind: agent, station: developer, skill: deliver, needs: [{0}]}}
"""
"""What the shipped shapes have: a `deliver` that takes the run's plan, or its debug journal."""
ELSEWHERE = ["unowned feature or cursor", "wrong product branch"]


@dataclass
class World:
    """A run of `feat/book` in its own workspace *wt*, and the base clone *work*."""

    tmp: Path
    wt: Path
    work: Path
    rid: str
    need: str

    @property
    def origin(self) -> Path:
        return self.tmp / "origin.git"

    @property
    def fr(self) -> Path:
        return read_space(self.wt).root

    def fresh(self) -> Path:
        """A clone made now, on `main`, that no fr command has run in."""
        at = self.tmp / "fresh"
        git(self.tmp, "clone", "-q", str(self.origin), str(at))
        return at

    def unit(self, at: Path) -> dict[str, Any]:
        return tickets.project(checkout(at), self.rid)

    def cli(self, at: Path, *argv: str) -> Any:
        return _invoke(at, self.tmp / "shipped", [a.replace("$run", self.rid) for a in argv])

    def commit(self) -> Path:
        """Commit what the feature holds on the placement branch; its checkout."""
        top = Path(git(self.fr, "rev-parse", "--show-toplevel").strip())
        git(top, "add", "-A", ".")
        git(top, "commit", "-q", "--allow-empty", "-m", "chore(fr): state")
        return top

    def publish(self) -> None:
        """`commit`, pushed."""
        git(self.commit(), "push", "-q", "origin", "HEAD")
        git(self.work, "fetch", "-q", "origin")

    def finish(self) -> None:
        """The run's last step is done."""
        run = load_run_state(self.wt, self.rid)
        steps = {**run.steps, "deliver": StepRecord(state="done")}
        save_run_state(self.wt, run.model_copy(update={"steps": steps}))


def _world(tmp: Path, monkeypatch: pytest.MonkeyPatch, placement: str, need: str) -> World:
    """A published run at its `deliver` step, whose *need* its first step emitted."""
    wt, _ = workspace(tmp, placement, shape=SHAPE.format(need))
    shipped = defaults_root(tmp / "shipped", "workflows")
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(shipped))
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    layout = layout_for(wt)
    (rid,) = layout.held("run")
    own = placement != "repo"  # there a cursor names a file by its place in the feature
    if need == "plan":
        name = layout.new_name("plan", "book")
        shutil.copytree(_complete_plan(tmp / "made", name, "plans"), layout.path("plan", name))
        layout.path("journal-plans", name).parent.mkdir(parents=True, exist_ok=True)
        entry = _entry("start", "start").model_copy(update={"scope": "plan"})
        append_journal_entry(layout.path("journal-plans", name), name, entry)
        emitted = f"plans/{layout.path('plan', name).name}" if own else layout.rel("plan", name)
    else:
        name = layout.new_name("journal-debug", "bug")
        path = layout.path("journal-debug", name)
        path.parent.mkdir(parents=True, exist_ok=True)
        append_journal_entry(
            path, name, _entry("cause", "cause").model_copy(update={"scope": "debug"})
        )
        emitted = f"debug/{path.name}" if own else layout.rel("journal-debug", name)
    run = load_run_state(wt, rid)
    steps = {**run.steps, "work": StepRecord(state="done", emitted={need: emitted})}
    save_run_state(wt, run.model_copy(update={"steps": steps, "cursor": "deliver"}))
    world = World(tmp, wt, tmp / "work", rid, need)
    (wt / "code.txt").write_text("code\n")
    git(wt, "add", "code.txt")
    git(wt, "commit", "-qm", "feat(book): code")
    git(wt, "push", "-q", "origin", "HEAD:refs/heads/feat/book")
    world.publish()
    return world


@pytest.fixture(params=["plan", "debug"])
def quiet(request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: Any) -> World:
    return _world(tmp_path, monkeypatch, "quiet", request.param)


@pytest.fixture
def planned(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    return _world(tmp_path, monkeypatch, "quiet", "plan")


def _complete(unit: dict[str, Any]) -> None:
    assert (unit["action"], unit["blockers"], unit["wake"]) == ("complete", [], None), unit
    assert (unit["publication"], unit["remote_ready"]) == ("published", False), unit


def _waits(unit: dict[str, Any], *blockers: str) -> None:
    """Today's answer from a checkout that is not the run's."""
    assert (unit["action"], unit["wake"]) == ("wait", "repair"), unit
    assert set(blockers) <= set(unit["blockers"]) and not unit["remote_ready"], unit
    assert unit["publication"] != "published"


@pytest.mark.parametrize("gone", [False, True], ids=["branch there", "branch deleted"])
@pytest.mark.parametrize("where", ["base clone", "fresh clone"])
def test_a_delivered_run_is_complete_from_a_checkout_of_no_feature(
    quiet: World, where: str, gone: bool
) -> None:
    quiet.finish()
    quiet.publish()
    if gone:
        git(quiet.origin, "branch", "-q", "-D", "feat/book")
        git(quiet.work, "fetch", "-q", "--prune", "origin")
    at = quiet.fresh() if where == "fresh clone" else quiet.work
    fr = quiet.fr if where == "base clone" else quiet.tmp / "none"
    before = state(at, fr), git(at, "for-each-ref"), git(at, "worktree", "list")

    shown = quiet.cli(at, "pickup", "--run", "$run")
    assert shown.exit_code == 0, (shown.output, shown.exception)
    first, _, brief = shown.stdout.partition("\n")
    unit = json.loads(first)["unit"]
    _complete(unit)
    assert "fr closeout feature --feature" in brief
    for said in ('"wait"', "repair", "wrong product branch", "not published", "unowned"):
        assert said not in shown.output
    for argv in (("pickup", "--run", "$run", "--json"), ("run", "status", "$run", "--json")):
        same = quiet.cli(at, *argv)
        assert same.exit_code == 0 and json.loads(same.stdout)["unit"] == unit, same.output

    assert (state(at, fr), git(at, "for-each-ref"), git(at, "worktree", "list")) == before


def test_a_delivered_run_is_complete_from_another_features_workspace(quiet: World) -> None:
    quiet.finish()
    quiet.publish()
    other = HostWorktreeTarget(quiet.work).up(profile=None, branch="feat/other").worktree
    assert layout_for(other).start()
    _complete(quiet.unit(other))


def test_a_delivered_stealth_run_is_complete_from_another_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world(tmp_path, monkeypatch, "stealth", "plan")
    ref = stealth.parse_ref(f"{tmp_path / 'track.git'}@main")
    other = HostWorktreeTarget(world.work).up(profile=None, branch="feat/other", stealth=ref)
    _waits(world.unit(other.worktree), *ELSEWHERE)
    world.finish()
    world.commit()
    _waits(world.unit(other.worktree), *ELSEWHERE)
    world.publish()
    _complete(world.unit(other.worktree))


def test_a_stealth_boundary_holds_a_delivered_run_only_where_its_code_belongs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real schema-2 run, whose every boundary left a receipt naming its product commit:
    another workspace never had that commit, and has nothing to restore once it is delivered."""
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    wt, run = workspace(tmp_path, "stealth")
    shipped = defaults_root(tmp_path / "shipped", "workflows")
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(shipped))
    rid = feature_id_of("book")
    ref = stealth.parse_ref(f"{tmp_path / 'track.git'}@main")
    up = HostWorktreeTarget(tmp_path / "work").up(profile=None, branch="feat/other", stealth=ref)

    def unit(at: Path) -> dict[str, Any]:
        return tickets.project(checkout(at), rid)

    git(wt, "commit", "--allow-empty", "-qm", "feat(book): code of this host")
    stopped = run("run", "advance", "$run", "--stop-after", "edit/one")
    assert stopped.exit_code == 0, (stopped.output, stopped.exception)
    held = unit(up.worktree)
    assert held["wake"] == "publication" and "local product" in held["blockers"][0], held

    while unit(wt)["action"] != "complete":
        done = run("run", "advance", "$run", "--continue")
        assert done.exit_code == 0, (done.output, done.exception)
    receipts = git(read_space(wt).root, "log", "--format=%B")
    assert "Fr-Commit: boundary" in receipts
    _complete(unit(up.worktree))

    said = _invoke(up.worktree, tmp_path / "shipped", ["run", "status", rid])
    assert said.exit_code == 0 and "local product" not in said.output, said.output

    git(wt, "branch", "save")
    git(wt, "reset", "-q", "--hard", "origin/main")
    for away in ((), ("switch", "-q", "-c", "elsewhere"), ("checkout", "-q", "--detach")):
        if away:
            git(wt, *away)
        own = unit(wt)
        assert own["wake"] == "publication" and "local product" in own["blockers"][0], own
        assert "local product" in run("run", "status", "$run").output


@pytest.mark.parametrize("gone", [False, True], ids=["branch there", "branch deleted"])
def test_a_delivered_repo_run_is_complete_from_main_after_its_merge(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gone: bool
) -> None:
    world = _world(tmp_path, monkeypatch, "repo", "plan")
    world.finish()
    world.publish()
    at = world.fresh()
    git(at, "merge", "-q", "--no-ff", "-m", "Merge feat/book", "origin/feat/book")
    if not gone:
        _complete(world.unit(at))  # the run's branch has it, the default ref not yet
    git(at, "push", "-q", "origin", "main")
    if gone:
        git(at, "push", "-q", "origin", "--delete", "feat/book")
    _complete(world.unit(at))


def test_a_finished_repo_run_that_was_never_pushed_waits_on_another_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = _world(tmp_path, monkeypatch, "repo", "plan")
    world.finish()
    world.commit()
    git(world.wt, "switch", "-q", "-c", "elsewhere")
    _waits(world.unit(world.wt), "wrong product branch")


def test_a_delivered_cursor_is_compared_byte_for_byte(planned: World) -> None:
    """The cursor is one fr would write otherwise today: only its bytes say it is the pushed."""
    planned.finish()
    planned.publish()
    ((_, cursor),) = layout_for(planned.wt).held("run").items()
    cursor.write_text(cursor.read_text() + "# kept\n")
    planned.commit()
    _waits(planned.unit(planned.work), *ELSEWHERE)
    planned.publish()
    _complete(planned.unit(planned.work))


def test_a_cursor_replaced_while_it_is_judged_is_not_the_pushed_one(
    planned: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The finished state was read; the pushed, unfinished cursor then took its place on disk.
    Those later bytes say nothing of the state the answer is about."""
    ((_, cursor),) = layout_for(planned.wt).held("run").items()
    pushed = cursor.read_text()
    planned.finish()
    planned.commit()
    source = checkout(planned.work)
    load = type(source).load

    def replaced(self: Any, run: str) -> Any:
        read = load(self, run)
        cursor.write_text(pushed)
        planned.commit()  # so nothing uncommitted gives the change away
        return read

    monkeypatch.setattr(type(source), "load", replaced)
    unit = tickets.projected(source, planned.rid).unit
    assert unit["action"] != "complete" and unit["publication"] != "published", unit


def test_a_delivered_cursor_with_other_line_ends_is_the_pushed_one(planned: World) -> None:
    planned.finish()
    ((_, cursor),) = layout_for(planned.wt).held("run").items()
    cursor.write_bytes(cursor.read_bytes().replace(b"\n", b"\r\n"))
    planned.publish()
    _complete(planned.unit(planned.work))


def test_an_unfinished_run_keeps_every_blocker(quiet: World) -> None:
    missing = f"unreadable or unowned {quiet.need}: unowned {quiet.need}"
    for at in (quiet.work, quiet.fresh()):
        _waits(quiet.unit(at), *ELSEWHERE, missing)


def test_a_finished_cursor_that_differs_from_the_pushed_one_keeps_every_blocker(
    quiet: World,
) -> None:
    quiet.finish()  # here alone: the pushed one is at `deliver`
    git(quiet.fr, "commit", "-qam", "chore(fr): done")
    missing = f"unreadable or unowned {quiet.need}: unowned {quiet.need}"
    _waits(quiet.unit(quiet.work), *ELSEWHERE, missing)


def test_a_finished_run_whose_pushed_cursor_cannot_be_read_waits(planned: World) -> None:
    planned.finish()
    planned.publish()
    git(planned.work, "update-ref", "-d", "refs/remotes/origin/fr")
    unit = planned.unit(planned.work)
    _waits(unit, *ELSEWHERE)
    assert "unreadable placement" in unit["publication"]


def test_an_input_missing_from_the_runs_own_feature_still_blocks(quiet: World) -> None:
    layout = layout_for(quiet.wt)
    kind = "plan" if quiet.need == "plan" else "journal-debug"
    ((_, path),) = layout.held(kind).items()
    shutil.rmtree(path) if path.is_dir() else path.unlink()
    quiet.finish()
    quiet.publish()
    for at in (quiet.work, quiet.fresh()):
        _waits(
            quiet.unit(at), *ELSEWHERE, f"unreadable or unowned {quiet.need}: unowned {quiet.need}"
        )


def test_an_interrupted_publication_is_said_of_a_delivered_run(
    planned: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    planned.finish()
    planned.publish()
    monkeypatch.setattr("fr.run.publication.waiting", lambda *a, **k: "publication pending for x")
    unit = planned.unit(planned.work)
    assert (unit["action"], unit["wake"]) == ("wait", "publication")
    assert unit["blockers"] == ["publication pending for x"] == [unit["publication"]]


@pytest.mark.parametrize("home", ["nowhere", "after the merge"])
def test_a_cursor_of_no_feature_or_recorded_after_a_merge_waits(
    planned: World, monkeypatch: pytest.MonkeyPatch, home: str
) -> None:
    from fr.artifacts.clean_layout import CleanLayout

    planned.finish()
    planned.publish()
    said = Home(planned.rid, after_merge=True) if home == "after the merge" else None
    monkeypatch.setattr(CleanLayout, "home_of", lambda self, path: said)
    _waits(planned.unit(planned.work), *ELSEWHERE)


def test_a_finished_run_with_another_blocker_waits(planned: World) -> None:
    planned.finish()
    run = load_run_state(planned.wt, planned.rid)
    save_run_state(planned.wt, run.model_copy(update={"missing_capability": "missing skill: x"}))
    planned.publish()
    _waits(planned.unit(planned.work), *ELSEWHERE, "missing skill: x")


def test_the_runs_own_workspace_on_another_branch_waits_while_unfinished(planned: World) -> None:
    git(planned.wt, "switch", "-q", "-c", "elsewhere")
    _waits(planned.unit(planned.wt), "wrong product branch")


# --- the shipped debug shape, whose `deliver` also takes the reviewed declaration -------------


def _debug_shape() -> str:
    """The shipped `fr-debugging`, whose `deliver` opens no PR and owes no evidence here."""
    shape = yaml.safe_load(
        (Path(fr.__file__).parent / "defaults" / "workflows" / "fr-debugging.yaml").read_text()
    )
    shape.pop("continuation")
    deliver = shape["steps"][-1]
    assert (deliver["id"], deliver["needs"]) == ("deliver", ["debug", "followup"])
    del deliver["emits"], deliver["evidence"]
    return yaml.safe_dump(shape, sort_keys=False)


@pytest.fixture
def debugged(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    """A debug run reviewed over its own code and at `deliver`; another commit is on `main`."""
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    root = make_repo(tmp_path)
    push_quiet_switch(root, QUIET)
    wt = HostWorktreeTarget(root).up(profile=None, branch="fix/book").worktree
    _write_shape(tmp_path / "shipped", "fr-debugging", _debug_shape())
    shipped = defaults_root(tmp_path / "shipped", "workflows")
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(shipped))
    world = World(tmp_path, wt, root, feature_id_of("book"), "debug")

    def ok(*argv: str) -> str:
        done = world.cli(wt, *argv)
        assert done.exit_code == 0, (argv, done.output, done.exception)
        return done.output

    ok("run", "start", "fr-debugging", "--branch", "fix/book")
    (wt / "code.txt").write_text("fixed\n")
    git(wt, "add", "code.txt")
    git(wt, "commit", "-qm", "fix(book): code")
    layout = layout_for(wt)
    name = layout.new_name("journal-debug", "bug")
    journal = layout.path("journal-debug", name)
    journal.parent.mkdir(parents=True, exist_ok=True)
    cause = _entry("root-cause", "cause").model_copy(update={"scope": "debug"})
    append_journal_entry(journal, name, cause)
    review = {"kind": "review", "id": "d-review", "title": "review", "body": "no findings"}
    returns: tuple[tuple[str, dict[str, Any]], ...] = (
        ("debug", {"emitted": {"debug": str(journal)},
                   "followup": {"schema_version": 1, "none": "Copy only"}}),
        ("review", {"journal": [review],
                    "evidence": {"review": "d-review", "reviewer": "independent"}}),
    )  # fmt: skip
    for step, fields in returns:
        brief = _brief_of(ok("run", "advance", "$run"))
        record = wt / brief["record"]["path"]
        record.parent.mkdir(parents=True, exist_ok=True)
        head = {"schema_version": RECORD_SCHEMA_VERSION, "run": world.rid, "step": step}
        ticket = {"ticket": brief["unit"]["ticket"], "outcome": "done"}
        record.write_text(yaml.safe_dump({**head, **ticket, **fields}))
        ok("run", "resolve", "$run", "--step", step, "--record", str(record), "--no-advance")
    _land(root, "main moves on")
    return world


def _land(root: Path, text: str) -> None:
    (root / "other.txt").write_text(text)
    git(root, "add", "other.txt")
    git(root, "commit", "-qm", text)
    git(root, "push", "-q", "origin", "main")


def _deliver(world: World) -> None:
    ticket = _brief_of(world.cli(world.wt, "run", "advance", "$run").output)["unit"]["ticket"]
    done = world.cli(
        world.wt, "run", "resolve", "$run", "--step", "deliver", "--ticket", ticket,
        "--state", "done",
    )  # fmt: skip
    assert done.exit_code == 0, (done.output, done.exception)
    world.publish()


STALE = "missing or stale independent review"


def test_a_delivered_debug_run_is_not_judged_by_the_code_of_another_checkout(
    debugged: World,
) -> None:
    _deliver(debugged)
    _complete(debugged.unit(debugged.work))
    git(debugged.origin, "update-ref", "-d", "refs/heads/fix/book")
    fresh = debugged.fresh()  # it never had the reviewed commit
    _complete(debugged.unit(fresh))
    shown = debugged.cli(fresh, "pickup", "--run", "$run")
    assert shown.exit_code == 0 and STALE not in shown.output, shown.output


def test_an_unfinished_debug_run_is_still_judged_by_the_code_read_from(debugged: World) -> None:
    debugged.publish()
    unit = debugged.unit(debugged.work)
    _waits(unit, *ELSEWHERE)
    assert any(b.startswith("unreadable followup") for b in unit["blockers"]), unit


def test_a_finished_debug_run_with_moved_code_keeps_its_answer_in_its_own_workspace(
    debugged: World,
) -> None:
    _deliver(debugged)
    (debugged.wt / "code.txt").write_text("moved\n")
    git(debugged.wt, "commit", "-qam", "fix(book): moved")
    unit = debugged.unit(debugged.wt)
    assert unit["action"] == "wait" and any(STALE in b for b in unit["blockers"]), unit


@pytest.mark.parametrize("text", ["schema_version: 1\nnone: Edited after review\n", None])
def test_a_declaration_changed_or_gone_since_its_review_still_blocks(
    debugged: World, text: str | None
) -> None:
    _deliver(debugged)
    path = layout_for(debugged.wt).path("followup", debugged.rid)
    path.unlink() if text is None else path.write_text(text)
    debugged.publish()
    for at in (debugged.work, debugged.fresh()):
        _waits(debugged.unit(at), *ELSEWHERE)
