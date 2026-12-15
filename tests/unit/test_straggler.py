"""What an older fr wrote in the old layout after the branch was converted (spec
2026-12-12-fr-branch-layout R21): it is folded into the clean directories before the first
write, in one commit, or refused by name with nothing folded."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.placement import quiet as quietly
from fr.placement import stealth, straggler
from fr.placement.convert_run import ConvertError, convert
from fr.placement.modes import refuse_writing
from fr.placement.straggler import StragglerError, fold_in
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit import old_answers as world
from tests.unit.old_branch import DAY, FR, T0, git
from tests.unit.placement_product import Product, _home, _row, stealthy
from tests.unit.test_placement_convert_refuses import Repo, repo

__all__ = ["_home", "repo", "stealthy"]

OPEN, PLAN = "features/feat__open", f"{FR}/plans/2026-12-11-open"
CLEAN = "features/2026-12/open"
PROSE = f"{OPEN}/{PLAN}/_prose.md"
NEW = {
    "features/feat__new/OWNER": "feat/new\n",
    f"features/feat__new/{FR}/plans/2026-12-13-new/_prose.md": "# New\n",
    f"features/feat__new/{FR}/plans/2026-12-13-new/_meta.yaml": "spec: null\n",
}


@pytest.fixture(autouse=True)
def _today(_home: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Commits are dated after every merge of the fixture, as a straggler's are. They are the
    same in each test, so each has a place of its own for what is named after one."""
    (tmp_path / "t").mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path / "t"))
    for role in ("AUTHOR", "COMMITTER"):
        monkeypatch.setenv(f"GIT_{role}_DATE", f"{T0 + 12 * DAY} +0000")


def write(checkout: Path, files: dict[str, str | None], message: str = "an older fr's") -> str:
    """A commit of *files* in *checkout* (None: gone), as an older fr makes one."""
    for path, text in files.items():
        if text is None:
            (checkout / path).unlink()
            continue
        (checkout / path).parent.mkdir(parents=True, exist_ok=True)
        (checkout / path).write_text(text)
    git(checkout, "add", "-A")
    git(checkout, "commit", "-qm", message)
    return git(checkout, "rev-parse", "HEAD")


def converted_elsewhere(repo: Repo) -> str:
    """Another clone converts the branch; the tip after it."""
    other = repo.origin.parent / "other"
    if not other.exists():
        git(repo.origin.parent, "clone", "-q", str(repo.origin), str(other))
    convert(other, yes=True, emit=lambda _: None, now=world.NOW)
    return repo.tip()


def pushed(repo: Repo, files: dict[str, str | None]) -> str:
    """Another clone, whose older fr replayed onto the converted branch, pushes *files*."""
    work = repo.origin.parent / "older"
    if not work.exists():
        git(repo.origin.parent, "clone", "-q", "-b", "fr", str(repo.origin), str(work))
        for key, value in (("user.name", "another"), ("user.email", "another@example.com")):
            git(work, "config", key, value)
    git(work, "pull", "-q", "--ff-only")
    write(work, files)
    git(work, "push", "-q", "origin", "fr")
    return repo.tip()


def behind(repo: Repo) -> None:
    """The shared checkout is made at the branch as it is pushed now."""
    git(repo.product, "fetch", "-q", "origin", "fr:refs/remotes/origin/fr")
    quietly.ensure_worktree(repo.product)


def names(checkout: Path, rev: str = "HEAD") -> list[str]:
    return git(checkout, "ls-tree", "-r", "--name-only", rev).splitlines()


def old_in(checkout: Path) -> list[str]:
    return [n for n in names(checkout) if n.startswith(("features/feat__", "ledger/"))]


def feature(checkout: Path, at: str = CLEAN) -> dict[str, object]:
    loaded = yaml.safe_load((checkout / at / "feature.yaml").read_text())
    assert isinstance(loaded, dict)
    return loaded


# --- 1. what the older fr has not pushed ------------------------------------------------------


