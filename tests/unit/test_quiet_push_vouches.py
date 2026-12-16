"""Under quiet a push of `fr` publishes only what fr can vouch for (gh#2057).

Every session on a host shares one `fr` worktree, so a push of `fr` carries every commit
there that `origin/fr` lacks. A session's hand commit to a merged feature's frozen files
(`6d2fce8a1`) went out with another session's routine write and broke every open PR. Before
it pushes, fr now fetches `origin/fr` and vets each commit above it: one fr made (its
`Fr-Commit` trailer) passed fr's own guards when it was made; one it did not make must change
the files of exactly one feature and nothing a merged feature froze, and must not be a merge.
Anything else refuses the push before a byte leaves: nothing is pushed, every local commit is
kept, and the refusal names each commit and what to do with it.

Every origin is a LOCAL bare repo.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.artifacts.commit import commit_paths
from fr.git_policy import push as push_mod
from fr.git_policy.push import PushRefusedError, atomic_push
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement.merged import record_text

from tests.unit.settings_repo import feature_path, git, make_repo, plant
from tests.unit.test_placement_quiet import QUIET, push_quiet_switch
from tests.unit.test_push_quiet import Recorder

SHA = "a" * 40


@pytest.fixture
def recorder(monkeypatch: pytest.MonkeyPatch) -> Recorder:
    rec = Recorder()
    monkeypatch.setattr(push_mod, "run_git", rec)
    return rec


@pytest.fixture
def ws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    """(product worktree on feat/q, the shared fr worktree, the bare origin), with a merged
    feature `done` and an unmerged one `other` already on `origin/fr`."""
    repo = make_repo(tmp_path)
    push_quiet_switch(repo, QUIET)
    state = HostWorktreeTarget(repo).up(profile=None, branch="feat/q")
    monkeypatch.chdir(state.worktree)
    fr_root = Path(os.environ["HOME"]) / ".cache" / "fr" / "worktrees" / "work" / "fr"
    for name, merged in (("done", True), ("other", False)):
        root = fr_root / feature_path(name)
        root.mkdir(parents=True)
        (root / "feature.yaml").write_text(f"fr_schema: 1\nbranch: feat/{name}\n")
        (root / "spec.md").write_text("# A spec\n")
        if merged:
            (root / "after-merge").mkdir()
            (root / "after-merge" / "merged.yaml").write_text(record_text(SHA, (SHA,)))
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "chore(fr): seed\n\nFr-Commit: bookkeeping")
    git(fr_root, "push", "-q", "origin", "fr")
    return Path(state.worktree), fr_root, tmp_path / "origin.git"


def _own_write(fr_root: Path, text: str = "x\n") -> None:
    """This session's routine fr write: a file of its own feature `q`, committed by fr."""
    plant(fr_root, "q", "feat/q", {"evidence/note.md": text})
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "chore(fr): note\n\nFr-Commit: bookkeeping")
    _made(fr_root)


def _made(fr_root: Path) -> None:
    """What fr's own committers do once they committed on `fr`: record the sha they made."""
    from fr.git_policy.vouch import made

    made(fr_root)


def _hand(fr_root: Path, files: dict[str, str], subject: str) -> str:
    """Another session's hand commit (no `Fr-Commit` trailer) of *files*, by root path."""
    for rel, text in files.items():
        (fr_root / rel).parent.mkdir(parents=True, exist_ok=True)
        (fr_root / rel).write_text(text)
    git(fr_root, "add", "--", *files)
    git(fr_root, "commit", "-qm", subject, "--", *files)
    return git(fr_root, "rev-parse", "HEAD").strip()


def _push(wt: Path, fr_root: Path) -> list[str]:
    return atomic_push(wt, fr_root, "origin", "feat/q", code=False)


def _origin_fr(origin: Path) -> str:
    return git(origin, "rev-parse", "refs/heads/fr").strip()


def test_a_hand_commit_to_a_merged_features_frozen_files_refuses_the_push(
    ws: tuple[Path, Path, Path], recorder: Recorder
) -> None:
    wt, fr_root, origin = ws
    before = _origin_fr(origin)
    bad = _hand(fr_root, {f"{feature_path('done')}/spec.md": "# changed\n"}, "chore(fr): fix it")
    _own_write(fr_root)
    mine = git(fr_root, "rev-parse", "HEAD").strip()
    with pytest.raises(PushRefusedError) as caught:
        _push(wt, fr_root)
    said = " ".join(str(caught.value).split())
    assert bad[:12] in said and "chore(fr): fix it" in said
    assert "merged" in said and "nothing was pushed" in said
    assert recorder.pushes() == []
    assert _origin_fr(origin) == before
    # nothing was rebased, reset or dropped: both commits are where they were
    assert git(fr_root, "rev-parse", "HEAD").strip() == mine
    assert git(fr_root, "rev-parse", "HEAD~1").strip() == bad


