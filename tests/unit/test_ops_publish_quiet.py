"""`fr ops publish` and the refusal that names it (spec 2026-12-batch-premerge-ops-coverage R17,
R20, R22), under the quiet placement: a real clone, its workspace and `fr` worktree, the gate's
stages. `tests.unit.ops_unit_support` says what is real; the printed commands are run."""

from __future__ import annotations

import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts.layout import layout_for, repo_rel
from fr.ops.gate import run
from fr.verification.lifecycle import parse_owed

from tests.unit.ops_unit_support import (
    Answers,
    commit,
    debug_run,
    gate_of,
    invoke,
    isolated_fr,
    operator,
    pr_forge,
    publish,
)
from tests.unit.settings_repo import git
from tests.unit.test_ops_gate import REPO, FakeForge, _labelled
from tests.unit.test_ops_pre_unit_quiet import _check, _ops, _planned, feature

__all__ = ["feature", "operator"]

URL = f"https://github.com/{REPO}/pull/5"


def _delivered(
    ws: Path, here: Path, fid: str, forge: FakeForge, workflow: str | None = None
) -> None:
    """The run's deliver step done, naming PR #5, pushed to `fr`; the PR's marker published,
    unless the run is one of a schema-1 *workflow*, which publishes none."""
    path = layout_for(ws).path("run", fid)
    doc = yaml.safe_load(path.read_text())
    doc["workflow"] = workflow or doc.get("workflow")
    doc["steps"].setdefault("deliver", {})
    doc["steps"]["deliver"].update(state="done", emitted={"pr": URL})
    path.write_text(yaml.safe_dump(doc))
    commit(here, {}, "chore(fr): delivered")
    git(here, "push", "-q", "origin", "fr")
    if workflow is None:
        publish(ws, fid, forge)


def _publishable(here: Path, fid: str) -> Path:
    """The plan's `_meta.yaml` as self-review takes it; its path."""
    meta = next(here.glob("plans/*/_meta.yaml"))
    text = re.sub(r"(?m)^spec: .*$", f"spec: {repo_rel('spec', fid)}", meta.read_text())
    meta.write_text(text + "fr_version: '>=6.0.0rc3,<99.0.0'\n")
    return meta


def _seam(monkeypatch: pytest.MonkeyPatch, forge: FakeForge, primary: Path) -> None:
    """The forge for `fr ops publish`, and an origin a forge slug can be read from, as a
    hosted one is (the workspaces share the clone's config)."""
    origin = git(primary, "remote", "get-url", "origin").strip()
    git(primary, "remote", "set-url", "origin", f"file://localhost{origin}")
    monkeypatch.setattr("fr.commands.ops_cmd._publish_forge", lambda _root: forge)


def _marker(forge: FakeForge) -> Any:
    (found,) = [o for c in forge.comments if (o := parse_owed(c["body"])) is not None]
    return found


