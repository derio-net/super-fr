"""`fr ops publish --run <id>` (spec 2026-12-batch-premerge-ops-coverage R17-R20): a delivered
run's changed ops on its open PR, under the `repo` placement, with real git, a real plan and
real `fr` commands. Only the forge (`tests.unit.test_ops_gate.FakeForge`) and the operator's
answers are fakes; the delivery's labels and marker are written by fr's own `sync_exit_labels`."""

from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.ghclient import UnsupportedBatchOps
from fr.ops.evidence import record_op
from fr.run.model import RunState, StepRecord, save_run_state
from fr.verification.labels import sync_exit_labels
from fr.verification.lifecycle import parse_owed
from typer.testing import CliRunner

from tests.unit.acceptance_helpers import FRAGMENTS_REL
from tests.unit.ops_row_support import Prompt
from tests.unit.ops_unit_support import (
    OPS_ENV,
    PROFILES,
    Answers,
    commit,
    gate_of,
    invoke,
    isolated_fr,
    operator,
)
from tests.unit.settings_repo import git, land_on_main, make_repo
from tests.unit.test_ops_coverage import PLAN_REL, SPEC, SPEC_REL, _planned
from tests.unit.test_ops_gate import REPO, FakeForge

__all__ = ["operator"]

cli = CliRunner()
OPS_BRANCH = f"chore/ops-{Path(PLAN_REL).name}"
URL = f"https://github.com/{REPO}/pull/5"
WALK = "  - {id: walk-live, summary: Walk it, phase: pre-merge, check: proof, rows: [live]}\n"
PLAIN = "  - {id: plain, summary: Turn the flag on, phase: pre-merge, check: proof}\n"
LEFT_OUT = "rows_without_op: {live: only a real session shows it; walked after the release}\n"
WRITES = ("ensure_labels", "labels", "comment", "edit_comment")


def ops_text(*ops: str, left_out: bool = False) -> str:
    return (
        "schema_version: 4\n"
        + (LEFT_OUT if left_out else "")
        + ("ops:\n" + "".join(ops) if ops else "")
    )


class Rig:
    """Run r1 of `feat/walk` delivered on PR #5: its spec's `prerelease` row `live`, its plan
    and ops, the PR's labels and marker as delivery wrote them."""

    def __init__(self, root: Path, forge: FakeForge, state: RunState) -> None:
        self.root, self.forge, self.state = root, forge, state

    @property
    def ops(self) -> Path:
        return self.root / PLAN_REL / "ops.yaml"

    def change_ops(self, text: str, *, push: bool = True) -> None:
        self.ops.write_text(text)
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "-m", "chore(ops): correct the ops")
        if push:
            git(self.root, "push", "-q", "origin", "feat/walk")

    def publish(self) -> Any:
        self.forge.calls.clear()
        return cli.invoke(app, ["ops", "publish", "--run", "r1"])

    def writes(self) -> list[tuple[str, Any]]:
        return [c for c in self.forge.calls if c[0] in WRITES]

    def markers(self) -> list[Any]:
        return [o for c in self.forge.comments if (o := parse_owed(c["body"])) is not None]

    def passed(self) -> None:
        """The pass on the PR, given for the ops as published, with the hold taken off."""
        head = self.forge.pr["head_oid"]
        self.forge.pr["labels"] = _verification(self)
        bound = [("r1", m.digest) for m in self.markers()]
        self.forge.passed_at(head, *(bound[0] if bound else ()))

    @property
    def ops_workspace(self) -> Path:
        from fr.isolation.types import load_state

        state = load_state(self.root, OPS_BRANCH)
        assert state is not None
        return Path(state.worktree)

    def pass_the_gate(self, *ops: str, prompt: Answers | None = None) -> None:
        """The real ops-pre unit from the operator's clone: it stops for each proof of *ops*,
        which is recorded in the ops workspace it made, and passes."""
        from fr.ops.gate import run

        def unit() -> Any:
            gate, said = gate_of(self.root, "r1", self.forge, prompt or Answers())
            return run(gate, "ops-pre"), said

        stopped, said = unit()
        assert not stopped.ok, said
        for op in ops:
            done = invoke(self.ops_workspace, "ops", "prove", op, "--plan", PLAN_REL, "--run",
                          "r1", "--note", "walked it", env=OPS_ENV)  # fmt: skip
            assert done.exit_code == 0, (done.output, done.exception)
        result, said = unit()
        assert result.ok, (result, said)


