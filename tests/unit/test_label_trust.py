"""Who added a trust label, and may they (spec 2026-11-29-release-app-hardening-2 R1-R3)."""

from __future__ import annotations

from typing import Any

from fr.triage.label_trust import label_adder

LABEL = "approved-fr"


def _ev(event: str, label: str, actor: str, at: str) -> dict[str, str]:
    return {"event": event, "label": label, "actor": actor, "created_at": at}


def test_label_adder_is_the_actor_of_the_newest_labeled_event() -> None:
    events = [
        _ev("labeled", LABEL, "alice", "2026-11-29T01:00:00Z"),
        _ev("unlabeled", LABEL, "alice", "2026-11-29T02:00:00Z"),
        _ev("labeled", LABEL, "bob", "2026-11-29T03:00:00Z"),
        _ev("labeled", "other", "eve", "2026-11-29T04:00:00Z"),
    ]
    assert label_adder(events, LABEL) == "bob"
    assert label_adder(events, "fr-queue:release") is None


# ------------------------------------------------------------- the reader and its verdicts

REPO = "derio-net/super-fr"


class _Client:
    """`label_events` and `repo_permission` answered from dicts; each call recorded."""

    def __init__(
        self,
        events: dict[int, list[dict[str, str]]] | None = None,
        perms: dict[str, str] | None = None,
        *,
        events_error: Exception | None = None,
        perm_error: Exception | None = None,
    ) -> None:
        self.events = events or {}
        self.perms = perms or {}
        self.events_error = events_error
        self.perm_error = perm_error
        self.event_reads: list[tuple[str, int]] = []
        self.perm_reads: list[tuple[str, str]] = []

    def label_events(self, repo: str, number: int) -> list[dict[str, str]]:
        self.event_reads.append((repo, number))
        if self.events_error is not None:
            raise self.events_error
        return list(self.events.get(number, []))

    def repo_permission(self, repo: str, login: str) -> str:
        self.perm_reads.append((repo, login))
        if self.perm_error is not None:
            raise self.perm_error
        return self.perms.get(login, "none")


def _added_by(login: str, label: str = LABEL) -> list[dict[str, str]]:
    return [_ev("labeled", label, login, "2026-11-29T01:00:00Z")]


def test_an_adder_with_write_or_admin_is_trusted() -> None:
    from fr.triage.label_trust import Trusted, TrustReader, label_trusted

    client = _Client(
        {7: _added_by("alice"), 8: _added_by("bob")}, {"alice": "admin", "bob": "write"}
    )
    reader = TrustReader(client, REPO)
    assert label_trusted(reader, 7, LABEL) == Trusted("alice")
    assert label_trusted(reader, 8, LABEL) == Trusted("bob")


def test_an_adder_below_write_is_untrusted_and_the_line_names_the_remedy() -> None:
    from fr.triage.label_trust import TrustReader, Untrusted, label_trusted

    client = _Client({7: _added_by("tri"), 8: _added_by("anon")}, {"tri": "read", "anon": "none"})
    reader = TrustReader(client, REPO)
    got = label_trusted(reader, 7, LABEL)
    assert got == Untrusted("tri", "read")
    line = got.line()
    assert "tri" in line and "read" in line
    assert "write-permission holder removes the label and adds it again" in line
    assert label_trusted(reader, 8, LABEL) == Untrusted("anon", "none")


def test_a_bot_adder_is_untrusted_without_a_permission_read() -> None:
    from fr.triage.label_trust import TrustReader, Untrusted, label_trusted

    client = _Client({7: _added_by("github-actions[bot]")}, {"github-actions[bot]": "admin"})
    got = label_trusted(TrustReader(client, REPO), 7, LABEL)
    assert got == Untrusted("github-actions[bot]", "bot")
    assert client.perm_reads == []
    assert "github-actions[bot]" in got.line()


