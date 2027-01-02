"""Proof, recovery and waiver rules the Phase 2 review asked for (spec
2026-12-batch-prerequisite-ancestry R2, R9, R10, R12, R14).

Real throwaway repositories, a fake forge: a stale start's steps and a session's check read
origin's default branch from the clone and contact origin not at all; a default branch renamed
on origin is recovered by the printed `remote set-head`; a waived prerequisite's recorded
landing leaves the record; forge text is cleaned before any reader prints it; a command's way
on is to run it again, and another repository's prerequisite says what a command can do; the
printed waive and edit commands run as printed; and a waiver counts only from its own time.
"""

from __future__ import annotations

import json
import shlex
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands import triage_batch_cmd, triage_waive_cmd
from fr.gh import GhError
from fr.isolation import requires
from fr.isolation.requires import Landing, record, required
from fr.triage.batch import dependency_state, last_moved
from fr.triage.gitseam import Checkout
from fr.triage.model import Batch, load_judgements
from fr.triage.prerequisites import (
    COMMAND_AGAIN,
    NoCloneError,
    Reads,
    continuing,
    dependency_gate,
    ensure_start,
    hold_text,
    prove,
)
from fr.triage.replay import _dependency_met
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.test_triage_prerequisites import (
    DISPATCHED,
    OTHER,
    REPO,
    Forge,
    _hold,
    batch,
    commands,
    facts,
    git,
    merged,
    origin,
    proof_of,
)
from tests.unit.test_triage_prerequisites import _hermetic as _hermetic  # an autouse fixture

LATER = "2026-12-30T10:00:00Z"


def _waiver(dep: str, stage: str, at: str = LATER) -> dict[str, str]:
    return {"prerequisite": dep, "stage": stage, "reason": "done by hand", "at": at}


def _cancelled(bid: str, n: int, at: str = "2026-12-29T12:00:00Z") -> Batch:
    start = min(DISPATCHED, at.replace("10:00", "09:00"))
    event = {"kind": "dispatch", "at": start, "runner": "herdr", "handle": bid,
             "branch": f"feat/batch-{bid}"}  # fmt: skip
    return batch(bid, n, events=[event, {"kind": "cancel", "at": at, "reason": "dropped"}])


