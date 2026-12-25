"""Claim writes against the fake GhClient (triage-claims §3.D; R2-R4, R8-R10, R17)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fr.labels import FR_IN_PROGRESS
from fr.triage import claim_writes as cw
from fr.triage.claims import Marker, parse_marker, render_marker

from tests.unit.fakes import FakeGhClient

REPO = "derio-net/widgets"
ME = "s-11111111"
OTHER = "s-22222222"
NOW = datetime(2026, 9, 26, 0, 0, tzinfo=UTC)
DAY = timedelta(hours=24)
TRUSTED = frozenset({"operator"})


@pytest.fixture
def gh() -> FakeGhClient:
    client = FakeGhClient()
    client.add_issue(REPO, 1)
    return client


def _foreign(
    gh: FakeGhClient,
    *,
    at: datetime,
    expires: datetime,
    cid: int = 1,
    author: str = "operator",
    signer: str = OTHER,
    number: int = 1,
) -> None:
    body = render_marker(
        Marker(signer=signer, batch="theirs", claimed=at, heartbeat=at, expires=expires)
    )
    gh.issue_comments.setdefault((REPO, number), []).append(
        {"author": author, "body": body, "created_at": at.isoformat(), "id": cid}
    )
    gh.issues[(REPO, number)].labels.add("fr:claimed")


def _markers(gh: FakeGhClient, number: int = 1) -> list[Marker]:
    out = []
    for c in gh.issue_comments.get((REPO, number), []):
        m = parse_marker(c["body"])
        if m is not None:
            out.append(m)
    return out


def _ops(gh: FakeGhClient) -> list[str]:
    return [name for name, _ in gh.calls if name not in ("list_issue_comments", "read_file")]


def _claim(gh: FakeGhClient, batch: str = "mine", number: int = 1) -> cw.Outcome:
    return cw.claim(gh, REPO, number, me=ME, batch=batch, expiry=DAY, now=NOW, trusted=TRUSTED)


def test_claim_adds_the_label_and_posts_one_marker(gh: FakeGhClient) -> None:
    out = _claim(gh)
    assert out == cw.Done("posted", 1001)
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels
    (m,) = _markers(gh)
    assert (m.signer, m.batch, m.expires, m.released) == (ME, "mine", NOW + DAY, None)
    assert _ops(gh) == ["ensure_labels", "edit_issue_labels", "comment_issue"]


def test_a_claim_on_an_issue_already_held_writes_nothing(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - 3 * DAY, expires=NOW - 2 * DAY)
    out = _claim(gh)
    assert isinstance(out, cw.Held) and out.claim.signer == OTHER
    assert _ops(gh) == []


def test_a_claim_racing_an_older_expired_foreign_marker_loses_and_withdraws(
    gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    post = gh.comment_issue

    def racing(repo: str, number: int, body: str) -> None:
        # The rival's (older, expired) marker lands between our read and our post.
        _foreign(gh, at=NOW - 3 * DAY, expires=NOW - 2 * DAY)
        post(repo, number, body)

    monkeypatch.setattr(gh, "comment_issue", racing)
    out = _claim(gh)
    assert isinstance(out, cw.Held) and out.claim.signer == OTHER
    theirs, mine = _markers(gh)
    assert theirs.released is None
    assert mine.signer == ME and mine.released is not None
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels


def test_an_untrusted_older_marker_never_wins(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - 3 * DAY, expires=NOW + DAY, author="stranger")
    out = _claim(gh)
    assert out == cw.Done("posted", 1001)
    assert _markers(gh)[1].released is None


def test_an_own_marker_naming_another_batch_is_rewritten_in_place(gh: FakeGhClient) -> None:
    _claim(gh, batch="old")
    gh.calls.clear()
    out = _claim(gh, batch="new")
    assert out == cw.Done("rewritten", 1001)
    (m,) = _markers(gh)
    assert m.batch == "new"
    assert "comment_issue" not in _ops(gh)


def test_refresh_edits_in_place(gh: FakeGhClient) -> None:
    _claim(gh)
    later = NOW + timedelta(hours=7)
    out = cw.refresh(gh, REPO, 1, me=ME, expiry=DAY, now=later, trusted=TRUSTED)
    assert out == cw.Done("refreshed", 1001)
    (m,) = _markers(gh)
    assert (m.claimed, m.heartbeat, m.expires) == (NOW, later, later + DAY)


def test_refresh_never_resurrects_a_marker_another_scope_took(gh: FakeGhClient) -> None:
    _claim(gh)
    # another scope took it: our marker released by them, theirs posted after
    (c,) = gh.issue_comments[(REPO, 1)]
    mine = parse_marker(c["body"])
    assert mine is not None
    c["body"] = render_marker(mine.model_copy(update={"released": NOW, "released_by": OTHER}))
    _foreign(gh, at=NOW + timedelta(hours=1), expires=NOW + 2 * DAY, cid=2000)
    gh.calls.clear()
    out = cw.refresh(gh, REPO, 1, me=ME, expiry=DAY, now=NOW + DAY, trusted=TRUSTED)
    assert isinstance(out, cw.Held) and out.claim.signer == OTHER
    assert _ops(gh) == []


@pytest.mark.parametrize("state", ["OPEN", "CLOSED"])
def test_release_edits_to_released_and_removes_the_label_when_none_remain(
    gh: FakeGhClient, state: str
) -> None:
    gh.issues[(REPO, 1)].state = state
    _claim(gh)
    out = cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED)
    assert out == cw.Done("released", 1001)
    (m,) = _markers(gh)
    assert m.released == NOW
    assert "fr:claimed" not in gh.issues[(REPO, 1)].labels


def test_release_keeps_the_label_while_an_expired_claim_remains(gh: FakeGhClient) -> None:
    _claim(gh)
    _foreign(gh, at=NOW + timedelta(minutes=1), expires=NOW - DAY, cid=2000)
    cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED)
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels


def test_take_refuses_a_live_claim(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - DAY, expires=NOW + DAY)
    with pytest.raises(cw.ClaimError, match="live"):
        cw.take(gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=TRUSTED)
    assert _ops(gh) == []


def test_take_releases_an_expired_claim_naming_the_taker_then_claims(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - 3 * DAY, expires=NOW - DAY)
    out = cw.take(gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=TRUSTED)
    assert out == cw.Done("posted", 1001)
    theirs, mine = _markers(gh)
    assert theirs.released == NOW and theirs.released_by == ME
    assert mine.signer == ME and mine.released is None


def test_take_refuses_when_no_other_scope_holds_the_issue(gh: FakeGhClient) -> None:
    with pytest.raises(cw.ClaimError, match="no other scope"):
        cw.take(gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=TRUSTED)


def test_an_own_marker_the_trusted_set_does_not_cover_is_refused(gh: FakeGhClient) -> None:
    with pytest.raises(cw.ClaimError, match="neither the viewer"):
        cw.claim(gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=frozenset())


def test_release_of_another_scopes_expired_claim_names_the_releaser(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - 3 * DAY, expires=NOW - DAY)
    out = cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, of=OTHER)
    assert out == cw.Done("released", 1)
    (m,) = _markers(gh)
    assert (m.released, m.released_by) == (NOW, ME)
    assert "fr:claimed" not in gh.issues[(REPO, 1)].labels


def test_release_of_another_scopes_live_claim_is_refused(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - DAY, expires=NOW + DAY)
    with pytest.raises(cw.ClaimError, match="live"):
        cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, of=OTHER)
    assert _ops(gh) == []


def test_refresh_due_only_skips_a_fresh_heartbeat(gh: FakeGhClient) -> None:
    _claim(gh)
    gh.calls.clear()
    later = NOW + timedelta(hours=1)
    out = cw.refresh(gh, REPO, 1, me=ME, expiry=DAY, now=later, trusted=TRUSTED, due_only=True)
    assert out == cw.Done("none") and _ops(gh) == []


def test_release_for_one_batch_never_releases_an_own_marker_naming_another(
    gh: FakeGhClient,
) -> None:
    """p1-r3: the marker was rewritten in place to a live batch; the old batch's
    release must leave it standing."""
    _claim(gh, batch="new")
    out = cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, batch="old")
    assert out == cw.Done("none")
    (m,) = _markers(gh)
    assert (m.batch, m.released) == ("new", None)
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels


def test_release_for_the_batch_its_marker_names_releases_it(gh: FakeGhClient) -> None:
    _claim(gh, batch="new")
    out = cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, batch="new")
    assert out == cw.Done("released", 1001)


# ------------------------------------------- label integrity (review p1-r5)


def test_release_restores_the_label_when_a_claim_lands_after_its_read(
    gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _claim(gh)
    edit = gh.edit_issue_labels

    def racing(repo: str, number: int, *, add: frozenset[str], remove: frozenset[str]) -> None:
        edit(repo, number, add=add, remove=remove)
        if remove:  # another scope's claim lands between our read and our label removal
            _foreign(gh, at=NOW + timedelta(minutes=1), expires=NOW + DAY, cid=2000)
            gh.issues[(REPO, 1)].labels.discard("fr:claimed")

    monkeypatch.setattr(gh, "edit_issue_labels", racing)
    out = cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED)
    assert out == cw.Done("released", 1001)
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels


def test_refresh_puts_back_a_missing_label(gh: FakeGhClient) -> None:
    _claim(gh)
    gh.issues[(REPO, 1)].labels.discard("fr:claimed")
    cw.refresh(gh, REPO, 1, me=ME, expiry=DAY, now=NOW + timedelta(hours=7), trusted=TRUSTED)
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels


def test_an_in_place_rewrite_puts_back_a_missing_label(gh: FakeGhClient) -> None:
    _claim(gh, batch="old")
    gh.issues[(REPO, 1)].labels.discard("fr:claimed")
    assert _claim(gh, batch="new") == cw.Done("rewritten", 1001)
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels


def test_a_refused_own_marker_leaves_no_orphan_label(gh: FakeGhClient) -> None:
    with pytest.raises(cw.ClaimError):
        cw.claim(gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=frozenset())
    assert "fr:claimed" not in gh.issues[(REPO, 1)].labels


def test_a_failed_marker_post_leaves_no_orphan_label(
    gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.fakes import FakeGhError

    def failing(repo: str, number: int, body: str) -> None:
        raise FakeGhError("HTTP 502")

    monkeypatch.setattr(gh, "comment_issue", failing)
    with pytest.raises(FakeGhError):
        _claim(gh)
    assert "fr:claimed" not in gh.issues[(REPO, 1)].labels


def test_a_failed_marker_post_keeps_the_label_another_claim_needs(
    gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.fakes import FakeGhError

    def failing(repo: str, number: int, body: str) -> None:
        _foreign(gh, at=NOW, expires=NOW + DAY, cid=2000)
        raise FakeGhError("HTTP 502")

    monkeypatch.setattr(gh, "comment_issue", failing)
    with pytest.raises(FakeGhError):
        _claim(gh)
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels


# ------------------------------------------- two writers, ours older (review p1-r9)


def test_two_near_simultaneous_writers_the_older_marker_wins_and_the_rival_withdraws(
    gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R4 from both sides: both scopes read an unclaimed issue, both post. Ours lands
    150 ms before theirs, so ours wins; the rival's own re-read sees it lose and it
    withdraws its marker. The label stays: our claim stands."""
    ours_at = NOW + timedelta(milliseconds=100)
    theirs_at = NOW + timedelta(milliseconds=250)
    gh.comment_created_at = ours_at.isoformat()
    post = gh.comment_issue

    def both_post(repo: str, number: int, body: str) -> None:
        post(repo, number, body)  # ours, id 1001
        # the rival read the issue unclaimed too, and its marker lands just after ours
        rival = Marker(signer=OTHER, batch="theirs", claimed=NOW, heartbeat=NOW, expires=NOW + DAY)
        gh.issue_comments[(repo, number)].append(
            {
                "association": "MEMBER",
                "author": "peer-host",
                "body": render_marker(rival),
                "created_at": theirs_at.isoformat(),
                "id": 1002,
            }
        )

    monkeypatch.setattr(gh, "comment_issue", both_post)
    assert _claim(gh) == cw.Done("posted", 1001)
    # the rival's post-write re-read: R4 says ours is older, so it withdraws its own
    rival_out = cw.claim(
        gh, REPO, 1, me=OTHER, batch="theirs", expiry=DAY, now=NOW, trusted=TRUSTED
    )
    assert isinstance(rival_out, cw.Held) and rival_out.claim.signer == ME
    mine, theirs = _markers(gh)
    assert (mine.signer, mine.released) == (ME, None)
    assert theirs.signer == OTHER and theirs.released is not None
    assert "fr:claimed" in gh.issues[(REPO, 1)].labels
    assert isinstance(
        cw.refresh(gh, REPO, 1, me=OTHER, expiry=DAY, now=NOW, trusted=TRUSTED), cw.Held
    )