@pytest.fixture
def make_rig(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from fr.plan_ops import PhaseSpec, create
    from fr.version_floor import CEILING_VERSION

    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr("fr.commands.ops_cmd._prompt", Prompt)

    def make(ops: str, *, workflow: str = "fr-goal@2", labels: tuple[str, ...] = ()) -> Rig:
        root = make_repo(tmp_path)
        commit(root, {".fr/profiles.yaml": PROFILES}, "chore: the ops profile")
        git(root, "push", "-q", "origin", "main")
        # an origin a forge slug can be read from, as a hosted one is
        git(root, "remote", "set-url", "origin", f"file://localhost{tmp_path / 'origin.git'}")
        git(root, "checkout", "-q", "-b", "feat/walk")
        monkeypatch.chdir(root)
        (root / SPEC_REL).parent.mkdir(parents=True, exist_ok=True)
        (root / SPEC_REL).write_text(SPEC)
        (root / "scripts").mkdir()  # `fr isolation up` asks for the wrapper
        (root / "scripts" / "validate-plans.sh").write_text("exit 0\n")
        (root / "scripts" / "validate-plans.sh").chmod(0o755)
        create(
            repo_root=root, slug=Path(PLAN_REL).name, spec=SPEC_REL, target_repo=REPO,
            fr_version=f">=6.0.0rc3,<{CEILING_VERSION}", prose="# walk\n",
            phases=[PhaseSpec(number=1, title="One", tag="agentic", tasks=(
                {"number": 1, "title": "t", "steps": [{"id": "P1.T1.S1", "text": "s"}]},))],
        )  # fmt: skip
        state = _planned(root, ops)
        state = state.model_copy(update={"workflow": workflow})
        state.steps["deliver"] = StepRecord(state="done", emitted={"pr": URL})
        save_run_state(root, state)
        git(root, "add", "-A")
        git(root, "commit", "-q", "-m", "feat: walk")
        git(root, "push", "-q", "-u", "origin", "feat/walk")
        forge = FakeForge(queue_lands=False)
        head = git(root, "rev-parse", "HEAD").strip()
        forge.pr.update(head_oid=head, head_ref="feat/walk", labels=list(labels))
        sync_exit_labels(root, state, URL, client=forge)  # what delivery left on the PR
        monkeypatch.setattr("fr.commands.ops_cmd._publish_forge", lambda _root: forge)
        return Rig(root, forge, state)

    return make


def test_an_op_added_after_delivery_holds_the_pr_and_a_second_run_writes_nothing(
    make_rig: Any,
) -> None:
    rig = make_rig(ops_text(left_out=True))
    assert "gate:ops-pre" not in rig.forge.pr["labels"] and rig.markers() == []  # owed nothing
    rig.change_ops(ops_text(WALK))

    done = rig.publish()

    assert done.exit_code == 0, done.output
    assert "gate:ops-pre" in rig.forge.pr["labels"]
    (marker,) = rig.markers()
    assert marker.pre and f"obligations: digest none -> {marker.digest}" in done.output
    assert "labels added: gate:ops-pre" in done.output
    again = rig.publish()
    assert again.exit_code == 0, again.output
    assert rig.writes() == [] and "nothing changed: nothing written" in again.output


def test_a_changed_op_replaces_the_marker_in_place_and_withdraws_the_pass(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK, PLAIN))
    (old,) = rig.markers()
    rig.passed()  # stage 2 passed the ops as delivered
    rig.change_ops(ops_text(WALK, PLAIN.replace("Turn the flag on", "Turn both flags on")))

    done = rig.publish()

    assert done.exit_code == 0, done.output
    (new,) = rig.markers()  # one marker of the run: the old one, edited
    assert new.digest != old.digest and ("edit_comment", rig.forge.comments[0]["body"]) in (
        rig.forge.calls
    )
    assert f"digest {old.digest} -> {new.digest}" in done.output
    assert "its obligations changed" in done.output
    assert _gates(rig) == ["gate:ops-pre"]
    assert "labels removed: gate:ops-pre-passed" in done.output
    pulled = [i for i, c in enumerate(rig.forge.calls) if c[0] == "labels"]
    edited = [i for i, c in enumerate(rig.forge.calls) if c[0] == "edit_comment"]
    assert pulled and edited and max(edited) < min(pulled)  # the marker voids the pass first


def _reads_as_passed(rig: Rig) -> bool:
    """What the queue takes from the PR: the labels, and the pass bound to the published ops."""
    from fr.labels import pre_merge_held
    from fr.verification.lifecycle import read_lifecycle, unbound_pre

    life = read_lifecycle(rig.forge.comments, lambda _c: True)
    last = life.releases[-1]
    return not pre_merge_held(rig.forge.pr["labels"]) and not unbound_pre(
        life, last.head, last.patch
    )


