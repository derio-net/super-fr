"""`fr placement convert` (spec 2026-12-12-fr-branch-layout R14, R16, R18, R23): it writes
nothing without `--yes`, one plain push with it, and refuses, moving no ref, while anything is
in the way."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from fr.cli import app
from fr.placement import convert_run
from fr.placement import quiet as quietly
from fr.placement.convert_run import ConvertError, convert
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit import old_answers as world
from tests.unit.old_branch import FR, git
from tests.unit.placement_product import Product, _home, _row, quiet, stealthy

__all__ = ["_home", "quiet", "stealthy"]

OLD = "features/feat__a/OWNER"
NEW = "features/2026-12/a/feature.yaml"


class Repo:
    """A product with its origin, whose branch `fr` is in the old layout."""

    def __init__(self, tmp: Path) -> None:
        self.product = tmp / "work"
        self.origin = tmp / "nowhere.git"
        self.said: list[str] = []
        world.world(self.product)
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.origin)], check=True)
        git(self.product, "push", "-q", "origin", "main",
            *(f"refs/remotes/origin/{b}:refs/heads/{b}" for b in ("fr", "fr-config")))  # fmt: skip
        for key, value in (("user.name", "someone"), ("user.email", "someone@example.com")):
            git(self.product, "config", key, value)

    def convert(self, yes: bool = True, queue: Callable[[Path], list[str]] | None = None) -> str:
        self.said = []
        convert(self.product, yes=yes, emit=self.said.append, queue=queue, now=world.NOW)
        return "\n".join(self.said)

    def tip(self) -> str:
        return git(self.origin, "rev-parse", "refs/heads/fr")

    def state(self) -> tuple[str, str, str]:
        """Every ref here and on the origin, and what the checkouts hold."""
        refs = [git(r, "for-each-ref", "--format=%(refname) %(objectname)")
                for r in (self.product, self.origin)]  # fmt: skip
        files = [git(w, "status", "--porcelain", "--untracked-files=all")
                 for w in (self.product, self.shared) if w.exists()]  # fmt: skip
        return (*refs, "\n".join(files))

    @property
    def shared(self) -> Path:
        return quietly.worktree_path(self.product)

    def elsewhere(self, path: str, text: str) -> str:
        """Someone else pushes *path* to `fr`; the tip after it."""
        work = self.origin.parent / "elsewhere"
        if not work.exists():
            git(self.origin.parent, "clone", "-q", "-b", "fr", str(self.origin), str(work))
            for key, value in (("user.name", "another"), ("user.email", "another@example.com")):
                git(work, "config", key, value)
        git(work, "pull", "-q", "--ff-only")
        (work / path).parent.mkdir(parents=True, exist_ok=True)
        (work / path).write_text(text)
        git(work, "add", "-A")
        git(work, "commit", "-qm", "another's")
        git(work, "push", "-q", "origin", "fr")
        return self.tip()


@pytest.fixture
def repo(tmp_path: Path) -> Repo:
    return Repo(tmp_path)


def test_without_yes_it_says_what_it_would_do_and_moves_no_ref(repo: Repo) -> None:
    repo.elsewhere(f"features/feat__open/{FR}/plans/2026-12-11-open/_prose.md", "# New\n")
    before = repo.state()  # this clone has not fetched what came meanwhile
    said = repo.convert(yes=False)
    assert repo.state() == before
    assert not repo.shared.exists()
    assert "5 features" in said and "nothing was written" in said
    assert "7 rows" in said and "open PRs not read" in said


def test_with_yes_it_pushes_one_merge_commit_whose_first_parent_is_the_old_tip(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    old = repo.tip()
    said = repo.convert()
    new = repo.tip()
    parents = git(repo.origin, "show", "-s", "--format=%P", new).split()
    assert parents[0] == old and len(parents) == 2
    assert git(repo.origin, "rev-list", "--count", "--first-parent", f"{old}..{new}") == "1"
    assert git(repo.product, "rev-parse", "refs/remotes/origin/fr") == new
    assert git(repo.shared, "rev-parse", "HEAD") == new  # every session here reads it at once
    assert (repo.shared / NEW).is_file() and not (repo.shared / OLD).exists()
    assert git(repo.shared, "status", "--porcelain") == ""
    assert "is converted" in said
    again = repo.convert()
    assert "nothing to do" in again and repo.tip() == new


def test_the_command_exits_2_and_names_why(repo: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(repo.product)
    quietly.ensure_worktree(repo.product)
    (repo.shared / "left.txt").write_text("x\n")
    before = repo.state()
    done = CliRunner().invoke(app, ["placement", "convert", "--yes"])
    assert done.exit_code == 2 and "left.txt" in done.output, done.output
    assert repo.state() == before
    (repo.shared / "left.txt").unlink()
    done = CliRunner().invoke(app, ["placement", "convert"])
    assert done.exit_code == 0 and "nothing was written" in done.output, done.output
    done = CliRunner().invoke(app, ["placement", "convert", "--yes"])
    assert done.exit_code == 0 and "is converted" in done.output, done.output


def uncommitted(repo: Repo) -> str:
    (repo.shared / OLD).write_text("feat/else\n")
    return OLD


def untracked(repo: Repo) -> str:
    (repo.shared / "features/feat__a/new file.md").write_text("x\n")
    return "new file.md"


def committed(repo: Repo) -> str:
    """A commit of another session: it is on the branch they share, in another's directory."""
    (repo.shared / "features/feat__open/HEADS").write_text("a" * 40 + "\n")
    git(repo.shared, "add", "-A")
    git(repo.shared, "commit", "-qm", "chore(fr): record the pushed head of feat/open")
    return "record the pushed head of feat/open"


