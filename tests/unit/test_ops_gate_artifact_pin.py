"""The artifact pin under quiet and stealth (spec 2026-12-01-gate-blockers-shared R7, R8).

The artifact checkout is a REAL git clone of a local bare origin on branch `fr` (the quiet
`fr` worktree's stand-in); the gate's other ports are `test_ops_gate`'s fakes.
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops import gate as gate_mod
from fr.ops import placement as ops_placement
from fr.ops.gate import HostGateState, StageFailed
from fr.placement.old_layout import OldLayout

from tests.unit.settings_repo import feature_path, git
from tests.unit.test_ops_gate import HEAD, _gate
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture
from tests.unit.test_ops_gate_quiet import _home as _home  # noqa: F401 — HOME per test
from tests.unit.test_ops_gate_quiet import quiet_gate as quiet_gate  # noqa: F401 — the fixture

FEATURE, OTHER = "features/2026-12/x", "features/2026-12/y"
CLAIM = (
    "fr_schema: 1\nbranch: feat/x\nformerly:\n  spec: 2026-10-22-s\n  plans: {p: p}\n"
    "  runs: {x: run-1}\n"
)
"""Feature x, whose spec, plan and run still go by the names the stage's fakes give them."""


def _commit(repo: Path, rel: str, text: str, message: str = "c") -> str:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", message)
    return git(repo, "rev-parse", "HEAD").strip()