# gh#1123: the operator's override for a claim whose holder stopped refreshing (stale, R8).
HOUR = timedelta(hours=1)


def test_take_stale_refuses_a_fresh_claim(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - HOUR, expires=NOW + 23 * HOUR)
    with pytest.raises(cw.ClaimError, match="fresh"):
        cw.take(
            gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=TRUSTED, allow="stale"
        )
    assert _ops(gh) == []


def test_take_stale_takes_a_live_stale_claim_and_says_so(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - 10 * HOUR, expires=NOW + 14 * HOUR)
    with pytest.raises(cw.ClaimError, match="live"):
        cw.take(gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=TRUSTED)
    cw.take(gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=TRUSTED, allow="stale")
    theirs, mine = _markers(gh)
    assert (theirs.released, theirs.released_by) == (NOW, ME)
    assert mine.signer == ME
    body = gh.issue_comments[(REPO, 1)][0]["body"]
    assert "stale" in body and "expired" not in body


def test_release_stale_of_another_scope(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - 10 * HOUR, expires=NOW + 14 * HOUR)
    cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, of=OTHER, allow="stale")
    (m,) = _markers(gh)
    assert (m.released, m.released_by) == (NOW, ME)


def test_release_any_retires_a_fresh_claim_and_says_the_operator_did(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - HOUR, expires=NOW + 23 * HOUR)
    cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, of=OTHER, allow="any")
    assert _markers(gh)[0].released == NOW
    assert "retired by the operator" in gh.issue_comments[(REPO, 1)][0]["body"]