def test_unpushed_commits_with_a_pushed_head_are_folded_into_one(repo: Repo) -> None:
    """Every push of code changes `HEADS`, which is gone, so the older fr's replay stops."""
    quietly.ensure_worktree(repo.product)
    heads = f"{'9' * 40}\n"
    write(repo.shared, {f"{OPEN}/HEADS": heads})
    git(repo.shared, "push", "-q", "origin", "fr")
    write(repo.shared, {f"{OPEN}/HEADS": f"{heads}{'a' * 40}\n", PROSE: "# Edited\n"})
    write(repo.shared, NEW, "another session's")
    tip = converted_elsewhere(repo)
    said: list[str] = []
    assert fold_in(repo.product, emit=said.append)
    assert git(repo.shared, "show", "-s", "--format=%P").split() == [tip]  # one commit on it
    assert git(repo.shared, "symbolic-ref", "--short", "HEAD") == "fr"
    assert git(repo.shared, "status", "--porcelain") == "" and old_in(repo.shared) == []
    assert feature(repo.shared)["heads"] == [*heads.split(), "a" * 40]
    assert (repo.shared / f"{CLEAN}/plans/open/_prose.md").read_text() == "# Edited\n"
    (made,) = [n for n in names(repo.shared) if n.endswith("new/_prose.md")]
    assert (repo.shared / made).read_text() == "# New\n"
    assert feature(repo.shared, "features/2026-12/new")["branch"] == "feat/new"
    assert repo.tip() == tip, "only the next push sends it"
    assert OPEN in "\n".join(said) and "features/feat__new" in "\n".join(said)
    changed = git(repo.shared, "diff", "--name-only", tip, "HEAD").splitlines()
    assert {n.split("/")[2] for n in changed} == {"open", "new"}, "nothing else is touched"
    assert not fold_in(repo.product)


def test_its_commit_takes_the_repositorys_template(repo: Repo) -> None:
    """Unlike the conversion, which is the same commit on every machine."""
    at = repo.origin.parent / "config"
    git(repo.origin.parent, "clone", "-q", "-b", "fr-config", str(repo.origin), str(at))
    for key, value in (("user.name", "another"), ("user.email", "another@example.com")):
        git(at, "config", key, value)  # CI has no global identity to lend a fresh clone
    switch = (at / ".fr/settings.yaml").read_text()
    template = 'git:\n  commit:\n    without_issue: "[{scope}] {summary}"\n'
    write(at, {".fr/settings.yaml": switch + template})
    git(at, "push", "-q", "origin", "fr-config")
    git(repo.product, "fetch", "-q", "origin", "fr-config:refs/remotes/origin/fr-config")
    quietly.ensure_worktree(repo.product)
    write(repo.shared, NEW)
    converted_elsewhere(repo)
    assert fold_in(repo.product, emit=lambda _: None)
    message = git(repo.shared, "log", "-1", "--format=%B")
    assert message.startswith("[fr] fold in what an older fr wrote")
    assert "Old layout: features/feat__new" in message and "Fr-Commit: bookkeeping" in message


