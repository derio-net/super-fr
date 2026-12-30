"""Stage 1 when the PR head moved after pre-merge ops were proven (spec
2026-12-batch-premerge-ops-coverage R15, review p2-r15, p2-r16), under the `repo` placement with
real git, workspaces and `fr` commands (`tests.unit.ops_unit_support`)."""

from __future__ import annotations

import re
import shlex
import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops.gate import StageFailed, stage_1
from fr.run.model import save_run_state

from tests.fixture_loader import unit_fixture
from tests.unit.ops_unit_support import (
    OPS_ENV,
    PROFILES,
    Answers,
    commit,
    gate_of,
    invoke,
    isolated_fr,
    operator,
    pr_forge,
    workspace,
)
from tests.unit.settings_repo import git, make_repo
from tests.unit.test_ops_coverage import PLAN_REL, _planned

__all__ = ["operator"]

OPS = """schema_version: 4
ops:
  - {id: walk-live, summary: Walk it, phase: pre-merge, check: proof, rows: [live]}
"""


class Rig:
    """Run r1 on `feat/walk`, its PR open, stage 1 once run and its op proven at the first head.
    *before* adds to the PR before it is first pushed; without *prove* the op stays open."""

    forged = ""  # the commit of a record nobody made (`test_ops_forged_records`)

    def __init__(
        self, tmp_path: Path, before: Callable[[Rig], None] | None = None, prove: bool = True
    ) -> None:
        self.primary = make_repo(tmp_path)
        wrapper = self.primary / "scripts/validate-plans.sh"  # `fr isolation up` asks for it
        wrapper.parent.mkdir()
        wrapper.write_text("exit 0\n")
        wrapper.chmod(0o755)
        commit(self.primary, {".fr/profiles.yaml": PROFILES, "app.txt": "0\n"})
        git(self.primary, "push", "-q", "origin", "main")
        self.ws = workspace(self.primary, "feat/walk")
        state = _planned(self.ws, OPS)
        plan = unit_fixture("v2_plan_minimal")
        for name in ("_meta.yaml", "01.yaml"):
            text = (plan / name).read_text().replace('state: " "', "state: x")
            (self.ws / PLAN_REL / name).write_text(text)
        held = save_run_state(self.ws, state)
        mine = self.primary / held.relative_to(self.ws)  # where the gate is run from holds it too
        mine.parent.mkdir(parents=True)
        shutil.copy(held, mine)
        commit(self.ws, {"app.txt": "1\n"}, "feat: the good part")
        commit(self.ws, {"bad.py": "bad\n"}, "feat: a part the PR drops later")
        if before is not None:
            before(self)
        self.first = self.push()
        assert "closes by a recorded proof" in self.refused()
        if prove:
            self.prove("at the first head")

    @property
    def ops(self) -> Path:
        from fr.isolation.types import load_state

        state = load_state(self.primary, f"chore/ops-{Path(PLAN_REL).name}")
        assert state is not None
        return Path(state.worktree)

    def push(self) -> str:
        git(self.ws, "push", "-q", "--force", "-u", "origin", "feat/walk")
        return git(self.ws, "rev-parse", "HEAD").strip()

    def stage_1(self) -> None:
        gate, _ = gate_of(self.primary, "r1", pr_forge(self.primary, "feat/walk"), Answers())
        stage_1(gate)

    def refused(self) -> str:
        with pytest.raises(StageFailed) as caught:
            self.stage_1()
        return caught.value.why

    def recut(self) -> str:
        """The gate after the head moved: its first refusal, whose command is run (with
        `--force`, which `down` asks for while the PR is not on main), and what the next run
        then says."""
        why = self.refused()
        assert "was cut from" in why, why
        (down,) = re.findall(r"`fr (isolation down [^`]+)`", why)
        code, out = isolated_fr([*shlex.split(down), "--force"], self.primary)
        assert code == 0, out
        return self.refused()

    def prove(self, note: str, *more: str) -> Any:
        done = invoke(self.ops, "ops", "prove", "walk-live", "--plan", PLAN_REL, "--run", "r1",
                      "--note", note, *more, env=OPS_ENV)  # fmt: skip
        assert done.exit_code == 0, (done.output, done.exception)
        return done

    def passes_with_a_new_proof(self, head: str) -> None:
        """Stage 1 takes the workspace and asks for a proof on this build; one made as asked is
        bound to *head*, and stage 1 is done."""
        why = self.refused()
        assert "was cut from" not in why and "ops prove walk-live" in why, why
        self.prove("at the new head")
        assert f"head: {head}" in self.journal()
        self.stage_1()

    def journal(self) -> str:
        journals = self.ops / ARTIFACT_ROOT / "journals"
        return "".join(p.read_text() for p in journals.rglob("*.md"))

    def walks(self) -> list[str]:
        (path,) = (self.ops / "docs/acceptance/features").glob("*.yaml")
        rows = {r["id"]: r for r in yaml.safe_load(path.read_text())["rows"]}
        return [w["evidence"] for w in rows["live"].get("walks") or []]


