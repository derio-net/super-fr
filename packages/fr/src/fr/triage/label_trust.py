"""Who added a trust label, and whether that account may (spec
2026-11-29-release-app-hardening-2 R1-R3; 2026-12/batch-only-operator-approves R2, R4).

Three labels carry trust in the merge queue: `approved-fr`, `fr-queue:release` and
`fr-queue:postmerge-done`. GitHub lets an account with the triage role add labels, so the
label alone is not the word of anyone who may merge. fr records an approval, a release or
a lift only when the account that most recently added the label holds write, maintain or
admin permission on the repo (GitHub reports maintain as `write` and triage as `read`), and
counts a marker comment only from an author who does (R2).

A repo may also list who approves a merge (`approvers:` in `.fr/triage.yaml`). An approval label
then counts only when its last adder holds write access and is on the list. `approval_adder` is
the one question every reader of an approval label asks, and `preapproval` the one about
`preapproved-fr`. The list says nothing about any other label.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Final

from fr.ghclient import HeadChange, UnsupportedForgeOperation
from fr.labels import PREAPPROVED_FR
from fr.triage.logins import matches

WRITE_PERMISSIONS: Final = frozenset({"admin", "write"})
"""The permissions `repos/<repo>/collaborators/<login>/permission` reports for an account
that may push: maintain reads as `write`."""


def _newest(events: Sequence[Mapping[str, Any]], label: str) -> Mapping[str, Any] | None:
    """The newest `labeled` or `unlabeled` event for *label*, newest by `created_at`, ties
    by list order; None when there is none."""
    newest: tuple[str, int] | None = None
    found: Mapping[str, Any] | None = None
    for i, e in enumerate(events):
        if e.get("event") not in ("labeled", "unlabeled") or e.get("label") != label:
            continue
        key = (str(e.get("created_at") or ""), i)
        if newest is None or key >= newest:
            newest, found = key, e
    return found


def label_adder(events: Sequence[Mapping[str, Any]], label: str) -> str | None:
    """The actor of the newest event for *label* in *events* (`{event, label, actor,
    created_at}`) when that event added it; None when no event added it, or the newest one
    removed it (the events then disagree with a view that shows the label, review p1-r3)."""
    e = _newest(events, label)
    return str(e.get("actor") or "") if e is not None and e.get("event") == "labeled" else None


def label_added_at(events: Sequence[Mapping[str, Any]], label: str) -> str | None:
    """When the newest event for *label* added it (its `created_at`); None when no event
    added it, or the newest one removed it (`label_adder`'s rule)."""
    e = _newest(events, label)
    return str(e.get("created_at") or "") if e is not None and e.get("event") == "labeled" else None


REMEDY = "a write-permission holder removes the label and adds it again"
"""What an operator does about an untrusted label (R3): a label already on the PR cannot
be added again, so it is removed and added by an account that may."""


@dataclass(frozen=True)
class Trusted:
    """*login* holds write, maintain or admin permission."""

    login: str

    def line(self) -> str:
        return _line(self.login, "holds write permission")


@dataclass(frozen=True)
class Untrusted:
    """*login* holds *permission*, less than write (`bot` for a `[bot]` account, which fr
    never reads a permission for: fr adds its labels as the operator's own login)."""

    login: str
    permission: str

    def held(self) -> str:
        what = "is a bot account" if self.permission == "bot" else (
            f"holds {self.permission} permission"
        )  # fmt: skip
        return _line(self.login, f"{what}, less than write")

    def line(self) -> str:
        return f"{self.held()}: not counted; {REMEDY}"


@dataclass(frozen=True)
class Unread:
    """fr could not tell who added the label or what they hold (*why*): nothing counts."""

    why: str

    def line(self) -> str:
        return _line(None, f"not counted: {self.why}")


Trust = Trusted | Untrusted | Unread


def _line(login: str | None, what: str) -> str:
    """The one formatter every verdict's line goes through: the account it judged (none
    for an unread one; a deleted account has an empty login), then what fr made of it."""
    if login is None:
        return what
    return f"{login or '(a deleted account)'} {what}"


class TrustReader:
    """The two forge reads the rule needs, cached for one pass: the label events of each
    PR read once, the permission of each login read once. A failed read is cached too, so
    a pass never asks again; *client* is anything with `label_events(repo, number)` and
    `repo_permission(repo, login)` (the `GhClient` reads, or the DevOps stage's
    `GateForge`). *failed* is told of each read that may pass another time. *approvers* is the
    repo's `approvers:` list, None when it has none: whoever judges an approval label passes it.
    *drives*: the reader acts as the login that drives the repo. A page that somebody else draws
    does not, so it never takes a label for the driver's own."""

    def __init__(
        self,
        client: Any,
        repo: str,
        *,
        approvers: Sequence[str] | None = None,
        drives: bool = True,
        failed: Callable[[], None] | None = None,
    ) -> None:
        self.client = client
        self.repo = repo
        self.approvers = approvers
        self.drives = drives
        self._own: str | Unread | None = None
        self._failed = failed
        self._events: dict[int, list[dict[str, Any]] | Unread] = {}
        self._perms: dict[str, str | Unread] = {}
        self._changes: dict[int, list[HeadChange] | None | Unread] = {}

    def unread(self, what: str, exc: Exception) -> Unread:
        if self._failed is not None and not isinstance(exc, UnsupportedForgeOperation):
            self._failed()
        return Unread(f"could not read {what}: {exc}")

    def events(self, number: int) -> list[dict[str, Any]] | Unread:
        if number not in self._events:
            try:
                self._events[number] = list(self.client.label_events(self.repo, number))
            except Exception as exc:  # R3: an unread answer records nothing, never raises
                self._events[number] = self.unread(
                    f"the label events of PR #{number} in {self.repo}", exc
                )
        return self._events[number]

    def added_by_fr(self, number: int, label: str, at: str) -> None:
        """fr itself just added *label* to PR #*number* at *at*: what the events read before
        that say of it is out of date for the rest of the pass."""
        events, own = self._events.get(number), self.own_login()
        if isinstance(events, list) and isinstance(own, str):
            at = max(at, *(str(e.get("created_at") or "") for e in events), "")
            events.append({"event": "labeled", "label": label, "actor": own, "created_at": at})

    def own_login(self) -> str | Unread:
        """The login fr acts as on this forge."""
        if self._own is None:
            try:
                self._own = str(self.client.viewer_login())
            except Exception as exc:  # R3
                self._own = self.unread(f"the login fr acts as on {self.repo}", exc)
        return self._own

    def changes(self, number: int) -> list[HeadChange] | None | Unread:
        """The pushes of PR #*number*'s head branch (R33): None when the forge cannot tell
        (a fork, glab and tea, a log that does not reach back), `Unread` on a failed read;
        cached like the events."""
        if number not in self._changes:
            try:
                got = self.client.head_changes(self.repo, number)
                self._changes[number] = None if got is None else list(got)
            except UnsupportedForgeOperation:
                self._changes[number] = None
            except Exception as exc:  # R3: an unread answer records nothing, never raises
                self._changes[number] = self.unread(
                    f"the pushes of PR #{number}'s branch in {self.repo}", exc
                )
        return self._changes[number]

    def permission(self, login: str) -> str | Unread:
        if login not in self._perms:
            try:
                self._perms[login] = str(self.client.repo_permission(self.repo, login))
            except Exception as exc:  # R3
                self._perms[login] = self.unread(f"the permission of {login} on {self.repo}", exc)
        return self._perms[login]


def author_trusted(reader: TrustReader, login: str) -> Trust:
    """Whether *login* holds write permission: `[bot]` (or a deleted account) is untrusted
    with no read; a failed read is `Unread`."""
    if not login:
        return Untrusted(login, "none")
    if login.endswith("[bot]"):
        return Untrusted(login, "bot")
    held = reader.permission(login)
    if isinstance(held, Unread):
        return held
    return Trusted(login) if held in WRITE_PERMISSIONS else Untrusted(login, held)


def self_trusted(reader: TrustReader) -> Trust:
    """Whether the login fr itself acts as (`viewer_login`) holds write permission: the
    check a label fr is about to add passes (the `--preapproved` path), before it adds it."""
    login = reader.own_login()
    return login if isinstance(login, Unread) else author_trusted(reader, login)


def own_approves(reader: TrustReader) -> bool:
    """Whether the login fr acts as is on the repo's `approvers:` list itself."""
    login = reader.own_login()
    return isinstance(login, str) and matches(login, None, reader.approvers or ())


def label_trusted(reader: TrustReader, number: int, label: str) -> Trust:
    """Whether the account that most recently added *label* to PR #*number* holds write
    permission (R1); `Unread` when no event added it or a read failed (R3)."""
    adder = _adder(reader, number, label)
    return adder if isinstance(adder, Unread) else author_trusted(reader, adder)


def _adder(reader: TrustReader, number: int, label: str) -> str | Unread:
    """The account that most recently added *label* to PR #*number*."""
    events = reader.events(number)
    if isinstance(events, Unread):
        return events
    adder = label_adder(events, label)
    if adder is None:
        newest = _newest(events, label)
        if newest is not None:  # p1-r3: the events say removed, the view says on: fail closed
            return Unread(f"the newest event for {label} removed it; the events disagree "
                          "with the PR's labels")  # fmt: skip
        return Unread("no labeled event")
    return adder


# --------------------------------------------------------------- who approves a merge

APPROVER_REMEDY = "an approver removes the label and adds it again"


@dataclass(frozen=True)
class OwnLabel:
    """fr's own *login* added the label, and it is not on the repo's `approvers:` list. Without
    *known* the reader is not the driver's: the login may be the driver's, or any other."""

    login: str
    known: bool = True

    def uncounted(self, label: str, lacks: str) -> str:
        """Why fr's own approval *label* does not count: what it *lacks*."""
        if not self.known:
            return _unlisted(self.login, label)
        said = f"is fr's own login, whose label counts only for a preapproval ({lacks})"
        return f"the {label} label: {_line(self.login, said)}: not counted; {APPROVER_REMEDY}"

    def undecided(self, label: str) -> str:
        """Why a page that is not the driver's does not count *label*, which the driver may."""
        said = _line(self.login, "is not on this repo's `approvers:` list")
        return (f"the {label} label: {said}; whether it is the driver's own login, whose "
                "preapproval counts, is the driver's to judge: not counted here")  # fmt: skip


def _unlisted(login: str, label: str) -> str:
    said = _line(login, "is not on this repo's `approvers:` list (.fr/triage.yaml): not counted")
    return f"the {label} label: {said}; {APPROVER_REMEDY}"


@dataclass(frozen=True)
class Uncounted:
    """The label does not count, because of *why*. *unread*: the read that failed, when fr could
    not tell who added it or whether they may, so a later pass may count it."""

    why: str
    unread: Unread | None = None


def approval_adder(reader: TrustReader, number: int, label: str) -> Trusted | OwnLabel | Uncounted:
    """Who approved PR #*number* with *label*: `Trusted` when its last adder may approve, that
    is, holds write access and, in a repo with an `approvers:` list, is on it."""
    named = f"the {label} label"
    if reader.approvers is None:
        trust = label_trusted(reader, number, label)
        if isinstance(trust, Trusted):
            return trust
        return Uncounted(
            f"{named}: {trust.line()}", unread=trust if isinstance(trust, Unread) else None
        )
    adder = _adder(reader, number, label)
    if isinstance(adder, Unread):
        return Uncounted(f"{named}: {adder.line()}", unread=adder)
    if matches(adder, None, reader.approvers):
        trust = author_trusted(reader, adder)
        if isinstance(trust, Trusted):
            return trust
        if isinstance(trust, Unread):
            return Uncounted(f"{named}: {trust.line()}", unread=trust)
        return Uncounted(f"{named}: {trust.held()}: not counted; {APPROVER_REMEDY}")
    if not reader.drives:
        return OwnLabel(adder, known=False)
    own = reader.own_login()
    if isinstance(own, Unread):  # the adder may be fr itself
        return Uncounted(f"{named}: {own.line()}", unread=own)
    if matches(adder, None, [own]):
        return OwnLabel(adder)
    return Uncounted(_unlisted(adder, label))


def preapproval(
    reader: TrustReader, number: int, labels: Sequence[str] | None
) -> Trusted | Uncounted:
    """Whether fr may approve PR #*number*, which carries *labels*, itself: only while a login on
    the repo's `approvers:` list added `preapproved-fr` last. fr's own login is no approver here
    unless it is on the list."""
    name = PREAPPROVED_FR.name
    if name not in (labels or ()):
        return Uncounted(
            f"the PR carries no {name} label: a login on this repo's `approvers:` list "
            "(.fr/triage.yaml) adds it"
        )
    by = approval_adder(reader, number, name)
    if isinstance(by, OwnLabel) and not by.known:
        return Uncounted(_unlisted(by.login, name))
    if isinstance(by, OwnLabel):
        said = _line(by.login, "is fr's own login and not on this repo's `approvers:` list")
        return Uncounted(f"the {name} label: {said}: not counted; {APPROVER_REMEDY}")
    return by