@pytest.mark.parametrize(
    ("workflow", "held", "expected"),
    [
        ("fr-goal@2", False, ["passed", "held", "held", "held"]),
        ("fr-goal@2", True, ["passed", "held"]),
        ("fr-goal@1", False, ["passed", "passed", "passed"]),
        ("fr-goal@1", True, ["passed"]),
    ],
)
def test_a_write_that_fails_says_how_the_pr_reads_and_a_second_run_finishes(
    make_rig: Any,
    monkeypatch: pytest.MonkeyPatch,
    workflow: str,
    held: bool,
    expected: list[str],
) -> None:
    """R19: each write fails in turn. Once the marker is in, a schema-2 PR never reads as passed;
    a schema-1 one does until its pass is off, and the error says so."""
    from copy import deepcopy

    from fr.gh import GhError

    rig = make_rig(ops_text(WALK, PLAIN), workflow=workflow)
    rig.passed()
    if held:
        rig.forge.pr["labels"].append("gate:ops-pre")
    rig.change_ops(ops_text(WALK, PLAIN.replace("Turn the flag on", "Turn both flags on")))
    kept = deepcopy((rig.forge.pr, rig.forge.comments, rig.forge.label_log))
    left = 0

    def failing(name: str) -> Any:
        real = getattr(rig.forge, name)

        def write(*args: Any, **kwargs: Any) -> Any:
            nonlocal left
            left -= 1
            if left == 0:
                raise GhError("HTTP 502")
            return real(*args, **kwargs)

        return write

    for name in ("ensure_labels", "edit_pr_labels", "comment_pr", "edit_issue_comment"):
        monkeypatch.setattr(rig.forge, name, failing(name))
    seen: list[str] = []
    for n in range(1, 10):
        rig.forge.pr, rig.forge.comments, rig.forge.label_log = deepcopy(kept)
        left = n
        done = rig.publish()
        if done.exit_code == 0:
            break  # there is no n-th write
        reads = "passed" if _reads_as_passed(rig) else "held"
        seen.append(reads)
        assert "HTTP 502" in done.output and f"now reads as {reads}" in done.output, done.output
        (again,) = re.findall(r"`(fr ops publish --run r1)` again", done.output)
        finished = cli.invoke(app, shlex.split(again)[1:])
        assert finished.exit_code == 0, finished.output
        assert _gates(rig) == ["gate:ops-pre"] and not _reads_as_passed(rig)
    assert seen == expected


@pytest.mark.parametrize("workflow", ["fr-goal@1", "fr-goal@2"])
def test_a_pass_not_given_for_these_ops_is_withdrawn(make_rig: Any, workflow: str) -> None:
    """R19: the marker is right already, so only what the pass was given for tells it is stale:
    the digest it names, or for a schema-1 run the ops at the head it names."""
    rig = make_rig(ops_text(WALK, PLAIN), workflow=workflow)
    rig.forge.pr["labels"] = _verification(rig)
    main = git(rig.root, "rev-parse", "main").strip()
    rig.forge.passed_at(main, *(("r1", "0" * 64) if rig.markers() else ()))

    done = rig.publish()

    assert done.exit_code == 0, done.output
    assert "the ops-pre pass no longer covers the run" in done.output
    assert _gates(rig) == ["gate:ops-pre"]


def test_a_schema_1_pass_goes_when_a_closed_op_with_no_row_changed(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK, PLAIN), workflow="fr-goal@1")
    rig.passed()
    rig.change_ops(ops_text(WALK, PLAIN.replace("Turn the flag on", "Turn both flags on")))
    done = rig.publish()
    assert done.exit_code == 0 and "the ops changed since the head" in done.output, done.output
    assert _gates(rig) == ["gate:ops-pre"]


def _gates(rig: Rig) -> list[str]:
    return sorted(n for n in rig.forge.pr["labels"] if n.startswith("gate:"))


def _verification(rig: Rig) -> list[str]:
    return [n for n in rig.forge.pr["labels"] if n.startswith("verification:")]


@pytest.mark.scenario  # the unit's stages over real workspaces, some 50 s on a loaded laptop
@pytest.mark.parametrize("workflow", ["fr-goal@1", "fr-goal@2"])
def test_a_pass_stays_by_the_evidence_on_the_ops_branch(
    operator: None, make_rig: Any, workflow: str
) -> None:
    """R19: the real unit passed the run, so its evidence is on the ops branch alone. Publish
    reads it there, from the workspace or without one; what cannot be read refuses, and a
    record that took the proof back withdraws the pass."""
    rig = make_rig(ops_text(WALK, PLAIN), workflow=workflow)
    rig.pass_the_gate("walk-live", "plain")
    rig.forge.pr["labels"].remove("gate:ops-pre")

    def stays() -> None:
        done = rig.publish()
        assert done.exit_code == 0 and "nothing changed" in done.output, done.output
        assert rig.writes() == [] and _gates(rig) == ["gate:ops-pre-passed"]

    stays()
    ops = rig.ops_workspace
    slug = Path(PLAN_REL).name
    (journal,) = [p for p in ops.rglob(f"{slug}*.md") if "op-walk-live-1" in p.read_text()]
    text = journal.read_text()
    journal.write_text(text.replace("kind=op ", "kind=unheard-of "))
    _refused(rig, "whether the pre-merge ops are closed cannot be read")
    journal.write_text(text)
    git(ops, "checkout", "-q", "--detach")
    _refused(rig, f"not on {OPS_BRANCH}")
    git(ops, "checkout", "-q", OPS_BRANCH)
    down = ["isolation", "down", "--repo", str(rig.root), "--branch", OPS_BRANCH, "--force"]
    assert isolated_fr(down, rig.root)[0] == 0
    stays()  # the branch without its workspace
    git(rig.root, "branch", "-m", OPS_BRANCH, "kept")
    _refused(rig, f"on the branch {OPS_BRANCH}, which is not here")
    git(rig.root, "branch", "-m", "kept", OPS_BRANCH)
    git(rig.root, "worktree", "add", "-q", str(ops), OPS_BRANCH)
    record_op(ops, slug, op="walk-live", result="failed", phase="pre-merge", reason="it broke")
    git(ops, "commit", "-qam", "chore(ops): it did not hold")
    git(rig.root, "worktree", "remove", str(ops))
    done = rig.publish()
    assert done.exit_code == 0, done.output
    assert "pre-merge work is open: op walk-live" in done.output
    assert _gates(rig) == ["gate:ops-pre"]