def test_the_label_a_release_will_remove_is_pinned() -> None:
    assert FR_IN_PROGRESS.name == "fr:in-progress"


# ------------------------------------------- R1: fr:in-progress follows the release


def _in_progress(gh: FakeGhClient) -> None:
    gh.issues[(REPO, 1)].labels.add("fr:in-progress")


def test_release_with_unlabel_removes_both_labels_in_one_edit(gh: FakeGhClient) -> None:
    _claim(gh)
    _in_progress(gh)
    cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, unlabel=True)
    assert not {"fr:claimed", "fr:in-progress"} & gh.issues[(REPO, 1)].labels
    removals = [c for n, c in gh.calls if n == "edit_issue_labels" and c["remove"]]
    assert [c["remove"] for c in removals] == [frozenset({"fr:claimed", "fr:in-progress"})]


def test_unlabel_removes_neither_label_while_another_scopes_claim_stands(
    gh: FakeGhClient,
) -> None:
    _claim(gh)
    _foreign(gh, at=NOW + timedelta(minutes=1), expires=NOW + DAY, cid=2000)
    _in_progress(gh)
    cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, unlabel=True)
    assert {"fr:claimed", "fr:in-progress"} <= gh.issues[(REPO, 1)].labels


def test_release_without_unlabel_leaves_fr_in_progress(gh: FakeGhClient) -> None:
    _claim(gh)
    _in_progress(gh)
    cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED)
    labels = gh.issues[(REPO, 1)].labels
    assert "fr:claimed" not in labels and "fr:in-progress" in labels