def test_a_hand_commit_spanning_two_features_refuses_the_push(
    ws: tuple[Path, Path, Path], recorder: Recorder
) -> None:
    wt, fr_root, origin = ws
    files = {
        f"{feature_path('other')}/notes.md": "a\n",
        f"{feature_path('q')}/notes.md": "b\n",
    }
    bad = _hand(fr_root, files, "docs: both")
    with pytest.raises(PushRefusedError) as caught:
        _push(wt, fr_root)
    assert bad[:12] in str(caught.value)
    assert recorder.pushes() == []


def test_a_hand_commit_outside_every_feature_refuses_the_push(
    ws: tuple[Path, Path, Path], recorder: Recorder
) -> None:
    wt, fr_root, _ = ws
    bad = _hand(fr_root, {"repo/notes.md": "a\n"}, "docs: top level")
    _own_write(fr_root)
    with pytest.raises(PushRefusedError) as caught:
        _push(wt, fr_root)
    assert bad[:12] in str(caught.value) and "no feature" in str(caught.value)
    assert recorder.pushes() == []


def test_a_merge_commit_fr_did_not_make_refuses_the_push(
    ws: tuple[Path, Path, Path], recorder: Recorder
) -> None:
    wt, fr_root, _ = ws
    git(fr_root, "checkout", "-q", "-b", "side")
    _hand(fr_root, {f"{feature_path('other')}/notes.md": "a\n"}, "docs: side")
    git(fr_root, "checkout", "-q", "fr")
    _own_write(fr_root)
    git(fr_root, "merge", "-q", "--no-ff", "-m", "merge side", "side")
    merge = git(fr_root, "rev-parse", "HEAD").strip()
    with pytest.raises(PushRefusedError) as caught:
        _push(wt, fr_root)
    assert merge[:12] in str(caught.value) and "merge" in str(caught.value)
    assert recorder.pushes() == []


def test_a_hand_commit_to_one_unmerged_features_own_files_is_published(
    ws: tuple[Path, Path, Path],
) -> None:
    """A step record or a spec, committed by hand on its feature's own path, is the routine
    work every quiet run does: the push vouches for it, as fr's own guards would."""
    wt, fr_root, origin = ws
    _hand(fr_root, {f"{feature_path('other')}/runs/r/records/deliver.yaml": "a: 1\n"}, "rec")
    _own_write(fr_root)
    assert _push(wt, fr_root) == ["fr"]
    assert _origin_fr(origin) == git(fr_root, "rev-parse", "HEAD").strip()


def test_the_push_fetches_first_so_a_commit_origin_already_holds_is_not_vetted(
    ws: tuple[Path, Path, Path],
) -> None:
    """The base is `origin/fr` as it is now, not as this clone last fetched it: a commit that
    another push already published is not this push's to refuse."""
    wt, fr_root, origin = ws
    _hand(fr_root, {f"{feature_path('done')}/spec.md": "# changed\n"}, "chore(fr): fix it")
    # someone published it by URL, so this clone's `origin/fr` does not know
    git(fr_root, "push", "-q", str(origin), "fr:refs/heads/fr")
    _own_write(fr_root)
    assert _push(wt, fr_root) == ["fr"]
    assert _origin_fr(origin) == git(fr_root, "rev-parse", "HEAD").strip()


def test_a_write_never_stages_another_runs_uncommitted_files(ws: tuple[Path, Path, Path]) -> None:
    """Other live runs leave files in the shared worktree: modified, deleted, new and even
    staged. fr's commit stages and records its own paths alone, and leaves theirs as they were."""
    from fr.artifacts.layout import layout_for

    wt, fr_root, _ = ws
    layout = layout_for(wt)
    layout.start()  # this run's feature, as `fr run start` makes it
    own_dir = layout.emitted("")
    other = fr_root / feature_path("other")
    (other / "spec.md").write_text("# edited by another run\n")
    (other / "feature.yaml").unlink()
    (other / "runs" / "r" / "records").mkdir(parents=True)
    (other / "runs" / "r" / "records" / "review.yaml").write_text("a: 1\n")
    (other / "staged.md").write_text("staged\n")
    git(fr_root, "add", "--", str(other / "staged.md"))
    status = git(fr_root, "status", "--porcelain", "--untracked-files=all")
    mine = own_dir / "evidence" / "own.md"
    mine.parent.mkdir(parents=True, exist_ok=True)
    mine.write_text("own\n")
    outcome = commit_paths(wt, [mine], "chore(fr): own")
    assert outcome.committed, outcome.reason
    changed = git(fr_root, "show", "--name-only", "--format=", "HEAD").split()
    prefix = own_dir.relative_to(fr_root).as_posix() + "/"
    assert changed and all(name.startswith(prefix) for name in changed), changed
    assert git(fr_root, "status", "--porcelain", "--untracked-files=all") == status