@pytest.fixture
def artifact(tmp_path: Path) -> tuple[Path, Path]:
    """(a second clone that pushes, the artifact checkout), both on `fr`."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "fr", str(origin))
    seed = tmp_path / "seed"
    git(tmp_path, "clone", "-q", str(origin), str(seed))
    git(seed, "checkout", "-q", "-b", "fr")
    _commit(seed, f"{FEATURE}/feature.yaml", CLAIM, "the feature")
    git(seed, "push", "-q", "origin", "fr")
    checkout = tmp_path / "fr-wt"
    git(tmp_path, "clone", "-q", "-b", "fr", str(origin), str(checkout))
    return seed, checkout


def _head(repo: Path) -> str:
    return git(repo, "rev-parse", "HEAD").strip()


def _quiet(gate: gate_mod.Gate, checkout: Path) -> None:
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=checkout / FEATURE
    )


# ------------------------------------------------------------- the artifact checkout


def test_fast_forward_brings_the_checkout_to_a_commit_pushed_elsewhere(
    artifact: tuple[Path, Path],
) -> None:
    seed, checkout = artifact
    pushed = _commit(seed, f"{FEATURE}/a.txt", "a\n")
    git(seed, "push", "-q", "origin", "fr")
    co = ops_placement.ArtifactCheckout(checkout, FEATURE)
    assert co.fetch_and_fast_forward() == pushed
    assert co.head() == pushed == _head(checkout)


def test_fast_forward_refuses_a_local_commit_the_remote_lacks(
    artifact: tuple[Path, Path],
) -> None:
    _, checkout = artifact
    local = _commit(checkout, f"{FEATURE}/b.txt", "b\n")
    co = ops_placement.ArtifactCheckout(checkout, FEATURE)
    with pytest.raises(StageFailed) as caught:
        co.fetch_and_fast_forward()
    assert caught.value.code == 2
    assert "origin" in caught.value.why
    assert _head(checkout) == local


def test_the_checkout_reads_files_and_ancestry(artifact: tuple[Path, Path]) -> None:
    seed, checkout = artifact
    first = _head(checkout)
    second = _commit(checkout, f"{FEATURE}/c.txt", "c\n")
    co = ops_placement.ArtifactCheckout(checkout, FEATURE)
    assert co.show(second, f"{FEATURE}/c.txt") == "c\n"
    assert co.show(first, f"{FEATURE}/c.txt") is None
    assert f"{FEATURE}/c.txt" in co.list_files(second, FEATURE)
    assert co.is_ancestor(first, second) and not co.is_ancestor(second, first)
    assert co.is_commit(first) and not co.is_commit("d" * 40)


def test_artifact_checkout_is_none_under_repo(ops_root: Path) -> None:
    gate, *_ = _gate(ops_root)
    assert ops_placement.artifact_checkout(gate) is None


def test_artifact_checkout_names_the_feature_root_below_its_toplevel(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    _, checkout = artifact
    gate, *_ = _gate(ops_root)
    _quiet(gate, checkout)
    co = ops_placement.artifact_checkout(gate)
    assert co is not None
    assert co.toplevel.resolve() == checkout.resolve()
    assert co.feature_rel == FEATURE


def test_artifact_checkout_refuses_a_quiet_target_with_no_feature_root(ops_root: Path) -> None:
    gate, *_ = _gate(ops_root)
    gate.target = dataclasses.replace(gate.target, placement="quiet", owner_branch="feat/x")
    with pytest.raises(StageFailed) as caught:
        ops_placement.artifact_checkout(gate)
    assert caught.value.code == 2


# ------------------------------------------------------------------ host state


def test_the_pin_and_the_seen_commit_round_trip(tmp_path: Path) -> None:
    state = HostGateState(tmp_path / "s.json")
    assert state.artifact_pin() is None and state.artifact_seen() is None
    state.set_artifact_pin("a" * 40)
    state.set_artifact_seen("b" * 40)
    state.mark(1, head=HEAD)
    again = HostGateState(tmp_path / "s.json")
    assert (again.artifact_pin(), again.artifact_seen()) == ("a" * 40, "b" * 40)
    assert again.stages() == {1}


def test_an_old_state_file_has_no_pin(tmp_path: Path) -> None:
    path = tmp_path / "s.json"
    path.write_text(json.dumps({"stages": [1, 2], "head": HEAD}))
    state = HostGateState(path)
    assert state.artifact_pin() is None and state.artifact_seen() is None


# ------------------------------------------------------------------ stage 1 (R7)


class _StopError(Exception):
    pass


def test_stage_1_records_the_pin_before_it_reads_any_evidence(
    ops_root: Path, artifact: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    seed, checkout = artifact
    pushed = _commit(seed, f"{FEATURE}/a.txt", "a\n")
    git(seed, "push", "-q", "origin", "fr")
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")  # a host worktree (review p5-r1)
    gate, host, *_ = _gate(ops_root)
    _quiet(gate, checkout)
    seen: list[tuple[str | None, int]] = []

    def apply_phase(g: gate_mod.Gate, phase: str, instance: str | None = None) -> None:
        seen.append((g.state.artifact_pin(), len(host.calls)))
        raise _StopError

    def materialise(_co: object, ref: str, paths: list[str]) -> Path:  # the ops-gap read
        seen.append((gate.state.artifact_pin(), -1))  # at the pin, after it is recorded
        raise _StopError  # the first evidence read (a read error there refuses, l-errors-r5)

    monkeypatch.setattr(gate_mod, "apply_phase", apply_phase)
    monkeypatch.setattr(ops_placement.ArtifactCheckout, "materialise", materialise)
    with pytest.raises(_StopError):
        gate_mod.stage_1(gate)
    assert [pin for pin, _ in seen] == [pushed]
    assert gate.state.artifact_seen() == pushed
    assert _head(checkout) == pushed

    # a rerun never moves the pin, whatever the artifact branch gained since
    _commit(seed, f"{FEATURE}/later.txt", "later\n")
    git(seed, "push", "-q", "origin", "fr")
    seen.clear()
    with pytest.raises(_StopError):
        gate_mod.stage_1(gate)
    assert gate.state.artifact_pin() == pushed
    assert [pin for pin, _ in seen] == [pushed]


def test_stage_1_refuses_when_the_artifact_branch_cannot_fast_forward(
    ops_root: Path, artifact: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    _, checkout = artifact
    _commit(checkout, f"{FEATURE}/b.txt", "b\n")  # never pushed
    monkeypatch.setattr(ops_placement, "reuse_problem", lambda t, b: None)
    gate, host, *_ = _gate(ops_root)
    _quiet(gate, checkout)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_1(gate)
    assert caught.value.code == 2
    assert gate.state.artifact_pin() is None
    assert not [a for a, _ in host.calls if a[:2] == ["isolation", "up"]]


def test_stage_1_records_no_pin_under_repo(ops_root: Path) -> None:
    gate, *_ = _gate(ops_root)
    gate_mod.stage_1(gate)
    assert gate.state.artifact_pin() is None and gate.state.artifact_seen() is None


# ------------------------------------------------- the tester stage's own pin (R7)


@pytest.mark.parametrize(
    ("devops", "touched", "pinned"),
    [(False, False, True), (True, False, False), (False, True, False)],
    ids=["archive-walk-records", "ops-stage-owns-it", "walked-before-any-pin"],
)
def test_the_tester_walk_records_the_pin_only_when_it_owns_the_evidence_branch(
    ops_root: Path,
    artifact: tuple[Path, Path],
    devops: bool,
    touched: bool,
    pinned: bool,
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import _setup

    _, checkout = artifact
    gate, *_ = _setup(ops_root, devops=devops)
    _quiet(gate, checkout)
    if touched:
        gate.tester.mark_passed("tester")
    tg.record_pin(gate)
    assert (gate.state.artifact_pin() == _head(checkout)) is pinned
    assert (gate.state.artifact_pin() is None) is not pinned


def test_an_untouched_tester_state_is_one_with_no_start_pass_or_finish(tmp_path: Path) -> None:
    from fr.tester.state import HostTesterState

    state = HostTesterState(tmp_path / "t.json")
    assert state.untouched()
    state.start(1)
    assert not state.untouched()


# ------------------------------------- one exclusions read for every head reader (R7, R8)


def _walked_fragment(ops_root: Path, evidence: str) -> tuple[str, str]:
    """(the name, the text) of the ops workspace's fragment with one walk on row r1."""
    import yaml

    (frag,) = (ops_root / "docs/acceptance/features").glob("*.yaml")
    data = yaml.safe_load(frag.read_text())
    walk = {"strategy": "live", "harness": "operator", "model": "human", "outcome": "pass",
            "at": "2026-12-01T10:00:00Z", "evidence": evidence}  # fmt: skip
    data["rows"][0]["walks"] = [walk]
    return frag.name, yaml.safe_dump(data, sort_keys=False)


def _entry_text(tmp: Path, scope: str, slug: str, eid: str, kind: str = "discovery") -> str:
    from fr.journal.model import JournalEntry, append_journal_entry

    path = tmp / f"{scope}-{slug}-{eid}.md"
    entry = JournalEntry(kind=kind, scope=scope, id=eid, created="2026-12-01T10:00:00+00:00",
                         title=f"{eid} title", body="x")  # fmt: skip
    append_journal_entry(path, slug, entry)
    return path.read_text()