def test_a_racing_claim_gets_both_removed_labels_back(
    gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _claim(gh)
    _in_progress(gh)
    edit = gh.edit_issue_labels

    def racing(repo: str, number: int, *, add: frozenset[str], remove: frozenset[str]) -> None:
        edit(repo, number, add=add, remove=remove)
        if remove:
            _foreign(gh, at=NOW + timedelta(minutes=1), expires=NOW + DAY, cid=2000)
            gh.issues[(REPO, 1)].labels.discard("fr:claimed")

    monkeypatch.setattr(gh, "edit_issue_labels", racing)
    gh.repo_labels.setdefault(REPO, set()).update({"fr:claimed", "fr:in-progress"})
    cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, unlabel=True)
    assert {"fr:claimed", "fr:in-progress"} <= gh.issues[(REPO, 1)].labels


def test_a_race_restores_only_labels_that_were_present_in_one_edit(
    gh: FakeGhClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _claim(gh)  # fr:claimed, no fr:in-progress
    edit = gh.edit_issue_labels

    def racing(repo: str, number: int, *, add: frozenset[str], remove: frozenset[str]) -> None:
        edit(repo, number, add=add, remove=remove)
        if remove:
            _foreign(gh, at=NOW + timedelta(minutes=1), expires=NOW + DAY, cid=2000)
            gh.issues[(REPO, 1)].labels.discard("fr:claimed")

    monkeypatch.setattr(gh, "edit_issue_labels", racing)
    gh.repo_labels.setdefault(REPO, set()).update({"fr:claimed", "fr:in-progress"})
    gh.calls.clear()
    cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED, unlabel=True)
    adds = [c["add"] for n, c in gh.calls if n == "edit_issue_labels" and c["add"]]
    assert adds == [frozenset({"fr:claimed"})]
    assert "fr:in-progress" not in gh.issues[(REPO, 1)].labels