def _unclean(fr_root: Path) -> None:
    """A worktree a reader cannot read in place (an old `ledger/` entry): the reader layout then
    stands over a converted copy whose top is not the worktree (review d-r2)."""
    (fr_root / "ledger").mkdir()
    (fr_root / "ledger" / "old.yaml").write_text("a: 1\n")


def test_a_vouchable_hand_commit_is_published_from_a_worktree_read_through_a_copy(
    ws: tuple[Path, Path, Path],
) -> None:
    wt, fr_root, origin = ws
    _unclean(fr_root)
    _hand(fr_root, {f"{feature_path('other')}/runs/r/records/deliver.yaml": "a: 1\n"}, "rec")
    assert _push(wt, fr_root) == ["fr"]
    assert _origin_fr(origin) == git(fr_root, "rev-parse", "HEAD").strip()


def test_a_frozen_hand_commit_is_refused_from_a_worktree_read_through_a_copy(
    ws: tuple[Path, Path, Path], recorder: Recorder
) -> None:
    wt, fr_root, origin = ws
    before = _origin_fr(origin)
    _unclean(fr_root)
    bad = _hand(fr_root, {f"{feature_path('done')}/spec.md": "# changed\n"}, "chore(fr): fix it")
    with pytest.raises(PushRefusedError) as caught:
        _push(wt, fr_root)
    assert bad[:12] in str(caught.value) and "merged" in str(caught.value)
    assert _origin_fr(origin) == before


def test_a_push_from_the_fr_worktree_itself_vets_too(
    ws: tuple[Path, Path, Path], recorder: Recorder
) -> None:
    """`fr ops` pushes with the fr worktree as both roots (`ops.record_commit`,
    `ops.placement_writes`): the vetting holds there as well (review d-r4)."""
    _, fr_root, origin = ws
    before = _origin_fr(origin)
    bad = _hand(fr_root, {f"{feature_path('done')}/spec.md": "# changed\n"}, "chore(fr): fix it")
    with pytest.raises(PushRefusedError) as caught:
        atomic_push(fr_root, fr_root, "origin", "fr", code=False)
    assert bad[:12] in str(caught.value) and "merged" in str(caught.value)
    assert recorder.pushes() == []
    assert _origin_fr(origin) == before
    git(fr_root, "reset", "-q", "--hard", "HEAD~1")  # its author drops it
    _hand(fr_root, {f"{feature_path('other')}/notes.md": "a\n"}, "docs: other")
    assert atomic_push(fr_root, fr_root, "origin", "fr", code=False) == ["fr"]


# --- round 2: t8's review of #2064 -----------------------------------------------------
# Frozen is judged from git objects alone: the merge records at origin/fr (fetched) and at
# the local tip, never the worktree's files; fr vouches by the shas it recorded, never by a
# trailer anyone can copy; the push sends the vetted sha; one stuck commit can be set aside.

D = feature_path("done")


def _rm(fr_root: Path, *rels: str, subject: str) -> str:
    git(fr_root, "rm", "-rq", "--", *rels)
    git(fr_root, "commit", "-qm", subject)
    return git(fr_root, "rev-parse", "HEAD").strip()


def _p1_delete_the_whole_merged_feature(fr_root: Path) -> None:
    _rm(fr_root, D, subject="cleanup")


def _p2_drop_the_merge_record_then_edit(fr_root: Path) -> None:
    _rm(fr_root, f"{D}/after-merge/merged.yaml", subject="drop record")
    _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "edit spec")


def _p3_drop_the_record_and_edit_in_one(fr_root: Path) -> None:
    (fr_root / D / "spec.md").write_text("# changed\n")
    git(fr_root, "rm", "-q", f"{D}/after-merge/merged.yaml")
    git(fr_root, "add", "-A", D)
    git(fr_root, "commit", "-qm", "both")


def _p5_amend_an_fr_commit(fr_root: Path) -> None:
    _own_write(fr_root)
    (fr_root / D / "spec.md").write_text("# changed\n")
    git(fr_root, "add", "-A", D)
    git(fr_root, "commit", "-q", "--amend", "--no-edit")  # keeps the trailer, not the sha


