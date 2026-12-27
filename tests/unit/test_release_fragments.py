"""`fr.release_fragments.place`: where `fr` stood for each PR a release reads, by the forge's
push log (spec 2026-12-batch-release-fragment-pin R1 to R3, R5)."""

from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fr.ghclient import HeadChange
from fr.placement.pushlog import PushLog, PushLogCutError, PushLogReadError
from fr.release_fragments import PlaceError, RepoGit, head_key, place

ZERO = "0" * 40
SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def _git(repo: Path, *args: str, when: str | None = None, who: str | None = None) -> str:
    env = {"GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when} if when else {}
    if who:
        env |= {"GIT_AUTHOR_NAME": who, "GIT_COMMITTER_NAME": who}
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", *args],
        cwd=repo, capture_output=True, text=True, check=True, env={**os.environ, **env},
    )  # fmt: skip
    return done.stdout.strip()


class Sandbox:
    """A clone with `fr` and `main`, and the push log of `fr` as the forge would record it."""

    def __init__(self, root: Path) -> None:
        self.root = root
        _git(root, "init", "-q", "-b", "main")
        _git(root, "config", "user.email", "t@example.com")
        _git(root, "config", "user.name", "t")
        _git(root, "commit", "-q", "--allow-empty", "-m", "root", when="2026-12-01T00:00:00Z")
        self.moves: list[HeadChange] = []  # newest first

    def fr(self, pushed: str, files: dict[str, str] | None = None, dated: str = "") -> str:
        """A commit on `fr`, pushed at *pushed* (its committer date *dated*, else the same)."""
        if _git(self.root, "branch", "--list", "fr"):
            _git(self.root, "checkout", "-q", "fr")
        else:
            _git(self.root, "checkout", "-q", "--orphan", "fr")
        for rel, text in (files or {"log": pushed}).items():
            (self.root / rel).parent.mkdir(parents=True, exist_ok=True)
            (self.root / rel).write_text(text)
        _git(self.root, "add", "-A")
        _git(self.root, "commit", "-q", "--allow-empty", "-m", "fr", when=dated or pushed)
        sha = _git(self.root, "rev-parse", "HEAD")
        before = self.moves[0].after if self.moves else ZERO
        self.moves.insert(0, HeadChange(pushed, before, sha, False))
        _git(self.root, "checkout", "-q", "main")
        return sha

    def main(self, subject: str, body: str = "", *, bot: bool = False) -> str:
        who = "github-actions[bot]" if bot else None
        message = subject + (f"\n\n{body}" if body else "")
        _git(self.root, "commit", "-q", "--allow-empty", "-m", message, who=who)
        return _git(self.root, "rev-parse", "HEAD")

    def log(self) -> PushLog:
        return PushLog(list(self.moves))

    def git(self) -> RepoGit:
        return RepoGit(self.root, "main")


@pytest.fixture
def box(tmp_path: Path) -> Sandbox:
    return Sandbox(tmp_path)


def _pr(number: int, merged: str, head: str = "feat/a", **extra: Any) -> dict[str, Any]:
    return {"number": number, "headRefName": head, "isCrossRepository": False,
            "mergedAt": merged, **extra}  # fmt: skip


def _place(box: Sandbox, prs: list[dict[str, Any]], cap: str, **kw: Any) -> list[dict[str, Any]]:
    heads = {p["headRefName"] for p in prs}
    earlier = kw.pop("earlier", {h: [] for h in heads})
    return place(prs, earlier, cap, kw.pop("log", None) or box.log(), box.git(), **kw)


def _three(box: Sandbox) -> tuple[str, str, str]:
    return (box.fr("2026-12-20T10:00:00Z"), box.fr("2026-12-20T11:00:00Z"),
            box.fr("2026-12-20T12:00:00Z"))  # fmt: skip


def test_the_commit_before_the_merge_is_read(box: Sandbox) -> None:
    one, two, three = _three(box)
    (got,) = _place(box, [_pr(1, "2026-12-20T11:30:00Z")], three)
    assert got["frCommit"] == two and "frPrevious" not in got
    # a push in the second of the merge is after it
    (got,) = _place(box, [_pr(1, "2026-12-20T11:00:00Z")], three)
    assert got["frCommit"] == one


