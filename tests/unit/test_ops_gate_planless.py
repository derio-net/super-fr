"""The DevOps stage's pre-merge unit for a planless fix (spec 2026-12-batch-workflow-solo §D,
R11): `fr ops gate --run <id> --gate ops-pre` hands a debug run's pinned operations to the
existing pre unit. Its ops come from the run's declaration through `fr ops ... --run`, the
same trust, pin and evidence checks as `fr ops` itself; its pass is bound to the run and the
reviewed obligations; nothing the PR head carries closes an op; and every other unit refuses.

The ops workspace and the forge are the fakes of `test_ops_gate`; every `fr ops` call the
stage makes runs the real CLI in the real checkout of a delivered schema-2 debug run."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest
import typer
from fr.ops.gate import Gate, GateTarget, HostGateState, run

from tests.unit.test_ops_gate import (
    HEAD,
    PRIMARY,
    REPO,
    FakeForge,
    FakeHost,
    FakePrompt,
    FakeTree,
    auto_remote,
)
from tests.unit.test_ops_run_source import _commit, fix  # noqa: F401 — the fixture

BRANCH = "chore/ops-r"


class Tree(FakeTree):
    """The fake ops workspace over the real checkout: `fr ops trust` and the stage's commits
    are real, so the trust fingerprint and the pin see what the stage wrote."""

    def __init__(self, path: Path, cli: Any) -> None:
        super().__init__(path)
        self.cli = cli

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        self.calls.append(("fr", (list(args), terminal)))
        result = self.cli(*args)
        return result.exit_code, result.output

    def commit_paths(self, paths: list[str], message: str) -> str | None:
        self.calls.append(("commit", message))
        _commit(self.path)
        return "c" * 40


class Host(FakeHost):
    """`fr isolation exec ... -- fr <argv>` runs the real `fr <argv>` in the checkout."""

    reviewed = True

    def review_covers(self, reviewed: str, tree: str, head: str) -> bool:
        assert head == HEAD and len(reviewed) == 40 and len(tree) == 64
        return self.reviewed

    def workspace(self, branch: str) -> FakeTree | None:  # type: ignore[override]
        assert branch == BRANCH, branch
        return self.tree if self.up else None

    def fr(self, args: Sequence[str], *, terminal: bool = False) -> tuple[int, str]:
        args = list(args)
        self.calls.append((args, terminal))
        if args[:2] == ["isolation", "up"]:
            self.up = True
            return 0, ""
        assert args[:2] == ["isolation", "exec"], args
        inner = args[args.index("--") + 1 :]
        assert inner[0] == "fr" and "--plan" not in inner, inner
        result = self.tree.cli(*inner[1:])  # type: ignore[attr-defined]
        return result.exit_code, result.output


def _state(root: Path) -> Any:
    from fr.run.model import load_run_state

    return load_run_state(root, "r")


def _published(root: Path, forge: FakeForge) -> str:
    """Delivery's obligations marker on the PR, as `sync_exit_labels` posts it."""
    from fr.verification.exit import run_exit
    from fr.verification.lifecycle import owed_marker, run_owed

    state = _state(root)
    owed = run_owed(root, state, run_exit(root, state).gates)
    assert owed is not None and owed.pre
    forge.comments.append(
        {"association": "OWNER", "author": "operator", "id": 1, "body": owed_marker(owed)}
    )
    return owed.digest


def _gate(root: Path, cli: Any, forge: FakeForge) -> tuple[Gate, Host, Tree, list[str]]:
    tree = Tree(root, cli)
    host = Host(tree, up=False)
    host.up = (root.parent / "up").exists()
    target = GateTarget(run=_state(root), repo=REPO, pr=5, plan_rel=None, profile="ops",
                        primary=PRIMARY, debug_journal="bug")  # fmt: skip
    said: list[str] = []
    state = HostGateState(root.parent / "gate-state" / "r.json")
    return (
        Gate(target, host, forge, FakePrompt(), said.append, state, auto_remote()),
        host,
        tree,
        said,
    )