def _p5_forge_the_trailer(fr_root: Path) -> None:
    _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "chore(fr): x\n\nFr-Commit: bookkeeping")


def _p6_delete_a_frozen_file(fr_root: Path) -> None:
    _rm(fr_root, f"{D}/spec.md", subject="rm spec")


def _p7_drop_feature_yaml_and_edit(fr_root: Path) -> None:
    (fr_root / D / "spec.md").write_text("# changed\n")
    git(fr_root, "rm", "-q", f"{D}/feature.yaml")
    git(fr_root, "add", "-A", D)
    git(fr_root, "commit", "-qm", "both")


def _delete_an_after_merge_file(fr_root: Path) -> None:
    _rm(fr_root, f"{D}/after-merge/merged.yaml", subject="drop record")


DAMAGE = {
    "p1-delete-merged-feature": _p1_delete_the_whole_merged_feature,
    "p2-drop-record-then-edit": _p2_drop_the_merge_record_then_edit,
    "p3-drop-record-and-edit": _p3_drop_the_record_and_edit_in_one,
    "p5-amended-fr-commit": _p5_amend_an_fr_commit,
    "p5-forged-trailer": _p5_forge_the_trailer,
    "p6-delete-frozen-file": _p6_delete_a_frozen_file,
    "p7-drop-feature-yaml": _p7_drop_feature_yaml_and_edit,
    "record-removed": _delete_an_after_merge_file,
}


@pytest.mark.parametrize("damage", DAMAGE.values(), ids=list(DAMAGE))
def test_damage_to_a_merged_feature_is_never_published(
    ws: tuple[Path, Path, Path], recorder: Recorder, damage: object
) -> None:
    wt, fr_root, origin = ws
    before = _origin_fr(origin)
    damage(fr_root)  # type: ignore[operator]
    _own_write(fr_root, "later\n")
    tip = git(fr_root, "rev-parse", "HEAD").strip()
    with pytest.raises(PushRefusedError) as caught:
        _push(wt, fr_root)
    assert "nothing was pushed" in " ".join(str(caught.value).split())
    assert recorder.pushes() == []
    assert _origin_fr(origin) == before
    assert git(fr_root, "rev-parse", "HEAD").strip() == tip  # nothing moved


def test_another_sessions_uncommitted_files_do_not_unfreeze_a_feature(
    ws: tuple[Path, Path, Path], recorder: Recorder
) -> None:
    """P4: the worktree's files are never read: a deletion of the merge record that someone
    left uncommitted does not let a frozen edit through."""
    wt, fr_root, origin = ws
    before = _origin_fr(origin)
    _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "edit spec")
    (fr_root / D / "after-merge" / "merged.yaml").unlink()
    with pytest.raises(PushRefusedError):
        _push(wt, fr_root)
    assert _origin_fr(origin) == before


def test_a_merged_feature_may_gain_what_is_recorded_after_its_merge(
    ws: tuple[Path, Path, Path],
) -> None:
    wt, fr_root, origin = ws
    _hand(fr_root, {f"{D}/after-merge/walk.log": "ok\n"}, "walk")
    assert _push(wt, fr_root) == ["fr"]
    assert _origin_fr(origin) == git(fr_root, "rev-parse", "HEAD").strip()


def test_a_commit_fr_made_is_published_whatever_it_touches(
    ws: tuple[Path, Path, Path],
) -> None:
    """Vouched by its recorded sha, not its subject (item 8: a raw fr commit, an epic's)."""
    wt, fr_root, origin = ws
    _hand(fr_root, {f"{feature_path('other')}/a.md": "a\n", "epics/e.md": "e\n"}, "anything")
    _made(fr_root)
    assert _push(wt, fr_root) == ["fr"]
    assert _origin_fr(origin) == git(fr_root, "rev-parse", "HEAD").strip()
    left = git(fr_root, "for-each-ref", "--format=%(refname)", "refs/fr/made/")
    assert left.strip() == ""  # published shas need no record any more