def test_a_pass_goes_when_a_row_is_open_and_its_op_is_closed(operator: None, make_rig: Any) -> None:
    """R19, l-tests-r4: the row alone holds it, as stage 2 would refuse it."""
    import yaml

    rig = make_rig(ops_text(WALK))
    rig.pass_the_gate("walk-live")
    ops = rig.ops_workspace
    (path,) = (ops / FRAGMENTS_REL).glob("*.yaml")
    data = yaml.safe_load(path.read_text())
    assert data["rows"][0].pop("walks")
    path.write_text(yaml.safe_dump(data, sort_keys=False))
    git(ops, "commit", "-qam", "chore(ops): the walk is gone")

    done = rig.publish()

    assert done.exit_code == 0, done.output
    assert "pre-merge work is open: row live (ops-pre)" in done.output
    assert "op walk-live" not in done.output
    assert _gates(rig) == ["gate:ops-pre"]


@pytest.mark.scenario  # the unit's stages over real workspaces, twice over
@pytest.mark.parametrize("workflow", ["fr-goal@1", "fr-goal@2"])
def test_a_pass_is_judged_on_the_prs_live_head_by_the_host_that_passed_it(
    operator: None,
    make_rig: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    workflow: str,
) -> None:
    """R15, R19 (p3-r14, p3-r15), a real pass: a host with no finished record of the unit judges
    nothing; the way out it names is run. Then the commits after the pass are judged up to the
    PR's live head, which stage 1 never saw."""
    from fr.artifacts.paths import ARTIFACT_ROOT
    from fr.ops.gate import run

    rig = make_rig(ops_text(WALK), workflow=workflow)
    rig.pass_the_gate("walk-live")
    rig.forge.pr["labels"].remove("gate:ops-pre")

    def stays() -> None:
        done = rig.publish()
        assert done.exit_code == 0 and "nothing changed" in done.output, done.output
        assert rig.writes() == [] and _gates(rig) == ["gate:ops-pre-passed"]

    def pushed() -> None:
        git(rig.root, "push", "-q", "origin", "feat/walk")
        rig.forge.pr["head_oid"] = git(rig.root, "rev-parse", "HEAD").strip()

    stays()
    # another host: no record, no ops workspace, no ops branch
    monkeypatch.setenv("FR_OPS_GATE_DIR", str(tmp_path / "another-host"))
    elsewhere = ("the machine where `fr ops gate` passed the run", "asks for the proofs again")
    said = _refused(rig, *elsewhere)
    assert "--artifact-pin" not in said and "isolation" not in said
    down = ["isolation", "down", "--repo", str(rig.root), "--branch", OPS_BRANCH, "--force"]
    assert isolated_fr(down, rig.root)[0] == 0
    git(rig.root, "branch", "-q", "-D", OPS_BRANCH)
    gate, _ = gate_of(rig.root, "r1", rig.forge, Answers())
    assert not run(gate, "ops-pre").ok
    _refused(rig, *elsewhere)  # the unit is only begun here: its evidence judges nothing
    rig.pass_the_gate("walk-live")
    stays()

    commit(rig.root, {f"{ARTIFACT_ROOT}/notes.md": "fr's own\n"}, "chore(fr): notes")
    pushed()
    stays()
    git(rig.root, "checkout", "-q", "main")
    commit(rig.root, {"other.txt": "main's\n"}, "feat: main moves")
    git(rig.root, "push", "-q", "origin", "main")
    git(rig.root, "checkout", "-q", "feat/walk")
    git(rig.root, "merge", "-q", "--no-edit", "main")
    pushed()
    stays()

    head, rig.forge.pr["head_oid"] = rig.forge.pr["head_oid"], "d" * 40
    _refused(rig, "d" * 12, "cannot be read")
    rig.forge.pr["head_oid"] = head
    origin = tmp_path / "origin.git"
    main = git(rig.root, "rev-parse", "main").strip()
    git(origin, "update-ref", "-d", "refs/heads/main")
    _refused(rig, "whether the pre-merge ops are closed cannot be read")
    git(origin, "update-ref", "refs/heads/main", main)

    commit(rig.root, {"app.txt": "changed\n"}, "feat: the code moves")
    pushed()
    # the pass names its head, so the PR alone tells this, on any host (p3-r16)
    monkeypatch.setenv("FR_OPS_GATE_DIR", str(tmp_path / "a-host-with-no-record"))
    done = rig.publish()
    assert done.exit_code == 0, done.output
    assert "pre-merge work is open: op walk-live" in done.output
    assert "the build moved, the op did not" in done.output, done.output
    assert _gates(rig) == ["gate:ops-pre"]