def detached(repo: Repo) -> str:
    git(repo.shared, "checkout", "-q", "--detach")
    (repo.shared / "features/feat__open/x.md").write_text("x\n")
    git(repo.shared, "add", "-A")
    git(repo.shared, "commit", "-qm", "chore(fr): on no branch")
    return "on no branch"


def rebasing(repo: Repo) -> str:
    git_dir = git(repo.shared, "rev-parse", "--absolute-git-dir")
    (Path(git_dir) / "rebase-merge").mkdir()
    return "a rebase in progress"


@pytest.mark.parametrize("left", [uncommitted, untracked, committed, detached, rebasing])
def test_work_of_any_session_in_this_clone_is_in_the_way(
    repo: Repo, left: Callable[[Repo], str]
) -> None:
    quietly.ensure_worktree(repo.product)
    named = left(repo)
    before = repo.state()
    with pytest.raises(ConvertError, match="in the way"):
        repo.convert()
    assert any(line.startswith("in the way: ") and named in line for line in repo.said), repo.said
    assert repo.state() == before
    assert f"in the way: {''}" in repo.convert(yes=False)  # it says so, and what it would do
    assert "once nothing is in the way" in repo.said[-1] and repo.state() == before


def test_unpushed_commits_count_with_no_checkout_of_the_branch(repo: Repo) -> None:
    quietly.ensure_worktree(repo.product)
    named = committed(repo)
    git(repo.product, "worktree", "remove", "--force", str(repo.shared))
    with pytest.raises(ConvertError):
        repo.convert()
    assert any(named in line for line in repo.said)


def test_what_lands_or_closes_out_is_in_the_way(repo: Repo) -> None:
    before = repo.state()
    with pytest.raises(ConvertError, match="in the way"):
        repo.convert(queue=lambda _: ["batch b9's close-out is under way"])
    assert "in the way: batch b9's close-out is under way" in repo.said
    assert repo.state() == before


def test_what_starts_to_land_while_the_conversion_is_made_is_in_the_way(repo: Repo) -> None:
    """Making and comparing it takes minutes, and the queue goes on meanwhile."""
    quietly.ensure_worktree(repo.product)
    before, asked = repo.state(), []

    def queue(_: Path) -> list[str]:
        asked.append(any("compared with" in line for line in repo.said))
        return ["the merge queue holds wave 4"] if asked[-1] else []

    with pytest.raises(ConvertError, match="not converted.*holds wave 4"):
        repo.convert(queue=queue)
    assert asked == [False, True]
    assert repo.state() == before


ODD = ["a\x1b[2Kb.md", "a\nis converted: x.md"]