@pytest.fixture()
def stage(fix, monkeypatch):  # noqa: F811 — pytest's fixture by name
    root, cli = fix
    monkeypatch.setattr("typer.confirm", lambda *a, **k: True)
    forge = FakeForge(queue_lands=False)
    digest = _published(root, forge)
    return root, cli, forge, digest


def _first_run(root: Path, cli: Any, forge: FakeForge) -> tuple[Any, Host, list[str]]:
    gate, host, tree, said = _gate(root, cli, forge)
    result = run(gate, "ops-pre")
    (root.parent / "up").touch()  # a later command finds the workspace stage 1 brought up
    return result, host, said


def test_the_pre_unit_runs_a_planless_runs_pinned_ops_and_binds_its_pass(stage) -> None:
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import TrustReader

    root, cli, forge, digest = stage
    result, host, said = _first_run(root, cli, forge)
    # stage 1 trusted and probed the run's own declaration, and stops on the open proof op,
    # naming the `--run` command that records it
    assert result.failed == 1 and "enable" in result.why, result.why
    assert "ops prove enable --run r" in result.why, result.why
    # a planless run refuses `fr ops gate` without its unit, so each rerun it prints has it
    assert "`fr ops gate --run r --yes --gate ops-pre` again" in result.why, result.why
    assert "`fr ops gate --run r --yes --gate ops-pre`" in _gate(root, cli, forge)[0].redo_stage_1()
    sources = [a[a.index("--") + 2 :] for a, _ in host.calls if a[:2] == ["isolation", "exec"]]
    assert sources and all("--run" in s for s in sources), sources
    assert not any(c[0] == "labels" for c in forge.calls)

    proved = cli("ops", "prove", "enable", "--run", "r", "--note", "the flag is on")
    assert proved.exit_code == 0, proved.output
    gate, _, _, said = _gate(root, cli, forge)
    done = run(gate, "ops-pre")
    assert done.ok and done.ran == (1, 2), (done, said)
    # the pass names the run and the reviewed obligations, and the label came after it
    life = read_lifecycle_markers(forge.comments, marker_writer(TrustReader(forge, REPO)))
    assert [(r.run, r.digest, r.head) for r in life.releases] == [("r", digest, HEAD)]
    assert ("labels", (5, ["gate:ops-pre-passed"], [])) in forge.calls
    # the stage's audit and the op record went to the run's debug journal: no plan exists
    from fr.artifacts.layout import repo_rel

    journal = (root / repo_rel("journal-debug", "bug")).read_text()
    assert "op enable: proof" in journal and "DevOps stage 1 done" in journal
    assert not (root / repo_rel("journal-plans", "r")).exists()
    assert any("fr ops apply <op> --run r --yes" in line for line in said), said


def test_a_head_no_review_covers_brings_nothing_up_and_names_the_reopening(
    stage, monkeypatch
) -> None:
    """gh#2174: a conflict resolved after deliver is not reviewed; the pass would release it."""
    root, cli, forge, _ = stage
    gate, host, *_ = _gate(root, cli, forge)
    host.reviewed = False
    monkeypatch.setattr(  # quiet: stage 1 pins the artifact branch first
        "fr.ops.placement.ensure_pin", lambda g, fresh: g.state.set_artifact_pin("a" * 40)
    )
    result = run(gate, "ops-pre")
    assert gate.state.artifact_pin() is None  # the renewal's evidence lands before the next pin
    assert not result.ok and result.failed == 1 and result.code == 2, result
    assert "fr run reshape r --reopen-debug" in result.why, result.why
    assert not host.up and not any(c[0] in ("labels", "comment") for c in forge.calls)