@pytest.fixture
def rig(tmp_path: Path, operator: None) -> Rig:
    return Rig(tmp_path)


def _printed(why: str, verb: str) -> int:
    """Run the one `git -C … <verb> …` command *why* prints, as printed; its exit."""
    (command,) = re.findall(rf"`(git -C \S+ {verb} [^`]+)`", why)
    return subprocess.run(shlex.split(command), capture_output=True, check=False).returncode


def _touch_the_row(rig: Rig) -> dict[str, str]:
    """The fragment with the PR's own change of the row, which the walk's commit conflicts with."""
    (path,) = (rig.ws / "docs/acceptance/features").glob("*.yaml")
    text = path.read_text().replace(
        "status: walk-owed\n", "status: walk-owed\n  notes: the PR says so\n", 1
    )
    assert "the PR says so" in text
    return {path.relative_to(rig.ws).as_posix(): text}


def _resolve(rig: Rig, side: str) -> None:
    """Take *side* (the evidence's) of each conflicted file."""
    files = git(rig.ops, "diff", "--name-only", "--diff-filter=U").split()
    assert files
    git(rig.ops, "checkout", side, "--", *files)
    git(rig.ops, "add", *files)


def _drop_the_bad_part(rig: Rig, files: dict[str, str]) -> str:
    """The PR's branch rewritten without `bad.py`, *files* in its place, and force-pushed."""
    git(rig.ws, "reset", "-q", "--hard", "HEAD~1")
    commit(rig.ws, files, "feat: another part")
    return rig.push()


def _keep_the_resolution(rig: Rig, why: str) -> None:
    """Run the commands *why* prints for a hand merge that a replay would drop, as printed."""
    end = 'chore(ops): the evidence of this branch"'
    script = why[why.index("  git -C ") : why.index(end) + len(end)]
    if subprocess.run(["bash", "-c", script], capture_output=True, check=False).returncode:
        _resolve(rig, "--ours")
        git(rig.ops, "commit", "-q", "--no-edit")
        assert subprocess.run(["bash", "-c", script], check=False).returncode == 0


def _merge_by_hand(rig: Rig, files: dict[str, str]) -> None:
    """The PR gains *files* and a change of the row, and the merge the gate then prints is
    resolved by hand; the gate is not run again."""
    commit(rig.ws, {**files, **_touch_the_row(rig)}, "feat: more")
    rig.push()
    assert _printed(rig.recut(), "merge") != 0
    _resolve(rig, "--ours")
    git(rig.ops, "commit", "-q", "--no-edit")


def _own(rig: Rig, head: str) -> list[str]:
    return git(rig.ops, "log", "--format=%s", f"{head}..HEAD").splitlines()


def test_a_hand_merge_of_the_new_head_is_taken_by_the_next_run(rig: Rig) -> None:
    """p2-r15: the merge conflicts, the printed one is resolved by hand, and stage 1 goes on."""
    commit(rig.ws, {"app.txt": "2\n", **_touch_the_row(rig)}, "feat: more")
    head = rig.push()
    why = rig.recut()
    assert git(rig.ops, "status", "--porcelain").strip() == ""  # the failed merge was aborted
    assert _printed(why, "merge") != 0
    assert "was cut from" in rig.refused()  # not while the merge is only begun
    _resolve(rig, "--ours")
    git(rig.ops, "commit", "-q", "--no-edit")
    rig.passes_with_a_new_proof(head)


