"""P3.T1: close_gate_trackers (spec gate-backfill §H, R12)."""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest
from fr.gatebackfill import trackers as t
from fr.gatebackfill.close import CloseReport, held_keys, read_trackers
from fr.verification.labels import close_gate_trackers

from tests.unit.fakes import FakeGhClient, FakeGhError
from tests.unit.gatebackfill_fixtures import (
    ME,
    REPO,
    STRANGER,
    commit_at,
    git,
    make_repo,
    publish,
    row,
    write_matrix,
)

KEY = "row:r-live"


def _fake() -> FakeGhClient:
    fake = FakeGhClient()
    fake.comment_author = ME
    return fake


def _tracker(
    fake: FakeGhClient, n: int, key: str = KEY, gate: str = "tester", pr: int = 41
) -> None:
    fake.add_issue(REPO, n, labels={"fr:owed"}, body=t.tracker_body(key, "t", gate, pr))


def _closes(fake: FakeGhClient) -> list[int]:
    return [c[1]["number"] for c in fake.calls if c[0] == "close_issue"]


def test_gate_pass_leaves_owned_and_adopted_parents_open_without_instructions() -> None:
    from fr.issue_relations import QualifiedIssue

    fake = _fake()
    _tracker(fake, 1)
    fake.add_issue(REPO, 9, labels={"fr:owed"}, body="a human's issue")
    fake.comment_issue(REPO, 9, t.adopt_comment(KEY, "tester", 41))
    for n in (1, 9):
        fake.add_issue(REPO, 100 + n, parent=QualifiedIssue(REPO, n))
    before = fake.attempted_mutations
    report = close_gate_trackers(fake, REPO, 41, "tester", "ok")
    assert not report.closed and not report.adopt_commands
    assert fake.attempted_mutations == before
    assert all(any(f"#{n}" in msg for msg in report.errors) for n in (101, 109))


def test_it_closes_only_the_trackers_naming_this_pr_and_gate() -> None:
    fake = _fake()
    _tracker(fake, 1)
    _tracker(fake, 2, pr=42)
    _tracker(fake, 3, gate="ops-post")
    fake.add_issue(REPO, 4, labels={"fr:owed"}, body=t.tracker_body(KEY, "t", "tester", 41))
    fake.issue_authors[(REPO, 4)] = STRANGER  # foreign: marker is only text
    fake.add_issue(REPO, 5, labels=set(), body=t.tracker_body(KEY, "t", "tester", 41))

    rep = close_gate_trackers(fake, REPO, 41, "tester", "walked live", root=Path("/nonexistent"))

    assert _closes(fake) == [1] and rep.closed == [1]
    (close,) = [c[1] for c in fake.calls if c[0] == "close_issue"]
    assert close["comment"].startswith("Gate tester passed on #41: walked live; ")
    assert rep.discharge and "set-status --id r-live" in rep.discharge[0]
    assert not [c for c in fake.calls if c[0] == "list_issue_comments" and c[1]["number"] != 4]


def test_an_adopted_issue_is_listed_never_closed() -> None:
    fake = _fake()
    fake.add_issue(REPO, 9, labels={"fr:owed"}, body="a human's issue")
    fake.issue_authors[(REPO, 9)] = STRANGER
    fake.comment_issue(REPO, 9, t.adopt_comment(KEY, "tester", 41))
    fake.add_issue(REPO, 10, labels={"fr:owed"}, body="another")
    fake.issue_authors[(REPO, 10)] = STRANGER
    fake.comment_issue(REPO, 10, t.adopt_comment(KEY, "tester", 99))

    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"))

    assert _closes(fake) == []
    (cmd,) = rep.adopt_commands
    assert cmd.startswith(f"gh issue close 9 --repo {REPO} --comment ")
    assert "Gate tester passed on #41: ok" in cmd and rep.discharge


def test_a_dry_run_lists_without_closing() -> None:
    fake = _fake()
    _tracker(fake, 1)

    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", dry_run=True)

    assert rep.closed == [1] and _closes(fake) == []
    assert any("would close tracker #1" in line for line in rep.lines())


