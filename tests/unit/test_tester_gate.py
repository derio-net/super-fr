"""`fr tester gate`: the tester gate's walker (spec 2026-11-29-tester-gate-walker R9-R17).

Every port is a fake, in `tests/unit/test_ops_gate.py`'s style: the host (`fr isolation
up/verify-merge`), the evidence workspace (git and this `fr` there), the forge and the
operator's terminal. The workspace's files are real, so the ledger, the Test Plan and the
step outcomes are the real readers.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ops.gate import GateTarget, HostGateState
from fr.tester import gate as tg
from fr.tester.state import HostTesterState

from tests.unit.requirements_support import row, write_matrix
from tests.unit.test_ops_gate import (
    HEAD,
    PLAN,
    PRIMARY,
    REPO,
    SPEC,
    SPEC_SLUG,
    TIP,
    FakeForge,
    FakeHost,
    FakePrompt,
    FakeTree,
    _state,
    auto_remote,
)
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture

OPS_BRANCH = "chore/ops-p"
ARCHIVE_BRANCH = "chore/archive-p"
TWO_STEPS = "- [ops-post] walk the stage\n- [tester] click the page\n- [tester] print the page\n"


class TTree(FakeTree):
    """The evidence workspace: a branch, and a `fr gate pass` that swaps the PR's labels."""

    def __init__(self, path: Path, forge: TForge) -> None:
        super().__init__(path)
        self.forge = forge
        self.on = OPS_BRANCH
        self.real_pass = False

    def branch(self) -> str:
        return self.on

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        args = list(args)
        if args[:2] == ["gate", "pass"]:  # the tester gate's own blockers are the sequencer's
            self.calls.append(("fr", (args, terminal)))
            if self.gate_pass_code:
                return self.gate_pass_code, "fr gate pass: still held"
            instance = args[args.index("--gate") + 1]
            if self.real_pass:  # the swap `fr gate pass` makes, through its own function
                from fr.verification.labels import pass_gate

                pass_gate(self.forge, REPO, 5, instance, why="walked")
                return 0, ""
            labels = [x for x in self.forge.pr["labels"] if x != f"gate:{instance}"]
            self.forge.pr["labels"] = [*labels, f"gate:{instance}-passed"]
            return 0, ""
        if args[:2] == ["acceptance", "set-status"] and "--walk" in args:
            self.calls.append(("fr", (args, terminal)))
            self._walk_row(args)
            return 0, ""
        return super().fr(args, terminal=terminal)

    def _walk_row(self, args: list[str]) -> None:
        """What `fr acceptance set-status --walk` writes: a passing walk and the status."""
        frag = self.path / f"docs/acceptance/features/{SPEC_SLUG}.yaml"
        data = yaml.safe_load(frag.read_text())
        for r in data["rows"]:
            if r["id"] == args[args.index("--id") + 1]:
                r["walks"] = [*(r.get("walks") or []), {
                    "strategy": args[args.index("--strategy") + 1],
                    "harness": args[args.index("--harness") + 1],
                    "model": args[args.index("--model") + 1],
                    "outcome": "pass", "at": "2026-10-22T10:00:00Z",
                    "evidence": args[args.index("--walk") + 1]}]  # fmt: skip
                r["status"] = args[args.index("--status") + 1]
        frag.write_text(yaml.safe_dump(data, sort_keys=False))


class TForge(FakeForge):
    def __init__(self, labels: Sequence[str]) -> None:
        super().__init__(state="MERGED")
        self.pr["labels"] = list(labels)
        self.by_head: dict[str, list[dict[str, Any]]] = {}

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        return self.by_head.get(branch, [])


class THost(FakeHost):
    def __init__(self, tree: TTree, branches: Sequence[str]) -> None:
        super().__init__(tree, up=False)
        self.branches = set(branches)
        self.verify_code = 0

    def workspace(self, branch: str) -> Any:
        return self.tree if branch in self.branches else None

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        args = list(args)
        if args[:2] == ["isolation", "up"]:
            self.calls.append((args, terminal))
            branch = args[args.index("--branch") + 1]
            self.branches.add(branch)
            self.tree.on = branch  # type: ignore[attr-defined]
            return 0, ""
        if args[:2] == ["isolation", "verify-merge"]:
            self.calls.append((args, terminal))
            return self.verify_code, ""
        return super().fr(args, terminal=terminal)


def _ops_state(root: Path) -> HostGateState:
    return HostGateState(root.parent / "gate-state" / "run-1.json")


def _tester_state(root: Path) -> HostTesterState:
    return HostTesterState(root.parent / "tester-state" / "run-1.json")


def _spec(root: Path, steps: str = TWO_STEPS, *, head: str = "", rows: str = "") -> None:
    (root / SPEC).write_text(
        f"# S\n\n## Verification\n\nstrategy: none\n{head}gate: developer\n{rows}\n"
        f"## Test Plan\n\n{steps}"
    )


def _row_spec(root: Path, steps: str) -> None:
    _spec(root, steps, rows="- rd: live — the tester walks it\ngate: rd=tester\n")
    write_matrix(root, [row(SPEC, rid="rd", status="walk-owed")])