def test_the_reviewed_head_is_the_tree_or_a_clean_merge_of_main(tmp_path, monkeypatch) -> None:
    from fr.artifacts.layout import repo_rel
    from fr.commands.ops_gate_cmd import HostCheckout
    from fr.ops.gate import StageFailed
    from fr.run.code_tree import code_tree

    from tests.unit.settings_repo import git, make_repo

    root = make_repo(tmp_path)

    def commit(name: str, text: str) -> str:
        (root / name).write_text(text)
        git(root, "add", "-A")
        git(root, "commit", "-qm", name)
        return git(root, "rev-parse", "HEAD").strip()

    git(root, "checkout", "-q", "-b", "fix/x")
    reviewed = commit("a", "fix")
    tree = code_tree(root, reviewed)
    git(root, "checkout", "-q", "main")
    commit("b", "main")
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "fix/x")
    git(root, "merge", "-q", "--no-edit", "main")
    host = HostCheckout(root)
    merged = git(root, "rev-parse", "HEAD").strip()
    assert host.review_covers(reviewed, tree, reviewed)
    assert host.review_covers(reviewed, tree, merged)
    assert not host.review_covers(reviewed, tree, commit("a", "unreviewed"))
    git(root, "reset", "-q", "--hard", reviewed)
    record = repo_rel("run", "r")  # under `repo` fr's records follow the review
    (root / record).parent.mkdir(parents=True)
    assert host.review_covers(reviewed, tree, commit(record, "record"))
    git(root, "merge", "-q", "--no-edit", "main")  # and a clean merge may follow those (d-r12)
    assert host.review_covers(reviewed, tree, git(root, "rev-parse", "HEAD").strip())
    # d-r7: main changed `a`, and the merge kept the branch's side: the same code, another diff
    git(root, "checkout", "-q", "main")
    commit("a", "main's own")
    git(root, "push", "-q", "origin", "main")
    git(root, "checkout", "-q", "-b", "fix/ours", reviewed)
    git(root, "merge", "-q", "--no-edit", "-s", "ours", "main")
    ours = git(root, "rev-parse", "HEAD").strip()
    assert code_tree(root, ours) == tree and not host.review_covers(reviewed, tree, ours)
    with pytest.raises(StageFailed, match="cannot tell"):
        host.review_covers(reviewed, tree, "0" * 40)


def test_a_proof_the_pr_head_carries_closes_nothing(stage) -> None:
    root, cli, forge, _ = stage
    _first_run(root, cli, forge)
    proved = cli("ops", "prove", "enable", "--run", "r", "--note", "planted with the PR")
    assert proved.exit_code == 0, proved.output
    gate, _, tree, _ = _gate(root, cli, forge)
    tree.snapshot_head()  # the PR head carries that record: PR-controlled evidence
    result = run(gate, "ops-pre")
    assert result.failed == 1 and "does not count here" in result.why, result.why
    assert not any(c[0] == "labels" for c in forge.calls)


def test_a_declaration_changed_at_the_same_head_passes_nothing(stage) -> None:
    from fr.artifacts.layout import layout_for
    from fr.run.followup import declaration_path

    root, cli, forge, _ = stage
    _first_run(root, cli, forge)
    assert cli("ops", "prove", "enable", "--run", "r", "--note", "on").exit_code == 0
    path = declaration_path(layout_for(root), "r")
    path.write_text(path.read_text().replace("Enable the flag", "Enable another flag"))
    _commit(root)
    gate, *_ = _gate(root, cli, forge)
    result = run(gate, "ops-pre")
    assert not result.ok and result.failed == 1, result
    # lens-batch-weak-assertions: refused for the changed pin, not for some other failure: the
    # stage's trust step fails, and that step's own refusal names the changed declaration
    assert "the op set is not trusted (`fr ops trust --run r` exited 2)" in result.why, result
    trust = cli("ops", "trust", "--run", "r")
    assert trust.exit_code == 2 and "missing or changed followup" in trust.output, trust.output
    assert not any(c[0] in ("labels", "comment") for c in forge.calls)