def test_a_list_failure_is_reported_not_raised() -> None:
    fake = _fake()
    _tracker(fake, 1)

    def boom(*a: object, **k: object) -> list[dict[str, object]]:
        raise FakeGhError("rate limited")

    fake.list_issues = boom  # type: ignore[method-assign]
    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok")
    assert rep.closed == [] and "rate limited" in rep.errors[0]


def test_a_close_failure_is_reported_and_the_rest_still_close() -> None:
    fake = _fake()
    _tracker(fake, 1)
    _tracker(fake, 2, key="row:r-two")
    real = fake.close_issue

    def flaky(repo: str, number: int, comment: str) -> None:
        if number == 1:
            raise FakeGhError("boom")
        real(repo, number, comment)

    fake.close_issue = flaky  # type: ignore[method-assign]
    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok")
    assert rep.closed == [2] and "#1" in rep.errors[0]


def test_an_empty_viewer_login_closes_and_adopts_nothing() -> None:
    """p3-r4: a ghost (author-less) issue or comment must not match an unknown viewer."""
    fake = FakeGhClient()
    fake.comment_author = ""  # viewer_login() is empty
    _tracker(fake, 1)
    fake.add_issue(REPO, 2, labels={"fr:owed"}, body="a human's issue")
    fake.comment_issue(REPO, 2, t.adopt_comment(KEY, "tester", 41))

    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"))

    assert _closes(fake) == [] and rep.closed == [] and rep.adopt_commands == []
    assert len(rep.errors) == 1 and "viewer" in rep.errors[0]


def test_it_lists_only_the_owed_labelled_issues() -> None:
    """p3-r5: the open-issue read is narrowed on the forge by `fr:owed`."""
    fake = _fake()
    _tracker(fake, 1)

    close_gate_trackers(fake, REPO, 41, "tester", "ok")

    (listing,) = [c[1] for c in fake.calls if c[0] == "list_issues"]
    assert listing["labels"] == ["fr:owed"] and listing["state"] == "open"


# --- R12: a closing comment states the key's real position -----------------------------------


def _checkout(tmp_path: Path, status: str = "walk-owed") -> Path:
    write_matrix(tmp_path, [row("r-live", status)])
    return tmp_path


def _comment_of_close(fake: FakeGhClient) -> str:
    (close,) = [c[1] for c in fake.calls if c[0] == "close_issue"]
    return str(close["comment"])


def test_r12_the_comment_names_the_command_when_the_key_is_still_owed(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=_checkout(tmp_path))
    text = _comment_of_close(fake)
    assert text.startswith("Gate tester passed on #41: ok; `row:r-live` is still owed")
    assert "fr acceptance set-status --id r-live" in text
    assert rep.discharge


def _on_default_ref(tmp_path: Path, status: str = "walked") -> Path:
    """A real checkout at its fetched default ref, so R15's condition holds."""
    root = make_repo(tmp_path)
    write_matrix(root, [row("r-live", status)])
    commit_at(root, "matrix", "2026-10-30T00:00:00+00:00")
    publish(root)
    return root


def test_r12_the_comment_names_the_evidence_when_the_key_is_discharged(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=_on_default_ref(tmp_path))
    text = _comment_of_close(fake)
    assert "`row:r-live` is already discharged: row r-live is walked" in text
    assert "still owed" not in text and "set-status" not in text
    assert rep.discharge == []  # nothing is still owed, so no discharge line either


def test_r12_with_no_checkout_the_comment_says_neither() -> None:
    fake = _fake()
    _tracker(fake, 1)
    close_gate_trackers(fake, REPO, 41, "tester", "ok")
    assert _comment_of_close(fake) == "Gate tester passed on #41: ok"