SPEC_JOURNAL = f"{FEATURE}/spec-journal.md"
PLAN_JOURNAL = f"{FEATURE}/plans/p/journal.md"


@pytest.fixture
def pinned(
    ops_root: Path, artifact: tuple[Path, Path], tmp_path: Path
) -> tuple[gate_mod.Gate, object, Path]:
    """A quiet gate whose pin carries a walk on r1 (in this feature's fragment and in
    another feature's), the spec-journal entry `test-plan-step-1` and a plan-journal entry
    `op-pre-1`; its tree is the fake ops workspace."""
    _, checkout = artifact
    name, text = _walked_fragment(ops_root, "at the pin")
    _commit(checkout, f"{FEATURE}/acceptance.yaml", text)
    _commit(checkout, f"{OTHER}/acceptance.yaml", text)
    _commit(
        checkout, SPEC_JOURNAL, _entry_text(tmp_path, "spec", "2026-10-22-s", "test-plan-step-1")
    )
    _commit(checkout, PLAN_JOURNAL, _entry_text(tmp_path, "plan", "p", "op-pre-1"))
    gate, _, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, checkout)
    gate.state.set_artifact_pin(_head(checkout))
    return gate, tree, checkout


def _walk_evidence(walks: dict[str, set[object]]) -> set[str]:
    return {w.evidence for ws in walks.values() for w in ws}  # type: ignore[attr-defined]


def test_the_pins_walks_and_entries_are_excluded(
    pinned: tuple[gate_mod.Gate, object, Path],
) -> None:
    gate, tree, _ = pinned
    ex = ops_placement.exclusions(gate, tree)  # type: ignore[arg-type]
    assert _walk_evidence(ex.walks) == {"at the pin"}
    assert "test-plan-step-1" in ex.entries_spec
    assert "op-pre-1" in ex.entries_plan


def test_evidence_committed_after_the_pin_counts(
    pinned: tuple[gate_mod.Gate, object, Path], ops_root: Path, tmp_path: Path
) -> None:
    gate, tree, checkout = pinned
    name, text = _walked_fragment(ops_root, "after the pin")
    _commit(checkout, f"{FEATURE}/acceptance.yaml", text)
    _commit(
        checkout, SPEC_JOURNAL, _entry_text(tmp_path, "spec", "2026-10-22-s", "test-plan-step-2")
    )
    ex = ops_placement.exclusions(gate, tree)  # type: ignore[arg-type]
    assert _walk_evidence(ex.walks) == {"at the pin"}
    assert "test-plan-step-2" not in ex.entries_spec


def test_the_head_readers_go_through_the_one_read(
    pinned: tuple[gate_mod.Gate, object, Path],
) -> None:
    gate, tree, _ = pinned
    at_head, walks = gate_mod._head_exclusions(gate, tree)  # type: ignore[arg-type]
    assert "test-plan-step-1" in at_head and _walk_evidence(walks) == {"at the pin"}
    assert "op-pre-1" in gate_mod._excluded(gate, tree)("pre")  # type: ignore[arg-type]


def test_a_step_outcome_the_pin_carries_is_still_owed(
    pinned: tuple[gate_mod.Gate, object, Path], ops_root: Path
) -> None:
    """The ops workspace carries `test-plan-step-1` (ran) for the devops step; the pin
    carries the same entry, so inside the stage the step is still owed."""
    from tests.unit.test_ops_gate import FakeTree

    gate, tree, _ = pinned
    FakeTree(ops_root).fr(["closeout", "outcome", "--run", "run-1", "--step", "1", "--ran"])
    owed = gate_mod._owed_items(gate, tree, "ops-post")  # type: ignore[arg-type]
    assert any("step 1" in i.line for i in owed), [i.line for i in owed]


def test_a_step_outcome_after_the_pin_discharges_it(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    from tests.unit.test_ops_gate import FakeTree

    _, checkout = artifact
    gate, _, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, checkout)
    gate.state.set_artifact_pin(_head(checkout))
    FakeTree(ops_root).fr(["closeout", "outcome", "--run", "run-1", "--step", "1", "--ran"])
    owed = gate_mod._owed_items(gate, tree, "ops-post")
    assert not any("step 1" in i.line for i in owed), [i.line for i in owed]


MANUAL_PHASE = """schema_version: 2
phase:
  number: 2
  title: Manual phase
  tag: manual
  depends_on: []
  tracking_issue: null
  tier: standard
  skeleton: true
  files: []
tasks:
  - number: 1
    title: Do it by hand
    steps:
      - id: P2.T1.S1
        text: by hand
state:
  steps:
    P2.T1.S1:
      state: x
      ticked_at: null
      note: null
  completion:
    at: null
    note: null
    observed_prs: []
"""


def test_a_manual_tick_the_pin_carries_is_excluded(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    from tests.unit.test_ops_gate import PLAN

    _, checkout = artifact
    (ops_root / PLAN / "02.yaml").write_text(MANUAL_PHASE)
    _commit(checkout, f"{FEATURE}/plans/p/02.yaml", MANUAL_PHASE)
    gate, _, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, checkout)
    gate.state.set_artifact_pin(_head(checkout))
    assert ops_placement.exclusions(gate, tree).manual_ticks == {2}


def _refused(gate: gate_mod.Gate, tree: object) -> StageFailed:
    with pytest.raises(StageFailed) as caught:
        ops_placement.exclusions(gate, tree)  # type: ignore[arg-type]
    assert caught.value.code == 2
    return caught.value


