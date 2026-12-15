"""What a move never lets out of a placement branch (spec 2026-12-12-fr-branch-layout R22): a path
that is more than one path, into the product; and what a private tracking repository once held,
into quiet's `fr`."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.artifacts import feature_kind, paths
from fr.artifacts.layout import layout_for
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import drift, move, move_git, quiet, stealth
from fr.placement.merged import merged_features
from fr.settings import SettingsError

from tests.unit import test_placement_drift as drifting
from tests.unit import test_placement_move as base
from tests.unit import test_placement_move_clean as clean
from tests.unit.settings_repo import git, make_repo, write_own
from tests.unit.stealth_repo import make_tracking

SPECS = paths.KIND_DIRS["spec"]

_home = base._home
PLANTED = ".github/workflows/x.yml"


def _refs(root: Path) -> str:
    return git(base._origin(root), "for-each-ref", "--format=%(refname) %(objectname)")


def _with_fr(root: Path, tmp_path: Path, files: dict[str, str]) -> None:
    """*files* on origin's `fr`, as anyone who can push that branch writes them."""
    at = tmp_path / "other"
    git(tmp_path, "clone", "-q", "-b", "fr", str(base._origin(root)), str(at))
    for rel, text in files.items():
        base._write(at, rel, text)
    git(at, "add", "-A")
    git(at, "-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm", "chore: x")
    git(at, "push", "-q", "origin", "fr")


def _crafted(root: Path, tmp_path: Path) -> None:
    """The spec of the merged feature `one` is called by a name that holds a second index line."""
    origin = base._origin(root)
    blob = git(origin, "rev-parse", "fr:features/2026-01/one/spec.md").strip()
    entry = clean._entry(root, "2026-01/one")
    entry.setdefault("formerly", {})["paths"] = {
        f"{SPECS}/a.md\n100644 {blob}\t{PLANTED}": "spec.md"
    }
    _with_fr(root, tmp_path, {"features/2026-01/one/feature.yaml": yaml.safe_dump(entry)})


def _planted(root: Path) -> bool:
    """Whether any ref of the product, here or on its remote, holds the planted file."""
    return any(
        PLANTED in git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()
        for repo in (root, base._origin(root))
        for ref in git(repo, "for-each-ref", "--format=%(refname)").split()
    )


@pytest.mark.parametrize("read", ["refused when read", "refused when placed"])
def test_a_crafted_old_path_puts_no_second_file_in_the_product(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, read: str
) -> None:
    root = clean._repo(tmp_path)
    base._run(root, "quiet")
    _crafted(root, tmp_path)
    if read == "refused when placed":  # the second guard stands without the first
        monkeypatch.setattr(feature_kind, "control_character", lambda text: False, raising=False)
    before = _refs(root)
    with pytest.raises(SettingsError) as refused:
        base._run(root, "repo")
    said = str(refused.value)
    assert "one/feature.yaml" in said or "features/2026-01/one" in said
    assert said.isprintable() or "\n100644" not in said
    assert _refs(root) == before
    assert not _planted(root)


@pytest.mark.parametrize("char", ["\n", "\t", "\r", "\x1b", "\x7f", "\x85"])
def test_a_path_with_a_control_character_is_no_path_of_fr(char: str) -> None:
    rel = f"{SPECS}/a{char}b.md"
    assert move_git.foreign(rel)
    with pytest.raises(move.MoveError) as refused:
        move_git.refuse_foreign([rel], "the copy")
    assert str(refused.value).isprintable()
    with pytest.raises(ValueError, match="control character"):
        feature_kind._relative(rel)


def test_a_path_in_another_script_stays_a_path_of_fr() -> None:
    rel = f"{SPECS}/2026-01-05-σχέδιο-é-日本.md"
    assert feature_kind._relative(rel) == rel
    assert not move_git.foreign(rel)


def test_one_name_is_one_entry_of_the_index_whatever_it_holds(tmp_path: Path) -> None:
    root = clean._repo(tmp_path)
    blob = git(root, "rev-parse", "HEAD:README.md").strip()
    name = f"{SPECS}/a.md\n100644 {blob}\t{PLANTED}"
    commit = move_git._commit_tree(root, None, [], {name: ("100644", b"x\n")}, "x", None)
    assert list(move_git._tree(root, commit)) == [name]
    again = move_git._commit_tree(root, commit, [name], {"b.md": ("100644", b"y\n")}, "x", None)
    assert list(move_git._tree(root, again)) == ["b.md"]
    with pytest.raises(move.MoveError, match="NUL"):
        move_git._commit_tree(root, None, [], {"a\0b": ("100644", b"x\n")}, "x", None)


def _plants(monkeypatch: pytest.MonkeyPatch) -> None:
    """The commit for the product holds a file that no feature has."""
    real = move._commit_tree

    def more(root: Path, parent: Any, gone: Any, files: Any, *rest: Any) -> str:
        return real(root, parent, gone, {**files, PLANTED: ("100644", b"on: push\n")}, *rest)

    monkeypatch.setattr(move, "_commit_tree", more)