@pytest.mark.scenario  # the unit's stages on three hosts
@pytest.mark.parametrize("workflow", ["fr-goal@1", "fr-goal@2"])
def test_only_the_host_whose_record_is_behind_the_pass_judges_it(
    operator: None,
    make_rig: Any,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    workflow: str,
) -> None:
    """p3-r16: hosts share the PR; each has its own gate record and its own ops branch. One whose
    record is of an older head keeps a pass given later elsewhere; what the PR tells alone (its
    ops changed) takes the pass off on any host."""
    rig = make_rig(ops_text(WALK), workflow=workflow)
    here = ""

    def host(name: str) -> None:
        nonlocal here
        if here:
            down = ["isolation", "down", "--repo", str(rig.root), "--branch", OPS_BRANCH]
            isolated_fr([*down, "--force"], rig.root)
            git(rig.root, "branch", "-m", OPS_BRANCH, f"kept-{here}")
        if git(rig.root, "branch", "--list", f"kept-{name}").strip():
            git(rig.root, "branch", "-m", f"kept-{name}", OPS_BRANCH)
        monkeypatch.setenv("FR_OPS_GATE_DIR", str(tmp_path / f"gate-{name}"))
        here = name

    def stays() -> None:
        done = rig.publish()
        assert done.exit_code == 0 and "nothing changed" in done.output, done.output
        assert rig.writes() == [] and "gate:ops-pre-passed" in rig.forge.pr["labels"]

    host("a")
    rig.pass_the_gate("walk-live")
    host("b")  # the same head, passed on both: both judge it
    rig.pass_the_gate("walk-live")
    stays()
    host("a")
    stays()

    commit(rig.root, {"app.txt": "changed\n"}, "feat: the code moves")
    git(rig.root, "push", "-q", "origin", "feat/walk")
    rig.forge.pr["head_oid"] = git(rig.root, "rev-parse", "HEAD").strip()
    host("c")
    rig.pass_the_gate("walk-live")
    stays()
    host("a")
    _refused(rig, "the machine where `fr ops gate` passed the run", "was given for")
    assert "gate:ops-pre-passed" in rig.forge.pr["labels"]

    rig.change_ops(ops_text(WALK, PLAIN))
    rig.forge.pr["head_oid"] = git(rig.root, "rev-parse", "HEAD").strip()
    done = rig.publish()
    assert done.exit_code == 0, done.output
    assert _gates(rig) == ["gate:ops-pre"]


@pytest.mark.scenario  # the unit's stages over real workspaces
def test_a_host_that_closed_the_ops_and_never_passed_the_run_does_not_judge(
    operator: None, make_rig: Any
) -> None:
    """p3-r17: stage 1 is done here, the pass was declined, and another host gave it. Confirmed
    here too, with the same head and patch-id and so no new marker, it is this host's as well."""
    from fr.ops.gate import run

    rig = make_rig(ops_text(WALK))
    with pytest.raises(AssertionError, match="was not confirmed"):
        rig.pass_the_gate("walk-live", prompt=Answers("PASS ops-pre"))
    rig.passed()
    _refused(rig, "no finished record", "the machine where `fr ops gate` passed the run")
    posted = len(rig.forge.comments)
    assert run(gate_of(rig.root, "r1", rig.forge, Answers())[0], "ops-pre").ok
    assert len(rig.forge.comments) == posted
    done = rig.publish()
    assert done.exit_code == 0 and rig.writes() == [], done.output


@pytest.mark.parametrize(
    ("record", "finished"),
    [
        ("", None),
        ("stage-1", None),
        ("stage-1 pass", "a"),
        ("stage-1 pass sent-back", None),
        ("stage-1 pass sent-back stage-1", None),
        ("stage-1 pass sent-back stage-1 pass", "a"),
        ("stage-1 pass new-head", None),
        ("stage-1 pass new-head pass", "b"),
        ("stage-1 pass stage-3 back-to-4", "a"),  # the unit after the merge starts again
    ],
)
def test_a_record_is_finished_only_while_the_unit_is(
    tmp_path: Path, record: str, finished: str | None
) -> None:
    from fr.ops.gate import HostGateState

    state = HostGateState(tmp_path / "state.json")
    head = "a" * 40
    for step in record.split():
        if step == "new-head":
            head = "b" * 40
        if step in ("stage-1", "new-head"):
            state.set_cut(head)
            state.mark(1, head=head)
        elif step == "pass":
            state.set_passed(head)
        elif step == "stage-3":
            state.mark(3)
        else:
            state.forget(1 if step == "sent-back" else 4)
    assert state.finished() == (finished and finished * 40)