def test_r12_a_multi_line_discharge_keeps_the_adopted_close_command_on_one_line(
    tmp_path: Path,
) -> None:
    fake = _fake()
    _adopted(fake, 9)
    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=_checkout(tmp_path))
    (cmd,) = rep.adopt_commands
    assert "\n" not in cmd and "is still owed" in cmd
    assert shlex.split(cmd)[:3] == ["gh", "issue", "close"]


# --- R10: --keep -----------------------------------------------------------------------------


def _adopted(
    fake: FakeGhClient, n: int, key: str = KEY, *, gate: str = "tester", pr: int = 41
) -> None:
    fake.add_issue(REPO, n, labels={"fr:owed"}, body="a human's issue")
    fake.issue_authors[(REPO, n)] = STRANGER
    fake.comment_issue(REPO, n, t.adopt_comment(key, gate, pr))


def _keep(fake: FakeGhClient, root: Path | None, *keys: str, dry_run: bool = False) -> CloseReport:
    return close_gate_trackers(
        fake, REPO, 41, "tester", "partial", root=root, keep=frozenset(keys), dry_run=dry_run
    )


def test_r10_keep_converts_a_tracker_comment_first_then_body_and_never_closes(
    tmp_path: Path,
) -> None:
    fake = _fake()
    _tracker(fake, 1)
    fake.issue_titles[(REPO, 1)] = "Owed: walk the widget"

    rep = _keep(fake, _checkout(tmp_path), KEY)

    names = [c[0] for c in fake.calls]
    assert names.index("comment_issue") < names.index("edit_issue_body")
    assert _closes(fake) == [] and rep.kept == [1] and rep.closed == []
    body = fake.issues[(REPO, 1)].body
    assert t.fr_gate_marker(body) is None and t.fr_passed_marker(body) == ("tester", 41)
    assert body.startswith("Owed: walk the widget\n")
    (comment,) = fake.issue_comments[(REPO, 1)]
    assert "still owed" in comment["body"] and "set-status --id r-live" in comment["body"]
    assert rep.discharge and "kept #1" in "\n".join(rep.lines())