def test_a_rewritten_head_takes_only_the_ops_branchs_own_commits(rig: Rig) -> None:
    """p2-r16: what the PR dropped is not in the workspace, and the evidence is."""
    before = _own(rig, rig.first)
    head = _drop_the_bad_part(rig, {"app.txt": "2\n"})
    assert "ops prove walk-live" in rig.recut()
    assert not (rig.ops / "bad.py").exists() and (rig.ops / "app.txt").read_text() == "2\n"
    assert _own(rig, head)[-len(before) :] == before and rig.walks()
    rig.passes_with_a_new_proof(head)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_replay_that_conflicts_leaves_the_workspace_and_prints_the_rebase(rig: Rig) -> None:
    head = _drop_the_bad_part(rig, {"app.txt": "2\n", **_touch_the_row(rig)})
    was = git(rig.ops, "rev-parse", "HEAD")
    why = rig.recut()
    assert git(rig.ops, "rev-parse", "HEAD") == was
    assert git(rig.ops, "status", "--porcelain").strip() == ""
    assert git(rig.ops, "symbolic-ref", "--short", "HEAD").strip().startswith("chore/ops-")
    assert _printed(why, "rebase") != 0
    assert "was cut from" in rig.refused()  # not while the evidence is only half replayed
    while "rebase in progress" in git(rig.ops, "status"):
        _resolve(rig, "--theirs")
        git(rig.ops, "-c", "core.editor=true", "rebase", "--continue")
    assert not (rig.ops / "bad.py").exists()
    rig.passes_with_a_new_proof(head)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_hand_merge_of_a_rewritten_head_is_never_taken_as_it_is(rig: Rig) -> None:
    """The head is in it, and so is the code the PR dropped: the replay takes that out."""
    head = _drop_the_bad_part(rig, {"app.txt": "2\n"})
    git(rig.ops, "merge", "-q", "--no-edit", head)
    assert (rig.ops / "bad.py").exists()
    assert "ops prove walk-live" in rig.recut()
    assert not (rig.ops / "bad.py").exists() and rig.walks()
    rig.passes_with_a_new_proof(head)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_hand_rebase_that_copied_the_dropped_code_is_set_aside(rig: Rig) -> None:
    """A plain `git rebase` copies the PR's old commits: no replay can tell them from evidence."""
    head = _drop_the_bad_part(rig, {"app.txt": "2\n"})
    git(rig.ops, "rebase", "-q", head)
    assert (rig.ops / "bad.py").exists()
    why = rig.recut()
    was = git(rig.ops, "rev-parse", "HEAD").strip()
    for verb in ("branch", "reset"):
        assert _printed(why, verb) == 0
    assert git(rig.ops, "rev-parse", "HEAD").strip() == head
    assert was in git(rig.ops, "for-each-ref", "--format=%(objectname)", "refs/heads/")
    rig.passes_with_a_new_proof(head)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_workspace_with_no_recorded_cut_is_not_guessed_at(rig: Rig) -> None:
    """Which commits are the ops branch's own cannot be told, so none is taken for evidence."""
    from fr.ops.gate import gate_state_path

    head = _drop_the_bad_part(rig, {"app.txt": "2\n"})
    gate_state_path(rig.primary, "r1").unlink()
    why = rig.recut()
    for verb in ("branch", "reset"):
        assert _printed(why, verb) == 0
    rig.passes_with_a_new_proof(head)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_replay_never_loses_what_a_hand_merge_resolved(rig: Rig) -> None:
    """After the route of p2-r15 the resolution is in the merge commit alone, which a replay
    drops: the refusal prints the commands that keep it."""
    commit(rig.ws, {"app.txt": "2\n", **_touch_the_row(rig)}, "feat: more")
    rig.push()
    _printed(rig.recut(), "merge")
    _resolve(rig, "--ours")
    git(rig.ops, "commit", "-q", "--no-edit")
    rig.refused()  # taken: the cut is the second head now
    git(rig.ws, "reset", "-q", "--hard", "HEAD~2")
    commit(rig.ws, {"app.txt": "3\n"}, "feat: rewritten")
    head = rig.push()
    _keep_the_resolution(rig, rig.recut())
    assert not (rig.ops / "bad.py").exists() and rig.walks()
    rig.passes_with_a_new_proof(head)