@pytest.mark.parametrize("workflow", ["fr-goal@1", "fr-goal@2"])
def test_a_pass_with_no_marker_behind_it_is_not_judged(make_rig: Any, workflow: str) -> None:
    """p3-r16: a label put on by hand, or whose marker no trusted account wrote, names no head."""
    rig = make_rig(ops_text(WALK), workflow=workflow)
    rig.forge.hand_label("gate:ops-pre-passed")
    _refused(rig, "no marker", "the machine where `fr ops gate` passed the run")


def test_a_schema_1_pass_for_a_head_that_is_not_here_is_not_judged(make_rig: Any) -> None:
    """p3-r15: another clone may lack the head a pass names; that says nothing against it."""
    rig = make_rig(ops_text(WALK), workflow="fr-goal@1")
    rig.forge.pr["labels"] = _verification(rig)
    rig.forge.passed_at("d" * 40)
    _refused(rig, "d" * 12, "the machine where `fr ops gate` passed the run")


def _refused(rig: Rig, *phrases: str) -> str:
    before = list(rig.forge.comments), list(rig.forge.pr["labels"])
    done = rig.publish()
    assert done.exit_code == 2, done.output
    assert "nothing written" in done.output
    for phrase in phrases:
        assert phrase in done.output, done.output
    assert rig.writes() == [] and (list(rig.forge.comments), rig.forge.pr["labels"]) == before
    return str(done.output)


