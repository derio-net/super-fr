"""An op's product change under quiet and stealth reaches a code PR (spec
2026-12-03-metadata-off-product-branch R8a).

Under quiet and stealth the DevOps stage never pushes the ops branch for its evidence (spec
2026-12-01-gate-blockers-shared R14): the evidence goes to the placement. When an op did
change product files, though, `chore/ops-<slug>` carries exactly those and is pushed and
opened as a code PR like any other, before the close-out runs. The stage is driven with
`test_ops_gate`'s fakes; the workspace's own reading of what the ops changed runs against
real git repositories in a tmp dir.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.commands.ops_gate_cmd import OpsWorkspace
from fr.ops import gate as gate_mod
from fr.ops import product_pr
from fr.ops.gate import Gate, StageFailed

from tests.unit.test_ops_gate import FakeForge, _gate, _host, _record_stages, auto_remote
from tests.unit.test_ops_gate import ops_root as ops_root  # noqa: F401 — the fixture
from tests.unit.test_ops_gate_quiet_writes import Placed, _quiet
from tests.unit.test_ops_gate_quiet_writes import placed as placed  # noqa: F401 — the fixture

OPS = "chore/ops-p"


@pytest.fixture(autouse=True)
def _host_worktree(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")


def _stage_8_gate(ops_root: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Any, ...]:  # noqa: F811
    _record_stages(ops_root, 1, 2, 3, 4, 5, 6, 7)
    gate, host, tree, forge, prompt, said = _gate(
        ops_root, up=True, forge=FakeForge(state="MERGED")
    )
    _quiet(gate, ops_root)
    tree.fr_archive_moves = False
    monkeypatch.setattr(gate_mod, "held_after_last_devops", lambda g: [])
    return gate, tree, forge, said


def _prs(forge: FakeForge) -> list[dict[str, Any]]:
    """Every PR the forge was asked to open, by either write method."""
    return [c[1] for c in forge.calls if c[0] in ("create_pr", "pr_create")]


# ------------------------------------------------------------------ the stage itself


def test_an_ops_product_change_under_quiet_is_pushed_and_opened_as_a_code_pr(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, said = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml"]
    gate_mod.stage_8(gate)
    assert ("push", OPS) in tree.calls and tree.leases == [None]  # a new branch: no lease
    assert _prs(forge) == [{"head": OPS, "base": "main", "draft": True}]  # always a draft
    assert any("code PR #9" in line and "deploy/values.yaml" in line for line in said)
    # the PR exists before the close-out runs, and the evidence still goes to the placement
    assert placed.closes and placed.commits
    assert 8 in _host(ops_root).stages()


def test_no_product_change_makes_no_branch_and_no_pr(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    gate_mod.stage_8(gate)
    assert ("product_changes", "main") in tree.calls
    assert not [c for c in tree.calls if c[0] == "push"]
    assert _prs(forge) == []
    assert 8 in _host(ops_root).stages()


def test_an_open_code_pr_is_not_opened_again_and_a_pushed_head_not_pushed_again(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, said = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml"]
    tree.remote[OPS] = tree.head_sha
    forge.open_prs[OPS] = 12
    gate_mod.stage_8(gate)
    assert not [c for c in tree.calls if c[0] == "push"]
    assert _prs(forge) == []
    assert any("code PR #12" in line for line in said)


def test_a_newer_ops_head_is_pushed_leased_on_the_remote_it_extends(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml"]
    older = "c" * 40
    tree.remote[OPS] = older
    tree.contains.add(older)
    forge.open_prs[OPS] = 12
    gate_mod.stage_8(gate)
    assert ("push", OPS) in tree.calls and tree.leases == [older]


def test_a_remote_ops_branch_the_head_does_not_hold_refuses_and_closes_nothing_out(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml"]
    tree.remote[OPS] = "d" * 40  # not in the ops branch: someone else's
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_8(gate)
    assert caught.value.code == 2 and OPS in caught.value.why
    assert not [c for c in tree.calls if c[0] == "push"] and _prs(forge) == []
    assert placed.closes == [] and 8 not in _host(ops_root).stages()


def test_a_foreign_remote_ops_branch_at_a_default_branch_commit_is_never_moved(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p9-r2: a branch someone made at a default-branch commit is in the ops branch's
    history too, but it is not fr's to move forward (`own_remote`, as `Gate.publish`)."""
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml"]
    foreign = "e" * 40
    tree.remote[OPS] = foreign
    tree.contains.add(foreign)
    tree.default_contains.add(foreign)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_8(gate)
    assert caught.value.code == 2 and OPS in caught.value.why
    assert not [c for c in tree.calls if c[0] == "push"] and _prs(forge) == []
    assert placed.closes == [] and 8 not in _host(ops_root).stages()