def test_a_commit_after_the_cap_is_read_at_the_cap(box: Sandbox) -> None:
    _one, two, _three_ = _three(box)
    (got,) = _place(box, [_pr(1, "2026-12-20T12:30:00Z")], two)
    assert got["frCommit"] == two


def test_a_pr_merged_before_fr_existed_has_no_fragment(box: Sandbox) -> None:
    *_, three = _three(box)
    (got,) = _place(box, [_pr(1, "2026-12-20T09:00:00Z")], three)
    assert got["frCommit"] is None and "frPrevious" not in got


def test_a_commit_pushed_after_the_merge_with_an_earlier_date_changes_nothing(
    box: Sandbox,
) -> None:
    one = box.fr("2026-12-20T10:00:00Z")
    late = box.fr("2026-12-20T12:00:00Z", {"log": "late"}, dated="2026-12-20T10:30:00Z")
    (got,) = _place(box, [_pr(1, "2026-12-20T11:00:00Z")], late)
    assert got["frCommit"] == one


def _cut(moves: list[HeadChange], error: Exception) -> Iterator[HeadChange]:
    yield from moves
    raise error


def _refused(box: Sandbox, prs: list[dict[str, Any]], cap: str, **kw: Any) -> str:
    with pytest.raises(PlaceError) as caught:
        _place(box, prs, cap, **kw)
    assert caught.value.number == prs[-1]["number"]
    assert f"PR #{prs[-1]['number']}" in str(caught.value)
    return str(caught.value)


def test_each_cause_is_refused_naming_the_pr(box: Sandbox) -> None:
    one, two, three = _three(box)
    _git(box.root, "checkout", "-q", "-b", "elsewhere", one)
    _git(box.root, "commit", "-q", "--allow-empty", "-m", "x")
    stray = _git(box.root, "rev-parse", "HEAD")
    _git(box.root, "checkout", "-q", "main")
    pr = [_pr(7, "2026-12-20T11:30:00Z")]
    whys = [
        _refused(box, pr, three, log=PushLog(_cut([], PushLogReadError("HTTP 502")))),
        _refused(
            box,
            [_pr(7, "2026-12-20T10:30:00Z")],
            three,
            log=PushLog(_cut(box.moves[:2], PushLogCutError("cut"))),
        ),  # fmt: skip
        _refused(
            box,
            pr,
            three,
            log=PushLog(
                [box.moves[0], HeadChange("2026-12-20T11:00:00Z", one, stray, False), box.moves[2]]
            ),
        ),  # fmt: skip
        _refused(box, [_pr(7, "2026-12-20T12:30:00Z")], three, log=PushLog(box.moves[1:])),
        _refused(box, pr, stray),
        _refused(box, [_pr(7, "yesterday")], three),
    ]
    assert len(set(whys)) == len(whys), whys
    assert "HTTP 502" in whys[0]
    assert "final tag set by hand" in whys[1]  # the cut log names the way out
    assert "do not join up" in whys[2]
    assert "a later push may be missing" in whys[3]
    assert "no one line" in whys[4]
    assert "'yesterday'" in whys[5]
    assert two  # the answer a sound log gives


def test_the_previous_merge_from_the_same_head_is_placed(box: Sandbox) -> None:
    one, two, three = _three(box)
    earlier = {"feat/a": [_pr(3, "2026-12-20T10:30:00Z")]}
    (got,) = _place(box, [_pr(4, "2026-12-20T12:30:00Z")], three, earlier=earlier)
    assert got["frCommit"] == three and got["frPrevious"] == one
    # an earlier merge before fr existed: from nothing
    earlier = {"feat/a": [_pr(3, "2026-12-20T09:00:00Z")]}
    (got,) = _place(box, [_pr(4, "2026-12-20T12:30:00Z")], three, earlier=earlier)
    assert got["frPrevious"] is None
    # the newest earlier merge counts, and the merged PRs of the release are earlier ones too
    prs = [_pr(3, "2026-12-20T11:30:00Z"), _pr(4, "2026-12-20T12:30:00Z")]
    _first, got = _place(box, prs, three, earlier={"feat/a": [_pr(2, "2026-12-20T10:30:00Z")]})
    assert got["frPrevious"] == two
    assert two != one