@pytest.mark.parametrize("odd", ODD, ids=["escape", "newline"])
def test_nothing_of_the_branch_changes_what_the_terminal_shows(repo: Repo, odd: str) -> None:
    """A file's name, a commit's subject and what the check says of a file: each in its line."""
    quietly.ensure_worktree(repo.product)
    repo.elsewhere(f"features/feat__open/{FR}/plans/2026-12-11-open/{odd}", "# New\n")
    repo.elsewhere(f"features/feat__open/{odd}", "# no place\n")
    (repo.shared / odd).write_text("x\n")
    git(repo.shared, "add", "-A")
    git(repo.shared, "commit", "-qm", "now \x1b[2K", "--", odd)
    (repo.shared / odd).write_text("y\n")
    for yes in (False, True):
        with pytest.raises(SettingsError) as e:
            repo.convert(yes=yes)
        assert all(line.isprintable() for line in repo.said), repo.said
        assert str(e.value).replace("\n", "").isprintable()
        assert "\nis converted" not in str(e.value)
    shown = "\n".join([*repo.said, str(e.value)])
    assert repr(odd)[1:-1] in shown and "now \\x1b[2K" in shown


HOLD = "fr-hold: open scope s-1 wave 3 opened 2026-12-13T09:00:00Z refreshed 2026-12-13T09:30:00Z"


