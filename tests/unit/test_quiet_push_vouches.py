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
