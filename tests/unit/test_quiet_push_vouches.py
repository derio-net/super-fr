"""Under quiet a push of `fr` publishes only what fr can vouch for (gh#2057).

Every session on a host shares one `fr` worktree, so a push of `fr` carries every commit
there that `origin/fr` lacks. A session's hand commit to a merged feature's frozen files
(`6d2fce8a1`) went out with another session's routine write and broke every open PR. Before
it pushes, fr now fetches `origin/fr` and vets each commit above it: one fr made (its sha
recorded by the committer that made it) passed fr's own guards when it was made; one it did not
make must change the files of exactly one valid feature and nothing a merged feature froze, and
must not be a merge.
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
    _fr_commit(fr_root, "chore(fr): note\n\nFr-Commit: bookkeeping")


def _fr_commit(fr_root: Path, message: str) -> None:
    """What fr's own committers do: read the head, commit, and record the commit only when it
    sits on that head (`made_since`)."""
    from fr.git_policy.vouch import fr_head, made_since

    before = fr_head(fr_root)
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", message)
    made_since(fr_root, before)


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
    from fr.git_policy.vouch import made

    sha = _hand(fr_root, {f"{feature_path('other')}/a.md": "a\n", "epics/e.md": "e\n"}, "any")
    made(fr_root, sha)  # as its committer does, by the sha it made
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


# --- t8's re-review (round 3) -----------------------------------------------------------------


def _hand_after_each_commit(fr_root: Path, tmp_path: Path) -> Path:
    """A post-commit hook that, once, makes another session's hand commit to the merged
    feature's frozen spec right after a commit in the fr worktree: the window between fr's
    commit and the read of its sha (t8 F1). `--no-verify` does not skip a post-commit hook."""
    hooks, marker = tmp_path / "hooks", tmp_path / "hand-made"
    hooks.mkdir()
    top = fr_root.resolve()
    hook = hooks / "post-commit"
    hook.write_text(
        "#!/bin/sh\n"
        "unset GIT_INDEX_FILE\n"
        f'[ "$(cd "$(git rev-parse --show-toplevel)" && pwd -P)" = "{top}" ] || exit 0\n'
        f'[ -e "{marker}" ] && exit 0\n'
        f'touch "{marker}"\n'
        f"printf '# evil\\n' > '{top}/{D}/spec.md'\n"
        "git -c user.name=hand -c user.email=hand@example.invalid commit -q --no-verify "
        f"-m 'hand: frozen edit' -- '{D}/spec.md'\n"
    )
    hook.chmod(0o755)
    git(fr_root, "config", "core.hooksPath", str(hooks))
    return marker


def _made_refs(fr_root: Path) -> set[str]:
    return set(git(fr_root, "for-each-ref", "--format=%(objectname)", "refs/fr/made/").split())


def test_a_hand_commit_right_after_fr_commits_is_never_vouched(
    ws: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    """t8 F1: fr records the commit it made, never whatever HEAD is when it asks."""
    from fr.artifacts.layout import layout_for

    wt, fr_root, origin = ws
    layout = layout_for(wt)
    layout.start()
    before = _origin_fr(origin)
    marker = _hand_after_each_commit(fr_root, tmp_path)
    mine = layout.emitted("") / "evidence" / "own.md"
    mine.parent.mkdir(parents=True, exist_ok=True)
    mine.write_text("own\n")
    assert commit_paths(wt, [mine], "chore(fr): own").committed
    assert marker.exists()
    hand = git(fr_root, "rev-parse", "HEAD").strip()
    assert git(fr_root, "log", "-1", "--format=%s", hand).strip() == "hand: frozen edit"
    assert hand not in _made_refs(fr_root)
    with pytest.raises(PushRefusedError):
        _push(wt, fr_root)
    assert _origin_fr(origin) == before


def test_the_change_fragment_writer_vouches_for_no_one_elses_commit(
    ws: tuple[Path, Path, Path], tmp_path: Path
) -> None:
    """t8 F1, the fragment writer (its own raw `git commit`)."""
    from fr.artifacts.layout import layout_for
    from fr.change import model, write
    from fr.settings import SettingsError

    wt, fr_root, origin = ws
    layout_for(wt).start()
    git(fr_root, "push", "-q", "origin", "fr")
    before = _origin_fr(origin)
    _hand_after_each_commit(fr_root, tmp_path)
    with pytest.raises(SettingsError):
        write.add(wt, model.Fragment(bump="patch", summary="a fix"), None)
    hand = git(fr_root, "rev-parse", "HEAD").strip()
    assert git(fr_root, "log", "-1", "--format=%s", hand).strip() == "hand: frozen edit"
    assert hand not in _made_refs(fr_root)
    assert _origin_fr(origin) == before


def test_made_since_records_only_the_commit_on_the_head_fr_read(
    ws: tuple[Path, Path, Path],
) -> None:
    """t8 F1: a hand commit that lands between fr's read of the head and its commit makes fr's
    commit sit on someone else's: nothing is recorded, and both are vetted as hand commits."""
    from fr.git_policy.vouch import fr_head, made_since

    _, fr_root, _ = ws
    before = fr_head(fr_root)
    hand = _hand(fr_root, {f"{D}/spec.md": "# evil\n"}, "hand: in between")
    plant(fr_root, "q", "feat/q", {"evidence/note.md": "x\n"})
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "chore(fr): note")
    own = git(fr_root, "rev-parse", "HEAD").strip()
    made_since(fr_root, before)
    assert not {hand, own} & _made_refs(fr_root)
    # with nothing in between, fr's commit is recorded
    before = fr_head(fr_root)
    plant(fr_root, "q", "feat/q", {"evidence/note.md": "y\n"})
    git(fr_root, "add", "-A")
    git(fr_root, "commit", "-qm", "chore(fr): note")
    made_since(fr_root, before)
    assert git(fr_root, "rev-parse", "HEAD").strip() in _made_refs(fr_root)