def test_no_proof_or_session_check_contacts_origin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2a-r5, p2b-r5: the stale start's steps and `continuing` name the default branch the
    clone knows; `git ls-remote` is never run."""
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/batch-b")
    _, landing = o.land("feat/batch-a")
    forge = Forge()
    forge.merged(REPO, 1, landing)
    calls: list[Any] = []

    def network(*args: Any, **kwargs: Any) -> Any:
        calls.append(args)
        raise AssertionError("origin contacted")

    monkeypatch.setattr(requires, "run_network", network)
    hold = _hold(o, forge, facts((REPO, 1, "a"), open_=(2,)))
    assert hold.kind == "stale-start" and "origin/main" in hold.recovery
    record(o.clone, "feat/batch-b", [Landing(landing, "a")])
    why = continuing(o.clone, "feat/batch-b", COMMAND_AGAIN)
    assert why is not None and "origin/main" in why and why.endswith(f"Then {COMMAND_AGAIN}.")
    assert calls == []


def test_a_default_branch_renamed_on_origin_is_recovered_as_printed(tmp_path: Path) -> None:
    """p2a-r8: origin's default is now `trunk`; the fetch prunes `origin/main`, so the clone
    cannot name its default branch: the hold prints `remote set-head origin --auto`, and run
    as printed, the proof passes."""
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-a")
    git(o.bare, "branch", "-m", "main", "trunk")
    git(o.bare, "symbolic-ref", "HEAD", "refs/heads/trunk")
    forge = Forge()
    forge.merged(REPO, 1, landing, base="trunk")
    world = facts((REPO, 1, "a"), open_=(2,))
    hold = _hold(o, forge, world)
    assert hold.kind == "fetch-failed" and "default branch changed" in hold.recovery
    assert hold.yours
    [set_head, *_] = commands(hold.recovery)
    assert set_head == f"git -C {o.clone} remote set-head origin --auto"
    subprocess.run(set_head, shell=True, check=True, capture_output=True)  # as printed
    proof = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    assert proof.hold is None and proof.landings == (Landing(landing, "a"),)


def test_a_waived_prerequisites_recorded_landing_leaves_the_record(tmp_path: Path) -> None:
    """p2a-r9: `b`'s branch records `a`'s landing and lacks it; once `a` is waived the proof
    passes, `ensure_start` takes the entry out, and the session continues."""
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/batch-b")
    _, landing = o.land("feat/batch-a")
    record(o.clone, "feat/batch-b", [Landing(landing, "a")])
    forge = Forge()
    forge.merged(REPO, 1, landing)
    b = batch("b", 2, after=["a"], waivers=[_waiver("a", "merged")])
    proof = proof_of(b, [merged("a", 1)], facts((REPO, 1, "a"), open_=(2,)), forge, {REPO: o})
    assert proof.hold is None and proof.waived == ("a",)
    assert proof.dropped == (Landing(landing, "a"),)
    ensure_start(proof, Checkout(o.clone))
    assert required(o.clone, "feat/batch-b") == ()
    assert continuing(o.clone, "feat/batch-b") is None


SECRET = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"


def test_forge_text_in_a_hold_is_cleaned_for_every_reader(tmp_path: Path) -> None:
    """p2b-r2: a token and terminal control characters in a forge error never reach a
    hold's text, whoever prints it."""
    o = origin(tmp_path)
    forge = Forge()
    forge.merged(REPO, 1, "a" * 40)
    forge.error = GhError(f"https://x-access-token:{SECRET}@github.com/x \x1b[31mred\u202e")
    text = hold_text(_hold(o, forge, facts((REPO, 1, "a"), open_=(2,))))
    assert SECRET not in text and "\x1b" not in text and "\u202e" not in text
    assert "\\x1b" in text and "\\u202e" in text


def test_a_command_says_run_it_again_and_what_to_do_for_another_repo(tmp_path: Path) -> None:
    """p2a-r7, p2b-r9: a command reading no clone of the prerequisite's repository says to let
    the driver start it with that clone, or waive or remove it, with commands that carry the
    scope; never a pass that will not come."""
    forge = Forge()
    forge.merged(OTHER, 1, "f" * 40)

    def clone(repo: str) -> Checkout:
        raise NoCloneError(repo, "this command reads no clone of it")

    scope = ("--org", "example-org", "--dir", str(tmp_path))
    reads = Reads(forge.view, clone, True, {}, lambda d: "", scope, command=True)
    b = batch("b", 2, after=["a"])
    proof = prove(b, [merged("a", 1, repo="other"), b], facts((OTHER, 1, "a"), open_=(2,)), reads)
    assert proof.hold is not None and proof.hold.yours
    text = proof.reason or ""
    assert "the next pass" not in text and f"--checkout {OTHER}=<path>" in text
    assert f"fr triage batch waive b --after a --reason '<why>' {shlex.join(scope)}" in text
    assert f"fr triage batch edit b --no-after {shlex.join(scope)}" in text


def _state(tmp_path: Path, *batches: Batch) -> Path:
    world = facts(open_=(1, 2))
    (tmp_path / "facts.json").write_text(json.dumps(world.to_json()), encoding="utf-8")
    data = {
        "schema": 21,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {k: {"tier": 1} for b in batches for k in b.ids},
        "batches": [b.model_dump(mode="json", exclude_defaults=True) for b in batches],
    }
    (tmp_path / "judgements.yaml").write_text(yaml.safe_dump(data, sort_keys=False), "utf-8")
    return tmp_path


def _run(printed: str) -> Any:
    args = shlex.split(printed)
    assert args[0] == "fr"
    return CliRunner().invoke(app, args[1:])