def test_a_run_whose_deliver_is_not_done_is_refused(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    state = rig.state.model_copy(deep=True)
    del state.steps["deliver"]
    save_run_state(rig.root, state)
    _refused(rig, "deliver step is not done")


@pytest.mark.parametrize("status", ["MERGED", "CLOSED"])
def test_a_pr_that_is_not_open_is_refused(make_rig: Any, status: str) -> None:
    rig = make_rig(ops_text(WALK))
    rig.forge.pr["state"] = status
    _refused(rig, f"PR #5 is {status}, not open")


@pytest.mark.parametrize(
    ("ops", "said"),
    [
        ("schema_version: 4\nops: [\n", "ops cannot be read"),
        (ops_text(PLAIN), "pre-merge rows with no op"),
        (ops_text(WALK.replace("check: proof", "check: TODO")), "check: TODO"),
        (ops_text(WALK.replace("[live]", "[ghost]"), left_out=True), "`ghost`"),
    ],
    ids=["unreadable", "uncovered", "todo", "wrong-row"],
)
def test_ops_self_review_would_refuse_are_refused(make_rig: Any, ops: str, said: str) -> None:
    rig = make_rig(ops_text(WALK))
    rig.change_ops(ops)
    _refused(rig, said)


def test_ops_not_committed_are_refused(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    rig.ops.write_text(ops_text(WALK, PLAIN))
    _refused(rig, "not committed")


def test_ops_not_pushed_are_refused_and_the_printed_push_clears_it(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    rig.change_ops(ops_text(WALK, PLAIN), push=False)
    said = _refused(rig, "not pushed")
    (command,) = re.findall(r"`(fr push)` in (\S+?):?\s", said)
    pushed = cli.invoke(app, shlex.split(command[0])[1:])
    assert pushed.exit_code == 0, pushed.output
    assert rig.publish().exit_code == 0


def _run_printed(said: str) -> None:
    """Run the `git` commands *said* prints, as printed, in their order."""
    printed = re.findall(r"`(git -C [^`]+)`", said)
    assert printed, said
    for command in printed:
        subprocess.run(shlex.split(command), check=True, capture_output=True)


def test_a_checkout_behind_origin_is_told_to_pull(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    rig.change_ops(ops_text(WALK, PLAIN))
    git(rig.root, "reset", "-q", "--hard", "HEAD~1")  # another clone pushed the change
    said = _refused(rig, "is behind origin/feat/walk", "pull")
    assert "push" not in said
    _run_printed(said)
    assert rig.publish().exit_code == 0


def test_a_checkout_that_diverged_is_told_to_join_and_then_push(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    rig.change_ops(ops_text(WALK, PLAIN))
    git(rig.root, "reset", "-q", "--hard", "HEAD~1")
    commit(rig.root, {"app.txt": "x\n"}, "feat: more")
    said = _refused(rig, "each hold commits the other lacks", "then push (`fr push`")
    _run_printed(said)
    pushed = cli.invoke(app, ["push"])
    assert pushed.exit_code == 0, pushed.output
    assert rig.publish().exit_code == 0


@pytest.mark.parametrize("branch", ["feat/stacked", OPS_BRANCH])
def test_another_branch_than_the_runs_is_refused_and_never_told_to_push(
    make_rig: Any, branch: str
) -> None:
    """R18: the ops of a branch on top of the run's are not the PR's, pushed or not."""
    rig = make_rig(ops_text(WALK))
    git(rig.root, "checkout", "-q", "-b", branch)
    rig.ops.write_text(ops_text(WALK, PLAIN))
    git(rig.root, "commit", "-qam", "chore(ops): one more")
    said = _refused(rig, f"is on {branch}", "`fr isolation up --branch feat/walk`")
    assert "push" not in said
    git(rig.root, "push", "-q", "origin", branch)
    _refused(rig, f"is on {branch}")


def test_a_pr_of_another_branch_is_refused(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    rig.forge.pr["head_ref"] = "feat/other"
    _refused(rig, "PR #5 is of the branch feat/other, not of feat/walk")


def test_an_origin_that_cannot_be_read_is_not_an_unpushed_branch(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    git(rig.root, "remote", "set-url", "origin", f"file://localhost{rig.root}/gone.git")
    assert "push" not in _refused(rig, "cannot compare the ops with origin/feat/walk")


def test_ops_that_git_ignores_are_not_committed(make_rig: Any) -> None:
    rig = make_rig(ops_text(left_out=True))
    rig.ops.unlink()
    git(rig.root, "commit", "-qam", "chore(ops): none")
    git(rig.root, "push", "-q", "origin", "feat/walk")
    (rig.root / ".git" / "info" / "exclude").write_text("ops.yaml\n")
    rig.ops.write_text(ops_text(WALK))
    _refused(rig, "not committed")


def test_a_marker_whose_author_cannot_be_read_is_not_a_missing_one(
    make_rig: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = make_rig(ops_text(WALK))
    rig.passed()

    def unread(repo: str, login: str) -> str:
        raise OSError("HTTP 503")

    monkeypatch.setattr(rig.forge, "repo_permission", unread)
    _refused(rig, "who wrote its markers is not known", "HTTP 503")


def test_an_exit_that_cannot_be_read_is_refused(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    (rig.root / ".fr").mkdir(exist_ok=True)
    (rig.root / ".fr" / "triage.yaml").write_text("exit: [\n")
    _refused(rig, "the exit is not known")


@pytest.mark.parametrize(
    ("settings", "said"),
    [("forge:\n  labels: off\n", "forge.labels: off"), ("artifacts:\n  gates: off\n", "gates")],
)
def test_labels_or_gates_off_are_refused_before_anything_is_read(
    make_rig: Any, monkeypatch: pytest.MonkeyPatch, settings: str, said: str
) -> None:
    rig = make_rig(ops_text(WALK))
    git(rig.root, "checkout", "-q", "main")  # the repo's settings are the default branch's
    land_on_main(rig.root, settings)
    git(rig.root, "checkout", "-q", "feat/walk")
    monkeypatch.setattr("fr.run.cursors.find_run", _unread)  # nothing of the run is read
    _refused(rig, said)


def test_comments_off_refuse_ops_that_need_a_marker_before_any_write(make_rig: Any) -> None:
    """l-tests-r8: refused with the other checks, not half way through the writes."""
    rig = make_rig(ops_text(left_out=True))
    git(rig.root, "checkout", "-q", "main")
    land_on_main(rig.root, "forge:\n  comments: off\n")
    git(rig.root, "checkout", "-q", "feat/walk")
    rig.change_ops(ops_text(WALK))
    _refused(rig, "run r1 owes ops-pre", "forge.comments: off", "its marker cannot be written")


def _unread(*_a: object, **_k: object) -> None:
    raise AssertionError("the run was read")


def test_a_forge_that_cannot_label_a_pr_is_refused(make_rig: Any) -> None:
    rig = make_rig(ops_text(WALK))
    rig.forge.edit_pr_labels = UnsupportedBatchOps.edit_pr_labels.__get__(rig.forge)  # type: ignore[method-assign]
    _refused(rig, "cannot label a PR")


def test_a_stealth_workspace_is_refused_before_anything_is_read(
    make_rig: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    rig = make_rig(ops_text(WALK))
    marker = '{"toplevel": "%s", "branch": "feat/walk", "mode": "worktree", "placement": "stealth"}'
    (rig.root / ".fr-isolation").write_text(marker % rig.root)
    monkeypatch.setattr("fr.settings.load_settings", _unread)
    _refused(rig, "stealth placement")


def test_a_changed_debug_declaration_publishes_again_once_reviewed_through_the_printed_reshape(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R20, through the CLI on a real fix: deliver, publish, change the declaration (refused,
    naming the reshape), run the printed reshape, declare, review and deliver again, publish.
    One step is stated by hand: the shape's deliver here emits no PR (a real one needs a live PR
    body), so the PR it opened is written into the cursor's deliver step after each delivery."""
    import yaml
    from fr.artifacts.layout import layout_for, repo_rel
    from fr.record.model import RECORD_SCHEMA_VERSION, record_path
    from fr.run import units
    from fr.run.followup import declaration_path
    from fr.run.model import load_run_state

    from tests.unit.test_run_cli import _brief_of
    from tests.unit.test_solo_debug import _PLAIN_DELIVER, _delivering

    op = {"id": "enable", "phase": "pre-merge", "summary": "Enable the flag", "check": "proof"}
    declared = {"schema_version": 2, "ops": [op]}
    root, cli = _delivering(tmp_path, monkeypatch, declared, shape=_PLAIN_DELIVER)
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", str(origin))
    git(root, "remote", "add", "origin", f"file://localhost{origin}")
    seed = git(root, "rev-list", "--max-parents=0", "HEAD").strip()
    git(root, "push", "-q", "origin", f"{seed}:refs/heads/main")
    git(root, "fetch", "-q", "origin")
    git(root, "remote", "set-head", "origin", "main")
    forge = FakeForge(queue_lands=False)
    monkeypatch.setattr("fr.commands.ops_cmd._publish_forge", lambda _root: forge)
    monkeypatch.setattr("fr.verification.labels.client_for", lambda _root: forge)

    def ok(*args: str) -> str:
        done = cli(*args)
        assert done.exit_code == 0, (done.output, done.exception)
        return str(done.output)

    def deliver(issued: str) -> None:
        git(root, "push", "-q", "-u", "origin", "HEAD:refs/heads/b")  # fr pushes its cursor
        ok("run", "resolve", "r", "--step", "deliver", "--ticket", issued, "--state", "done")
        state = load_run_state(root, "r")
        record = state.steps["deliver"].model_copy(update={"emitted": {"pr": URL}})
        state.steps["deliver"] = record  # by hand: see the docstring
        save_run_state(root, state)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "chore(fr): delivered")
        git(root, "push", "-q", "-u", "origin", "HEAD:refs/heads/b")
        forge.pr.update(head_oid=git(root, "rev-parse", "HEAD").strip(), head_ref="b")

    deliver(
        units.open_attempt(load_run_state(root, "r").steps["deliver"], "step/deliver").ticket.id
    )
    first = cli("ops", "publish", "--run", "r")
    assert first.exit_code == 0, first.output
    published = [o for c in forge.comments if (o := parse_owed(c["body"]))]
    path = declaration_path(layout_for(root), "r")
    path.write_text(path.read_text().replace("Enable the flag", "Enable both flags"))
    git(root, "commit", "-qam", "chore(fr): the declaration changed")
    git(root, "push", "-q", "origin", "HEAD:refs/heads/b")
    forge.calls.clear()

    refused = cli("ops", "publish", "--run", "r")

    assert refused.exit_code == 2 and "nothing written" in refused.output, refused.output
    assert not [c for c in forge.calls if c[0] in WRITES]
    (printed,) = re.findall(r"`(fr run reshape r --reopen-debug --yes)`", refused.output)
    # the reshape asks the forge whether the fix merged: its PR #5 is open
    open_pr = [{"number": 5, "state": "OPEN", "headRefName": "b", "isCrossRepository": False}]
    monkeypatch.setattr(forge, "list_prs_by_head", lambda repo, branch: open_pr, raising=False)
    monkeypatch.setattr("fr.hostclient.client_for", lambda _root: forge)
    ok(*shlex.split(printed)[1:])
    changed = {**declared, "ops": [{**op, "summary": "Enable both flags"}]}
    entry = {"kind": "review", "id": "d-review-2", "title": "review", "body": "no findings"}
    for step, fields in (
        ("debug", {"emitted": {"debug": repo_rel("journal-debug", "bug")}, "followup": changed}),
        ("review", {"journal": [entry],
                    "evidence": {"review": "d-review-2", "reviewer": "another"}}),
    ):  # fmt: skip
        ticket = _brief_of(ok("run", "advance", "r"))["unit"]["ticket"]
        record = record_path(root, "r", step)
        record.parent.mkdir(parents=True, exist_ok=True)
        head = dict(schema_version=RECORD_SCHEMA_VERSION, run="r", step=step, outcome="done")
        record.write_text(yaml.safe_dump({**head, "ticket": ticket, **fields}))
        ok("run", "resolve", "r", "--step", step, "--record", str(record), "--no-advance")
    deliver(_brief_of(ok("run", "advance", "r"))["unit"]["ticket"])

    again = cli("ops", "publish", "--run", "r")

    assert again.exit_code == 0, again.output
    (now,) = [o for c in forge.comments if (o := parse_owed(c["body"]))]
    assert published and now.digest != published[0].digest


@pytest.mark.parametrize("error", ["forge", "git"])
def test_a_pr_that_cannot_be_read_while_the_pass_is_judged_refuses(
    make_rig: Any, monkeypatch: pytest.MonkeyPatch, error: str
) -> None:
    """l-errors-r1: the second read of the PR in one command, and git that cannot run."""
    from fr.gh import GhError
    from fr.git import GitUnavailableError

    rig = make_rig(ops_text(WALK), labels=("gate:ops-pre-passed",))
    rig.passed()
    views: list[int] = []
    real = rig.forge.pr_view

    def pr_view(repo: str, number: int) -> Any:
        views.append(number)
        if len(views) > 1:
            raise GhError("HTTP 502: a bad\x1b[2J gateway")
        return real(repo, number)

    def no_git(*a: Any, **k: Any) -> Any:
        raise GitUnavailableError("git timed out after 30s")

    if error == "forge":
        rig.forge.pr_view = pr_view
    else:
        monkeypatch.setattr("fr.ops.gate.build_moved", no_git)
    said = _refused(rig, "HTTP 502" if error == "forge" else "git timed out")
    assert "\x1b" not in said