def _was_refs(fr_root: Path) -> dict[str, str]:
    listed = git(fr_root, "for-each-ref", "--format=%(refname) %(objectname)",
                 "refs/fr/quarantine-was/").split("\n")  # fmt: skip
    return dict(line.split() for line in listed if line)


def _kept(fr_root: Path, sha: str) -> bool:
    """*sha* is reachable from a quarantine-was ref."""
    return any(
        git(fr_root, "rev-list", tip).split().count(sha) for tip in _was_refs(fr_root).values()
    )


def test_setting_the_same_commit_aside_twice_keeps_every_tip_reachable(
    ws: tuple[Path, Path, Path],
) -> None:
    """t8 F2: the second set-aside of one sha records its own tip, and the first stays kept."""
    from fr.git_policy.vouch import set_aside

    _, fr_root, _ = ws
    bad = _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "hand: bad")
    _own_write(fr_root, "1\n")
    first = git(fr_root, "rev-parse", "HEAD").strip()
    set_aside(fr_root, "origin", bad)
    # the operator brings the commit back, without the rest, and works on
    git(fr_root, "reset", "-q", "--hard", bad)
    _own_write(fr_root, "2\n")
    second = git(fr_root, "rev-parse", "HEAD").strip()
    set_aside(fr_root, "origin", bad)
    assert _kept(fr_root, first) and _kept(fr_root, second), _was_refs(fr_root)
    assert git(fr_root, "rev-parse", f"refs/fr/quarantine/{bad}").strip() == bad