def _setup(
    ops_root: Path,
    *,
    devops: bool = True,
    labels: Sequence[str] = ("gate:tester",),
    answers: Sequence[str] = (),
    confirms: Sequence[bool] = (),
    branches: Sequence[str] | None = None,
    stage_3: bool = True,
) -> tuple[tg.TesterGate, THost, TTree, TForge, FakePrompt, list[str]]:
    if not devops:
        (ops_root / PLAN / "ops.yaml").unlink()
    elif stage_3:
        _ops_state(ops_root).mark(3)  # the DevOps stage rebased the ops workspace
    forge = TForge(labels)
    tree = TTree(ops_root, forge)
    if branches is None:
        branches = [OPS_BRANCH] if devops else []
    host = THost(tree, branches)
    prompt = FakePrompt(confirms=confirms, answers=answers)
    said: list[str] = []
    target = GateTarget(run=_state(), repo=REPO, pr=5, plan_rel=PLAN, profile="ops",
                        primary=PRIMARY)  # fmt: skip
    gate = tg.TesterGate(
        target, host, forge, prompt, said.append, _ops_state(ops_root), auto_remote(),
        root=ops_root, ops_post=devops, tester=_tester_state(ops_root),
    )  # fmt: skip
    return gate, host, tree, forge, prompt, said


def _outcomes(tree: FakeTree) -> list[list[str]]:
    return [c[1][0] for c in tree.calls if c[0] == "fr" and c[1][0][:2] == ["closeout", "outcome"]]


def _fr(tree: FakeTree, *verb: str) -> list[list[str]]:
    return [c[1][0] for c in tree.calls if c[0] == "fr" and c[1][0][: len(verb)] == list(verb)]


def _flag(args: list[str], name: str) -> str:
    return args[args.index(name) + 1]


# ---------------------------------------------------- the sequencer (R9-R12)


def test_preview_lists_instances_and_steps_and_changes_nothing(ops_root: Path) -> None:
    _spec(ops_root)
    gate, host, tree, forge, prompt, said = _setup(ops_root, labels=["gate:tester"])
    lines = tg.preview(gate)
    text = "\n".join(lines)
    assert "tester: held" in text
    assert "step 2: click the page  [outcome: none]" in text
    assert "step 3: print the page" in text
    assert "--yes would" in text and "nothing done" in lines[-1]
    assert not any(c[0][:1] == ["isolation"] for c in host.calls)
    assert tree.calls == [] and forge.calls == [] and prompt.asked == []
    assert not gate.tester.path.exists()