def test_r10_a_kept_tracker_is_not_closed_by_a_later_pass(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    root = _checkout(tmp_path)
    _keep(fake, root, KEY)
    before = fake.attempted_mutations

    rep = close_gate_trackers(fake, REPO, 41, "tester", "again", root=root)

    assert _closes(fake) == [] and rep.closed == [] and fake.attempted_mutations == before


def test_r10_only_the_named_key_is_kept(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    _tracker(fake, 2, key="row:r-two")
    rep = _keep(fake, _checkout(tmp_path), KEY)
    assert rep.kept == [1] and rep.closed == [2] and _closes(fake) == [2]


def test_r10_a_keep_dry_run_lists_and_writes_nothing(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    _adopted(fake, 9, "row:r-nine")
    before = fake.attempted_mutations
    rep = _keep(fake, _checkout(tmp_path), KEY, "row:r-nine", dry_run=True)
    assert rep.kept == [1, 9] and fake.attempted_mutations == before
    assert "would keep #1" in "\n".join(rep.lines()) and rep.adopt_commands == []


def test_r10_a_failed_rewrite_leaves_the_tracker_held_and_a_retry_finishes(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    root = _checkout(tmp_path)
    fake.fail_on_mutation = fake.attempted_mutations + 1  # the comment lands, the rewrite fails
    rep = _keep(fake, root, KEY)
    assert rep.errors and rep.kept == [] and _closes(fake) == []
    assert t.fr_gate_marker(fake.issues[(REPO, 1)].body) == ("tester", 41)
    fake.fail_on_mutation = None
    assert _keep(fake, root, KEY).kept == [1]
    assert t.fr_passed_marker(fake.issues[(REPO, 1)].body) == ("tester", 41)


def test_r10_keep_with_no_checkout_never_closes_the_tracker() -> None:
    """`fr gate pass` refuses this first; the helper must still not lose the key."""
    fake = _fake()
    _tracker(fake, 1)
    rep = _keep(fake, None, KEY)
    assert _closes(fake) == [] and rep.errors and rep.kept == []


def test_r10_an_adopted_issue_gets_the_tracked_only_comment_once_and_no_close_command(
    tmp_path: Path,
) -> None:
    fake = _fake()
    _adopted(fake, 9)
    root = _checkout(tmp_path)

    rep = _keep(fake, root, KEY)

    assert rep.adopt_commands == [] and rep.kept == [9] and _closes(fake) == []
    comments = fake.issue_comments[(REPO, 9)]
    assert len(comments) == 2 and t.fr_adopt_passed_marker(comments[1]["body"]) == (
        KEY, "tester", 41,
    )  # fmt: skip
    # a retry with --keep writes nothing and prints no close command
    before = fake.attempted_mutations
    again = _keep(fake, root, KEY)
    assert again.adopt_commands == [] and again.kept == [] and fake.attempted_mutations == before
    # a later pass without --keep prints no close command either
    later = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=root)
    assert later.adopt_commands == [] and fake.attempted_mutations == before


def test_r10_a_tracked_only_comment_by_someone_else_does_not_override(tmp_path: Path) -> None:
    fake = _fake()
    _adopted(fake, 9)
    fake.issue_comments[(REPO, 9)].append(
        {"author": STRANGER, "body": t.adopt_passed_comment(KEY, "tester", 41, repo_root=tmp_path)}
    )
    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=_checkout(tmp_path))
    assert len(rep.adopt_commands) == 1


def test_r10_a_tracked_only_comment_for_another_gate_or_pr_does_not_override(
    tmp_path: Path,
) -> None:
    fake = _fake()
    _adopted(fake, 9)
    root = _checkout(tmp_path)
    fake.comment_issue(REPO, 9, t.adopt_passed_comment(KEY, "ops-post", 41, repo_root=root))
    fake.comment_issue(REPO, 9, t.adopt_passed_comment(KEY, "tester", 99, repo_root=root))
    assert len(close_gate_trackers(fake, REPO, 41, "tester", "ok", root=root).adopt_commands) == 1


def test_r10_a_newer_adopt_comment_is_not_overridden_by_an_older_tracked_only_one(
    tmp_path: Path,
) -> None:
    """The override is of its OLDER `fr-gate-adopt:` comment."""
    fake = _fake()
    root = _checkout(tmp_path)
    fake.add_issue(REPO, 9, labels={"fr:owed"}, body="a human's issue")
    fake.issue_authors[(REPO, 9)] = STRANGER
    fake.comment_issue(REPO, 9, t.adopt_passed_comment(KEY, "tester", 41, repo_root=root))
    fake.comment_issue(REPO, 9, t.adopt_comment(KEY, "tester", 41))
    assert len(close_gate_trackers(fake, REPO, 41, "tester", "ok", root=root).adopt_commands) == 1


def test_r10_keeping_one_of_two_keys_on_an_adopted_issue_prints_no_close_command(
    tmp_path: Path,
) -> None:
    fake = _fake()
    _adopted(fake, 9)
    fake.comment_issue(REPO, 9, t.adopt_comment("row:r-two", "tester", 41))
    rep = _keep(fake, _checkout(tmp_path), "row:r-two")
    assert rep.adopt_commands == [] and rep.kept == [9]


# --- R11: what holds a key --------------------------------------------------------------------


def test_r11_held_keys_counts_held_and_tracked_only_for_this_pr_and_gate(tmp_path: Path) -> None:
    fake = _fake()
    root = _checkout(tmp_path)
    _tracker(fake, 1)
    fake.add_issue(
        REPO, 2, labels={"fr:owed"},
        body=t.passed_tracker_body("row:tracked", "t", "tester", 41, repo_root=root),
    )  # fmt: skip
    _tracker(fake, 3, key="row:other-pr", pr=42)
    _tracker(fake, 4, key="row:other-gate", gate="ops-post")
    _adopted(fake, 5, "row:adopted")
    fake.add_issue(REPO, 6, labels={"fr:owed"}, body="x")
    fake.issue_authors[(REPO, 6)] = STRANGER
    fake.comment_issue(REPO, 6, t.adopt_passed_comment("row:adopted-kept", "tester", 41,
                                                       repo_root=root))  # fmt: skip
    fake.add_issue(
        REPO, 7, labels={"fr:owed"}, body=t.tracker_body("row:foreign", "t", "tester", 41)
    )
    fake.issue_authors[(REPO, 7)] = STRANGER  # a marker on a foreign issue is only text

    assert held_keys(read_trackers(fake, REPO), 41, "tester") == {
        KEY, "row:tracked", "row:adopted", "row:adopted-kept",
    }  # fmt: skip


def test_the_driver_call_shape_still_closes() -> None:
    """`triage_batch_cmd` passes no `keep`, and is not edited."""
    fake = _fake()
    _tracker(fake, 1)
    rep = close_gate_trackers(fake, REPO, 41, "tester", "rows walked", root=Path("/nonexistent"))
    assert rep.closed == [1] and rep.kept == []


# --- the phase 4 review -----------------------------------------------------------------------


def _same_account_adopted(fake: FakeGhClient, n: int, key: str = KEY) -> None:
    """An issue fr's own account wrote by hand and adopted: `fr:owed`, no owed marker."""
    fake.add_issue(REPO, n, labels={"fr:owed"}, body="the operator's own issue")
    fake.comment_issue(REPO, n, t.adopt_comment(key, "tester", 41))


def test_p4_r3_a_plain_pass_lists_a_same_account_adopted_issue(tmp_path: Path) -> None:
    fake = _fake()
    _same_account_adopted(fake, 9)
    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=_checkout(tmp_path))
    assert _closes(fake) == [] and len(rep.adopt_commands) == 1


def test_p4_r3_keep_converts_a_same_account_adopted_issue(tmp_path: Path) -> None:
    fake = _fake()
    _same_account_adopted(fake, 9)
    assert held_keys(read_trackers(fake, REPO), 41, "tester") == {KEY}
    rep = _keep(fake, _checkout(tmp_path), KEY)
    assert rep.kept == [9] and rep.adopt_commands == [] and _closes(fake) == []
    assert t.fr_adopt_passed_marker(fake.issue_comments[(REPO, 9)][-1]["body"]) == (
        KEY, "tester", 41,
    )  # fmt: skip


def test_p4_r3_a_markerless_comment_by_someone_else_on_a_same_account_issue_is_only_text(
    tmp_path: Path,
) -> None:
    fake = _fake()
    fake.add_issue(REPO, 9, labels={"fr:owed"}, body="the operator's own issue")
    fake.issue_comments[(REPO, 9)] = [
        {"author": STRANGER, "body": t.adopt_comment(KEY, "tester", 41)}
    ]
    rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=_checkout(tmp_path))
    assert rep.adopt_commands == [] and held_keys(read_trackers(fake, REPO), 41, "tester") == set()