def test_a_head_merged_by_hand_and_then_rewritten_leaves_no_dropped_code(rig: Rig) -> None:
    """p2-r18: the merged head was asked for and never became the cut. A commit of the ops
    branch's own that touches a product file is kept."""
    commit(rig.ops, {"README.md": "an op wrote this\n"}, "chore: what an op changed")
    _merge_by_hand(rig, {"app.txt": "2\n", "extra.py": "dropped later\n"})
    git(rig.ws, "rm", "-q", "extra.py")
    git(rig.ws, "commit", "-q", "--amend", "--no-edit")
    head = rig.push()
    _keep_the_resolution(rig, rig.recut())
    assert not (rig.ops / "extra.py").exists() and rig.walks()
    assert (rig.ops / "README.md").read_text() == "an op wrote this\n"
    rig.passes_with_a_new_proof(head)
    assert not (rig.ops / "extra.py").exists()


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_every_head_asked_for_since_the_cut_is_the_prs(rig: Rig) -> None:
    """p2-r18: two heads merged by hand before a run took either, both dropped since."""
    _merge_by_hand(rig, {"app.txt": "2\n", "extra.py": "dropped later\n"})
    git(rig.ws, "rm", "-q", "extra.py")
    (rig.ws / "extra2.py").write_text("dropped later too\n")
    git(rig.ws, "add", "extra2.py")
    git(rig.ws, "commit", "-q", "--amend", "--no-edit")
    second = rig.push()
    assert "was cut from" in rig.refused()
    begun = ["git", "-C", str(rig.ops), "merge", "-q", "--no-edit", second]
    assert subprocess.run(begun, capture_output=True, check=False).returncode != 0
    _resolve(rig, "--ours")
    git(rig.ops, "commit", "-q", "--no-edit")
    assert (rig.ops / "extra.py").exists() and (rig.ops / "extra2.py").exists()
    git(rig.ws, "rm", "-q", "extra2.py")
    git(rig.ws, "commit", "-q", "--amend", "--no-edit")
    head = rig.push()
    _keep_the_resolution(rig, rig.recut())
    assert not list(rig.ops.glob("extra*.py")) and rig.walks()
    rig.passes_with_a_new_proof(head)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_head_asked_for_that_is_no_longer_here_refuses(rig: Rig) -> None:
    """What such a head held cannot be told, so nothing in the workspace is taken for evidence."""
    import json

    from fr.ops.gate import gate_state_path

    path = gate_state_path(rig.primary, "r1")
    path.write_text(json.dumps({**json.loads(path.read_text()), "asked": ["d" * 40]}))
    commit(rig.ws, {"app.txt": "2\n"}, "feat: more")
    head = rig.push()
    why = rig.recut()
    assert "d" * 12 in why, why
    for verb in ("branch", "reset"):
        assert _printed(why, verb) == 0
    rig.passes_with_a_new_proof(head)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_hand_merge_with_no_recorded_cut_is_not_taken(rig: Rig) -> None:
    """The asked head alone tells nothing of what the workspace held before it."""
    from fr.ops.gate import gate_state_path

    head = _drop_the_bad_part(rig, {"app.txt": "2\n"})
    gate_state_path(rig.primary, "r1").unlink()
    git(rig.ops, "merge", "-q", "--no-edit", head)
    assert "was cut from unknown" in rig.refused()
    why = rig.recut()
    for verb in ("branch", "reset"):
        assert _printed(why, verb) == 0
    rig.passes_with_a_new_proof(head)


def _back_to_the_cut(rig: Rig) -> None:
    """The PR's branch force-pushed back to the head the workspace was cut from."""
    git(rig.ws, "reset", "-q", "--hard", rig.first)
    assert rig.push() == rig.first


def _proves_at_the_cut(rig: Rig) -> None:
    rig.stage_1()  # the proof made at this head counts again
    rig.prove("back at the first head")
    last = rig.journal().rindex("op walk-live: proof")
    assert f"head: {rig.first}" in rig.journal()[last:]
    rig.stage_1()