def test_an_old_merge_queue_hold_on_the_origin_is_in_no_way(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gates-and-queue R28, R35: the queue keeps no hold, so a hold an older driver left is no
    sign that a wave is landing and is not read (the switch op deletes it)."""
    tree = git(repo.origin, "rev-parse", "refs/heads/main^{tree}")
    who = ("-c", "user.name=x", "-c", "user.email=x@example.com")
    sha = git(repo.origin, *who, "commit-tree", tree, "-m", HOLD)
    git(repo.origin, "update-ref", "refs/heads/fr-hold/queue", sha)
    before = repo.state()
    monkeypatch.chdir(repo.product)
    done = CliRunner().invoke(app, ["placement", "convert"])
    assert repo.state() == before
    assert done.exit_code == 0, done.output
    assert "in the way: " not in done.output and "hold" not in done.output
    from fr.triage import move_blockers

    assert not hasattr(move_blockers, "held")


def test_killed_before_its_push_it_leaves_the_branch_as_it_was(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    quietly.ensure_worktree(repo.product)
    before = repo.state()

    def killed(*_: object) -> bool:
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(convert_run, "_push", killed)
        with pytest.raises(KeyboardInterrupt):
            repo.convert()
    assert repo.state() == before
    assert "is converted" in repo.convert()  # the same command again


def test_killed_after_its_push_the_same_command_has_nothing_to_do(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    quietly.ensure_worktree(repo.product)

    def killed(*_: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as m:
        m.setattr(convert_run, "_catch_up", killed)
        with pytest.raises(KeyboardInterrupt):
            repo.convert()
    assert "nothing to do" in repo.convert()


def test_when_the_branch_moved_it_starts_again_from_the_new_tip(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = f"features/feat__open/{FR}/plans/2026-12-11-open/_prose.md"
    push, moved = convert_run._push, []

    def raced(place: convert_run.Place, sha: str, tip: str) -> bool:
        if not moved:
            moved.append(repo.elsewhere(path, "# Moved meanwhile\n"))
        return push(place, sha, tip)

    monkeypatch.setattr(convert_run, "_push", raced)
    assert "moved meanwhile; starting again" in repo.convert()
    assert git(repo.origin, "rev-parse", "fr^1") == moved[0]
    text = git(repo.origin, "show", "fr:features/2026-12/open/plans/open/_prose.md")
    assert text == "# Moved meanwhile"


def test_a_branch_that_never_stops_moving_is_refused(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(convert_run, "_push", lambda *_: False)
    monkeypatch.setattr(convert_run, "_made", lambda place, tip, *_: type("B", (), {"sha": tip}))
    before = repo.state()
    with pytest.raises(ConvertError, match="kept moving"):
        repo.convert()
    assert repo.state() == before


def test_a_push_the_remote_refuses_is_told_and_not_tried_again(repo: Repo) -> None:
    hook = repo.origin / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\necho no conversion today >&2\nexit 1\n")
    hook.chmod(0o755)
    before = repo.state()
    with pytest.raises(ConvertError, match="no conversion today"):
        repo.convert()
    assert repo.state() == before


def test_a_difference_is_named_and_nothing_is_pushed(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        "fr.placement.convert_check._Check._debts", lambda self: self.wrong("debt x: gone")
    )
    before = repo.state()
    for yes in (False, True):
        with pytest.raises(ConvertError, match="nothing was pushed"):
            repo.convert(yes=yes)
        assert "  NOT AS BEFORE: debt x: gone" in repo.said
    assert repo.state() == before


def test_a_merge_this_clone_does_not_hold_is_refused(repo: Repo) -> None:
    """`cannot tell` is no answer: what was there at that merge is not known."""
    path = f"{world.OWNED}/merged.yaml"
    was = git(repo.origin, "show", f"fr:{path}") + "\n"
    repo.elsewhere(path, f"{was}- merged: {'d' * 40}\n  head: {'d' * 40}\n")
    before = repo.state()
    with pytest.raises(ConvertError, match=r"does not hold 1 commit.*dddddddddddd.*git fetch"):
        repo.convert()
    assert repo.state() == before


def test_no_default_branch_to_ask_is_refused(repo: Repo) -> None:
    git(repo.product, "remote", "set-head", "origin", "--delete")
    for name in ("main",):
        git(repo.product, "update-ref", "-d", f"refs/remotes/origin/{name}")
    with pytest.raises(ConvertError, match="default"):
        repo.convert()


def test_the_open_pull_requests_are_listed(repo: Repo) -> None:
    git(repo.product, "config", "remote.origin.pushurl", str(repo.origin))
    git(repo.product, "config", f"url.{repo.origin}.insteadOf", "https://github.com/o/p")
    git(repo.product, "remote", "set-url", "origin", "https://github.com/o/p")
    said: list[str] = []
    convert(repo.product, yes=False, emit=said.append, now=world.NOW,
            forge=lambda slug: [f"{slug}-two", "feat/one"])  # fmt: skip
    assert any("2 open PR(s)" in line and "feat/one, o/p-two" in line for line in said)

    def down(_: str) -> list[str]:
        raise RuntimeError("the forge is down")

    said.clear()
    convert(repo.product, yes=False, emit=said.append, now=world.NOW, forge=down)
    assert any("could not be read (the forge is down)" in line for line in said)


def test_a_repository_with_no_placement_branch_is_refused(repo: Repo) -> None:
    git(repo.product, "update-ref", "-d", "refs/remotes/origin/fr-config")
    with pytest.raises(ConvertError, match="placement: repo"):
        repo.convert()


@pytest.fixture(params=["quiet", "stealthy"])
def placed(request: pytest.FixtureRequest) -> Product:
    """One merged and one open feature, under either placement."""
    product: Product = request.getfixturevalue(request.param)
    product.feature("a", rows=[_row("alpha-spins")])
    product.merge("a")
    product.feature("b", rows=[_row("beta-spins")])
    if product.space.placement == "stealth":
        (product.wt / "other-team").mkdir()
        (product.wt / "other-team/notes.md").write_text("not ours\n")
        product.wt_commit(product.wt / "other-team", "another target's")
    return product


def remote_of(product: Product) -> str:
    return git(product.wt, "ls-remote", product.fr_push[0], f"refs/heads/{product.fr_push[1]}")


def test_both_placements_are_converted_by_the_same_command(placed: Product) -> None:
    said: list[str] = []
    before = remote_of(placed).split()[0]
    convert(placed.root, yes=False, emit=lambda s: (print(s), said.append(s)))
    assert remote_of(placed).split()[0] == before and "nothing was written" in said[-1]
    convert(placed.root, yes=True, emit=lambda s: (print(s), said.append(s)))
    after = remote_of(placed).split()[0]
    assert git(placed.wt, "rev-parse", "HEAD") == after
    assert git(placed.wt, "rev-parse", "HEAD^1") == before
    files = git(placed.wt, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
    base = ""
    if placed.space.placement == "stealth":
        assert "other-team/notes.md" in files  # what is another's stays as it is
        base = placed.space.root.relative_to(placed.wt).as_posix() + "/"
    ours = [f.removeprefix(base) for f in files if f.startswith(f"{base}features/")]
    assert ours and all(re.match(r"features/\d{4}-\d\d/[ab]/|features/2026-01/alpha", f)
                        for f in ours), ours  # fmt: skip
    said.clear()
    convert(placed.root, yes=True, emit=lambda s: (print(s), said.append(s)))
    assert "nothing to do" in said[0]


def test_work_not_pushed_is_in_the_way_under_both_placements(placed: Product) -> None:
    (placed.feature_root("b") / "mine.md").write_text("x\n")
    placed.fr_commit("b", "chore(fr): not pushed", push=False)
    before = remote_of(placed)
    with pytest.raises(ConvertError, match="in the way"):
        convert(placed.root, yes=True, emit=lambda _: None)
    assert remote_of(placed) == before


def test_under_stealth_a_branch_more_visible_than_its_target_is_refused(
    stealthy: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.placement import stealth

    stealthy.feature("a", rows=[_row("alpha-spins")])
    stealth.reset_caches()
    seen = iter(["public", "private"])
    monkeypatch.setattr(stealth, "visibility", lambda *_: next(seen))
    before = remote_of(stealthy)
    with pytest.raises(SettingsError, match="privacy"):
        convert(stealthy.root, yes=True, emit=lambda _: None)
    assert remote_of(stealthy) == before


def test_under_stealth_a_race_is_lost_not_forced(
    stealthy: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    stealthy.feature("a", rows=[_row("alpha-spins")])
    push, tips = convert_run._push, []

    def raced(place: convert_run.Place, sha: str, tip: str) -> bool:
        if not tips:
            other = git(stealthy.wt, "commit-tree", f"{tip}^{{tree}}", "-p", tip, "-m", "another's")
            git(stealthy.wt, "push", "-q", "origin", f"{other}:refs/heads/main")
            tips.append(other)
        return push(place, sha, tip)

    monkeypatch.setattr(convert_run, "_push", raced)
    said: list[str] = []
    convert(stealthy.root, yes=True, emit=lambda s: (print(s), said.append(s)))
    assert any("moved meanwhile" in line for line in said)
    assert git(stealthy.wt, "rev-parse", "HEAD^1") == tips[0]


def test_a_shared_checkout_of_another_clone_is_refused_before_any_work(
    repo: Repo, tmp_path: Path
) -> None:
    """Two clones whose directories have one name share its path: tried on a real copy, the
    command pushed and then ended as a refusal."""
    other = tmp_path / "elsewhere" / repo.product.name
    other.parent.mkdir()
    git(tmp_path, "clone", "-q", str(repo.origin), str(other))
    quietly.ensure_worktree(other)
    before = repo.tip()
    with pytest.raises(SettingsError, match="another repository"):
        repo.convert()
    assert repo.tip() == before and repo.said == []


def test_a_push_that_landed_is_never_told_as_a_failure(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(_: object) -> None:
        raise SettingsError("the disk is full")

    monkeypatch.setattr(convert_run, "_catch_up", broken)
    said = repo.convert()
    assert f"{repo.tip()[:12]}" in said and "is converted" in said
    assert "the disk is full" in said and "next fr command" in said


def test_evidence_in_a_ledger_says_where_it_can_go(repo: Repo) -> None:
    """No fr writes one, and nothing recorded after a merge has a place for one: it is never
    guessed. Put where the message says, the branch converts."""
    ledger, own = (f"{top}/feat__a/docs/acceptance/evidence/x.md" for top in ("ledger", "features"))
    before = repo.elsewhere(ledger, "seen later\n")
    with pytest.raises(SettingsError) as refused:
        repo.convert()
    said = str(refused.value) + "\n".join(repo.said)
    assert ledger in said and f"move it to {own}" in said
    assert repo.tip() == before
    work = repo.origin.parent / "elsewhere"
    (work / own).parent.mkdir(parents=True, exist_ok=True)
    git(work, "mv", ledger, own)
    git(work, "commit", "-qm", "moved")
    git(work, "push", "-q", "origin", "fr")
    assert "is converted" in repo.convert()
    held = git(repo.origin, "ls-tree", "-r", "--name-only", "fr")
    assert [p for p in held.splitlines() if p.endswith("evidence/x.md")]


def test_a_remote_tip_this_clone_lacks_is_fetched_and_converted(
    repo: Repo, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p2-r1: the tip someone else pushed is asked of git, fetched by its id with no ref
    written, and asked again; the second question must see the object that arrived."""
    quietly.ensure_worktree(repo.product)
    theirs = repo.elsewhere(f"features/feat__open/{FR}/plans/2026-12-11-open/_prose.md", "# N\n")
    lacks = subprocess.run(["git", "-C", str(repo.product), "cat-file", "-e", theirs], check=False)
    assert lacks.returncode != 0
    monkeypatch.chdir(repo.product)
    done = CliRunner().invoke(app, ["placement", "convert", "--yes"])
    assert done.exit_code == 0, done.output
    assert "is converted" in done.output
    assert git(repo.origin, "rev-parse", "fr^1") == theirs