def test_the_copy_for_the_product_is_checked_before_it_is_pushed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = clean._repo(tmp_path)
    base._run(root, "quiet")
    _plants(monkeypatch)
    before = _refs(root)
    with pytest.raises(SettingsError, match=r"\.github/workflows/x\.yml"):
        base._run(root, "repo")
    assert _refs(root) == before


# --- a run that leaves a private tracking repository -------------------------------------------

MARK = "s3cret-of-the-tracking-repository"
SAID = "what the private commit said"


def _stealth(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path]:
    """(clone, stealth workspace of `feat/s`, tracking repository)."""
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    root, bare = make_repo(tmp_path), make_tracking(tmp_path)
    drifting._switch_to(root, drifting.QUIET)
    quiet.ensure_config_branch(root)
    ref = stealth.parse_ref(f"{bare}@main")
    ws = HostWorktreeTarget(root).up(profile=None, branch="feat/s", stealth=ref).worktree
    return root, ws, bare


def _stealth_run(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path, Path, str]:
    """(clone, workspace, tracking checkout, the run's directory there): a run whose tracking
    repository once held a text that its tip does not, in a file and in one that is gone."""
    root, ws, _bare = _stealth(tmp_path, monkeypatch)
    (ws / "code.txt").write_text("code\n")
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "feat: s")
    base.tick()
    here = write_own(
        ws, {"runs/s/run.yaml": "run: s\nbranch: feat/s\n", "spec.md": f"# s\n{MARK}\n"}
    )
    tracking = stealth.tracking_root(paths.space_for(ws))
    (here / "spec-journal.md").write_text(f"{MARK}\n")
    _track(tracking, SAID)
    (here / "spec-journal.md").unlink()
    (here / "spec.md").write_text("# s\n")
    _track(tracking, SAID)
    return root, ws, tracking, here.relative_to(tracking).as_posix()


def _track(tracking: Path, message: str) -> None:
    git(tracking, "add", "-A")
    base.tick()
    git(tracking, "commit", "-q", "--allow-empty", "-m", message)
    git(tracking, "push", "-q", "origin", "HEAD:main")


def _everything(repo: Path, ref: str) -> str:
    """The content of every object that *ref* reaches, commits with their dates and words too."""
    listed = git(repo, "rev-list", "--objects", ref).splitlines()
    names = "".join(f"{line.split()[0]}\n" for line in listed)
    out = subprocess.run(
        ["git", "cat-file", "--batch"], cwd=repo, input=names.encode(), check=True,
        capture_output=True,
    ).stdout  # fmt: skip
    return out.decode("utf-8", "replace")