def test_a_pr_put_back_to_the_cut_leaves_nothing_of_the_head_merged_since(rig: Rig) -> None:
    """p2-r18: the cut is the PR's head again, but the workspace holds another one's commits."""
    commit(rig.ops, {"README.md": "an op wrote this\n"}, "chore: what an op changed")
    _merge_by_hand(rig, {"app.txt": "2\n", "extra.py": "dropped later\n"})
    _back_to_the_cut(rig)
    _keep_the_resolution(rig, rig.recut())
    assert not (rig.ops / "extra.py").exists() and rig.walks()
    assert (rig.ops / "README.md").read_text() == "an op wrote this\n"
    assert (rig.ops / "app.txt").read_text() == "1\n"
    _proves_at_the_cut(rig)
    assert not (rig.ops / "extra.py").exists()


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_pr_put_back_to_the_cut_with_nothing_merged_goes_on(rig: Rig) -> None:
    before = git(rig.ops, "rev-parse", "HEAD")
    commit(rig.ws, {"app.txt": "2\n"}, "feat: more")
    rig.push()
    assert "was cut from" in rig.refused()
    _back_to_the_cut(rig)
    _proves_at_the_cut(rig)
    git(rig.ops, "merge-base", "--is-ancestor", before.strip(), "HEAD")  # nothing was replayed


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_head_dropped_by_way_of_the_cut_stays_known(rig: Rig) -> None:
    """C1, C2 merged by hand, C1 again, then C3: the run at C1 settled nothing."""
    _merge_by_hand(rig, {"app.txt": "2\n", "extra.py": "dropped later\n"})
    _back_to_the_cut(rig)
    assert "was cut from" in rig.refused()
    commit(rig.ws, {"app.txt": "3\n"}, "feat: another way")
    head = rig.push()
    _keep_the_resolution(rig, rig.recut())
    assert not (rig.ops / "extra.py").exists() and rig.walks()
    rig.passes_with_a_new_proof(head)


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_an_unfinished_merge_settles_nothing(rig: Rig) -> None:
    """At the cut again while the merge is only begun: finished later, it is still known."""
    commit(rig.ws, {"extra.py": "dropped later\n", **_touch_the_row(rig)}, "feat: more")
    rig.push()
    assert _printed(rig.recut(), "merge") != 0
    _back_to_the_cut(rig)
    assert "was cut from" in rig.refused()
    _resolve(rig, "--ours")
    git(rig.ops, "commit", "-q", "--no-edit")
    assert "was cut from" in rig.refused()


@pytest.mark.scenario  # each builds the PR and its workspace anew
def test_a_recorded_stage_1_is_not_done_while_another_head_was_asked_for(rig: Rig) -> None:
    """Stage 1 was done at C1 before C2 came: at C1 again, the unit never reaches the pass."""
    from fr.ops.gate import run

    rig.stage_1()
    _merge_by_hand(rig, {"app.txt": "2\n", "extra.py": "dropped later\n"})
    _back_to_the_cut(rig)
    gate, said = gate_of(rig.primary, "r1", pr_forge(rig.primary, "feat/walk"), Answers())
    result = run(gate, "ops-pre")
    assert result.failed == 1 and "was cut from" in result.why, (result, said)


def _unit(rig: Rig, forge: Any) -> Any:
    """`fr ops gate --run r1 --gate ops-pre` as the base clone builds it; its result."""
    from fr.ops.gate import run

    gate, said = gate_of(rig.primary, "r1", forge, Answers())
    result = run(gate, "ops-pre")
    return result, said


@pytest.mark.scenario  # the unit's stages, five times over
def test_one_recut_settles_a_moved_head_through_the_unit(rig: Rig) -> None:
    """A moved head takes one re-cut: stage 1 stops there for a proof on the new build, the next
    run takes it up on that cut, and stage 2 judges the head stage 1 finished on."""
    from fr.verification.lifecycle import parse_release

    from tests.unit.ops_unit_support import publish

    forge = pr_forge(rig.primary, "feat/walk")
    publish(rig.ws, "r1", forge)
    first, said = _unit(rig, forge)
    assert first.ok, (first, said)
    commit(rig.ws, {"app.txt": "2\n"}, "feat: more")
    head = forge.pr["head_oid"] = rig.push()
    moved, _ = _unit(rig, forge)
    assert not moved.ok, moved
    (down,) = re.findall(r"`fr (isolation down [^`]+)`", moved.why)
    code, out = isolated_fr([*shlex.split(down), "--force"], rig.primary)
    assert code == 0, out
    asked, _ = _unit(rig, forge)
    assert not asked.ok and "ops prove walk-live" in asked.why, asked
    assert "the build moved, the op did not" in asked.why, asked
    rig.prove("at the new head")

    passed, said = _unit(rig, forge)

    assert passed.ok, (passed, said)
    released = [r for c in forge.comments if (r := parse_release(c["body"])) is not None]
    assert released[-1].head == head