def test_what_lands_after_the_vetting_is_not_pushed(
    ws: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The push sends the vetted sha, never the branch by name: a hand commit that lands on
    `fr` between the vetting and the push (it takes no lock) stays local."""
    from fr.git_policy import vouch

    wt, fr_root, origin = ws
    _own_write(fr_root)
    vetted = git(fr_root, "rev-parse", "HEAD").strip()
    real = vouch.vet
    late: list[str] = []

    def vet_then_land(*args: object, **kwargs: object) -> object:
        out = real(*args, **kwargs)  # type: ignore[arg-type]
        if not late:
            late.append(_hand(fr_root, {f"{D}/spec.md": "# late\n"}, "late"))
        return out

    monkeypatch.setattr(vouch, "vet", vet_then_land)
    assert _push(wt, fr_root) == ["fr"]
    assert _origin_fr(origin) == vetted
    assert git(fr_root, "rev-parse", "HEAD").strip() == late[0]


def test_a_refusal_after_origin_moved_leaves_the_branch_as_it_was(
    ws: tuple[Path, Path, Path], recorder: Recorder, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Item 9: `other` merges on origin while this push is under way, so a hand edit of its
    spec, vouchable when first vetted, is refused once origin moved: before any replay, so the
    local branch is exactly as it was."""
    from tests.unit.test_push_quiet import _other_feature_pushes

    wt, fr_root, origin = ws
    _hand(fr_root, {f"{feature_path('other')}/spec.md": "# mine\n"}, "spec edit")
    _own_write(fr_root)
    tip = git(fr_root, "rev-parse", "HEAD").strip()
    moved: list[bool] = []

    def merging(cwd, args, env=None, stdin=None):  # type: ignore[no-untyped-def]
        if args and args[0] == "push" and not moved:
            moved.append(True)
            _other_feature_pushes(tmp_path, origin, "other", "after-merge/merged.yaml",
                                  record_text(SHA, (SHA,)))  # fmt: skip
        return recorder(cwd, args, env, stdin)

    monkeypatch.setattr(push_mod, "run_git", merging)
    after_merge = None
    with pytest.raises(PushRefusedError) as caught:
        _push(wt, fr_root)
    after_merge = _origin_fr(origin)
    assert "merged" in str(caught.value)
    assert git(fr_root, "rev-parse", "HEAD").strip() == tip
    assert _origin_fr(origin) == after_merge
    assert git(fr_root, "status", "--porcelain").strip() == ""


def test_set_aside_parks_the_commit_and_publishes_the_rest(
    ws: tuple[Path, Path, Path],
) -> None:
    from fr.git_policy.vouch import set_aside

    wt, fr_root, origin = ws
    _own_write(fr_root, "1\n")
    bad = _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "chore(fr): fix it")
    _own_write(fr_root, "2\n")
    was = git(fr_root, "rev-parse", "HEAD").strip()
    with pytest.raises(PushRefusedError) as caught:
        _push(wt, fr_root)
    assert f"fr push --set-aside {bad}" in " ".join(str(caught.value).split())
    set_aside(fr_root, "origin", bad)
    assert git(fr_root, "rev-parse", f"refs/fr/quarantine/{bad}").strip() == bad
    assert git(fr_root, "rev-parse", f"refs/fr/quarantine-was/{bad}").strip() == was
    assert (fr_root / D / "spec.md").read_text() == "# A spec\n"
    listed = git(fr_root, "log", "--format=%s", "origin/fr..fr").split("\n")
    assert "chore(fr): fix it" not in listed and len([s for s in listed if s]) == 2
    assert _push(wt, fr_root) == ["fr"]  # the rest is still fr's own: vouched by sha
    assert git(origin, "show", f"refs/heads/fr:{feature_path('q')}/evidence/note.md") == "2\n"


def test_set_aside_refuses_over_uncommitted_work_in_what_it_would_touch(
    ws: tuple[Path, Path, Path],
) -> None:
    from fr.git_policy.vouch import set_aside

    wt, fr_root, origin = ws
    bad = _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "chore(fr): fix it")
    (fr_root / D / "spec.md").write_text("# someone mid-edit\n")
    with pytest.raises(PushRefusedError) as caught:
        set_aside(fr_root, "origin", bad)
    assert "spec.md" in str(caught.value)
    assert git(fr_root, "rev-parse", "HEAD").strip() == bad
    assert (fr_root / D / "spec.md").read_text() == "# someone mid-edit\n"
    missing = git(fr_root, "for-each-ref", "refs/fr/quarantine/")
    assert missing.strip() == ""


def test_set_aside_through_fr_push(ws: tuple[Path, Path, Path]) -> None:
    from fr.cli import app
    from typer.testing import CliRunner

    wt, fr_root, origin = ws
    bad = _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "chore(fr): fix it")
    result = CliRunner().invoke(app, ["push", "--set-aside", bad],
                                env={**os.environ, "FR_REPO_ROOT": str(wt)})  # fmt: skip
    assert result.exit_code == 0, result.output
    assert git(fr_root, "rev-parse", "HEAD").strip() == _origin_fr(origin)
    assert git(fr_root, "rev-parse", f"refs/fr/quarantine/{bad}").strip() == bad