def test_a_run_takes_only_what_its_tracking_repository_holds_now(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, ws, tracking, top = _stealth_run(tmp_path, monkeypatch)
    origin = base._origin(root)
    old = git(origin, "rev-parse", "fr").strip()
    (run,) = layout_for(ws).held("run")
    files = {p: git(tracking, "show", f"HEAD:{top}/{p}")
             for p in clean._paths(tracking, "HEAD", f"{top}/")}  # fmt: skip
    assert MARK in _everything(tracking, "HEAD")  # what must not come out is there to find
    base._run(ws, "quiet", run=run)

    out = _everything(origin, "fr")
    assert MARK not in out and SAID not in out
    below = f"features/{top.partition('features/')[2]}"
    assert {p: git(origin, "show", f"fr:{below}/{p}") for p in files} == files
    assert git(origin, "rev-list", "--count", f"{old}..fr", "--", below).strip() == "1"
    # its date is the branch's, which the product shows; none of the tracking repository's
    dates = set(git(origin, "log", "--format=%ct %at", f"{old}..fr").split())
    private = set(git(tracking, "log", "--format=%ct", "--", top).split())
    assert dates == {git(ws, "log", "-1", "--format=%ct", "HEAD").strip()}
    assert not dates & private
    who = git(origin, "log", "--format=%an %ae", f"{old}..fr").splitlines()
    assert set(who) != set(git(tracking, "log", "--format=%an %ae").splitlines())


def _merged_run(root: Path, ws: Path, tracking: Path) -> str:
    git(ws, "push", "-q", "origin", "feat/s")
    git(root, "fetch", "-q", "origin")
    base.tick()
    git(root, "merge", "-q", "--no-ff", "-m", "Merge feat/s", "origin/feat/s")
    git(root, "push", "-q", "origin", "HEAD:main")
    git(root, "fetch", "-q", "origin")
    return git(root, "rev-parse", "HEAD").strip()


def test_a_run_that_merged_freezes_with_the_files_it_merged_with(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, ws, tracking, _top = _stealth_run(tmp_path, monkeypatch)
    merge = _merged_run(root, ws, tracking)
    (run,) = layout_for(ws).held("run")
    base._run(ws, "quiet", run=run)
    stealth.reset_caches()
    layout = layout_for(root)
    (found,) = [f for f in merged_features(layout, root).features if f.sha == merge]
    sha, why = layout.frozen_commit(found, "spec")
    assert sha is not None, why
    assert MARK not in _everything(base._origin(root), "fr")


@pytest.mark.parametrize("what", ["changed after", "recorded after"])
def test_a_merged_run_that_needs_its_history_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, what: str
) -> None:
    """Its files changed after the merge, so its tip is not what merged; or what was recorded
    after the merge is read by when it was recorded. Neither is told without the history."""
    root, ws, tracking, top = _stealth_run(tmp_path, monkeypatch)
    _merged_run(root, ws, tracking)
    rel = "spec.md" if what == "changed after" else "after-merge/acceptance.yaml"
    (tracking / top / rel).parent.mkdir(exist_ok=True)
    text = "# later\n" if what == "changed after" else base._fragment("2026-01-01-s", [], [])
    (tracking / top / rel).write_text(text)
    _track(tracking, "later")
    before = _refs(root)
    (run,) = layout_for(ws).held("run")
    with pytest.raises(SettingsError, match=f"(?s)merged.*{rel}.*history") as refused:
        base._run(ws, "quiet", run=run)
    assert "nothing was" in str(refused.value)
    assert _refs(root) == before


@pytest.mark.parametrize(
    ("edit", "says"),
    [
        (clean._drop("spec.md"), r"spec\.md: it is not the same"),
        (clean._put("spec.md", "# other\n"), r"spec\.md: it is not the same"),
        (clean._put("plans/s/01.yaml", "x: 1\n"), r"plans/s/01\.yaml: it is not the same"),
    ],
    ids=["lost", "changed", "added"],
)
def test_the_one_step_of_a_run_is_checked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, edit: Any, says: str
) -> None:
    root, ws, _tracking, top = _stealth_run(tmp_path, monkeypatch)
    below = f"features/{top.partition('features/')[2]}"
    base.break_copy(monkeypatch, lambda at: edit(at / below), "of_run")
    before = _refs(root)
    (run,) = layout_for(ws).held("run")
    with pytest.raises(move.MoveError, match=says):
        base._run(ws, "quiet", run=run)
    assert _refs(root) == before


def test_a_copy_that_brings_an_earlier_version_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The tip is right, and a commit before it holds what the tip does not: the check asks every
    commit that would be pushed."""
    from fr.placement import move_write

    root, ws, _tracking, top = _stealth_run(tmp_path, monkeypatch)
    below = f"features/{top.partition('features/')[2]}"
    real = move_write.of_run

    def replayed(place: Any, *args: Any, **kw: Any) -> Any:
        made = real(place, *args, **kw)
        tree = move_git._tree(place.repo, made.sha)
        data = move_git._blobs(place.repo, [b for _, b in tree.values()])
        whole = {p: (mode, data[b]) for p, (mode, b) in tree.items()}
        early = move_git._commit_tree(
            place.repo, place.tip, [], {f"{below}/spec.md": ("100644", MARK.encode())}, "x", None
        )
        sha = move_git._commit_tree(place.repo, early, [], whole, "x", None)
        return move_write.Written(sha)

    monkeypatch.setattr(move_write, "of_run", replayed)
    before = _refs(root)
    (run,) = layout_for(ws).held("run")
    with pytest.raises(move.MoveError, match=r"spec\.md.*earlier"):
        base._run(ws, "quiet", run=run)
    assert _refs(root) == before


@pytest.mark.parametrize("answer", ["public", None, "private"], ids=str)
def test_a_branch_is_not_carried_to_a_tracking_repository_more_people_can_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, answer: str | None
) -> None:
    """`fr placement migrate-branch` under stealth asks at its push, as the move does."""
    _root, ws, bare = _stealth(tmp_path, monkeypatch)
    base._write(ws, f"{paths.KIND_DIRS['spec']}/2026-01-01-a-design.md", "# carried\n")
    git(ws, "add", "-A")
    git(ws, "commit", "-qm", "docs: x")
    before = git(bare, "rev-parse", "main")
    real = drift._push_stealth

    def later(*args: Any) -> None:
        stealth.reset_caches()
        monkeypatch.setattr(
            stealth, "visibility", lambda repo, at=None: answer if repo == str(bare) else "private"
        )
        real(*args)

    monkeypatch.setattr(drift, "_push_stealth", later)
    said = "commits" if answer == "private" else "more visible|cannot read the visibility"
    with pytest.raises(SettingsError, match=said):  # its own refusal comes after the copy
        drift.migrate_branch(ws, emit=lambda _: None)
    assert (git(bare, "rev-parse", "main") != before) is (answer == "private")