def test_p4_r5_keep_on_a_discharged_key_converts_and_says_the_backfill_closes_it(
    tmp_path: Path,
) -> None:
    fake = _fake()
    _tracker(fake, 1)
    rep = _keep(fake, _on_default_ref(tmp_path), KEY)
    assert rep.kept == [1] and _closes(fake) == []
    assert t.fr_passed_marker(fake.issues[(REPO, 1)].body) == ("tester", 41)
    (comment,) = fake.issue_comments[(REPO, 1)]
    text = comment["body"]
    assert "already reads as discharged: row r-live is walked" in text
    assert "next gate backfill closes it unless that changes" in text
    assert "still owed" not in text
    assert any(
        "already reads as discharged" in ln and "closes it unless that changes" in ln
        for ln in rep.lines()
    )
    assert rep.discharge == []


def test_p4_r5_keep_on_a_discharged_adopted_key_says_so_and_never_promises_a_close(
    tmp_path: Path,
) -> None:
    fake = _fake()
    _adopted(fake, 9)
    rep = _keep(fake, _on_default_ref(tmp_path), KEY)
    text = fake.issue_comments[(REPO, 9)][-1]["body"]
    assert "already reads as discharged: row r-live is walked" in text
    assert t.fr_adopt_passed_marker(text) == (KEY, "tester", 41)
    assert "fr never closes" in text
    assert any("already reads as discharged" in ln for ln in rep.lines())


