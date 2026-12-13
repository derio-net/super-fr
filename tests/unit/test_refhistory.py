"""One read of a history answers what git answers path by path (gh#2024).

`RefHistory` replays `git log -- <path>` and `Ancestry` replays `git merge-base
--is-ancestor`, so git is the oracle here: random histories with merges that bring a change,
drop one or agree on one, commits of equal and of backward dates, deletions and second roots.
"""

from __future__ import annotations

import random
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from fr.artifacts.view import ViewUnreachable, _ls, _ls_each
from fr.placement.refhistory import Ancestry, commit_times, history

from tests.unit.settings_repo import git

FRAGS = "docs/acceptance/features"
ENTRIES = ("a", "ab", "b", "c d")
FILES = [f"{e}/{f}" for e in ENTRIES for f in ("OWNER", f"{FRAGS}/x.yaml", f"{FRAGS}/y.yaml")]
TOPS = ("features", "target/ledger")
EPOCH = 1_750_000_000


def _repo(tmp_path: Path, seed: int, size: int = 45) -> tuple[Path, str, list[str]]:
    """(a repository, its tip, every commit) with a random history, written in one go."""
    rnd = random.Random(seed)
    repo = tmp_path / f"r{seed}"
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    trees: list[dict[str, str]] = []
    out: list[str] = []
    for n in range(size):
        tips = list(range(max(0, n - 5), n))
        parents = rnd.sample(tips, min(len(tips), rnd.choice([1, 1, 1, 2, 2, 3])))
        if n and rnd.random() < 0.05:
            parents = []  # a second root
        tree = dict(trees[rnd.choice(parents)]) if parents else {}
        for _ in range(rnd.choice([0, 0, 1, 2])):
            path = f"{rnd.choice(TOPS)}/{rnd.choice(FILES)}"
            if path in tree and rnd.random() < 0.4:
                del tree[path]
            else:
                tree[path] = str(rnd.randrange(3))  # few texts: branches often agree
        trees.append(tree)
        when = EPOCH + n * 10 + rnd.choice([0, 0, -10, -45, 300])
        out += [f"commit refs/heads/main\nmark :{n + 1}\ncommitter x <x@example.com> {when} +0000"]
        out += ["data 1\nm"]
        out += [f"{'from' if i == 0 else 'merge'} :{p + 1}" for i, p in enumerate(parents)]
        if not parents:
            out[-2] = out[-2].replace("commit refs/heads/main", f"commit refs/heads/root{n}")
        out += ["deleteall"]
        out += [f'M 100644 inline "{p}"\ndata {len(t)}\n{t}' for p, t in tree.items()]
    marks = repo / "marks"
    argv = ["git", "-C", str(repo), "fast-import", "--quiet", f"--export-marks={marks}"]
    subprocess.run(argv, input="\n".join(out) + "\n", text=True, check=True)
    by_mark = dict(line.split() for line in marks.read_text().splitlines())
    shas = [by_mark[f":{n + 1}"] for n in range(size)]
    return repo, shas[-1], shas


def _git_log(repo: Path, *args: str) -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    for line in git(repo, "log", "--format=commit %H", *args).splitlines():
        if line.startswith("commit "):
            out.append((line.removeprefix("commit "), []))
        elif line:
            out[-1][1].append(line)
    return out


@pytest.mark.parametrize("seed", range(12))
def test_a_path_is_shown_by_the_commits_git_log_shows(tmp_path: Path, seed: int) -> None:
    repo, tip, _ = _repo(tmp_path, seed)
    assert int(git(repo, "rev-list", "--merges", "--count", tip)) > 0
    read = history(repo, tip)
    for top in TOPS:
        for entry in ENTRIES:
            for below in ("", FRAGS):
                path = f"{top}/{entry}/{below}".rstrip("/") + ("/" if below else "")
                want = _git_log(repo, "--no-renames", "--name-only", tip, "--", path)
                got = [(c.sha, names) for c, names in read.shown(top, entry, below)]
                assert got == want, path
            for when in (EPOCH - 1, EPOCH + 100, EPOCH + 200, EPOCH + 290, EPOCH + 900):
                want_one = _git_log(repo, "-1", f"--before={when}", tip, "--", f"{top}/{entry}")
                assert read.last(top, entry, when) == (want_one[0][0] if want_one else None)


