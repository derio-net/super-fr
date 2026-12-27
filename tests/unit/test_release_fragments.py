"""`fr.release_fragments.place`: where `fr` stood for each PR a release reads, by the forge's
push log (spec 2026-12-batch-release-fragment-pin R1 to R3, R5)."""

from __future__ import annotations

import importlib.util
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fr.ghclient import HeadChange
from fr.placement.pushlog import PushLog, PushLogCutError, PushLogReadError
from fr.release_fragments import PlaceError, PlaceGitError, head_key, place

from tests.unit.release_fragments_support import Sandbox, run_git
from tests.unit.release_fragments_support import merged as _pr

pytestmark = pytest.mark.own_artifacts

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
_git = run_git


@pytest.fixture
def box(tmp_path: Path) -> Sandbox:
    return Sandbox(tmp_path)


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
    assert got["frPreviousCut"] is True  # so what is said of it is not that merge's fragment
    (got,) = _place(box, [_pr(4, "2026-12-20T12:30:00Z")], three, earlier=earlier)
    assert got["frPrevious"] == one and "frPreviousCut" not in got
    assert two


def test_a_page_handed_out_twice_is_no_cut_log(box: Sandbox) -> None:
    """Lens l-errors-r1: neither a previous merge at the oldest commit known, nor a merge the
    operator must tag past: the next read may tell both."""
    from fr.ghclient import branch_moves_of

    *_, three = _three(box)
    first, second = box.pages(per_page=1)[:2]

    def log() -> PushLog:
        answers = iter([first, second, {**second, "next": "c3"}])
        return PushLog(branch_moves_of(lambda _c: (lambda p: (p["entries"], p["next"]))(
            next(answers))))  # fmt: skip

    pr, earlier = _pr(4, "2026-12-20T12:30:00Z"), {"feat/a": [_pr(3, "2026-12-20T10:30:00Z")]}
    why = _refused(box, [pr], three, earlier=earlier, log=log())
    assert "previous merge from feat/a" in why and "page twice" in why
    why = _refused(box, [_pr(4, "2026-12-20T10:30:00Z")], three, log=log())
    assert "page twice" in why and "final tag set by hand" not in why


def test_a_git_read_that_fails_is_no_answer(box: Sandbox) -> None:
    """l-tests-r2: never "no release holds it", which drops the cap, nor "not before it"."""
    unknown, tip = "a" * 40, box.main("feat: a (#4)")
    with pytest.raises(PlaceGitError, match="release commits after aaaaaaaaaaaa"):
        box.git().first_release(unknown)
    with pytest.raises(PlaceGitError, match="whether aaaaaaaaaaaa is before"):
        box.git().is_ancestor(unknown, tip)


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


def test_a_previous_merge_at_a_lagging_logs_newest_move_is_refused(box: Sandbox) -> None:
    """Review p1-r5: the log lacks the push at 12:00, so the fragment of the merge at 12:30 would
    be read as changed since then and counted twice."""
    _one, two, three = _three(box)
    slot, lagging = _pr(9, ""), PushLog(box.moves[1:])
    earlier = {"feat/a": [_pr(3, "2026-12-20T12:30:00Z")]}
    why = _refused(box, [slot], three, earlier=earlier, unlanded={9}, log=lagging)
    assert "previous merge from feat/a" in why and "a later push may be missing" in why
    (got,) = _place(box, [slot], three, earlier=earlier, unlanded={9})
    assert got["frPrevious"] == three
    # the newest move is the release's commit, or after it: nothing before it is missing
    (got,) = _place(box, [slot], two, earlier=earlier, unlanded={9}, log=lagging)
    assert got["frPrevious"] == two
    (got,) = _place(box, [slot], two, earlier=earlier, unlanded={9})
    assert got["frPrevious"] == three


def test_a_pr_is_not_its_own_previous_merge(box: Sandbox) -> None:
    """A commit whose subject names an open PR puts it among the merged ones too."""
    *_, three = _three(box)
    prs = [_pr(9, "2026-12-20T11:30:00Z"), _pr(9, "")]
    got = _place(box, prs, three, unlanded={9})
    assert all("frPrevious" not in p for p in got)


# -- a landed PR the forge closed unmerged, dated by its landing commit (review p1-r6) ----------


def test_a_pr_dated_by_its_landing_is_read_where_its_release_read_it(box: Sandbox) -> None:
    one, two, three = _three(box)
    landing = box.main("feat: a (#4)")
    pr = _pr(4, "2026-12-20T10:59:58Z", landing=landing, landingDated=True)
    (got,) = _place(box, [pr], three)
    assert got["frCommit"] == one  # no release holds it yet: by its landing's date
    box.release("1.0.1", two, [3, 4])
    (got,) = _place(box, [pr], three)
    assert got["frCommit"] == two  # what the driver read, whatever its clock said
    (got,) = _place(box, [pr], one)
    assert got["frCommit"] == one  # never later than the release's own
    (got,) = _place(box, [{**pr, "landingDated": False}], three)
    assert got["frCommit"] == one  # the forge's time stands
    # the next PR from its head starts from there too
    later = _pr(5, "2026-12-20T12:30:00Z")
    got = _place(box, [pr, later], three)[1]
    assert got["frPrevious"] == two


@pytest.mark.parametrize("landed", [[], [5, 44], None], ids=["alone", "others", "not-said"])
def test_a_release_that_did_not_land_the_pr_places_it_by_its_landings_date(
    box: Sandbox, landed: list[int] | None
) -> None:
    """Review p1-r10: the first release that holds a PR read it by that date too, unless the PR
    was in its slot, which the release commit says."""
    one, two, three = _three(box)
    landing = box.main("feat: a (#4)")
    box.release("1.0.1", two, landed)
    pr = _pr(4, "2026-12-20T10:59:58Z", landing=landing, landingDated=True)
    (got,) = _place(box, [pr], three)
    assert got["frCommit"] == one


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