def test_no_pin_refuses_naming_artifact_pin(pinned: tuple[gate_mod.Gate, object, Path]) -> None:
    gate, tree, _ = pinned
    data = json.loads(gate.state.path.read_text())  # type: ignore[attr-defined]
    del data["artifact_pin"]
    gate.state.path.write_text(json.dumps(data))  # type: ignore[attr-defined]
    why = _refused(gate, tree).why
    assert "stage 1 records it itself (`fr ops gate --run run-1 --yes`)" in why  # no write yet


def test_a_pin_the_checkout_does_not_know_refuses(
    pinned: tuple[gate_mod.Gate, object, Path],
) -> None:
    gate, tree, _ = pinned
    gate.state.set_artifact_pin("d" * 40)
    assert "stage 1 records it itself" in _refused(gate, tree).why


def test_a_pin_off_the_artifact_tip_refuses(pinned: tuple[gate_mod.Gate, object, Path]) -> None:
    gate, tree, checkout = pinned
    tip = _head(checkout)
    git(checkout, "checkout", "-q", "-b", "side")
    side = _commit(checkout, f"{FEATURE}/side.txt", "s\n")
    git(checkout, "checkout", "-q", "fr")
    assert tip == _head(checkout)
    gate.state.set_artifact_pin(side)
    assert "not an ancestor" in _refused(gate, tree).why


def test_a_fragment_at_the_pin_that_does_not_parse_refuses(
    pinned: tuple[gate_mod.Gate, object, Path],
) -> None:
    gate, tree, checkout = pinned
    _commit(checkout, f"{OTHER}/acceptance.yaml", "rows: [unclosed\n")
    gate.state.set_artifact_pin(_head(checkout))
    assert f"{OTHER}/acceptance.yaml" in _refused(gate, tree).why


def test_a_journal_at_the_pin_that_does_not_parse_refuses(
    pinned: tuple[gate_mod.Gate, object, Path],
) -> None:
    gate, tree, checkout = pinned
    _commit(checkout, PLAN_JOURNAL, "<!-- fr:journal scope=plan id=x -->\n")
    gate.state.set_artifact_pin(_head(checkout))
    assert "plans/p/journal.md" in _refused(gate, tree).why