def test_the_printed_waive_and_edit_commands_run_as_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2b-r8, p2b-r7: the blocked text's waive runs as printed and records the waiver; the
    edit runs as printed and takes the waiver of the prerequisite it removes with it, so adding
    it back waits for it again."""
    client = FakeGhClient()
    for n in (1, 2):
        client.add_issue(REPO, n)
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: client)
    a, b = _cancelled("a", 1), batch("b", 2, after=["a"])
    state = _state(tmp_path, a, b)
    world = facts(open_=(1, 2))
    scope = ("--org", "example-org", "--dir", str(state))
    gate = dependency_gate(b, {"a": a, "b": b}, {"a": "cancelled"}, {}, {}, scope)
    assert gate is not None and gate[0] == "blocked"
    waive, edit = [c for c in commands(gate[1]) if c.startswith("fr ")]
    result = _run(waive.replace("'<why>'", "'done by hand'"))
    assert result.exit_code == 0, result.output
    [after] = [x for x in load_judgements(state / "judgements.yaml").batches if x.id == "b"]
    assert [w.prerequisite for w in after.waivers] == ["a"]
    assert dependency_state(after, "a", [a, after], world) == "satisfied"
    result = _run(edit)
    assert result.exit_code == 0, result.output
    [after] = [x for x in load_judgements(state / "judgements.yaml").batches if x.id == "b"]
    assert after.after == [] and after.waivers == []
    back = after.model_copy(update={"after": ["a"]})
    assert dependency_state(back, "a", [a, back], world) == "unsatisfiable"


def test_a_waiver_older_than_the_prerequisites_last_move_does_not_count() -> None:
    """p2b-r7: `a` was waived as cancelled, then dispatched again and cancelled again: the old
    waiver is no answer to the new cancel."""
    world = facts(open_=(1, 2))
    old = _waiver("a", "cancelled", "2026-12-29T13:00:00Z")
    a = _cancelled("a", 1, at="2026-12-29T12:00:00Z")
    b = batch("b", 2, after=["a"], waivers=[old])
    assert dependency_state(b, "a", [a, b], world) == "satisfied"
    again = [*a.events, {"kind": "dispatch", "at": "2026-12-29T14:00:00Z", "runner": "herdr",
             "handle": "a", "branch": "feat/batch-a"},
             {"kind": "cancel", "at": "2026-12-29T15:00:00Z", "reason": "again"}]  # fmt: skip
    a2 = batch("a", 1, events=[e if isinstance(e, dict) else e.model_dump(mode="json")
                                for e in again])  # fmt: skip
    assert last_moved(a2) == datetime.fromisoformat("2026-12-29T15:00:00+00:00")
    assert dependency_state(b, "a", [a2, b], world) == "unsatisfiable"


def test_the_replay_ends_a_waived_wait_at_the_waiver() -> None:
    """p2b-r10: the dependent's wait ends at the waiver, not at the prerequisite's cancel."""
    world = facts(open_=(1, 2))
    a = _cancelled("a", 1, at="2026-12-05T10:00:00Z")
    b = batch("b", 2, after=["a"], waivers=[_waiver("a", "cancelled")])
    now = datetime.fromisoformat("2026-12-31T00:00:00+00:00")
    met = _dependency_met(b, a, [a, b], world, None, None, now)  # type: ignore[arg-type]
    assert met == datetime.fromisoformat("2026-12-30T10:00:00+00:00")


def test_a_proposed_batch_whose_branch_is_on_origin_is_held_not_refused(tmp_path: Path) -> None:
    """p2a-r4: the driver holds a proposed batch whose branch someone already pushed (a dispatch
    would refuse it, ending the pass); the way on adopts or cancels, and deletes nothing."""
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-a")
    git(o.dev, "switch", "-q", "-c", "feat/batch-b", "main")
    git(o.dev, "push", "-q", "origin", "feat/batch-b")
    forge = Forge()
    forge.merged(REPO, 1, landing)
    world = facts((REPO, 1, "a"), open_=(2,))
    proof = proof_of(batch("b", 2, after=["a"]), [merged("a", 1)], world, forge, {REPO: o})
    hold = proof.hold
    assert hold is not None and hold_text(hold).startswith("its start is not proven (branch-taken)")
    assert hold.yours
    assert hold.kind == "branch-taken" and hold.found == "feat/batch-b is already on origin"
    text = hold.recovery
    assert "fr triage batch adopt b --tab <tab> --branch feat/batch-b" in text
    assert "fr triage batch cancel b" in text
    assert "push" not in text and "delete" not in text and "branch -D" not in text


def test_a_waiver_is_stamped_no_earlier_than_the_prerequisites_last_move(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r3: the prerequisite's cancel was stamped by a clock ahead of this one: the waiver
    takes that time, so it counts as soon as it is printed."""
    client = FakeGhClient()
    for n in (1, 2):
        client.add_issue(REPO, n)
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: client)
    monkeypatch.setattr(
        triage_waive_cmd, "_now", lambda: datetime.fromisoformat("2026-12-29T12:00:00+00:00")
    )
    a = _cancelled("a", 1, at="2026-12-29T12:00:05Z")  # five seconds ahead of the waiver's clock
    b = batch("b", 2, after=["a"])
    state = _state(tmp_path, a, b)
    scope = ("--org", "example-org", "--dir", str(state))
    result = _run(f"fr triage batch waive b --after a --reason skew {shlex.join(scope)}")
    assert result.exit_code == 0, result.output
    [after] = [x for x in load_judgements(state / "judgements.yaml").batches if x.id == "b"]
    assert dependency_state(after, "a", [a, after], facts(open_=(1, 2))) == "satisfied"