def test_no_labeled_event_is_unread() -> None:
    from fr.triage.label_trust import TrustReader, Unread, label_trusted

    got = label_trusted(TrustReader(_Client({7: []}), REPO), 7, LABEL)
    assert got == Unread("no labeled event")
    assert "no labeled event" in got.line()


def test_a_failed_events_read_is_unread_naming_the_read_and_the_error() -> None:
    from fr.triage.label_trust import TrustReader, Unread, label_trusted

    client = _Client(events_error=RuntimeError("HTTP 502"))
    got = label_trusted(TrustReader(client, REPO), 7, LABEL)
    assert isinstance(got, Unread)
    assert "label events of PR #7" in got.why and "HTTP 502" in got.why


def test_a_failed_permission_read_is_unread_naming_the_login() -> None:
    from fr.triage.label_trust import TrustReader, Unread, label_trusted

    client = _Client({7: _added_by("alice")}, perm_error=RuntimeError("HTTP 403"))
    got = label_trusted(TrustReader(client, REPO), 7, LABEL)
    assert isinstance(got, Unread)
    assert "alice" in got.why and "HTTP 403" in got.why


def test_one_reader_reads_each_pr_and_each_login_once() -> None:
    from fr.triage.label_trust import TrustReader, author_trusted, label_trusted

    events = _added_by("alice") + _added_by("alice", "fr-queue:release")
    client = _Client({7: events, 8: _added_by("alice")}, {"alice": "write"})
    reader = TrustReader(client, REPO)
    for _ in range(3):
        label_trusted(reader, 7, LABEL)
        label_trusted(reader, 7, "fr-queue:release")
        label_trusted(reader, 8, LABEL)
        author_trusted(reader, "alice")
    assert client.event_reads == [(REPO, 7), (REPO, 8)]
    assert client.perm_reads == [(REPO, "alice")]


def test_a_marker_author_is_judged_by_the_same_rule() -> None:
    from fr.triage.label_trust import Trusted, TrustReader, Unread, Untrusted, author_trusted

    reader = TrustReader(_Client(perms={"alice": "admin", "tri": "read"}), REPO)
    assert author_trusted(reader, "alice") == Trusted("alice")
    assert author_trusted(reader, "tri") == Untrusted("tri", "read")
    assert author_trusted(reader, "renovate[bot]") == Untrusted("renovate[bot]", "bot")
    failing = TrustReader(_Client(perm_error=RuntimeError("boom")), REPO)
    got = author_trusted(failing, "alice")
    assert isinstance(got, Unread) and "alice" in got.why


def test_a_newest_unlabeled_event_is_unread() -> None:
    """Review p1-r3: when the newest event for the label removed it, the events read
    disagrees with a view that shows the label, so nothing counts (fail closed)."""
    from fr.triage.label_trust import TrustReader, Unread, label_trusted

    events = [
        _ev("labeled", LABEL, "alice", "2026-11-29T01:00:00Z"),
        _ev("unlabeled", LABEL, "alice", "2026-11-29T02:00:00Z"),
    ]
    assert label_adder(events, LABEL) is None
    client = _Client({7: events}, {"alice": "admin"})
    got = label_trusted(TrustReader(client, REPO), 7, LABEL)
    assert isinstance(got, Unread) and "removed it" in got.why
    assert client.perm_reads == []


def test_the_newest_event_wins_wherever_it_sits_in_the_list() -> None:
    """Lens l-tests-r4: newest by `created_at`, not by position."""
    events = [
        _ev("labeled", LABEL, "bob", "2026-11-29T03:00:00Z"),
        _ev("labeled", LABEL, "alice", "2026-11-29T01:00:00Z"),
        _ev("unlabeled", LABEL, "alice", "2026-11-29T02:00:00Z"),
    ]
    assert label_adder(events, LABEL) == "bob"
    # and an older add listed after a newer removal does not count
    removed = [
        _ev("unlabeled", LABEL, "alice", "2026-11-29T05:00:00Z"),
        _ev("labeled", LABEL, "bob", "2026-11-29T04:00:00Z"),
    ]
    assert label_adder(removed, LABEL) is None