# ------------------------------------------- post-merge truth R1-R3: settle_closed


def _own_marker(gh: FakeGhClient, *, cid: int = 1500, number: int = 1) -> None:
    body = render_marker(
        Marker(signer=ME, batch="mine", claimed=NOW, heartbeat=NOW, expires=NOW + DAY)
    )
    gh.issue_comments.setdefault((REPO, number), []).append(
        {"author": "operator", "body": body, "created_at": NOW.isoformat(), "id": cid}
    )


def _closed_issue(gh: FakeGhClient, *labels: str) -> None:
    gh.issues[(REPO, 1)].state = "CLOSED"
    gh.issues[(REPO, 1)].labels.update(labels)


def _settle(gh: FakeGhClient) -> cw.Outcome:
    return cw.settle_closed(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED)


def test_settle_closed_releases_own_marker_and_removes_both_labels_in_one_edit(
    gh: FakeGhClient,
) -> None:
    _own_marker(gh)
    _closed_issue(gh, "fr:claimed", "fr:in-progress")
    out = _settle(gh)
    assert out == cw.Done("released", 1500)
    (m,) = _markers(gh)
    assert m.released == NOW
    assert not {"fr:claimed", "fr:in-progress"} & gh.issues[(REPO, 1)].labels
    removals = [c for n, c in gh.calls if n == "edit_issue_labels" and c["remove"]]
    assert [c["remove"] for c in removals] == [frozenset({"fr:claimed", "fr:in-progress"})]


def test_settle_closed_without_any_marker_removes_both_labels(gh: FakeGhClient) -> None:
    _closed_issue(gh, "fr:claimed", "fr:in-progress")
    assert _settle(gh) == cw.Done("unlabelled")
    assert not {"fr:claimed", "fr:in-progress"} & gh.issues[(REPO, 1)].labels