def test_a_head_an_earlier_code_pr_carried_is_not_carried_again(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p9-r4: the code PR was squash-merged, its branch deleted, and the default branch has
    changed the same file since: a rerun of stage 8 pushes nothing and opens no PR."""
    gate, tree, forge, said = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml"]
    gate_mod.stage_8(gate)  # the first run carries it
    assert len(_prs(forge)) == 1 and _host(ops_root).carried() == tree.head_sha
    # the PR merged by squash, the branch is gone, and main changed the file again since:
    # today's own-and-differs reading would name the file once more
    forge.open_prs.clear()
    tree.remote.clear()
    tree.calls.clear()
    forge.calls.clear()
    again = Gate(
        gate.target, gate.host, forge, gate.prompt, said.append, _host(ops_root), auto_remote()
    )
    product_pr.carry(again, tree)
    assert not [c for c in tree.calls if c[0] == "push"] and _prs(forge) == []


def test_ops_commits_after_the_carried_head_are_read_from_it(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    _host(ops_root).set_carried("f" * 40)  # an earlier head, not this one
    gate_mod.stage_8(gate)
    assert tree.since == "f" * 40


def test_an_uncommitted_product_change_holds_the_stage_and_names_the_files(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    tree.product_uncommitted = ["deploy/secret.env"]
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_8(gate)
    assert caught.value.code == 2
    assert "deploy/secret.env" in caught.value.why and OPS in caught.value.why
    assert not [c for c in tree.calls if c[0] == "push"] and _prs(forge) == []
    assert placed.closes == [] and 8 not in _host(ops_root).stages()


def test_an_unreadable_ops_branch_holds_the_stage_and_is_never_read_as_no_change(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)

    def unreadable(default: str, since: str | None = None) -> tuple[list[str], list[str]]:
        raise RuntimeError("fatal: unable to access origin")

    monkeypatch.setattr(tree, "product_changes", unreadable)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_8(gate)
    assert caught.value.code == 2 and "unable to access origin" in caught.value.why
    assert placed.closes == [] and 8 not in _host(ops_root).stages()


def test_an_fr_file_on_the_ops_branch_is_refused_the_code_pr_carries_product_files_only(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml", f"{ARTIFACT_ROOT}/journals/plans/p.md"]
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_8(gate)
    assert caught.value.code == 2 and f"{ARTIFACT_ROOT}/journals/plans/p.md" in caught.value.why
    assert not [c for c in tree.calls if c[0] == "push"] and _prs(forge) == []
    assert placed.closes == []


def test_a_failed_pr_creation_holds_the_close_out(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml"]

    def refused(*_a: object, **_k: object) -> int:
        raise RuntimeError("HTTP 422: validation failed")

    monkeypatch.setattr(forge, "create_pr", refused)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_8(gate)
    assert "422" in caught.value.why and OPS in caught.value.why
    assert caught.value.code == 2  # a refusal, as docs/ops.md lists it (p9-r3)
    assert placed.closes == [] and 8 not in _host(ops_root).stages()


def test_the_code_pr_is_opened_before_a_tester_instance_holds_the_archive(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    monkeypatch.setattr(gate_mod, "held_after_last_devops", lambda g: ["tester"])
    tree.product_committed = ["deploy/values.yaml"]
    gate_mod.stage_8(gate)
    assert _prs(forge) == [{"head": OPS, "base": "main", "draft": True}]
    assert placed.closes == [] and 8 not in _host(ops_root).stages()


def test_the_push_and_the_pr_ask_through_the_remote_write_gate(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    tree.product_committed = ["deploy/values.yaml"]
    asked: list[tuple[str, str]] = []
    monkeypatch.setattr(Gate, "approve_remote", lambda self, w: asked.append((w.kind, w.target)))
    gate_mod.stage_8(gate)
    assert asked == [("push", OPS), ("pr", OPS)]


def test_under_stealth_the_push_is_scanned_and_the_pr_names_nothing_of_fr(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import dataclasses

    from fr.placement.stealth import fr_naming

    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    gate.target = dataclasses.replace(gate.target, placement="stealth")
    tree.product_committed = ["deploy/values.yaml"]
    scanned: list[tuple[Path, str, str]] = []
    monkeypatch.setattr(
        product_pr, "refuse_stealth_content", lambda r, rem, b: scanned.append((r, rem, b))
    )
    made: list[dict[str, Any]] = []

    def create(
        repo: str, *, head: str, base: str, title: str, body: str, draft: bool
    ) -> dict[str, Any]:
        made.append({"title": title, "body": body, "draft": draft})
        return {"number": 9, "url": "u"}

    monkeypatch.setattr(forge, "create_pr", create)
    gate_mod.stage_8(gate)
    assert scanned == [(Path(tree.path), "origin", OPS)]
    assert made and not fr_naming(made[0]["title"]) and not fr_naming(made[0]["body"])
    assert made[0]["draft"] is True


def test_under_the_real_stealth_forge_guard_the_code_pr_is_one_draft(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """p9-r1: the forge the stage holds under stealth is wrapped by the stealth guard, which
    refuses every write but `create_pr` (`fr.placement.forge_guard`, R24)."""
    import dataclasses

    from fr.placement.forge_guard import StealthForgeGuard

    gate, tree, forge, said = _stage_8_gate(ops_root, monkeypatch)
    gate.target = dataclasses.replace(gate.target, placement="stealth")
    gate.forge = StealthForgeGuard(forge)
    tree.product_committed = ["deploy/values.yaml"]
    monkeypatch.setattr(product_pr, "refuse_stealth_content", lambda *a: None)
    gate_mod.stage_8(gate)
    assert [c for c in forge.calls if c[0] in ("create_pr", "pr_create")] == [
        ("create_pr", {"head": OPS, "base": "main", "draft": True})
    ]
    assert any("code PR #9" in line for line in said)
    assert placed.closes  # the close-out ran once the draft existed


def test_a_stealth_scan_refusal_holds_the_stage(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import dataclasses

    from fr.git_policy.push import PushRefusedError

    gate, tree, forge, _ = _stage_8_gate(ops_root, monkeypatch)
    gate.target = dataclasses.replace(gate.target, placement="stealth")
    tree.product_committed = ["deploy/values.yaml"]

    def refuse(*_a: object) -> None:
        raise PushRefusedError("commit message names fr")

    monkeypatch.setattr(product_pr, "refuse_stealth_content", refuse)
    with pytest.raises(StageFailed) as caught:
        gate_mod.stage_8(gate)
    assert caught.value.code == 2 and "names fr" in caught.value.why
    assert not [c for c in tree.calls if c[0] == "push"] and placed.closes == []


def test_under_repo_stage_8_still_opens_only_the_housekeeping_pr(
    ops_root: Path,  # noqa: F811
    placed: Placed,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _record_stages(ops_root, 1, 2, 3, 4, 5, 6, 7)
    gate, _, tree, forge, _, _ = _gate(ops_root, up=True, forge=FakeForge(state="MERGED"))
    placed.co = None  # repo placement: the ops branch PR carries evidence and product changes
    monkeypatch.setattr(gate_mod, "held_after_last_devops", lambda g: [])
    tree.product_committed = ["deploy/values.yaml"]
    gate_mod.stage_8(gate)
    assert ("product_changes", "main") not in tree.calls
    assert [c[0] for c in forge.calls if c[0] in ("create_pr", "pr_create")] == ["pr_create"]


# ------------------------------------------------------- what the ops changed, on real git


def _git(cwd: Path, *argv: str) -> str:
    done = subprocess.run(["git", *argv], cwd=cwd, capture_output=True, text=True, check=True)
    return done.stdout.strip()


def _commit(repo: Path, rel: str, text: str, message: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text)
    _git(repo, "add", "--", rel)
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-qm", message)


@pytest.fixture
def ops_ws(tmp_path: Path) -> tuple[Path, Path]:
    """A bare origin whose `main` has two files, a clone on `chore/ops-p` cut from it, and a
    second clone that moves `main` on: (ops workspace, the other clone)."""
    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    seed = tmp_path / "seed"
    _git(tmp_path, "clone", "-q", str(origin), str(seed))
    _commit(seed, "app/a.txt", "a\n", "seed a")
    _commit(seed, "app/b.txt", "b\n", "seed b")
    _git(seed, "push", "-q", "origin", "HEAD:main")
    ws = tmp_path / "ws"
    _git(tmp_path, "clone", "-q", str(origin), str(ws))
    _git(ws, "checkout", "-q", "-b", OPS)
    return ws, seed


def test_the_workspace_reads_only_what_the_ops_branch_itself_changed(
    ops_ws: tuple[Path, Path],
) -> None:
    ws, seed = ops_ws
    _commit(ws, "app/a.txt", "changed by an op\n", "op: a")
    _commit(seed, "app/b.txt", "moved on main\n", "main: b")  # the default branch moves on
    _git(seed, "push", "-q", "origin", "HEAD:main")
    committed, uncommitted = OpsWorkspace(ws).product_changes("main")
    assert committed == ["app/a.txt"] and uncommitted == []


def test_a_change_the_default_branch_already_holds_is_no_longer_carried(
    ops_ws: tuple[Path, Path],
) -> None:
    ws, seed = ops_ws
    _commit(ws, "app/a.txt", "changed by an op\n", "op: a")
    _commit(seed, "app/a.txt", "changed by an op\n", "squash-merged")  # the code PR landed
    _git(seed, "push", "-q", "origin", "HEAD:main")
    assert OpsWorkspace(ws).product_changes("main") == ([], [])


def test_since_a_carried_head_the_workspace_reads_only_the_later_commits(
    ops_ws: tuple[Path, Path],
) -> None:
    ws, seed = ops_ws
    _commit(ws, "app/a.txt", "changed by an op\n", "op: a")
    carried = _git(ws, "rev-parse", "HEAD")
    _commit(seed, "app/a.txt", "changed by an op\n", "squash-merged")  # the code PR landed
    _commit(seed, "app/a.txt", "changed again on main\n", "main: a")  # and main moved on
    _git(seed, "push", "-q", "origin", "HEAD:main")
    ws_tree = OpsWorkspace(ws)
    assert ws_tree.product_changes("main")[0] == ["app/a.txt"]  # read from the fork: stale
    assert ws_tree.product_changes("main", since=carried) == ([], [])
    _commit(ws, "app/b.txt", "a later op\n", "op: b")
    assert ws_tree.product_changes("main", since=carried) == (["app/b.txt"], [])


def test_the_workspace_names_uncommitted_and_untracked_files(
    ops_ws: tuple[Path, Path],
) -> None:
    ws, _ = ops_ws
    (ws / "app/b.txt").write_text("edited, not committed\n")
    (ws / "app/new.txt").write_text("new\n")
    assert OpsWorkspace(ws).product_changes("main") == ([], ["app/b.txt", "app/new.txt"])