class Branch:
    """`feat/x` of a real clone, its op proven at the head `proved`: each step adds a commit."""

    def __init__(self, tmp_path: Path) -> None:
        self.tmp, self.root = tmp_path, make_repo(tmp_path)
        git(self.root, "checkout", "-q", "-b", "feat/x")
        self.proved = commit(self.root, {"app.txt": "1\n"}, "feat: x")
        self.n = 0

    def _main(self) -> None:
        """The default branch gains a file."""
        self.n += 1
        git(self.root, "checkout", "-q", "main")
        commit(self.root, {f"main{self.n}.txt": "main's\n"}, "feat: main moves")
        git(self.root, "push", "-q", "origin", "main")
        git(self.root, "checkout", "-q", "feat/x")

    def fr(self) -> None:
        self.n += 1
        commit(self.root, {f"{ARTIFACT_ROOT}/plans/p/ops.yaml": f"{self.n}\n"}, "chore(ops): op")

    def code(self) -> None:
        self.changed = commit(self.root, {"app.txt": "2\n"}, "feat: the code moves")

    def revert(self) -> None:
        git(self.root, "revert", "--no-edit", self.changed)

    def merge(self) -> None:
        self._main()
        git(self.root, "merge", "-q", "--no-edit", "main")

    def ours(self) -> None:
        self._main()
        git(self.root, "merge", "-q", "--no-edit", "-s", "ours", "main")

    def edited(self) -> None:
        self._main()
        git(self.root, "merge", "-q", "--no-commit", "main")
        commit(self.root, {f"main{self.n}.txt": "resolved by hand\n"}, "merge main")

    def side(self) -> None:
        git(self.root, "checkout", "-q", "-b", "side")
        commit(self.root, {"side.txt": "another branch's\n"}, "feat: side")
        git(self.root, "checkout", "-q", "feat/x")
        git(self.root, "merge", "-q", "--no-ff", "--no-edit", "side")

    def rewritten(self) -> None:
        """The proven commit is gone from the branch, its code is not."""
        git(self.root, "commit", "-q", "--amend", "-m", "feat: x, in other words")

    def moved(self) -> bool:
        from fr.commands.ops_gate_cmd import HostCheckout, OpsWorkspace
        from fr.ops.gate import Gate, GateTarget, HostGateState, build_moved

        from tests.unit.test_ops_gate import PLAN, REPO, FakeForge, FakePrompt, _state, auto_remote

        head = git(self.root, "rev-parse", "HEAD").strip()
        state = HostGateState(self.tmp / f"state-{head}.json")
        state.mark(1, head=head)
        state.set_cut(head)
        target = GateTarget(run=_state(), repo=REPO, pr=5, plan_rel=PLAN, profile="ops",
                            primary=self.root)  # fmt: skip
        gate = Gate(target, HostCheckout(self.root), FakeForge(), FakePrompt(), [].append, state,
                    auto_remote())  # fmt: skip
        return build_moved(gate, OpsWorkspace(self.root), self.proved) is not None


@pytest.mark.parametrize(
    ("steps", "moved"),
    [
        ("fr", False),
        ("merge", False),
        ("fr merge", False),
        ("merge fr", False),
        ("fr merge fr merge", False),
        ("code revert", False),
        ("code revert merge", False),
        ("code", True),
        ("merge code", True),
        ("code merge revert", True),  # the merge was made on other code than the proven one
        ("ours", True),
        ("ours merge", True),
        ("ours fr merge", True),
        ("edited", True),
        ("side", True),
        ("side merge", True),
        ("rewritten", True),
    ],
)
def test_a_proof_keeps_through_fr_only_commits_and_clean_merges_alone(
    tmp_path: Path, steps: str, moved: bool
) -> None:
    """R15, real git: the commits since the proof are judged one after another, in any order.
    What drops the default branch's code, or changes the product's, moves the build."""
    branch = Branch(tmp_path)
    for step in steps.split():
        getattr(branch, step)()
    assert branch.moved() is moved


def test_commits_that_cannot_be_read_have_moved_the_build(tmp_path: Path) -> None:
    branch = Branch(tmp_path)
    branch.fr()
    tree = git(branch.root, "rev-parse", "HEAD^{tree}").strip()
    assert not branch.moved()
    (branch.root / ".git/objects" / tree[:2] / tree[2:]).unlink()
    assert branch.moved()
    branch.proved = "d" * 40
    assert branch.moved()


def test_git_takes_no_option_from_the_head_of_a_proof(tmp_path: Path) -> None:
    """l-security-r3: `rev-list --output=<path>` would write a file outside the checkout."""
    from fr.triage.gitseam import Checkout, GitError

    branch = Branch(tmp_path)
    branch.fr()
    head = git(branch.root, "rev-parse", "HEAD").strip()
    (tmp_path / "outside").mkdir()
    option = f"--output={tmp_path}/outside/pwned"
    with pytest.raises(GitError):
        Checkout.at(branch.root).proof_covers(option, head)
    branch.proved = option
    assert branch.moved()
    assert list((tmp_path / "outside").iterdir()) == []