def test_settle_closed_leaves_a_reopened_issue_alone(gh: FakeGhClient) -> None:
    _own_marker(gh)
    gh.issues[(REPO, 1)].labels.update({"fr:claimed", "fr:in-progress"})
    assert _settle(gh) == cw.Done("none")
    assert _ops(gh) == []
    assert _markers(gh)[0].released is None


def test_settle_closed_leaves_an_issue_a_foreign_trusted_claim_holds(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - DAY, expires=NOW + DAY)
    _closed_issue(gh, "fr:claimed", "fr:in-progress")
    assert _settle(gh) == cw.Done("none")
    assert {"fr:claimed", "fr:in-progress"} <= gh.issues[(REPO, 1)].labels
    assert _ops(gh) == []


def test_settle_closed_ignores_untrusted_markers(gh: FakeGhClient) -> None:
    _foreign(gh, at=NOW - DAY, expires=NOW + DAY, author="stranger")
    _closed_issue(gh, "fr:claimed")
    assert _settle(gh) == cw.Done("unlabelled")
    assert "fr:claimed" not in gh.issues[(REPO, 1)].labels


def _count_views(gh: FakeGhClient) -> list[int]:
    views: list[int] = []
    real = gh.view_issue

    def counting(repo: str, number: int) -> dict[str, object]:
        views.append(number)
        return real(repo, number)

    gh.view_issue = counting  # type: ignore[method-assign]
    return views


def test_settle_closed_views_the_issue_once_and_edits_labels_once(gh: FakeGhClient) -> None:
    """p1-r2: the labels come from the first read, the restore re-read is `_read`'s."""
    _own_marker(gh)
    _closed_issue(gh, "fr:claimed", "fr:in-progress")
    views = _count_views(gh)
    _settle(gh)
    assert len(views) == 1
    assert [n for n, _ in gh.calls].count("edit_issue_labels") == 1


def test_settle_closed_with_no_release_label_edits_no_label_and_still_releases(
    gh: FakeGhClient,
) -> None:
    _own_marker(gh)
    _closed_issue(gh)
    views = _count_views(gh)
    assert _settle(gh) == cw.Done("released", 1500)
    assert _markers(gh)[0].released == NOW
    assert "edit_issue_labels" not in [n for n, _ in gh.calls]
    assert len(views) == 1


# --- R9 (amended), p3-r2: a claim is a label and a marker comment, so both kinds gate it ---


@pytest.mark.parametrize("kind", ["labels", "comments"])
def test_p3_r2_a_repo_with_labels_or_comments_off_takes_no_claim_write(
    gh: FakeGhClient, kind: str
) -> None:
    gh.remote_tree[(REPO, ".fr/settings.yaml")] = f"forge:\n  {kind}: 'off'\n"
    for call in (
        lambda: cw.claim(gh, REPO, 1, me=ME, batch="b1", expiry=DAY, now=NOW, trusted=TRUSTED),
        lambda: cw.refresh(gh, REPO, 1, me=ME, expiry=DAY, now=NOW, trusted=TRUSTED),
        lambda: cw.release(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED),
        lambda: cw.settle_closed(gh, REPO, 1, me=ME, now=NOW, trusted=TRUSTED),
        lambda: cw.take(gh, REPO, 1, me=ME, batch="b1", expiry=DAY, now=NOW, trusted=TRUSTED),
    ):
        with pytest.raises(cw.ClaimError, match=f"forge.{kind}: off"):
            call()
    assert gh.attempted_mutations == 0


def test_p3_r2_an_unreadable_policy_refuses_the_claim(gh: FakeGhClient) -> None:
    from tests.unit.fakes import FakeGhError

    def broken(repo: str, path: str) -> str:
        raise FakeGhError("HTTP 502: bad gateway")

    gh.read_file = broken  # type: ignore[method-assign]
    with pytest.raises(cw.ClaimError, match="cannot read .fr/settings.yaml"):
        cw.claim(gh, REPO, 1, me=ME, batch="b1", expiry=DAY, now=NOW, trusted=TRUSTED)
    assert gh.attempted_mutations == 0