def test_the_tester_walkers_head_readers_refuse_without_a_pin(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import _setup

    _, checkout = artifact
    gate, _, tree, *_ = _setup(ops_root, devops=False)
    _quiet(gate, checkout)
    with pytest.raises(StageFailed) as caught:
        tg._steps(gate, tree, "tester")
    assert caught.value.code == 2
    # a walk on its own evidence branch pins itself (l-docs-accuracy-r1): no --artifact-pin
    assert "fr tester gate --run run-1 --yes" in caught.value.why
    assert "--artifact-pin" not in caught.value.why
    gate.state.set_artifact_pin(_head(checkout))
    assert tg._steps(gate, tree, "tester")  # the same read, with the pin's sets


# --------------------------------------------- recording a pin after the merge (R8)

LATER_PLAN_JOURNAL = f"{FEATURE}/after-merge/plan-journal-p.md"
LATER_SPEC_JOURNAL = f"{FEATURE}/after-merge/spec-journal.md"


def _stage_entry(repo: Path, rel: str, scope: str, slug: str, eid: str) -> str:
    """Append entry *eid* to the journal at *rel* in *repo* and commit it; the commit."""
    from fr.journal.model import JournalEntry, append_journal_entry

    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = JournalEntry(
        kind="decision",
        scope=scope,  # type: ignore[arg-type]
        id=eid,
        created="2026-12-01T11:00:00+00:00",
        title="by the stage",
        body="x",
    )
    append_journal_entry(path, slug, entry)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", f"stage wrote {eid}")
    return _head(repo)


def _staged(
    ops_root: Path, artifact: tuple[Path, Path], rel: str, scope: str, slug: str, eid: str
) -> tuple[gate_mod.Gate, Path, str, str]:
    """The artifact branch on origin, pushed from elsewhere: A (the feature's last commit),
    S (the stage's first write: *eid*), then a later stage write. The artifact checkout has
    fetched none of it. Returns (the gate, the checkout, A, S)."""
    seed, checkout = artifact
    before = _commit(seed, f"{FEATURE}/notes.txt", "the feature\n")
    first = _stage_entry(seed, rel, scope, slug, eid)
    _stage_entry(seed, PLAN_JOURNAL, "plan", "p", "gate-stage-1-2")
    git(seed, "push", "-q", "origin", "fr")
    gate, *_ = _gate(ops_root, up=True)
    _quiet(gate, checkout)
    return gate, checkout, before, first


def _record_refused(gate: gate_mod.Gate, sha: str) -> str:
    with pytest.raises(StageFailed) as caught:
        ops_placement.record_pin(gate, sha)
    assert caught.value.code == 2
    return caught.value.why


@pytest.mark.parametrize(
    ("rel", "scope", "slug", "eid", "ledger"),
    [
        (PLAN_JOURNAL, "plan", "p", "gate-stage-1", True),
        (LATER_PLAN_JOURNAL, "plan", "p", "gate-stage-1", True),
        (LATER_SPEC_JOURNAL, "spec", "2026-10-22-s", "gate-stage-1", True),
        (PLAN_JOURNAL, "plan", "p", "op-trust-1", False),
        (PLAN_JOURNAL, "plan", "p", "op-pre-1", False),
        (SPEC_JOURNAL, "spec", "2026-10-22-s", "test-plan-step-1", False),
        (LATER_SPEC_JOURNAL, "spec", "2026-10-22-s", "test-plan-step-2-2", False),
    ],
    ids=["ledger", "later-plan", "later-spec", "trust", "op", "outcome", "later-outcome"],
)
def test_record_pin_accepts_only_the_commit_before_the_first_ledger_entry(
    ops_root: Path,
    artifact: tuple[Path, Path],
    rel: str,
    scope: str,
    slug: str,
    eid: str,
    ledger: bool,
) -> None:
    """The pin is the parent of the commit adding the earliest `gate-stage-<n>` entry
    (R8): an outcome, op or trust entry before it is one a feature run writes too, so it
    does not move the pin earlier."""
    gate, checkout, before, first = _staged(ops_root, artifact, rel, scope, slug, eid)
    wanted, other = (before, first) if ledger else (first, before)
    local = (_head(checkout), git(checkout, "status", "--porcelain"))
    owner = git(checkout, "rev-list", "--max-parents=0", "HEAD").strip()
    for wrong in (owner, other, git(checkout, "rev-parse", "origin/fr").strip()):
        why = _record_refused(gate, wrong)
        assert wanted in why, why
    assert gate.state.artifact_pin() is None
    ops_placement.record_pin(gate, wanted)
    assert (gate.state.artifact_pin(), gate.state.artifact_seen()) == (wanted, wanted)
    assert (_head(checkout), git(checkout, "status", "--porcelain")) == local  # never moved
    ops_placement.record_pin(gate, wanted)  # the same pin again: nothing to change


def test_record_pin_with_no_stage_write_names_stage_1(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    seed, checkout = artifact
    _commit(seed, f"{FEATURE}/notes.txt", "the feature\n")
    git(seed, "push", "-q", "origin", "fr")
    gate, *_ = _gate(ops_root, up=True)
    _quiet(gate, checkout)
    why = _record_refused(gate, _head(seed))
    assert "fr ops gate --run run-1 --yes" in why


def test_record_pin_refuses_when_the_fetch_fails(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    gate, checkout, before, _ = _staged(
        ops_root, artifact, PLAN_JOURNAL, "plan", "p", "gate-stage-1"
    )
    git(checkout, "remote", "set-url", "origin", str(checkout.parent / "gone.git"))
    assert "cannot fetch" in _record_refused(gate, before)
    assert gate.state.artifact_pin() is None


def test_record_pin_refuses_a_malformed_sha_and_repo_placement(ops_root: Path) -> None:
    gate, *_ = _gate(ops_root)
    assert "placement repo" in _record_refused(gate, "a" * 40)
    gate.target = dataclasses.replace(gate.target, placement="quiet", owner_branch="feat/x")
    assert "not a full commit sha" in _record_refused(gate, "HEAD")


def test_record_pin_refuses_to_move_a_recorded_pin(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    gate, _, before, _ = _staged(ops_root, artifact, PLAN_JOURNAL, "plan", "p", "gate-stage-1")
    gate.state.set_artifact_pin("e" * 40)
    assert "never moves" in _record_refused(gate, before)
    assert gate.state.artifact_pin() == "e" * 40


def test_only_the_stage_ledger_marks_the_stages_first_write() -> None:
    from fr.archive import OUTCOME_PREFIX
    from fr.journal.model import JournalEntry

    assert ops_placement.STAGE_WRITTEN_PREFIXES == (gate_mod.STAGE_PREFIX,)

    def entry(eid: str, kind: str = "decision", resolves: str | None = None) -> JournalEntry:
        state = "fixed" if kind == "finding" else None
        return JournalEntry(kind=kind, scope="plan", id=eid, title="t", body="b",  # type: ignore[arg-type]
                            created="2026-12-01T00:00:00+00:00", resolves=resolves,
                            state=state)  # fmt: skip

    assert ops_placement.stage_written(entry("gate-stage-3-2"))
    assert ops_placement.stage_written(entry("x-resolved", "finding", resolves="gate-stage-1"))
    assert not ops_placement.stage_written(entry(f"{OUTCOME_PREFIX}1", "discovery"))
    assert not ops_placement.stage_written(entry("op-pre-1"))
    assert not ops_placement.stage_written(entry("op-trust-1"))


# ------------------------------------------------------- the commands' --artifact-pin


@pytest.fixture
def pin_cli(quiet_gate: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, str]:
    """A quiet base clone whose `fr` worktree holds run-1 committed, then stage 1's first
    write, pushed; (the root, the commit before that write: the one pin --artifact-pin
    accepts)."""
    from fr.placement import quiet

    monkeypatch.setenv("FR_OPS_GATE_DIR", str(tmp_path / "gate-state"))
    # the tester walk takes --artifact-pin on the ops branch only (l-docs-accuracy-r1)
    monkeypatch.setattr("fr.run.closeout.devops_gated", lambda root, state: True)
    fr_wt = quiet.worktree_path(quiet_gate)
    git(fr_wt, "add", "-A")
    git(fr_wt, "commit", "-qm", "the run")
    pin = _head(fr_wt)
    _stage_entry(fr_wt, f"{feature_path('x')}/plans/p/journal.md", "plan", "p",
                 "gate-stage-1")  # fmt: skip
    git(fr_wt, "push", "-q", "origin", "HEAD:refs/heads/fr")
    return quiet_gate, pin


def _cli(*args: str) -> tuple[int, str]:
    from fr.cli import app
    from typer.testing import CliRunner

    result = CliRunner().invoke(app, list(args))
    return result.exit_code, result.output


def _cli_state(root: Path) -> HostGateState:
    from fr.run.closeout import primary_checkout

    return HostGateState(gate_mod.gate_state_path(primary_checkout(root), "run-1"))


@pytest.mark.parametrize("group", ["ops", "tester"])
@pytest.mark.parametrize("merged", [False, True], ids=["open", "merged"])
def test_artifact_pin_records_the_pin_and_runs_no_stage(
    pin_cli: tuple[Path, str],
    group: str,
    merged: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.commands import ops_gate_cmd, tester_cmd

    from tests.unit.test_ops_gate import FakeForge

    root, tip = pin_cli
    for mod in (ops_gate_cmd, tester_cmd):
        monkeypatch.setattr(
            mod, "_forge", lambda url: FakeForge(state="MERGED" if merged else "OPEN")
        )

    def no_stage(*_a: object, **_k: object) -> None:
        raise AssertionError("a stage ran")

    monkeypatch.setattr(gate_mod, "run", no_stage)
    monkeypatch.setattr(gate_mod, "preview", no_stage)
    code, out = _cli(group, "gate", "--run", "run-1", "--artifact-pin", tip)
    assert code == 0, out
    assert f"artifact pin {tip[:12]} recorded" in out
    assert _cli_state(root).artifact_pin() == tip


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_artifact_pin_refuses_a_sha_off_the_tip(pin_cli: tuple[Path, str], group: str) -> None:
    root, _ = pin_cli
    code, out = _cli(group, "gate", "--run", "run-1", "--artifact-pin", "d" * 40)
    assert code == 2, out
    assert _cli_state(root).artifact_pin() is None


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_artifact_pin_refuses_to_move_a_recorded_pin(pin_cli: tuple[Path, str], group: str) -> None:
    root, tip = pin_cli
    _cli_state(root).set_artifact_pin("e" * 40)
    code, out = _cli(group, "gate", "--run", "run-1", "--artifact-pin", tip)
    assert code == 2, out
    assert "never moves" in out
    assert _cli_state(root).artifact_pin() == "e" * 40


@pytest.mark.parametrize("group", ["ops", "tester"])
def test_artifact_pin_with_yes_is_refused(pin_cli: tuple[Path, str], group: str) -> None:
    root, tip = pin_cli
    code, out = _cli(group, "gate", "--run", "run-1", "--artifact-pin", tip, "--yes")
    assert code == 2, out
    assert _cli_state(root).artifact_pin() is None


# ------------------------------------------- review p4-r1: the shared checkout's lock


def test_fast_forward_refuses_while_another_fr_command_holds_the_lock(
    artifact: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    import fcntl

    from fr.placement import quiet

    seed, checkout = artifact
    _commit(seed, f"{FEATURE}/a.txt", "a\n")
    git(seed, "push", "-q", "origin", "fr")
    before = _head(checkout)
    monkeypatch.setattr(quiet, "LOCK_WAIT_SECONDS", 0.2)
    lock = Path(git(checkout, "rev-parse", "--absolute-git-dir").strip()) / quiet.LOCK_NAME
    with lock.open("a") as held:
        fcntl.flock(held, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with pytest.raises(StageFailed) as caught:
            ops_placement.ArtifactCheckout(checkout, FEATURE).fetch_and_fast_forward()
    assert caught.value.code == 2
    assert "holds" in caught.value.why
    assert _head(checkout) == before


def test_fast_forward_refuses_a_merge_left_in_progress(artifact: tuple[Path, Path]) -> None:
    seed, checkout = artifact
    _commit(seed, f"{FEATURE}/a.txt", "a\n")
    git(seed, "push", "-q", "origin", "fr")
    before = _head(checkout)
    git_dir = Path(git(checkout, "rev-parse", "--absolute-git-dir").strip())
    (git_dir / "MERGE_HEAD").write_text(before + "\n")
    with pytest.raises(StageFailed) as caught:
        ops_placement.ArtifactCheckout(checkout, FEATURE).fetch_and_fast_forward()
    assert caught.value.code == 2
    assert "merge in progress" in caught.value.why
    assert _head(checkout) == before


# ------------------------------- review p4-r5: the tester walk on the ops branch


def test_the_tester_walk_on_the_ops_branch_without_a_pin_names_devops_stage_1(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    from fr.tester import gate as tg

    from tests.unit.test_tester_gate import _setup

    _, checkout = artifact
    gate, _, tree, *_ = _setup(ops_root, devops=True)
    _quiet(gate, checkout)
    tg.record_pin(gate)
    with pytest.raises(StageFailed) as caught:
        tg._steps(gate, tree, "tester")
    assert caught.value.code == 2
    assert "fr ops gate --run run-1 --yes" in caught.value.why


# ------------------------------------- review p4-r6: after the merge, and stealth reads


def test_an_entry_recorded_after_the_merge_and_at_the_pin_is_excluded(
    ops_root: Path, artifact: tuple[Path, Path], tmp_path: Path
) -> None:
    _, checkout = artifact
    _commit(checkout, LATER_PLAN_JOURNAL, _entry_text(tmp_path, "plan", "p", "op-pre-7"))
    _commit(
        checkout,
        LATER_SPEC_JOURNAL,
        _entry_text(tmp_path, "spec", "2026-10-22-s", "test-plan-step-9"),
    )
    gate, _, tree, *_ = _gate(ops_root, up=True)
    _quiet(gate, checkout)
    gate.state.set_artifact_pin(_head(checkout))
    ex = ops_placement.exclusions(gate, tree)
    assert "op-pre-7" in ex.entries_plan
    assert "test-plan-step-9" in ex.entries_spec


def test_a_stealth_feature_root_below_a_target_dir_is_read_at_its_prefix(
    ops_root: Path, artifact: tuple[Path, Path], tmp_path: Path
) -> None:
    _, checkout = artifact
    root = f"tdir/{FEATURE}"
    name, text = _walked_fragment(ops_root, "at the pin")
    _commit(checkout, f"{root}/feature.yaml", CLAIM)
    _commit(checkout, f"tdir/{OTHER}/acceptance.yaml", text)
    _commit(
        checkout,
        f"{root}/spec-journal.md",
        _entry_text(tmp_path, "spec", "2026-10-22-s", "test-plan-step-1"),
    )
    gate, _, tree, *_ = _gate(ops_root, up=True)
    gate.target = dataclasses.replace(
        gate.target, placement="stealth", owner_branch="feat/x", feature_root=checkout / root
    )
    gate.state.set_artifact_pin(_head(checkout))
    co = ops_placement.artifact_checkout(gate)
    assert co is not None and (co.feature_rel, co.base) == (root, "tdir")
    ex = ops_placement.exclusions(gate, tree)
    assert _walk_evidence(ex.walks) == {"at the pin"}
    assert "test-plan-step-1" in ex.entries_spec


# ------------------------------- review p4-r4: closeout outcome reads the pin's walks


def test_pin_walks_reads_every_features_fragments_under_quiet(
    ops_root: Path, tmp_path: Path
) -> None:
    from fr.placement import quiet

    from tests.unit.test_ops_gate_quiet import quiet_base

    (tmp_path / "q").mkdir()
    root, fr_wt = quiet_base(tmp_path / "q")
    git(root, "checkout", "-q", "-b", "feat/x")
    name, text = _walked_fragment(ops_root, "at the pin")
    _commit(fr_wt, f"{FEATURE}/feature.yaml", CLAIM)
    _commit(fr_wt, f"{FEATURE}/acceptance.yaml", text)
    _commit(fr_wt, f"{OTHER}/after-merge/acceptance.yaml", text)
    pin = _head(fr_wt)
    assert quiet.worktree_path(root) == fr_wt
    assert _walk_evidence(ops_placement.pin_walks(root, pin)) == {"at the pin"}
    for bad in ("d" * 40, "HEAD"):
        with pytest.raises(StageFailed) as caught:
            ops_placement.pin_walks(root, bad)
        assert caught.value.code == 2


def test_a_recorded_outcome_carries_the_artifact_pin_under_quiet(
    pinned: tuple[gate_mod.Gate, object, Path],
) -> None:
    from types import SimpleNamespace

    gate, tree, checkout = pinned
    gate_mod._record_outcome(gate, tree, SimpleNamespace(n=1), None, "ran", "E")  # type: ignore[arg-type]
    (argv,) = [a for kind, (a, _) in tree.calls if kind == "fr"]  # type: ignore[attr-defined]
    assert argv[argv.index("--pr-head") + 1] == HEAD
    assert argv[argv.index("--artifact-pin") + 1] == _head(checkout)


def test_a_recorded_outcome_carries_no_artifact_pin_under_repo(ops_root: Path) -> None:
    from types import SimpleNamespace

    gate, _, tree, *_ = _gate(ops_root, up=True)
    gate_mod._record_outcome(gate, tree, SimpleNamespace(n=1), None, "ran", "E")  # type: ignore[arg-type]
    (argv,) = [a for kind, (a, _) in tree.calls if kind == "fr"]
    assert "--artifact-pin" not in argv


# ----------------- a run with no devops gate pins on its own walk (l-docs-accuracy-r1)


def _tester_only(ops_root: Path) -> object:
    from tests.unit.test_tester_gate import _setup

    gate, *_ = _setup(ops_root, devops=False)
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=ops_root / FEATURE
    )
    return gate


def test_artifact_pin_on_a_tester_only_run_refuses_naming_the_walks_own_pin(
    ops_root: Path,
) -> None:
    gate = _tester_only(ops_root)
    with pytest.raises(StageFailed) as caught:
        ops_placement.record_pin(gate, "a" * 40)  # type: ignore[arg-type]
    why = caught.value.why
    assert caught.value.code == 2
    assert "fr ops gate" not in why and str(gate.tester.path) in why  # type: ignore[attr-defined]
    assert "fr tester gate --run run-1 --yes" in why


def test_a_tester_only_run_with_no_pin_names_its_own_remedy(ops_root: Path) -> None:
    gate = _tester_only(ops_root)
    why = str(ops_placement.missing_pin(gate))  # type: ignore[arg-type]
    assert "--artifact-pin" not in why and "fr ops gate" not in why
    assert "fr tester gate --run run-1 --yes" in why


def test_tester_artifact_pin_on_a_run_with_no_devops_gate_refuses(
    pin_cli: tuple[Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    root, tip = pin_cli
    monkeypatch.setattr("fr.run.closeout.devops_gated", lambda root, state: False)
    code, out = _cli("tester", "gate", "--run", "run-1", "--artifact-pin", tip)
    assert code == 2, out
    assert "ops-post gate only" in " ".join(out.split())
    assert _cli_state(root).artifact_pin() is None


# ------------------------------ the missing-pin refusal names the sha (l-docs-accuracy-r2)


def test_the_missing_pin_refusal_names_the_one_sha_it_accepts(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    gate, checkout, before, first = _staged(
        ops_root, artifact, PLAN_JOURNAL, "plan", "p", "gate-stage-1"
    )
    git(checkout, "fetch", "-q", "origin")  # the stage's writes are in the fetched tip
    why = str(ops_placement.missing_pin(gate))
    assert f"--artifact-pin {before}" in why and "<sha>" not in why


def test_the_missing_pin_refusal_with_no_stage_write_names_stage_1(
    ops_root: Path, artifact: tuple[Path, Path]
) -> None:
    _, checkout = artifact
    gate, *_ = _gate(ops_root, up=True)
    _quiet(gate, checkout)
    why = str(ops_placement.missing_pin(gate))
    assert "<sha>" not in why and "stage 1 records it" in why


# ------------------------------------- a stage begun before the branch was converted (R19)

OLD = "features/feat__x"


def _convert(checkout: Path) -> None:
    from fr.placement.convert import build

    made = build(checkout, _head(checkout), base="", product=checkout, default_branch="main")
    git(checkout, "reset", "-q", "--hard", made.sha)


@pytest.mark.parametrize("converted", [False, True], ids=["not yet", "between pin and read"])
def test_a_pin_in_the_old_layout_still_excludes_what_it_carries(
    ops_root: Path, tmp_path: Path, converted: bool
) -> None:
    """The stage may run the conversion itself, as one of its ops: what the pin carried then is
    the same evidence, and only what was recorded since counts."""
    git(tmp_path, "init", "-q", "-b", "fr", str(checkout := tmp_path / "old-wt"))
    old = OldLayout(checkout, "feat__x")
    fragment, text = _walked_fragment(ops_root, "at the pin")
    journals = f"{OLD}/{ARTIFACT_ROOT}/journals"
    files = {
        f"{OLD}/OWNER": "feat/x\n",
        f"{OLD}/{ARTIFACT_ROOT}/specs/2026-10-22-s-design.md": "# S\n",
        f"{OLD}/{ARTIFACT_ROOT}/plans/p/_meta.yaml": "slug: p\nspec: 2026-10-22-s\n",
        f"{OLD}/docs/acceptance/features/{fragment}": text,
        f"{journals}/specs/2026-10-22-s.md": _entry_text(
            tmp_path, "spec", "2026-10-22-s", "test-plan-step-1"
        ),
        f"{journals}/plans/p.md": _entry_text(tmp_path, "plan", "p", "op-pre-1"),
    }
    assert old.path("plan", "p") == checkout / OLD / ARTIFACT_ROOT / "plans/p"
    for rel, body in files.items():
        pin = _commit(checkout, rel, body)
    gate, _, tree, *_ = _gate(ops_root, up=True)
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=checkout / OLD
    )
    gate.state.set_artifact_pin(pin)
    if converted:
        _convert(checkout)
    ex = ops_placement.exclusions(gate, tree)
    assert _walk_evidence(ex.walks) == {"at the pin"}
    assert "test-plan-step-1" in ex.entries_spec and "op-pre-1" in ex.entries_plan


@pytest.mark.parametrize("converted", [False, True], ids=["not yet", "between pin and read"])
@pytest.mark.parametrize("recorded", [False, True], ids=["journal", "after the merge"])
def test_a_pin_in_the_old_layout_excludes_a_spec_journal_the_move_filed_under_moved(
    ops_root: Path, tmp_path: Path, converted: bool, recorded: bool
) -> None:
    """gh#1995: the move filed a spec no run named under `moved/<spec>`, its journal with it.
    An outcome recorded there before the pin is not the stage's own."""
    git(tmp_path, "init", "-q", "-b", "fr", str(checkout := tmp_path / "old-wt"))
    moved = "moved__2026-10-22-s"
    home = f"{'ledger' if recorded else 'features'}/{moved}/{ARTIFACT_ROOT}"
    files = {
        f"{OLD}/OWNER": "feat/x\n",
        f"{OLD}/{ARTIFACT_ROOT}/plans/p/_meta.yaml": "slug: p\nspec: 2026-10-22-s\n",
        f"features/{moved}/OWNER": "moved/2026-10-22-s\n",
        f"features/{moved}/{ARTIFACT_ROOT}/specs/2026-10-22-s-design.md": "# S\n",
        f"{home}/journals/specs/2026-10-22-s.md": _entry_text(
            tmp_path, "spec", "2026-10-22-s", "test-plan-step-1"
        ),
    }
    for rel, body in files.items():
        pin = _commit(checkout, rel, body)
    gate, _, tree, *_ = _gate(ops_root, up=True)
    gate.target = dataclasses.replace(
        gate.target, placement="quiet", owner_branch="feat/x", feature_root=checkout / OLD
    )
    gate.state.set_artifact_pin(pin)
    if converted:
        _convert(checkout)
    assert "test-plan-step-1" in ops_placement.exclusions(gate, tree).entries_spec