def test_on_equal_timestamps_the_later_list_entry_wins() -> None:
    """Lens l-tests-r4: the documented tie rule, list order."""
    at = "2026-11-29T01:00:00Z"
    assert label_adder([_ev("labeled", LABEL, "a", at), _ev("labeled", LABEL, "b", at)],
                       LABEL) == "b"  # fmt: skip
    assert label_adder([_ev("labeled", LABEL, "a", at), _ev("unlabeled", LABEL, "a", at)],
                       LABEL) is None  # fmt: skip
    assert label_adder([_ev("unlabeled", LABEL, "a", at), _ev("labeled", LABEL, "b", at)],
                       LABEL) == "b"  # fmt: skip


def test_a_failed_read_is_told_and_one_the_forge_does_not_support_is_not() -> None:
    from fr.ghclient import UnsupportedForgeOperation
    from fr.triage.label_trust import TrustReader, Unread, self_trusted

    class Forge:
        error: Exception = RuntimeError("HTTP 502")

        def _fails(self, *a: Any) -> Any:
            raise self.error

        label_events = head_changes = repo_permission = viewer_login = _fails

    told: list[int] = []
    for error, times in (
        (RuntimeError("HTTP 502"), 4),
        (UnsupportedForgeOperation("label_events", "gitlab"), 0),
    ):
        forge = Forge()
        forge.error = error
        reader = TrustReader(forge, "o/r", failed=lambda: told.append(1))
        for _ in range(2):  # a cached failure is told once
            reader.events(1)
            reader.changes(1)
            reader.permission("ana")
        assert isinstance(self_trusted(reader), Unread)
        assert len(told) == times
        told.clear()


# ------------------------------------------------------------- a repo with an approvers list


class _Fr(_Client):
    """A forge fr acts on as `robot`; each read of that login recorded."""

    login: str | Exception = "robot"
    login_reads = 0

    def viewer_login(self) -> str:
        self.login_reads += 1
        if isinstance(self.login, Exception):
            raise self.login
        return self.login


PERMS = {"Alice": "admin", "sam": "write", "robot": "write", "alice": "admin"}


def _approval_by(client: _Client, approvers: list[str] | None, label: str = LABEL) -> Any:
    from fr.triage.label_trust import TrustReader, approval_adder

    return approval_adder(TrustReader(client, REPO, approvers=approvers), 7, label)


def test_with_a_list_the_last_adder_must_be_on_it_compared_without_case() -> None:
    from fr.triage.label_trust import Trusted, Uncounted

    assert _approval_by(_Fr({7: _added_by("alice")}, PERMS), ["Alice"]) == Trusted("alice")
    client = _Fr({7: _added_by("sam")}, PERMS)
    got = _approval_by(client, ["Alice"])
    assert isinstance(got, Uncounted) and not got.unread
    assert "sam" in got.why and "approvers" in got.why and "adds it again" in got.why
    assert client.perm_reads == []  # an unlisted login never counts, whatever it holds


def test_a_listed_login_still_needs_write_and_a_bot_never_counts() -> None:
    from fr.triage.label_trust import Uncounted

    for login, perms, said in (
        ("alice", {"alice": "read"}, "holds read permission"),
        ("rob[bot]", {"rob[bot]": "admin"}, "bot account"),
    ):
        got = _approval_by(_Fr({7: _added_by(login)}, perms), ["alice", "rob[bot]"])
        assert isinstance(got, Uncounted) and not got.unread, login
        assert login in got.why and said in got.why