@pytest.mark.scenario  # some 50 s on a loaded laptop: two runs of the unit's stages
def test_a_planned_pass_refused_for_unpublished_ops_names_the_publish_that_clears_it(
    tmp_path: Path, feature: tuple[Path, Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R22: the op changed on `fr` after delivery and nobody published it. The ops-pre unit
    refuses the pass naming `fr ops publish`; run as printed, it lets the unit pass."""
    primary, ws, here, fid = feature
    marker = tmp_path / "applied"
    _planned(ws, here, fid, [_check(marker)])
    meta = _publishable(here, fid)
    forge = pr_forge(primary, "feat/x")
    _delivered(ws, here, fid, forge)
    old = _marker(forge)
    changed = {**_check(marker), "summary": "Enable the flag, as corrected"}
    commit(here, {str(meta.parent.relative_to(here) / "ops.yaml"): _ops([changed])})
    git(here, "push", "-q", "origin", "fr")
    gate, said = gate_of(primary, fid, forge, Answers())

    refused = run(gate, "ops-pre")

    assert not refused.ok and refused.failed == 2, (refused, said)
    (printed,) = re.findall(r"`(fr ops publish --run \S+)` in the feature's workspace", refused.why)
    assert not _labelled(forge, "gate:ops-pre-passed")
    _seam(monkeypatch, forge, primary)
    done = invoke(ws, *shlex.split(printed)[1:])
    assert done.exit_code == 0, done.output
    assert _marker(forge).digest != old.digest and f"-> {_marker(forge).digest}" in done.output
    git(here, "push", "-q", "origin", "fr")  # the records of the refused run, as the unit asks
    again, said = gate_of(primary, fid, forge, Answers())
    result = run(again, "ops-pre")
    assert result.ok, (result, said)
    assert _labelled(forge, "gate:ops-pre-passed")


def test_a_schema_1_pass_under_quiet_is_not_judged_where_no_record_of_it_is(
    tmp_path: Path, feature: tuple[Path, Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R18: another machine pushed to `fr` meanwhile, and the printed pull and push publish the
    ops. R19: no PR head holds them, so only the record of the host that passed the run says
    which ops a schema-1 pass was given for (p3-r16)."""
    primary, ws, here, fid = feature
    _planned(ws, here, fid, [_check(tmp_path / "applied")])
    meta = _publishable(here, fid)
    forge = pr_forge(primary, "feat/x")
    _delivered(ws, here, fid, forge, "fr-goal@1")
    forge.pr["labels"] = []
    forge.passed_at(forge.pr["head_oid"])
    _seam(monkeypatch, forge, primary)
    commit(here, {"notes.md": "another feature's\n"})
    git(here, "push", "-q", "origin", "fr")
    git(here, "reset", "-q", "--hard", "HEAD~1")
    changed = {**_check(tmp_path / "applied"), "summary": "Enable the flag, as corrected"}
    commit(here, {str(meta.parent.relative_to(here) / "ops.yaml"): _ops([changed])})

    refused = invoke(ws, "ops", "publish", "--run", fid)

    assert refused.exit_code == 2 and "each hold commits the other lacks" in refused.output
    for command in re.findall(r"`(git -C [^`]+)`", refused.output):
        subprocess.run(shlex.split(command), check=True, capture_output=True)
    done = invoke(ws, "ops", "publish", "--run", fid)
    assert done.exit_code == 2 and "nothing written" in done.output, done.output
    assert "the machine where `fr ops gate` passed the run" in done.output
    assert "gate:ops-pre-passed" in forge.pr["labels"]


def test_the_refusal_names_the_cut_again_while_the_workspace_lacks_the_pr_head(
    tmp_path: Path, feature: tuple[Path, Path, Path, str]
) -> None:
    """R22: published obligations that differ from a workspace cut before the PR's head are
    cleared by cutting it again; once it holds the head, by publishing."""
    from fr.commands.ops_gate_cmd import OpsWorkspace
    from fr.ops.gate import _binding_fix

    primary, ws, here, fid = feature
    _planned(ws, here, fid, [_check(tmp_path / "applied")])
    forge = pr_forge(primary, "feat/x")
    later = commit(ws, {"app.txt": "later\n"}, "feat: later")
    git(ws, "push", "-q", "origin", "feat/x")
    git(ws, "reset", "-q", "--hard", "HEAD~1")
    forge.pr["head_oid"] = later
    gate, _ = gate_of(primary, fid, forge, Answers())

    older = _binding_fix(gate, OpsWorkspace(ws))

    assert f"does not hold PR #5's head {later[:12]}" in older, older
    assert gate.redo_stage_1() in older and "fr ops publish" not in older
    git(ws, "reset", "-q", "--hard", later)
    held = _binding_fix(gate, OpsWorkspace(ws))
    assert f"`fr ops publish --run {fid}` in the feature's workspace" in held, held


def test_a_debug_run_publishes_while_its_declaration_holds_and_names_its_review_once_changed(
    feature: tuple[Path, Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R20: unchanged, a debug run publishes as a plan does; changed, `fr ops publish` refuses,
    writes nothing and names `fr run reshape <id> --reopen-debug --yes`, the review route.
    That command reopens a real fix's review in `test_solo_debug.py`; this run's cursor is
    written by hand, which the reshape's workflow check does not take."""
    from fr.run.followup import declaration_path

    primary, ws, here, fid = feature
    op = {"id": "walk-live", "phase": "pre-merge", "summary": "Walk it", "check": "proof",
          "rows": ["live"]}  # fmt: skip
    debug_run(ws, fid, op)
    forge = pr_forge(primary, "feat/x")
    _delivered(ws, here, fid, forge)
    _seam(monkeypatch, forge, primary)
    published = _marker(forge)

    done = invoke(ws, "ops", "publish", "--run", fid)

    assert done.exit_code == 0, done.output
    assert _marker(forge) == published and "obligations: unchanged" in done.output
    path = declaration_path(layout_for(ws), fid)
    path.write_text(path.read_text().replace("Walk it", "Walk it twice"))
    commit(here, {}, "chore(fr): the declaration changed")
    git(here, "push", "-q", "origin", "fr")
    forge.calls.clear()

    refused = invoke(ws, "ops", "publish", "--run", fid)

    assert refused.exit_code == 2 and "nothing written" in refused.output, refused.output
    assert not [c for c in forge.calls if c[0] in ("labels", "comment", "edit_comment")]
    assert f"`fr run reshape {fid} --reopen-debug --yes`" in refused.output, refused.output
    assert _marker(forge) == published


def _prove_as_printed(why: str, primary: Path) -> None:
    """Run the `fr ops prove` the unit printed, as printed, with a note for its placeholder."""
    (found,) = set(re.findall(r"`(fr isolation exec [^`]* -- fr ops prove walk-live [^`]*)`", why))
    argv = [a if a != "<what proved it>" else "walked it" for a in shlex.split(found)[1:]]
    code, out = isolated_fr(argv, primary, terminal=True)
    assert code == 0, out


@pytest.mark.scenario  # the unit's stages on three hosts
@pytest.mark.parametrize("workflow", [None, "fr-goal@1"])
def test_only_the_host_whose_record_is_behind_the_pass_judges_it_under_quiet(
    tmp_path: Path,
    feature: tuple[Path, Path, Path, str],
    monkeypatch: pytest.MonkeyPatch,
    workflow: str | None,
) -> None:
    """p3-r16: as `test_ops_publish` has it under `repo`. The ops are on `fr` here, so the PR
    head does not move with them: a schema-2 pass names their digest, and for a schema-1 one only
    the record of the host that passed the run says which they were."""
    import shutil

    primary, ws, here, fid = feature
    op = {"id": "walk-live", "phase": "pre-merge", "summary": "Walk it", "check": "proof",
          "rows": ["live"]}  # fmt: skip
    _planned(ws, here, fid, [op])
    meta = _publishable(here, fid)
    forge = pr_forge(primary, "feat/x")
    _delivered(ws, here, fid, forge, workflow)
    _seam(monkeypatch, forge, primary)
    elsewhere = "the machine where `fr ops gate` passed the run"

    def host(name: str, at: str | None = None) -> None:
        """Act on host *name*, its `fr` worktree at commit *at* when it is not up to date."""
        branch = f"chore/ops-{fid}--p"  # it holds no evidence under quiet; another host has none
        down = ["isolation", "down", "--repo", str(primary), "--branch", branch]
        isolated_fr([*down, "--force"], primary)
        if git(primary, "branch", "--list", branch).strip():
            git(primary, "branch", "-q", "-D", branch)
        monkeypatch.setenv("FR_OPS_GATE_DIR", str(tmp_path / f"gate-{name}"))
        if at is not None:
            git(here, "reset", "-q", "--hard", at)

    def passes() -> str:
        """The unit passes here and its records are pushed; the `fr` worktree's commit."""
        _prove_as_printed(run(gate_of(primary, fid, forge, Answers())[0], "ops-pre").why, primary)
        result = run(gate_of(primary, fid, forge, Answers())[0], "ops-pre")
        assert result.ok, result
        git(here, "push", "-q", "origin", "fr")
        return git(here, "rev-parse", "HEAD").strip()

    def published(code: int = 0) -> str:
        labels = list(forge.pr["labels"])
        done = invoke(ws, "ops", "publish", "--run", fid)
        assert done.exit_code == code, done.output
        if code:
            assert forge.pr["labels"] == labels and "gate:ops-pre-passed" in labels
        return str(done.output)

    host("a")
    published()
    first = passes()
    host("b")
    second = passes()
    assert "nothing changed" in published()
    host("a", first)  # the same head, passed on both: both judge it
    assert "nothing changed" in published()

    commit(ws, {"app.txt": "changed\n"}, "feat: the code moves")
    git(ws, "push", "-q", "origin", "feat/x")
    forge.pr["head_oid"] = git(ws, "rev-parse", "HEAD").strip()
    host("c", second)
    third = passes()
    assert "nothing changed" in published()
    host("a", first)  # behind: the proof made on the new head is not in this worktree
    assert elsewhere in published(2)

    host("c", third)
    assert run(gate_of(primary, fid, forge, Answers())[0], "ops-pre").ok  # its workspace is up
    shutil.copytree(tmp_path / "gate-c", tmp_path / "gate-d")  # passed this head too
    changed = {**op, "summary": "Walk it, as corrected"}
    ops = str(meta.parent.relative_to(here) / "ops.yaml")
    corrected = commit(here, {ops: _ops([changed])}, "chore(ops): correct")
    git(here, "push", "-q", "origin", "fr")
    if workflow is not None:
        host("a")
        assert elsewhere in published(2)  # nothing on the PR tells it
        host("c")
    assert "labels removed: gate:ops-pre-passed" in published()

    if workflow is None:  # passed again at the same head; the marker names the new digest
        # p3-r17: sent back to stage 1 by the corrected op, and stopped for its proof
        stopped = run(gate_of(primary, fid, forge, Answers())[0], "ops-pre")
        assert "ops prove walk-live" in stopped.why, stopped
        unfinished = git(here, "rev-parse", "HEAD").strip()
        host("c2", corrected)
        fourth = passes()
        host("d", corrected)
        assert elsewhere in published(2)
        host("c", unfinished)
        assert "no finished record" in published(2)
        git(here, "pull", "-q", "--rebase", "origin", "fr")
        git(here, "push", "-q", "origin", "fr")
        done = run(gate_of(primary, fid, forge, Answers())[0], "ops-pre")
        if not done.ok:
            passes()
        assert "nothing changed" in published()
        host("c2", fourth)
        assert "nothing changed" in published()


@pytest.mark.scenario  # the unit's stages, five times over
def test_a_pass_under_quiet_is_judged_on_the_prs_live_head_by_the_host_that_passed_it(
    tmp_path: Path, feature: tuple[Path, Path, Path, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """R15, R19 (p3-r14, p3-r15) under quiet: as `test_ops_publish` has it under `repo`."""
    primary, ws, here, fid = feature
    op = {"id": "walk-live", "phase": "pre-merge", "summary": "Walk it", "check": "proof",
          "rows": ["live"]}  # fmt: skip
    _planned(ws, here, fid, [op])
    _publishable(here, fid)
    forge = pr_forge(primary, "feat/x")
    _delivered(ws, here, fid, forge)
    _seam(monkeypatch, forge, primary)

    def unit() -> Any:
        return run(gate_of(primary, fid, forge, Answers())[0], "ops-pre")

    def published(code: int = 0) -> str:
        forge.calls.clear()
        labels = list(forge.pr["labels"])
        done = invoke(ws, "ops", "publish", "--run", fid)
        assert done.exit_code == code, done.output
        if code or "nothing changed" in done.output:
            wrote = {c[0] for c in forge.calls}
            assert not wrote & {"ensure_labels", "labels", "comment", "edit_comment"}
            assert forge.pr["labels"] == labels and "gate:ops-pre-passed" in labels
        return str(done.output)

    def pushed() -> None:
        git(ws, "push", "-q", "origin", "feat/x")
        forge.pr["head_oid"] = git(ws, "rev-parse", "HEAD").strip()

    published()  # with no pass on the PR this needs no record of the unit
    _prove_as_printed(unit().why, primary)
    assert unit().ok
    assert "nothing changed" in published()
    git(here, "push", "-q", "origin", "fr")
    # another host, with the artifact branch as the first one pushed it
    monkeypatch.setenv("FR_OPS_GATE_DIR", str(tmp_path / "another-host"))
    said = published(2)
    assert "the machine where `fr ops gate` passed the run" in said, said
    assert "--artifact-pin" not in said and "isolation" not in said
    down = ["isolation", "down", "--repo", str(primary), "--branch", f"chore/ops-{fid}--p"]
    assert isolated_fr([*down, "--force"], primary)[0] == 0
    asked = unit()
    assert "the machine where `fr ops gate` passed the run" in published(2)  # only begun here
    _prove_as_printed(asked.why, primary)
    assert unit().ok
    assert "nothing changed" in published()

    commit(here, {"notes.md": "fr's own\n"})
    git(here, "push", "-q", "origin", "fr")
    assert "nothing changed" in published()
    commit(primary, {"other.txt": "main's\n"}, "feat: main moves")
    git(primary, "push", "-q", "origin", "main")
    git(ws, "merge", "-q", "--no-edit", "main")
    pushed()
    assert "nothing changed" in published()

    origin = tmp_path / "origin.git"
    for branch in ("feat/x", "main"):
        was = git(origin, "rev-parse", branch).strip()
        git(origin, "update-ref", "-d", f"refs/heads/{branch}")
        assert "whether the pre-merge ops are closed cannot be read" in published(2)
        git(origin, "update-ref", f"refs/heads/{branch}", was)

    commit(ws, {"app.txt": "changed\n"}, "feat: the code moves")
    pushed()
    assert "the build moved, the op did not" in published()
    assert "gate:ops-pre" in forge.pr["labels"]
    assert "gate:ops-pre-passed" not in forge.pr["labels"]


@pytest.mark.scenario  # the unit's stages, five times over
def test_one_recut_settles_a_moved_head_through_the_unit_under_quiet(
    feature: tuple[Path, Path, Path, str],
) -> None:
    """A moved head takes one re-cut: stage 1 stops there for a proof on the new build, the next
    run takes it up on that cut, and stage 2 judges the head stage 1 finished on."""
    from fr.verification.lifecycle import parse_release

    primary, ws, here, fid = feature
    op = {"id": "walk-live", "phase": "pre-merge", "summary": "Walk it", "check": "proof",
          "rows": ["live"]}  # fmt: skip
    _planned(ws, here, fid, [op])
    git(here, "push", "-q", "origin", "fr")
    forge = pr_forge(primary, "feat/x")
    publish(ws, fid, forge)

    def unit() -> Any:
        gate, said = gate_of(primary, fid, forge, Answers())
        return run(gate, "ops-pre"), said

    open_, _ = unit()
    assert not open_.ok, open_
    _prove_as_printed(open_.why, primary)
    first, said = unit()
    assert first.ok, (first, said)
    commit(ws, {"app.txt": "moved\n"}, "feat: more")
    git(ws, "push", "-q", "origin", "feat/x")
    head = forge.pr["head_oid"] = git(ws, "rev-parse", "HEAD").strip()
    moved, _ = unit()
    (down,) = re.findall(r"`fr (isolation down [^`]+)`", moved.why)
    code, out = isolated_fr([*shlex.split(down), "--force"], primary)
    assert code == 0, out
    asked, _ = unit()
    assert not asked.ok and "the build moved, the op did not" in asked.why, asked
    _prove_as_printed(asked.why, primary)

    passed, said = unit()

    assert passed.ok, (passed, said)
    released = [r for c in forge.comments if (r := parse_release(c["body"])) is not None]
    assert released[-1].head == head
