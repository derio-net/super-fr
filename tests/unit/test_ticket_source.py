"""Where one decision reads its inputs: a checkout, or one published commit of each branch."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.run import steps, tickets
from fr.run.model import load_run_state
from fr.run.ticket_source import checkout, published

from tests.unit.settings_repo import feature_id_of, git
from tests.unit.shipped_env import defaults_root
from tests.unit.test_run_cli import (
    _brief_of,
    _invoke,
    _repo,
    _walk_grouped_with_plan,
    _write_shape,
)
from tests.unit.test_solo_publication import stealth_home, workspace
from tests.unit.test_solo_tickets import SHAPE, start

__all__ = ["stealth_home"]

GROUPED = """workflow: grouped
schema: 2
unit: run
steps:
  - {id: plan, kind: agent, station: architect, skill: plan, emits: [plan]}
  - {id: edit, kind: agent, station: developer, skill: edit, for_each: phase, needs: [plan]}
"""


def _shape_env(monkeypatch: pytest.MonkeyPatch, shipped: Path) -> None:
    monkeypatch.setenv("FR_SHIPPED_DEFAULTS_DIR", str(defaults_root(shipped, "workflows")))


def _only_the_source(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every module's own binding of `layout_for` refuses: a decision over a source whose
    layout is handed in must never build a second one."""
    from fr.artifacts import layout as layout_module

    original = layout_module.layout_for

    def refuse(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("a layout other than the source's was read")

    for module in list(sys.modules.values()):
        if getattr(module, "layout_for", None) is original:
            monkeypatch.setattr(module, "layout_for", refuse)


def _decide(root: Path, run: str, monkeypatch: pytest.MonkeyPatch) -> dict:
    source = checkout(root)
    state = load_run_state(root, run, read_only=True)
    shape = steps.resolve_manifest_for_state(root, state)
    with monkeypatch.context() as patch:
        _only_the_source(patch)
        return tickets.decide(source, state, shape).terms


def test_the_decision_over_a_checkout_is_the_projected_unit(tmp_path: Path, monkeypatch) -> None:
    root, shipped, _ = start(tmp_path)
    _shape_env(monkeypatch, shipped)
    terms = _decide(root, "r", monkeypatch)
    unit = tickets.project(checkout(root), "r")
    assert terms["action"] == "driver" and terms["step"] == "edit"
    assert {k: tickets.public(v) for k, v in terms.items()} == {k: unit[k] for k in terms}


def test_an_issued_ticket_is_verified_through_the_source(tmp_path: Path, monkeypatch) -> None:
    root, shipped, run = start(tmp_path)
    _shape_env(monkeypatch, shipped)
    issued = _brief_of(run("run", "advance", "r").output)["unit"]
    terms = _decide(root, "r", monkeypatch)
    assert terms["ticket"] == issued["ticket"] and terms["wake"] == "return or abandon"
    assert not [b for b in terms["blockers"] if "cursor" in b]


def test_a_phase_member_reads_its_plan_through_the_source(tmp_path: Path, monkeypatch) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", GROUPED)
    _walk_grouped_with_plan(root, shipped)
    _shape_env(monkeypatch, shipped)
    terms = _decide(root, "r1", monkeypatch)
    assert terms["item"] == "phase/1" and not terms["blockers"]
    issued = _brief_of(_invoke(root, shipped, ["run", "advance", "r1"]).output)["unit"]
    held = _decide(root, "r1", monkeypatch)
    assert held["ticket"] == issued["ticket"] and held["item"] == "phase/1"


def test_a_git_that_does_not_answer_is_a_refused_read(tmp_path: Path, monkeypatch) -> None:
    from fr.git import GitUnavailableError
    from fr.run import ticket_source
    from fr.run.model import RunStateError

    root, *_ = start(tmp_path)

    def hang(*_a: object, **_k: object) -> None:
        raise GitUnavailableError("`git rev-parse` did not finish within 30s")

    monkeypatch.setattr(ticket_source, "git_answer", hang)
    with pytest.raises(RunStateError, match="did not finish"):
        checkout(root)
    result = _invoke(root, tmp_path / "shipped", ["run", "status", "r", "--json"])
    assert result.exit_code == 2 and "did not finish" in result.output


def test_an_input_that_is_missing_or_moved_is_said_beside_the_unit(
    tmp_path: Path, monkeypatch
) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", GROUPED.replace("station: developer", "station: reviewer"))
    _walk_grouped_with_plan(root, shipped)
    _shape_env(monkeypatch, shipped)
    fine = tickets.projected(checkout(root), "r1")
    assert fine.unmet is None and fine.unit == tickets.project(checkout(root), "r1")
    assert fine.shape.workflow == "grouped" and fine.state.run == "r1"
    assert _invoke(root, shipped, ["run", "advance", "r1"]).exit_code == 0
    (root / "code.txt").write_text("moved\n")
    git(root, "add", "code.txt")
    git(root, "commit", "-qm", "product code")
    code = tickets.projected(checkout(root), "r1")
    assert code.unmet is None and "changed product code" in code.unit["blockers"]
    plan = next((root / ARTIFACT_ROOT / "plans").glob("*/_meta.yaml"))
    phase = next(p for p in plan.parent.iterdir() if p.name.startswith("01"))
    text = phase.read_text()
    phase.write_text(text + "\n")
    assert "moved: plan" in (tickets.projected(checkout(root), "r1").unmet or "")
    phase.write_text(text)
    plan.unlink()
    assert "plan" in (tickets.projected(checkout(root), "r1").unmet or "")


def test_neither_the_checkout_nor_its_origin_is_an_input(tmp_path: Path, monkeypatch) -> None:
    root, shipped, run = start(tmp_path)
    _shape_env(monkeypatch, shipped)
    assert run("run", "advance", "r").exit_code == 0
    git(root, "remote", "add", "origin", "https://forge.example/acme/widgets.git")
    held = tickets.projected(checkout(root), "r")
    assert held.unmet is None and "changed inputs" in held.unit["blockers"]
    git(root, "checkout", "-q", "--detach")
    detached = tickets.projected(checkout(root), "r")
    assert detached.unmet is None and "wrong product branch" in detached.unit["blockers"]


# --- the published source -------------------------------------------------------------------


def _sha(repo: Path, ref: str) -> str:
    return git(repo, "rev-parse", ref).strip()


def _clone(tmp_path: Path, name: str = "clone") -> Path:
    """A second clone of the origin: it holds the published refs and nothing else."""
    clone = tmp_path / name
    git(tmp_path, "clone", "-q", "--no-checkout", str(tmp_path / "origin.git"), str(clone))
    return clone


def _from(clone: Path, placement: str, run: str, *, feature: str | None, branch: str) -> dict:
    commit = _sha(clone, "origin/fr" if placement == "quiet" else f"origin/{branch}")
    product = _sha(clone, f"origin/{branch}")
    with published(
        clone, placement, commit=commit, branch=branch, product=product, feature=feature
    ) as source:
        return tickets.project(source, run)


def _quiet(tmp_path: Path, monkeypatch, shape: str = SHAPE):
    wt, run = workspace(tmp_path, "quiet", shape=shape)
    _shape_env(monkeypatch, tmp_path / "shipped")
    return wt, run, feature_id_of("book")


def _same_from_a_second_clone(
    tmp_path: Path, wt: Path, run: str, fid: str, name: str = "clone"
) -> dict:
    here = tickets.project(checkout(wt), run)
    there = _from(_clone(tmp_path, name), "quiet", run, feature=fid, branch="feat/book")
    assert there == here
    return there


def test_a_published_quiet_step_is_the_workspaces_unit(tmp_path: Path, monkeypatch) -> None:
    wt, run, fid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    unit = _same_from_a_second_clone(tmp_path, wt, fid, fid)
    assert unit["action"] == "driver" and unit["remote_ready"] is True
    assert run("run", "advance", "$run").exit_code == 0
    assert run("push").exit_code == 0
    held = _same_from_a_second_clone(tmp_path, wt, fid, fid, "again")
    assert held["wake"] == "return or abandon" and held["ticket"]


def test_a_published_operator_gate_is_the_workspaces_unit(tmp_path: Path, monkeypatch) -> None:
    gate = SHAPE.replace(
        "  - {id: edit, kind: agent, station: editor, skill: [read, correct]}\n", ""
    ).replace("run: echo ok", "gate: operator, run: echo ok")
    wt, run, fid = _quiet(tmp_path, monkeypatch, gate)
    assert run("run", "advance", "$run").exit_code == 0
    assert run("push").exit_code == 0
    assert _same_from_a_second_clone(tmp_path, wt, fid, fid)["wake"] == "operator response"


def test_what_a_published_source_cannot_show_is_named(tmp_path: Path, monkeypatch) -> None:
    wt, run, fid = _quiet(tmp_path, monkeypatch)
    assert run("run", "advance", "$run").exit_code == 0
    assert run("push").exit_code == 0
    clone = _clone(tmp_path)
    origin = tmp_path / "origin.git"
    git(origin, "branch", "-q", "elsewhere", "main")
    git(clone, "fetch", "-q", "origin")
    wrong = _from(clone, "quiet", fid, feature=fid, branch="elsewhere")
    assert (
        wrong["publication"] == "cursor branch is not the feature's" and not wrong["remote_ready"]
    )
    git(clone, "update-ref", "-d", "refs/remotes/origin/feat/book")
    commit = _sha(clone, "origin/fr")
    product = _sha(clone, "origin/main")
    with published(clone, "quiet", commit=commit, branch="feat/book", product=product,
                   feature=fid) as source:  # fmt: skip
        gone = tickets.project(source, fid)
    assert gone["publication"] == "product branch not on the origin"
    tree = git(clone, "rev-parse", "origin/main^{tree}").strip()
    product = git(clone, "commit-tree", tree, "-m", "unrelated").strip()
    git(clone, "update-ref", "refs/remotes/origin/feat/book", product)
    issued = _sha(wt, "HEAD")
    with published(clone, "quiet", commit=commit, branch="feat/book", product=product,
                   feature=fid) as source:  # fmt: skip
        unit = tickets.project(source, fid)
    assert unit["product_head"] == issued
    assert unit["publication"] == "issued product head not in the product branch"
    with published(clone, "quiet", commit=commit, branch="feat/book", product=product,
                   feature=fid, origin=frozenset({"main"})) as source:  # fmt: skip
        listed = tickets.project(source, fid)
    assert listed["publication"] == "product branch not on the origin"


def test_the_copy_and_what_the_process_remembers_of_it_are_gone(
    tmp_path: Path, monkeypatch
) -> None:
    from fr.artifacts import clean_index, paths
    from fr.run import model

    wt, run, fid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    clone = _clone(tmp_path)
    commit, product = _sha(clone, "origin/fr"), _sha(clone, "origin/feat/book")
    with pytest.raises(RuntimeError, match="body"):
        with published(clone, "quiet", commit=commit, branch="feat/book", product=product,
                       feature=fid) as source:  # fmt: skip
            tickets.project(source, fid)
            top = source.layout.root
            assert top.is_dir() and any(top.rglob("run.yaml"))
            raise RuntimeError("body")
    assert not top.exists()
    remembered = [
        *paths._SOURCES, *model._OBSERVED, *clean_index._WRITES, *clean_index._READ,
    ]  # fmt: skip
    assert not [k for k in remembered if Path(str(k)).is_relative_to(top)]


def test_every_part_of_a_converted_feature_is_copied(tmp_path: Path, monkeypatch) -> None:
    wt, run, fid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    author = tmp_path / "author"
    git(tmp_path, "clone", "-q", "-b", "fr", str(tmp_path / "origin.git"), str(author))
    own = next(author.rglob("feature.yaml")).parent
    part = own.parent / f"{own.name}-notes"
    part.mkdir()
    (part / "feature.yaml").write_bytes((own / "feature.yaml").read_bytes())
    (part / "spec.md").write_bytes(b"# notes\n\x00binary attachment\n")
    git(author, "add", "-A")
    git(author, "commit", "-qm", "a second part of one old directory")
    with published(author, "quiet", commit=_sha(author, "HEAD"), branch="feat/book",
                   product=_sha(author, "origin/feat/book"), feature=fid) as source:  # fmt: skip
        assert len(source.layout.own_parts) == 2
        copied = source.layout.root / part.relative_to(author) / "spec.md"
        assert copied.read_bytes() == (part / "spec.md").read_bytes()
        assert tickets.project(source, fid)["action"] == "driver"


@pytest.mark.parametrize("kind", ["link", "submodule"])
def test_a_link_or_submodule_in_place_of_the_cursor_refuses(
    tmp_path: Path, monkeypatch, kind: str
) -> None:
    from fr.artifacts.view import ViewUnreachable

    wt, run, fid = _quiet(tmp_path, monkeypatch)
    assert run("push").exit_code == 0
    clone = tmp_path / "author"
    git(tmp_path, "clone", "-q", "-b", "fr", str(tmp_path / "origin.git"), str(clone))
    cursor = next(clone.rglob("run.yaml"))
    rel = cursor.relative_to(clone).as_posix()
    git(clone, "rm", "-q", rel)
    if kind == "link":
        cursor.parent.mkdir(parents=True)
        cursor.symlink_to("../../feature.yaml")
        git(clone, "add", rel)
    else:
        sha = _sha(clone, "HEAD")
        git(clone, "update-index", "--add", "--cacheinfo", f"160000,{sha},{rel}")
    git(clone, "commit", "-qm", kind)
    with pytest.raises(ViewUnreachable, match=rel):
        with published(clone, "quiet", commit=_sha(clone, "HEAD"), branch="feat/book",
                       product=_sha(clone, "origin/feat/book"), feature=fid):  # fmt: skip
            pass


# --- under `repo` --------------------------------------------------------------------------


def _repo_origin(tmp_path: Path, root: Path, branch: str) -> Path:
    """Commit what the run wrote below the artifact root and push *branch* to a new origin;
    a second clone of it."""
    origin = tmp_path / "origin.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(root, "remote", "add", "origin", str(origin))
    git(root, "add", "-A", "--", ARTIFACT_ROOT, ".fr")
    git(root, "commit", "-q", "--allow-empty", "-m", "artifacts")
    git(root, "push", "-q", "origin", "main", branch)
    git(root, "fetch", "-q", "origin")
    git(root, "remote", "set-head", "origin", "main")
    return _clone(tmp_path)


def test_a_published_repo_phase_member_is_the_workspaces_unit(tmp_path: Path, monkeypatch) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    _write_shape(shipped, "grouped", GROUPED)
    _walk_grouped_with_plan(root, shipped)
    _shape_env(monkeypatch, shipped)
    clone = _repo_origin(tmp_path, root, "b")
    here = tickets.project(checkout(root), "r1")
    there = _from(clone, "repo", "r1", feature=None, branch="b")
    assert there == here and there["item"] == "phase/1" and there["remote_ready"]


def test_a_repo_branchs_own_workflow_is_read_from_its_commit(tmp_path: Path, monkeypatch) -> None:
    root, shipped = _repo(tmp_path), tmp_path / "shipped"
    (root / ".fr" / "workflows" / "solo.yaml").write_text(SHAPE)
    shipped.mkdir()
    _shape_env(monkeypatch, shipped)
    started = _invoke(root, shipped, ["run", "start", "solo", "--branch", "b", "--run-id", "r"])
    assert started.exit_code == 0, started.output
    clone = _repo_origin(tmp_path, root, "b")
    here = tickets.project(checkout(root), "r")
    assert _from(clone, "repo", "r", feature=None, branch="b") == here
    assert here["skills"] == ["read", "correct"]


def test_a_published_debug_run_reads_its_followup(tmp_path: Path, monkeypatch) -> None:
    from tests.unit.test_solo_debug import _delivering

    root, _ = _delivering(tmp_path, monkeypatch)
    clone = _repo_origin(tmp_path, root, "b")
    here = tickets.project(checkout(root), "r")
    assert "followup" in here["inputs"]
    assert _from(clone, "repo", "r", feature=None, branch="b") == here