def test_p4_r5_keep_dry_run_says_so_too_and_writes_nothing(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    root = _on_default_ref(tmp_path)
    before = fake.attempted_mutations
    rep = _keep(fake, root, KEY, dry_run=True)
    assert fake.attempted_mutations == before
    assert any("already reads as discharged" in ln for ln in rep.lines())


def _dirty(root: Path) -> None:
    (root / "docs/acceptance/scratch.txt").write_text("x\n")


def _behind(root: Path) -> None:
    (root / "later.txt").write_text("x\n")
    commit_at(root, "later", "2026-10-30T00:00:00+00:00")
    publish(root)
    git(root, "reset", "-q", "--hard", "HEAD~1")


def test_p4_r12_evidence_is_stated_only_when_r15_holds(tmp_path: Path) -> None:
    for name, spoil in (("dirty", _dirty), ("behind", _behind)):
        fake = _fake()
        _tracker(fake, 1)
        d = tmp_path / name
        d.mkdir()
        root = _on_default_ref(d)
        spoil(root)
        rep = close_gate_trackers(fake, REPO, 41, "tester", "ok", root=root)
        text = _comment_of_close(fake)
        assert "already discharged" not in text, name
        assert "set-status --id r-live" in text and rep.discharge, name


def test_p4_r12_keep_on_a_spoiled_checkout_says_still_owed(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    root = _on_default_ref(tmp_path)
    _dirty(root)
    _keep(fake, root, KEY)
    (comment,) = fake.issue_comments[(REPO, 1)]
    assert "still owed" in comment["body"] and "discharged:" not in comment["body"]


def test_p4_r11_a_keep_pass_reuses_its_listing_and_comment_reads(tmp_path: Path) -> None:
    fake = _fake()
    _tracker(fake, 1)
    _adopted(fake, 9, "row:r-nine")
    read = read_trackers(fake, REPO)
    assert held_keys(read, 41, "tester") == {KEY, "row:r-nine"}
    close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=_checkout(tmp_path),
        keep=frozenset({KEY}), dry_run=True, read=read,
    )  # fmt: skip
    assert len([c for c in fake.calls if c[0] == "list_issues"]) == 1
    assert len([c for c in fake.calls if c[0] == "list_issue_comments"]) == 1
    assert len([c for c in fake.calls if c[0] == "viewer_login"]) <= 1


# --- the gate-pass marker records whether its walks ran (spec 2026-12-03 R7) ------------


def test_parse_gate_pass_reads_the_new_marker_and_the_old_one_and_nothing_else() -> None:
    from fr.verification.labels import GatePass, gate_pass_comment, parse_gate_pass

    owed = gate_pass_comment("tester", "n", walks="owed", tracker="derio-net/example#7")
    assert owed.splitlines()[0] == (
        "<!-- fr:gate-pass tester walks=owed tracker=derio-net/example#7 -->"
    )
    assert parse_gate_pass(owed) == GatePass("tester", "owed", "derio-net/example#7")
    ran = gate_pass_comment("tester@prod", "n")
    assert ran.splitlines()[0] == "<!-- fr:gate-pass tester@prod walks=ran -->"
    assert parse_gate_pass(ran) == GatePass("tester@prod", "ran", None)
    # the old marker meant the walks ran
    assert parse_gate_pass("<!-- fr:gate-pass devops -->\nThe gate passed") == GatePass(
        "ops-post", "ran", None
    )
    for body in (
        "",
        "the gate passed",
        "<!-- fr:gate-pass qa -->",
        "<!-- fr:gate-pass tester walks=maybe -->",
        "<!-- fr:gate-pass tester walks=owed -->",  # owed names its tracker
        "<!-- fr:gate-pass tester walks=owed tracker=not-a-ref -->",
        "<!-- fr:gate-pass tester --> trailing",
    ):
        assert parse_gate_pass(body) is None, body


# --- 2026-12-batch-forge-writes R7: another pr_authors login's trackers ---------------------


def test_a_gate_pass_closes_a_tracker_by_another_pr_authors_login_only() -> None:
    fake = _fake()
    _tracker(fake, 1)
    fake.issue_authors[(REPO, 1)] = "fr-two"
    _tracker(fake, 2)
    fake.issue_authors[(REPO, 2)] = STRANGER

    assert held_keys(read_trackers(fake, REPO, frozenset({"fr-two"})), 41, "tester") == {KEY}
    assert held_keys(read_trackers(fake, REPO), 41, "tester") == set()

    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=frozenset({"fr-two"})
    )

    assert _closes(fake) == [1] and rep.closed == [1]