def test_a_writer_folds_before_it_writes(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Edited\n"})
    with pytest.raises(SettingsError, match="old layout"):  # nothing is converted yet
        refuse_writing(repo.product)
    converted_elsewhere(repo)
    refuse_writing(repo.product)
    assert (repo.shared / f"{CLEAN}/plans/open/_prose.md").read_text() == "# Edited\n"


def test_a_clone_that_is_only_behind_is_brought_up(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    tip = converted_elsewhere(repo)
    refuse_writing(repo.product)
    assert git(repo.shared, "rev-parse", "HEAD") == tip


def test_a_head_that_both_sides_pushed_keeps_both(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    heads = f"{'9' * 40}\n"
    write(repo.shared, {f"{OPEN}/HEADS": heads})
    git(repo.shared, "push", "-q", "origin", "fr")
    write(repo.shared, {f"{OPEN}/HEADS": f"{heads}{'a' * 40}\n"})
    converted_elsewhere(repo)
    said = yaml.safe_load(git(repo.origin, "show", f"fr:{CLEAN}/feature.yaml"))
    pushed(repo, {f"{CLEAN}/feature.yaml": yaml.safe_dump(
        {**said, "heads": [*said["heads"], "b" * 40]}, sort_keys=False)})  # fmt: skip
    assert fold_in(repo.product)
    assert feature(repo.shared)["heads"] == [*heads.split(), "b" * 40, "a" * 40]


def test_what_came_after_a_merge_goes_where_the_conversion_puts_it(repo: Repo) -> None:
    """feat/w has merged: what the older fr changes of its spec is late."""
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {f"features/feat__w/{FR}/specs/2026-12-03-w-design.md": "# W, later\n"})
    tip = converted_elsewhere(repo)
    assert fold_in(repo.product)
    changed = git(repo.shared, "diff", "--name-only", tip, "HEAD").splitlines()
    assert changed == ["features/2026-12/w/after-merge/late/spec.md"]
    assert (repo.shared / changed[0]).read_text() == "# W, later\n"
    assert (repo.shared / "features/2026-12/w/spec.md").read_text() == "# W\n"


# --- 2. what git carried into the clean file itself -------------------------------------------


def test_an_edit_git_carried_into_the_clean_file_needs_nothing(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# The one plan that says this\n\nAnd more.\n"})
    git(repo.shared, "push", "-q", "origin", "fr")
    write(repo.shared, {PROSE: (repo.shared / PROSE).read_text() + "\nMore.\n"})
    tip = converted_elsewhere(repo)
    git(repo.shared, "fetch", "-q", "origin", "fr")
    git(repo.shared, "rebase", "-q", "FETCH_HEAD")  # what the older fr does itself
    here = git(repo.shared, "rev-parse", "HEAD")
    assert old_in(repo.shared) == []
    assert not fold_in(repo.product)
    refuse_writing(repo.product)
    assert git(repo.shared, "rev-parse", "HEAD") == here and here != tip
    assert "More." in (repo.shared / f"{CLEAN}/plans/open/_prose.md").read_text()


def test_the_rest_of_a_replayed_commit_is_folded_on_top_of_it(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# The one plan that says this\n\nAnd more.\n"})
    git(repo.shared, "push", "-q", "origin", "fr")
    write(repo.shared, {PROSE: (repo.shared / PROSE).read_text() + "\nMore.\n", **NEW})
    converted_elsewhere(repo)
    git(repo.shared, "fetch", "-q", "origin", "fr")
    git(repo.shared, "rebase", "-q", "FETCH_HEAD")
    replayed = git(repo.shared, "rev-parse", "HEAD")
    assert old_in(repo.shared)
    assert fold_in(repo.product)
    assert git(repo.shared, "rev-parse", "HEAD^") == replayed and old_in(repo.shared) == []
    assert "More." in (repo.shared / f"{CLEAN}/plans/open/_prose.md").read_text()
    assert (repo.shared / "features/2026-12/new/plans/new/_prose.md").read_text() == "# New\n"


# --- 3. what did get pushed -------------------------------------------------------------------


def test_a_pushed_old_directory_is_named_and_folded(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A new file of a feature that has a clean directory, and a whole new feature."""
    converted_elsewhere(repo)
    behind(repo)
    extra = f"{OPEN}/{FR}/journals/debug/2026-12-13-flaky.md"
    tip = pushed(repo, {extra: "# Flaky\n", **NEW})
    git(repo.product, "fetch", "-q", "origin", "fr:refs/remotes/origin/fr")
    monkeypatch.chdir(repo.product)
    done = CliRunner().invoke(app, ["validate", "artifacts"])
    assert done.exit_code != 0
    assert OPEN in done.output and "features/feat__new" in done.output, done.output
    assert "fr placement convert" in done.output
    refuse_writing(repo.product)
    assert git(repo.shared, "rev-parse", "HEAD^") == tip and old_in(repo.shared) == []
    assert (repo.shared / f"{CLEAN}/debug/flaky.md").read_text() == "# Flaky\n"
    assert repo.tip() == git(repo.shared, "rev-parse", "HEAD"), "readers wait for it"
    assert feature(repo.shared, "features/2026-12/new")["branch"] == "feat/new"


def test_the_command_folds_a_pushed_old_directory_and_pushes_it(repo: Repo) -> None:
    converted_elsewhere(repo)
    tip = pushed(repo, NEW)
    said = repo.convert(yes=False)
    assert "features/feat__new" in said and "nothing was written" in said and repo.tip() == tip
    said = repo.convert()
    assert git(repo.origin, "rev-parse", "fr^") == tip
    assert not [n for n in names(repo.origin, "fr") if n.startswith("features/feat__")]
    assert "nothing to do" in repo.convert()


def test_the_command_folds_a_pushed_old_directory_whatever_is_landing(repo: Repo) -> None:
    """No reader answers from a branch in both layouts, so what lands waits for the fold."""
    converted_elsewhere(repo)
    behind(repo)
    pushed(repo, NEW)
    repo.convert(queue=lambda _: ["the merge queue holds wave 4"])
    assert not [n for n in names(repo.origin, "refs/heads/fr") if "feat__new" in n]


def test_the_command_folds_what_this_clone_still_has_to_push(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Edited\n"})
    tip = converted_elsewhere(repo)
    said = repo.convert()
    assert "nothing to do" in said and OPEN in said
    assert git(repo.shared, "rev-parse", "HEAD^") == tip == repo.tip()


def test_the_older_frs_own_claim_of_its_directory_is_no_change(repo: Repo) -> None:
    """Its branch's directory is gone, so it makes it again: the same owner, a new base, and
    the one head it pushed."""
    converted_elsewhere(repo)
    behind(repo)
    was = feature(repo.shared)
    tip = pushed(repo, {f"{OPEN}/OWNER": "feat/open\n", f"{OPEN}/BASE": f"{'c' * 40}\n",
                        f"{OPEN}/HEADS": f"{'a' * 40}\n"})  # fmt: skip
    assert fold_in(repo.product)
    now = feature(repo.shared)
    assert now == {**was, "base": "c" * 40, "heads": ["a" * 40]}  # it had neither
    assert git(repo.shared, "rev-parse", "HEAD^") == tip


def test_a_base_is_written_once(repo: Repo) -> None:
    converted_elsewhere(repo)
    behind(repo)
    was = feature(repo.shared, "features/2026-12/a")
    assert was["base"]
    tip = pushed(repo, {"features/feat__a/BASE": f"{'c' * 40}\n"})
    assert fold_in(repo.product)
    assert feature(repo.shared, "features/2026-12/a") == was and old_in(repo.shared) == []
    assert git(repo.shared, "rev-parse", "HEAD^") == tip


# --- a commit made there meanwhile ------------------------------------------------------------

LATER = {f"features/feat__later/{FR}/plans/2026-12-13-later/_prose.md": "# Later\n",
         f"features/feat__later/{FR}/plans/2026-12-13-later/_meta.yaml": "spec: null\n",
         "features/feat__later/OWNER": "feat/later\n"}  # fmt: skip


def unpushed(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, NEW)
    converted_elsewhere(repo)


def only_behind(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    converted_elsewhere(repo)


def behind_a_pushed_one(repo: Repo) -> None:
    converted_elsewhere(repo)
    behind(repo)
    pushed(repo, NEW)


def to_replay(repo: Repo) -> None:
    converted_elsewhere(repo)
    behind(repo)
    write(repo.shared, NEW)
    pushed(repo, {f"{CLEAN}/plans/open/more.md": "# More\n"})


@pytest.fixture
def meanwhile(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> Callable[..., list[str]]:
    """`git commit` in the shared checkout, by a session that takes no lock of fr's, while the
    fold is made: just before the checkout is moved."""
    made: list[str] = []

    def set_up(times: int = 1) -> list[str]:
        move = straggler._move

        def moved(*args: Any) -> None:
            if len(made) < times:
                text = {n: f"{t}{len(made)}\n" if n.endswith("prose.md") else t
                        for n, t in LATER.items()}  # fmt: skip
                made.append(write(repo.shared, dict(text), f"meanwhile {len(made)}"))
            move(*args)

        monkeypatch.setattr(straggler, "_move", moved)
        return made

    return set_up


@pytest.mark.parametrize("there", [unpushed, only_behind, behind_a_pushed_one, to_replay])
def test_a_commit_made_there_while_the_fold_is_made_is_folded_too(
    repo: Repo, there: Callable[[Repo], None], meanwhile: Callable[..., list[str]]
) -> None:
    there(repo)
    made = meanwhile()
    fold_in(repo.product, emit=lambda _: None)
    assert len(made) == 1
    assert (repo.shared / "features/2026-12/later/plans/later/_prose.md").read_text() == (
        "# Later\n0\n"
    )
    assert old_in(repo.shared) == [] and git(repo.shared, "status", "--porcelain") == ""


def test_commits_that_keep_coming_stop_the_fold_and_stay(
    repo: Repo, meanwhile: Callable[..., list[str]]
) -> None:
    unpushed(repo)
    made = meanwhile(99)
    with pytest.raises(StragglerError, match="commits keep being made in .*nothing was folded"
                       "|nothing was folded.*commits keep being made"):  # fmt: skip
        fold_in(repo.product)
    assert len(made) == straggler.ATTEMPTS
    assert git(repo.shared, "rev-parse", "fr") == made[-1]  # each on the branch, on the last
    assert git(repo.shared, "status", "--porcelain") == ""


def test_a_commit_that_lands_as_the_checkout_moves_is_kept(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One whose `git commit` was past the index when fr took it: both move HEAD only from the
    commit they know, so the second one to come does not. One that starts later is refused by
    git itself."""
    unpushed(repo)
    run, late, refused_by_git = straggler.run_git, [], []

    def at_the_last(cwd: Path, args: Sequence[str], *rest: Any) -> Any:
        if args[0] == "update-ref" and not late:
            (repo.shared / "other.txt").write_text("x\n")
            done = subprocess.run(["git", "add", "other.txt"], cwd=repo.shared,
                                  capture_output=True, text=True, check=False)  # fmt: skip
            refused_by_git.append(done.stderr)
            (repo.shared / "other.txt").unlink()
            index = {"GIT_INDEX_FILE": str(repo.origin.parent / "its-index")}
            head = git(repo.shared, "rev-parse", "HEAD")
            blob = git(repo.shared, "hash-object", "-w", "--stdin", stdin=b"# Edited\n")
            entry = f"100644,{blob},{PROSE}"
            for argv in (["read-tree", head], ["update-index", "--add", "--cacheinfo", entry]):
                subprocess.run(["git", *argv], cwd=repo.shared, check=True,
                               env=os.environ | index)  # fmt: skip
            tree = subprocess.check_output(["git", "write-tree"], cwd=repo.shared, text=True,
                                           env=os.environ | index).strip()  # fmt: skip
            late.append(git(repo.shared, "commit-tree", tree, "-p", head, "-m", "late"))
            git(repo.shared, "update-ref", "refs/heads/fr", late[0], head)
        return run(cwd, args, *rest)

    monkeypatch.setattr(straggler, "run_git", at_the_last)
    with pytest.raises(StragglerError, match="not committed"):
        fold_in(repo.product)  # its index is not here, so its file reads as changed
    assert "index.lock" in refused_by_git[0]
    assert git(repo.shared, "rev-parse", "fr") == late[0]
    git(repo.shared, "reset", "--hard", "-q")
    assert fold_in(repo.product, emit=lambda _: None)
    assert (repo.shared / f"{CLEAN}/plans/open/_prose.md").read_text() == "# Edited\n"
    assert (repo.shared / "features/2026-12/new/plans/new/_prose.md").read_text() == "# New\n"


def test_a_git_command_at_work_there_is_waited_for_by_hand(repo: Repo) -> None:
    unpushed(repo)
    lock = Path(git(repo.shared, "rev-parse", "--path-format=absolute", "--git-path", "index.lock"))
    lock.touch()
    assert "index.lock" in refused(repo, "another git command")
    assert lock.exists()
    lock.unlink()
    assert fold_in(repo.product, emit=lambda _: None) and not lock.exists()


def test_the_lock_of_the_git_command_that_comes_next_is_left_alone(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Once fr's own lock has become the index, the next `index.lock` is another command's."""
    unpushed(repo)
    replace, taken = Path.replace, []

    def then_another(self: Path, target: Path) -> Path:
        done = replace(self, target)
        if self.name == "index.lock":
            self.touch(exist_ok=False)
            taken.append(self)
        return done

    monkeypatch.setattr(Path, "replace", then_another)
    assert fold_in(repo.product, emit=lambda _: None)
    assert len(taken) == 1 and taken[0].exists()


# --- refused, and nothing is folded -------------------------------------------------------------


def refused(repo: Repo, match: str) -> str:
    before = git(repo.shared, "rev-parse", "HEAD"), git(repo.shared, "status", "--porcelain")
    with pytest.raises(StragglerError, match=match) as e:
        fold_in(repo.product)
    assert before == (git(repo.shared, "rev-parse", "HEAD"),
                      git(repo.shared, "status", "--porcelain"))  # fmt: skip
    assert "nothing was folded" in str(e.value)
    return str(e.value)


def test_a_file_both_sides_changed_is_refused_by_name(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Mine\n", **NEW})
    converted_elsewhere(repo)
    pushed(repo, {f"{CLEAN}/plans/open/_prose.md": "# Theirs\n"})
    said = refused(repo, "both sides changed")
    assert PROSE in said and f"{CLEAN}/plans/open/_prose.md" in said
    with pytest.raises(StragglerError):  # a writer is told the same, and writes nothing
        refuse_writing(repo.product)


def commands(said: str) -> list[str]:
    """The commands a refusal prints, each on a line of its own."""
    return [line.strip() for line in said.splitlines() if line.startswith("    ")]


def by_hand(repo: Repo, command: str) -> None:
    """One printed command, as the operator types it in the product's clone."""
    subprocess.run(["sh", "-ec", command], cwd=repo.product, check=True, capture_output=True)


@pytest.mark.parametrize("another", [False, True])
def test_the_steps_for_a_file_both_sides_changed_work_in_the_order_printed(
    repo: Repo, another: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The clean file is not in a checkout that is in the old layout still."""
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Mine\n", **(NEW if another else {})})
    converted_elsewhere(repo)
    pushed(repo, {f"{CLEAN}/plans/open/_prose.md": "# Theirs\n"})
    with pytest.raises(StragglerError) as e:
        refuse_writing(repo.product)
    room, keep, take_back, commit, again, put = commands(str(e.value))
    for command in (room, keep, take_back, commit):
        by_hand(repo, command)
    assert again == "fr placement convert --yes"
    monkeypatch.chdir(repo.product)
    done = CliRunner().invoke(app, again.split()[1:])
    assert done.exit_code == 0, done.output
    mine, clean = Path(keep.rsplit("> ", 1)[1]), repo.shared / f"{CLEAN}/plans/open/_prose.md"
    assert clean.read_text() == "# Theirs\n" and str(clean) in str(e.value)
    assert mine.parent.stat().st_mode & 0o777 == 0o700
    clean.write_text(clean.read_text() + mine.read_text())
    mine.unlink()
    by_hand(repo, put)
    refuse_writing(repo.product)
    assert git(repo.shared, "show", f"HEAD:{CLEAN}/plans/open/_prose.md") == "# Theirs\n# Mine"
    assert git(repo.shared, "status", "--porcelain") == "" and old_in(repo.shared) == []
    assert any(n.endswith("new/_prose.md") for n in names(repo.shared)) is another
    git(repo.shared, "push", "-q", "origin", "fr")  # a plain push is enough
    assert repo.tip() == git(repo.shared, "rev-parse", "HEAD")


@pytest.mark.parametrize("own", [False, True])
def test_the_steps_for_an_old_file_pushed_again_work_where_the_clean_one_is_not(
    repo: Repo, own: bool
) -> None:
    quietly.ensure_worktree(repo.product)
    if own:
        write(repo.shared, NEW)
    converted_elsewhere(repo)
    pushed(repo, {PROSE: "# From nothing\n"})
    with pytest.raises(StragglerError) as e:
        refuse_writing(repo.product)
    add, take, commit, push, done = commands(str(e.value))
    by_hand(repo, add)
    at = Path(add.split()[-2])
    assert (at / PROSE).read_text() == "# From nothing\n"
    (at / f"{CLEAN}/plans/open/_prose.md").write_text("# Put together\n")
    for command in (take, commit, push, done):
        by_hand(repo, command)
    assert not at.exists()
    refuse_writing(repo.product)
    assert (repo.shared / f"{CLEAN}/plans/open/_prose.md").read_text() == "# Put together\n"
    assert old_in(repo.shared) == []
    assert any(n.endswith("new/_prose.md") for n in names(repo.shared)) is own


def test_a_file_changed_here_and_pushed_otherwise_says_how_too(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Open\nmine\n"})
    converted_elsewhere(repo)
    was = git(repo.shared, "show", f"HEAD~1:{PROSE}")
    pushed(repo, {PROSE: f"{was}\ntheirs\n"})
    with pytest.raises(StragglerError) as e:
        refuse_writing(repo.product)
    room, keep, take_back, commit, again, put = commands(str(e.value))
    for command in (room, keep, take_back, commit):
        by_hand(repo, command)
    Path(keep.rsplit("> ", 1)[1]).unlink()
    refuse_writing(repo.product)
    assert (repo.shared / f"{CLEAN}/plans/open/_prose.md").read_text() == f"{was}\ntheirs\n"


@pytest.mark.parametrize("which", [True, False], ids=["mine", "pushed"])
def test_the_steps_keep_nothing_where_another_user_can_write(
    repo: Repo, which: bool, tmp_path: Path
) -> None:
    """A name that can be foretold, in a directory all can write to, may be there already: as a
    link to somewhere else. Printing them leaves nothing behind, however often."""
    quietly.ensure_worktree(repo.product)
    if which:
        write(repo.shared, {PROSE: "# Mine\n"})
    converted_elsewhere(repo)
    pushed(repo, {(f"{CLEAN}/plans/open/_prose.md" if which else PROSE): "# Theirs\n"})
    common = Path(git(repo.product, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    said = []
    for _ in range(2):
        with pytest.raises(StragglerError) as e:
            refuse_writing(repo.product)
        said.append(str(e.value))
    assert said[0] == said[1] and not (common / "fr-by-hand").exists()
    # The test's own paths may lie under /tmp (CI's temp root); no other /tmp path may appear.
    assert str(tmp_path / "t") not in said[0]
    assert "/tmp/" not in said[0].replace(str(tmp_path), "<test>")
    assert str(common / "fr-by-hand") in said[0]
    for command in commands(said[0])[: 2 if which else 1]:
        by_hand(repo, command)
    assert (common / "fr-by-hand").is_dir()
    for checkout in (repo.product, repo.shared):
        assert "fr-by-hand" not in git(checkout, "status", "--porcelain", "--ignored")


def _ref_in_where(monkeypatch: pytest.MonkeyPatch, ref: str) -> None:
    """The placement's ref, as the steps printed by hand read it, is *ref*: a branch name is
    the operator's (stealth's tracking branch), and git allows `$(...)` in one."""
    from fr.placement.convert_run import Place

    real = Place.ref.fget
    assert real is not None

    def told(self: Place) -> str:
        return ref if sys._getframe(1).f_code.co_name == "_where" else real(self)

    monkeypatch.setattr(Place, "ref", property(told))


def test_a_ref_in_the_steps_is_quoted_for_the_shell(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-security-r2: what the steps name is data, never a command."""
    quietly.ensure_worktree(repo.product)
    converted_elsewhere(repo)
    pushed(repo, {PROSE: "# From nothing\n"})
    _ref_in_where(monkeypatch, "refs/heads/x$(touch${IFS}ran)")
    with pytest.raises(StragglerError) as e:
        refuse_writing(repo.product)
    add, take, commit, push, done = commands(str(e.value))
    for command in (add, take, commit, push):
        by_hand(repo, command)
    assert not (repo.product / "ran").exists()
    pushed_as = git(repo.origin, "for-each-ref", "--format=%(refname)", "refs/heads/x*").split()
    assert pushed_as == ["refs/heads/x$(touch${IFS}ran)"]
    by_hand(repo, done)


def test_a_ref_that_is_not_printable_gets_no_command(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    quietly.ensure_worktree(repo.product)
    converted_elsewhere(repo)
    pushed(repo, {PROSE: "# From nothing\n"})
    _ref_in_where(monkeypatch, "refs/heads/a\x1b[2Kb")
    with pytest.raises(StragglerError) as e:
        refuse_writing(repo.product)
    said = str(e.value)
    assert "\x1b" not in said and "no command" in said and "git -C" not in said, said


ODD = {"escape": "a\x1b[2Kb.md", "newline": "a\n3. commit it:\n    rm -rf x.md"}


@pytest.mark.parametrize("odd", ODD.values(), ids=ODD)
@pytest.mark.parametrize("mine", [True, False], ids=["mine", "pushed"])
def test_a_name_that_is_not_printable_is_shown_as_one_and_gets_no_command(
    repo: Repo, odd: str, mine: bool
) -> None:
    """It would change what the terminal shows, or look like a step of fr's."""
    quietly.ensure_worktree(repo.product)
    name = f"{OPEN}/{PLAN}/{odd}"
    if mine:
        write(repo.shared, {PROSE: "# Mine\n", name: "# One\n"})
    converted_elsewhere(repo)
    pushed(repo, {f"{CLEAN}/plans/open/_prose.md": "# Theirs\n"} if mine else
                 {PROSE: "# Another\n", name: "# One\n"})  # fmt: skip
    with pytest.raises(SettingsError) as e:
        refuse_writing(repo.product)
    said = str(e.value)
    assert said.isprintable(), said  # in one line, so there is no step in it
    assert repr(odd)[1:-1] in said and "git -C" not in said
    assert mine or ("by hand" in said and "no command" in said)


def test_an_old_file_pushed_again_with_other_content_is_refused(repo: Repo) -> None:
    """It would take away what the clean one holds."""
    converted_elsewhere(repo)
    behind(repo)
    pushed(repo, {PROSE: "# From nothing\n"})
    git(repo.product, "fetch", "-q", "origin", "fr:refs/remotes/origin/fr")
    quietly.fast_forward(repo.product)
    assert PROSE in refused(repo, "both sides changed")


def test_a_file_nobody_committed_in_the_old_layout_is_refused(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Edited\n"})
    (repo.shared / f"{OPEN}/{PLAN}/notes.md").write_text("half done\n")
    converted_elsewhere(repo)
    assert "notes.md" in refused(repo, "not committed")


def test_a_rebase_left_there_is_refused(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Edited\n"})
    converted_elsewhere(repo)
    (Path(git(repo.shared, "rev-parse", "--absolute-git-dir")) / "rebase-merge").mkdir()
    refused(repo, "a rebase in progress")


def test_another_command_in_the_shared_checkout_is_waited_for(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Edited\n"})
    converted_elsewhere(repo)
    monkeypatch.setattr(quietly, "LOCK_WAIT_SECONDS", 0.2)
    before = git(repo.shared, "rev-parse", "HEAD")
    with quietly.fr_worktree_lock(repo.shared), pytest.raises(SettingsError, match="holds"):
        fold_in(repo.product)
    assert git(repo.shared, "rev-parse", "HEAD") == before


def test_an_unconverted_branch_is_left_alone(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Edited\n"})
    before = repo.state()
    assert not fold_in(repo.product)
    assert repo.state() == before


def test_offline_the_last_fetched_branch_decides(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    write(repo.shared, {PROSE: "# Edited\n"})
    converted_elsewhere(repo)
    git(repo.product, "fetch", "-q", "origin", "fr:refs/remotes/origin/fr")
    git(repo.product, "remote", "set-url", "origin", str(repo.origin.parent / "gone.git"))
    assert fold_in(repo.product)
    assert (repo.shared / f"{CLEAN}/plans/open/_prose.md").read_text() == "# Edited\n"


def test_a_fold_that_cannot_be_pushed_now_goes_with_the_next_push(repo: Repo) -> None:
    converted_elsewhere(repo)
    behind(repo)
    tip = pushed(repo, NEW)
    git(repo.product, "fetch", "-q", "origin", "fr:refs/remotes/origin/fr")
    git(repo.product, "remote", "set-url", "origin", str(repo.origin.parent / "gone.git"))
    refuse_writing(repo.product)  # this clone holds the fold, so it writes on
    assert git(repo.shared, "rev-parse", "HEAD^") == tip == repo.tip()
    assert old_in(repo.shared) == []


# --- stealth ------------------------------------------------------------------------------------


def test_under_stealth_the_same_happens_below_its_directory(stealthy: Product) -> None:
    stealthy.feature("a", rows=[_row("alpha-spins")])
    wt, base = stealthy.wt, stealthy.space.root.name
    other = wt.parent / "elsewhere"
    url = git(wt, "remote", "get-url", "origin")
    git(wt, "branch", "-q", "before")
    convert(stealthy.root, yes=True, emit=lambda _: None)
    tip = git(wt, "rev-parse", "HEAD")
    git(wt, "reset", "-q", "--hard", "before")  # as a clone whose older fr went on
    write(wt, {f"{base}/features/feat__a/{FR}/journals/debug/2026-12-13-f.md": "# F\n"})
    assert fold_in(stealthy.root)
    assert git(wt, "rev-parse", "HEAD^") == tip
    assert (wt / base / "features/2026-12/a/debug/f.md").read_text() == "# F\n"
    assert not other.exists() and url
    refuse_writing(stealthy.root)


def visible(monkeypatch: pytest.MonkeyPatch, tracking: str | None, target: str) -> None:
    """What the forge says of the tracking repository and of the target, asked afresh: an
    answer this process already has would pass without asking."""
    stealth.reset_caches()
    monkeypatch.setattr(
        stealth, "visibility", lambda repo, *_: tracking if "track" in repo else target
    )


@pytest.fixture
def left(stealthy: Product, tmp_path: Path) -> Product:
    """Under stealth: the branch is converted, an older fr pushed an old directory beside the
    clean ones, and this clone has a commit of its own that is not pushed."""
    stealthy.feature("a", rows=[_row("alpha-spins")])
    convert(stealthy.root, yes=True, emit=lambda _: None)
    base, older = stealthy.space.root.name, tmp_path / "older"
    git(tmp_path, "clone", "-q", git(stealthy.wt, "remote", "get-url", "origin"), str(older))
    for key, value in (("user.name", "another"), ("user.email", "another@example.com")):
        git(older, "config", key, value)
    write(older, {f"{base}/{path}": text for path, text in NEW.items()})
    git(older, "push", "-q", "origin", "HEAD")
    write(stealthy.wt, {f"{base}/features/2026-12/a/debug/own.md": "# Nobody has this yet\n"})
    git(stealthy.wt, "fetch", "-q", "origin")
    return stealthy


def remote_tip(product: Product) -> str:
    return git(product.wt, "ls-remote", "origin", "refs/heads/main").split()[0]


def test_under_stealth_a_pushed_old_directory_is_folded_and_pushed(
    left: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    visible(monkeypatch, "private", "public")
    before = remote_tip(left)
    assert fold_in(left.root)
    assert remote_tip(left) == git(left.wt, "rev-parse", "HEAD") != before
    files = names(left.wt, remote_tip(left))
    assert not [n for n in files if "/feat__" in n]
    assert [n for n in files if n.endswith("a/debug/own.md")], "this clone's own goes with it"


@pytest.mark.parametrize("by", [fold_in, refuse_writing])
@pytest.mark.parametrize("tracking", ["public", None], ids=["more visible", "unreadable"])
def test_under_stealth_a_fold_is_pushed_only_where_it_may_be_seen(
    left: Product, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    by: Callable[[Path], object], tracking: str | None,
) -> None:  # fmt: skip
    visible(monkeypatch, tracking, "private")
    before = remote_tip(left)
    by(left.root)
    assert remote_tip(left) == before
    assert "R24 privacy" in capsys.readouterr().err
    # the fold waits in this clone, and whatever sends it later asks first
    head = git(left.wt, "rev-parse", "HEAD")
    assert head != before
    ref, _ = stealth.marker_tracking(left.root) or pytest.fail("no stealth workspace")
    target = {"target_remote": stealth.origin_url(left.root), "target_root": left.root}
    mine = left.space.root / "features/2026-12/a/debug/more.md"
    mine.write_text("# More\n")
    for send in (
        lambda: stealth.push_pending(ref, left.wt, **target),
        lambda: stealth.commit_and_push(
            ref, left.wt, [mine], "chore(fr): more", stealth.plain_commit, **target),
        lambda: convert(left.root, yes=True, emit=lambda _: None),
    ):  # fmt: skip
        with pytest.raises(SettingsError, match="R24 privacy"):
            send()
    stealth.sync(left.wt, ref)  # a replay sends nothing
    assert remote_tip(left) == before and git(left.wt, "rev-parse", "HEAD") == head


def test_no_test_here_writes_outside_its_directory(repo: Repo, tmp_path: Path) -> None:
    for where in (repo.product,):
        url = subprocess.run(["git", "remote", "get-url", "--all", "origin"], cwd=where,
                             capture_output=True, text=True, check=True).stdout.strip()  # fmt: skip
        assert Path(url).is_relative_to(tmp_path) and os.path.isdir(url)
    with pytest.raises(ConvertError):
        git(repo.product, "remote", "set-url", "origin", str(tmp_path / "gone.git"))
        repo.convert()