def test_what_cannot_be_read_is_uncounted_for_now_never_another_login() -> None:
    from fr.triage.label_trust import Uncounted

    removed = [*_added_by("alice"), _ev("unlabeled", LABEL, "alice", "2026-11-29T02:00:00Z")]
    offline = _Fr({7: _added_by("sam")}, PERMS)
    offline.login = RuntimeError("HTTP 502: user")
    for client, said in (
        (_Fr({7: removed}, PERMS), "removed it"),
        (_Fr(events_error=RuntimeError("HTTP 502")), "HTTP 502"),
        (_Fr({7: _added_by("alice")}, perm_error=RuntimeError("HTTP 403")), "HTTP 403"),
        (offline, "HTTP 502: user"),  # sam may be fr itself
    ):
        got = _approval_by(client, ["alice"])
        assert isinstance(got, Uncounted) and got.unread, said
        assert said in got.why


def test_frs_own_login_is_told_apart_and_read_once() -> None:
    from fr.triage.label_trust import (
        OwnLabel,
        Trusted,
        TrustReader,
        approval_adder,
        self_trusted,
    )

    client = _Fr({7: _added_by("Robot"), 8: _added_by("robot")}, {**PERMS, "Robot": "write"})
    reader = TrustReader(client, REPO, approvers=["alice"])
    assert approval_adder(reader, 7, LABEL) == OwnLabel("Robot")
    assert approval_adder(reader, 8, LABEL) == OwnLabel("robot")
    assert self_trusted(reader) == Trusted("robot")
    assert client.login_reads == 1
    # on the list, fr's own login is an approver like any other
    assert _approval_by(_Fr({7: _added_by("robot")}, PERMS), ["robot"]) == Trusted("robot")


def test_with_no_list_the_answer_is_the_write_rule_alone() -> None:
    from fr.triage.label_trust import Trusted, TrustReader, Uncounted, label_trusted

    client = _Fr({7: _added_by("sam")}, PERMS)
    assert _approval_by(client, None) == Trusted("sam") and client.login_reads == 0
    low = _Fr({7: _added_by("tri")}, {"tri": "read"})
    got = _approval_by(low, None)
    assert isinstance(got, Uncounted)
    assert got.why == f"the {LABEL} label: {label_trusted(TrustReader(low, REPO), 7, LABEL).line()}"


def test_a_label_fr_added_this_pass_is_judged_as_its_own_without_a_new_read() -> None:
    from fr.triage.label_trust import OwnLabel, TrustReader, approval_adder

    client = _Fr({7: _added_by("sam")}, PERMS)
    reader = TrustReader(client, REPO, approvers=["alice"])
    approval_adder(reader, 7, LABEL)
    reader.added_by_fr(7, LABEL, "2026-11-29T05:00:00Z")
    assert approval_adder(reader, 7, LABEL) == OwnLabel("robot")
    assert client.event_reads == [(REPO, 7)]


def test_preapproval_needs_its_label_on_the_pr_by_a_listed_login() -> None:
    from fr.labels import PREAPPROVED_FR
    from fr.triage.label_trust import Trusted, TrustReader, Uncounted, preapproval

    def ask(client: _Client, labels: list[str]) -> Any:
        return preapproval(TrustReader(client, REPO, approvers=["alice"]), 7, labels)

    pre = PREAPPROVED_FR.name
    assert ask(_Fr({7: _added_by("alice", pre)}, PERMS), [pre]) == Trusted("alice")
    missing = _Fr({7: _added_by("alice", pre)}, PERMS)
    got = ask(missing, [LABEL])
    assert isinstance(got, Uncounted) and not got.unread and pre in got.why
    assert missing.event_reads == []
    for login in ("sam", "robot"):  # fr's own login never stands for the approver here
        got = ask(_Fr({7: _added_by(login, pre)}, PERMS), [pre])
        assert isinstance(got, Uncounted) and not got.unread and login in got.why
    got = ask(_Fr(events_error=RuntimeError("HTTP 502")), [pre])
    assert isinstance(got, Uncounted) and got.unread and "HTTP 502" in got.why