def test_a_forks_head_is_another_head(box: Sandbox) -> None:
    *_, three = _three(box)
    fork = {"isCrossRepository": True, "headRepositoryOwner": {"login": "alice"}}
    earlier = {"feat/a": [_pr(3, "2026-12-20T10:30:00Z", **fork)]}
    (got,) = _place(box, [_pr(4, "2026-12-20T12:30:00Z")], three, earlier=earlier)
    assert "frPrevious" not in got
    (got,) = _place(box, [_pr(5, "2026-12-20T12:30:00Z", **fork)], three, earlier=earlier)
    assert "frPrevious" in got


def test_a_previous_merge_older_than_the_log_is_the_oldest_commit_it_knows(box: Sandbox) -> None:
    one, two, three = _three(box)
    cut = PushLog(_cut(box.moves[:2], PushLogCutError("cut")))
    earlier = {"feat/a": [_pr(3, "2026-12-20T10:30:00Z")]}
    (got,) = _place(box, [_pr(4, "2026-12-20T12:30:00Z")], three, earlier=earlier, log=cut)
    assert got["frCommit"] == three and got["frPrevious"] == one  # `before` of its oldest move
    assert two


def test_heads_not_read_are_refused(box: Sandbox) -> None:
    *_, three = _three(box)
    why = _refused(box, [_pr(4, "2026-12-20T12:30:00Z")], three, earlier={})
    assert "feat/a" in why


def test_the_log_is_read_no_further_back_than_the_prs_need(box: Sandbox) -> None:
    _three(box)
    pulled: list[HeadChange] = []

    def moves() -> Iterator[HeadChange]:
        for move in box.moves:
            pulled.append(move)
            yield move

    _place(box, [_pr(4, "2026-12-20T12:30:00Z")], box.moves[0].after, log=PushLog(moves()))
    assert pulled == box.moves[:1]


def test_a_slot_pr_is_read_at_the_cap(box: Sandbox) -> None:
    one, _two, three = _three(box)
    slot = _pr(9, "", head="feat/a")
    earlier = {"feat/a": [_pr(3, "2026-12-20T10:30:00Z")]}
    (got,) = _place(box, [slot], three, earlier=earlier, unlanded={9})
    assert got["frCommit"] == three and got["frPrevious"] == one


def test_a_pr_is_read_no_later_than_its_first_releases_fr_commit(box: Sandbox) -> None:
    _one, two, three = _three(box)
    landing = box.main("feat: a (#4)")
    box.main("release: v1.0.0-rc.1", f"fr-commit: {two}\nlast-final: v0.9.0", bot=True)
    box.main("release: v1.0.0-rc.2", f"fr-commit: {three}\nlast-final: v0.9.0", bot=True)
    # dated by its landing push, after the candidate read its fragment
    pr = _pr(4, "2026-12-20T12:30:00Z", landing=landing)
    (got,) = _place(box, [pr], three)
    assert got["frCommit"] == two
    # a commit titled like a release by someone else is no release commit
    other = box.main("feat: b (#5)")
    box.main("release: v1.0.0-rc.3", f"fr-commit: {two}", bot=False)
    (got,) = _place(box, [_pr(5, "2026-12-20T12:30:00Z", landing=other)], three)
    assert got["frCommit"] == three


def _changes() -> Any:
    sys.path.insert(0, str(SCRIPTS))
    spec = importlib.util.spec_from_file_location("changes_for_place", SCRIPTS / "changes.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["changes_for_place"] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize(
    "pr",
    [
        {"headRefName": "feat/a", "isCrossRepository": False},
        {"headRefName": "feat/a", "isCrossRepository": True,
         "headRepositoryOwner": {"login": "alice"}},
        {"headRefName": "feat/a", "isCrossRepository": True, "headRepositoryOwner": None},
        {"headRefName": "feat/a", "isCrossRepository": True,
         "headRepositoryOwner": {"login": "-bad"}},
        {"headRefName": "", "isCrossRepository": False},
        {"headRefName": "feat/a"},
    ],
)  # fmt: skip
def test_the_head_key_is_the_scripts_one(pr: dict[str, Any]) -> None:
    assert head_key(pr) == _changes().head_key(pr)
