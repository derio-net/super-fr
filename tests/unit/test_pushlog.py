"""`fr.placement.pushlog`: the commit a branch was at when a PR merged, from the forge's
push log, or why that cannot be told (spec 2026-12-batch-landing-evidence R3, R4, R11)."""

from __future__ import annotations

from collections.abc import Iterator

from fr.ghclient import HeadChange
from fr.placement.pushlog import At, PushLog, PushLogCutError, PushLogReadError, Untold

ZERO = "0" * 40
A, B, C, D = ("a" * 40, "b" * 40, "c" * 40, "d" * 40)

# newest first, as the forge gives them: created at 10:00, pushed at 11:00 and 12:00
LOG = [
    HeadChange("2026-12-20T12:00:00Z", B, C, False),
    HeadChange("2026-12-20T11:00:00Z", A, B, False),
    HeadChange("2026-12-20T10:00:00Z", ZERO, A, False),
]


def _untold(got: object, final: bool) -> str:
    assert isinstance(got, Untold), got
    assert got.final is final, got
    return got.why


def test_the_last_move_before_the_merge_answers() -> None:
    log = PushLog(LOG)
    assert log.at("2026-12-20T11:30:00Z", C) == At(B)
    assert log.at("2026-12-20T12:30:00Z", C) == At(C)
    assert log.at("2026-12-20T10:00:01Z", C) == At(A)
    # the same instant in another offset is the same time
    assert log.at("2026-12-20T12:30:00+01:00", C) == At(B)


def test_a_forced_push_after_the_answer_still_answers() -> None:
    forced = [HeadChange("2026-12-20T13:00:00Z", C, D, True), *LOG]
    assert PushLog(forced).at("2026-12-20T11:30:00Z", D) == At(B)


def _cut(moves: list[HeadChange], error: Exception) -> Iterator[HeadChange]:
    yield from moves
    raise error


def test_each_reason_has_its_own_sentence_and_finality() -> None:
    whys = [
        # the log ends before the merge
        _untold(PushLog(_cut(LOG[:2], PushLogCutError("cut"))).at("2026-12-20T10:30:00Z", C), True),
        # the branch was created after the merge
        _untold(PushLog(LOG).at("2026-12-20T09:00:00Z", C), True),
        # the branch was deleted when the PR merged (a creation after it ends the log, so
        # that case is a branch that did not exist)
        _untold(
            PushLog([HeadChange("2026-12-20T12:30:00Z", C, ZERO, False), *LOG]).at(
                "2026-12-20T12:45:00Z", C
            ),
            True,
        ),
        # a move at the very time of the merge
        _untold(PushLog(LOG).at("2026-12-20T11:00:00Z", C), True),
        # two neighbouring moves that do not join up
        _untold(
            PushLog([LOG[0], HeadChange("2026-12-20T11:00:00Z", A, D, False), LOG[2]]).at(
                "2026-12-20T11:30:00Z", C
            ),
            False,
        ),
        # the fetched tip is not among the moves from the answer on
        _untold(PushLog(LOG).at("2026-12-20T11:30:00Z", D), False),
        # a time that cannot be read
        _untold(PushLog(LOG).at("yesterday", C), False),
        # no merge time at all
        _untold(PushLog(LOG).at(None, C), False),
        # the log could not be read
        _untold(
            PushLog(_cut([], PushLogReadError("HTTP 502"))).at("2026-12-20T11:30:00Z", C), False
        ),
    ]
    assert len(set(whys)) == len(whys), whys
    assert "HTTP 502" in whys[-1]


def test_a_tip_older_than_the_answer_is_not_held() -> None:
    _untold(PushLog(LOG).at("2026-12-20T11:30:00Z", A), False)


def test_a_move_whose_time_cannot_be_read_tells_nothing() -> None:
    bad = [HeadChange("noon", B, C, False), *LOG[1:]]
    _untold(PushLog(bad).at("2026-12-20T11:30:00Z", C), False)


def test_a_cut_after_the_answer_does_not_matter() -> None:
    log = PushLog(_cut(LOG[:2], PushLogCutError("cut")))
    assert log.at("2026-12-20T11:30:00Z", C) == At(B)


def test_an_older_time_reads_further_and_a_newer_one_reads_nothing() -> None:
    pulled: list[HeadChange] = []

    def moves() -> Iterator[HeadChange]:
        for move in LOG:
            pulled.append(move)
            yield move

    log = PushLog(moves())
    assert log.at("2026-12-20T11:30:00Z", C) == At(B)
    assert pulled == LOG[:2]
    assert log.at("2026-12-20T12:30:00Z", C) == At(C)
    assert pulled == LOG[:2]  # a newer time reads nothing
    assert log.at("2026-12-20T10:30:00Z", C) == At(A)
    assert pulled == LOG  # one more move, nothing read twice