def test_a_removed_prerequisites_recorded_landing_leaves_the_record(tmp_path: Path) -> None:
    """p2-r12: `b` waits for `c` now; its branch's record still names the landing of `a`,
    which it no longer waits for, and lacks it: the proof takes it out instead of holding."""
    o = origin(tmp_path)
    gone = "e" * 40  # a's landing, which b's branch lacks
    _, landing = o.land("feat/batch-c")
    forge = Forge()
    forge.merged(REPO, 3, landing)
    git(o.clone, "fetch", "-q", "origin")
    git(o.clone, "branch", "feat/batch-b", "origin/main")
    record(o.clone, "feat/batch-b", [Landing(gone, "a")])
    world = facts((REPO, 1, "a"), (REPO, 3, "c"), open_=(2,))
    b = batch("b", 2, after=["c"])
    proof = proof_of(b, [merged("a", 1), merged("c", 3)], world, forge, {REPO: o})
    assert proof.hold is None and proof.dropped == (Landing(gone, "a"),)


def test_with_origin_head_unset_continuing_gives_the_steps_in_words(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r16: the session check names no default branch it cannot read locally, and asks
    origin nothing."""
    o = origin(tmp_path)
    git(o.clone, "branch", "feat/batch-b")
    _, landing = o.land("feat/batch-a")
    record(o.clone, "feat/batch-b", [Landing(landing, "a")])
    git(o.clone, "remote", "set-head", "origin", "--delete")

    def network(*args: Any, **kwargs: Any) -> Any:
        raise AssertionError("origin contacted")

    monkeypatch.setattr(requires, "run_network", network)
    why = continuing(o.clone, "feat/batch-b")
    assert why is not None and "has no origin/HEAD, so fr names no default branch" in why


def test_the_way_on_names_the_retry_limit_the_pacer_keeps() -> None:
    """p2-r10: the hold's text says how many quiet passes still ask again, truthfully."""
    from fr.triage.pacing import QUEUE_TRIES
    from fr.triage.prerequisites import AGAIN

    # p2-r19: counted per hold, whatever changed; an unread obligation's wait says it too
    assert f"for {QUEUE_TRIES} passes; after that, the next pass that plans does" in AGAIN