def _bodies() -> dict[str, str]:
    """What another host left in the issue: `fr archive` names no gate, its backfill does."""
    from fr.archive_followups import owed_marker

    return {
        "no gate": f"Owed: x\n\n{owed_marker(KEY)}",
        "held": t.tracker_body(KEY, "t", "tester", 41),
        "held for another PR": t.tracker_body(KEY, "t", "tester", 99),
        "tracked only": t.passed_tracker_body(
            KEY, "t", "tester", 41, repo_root=Path("/nonexistent")
        ),
    }


def _adopted_before_trust(fake: FakeGhClient, n: int, text: str, body: str = "no gate") -> None:
    """An issue another host filed, which this account adopted by comment while its author
    was a stranger to it."""
    fake.add_issue(REPO, n, labels={"fr:owed"}, body=_bodies()[body])
    fake.issue_authors[(REPO, n)] = "fr-two"
    fake.issue_comments[(REPO, n)] = [{"author": ME, "body": text}]


@pytest.mark.parametrize("body", list(_bodies()))
def test_an_adoption_from_before_its_author_was_listed_still_stands(body: str) -> None:
    """p1-r13, p1-r14: the issue counts as fr's own now, and its adopt comment is still what
    tracks it, whatever its body says: the pass prints its close command, never closes it,
    and `--keep` finds its key."""
    two = frozenset({"fr-two"})
    fake = _fake()
    _adopted_before_trust(fake, 8, t.adopt_comment(KEY, "tester", 41), body)
    assert held_keys(read_trackers(fake, REPO, two), 41, "tester") == {KEY}

    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=two
    )
    assert _closes(fake) == [] and rep.errors == []
    (cmd,) = rep.adopt_commands
    assert cmd.startswith(f"gh issue close 8 --repo {REPO} --comment ") and rep.discharge


@pytest.mark.parametrize("body", list(_bodies()))
def test_a_tracker_kept_by_comment_is_not_closed_once_its_author_is_listed(body: str) -> None:
    """p1-r14: `--keep` turned the adoption into tracked only and left the body as it was; a
    retried pass must not read the body and close what the operator kept."""
    fake = _fake()
    text = t.adopt_passed_comment(KEY, "tester", 41, repo_root=Path("/nonexistent"))
    _adopted_before_trust(fake, 8, text, body)
    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=frozenset({"fr-two"})
    )
    assert _closes(fake) == [] and rep.adopt_commands == [] and rep.errors == []


def test_keep_on_an_adopted_issue_of_a_trusted_login_comments_and_never_rewrites_it(
    tmp_path: Path,
) -> None:
    fake = _fake()
    _adopted_before_trust(fake, 8, t.adopt_comment(KEY, "tester", 41), "held")
    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "partial", root=_checkout(tmp_path), keep=frozenset({KEY}),
        authors=["fr-two"],
    )  # fmt: skip
    assert rep.kept == [8] and rep.errors == [] and _closes(fake) == []
    assert fake.issues[(REPO, 8)].body == _bodies()["held"]
    last = fake.issue_comments[(REPO, 8)][-1]["body"]
    assert t.fr_adopt_passed_marker(last) == (KEY, "tester", 41)