def test_a_cut_is_final_only_when_the_log_holds_the_fetched_tip() -> None:
    """p1-r7: an empty log, or one that lags behind the fetched tip, may yet be read whole."""
    _untold(PushLog(_cut([], PushLogCutError("no creation"))).at("2026-12-20T10:30:00Z", C), False)
    _untold(PushLog([]).at("2026-12-20T10:30:00Z", C), False)
    lagging = PushLog(_cut(LOG[1:2], PushLogCutError("cut")))
    _untold(lagging.at("2026-12-20T10:30:00Z", C), False)
    _untold(PushLog(_cut(LOG[:2], PushLogCutError("cut"))).at("2026-12-20T10:30:00Z", C), True)


def test_the_lagging_reason_names_no_sha_that_moves() -> None:
    """p1-r12: the once-only report is keyed on the reason, so it must not change as fr moves."""
    one = _untold(PushLog(LOG).at("2026-12-20T11:30:00Z", D), False)
    two = _untold(PushLog(LOG).at("2026-12-20T11:30:00Z", "e" * 40), False)
    assert one == two and D[:12] not in one


# `before`: the commit the branch was at just before a time (spec 2026-12-batch-release-fragment-pin
# R1, R2). A push at that very second is after it, and it needs no fetched tip.


def test_before_answers_the_newest_move_strictly_older() -> None:
    log = PushLog(LOG)
    assert log.before("2026-12-20T11:30:00Z") == At(B)
    assert log.before("2026-12-20T10:00:01Z") == At(A)
    # a push in the very second counts as later
    assert log.before("2026-12-20T11:00:00Z") == At(A)
    assert log.before("2026-12-20T12:00:00+01:00") == At(A)


def test_before_counts_several_pushes_in_the_second_as_later() -> None:
    same = [
        HeadChange("2026-12-20T11:00:00Z", D, C, False),
        HeadChange("2026-12-20T11:00:00Z", B, D, False),
        HeadChange("2026-12-20T10:00:00Z", ZERO, B, False),
    ]
    assert PushLog(same).before("2026-12-20T11:00:00Z") == At(B)


def test_before_says_when_the_answer_is_the_newest_move() -> None:
    log = PushLog(LOG)
    assert log.before("2026-12-20T12:30:00Z") == At(C, newest=True)
    older = log.before("2026-12-20T11:30:00Z")
    assert isinstance(older, At) and not older.newest


def test_before_needs_no_fetched_tip_and_at_is_unchanged() -> None:
    log = PushLog(LOG)
    assert log.before("2026-12-20T11:30:00Z") == At(B)
    assert log.at("2026-12-20T11:30:00Z", D) != At(B)  # at() still checks the tip
    assert log.at("2026-12-20T11:30:00Z", C) == At(B)


def test_before_says_the_branch_did_not_exist() -> None:
    for when in ("2026-12-20T09:00:00Z", "2026-12-20T10:00:00Z"):
        got = PushLog(LOG).before(when)
        assert isinstance(got, Untold) and got.absent and got.final, got


def test_before_names_the_oldest_commit_of_a_cut_log() -> None:
    got = PushLog(_cut(LOG[:2], PushLogCutError("cut"))).before("2026-12-20T10:30:00Z")
    assert isinstance(got, Untold) and not got.absent
    assert got.oldest == A  # the commit before the oldest move the log holds
    assert "does not reach back" in got.why


def test_before_has_a_sentence_for_each_reason() -> None:
    whys = [
        # the log is cut
        PushLog(_cut(LOG[:2], PushLogCutError("cut"))).before("2026-12-20T10:30:00Z"),
        # the branch did not exist
        PushLog(LOG).before("2026-12-20T09:00:00Z"),
        # a gap between two moves
        PushLog([LOG[0], HeadChange("2026-12-20T11:00:00Z", A, D, False), LOG[2]]).before(
            "2026-12-20T11:30:00Z"
        ),
        # a move whose time cannot be read
        PushLog([HeadChange("noon", B, C, False), *LOG[1:]]).before("2026-12-20T11:30:00Z"),
        # the branch was deleted
        PushLog([HeadChange("2026-12-20T12:30:00Z", C, ZERO, False), *LOG]).before(
            "2026-12-20T12:45:00Z"
        ),
        # the read failed
        PushLog(_cut([], PushLogReadError("HTTP 502"))).before("2026-12-20T11:30:00Z"),
        # a time that cannot be read
        PushLog(LOG).before("yesterday"),
    ]
    sentences = [w.why for w in whys if isinstance(w, Untold)]
    assert len(sentences) == len(whys), whys
    assert len(set(sentences)) == len(sentences), sentences
    assert all(not w.oldest for w in whys[1:] if isinstance(w, Untold)), whys


def test_before_and_at_share_one_read_of_the_log() -> None:
    pulled: list[HeadChange] = []

    def moves() -> Iterator[HeadChange]:
        for move in LOG:
            pulled.append(move)
            yield move

    log = PushLog(moves())
    assert log.before("2026-12-20T11:30:00Z") == At(B)
    assert pulled == LOG[:2]
    assert log.at("2026-12-20T11:30:00Z", C) == At(B)
    assert pulled == LOG[:2]