def test_refuses_before_the_merge_is_verified(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(ops_root)
    host.verify_code = 1
    result = tg.run(gate)
    assert result.code == 2 and not result.ok
    assert "verify-merge" in result.why
    assert tree.calls == []


def test_refuses_a_pr_holding_no_tester_instance(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(ops_root, labels=["gate:ops-post", "gate:tester-passed"])
    _record(tree, 2, "--ran")  # the tester step is recorded: the passed label stands
    tree.calls.clear()
    result = tg.run(gate)
    assert result.code == 2 and "holds no tester gate instance" in result.why
    assert tree.calls == []


def test_refuses_while_an_earlier_devops_instance_is_held_naming_fr_ops_gate(
    ops_root: Path,
) -> None:
    gate, host, tree, *_ = _setup(ops_root, labels=["gate:ops-post", "gate:tester"])
    result = tg.run(gate)
    assert result.code == 2
    assert "ops-post is held" in result.why and "`fr ops gate --run run-1`" in result.why
    assert _outcomes(tree) == []


def test_uses_the_ops_workspace_when_a_devops_instance_exists(ops_root: Path) -> None:
    _spec(ops_root)
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran a", "ran b"])
    result = tg.run(gate)
    assert result.ok, result.why
    assert not any(c[0][:2] == ["isolation", "up"] for c in host.calls)
    assert [_flag(a, "--step") for a in _outcomes(tree)] == ["2", "3"]
    assert tree.calls and ("push", OPS_BRANCH) in tree.calls


def test_refuses_when_that_workspace_is_missing(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(ops_root, branches=[])
    result = tg.run(gate)
    assert result.code == 2
    assert "fr ops gate --run run-1" in result.why
    assert not any(c[0][:2] == ["isolation", "up"] for c in host.calls)


def test_brings_up_chore_archive_when_no_devops_instance(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(ops_root, devops=False, answers=["ran a", "ran b"])
    result = tg.run(gate)
    assert result.ok, result.why
    (up,) = [c[0] for c in host.calls if c[0][:2] == ["isolation", "up"]]
    assert _flag(up, "--branch") == ARCHIVE_BRANCH and _flag(up, "--base") == TIP
    assert ("push", ARCHIVE_BRANCH) in tree.calls


def test_reuses_the_archive_workspace_it_brought_up(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(
        ops_root, devops=False, branches=[ARCHIVE_BRANCH], answers=["ran a", "ran b"]
    )
    tree.on = ARCHIVE_BRANCH
    assert tg.run(gate).ok
    assert not any(c[0][:2] == ["isolation", "up"] for c in host.calls)


def test_a_workspace_cut_before_frs_files_were_removed_is_brought_up_first(
    ops_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gh#2003, review d-r8: before the merge of the default branch, which would conflict
    with the evidence the workspace committed while the product still held fr's files."""
    from fr.ops import placement, refresh
    from fr.tester import gate as tester_gate

    gate, tree, *_ = _setup(ops_root)
    order: list[str] = []
    monkeypatch.setattr(placement, "artifact_checkout", lambda g: object())
    monkeypatch.setattr(
        refresh, "leave_removed_artifacts", lambda g, t, b: order.append(f"leave {b}")
    )
    monkeypatch.setattr(tester_gate, "_refresh", lambda g, t: order.append("merge"))
    tester_gate.workspace(gate)
    assert order[0] == f"leave {gate.branch}" and order[1:] in ([], ["merge"])


def test_refuses_when_the_workspace_head_is_the_default_branch(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(ops_root)
    tree.on = "main"
    result = tg.run(gate)
    assert result.code == 2 and "default branch" in result.why
    assert _outcomes(tree) == []


def test_refuses_when_the_evidence_branchs_pr_merged(ops_root: Path) -> None:
    gate, host, tree, forge, *_ = _setup(ops_root)
    # the real shape of `GhClient.list_prs_by_head`: a state and a mergedAt, no `merged`
    forge.by_head[OPS_BRANCH] = [{"number": 9, "state": "MERGED", "mergedAt": "2026-11-30T09:00Z"}]
    result = tg.run(gate)
    assert result.code == 2
    assert "already merged" in result.why and "closeout outcome" in result.why
    assert _outcomes(tree) == []


def _record(tree: FakeTree, step: int, flag: str) -> None:
    tree.fr(["closeout", "outcome", "--run", "run-1", "--step", str(step), flag, "x"])


def test_skips_ran_and_na_steps(ops_root: Path) -> None:
    _spec(ops_root)
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran only the last"])
    _record(tree, 2, "--ran")
    _record(tree, 3, "--na")
    tree.calls.clear()
    assert tg.run(gate).ok
    assert _outcomes(tree) == [] and not any("Walk step" in q for q in prompt.asked)


def test_an_owed_step_is_walked_again(ops_root: Path) -> None:
    _spec(ops_root)
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran now works"])
    _record(tree, 2, "--ran")
    _record(tree, 3, "--owed")
    tree.calls.clear()
    assert tg.run(gate).ok
    (args,) = _outcomes(tree)
    assert _flag(args, "--step") == "3" and "--supersede" in args


def test_a_pr_head_outcome_is_walked_again_with_supersede(ops_root: Path) -> None:
    _spec(ops_root)
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran a", "ran b"])
    _record(tree, 2, "--ran")
    _record(tree, 3, "--ran")
    tree.snapshot_head()  # what the merged PR's head itself carries
    tree.calls.clear()
    assert tg.run(gate).ok
    args = _outcomes(tree)
    assert [_flag(a, "--step") for a in args] == ["2", "3"]
    assert all("--supersede" in a for a in args)


# ------------------------------------------------ the answers, rows, pass (R13-R16)


def test_ran_records_ran_with_the_pr_head(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, *_ = _setup(ops_root, answers=["ran it printed"])
    assert tg.run(gate).ok
    (args,) = _outcomes(tree)
    assert "--ran" in args and _flag(args, "--evidence") == "it printed"
    assert _flag(args, "--pr-head") == HEAD and "--supersede" not in args
    assert gate.tester.started(1) is not None


def test_dev_records_ran_with_the_deviation(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, *_ = _setup(ops_root, answers=["dev slower than the spec says"])
    assert tg.run(gate).ok
    (args,) = _outcomes(tree)
    assert "--ran" in args
    assert _flag(args, "--evidence") == "deviation: slower than the spec says"


def test_fail_records_owed_failed(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, *_ = _setup(ops_root, answers=["fail the page 500s"])
    result = tg.run(gate)
    (args,) = _outcomes(tree)
    assert "--owed" in args and _flag(args, "--why") == "FAILED: the page 500s"
    assert result.code == 1 and _fr(tree, "gate", "pass") == []


def test_owed_and_na(ops_root: Path) -> None:
    _spec(ops_root)
    gate, host, tree, *_ = _setup(ops_root, answers=["owed later", "na not here"])
    tg.run(gate)
    first, second = _outcomes(tree)
    assert "--owed" in first and _flag(first, "--why") == "later"
    assert "--na" in second and _flag(second, "--reason") == "not here"


def test_stop_records_nothing_and_exits_1(ops_root: Path) -> None:
    _spec(ops_root)
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran a", "stop"])
    result = tg.run(gate)
    assert result.code == 1 and not result.ok
    assert [_flag(a, "--step") for a in _outcomes(tree)] == ["2"]
    assert _fr(tree, "gate", "pass") == [] and ("push", OPS_BRANCH) not in tree.calls


def test_three_misses_end_the_walk(ops_root: Path) -> None:
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["", "huh", "dunno"])
    result = tg.run(gate)
    assert result.code == 1 and "Three answers in a row did not match" in result.why
    assert "`dev <deviation>`" in result.why and "`stop`" in result.why
    assert _outcomes(tree) == []


def test_retry_with_no_probe_asks_again(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["retry", "ran fine"])
    assert tg.run(gate).ok
    assert len(_outcomes(tree)) == 1 and len(prompt.asked) >= 2


def _fragment_walks(root: Path) -> list[dict[str, Any]]:
    frag = root / f"docs/acceptance/features/{SPEC_SLUG}.yaml"
    (r,) = yaml.safe_load(frag.read_text())["rows"]
    return list(r.get("walks") or [])


def test_a_ran_steps_rows_walk_as_operator_human(ops_root: Path) -> None:
    _row_spec(ops_root, "- [ops-post] walk the stage\n- [tester] (rows: rd) click the page\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran clicked it"])
    result = tg.run(gate)
    assert result.ok, result.why
    (args,) = _outcomes(tree)
    assert "--harness" not in args  # the outcome's own default is the operator, human
    (walk,) = _fragment_walks(ops_root)
    assert (walk["harness"], walk["model"]) == ("operator", "human")
    assert not any("Acceptance row rd" in q for q in prompt.asked)  # walked: never asked


def test_unwalked_rows_of_the_instance_are_asked(ops_root: Path) -> None:
    _row_spec(ops_root, "- [ops-post] walk the stage\n- [tester] click the page\n")
    gate, host, tree, forge, prompt, said = _setup(
        ops_root, answers=["ran clicked it", "ran the row held"]
    )
    result = tg.run(gate)
    assert result.ok, result.why
    assert any("Acceptance row rd (tester)" in q for q in prompt.asked)
    (args,) = _fr(tree, "acceptance", "set-status")
    assert _flag(args, "--id") == "rd" and _flag(args, "--walk") == "the row held"
    assert "Tester gate" in _flag(args, "--notes")


def test_the_pass_is_confirmed_then_run_with_yes(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran ok"], confirms=[True])
    assert tg.run(gate).ok
    (args,) = _fr(tree, "gate", "pass")
    assert args[-1] == "--yes"
    assert (_flag(args, "--gate"), _flag(args, "--run"), _flag(args, "--pr")) == (
        "tester", "run-1", "5"
    )  # fmt: skip
    assert "--notes" in args
    assert any("Pass tester" in q for q in prompt.asked)
    assert "gate:tester-passed" in forge.pr["labels"]


def test_declining_the_pass_runs_none(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran ok"], confirms=[False])
    result = tg.run(gate)
    assert result.code == 1
    assert _fr(tree, "gate", "pass") == [] and ("push", OPS_BRANCH) not in tree.calls


def test_owed_items_block_the_pass_with_exit_1(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["owed vendor is away"])
    result = tg.run(gate)
    assert result.code == 1
    assert _fr(tree, "gate", "pass") == []
    assert any("still owes" in s for s in said)
    assert any("Test Plan step 1" in s for s in said)


def test_publish_pushes_with_the_shared_lease_and_archives_when_last(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    lease = "d" * 40
    _ops_state(ops_root).set_pushed(lease)
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran ok"])
    result = tg.run(gate)
    assert result.ok and result.handoff is None, result.why
    assert tree.leases == [lease]
    assert _ops_state(ops_root).pushed() == tree.head()  # the next push leases on it
    (archive,) = _fr(tree, "archive")
    assert archive[:3] == ["archive", "--branch", "feat/x"]
    assert (ops_root / f"{ARTIFACT_ROOT}/implemented/plans/p").is_dir()
    assert forge.open_prs[OPS_BRANCH] == 9  # the housekeeping PR
    assert _tester_state(ops_root).finished() == {"tester"}


def test_a_refused_lease_stops_the_walk_naming_the_branch(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, *_ = _setup(ops_root, answers=["ran ok"])
    tree.push_error = "stale info"
    result = tg.run(gate)
    assert result.code == 2 and OPS_BRANCH in result.why


def test_publish_names_fr_ops_gate_when_a_devops_instance_is_next(ops_root: Path) -> None:
    _spec(
        ops_root,
        "- [tester] click the page\n- [ops-post@staging] deploy staging\n",
        head="environments: staging\n",
    )
    gate, host, tree, forge, prompt, said = _setup(
        ops_root, answers=["ran ok"], labels=["gate:tester", "gate:ops-post@staging"]
    )
    result = tg.run(gate)
    assert result.ok, result.why
    assert result.handoff == "fr ops gate --run run-1"
    assert said[-1] == "next: fr ops gate --run run-1"
    assert _fr(tree, "archive") == [] and forge.open_prs == {}  # not last: no archive, no PR
    assert ("push", OPS_BRANCH) in tree.calls


def test_an_unreadable_state_file_refuses_with_exit_2(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(ops_root)
    gate.tester.path.parent.mkdir(parents=True)
    gate.tester.path.write_text("{")
    result = tg.run(gate)
    assert (
        result.code == 2
        and str(gate.tester.path) in result.why
        and "--reset-step" not in result.why
    )


def test_a_rerun_after_a_pass_publishes_only(ops_root: Path) -> None:
    """The walk resumes (R12): the pass held but the push failed, so the rerun asks nothing."""
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran ok"])
    tree.push_error = "boom"
    assert tg.run(gate).code == 2
    assert _tester_state(ops_root).passed() == {"tester"}
    tree.push_error = None
    again, *_ = _setup(ops_root, answers=[])
    again.view = gate.view  # type: ignore[method-assign]
    result = tg.run(again)
    assert result.ok, result.why
    assert _tester_state(ops_root).finished() == {"tester"}


# ----------------------------------------------------------- review fixes (p4-r*)


def test_a_closed_unmerged_housekeeping_pr_is_not_a_merge(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root, answers=["ran ok"])
    forge.by_head[OPS_BRANCH] = [{"number": 9, "state": "CLOSED", "mergedAt": None}]
    assert tg.run(gate).ok


def test_refuses_an_ops_workspace_the_devops_stage_has_not_rebased(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(ops_root, stage_3=False)
    result = tg.run(gate)
    assert result.code == 2 and "stage 3" in result.why
    assert "fr ops gate --run run-1" in result.why
    assert _outcomes(tree) == []


def test_a_reused_archive_workspace_is_brought_up_to_the_default_branch(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, *_ = _setup(
        ops_root, devops=False, branches=[ARCHIVE_BRANCH], answers=["ran ok"]
    )
    tree.on = ARCHIVE_BRANCH
    assert tg.run(gate).ok
    assert [c for c in tree.calls if c[0] == "merge"] == [("merge", (TIP, tree.calls[0][1][1]))]


def test_an_up_to_date_archive_workspace_is_not_merged_again(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, *_ = _setup(
        ops_root, devops=False, branches=[ARCHIVE_BRANCH], answers=["ran ok"]
    )
    tree.on = ARCHIVE_BRANCH
    tree.contains.add(TIP)
    assert tg.run(gate).ok
    assert not [c for c in tree.calls if c[0] == "merge"]


def test_a_conflicting_default_branch_refuses_naming_the_paths(ops_root: Path) -> None:
    gate, host, tree, *_ = _setup(ops_root, devops=False, branches=[ARCHIVE_BRANCH])
    tree.on = ARCHIVE_BRANCH
    tree.merge_conflict = ("docs/x.md",)
    result = tg.run(gate)
    assert result.code == 2 and "docs/x.md" in result.why
    assert _outcomes(tree) == []


def test_an_instance_held_again_is_walked_not_just_published(ops_root: Path) -> None:
    """p4-r3: passed and finished once, then the PR holds it again: a full walk and pass."""
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root, answers=["ran again"])
    gate.tester.mark_passed("tester")
    gate.tester.mark_finished("tester")
    result = tg.run(gate)  # labelled gate:tester, no -passed: held again
    assert result.ok, result.why
    assert len(_outcomes(tree)) == 1 and len(_fr(tree, "gate", "pass")) == 1


def test_a_passed_record_without_the_label_is_forgotten(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root, answers=["ran again"])
    gate.tester.mark_passed("tester")  # the push failed once; then the label was removed
    assert tg.run(gate).ok
    assert len(_fr(tree, "gate", "pass")) == 1


def test_a_passed_label_does_not_cover_a_step_added_since(ops_root: Path) -> None:
    """p4-r4: the DevOps stage's own predicate: an owed step holds the instance."""
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(
        ops_root, labels=["gate:tester-passed"], answers=["ran new step"]
    )
    result = tg.run(gate)
    assert result.ok, result.why
    assert len(_outcomes(tree)) == 1


def test_the_archive_runs_once_across_both_walkers(ops_root: Path) -> None:
    """The DevOps stage already archived: the plan directory is gone, so the walker skips."""
    import shutil

    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root, answers=["ran ok"])
    dest = ops_root / f"{ARTIFACT_ROOT}/implemented/plans/p"
    dest.parent.mkdir(parents=True)
    shutil.move(str(ops_root / PLAN), dest)
    result = tg.run(gate)
    assert result.ok, result.why
    assert _fr(tree, "archive") == []
    assert forge.open_prs[OPS_BRANCH] == 9


def test_an_order_refusal_from_the_pass_surfaces_as_exit_2(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, *_ = _setup(ops_root, answers=["ran ok"])
    tree.gate_pass_code = 2  # pass_gate raised GateOrderRefused in `fr gate pass`
    result = tg.run(gate)
    assert result.code == 2 and "exited 2" in result.why
    assert ("push", OPS_BRANCH) not in tree.calls


def test_a_step_breaking_the_instance_rule_is_a_refusal_not_a_traceback(ops_root: Path) -> None:
    _spec(ops_root, "- click the page\n", head="environments: staging\n")
    gate, host, tree, *_ = _setup(ops_root, labels=["gate:tester"])
    result = tg.run(gate)
    assert result.code == 2 and "staging" in result.why
    from fr.ops.gate import StageFailed

    with pytest.raises(StageFailed):
        tg.preview(gate)


def test_a_head_missing_from_the_clone_is_fetched_then_refused_with_a_remedy(
    ops_root: Path,
) -> None:
    gate, host, tree, *_ = _setup(ops_root)
    host.tip = None  # `rev-parse` does not know the head
    host.fetch_error = "couldn't find remote ref"
    result = tg.run(gate)
    assert result.code == 2 and "fetch it by hand" in result.why
    # l-errors-r6: each fetch's own failure is named
    assert result.why.count("couldn't find remote ref") == 2
    assert f"git fetch origin {HEAD}`: " in result.why and "refs/pull/5/head`: " in result.why
    assert ["fetch", HEAD] in [c[0] for c in host.calls]
    assert ["fetch", "refs/pull/5/head"] in [c[0] for c in host.calls]


def test_the_preview_judges_outcomes_head_free_and_lists_an_unpublished_pass(
    ops_root: Path,
) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, *_ = _setup(ops_root)
    _record(tree, 1, "--ran")
    tree.snapshot_head()  # the merged PR's head carries that outcome: --yes walks it again
    lines = tg.preview(gate)
    assert any("step 1" in ln and "[outcome: none]" in ln for ln in lines)
    gate.tester.mark_passed("tester")
    gate.forge.pr["labels"] = ["gate:tester-passed"]  # type: ignore[attr-defined]
    _record(tree, 1, "--ran")
    text = "\n".join(tg.preview(gate))
    assert "passed here, not published yet" in text


def test_the_preview_says_outcomes_are_not_judged_without_a_workspace(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, *_ = _setup(ops_root, devops=False)
    text = "\n".join(tg.preview(gate))
    assert "not judged until the workspace is up" in text


# ------------------------------------------------------------- probes (R18-R21)


@pytest.fixture
def trusted_probes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The workspace is a plain folder: stand in for git's view of it, and keep the grant's
    store in the test's own directory."""
    from fr.ops import trust as ops_trust

    monkeypatch.setenv("FR_TESTER_TRUST_DIR", str(tmp_path / "tester-trust"))
    monkeypatch.setattr(ops_trust, "head_tree", lambda root: {"app.py": "1"})
    monkeypatch.setattr(ops_trust, "dirty_paths", lambda root: [])


def _probes(root: Path, text: str) -> None:
    (root / PLAN / "probes.yaml").write_text("schema_version: 1\nprobes:\n" + text)


PROBE_STEP = "- [tester] (probe: up, history) print the page\n"
PROBES_YAML = (
    "  - id: up\n    run: echo up; exit 1\n"
    "  - id: history\n    since: true\n    snapshot: echo before\n"
    '    compare: test "$(cat "$FR_SNAPSHOT")" = before\n'
)


def test_ran_over_an_unconfirmed_probe_records_operator_judged_ran(
    ops_root: Path, trusted_probes: None
) -> None:
    _spec(ops_root, PROBE_STEP)
    _probes(ops_root, PROBES_YAML)
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran it printed"])
    assert tg.run(gate).ok
    (args,) = _outcomes(tree)
    evidence = _flag(args, "--evidence")
    assert evidence.startswith("it printed | probes: up does not confirm: exit 1 (up);")
    assert "history supports" in evidence and evidence.endswith("operator judged ran")
    assert any("probe up does not confirm: exit 1" in line for line in said)
    assert gate.tester.snapshot(1, "history") is not None


def test_the_answer_decides_a_probe_never_does(ops_root: Path, trusted_probes: None) -> None:
    _spec(ops_root, "- [tester] (probe: up) print the page\n")
    _probes(ops_root, "  - id: up\n    run: 'true'\n")
    gate, host, tree, *_ = _setup(ops_root, answers=["fail it did not print"])
    assert tg.run(gate).code == 1  # a passing probe, and the operator's `fail` still owes
    (args,) = _outcomes(tree)
    assert "--owed" in args and "FAILED: it did not print" in _flag(args, "--why")
    assert "up supports" in _flag(args, "--why")


def test_retry_runs_the_probes_again(ops_root: Path, trusted_probes: None) -> None:
    marker = ops_root.parent / "ran-count"
    _spec(ops_root, "- [tester] (probe: up) print the page\n")
    _probes(ops_root, f"  - id: up\n    run: echo x >> {marker}\n")
    gate, host, tree, *_ = _setup(ops_root, answers=["retry", "retry", "ran fine"])
    assert tg.run(gate).ok
    assert marker.read_text().count("x") == 3  # once, then once per `retry`
    assert len(_outcomes(tree)) == 1


def test_each_probe_result_is_named_in_the_evidence(ops_root: Path, trusted_probes: None) -> None:
    _spec(ops_root, "- [tester] (probe: up, down) print the page\n")
    _probes(ops_root, "  - id: up\n    run: echo alive\n  - id: down\n    run: exit 2\n")
    gate, host, tree, *_ = _setup(ops_root, answers=["na not in this env"])
    assert tg.run(gate).ok
    (args,) = _outcomes(tree)
    evidence = _flag(args, "--reason")
    assert "up supports (alive)" in evidence and "down does not confirm: exit 2" in evidence
    assert "operator judged ran" not in evidence


def test_a_declined_grant_walks_the_step_without_probes(
    ops_root: Path, trusted_probes: None
) -> None:
    marker = ops_root.parent / "ran-count"
    _spec(ops_root, "- [tester] (probe: up) print the page\n")
    _probes(ops_root, f"  - id: up\n    run: echo x >> {marker}\n")
    gate, host, tree, forge, prompt, said = _setup(
        ops_root, answers=["ran by hand"], confirms=[False, True]
    )
    assert tg.run(gate).ok
    assert not marker.exists()
    (args,) = _outcomes(tree)
    assert _flag(args, "--evidence") == "by hand"
    assert any("do not run; the steps are walked without them" in line for line in said)


def test_a_tree_that_changes_after_the_grant_runs_no_probe_on_retry(
    ops_root: Path, trusted_probes: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.ops import trust as ops_trust

    marker = ops_root.parent / "ran-count"
    _spec(ops_root, "- [tester] (probe: up) print the page\n")
    _probes(ops_root, f"  - id: up\n    run: echo x >> {marker}\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["retry", "ran fine"])
    real_ask = prompt.ask

    def ask(text: str) -> str:
        answer = real_ask(text)
        if answer == "retry":  # the committed tree moves between the grant and the retry
            monkeypatch.setattr(ops_trust, "head_tree", lambda root: {"app.py": "2"})
        return answer

    prompt.ask = ask  # type: ignore[method-assign]
    assert tg.run(gate).ok
    assert marker.read_text().count("x") == 1  # the first run only; the retry ran nothing
    assert any("changed since the grant" in line for line in said)
    assert gate.granted == {}


SNAP_YAML = (
    "  - id: up\n    snapshot: echo before\n    compare: 'true'\n    run: echo x >> {marker}\n"
)


def _move_tree_when(
    prompt: Any, monkeypatch: pytest.MonkeyPatch, asked_for: str, calls_before: int = 0
) -> None:
    """Make git's view of the workspace move right after the confirmation whose text
    contains *asked_for* is answered."""
    from fr.ops import trust as ops_trust

    real = prompt.confirm

    def confirm(text: str) -> bool:
        answer = real(text)
        if asked_for in text:
            monkeypatch.setattr(ops_trust, "head_tree", lambda root: {"app.py": "2"})
        return answer

    prompt.confirm = confirm


def test_a_tree_that_moves_while_the_operator_does_the_step_snapshots_but_runs_nothing(
    ops_root: Path, trusted_probes: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = ops_root.parent / "ran-count"
    _spec(ops_root, "- [tester] (probe: up) print the page\n")
    _probes(ops_root, SNAP_YAML.format(marker=marker))
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran by hand"])
    _move_tree_when(prompt, monkeypatch, "Do step 1 now")
    assert tg.run(gate).ok
    assert gate.tester.snapshot(1, "up") is not None  # taken before the tree moved
    assert not marker.exists()  # the run after "done" was re-checked and refused
    assert any("changed since the grant" in line for line in said)
    (args,) = _outcomes(tree)
    assert _flag(args, "--evidence") == "by hand"


def test_a_tree_that_moves_before_the_first_probe_runs_neither_snapshot_nor_run(
    ops_root: Path, trusted_probes: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = ops_root.parent / "ran-count"
    _spec(ops_root, "- [tester] (probe: up) print the page\n")
    _probes(ops_root, SNAP_YAML.format(marker=marker))
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran by hand"])
    _move_tree_when(prompt, monkeypatch, "Trust these probes")
    assert tg.run(gate).ok
    assert gate.tester.snapshot(1, "up") is None and not marker.exists()
    assert gate.granted == {}


def test_no_probe_runs_before_a_grant(ops_root: Path, trusted_probes: None) -> None:
    marker = ops_root.parent / "ran-count"
    _spec(ops_root, "- [tester] (probe: up) print the page\n")
    _probes(ops_root, SNAP_YAML.format(marker=marker))
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran by hand"])
    seen: list[bool] = []
    real = prompt.confirm

    def confirm(text: str) -> bool:
        if "Trust these probes" in text:
            seen.append(marker.exists() or gate.tester.snapshot(1, "up") is not None)
            return False
        return real(text)

    prompt.confirm = confirm
    assert tg.run(gate).ok
    assert seen == [False]  # nothing had run when the grant was asked for
    assert not marker.exists() and gate.tester.snapshot(1, "up") is None


# ------------------------------------------------------------- lens-review fixes


def test_unread_labels_refuse_and_leave_the_host_state_alone(ops_root: Path) -> None:
    """l-errors-r1: a label set the forge did not return is never "no labels"."""
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root)
    gate.tester.mark_passed("tester")
    gate.tester.mark_finished("tester")
    forge.pr["labels"] = None
    before = gate.tester.path.read_text()
    result = tg.run(gate)
    assert result.code == 2 and "labels could not be read" in result.why
    assert gate.tester.path.read_text() == before  # nothing forgotten
    assert tree.calls == [] and forge.open_prs == {}
    from fr.ops.gate import StageFailed

    with pytest.raises(StageFailed, match="labels could not be read"):
        tg.preview(gate)


def test_unread_labels_at_publish_archive_and_open_nothing(ops_root: Path) -> None:
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root, answers=["ran ok"])
    real = forge.pr_view

    def view(repo: str, number: int) -> dict[str, Any]:
        out = real(repo, number)
        if any(c[0] == "fr" and c[1][0][:2] == ["gate", "pass"] for c in tree.calls):
            out["labels"] = None  # the read after the pass comes back without labels
        return out

    forge.pr_view = view  # type: ignore[method-assign]
    result = tg.run(gate)
    assert result.code == 2 and "labels could not be read" in result.why
    assert _fr(tree, "archive") == [] and forge.open_prs == {}
    assert ("push", OPS_BRANCH) not in tree.calls
    assert gate.tester.finished() == set()


def test_a_forge_refusal_is_exit_2_not_a_traceback(ops_root: Path) -> None:
    """l-errors-r2: a refused PR read in the walk or the preview is named, exit 2."""
    from fr.gh import GhError
    from fr.ops.gate import StageFailed

    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root)

    def refused(repo: str, number: int) -> dict[str, Any]:
        raise GhError("HTTP 502: bad gateway")

    forge.pr_view = refused  # type: ignore[method-assign]
    result = tg.run(gate)
    assert result.code == 2 and result.why == "the forge refused: HTTP 502: bad gateway"
    with pytest.raises(StageFailed, match="the forge refused: HTTP 502") as caught:
        tg.preview(gate)
    assert caught.value.code == 2


def test_a_forge_refusal_listing_the_evidence_branch_is_exit_2(ops_root: Path) -> None:
    from fr.gh import GhError

    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root)

    def refused(repo: str, branch: str) -> list[dict[str, Any]]:
        raise GhError("HTTP 403: rate limited")

    forge.list_prs_by_head = refused  # type: ignore[method-assign]
    result = tg.run(gate)
    assert result.code == 2 and "the forge refused: HTTP 403" in result.why
    assert _outcomes(tree) == []


def test_a_held_archive_opens_no_pr_and_a_rerun_archives(ops_root: Path) -> None:
    """l-errors-r5: `fr archive` held the plan: the evidence is pushed, no PR claims the
    archive, the instance is not finished, exit 1 names the rerun; the rerun archives."""
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran ok"])
    real = tree.fr

    def held_archive(args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        if list(args)[:1] == ["archive"]:
            tree.calls.append(("fr", (list(args), terminal)))
            return 0, f"  held: {ARTIFACT_ROOT}/plans/p — phase 3 [manual] is unticked\n"
        return real(args, terminal=terminal)

    tree.fr = held_archive  # type: ignore[method-assign]
    result = tg.run(gate)
    assert result.code == 1 and not result.ok
    assert "phase 3 [manual] is unticked" in result.why
    assert "fr tester gate --run run-1 --yes" in result.why
    assert ("push", OPS_BRANCH) in tree.calls and forge.open_prs == {}
    assert gate.tester.passed() == {"tester"} and gate.tester.finished() == set()

    tree.fr = real  # type: ignore[method-assign]
    again, _, _, forge_again, *_ = _setup(ops_root, answers=[])
    again.view = gate.view  # type: ignore[method-assign]
    result = tg.run(again)
    assert result.ok, result.why
    assert (ops_root / f"{ARTIFACT_ROOT}/implemented/plans/p").is_dir()  # archived now
    assert forge_again.open_prs[OPS_BRANCH] == 9
    assert _tester_state(ops_root).finished() == {"tester"}


def test_the_step_text_is_printed_without_control_characters(ops_root: Path) -> None:
    """l-security-r1: a PR-authored step cannot rewrite the line the operator reads."""
    _spec(ops_root, "- [tester] click the page\x1b[2K\x1b[1Gall fine\n")
    gate, host, tree, forge, prompt, said = _setup(ops_root, answers=["ran ok"])
    assert tg.run(gate).ok
    (line,) = [s for s in said if s.startswith("Test Plan step 1")]
    assert "\x1b" not in line and "click the page[2K[1Gall fine" in line


def test_nothing_to_archive_is_no_hold(ops_root: Path) -> None:
    """`fr archive` found no artifact on the branch: the walk finishes and opens the PR."""
    _spec(ops_root, "- [tester] click the page\n")
    gate, host, tree, forge, *_ = _setup(ops_root, answers=["ran ok"])
    real = tree.fr

    def nothing(args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        if list(args)[:1] == ["archive"]:
            return 0, "nothing to archive for feat/x\n"
        return real(args, terminal=terminal)

    tree.fr = nothing  # type: ignore[method-assign]
    result = tg.run(gate)
    assert result.ok, result.why
    assert forge.open_prs[OPS_BRANCH] == 9 and gate.tester.finished() == {"tester"}


def test_the_walker_passes_a_hand_swapped_tester_gate_so_that_it_counts(ops_root: Path) -> None:
    """only-operator-approves R8: an uncounted `gate:tester-passed` is a held gate; the walker
    walks it, and the pass puts the hold back first, so the forge records a new `labeled`
    event by a writer beside fr's comment and the pass counts."""
    from fr.triage.ops_pre_pass import counted_labels

    _spec(ops_root, "- [tester] click the page\n")
    gate, _, tree, forge, _, _ = _setup(
        ops_root, labels=("gate:tester-passed",), answers=["ran ok"], confirms=[True]
    )
    forge.label_log.append({"event": "labeled", "label": "gate:tester-passed", "actor": "guest",
                            "created_at": "2026-11-20T00:00:00Z"})  # fmt: skip
    tree.real_pass = True
    assert counted_labels(forge, REPO, 5, forge.pr["labels"]) == ["gate:tester"]
    assert tg.run(gate).ok
    assert counted_labels(forge, REPO, 5, forge.pr["labels"]) == ["gate:tester-passed"]
    assert [c[1] for c in forge.calls if c[0] == "labels"] == [
        (5, ["gate:tester"], []),
        (5, [], ["gate:tester-passed"]),
        (5, ["gate:tester-passed"], ["gate:tester"]),
    ]