def test_p3_r2_an_absent_policy_is_the_defaults(gh: FakeGhClient) -> None:
    out = cw.claim(gh, REPO, 1, me=ME, batch="b1", expiry=DAY, now=NOW, trusted=TRUSTED)
    assert out == cw.Done("posted", out.comment_id)  # type: ignore[union-attr]
    assert ("read_file", {"repo": REPO, "path": ".fr/settings.yaml"}) in gh.calls


# --- 2026-12-batch-forge-writes R1: a claim follows its command's policy ---


def _writers(gh: FakeGhClient, policy: object) -> list:
    kw = {"me": ME, "now": NOW, "trusted": TRUSTED, "policy": policy}
    return [
        lambda: cw.claim(gh, REPO, 1, batch="b1", expiry=DAY, **kw),
        lambda: cw.refresh(gh, REPO, 1, expiry=DAY, **kw),
        lambda: cw.release(gh, REPO, 1, **kw),
        lambda: cw.settle_closed(gh, REPO, 1, **kw),
        lambda: cw.take(gh, REPO, 1, batch="b1", expiry=DAY, **kw),
    ]


@pytest.mark.parametrize("kind", ["labels", "comments"])
def test_a_given_policy_that_forbids_claims_writes_nothing_and_reads_no_settings(
    gh: FakeGhClient, kind: str
) -> None:
    from fr.settings.model import Forge
    from fr.settings.remote import RepoPolicy

    policy = RepoPolicy(Forge.model_validate({kind: "off"}))
    for call in _writers(gh, policy):
        with pytest.raises(cw.ClaimError, match=f"forge.{kind}: off"):
            call()
    assert gh.attempted_mutations == 0
    assert not [c for c in gh.calls if c[0] == "read_file"]


def test_a_given_reason_refuses_every_claim_write_with_it(gh: FakeGhClient) -> None:
    for call in _writers(gh, "its forge policy is unknown: boom"):
        with pytest.raises(cw.ClaimError, match="its forge policy is unknown: boom"):
            call()
    assert gh.attempted_mutations == 0
    assert not [c for c in gh.calls if c[0] == "read_file"]


def test_a_given_policy_that_allows_claims_wins_over_the_forge_s(gh: FakeGhClient) -> None:
    from fr.settings.model import Forge
    from fr.settings.remote import RepoPolicy

    gh.remote_tree[(REPO, ".fr/settings.yaml")] = "forge:\n  comments: 'off'\n"
    out = cw.claim(
        gh, REPO, 1, me=ME, batch="b1", expiry=DAY, now=NOW, trusted=TRUSTED,
        policy=RepoPolicy(Forge()),
    )  # fmt: skip
    assert out == cw.Done("posted", out.comment_id)  # type: ignore[union-attr]
    assert not [c for c in gh.calls if c[0] == "read_file"]


def test_a_take_claims_under_the_policy_it_was_given(gh: FakeGhClient) -> None:
    """The claim that follows the release reads no second policy, which could refuse it and
    leave the issue with no claim at all."""
    from fr.settings.model import Forge
    from fr.settings.remote import RepoPolicy

    _foreign(gh, at=NOW - 3 * DAY, expires=NOW - DAY)
    gh.remote_tree[(REPO, ".fr/settings.yaml")] = "forge:\n  comments: 'off'\n"
    out = cw.take(
        gh, REPO, 1, me=ME, batch="mine", expiry=DAY, now=NOW, trusted=TRUSTED,
        policy=RepoPolicy(Forge()),
    )  # fmt: skip
    assert out == cw.Done("posted", 1001)


def test_no_given_policy_reads_it_through_the_client(gh: FakeGhClient) -> None:
    gh.remote_tree[(REPO, ".fr/settings.yaml")] = "forge:\n  comments: 'off'\n"
    for call in _writers(gh, None):
        with pytest.raises(cw.ClaimError, match="forge.comments: off"):
            call()
    assert ("read_file", {"repo": REPO, "path": ".fr/settings.yaml"}) in gh.calls