def test_obligations_published_for_another_declaration_pass_nothing(stage) -> None:
    from dataclasses import replace

    from fr.verification.lifecycle import owed_marker, parse_owed

    root, cli, forge, digest = stage
    _first_run(root, cli, forge)
    assert cli("ops", "prove", "enable", "--run", "r", "--note", "on").exit_code == 0
    published = parse_owed(forge.comments[0]["body"])
    assert published is not None
    forge.comments[0]["body"] = owed_marker(replace(published, digest="0" * 64))
    gate, *_ = _gate(root, cli, forge)
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "not the ones published" in result.why, result.why
    # l-errors-r10: both digests, the reviewed one first
    assert f"(digest {digest})" in result.why and f"(digest {'0' * 64})" in result.why
    # R22: a debug run's route is the review of its declaration, never `fr ops publish`
    assert "`fr run reshape r --reopen-debug --yes`" in result.why, result.why
    assert "fr ops publish" not in result.why
    assert not any(c[0] == "labels" for c in forge.calls)


def test_a_marker_never_published_asks_for_delivery_not_a_second_review(stage) -> None:
    """l-errors-r10: no trusted marker for the run is not a changed declaration."""
    root, cli, forge, _ = stage
    _first_run(root, cli, forge)
    assert cli("ops", "prove", "enable", "--run", "r", "--note", "on").exit_code == 0
    forge.comments.clear()
    gate, *_ = _gate(root, cli, forge)
    result = run(gate, "ops-pre")
    assert result.failed == 2 and "carries no obligations marker for run r" in result.why
    assert "never published one, or the account that posted it is not trusted" in result.why
    assert "owes no second review" in result.why and "deliver the run" in result.why
    assert not any(c[0] == "labels" for c in forge.calls)


@pytest.mark.parametrize("unit", [None, "ops-post", "ops-post@prod"])
def test_every_other_unit_of_a_planless_run_refuses_naming_its_route(stage, unit, capsys) -> None:
    from fr.commands.ops_gate_cmd import _planless_journal

    root, *_ = stage
    with pytest.raises(typer.Exit) as raised:
        _planless_journal(root, _state(root), unit, False, placement="quiet", pr=5)
    assert raised.value.exit_code == 2
    err = capsys.readouterr().err
    assert "--gate ops-pre" in err and "fr ops apply <op> --run r --yes" in err
    assert _planless_journal(root, _state(root), "ops-pre", False, placement="quiet", pr=5) == "bug"


def test_a_planned_run_without_a_plan_is_still_refused(stage, capsys) -> None:
    from fr.commands.ops_gate_cmd import _planless_journal

    root, *_ = stage
    planned = _state(root).model_copy(update={"workflow": "fr-goal@2"})
    with pytest.raises(typer.Exit):
        _planless_journal(root, planned, "ops-pre", False, placement="quiet", pr=5)
    assert "recorded no plan" in capsys.readouterr().err


def test_the_gate_items_of_a_planless_run_are_its_pinned_ops(stage) -> None:
    from fr.acceptance.model import AcceptanceError
    from fr.artifacts.layout import layout_for
    from fr.ops.holds import gate_blockers, pre_merge_op_items
    from fr.run.followup import declaration_path

    root, cli, *_ = stage
    state = _state(root)
    (open_,) = pre_merge_op_items(root, state)
    assert open_.what.startswith("op enable") and not open_.discharged
    assert any(line.startswith("op deploy") for line in gate_blockers(root, state, "ops-post"))
    assert cli("ops", "trust", "--run", "r").exit_code == 0
    _commit(root)
    assert cli("ops", "prove", "enable", "--run", "r", "--note", "on").exit_code == 0
    (closed,) = pre_merge_op_items(root, state)
    assert closed.discharged
    path = declaration_path(layout_for(root), "r")
    path.write_text(path.read_text() + "\n# changed\n")
    with pytest.raises(AcceptanceError, match="pinned operations"):
        pre_merge_op_items(root, state)