def test_a_failed_set_aside_keeps_an_earlier_set_asides_refs(
    ws: tuple[Path, Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    """t8 F2: the rollback of a failed move deletes only what this set-aside wrote."""
    from fr.git_policy import vouch

    _, fr_root, _ = ws
    bad = _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "hand: bad")
    _own_write(fr_root, "1\n")
    vouch.set_aside(fr_root, "origin", bad)
    refs = git(fr_root, "for-each-ref", "refs/fr/quarantine/", "refs/fr/quarantine-was/")
    git(fr_root, "reset", "-q", "--hard", bad)
    _own_write(fr_root, "2\n")
    tip = git(fr_root, "rev-parse", "HEAD").strip()

    def fail(*_: object) -> None:
        raise PushRefusedError("moved meanwhile")

    monkeypatch.setattr(vouch, "move", fail)
    with pytest.raises(PushRefusedError):
        vouch.set_aside(fr_root, "origin", bad)
    assert git(fr_root, "for-each-ref", "refs/fr/quarantine/", "refs/fr/quarantine-was/") == refs
    assert git(fr_root, "rev-parse", "HEAD").strip() == tip


def test_restoring_a_set_aside_tip_keeps_fr_s_own_commits_vouched(
    ws: tuple[Path, Path, Path],
) -> None:
    """t8 F3: a published push prunes the records of commits no longer on `fr`, but not of
    those a quarantine-was ref still reaches: restoring it must not make fr's own commits ask
    to be set aside."""
    from fr.git_policy.vouch import set_aside, unvouched

    wt, fr_root, _ = ws
    bad = _hand(fr_root, {f"{D}/spec.md": "# changed\n"}, "hand: bad")
    _own_write(fr_root, "1\n")
    own = git(fr_root, "rev-parse", "HEAD").strip()
    set_aside(fr_root, "origin", bad)
    assert _push(wt, fr_root) == ["fr"]  # publishes the rebuilt own commit, and prunes
    git(fr_root, "reset", "-q", "--hard", f"refs/fr/quarantine-was/{bad}")
    assert git(fr_root, "rev-parse", "HEAD").strip() == own
    assert [u.sha for u in unvouched(fr_root, "origin", own)] == [bad]


def _hand_feature(fr_root: Path, name: str, files: dict[str, str], subject: str) -> str:
    return _hand(fr_root, {f"{feature_path(name)}/{k}": v for k, v in files.items()}, subject)


@pytest.mark.parametrize(
    "files",
    [
        {"spec.md": "# orphan\n"},  # a directory with no feature.yaml
        {"feature.yaml": "fr_schema: 1\nbranch: [\n", "spec.md": "# x\n"},  # unparseable
        {"feature.yaml": "fr_schema: 1\nbranch: feat/done\n", "spec.md": "# x\n"},  # imposter
    ],
    ids=["no-feature-yaml", "unparseable", "claims-a-merged-branch"],
)
def test_a_hand_commit_needs_a_valid_feature_of_its_own(
    ws: tuple[Path, Path, Path], files: dict[str, str]
) -> None:
    """t8 F4: a hand commit's feature must hold a valid `feature.yaml` at the vetted tip, and
    must not claim a merged feature's branch."""
    wt, fr_root, origin = ws
    before = _origin_fr(origin)
    _hand_feature(fr_root, "stray", files, "hand: new feature")
    with pytest.raises(PushRefusedError):
        _push(wt, fr_root)
    assert _origin_fr(origin) == before


def test_an_unparseable_feature_yaml_in_an_unmerged_feature_is_refused(
    ws: tuple[Path, Path, Path],
) -> None:
    wt, fr_root, origin = ws
    before = _origin_fr(origin)
    _hand_feature(fr_root, "other", {"feature.yaml": "fr_schema: 1\nbranch: [\n"}, "hand: yaml")
    with pytest.raises(PushRefusedError):
        _push(wt, fr_root)
    assert _origin_fr(origin) == before


def test_a_hand_commit_adding_a_valid_feature_is_published(ws: tuple[Path, Path, Path]) -> None:
    wt, fr_root, origin = ws
    _hand_feature(fr_root, "fresh", {"feature.yaml": "fr_schema: 1\nbranch: feat/fresh\n",
                                     "spec.md": "# fresh\n"}, "hand: new feature")  # fmt: skip
    assert _push(wt, fr_root) == ["fr"]
    assert _origin_fr(origin) == git(fr_root, "rev-parse", "HEAD").strip()