@pytest.mark.parametrize("pr", [41, 99])
def test_an_adoption_for_another_key_does_not_hide_the_issue_s_own(pr: int) -> None:
    """p1-r15: one issue can carry several keys. The body holds KEY for PR 41, the comment
    another key for *pr*: a pass over PR 41 names KEY, and `--keep` finds it."""
    two = frozenset({"fr-two"})
    fake = _fake()
    _adopted_before_trust(fake, 8, t.adopt_comment("row:r-one", "tester", pr), "held")
    keys = {KEY, "row:r-one"} if pr == 41 else {KEY}
    assert held_keys(read_trackers(fake, REPO, two), 41, "tester") == keys

    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=two
    )
    assert _closes(fake) == [] and rep.errors == []
    assert len(rep.adopt_commands) == 1
    assert any("r-live" in line for line in rep.discharge)


def test_a_failed_comment_read_closes_nothing_and_says_so() -> None:
    """l-tests-r2: read as "no comments" the body would decide, and fr would close a tracker
    that the operator adopted or kept."""
    fake = _fake()
    text = t.adopt_passed_comment(KEY, "tester", 41, repo_root=Path("/nonexistent"))
    _adopted_before_trust(fake, 8, text, "held")

    def down(repo: str, number: int) -> list[dict[str, object]]:
        raise FakeGhError("HTTP 502: bad gateway")

    fake.list_issue_comments = down  # type: ignore[method-assign]
    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=frozenset({"fr-two"})
    )
    assert _closes(fake) == [] and rep.closed == []
    (error,) = rep.errors
    assert "#8" in error and "502" in error


def test_an_empty_viewer_login_closes_nothing_of_a_listed_login_either() -> None:
    """l-tests-r6: `pr_authors` alone names trusted logins, but not who is closing."""
    fake = FakeGhClient()
    fake.comment_author = ""
    _tracker(fake, 1)
    fake.issue_authors[(REPO, 1)] = "fr-two"
    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=frozenset({"fr-two"})
    )
    assert _closes(fake) == [] and rep.closed == []
    assert len(rep.errors) == 1 and "viewer" in rep.errors[0]
    read = read_trackers(fake, REPO, frozenset({"fr-two"}))
    assert held_keys(read, 41, "tester") == set()  # so `--keep` is refused before any write


def test_an_owed_issue_with_no_gate_and_no_adoption_is_left_alone() -> None:
    fake = _fake()
    _adopted_before_trust(fake, 8, "just a comment")
    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=frozenset({"fr-two"})
    )
    assert _closes(fake) == [] and rep.adopt_commands == [] and rep.errors == []


@pytest.mark.parametrize("viewer", [ME, ME.title()])
def test_one_account_alone_reads_no_comment_of_its_own_owed_issues(viewer: str) -> None:
    """p1-r17: listed in `pr_authors` in another case it is still one account."""
    fake = _fake()
    fake.comment_author = viewer
    _adopted_before_trust(fake, 8, "just a comment", "held")
    fake.issue_authors[(REPO, 8)] = viewer
    close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=[ME.lower()]
    )
    assert not [c for c in fake.calls if c[0] == "list_issue_comments"]
    assert _closes(fake) == [8]


def test_an_adopted_issue_of_another_pr_authors_login_is_listed() -> None:
    fake = _fake()
    fake.add_issue(REPO, 9, labels={"fr:owed"}, body="a human's issue")
    fake.issue_authors[(REPO, 9)] = STRANGER
    fake.issue_comments[(REPO, 9)] = [
        {"author": "fr-two", "body": t.adopt_comment(KEY, "tester", 41)}
    ]
    rep = close_gate_trackers(
        fake, REPO, 41, "tester", "ok", root=Path("/nonexistent"), authors=frozenset({"fr-two"})
    )
    assert _closes(fake) == [] and len(rep.adopt_commands) == 1