@pytest.mark.parametrize("seed", range(12))
def test_ancestry_is_gits(tmp_path: Path, seed: int) -> None:
    repo, tip, shas = _repo(tmp_path, seed, size=24)
    read = Ancestry.read(repo, tip)
    held = {s for s in shas if _ancestor(repo, s, tip)}
    assert set(read.entered) == held
    line = git(repo, "rev-list", "--first-parent", "--reverse", tip).split()
    assert read.line == line and read.index == {s: i for i, s in enumerate(line)}
    beside = replace(read, beside=Ancestry.beyond(repo, tip, set(shas) - held))
    assert set(beside.beside) >= set(shas) - held
    for a in shas:
        if a in held:
            first = next(i for i, c in enumerate(line) if _ancestor(repo, a, c))
            assert read.entered[a] == first
        for b in random.Random(seed).sample(shas, 8):
            assert read.contains(a, b) is (_ancestor(repo, a, b) if b in held else None)
            assert beside.contains(a, b) is _ancestor(repo, a, b)


def _ancestor(repo: Path, a: str, b: str) -> bool:
    argv = ["git", "-C", str(repo), "merge-base", "--is-ancestor", a, b]
    return subprocess.run(argv, check=False).returncode == 0


@pytest.mark.parametrize("seed", range(4))
def test_many_directories_are_listed_as_one_is(tmp_path: Path, seed: int) -> None:
    repo, _, shas = _repo(tmp_path, seed)
    wants = [
        (sha, f"{top}/{entry}", below)
        for sha in shas[::4]
        for top in TOPS
        for entry in (*ENTRIES, "never")
        for below in (FRAGS, "docs", "OWNER", "")
    ]
    got = _ls_each(repo, wants)
    for sha, root, below in wants:
        assert got[sha, root, below] == _ls(repo, sha, f"{root}/{below}"), (root, below)


def test_a_commit_git_does_not_hold_is_a_refusal_and_never_an_empty_answer(tmp_path: Path) -> None:
    repo, tip, _ = _repo(tmp_path, 1)
    gone = "1" * 40
    for read in (history, Ancestry.read):
        with pytest.raises(ViewUnreachable):
            read(repo, gone)
    got = _ls_each(repo, [(gone, "features/a", FRAGS), (tip, "features/never", FRAGS)])
    assert isinstance(got[gone, "features/a", FRAGS], ViewUnreachable)
    assert got[tip, "features/never", FRAGS] == []
    when = int(git(repo, "log", "-1", "--format=%ct", tip))
    assert commit_times(repo, [gone, tip]) == {tip: when}


@pytest.mark.parametrize(
    "lost", ["features", "features/a", "features/a/docs", f"features/a/{FRAGS}"]
)
def test_a_tree_git_cannot_read_is_a_refusal_and_never_an_empty_answer(
    tmp_path: Path, lost: str
) -> None:
    """`cat-file` says `missing` of an absent path and of an unreadable tree alike."""
    repo = tmp_path / "r"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / "features/a" / FRAGS).mkdir(parents=True)
    (repo / "features/a" / FRAGS / "x.yaml").write_text("x")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "m")
    tip = git(repo, "rev-parse", "HEAD").strip()
    oid = git(repo, "rev-parse", f"HEAD:{lost}").strip()
    (repo / ".git/objects" / oid[:2] / oid[2:]).unlink()
    want = (tip, "features/a", FRAGS)
    with pytest.raises(ViewUnreachable):
        _ls(repo, tip, f"features/a/{FRAGS}")
    assert isinstance(_ls_each(repo, [want])[want], ViewUnreachable)


def test_a_shallow_clone_has_no_history_to_answer_from(tmp_path: Path) -> None:
    """The commit it is cut at would pass for the first one, and for the last before a merge."""
    from fr.placement import refhistory

    repo, tip, _ = _repo(tmp_path, 3)
    (repo / ".git" / "shallow").write_text(f"{tip}\n")
    refhistory.clear()
    with pytest.raises(refhistory.ShallowHistory, match=r"shallow clone.*--unshallow.*depth: 0"):
        history(repo, tip)
