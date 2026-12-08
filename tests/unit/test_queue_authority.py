"""`fr.triage.queue_authority`: who a queue request is from and whether that is an operator
(spec 2026-11-29-queue-overlap-authority R9, R10, §D)."""

from __future__ import annotations

import pytest
from fr.triage.model import Facts, TriageConfig
from fr.triage.queue_authority import ForgeLoginAuthority, QueueAuthority

REPO = "derio-net/super-fr"


class _Client:
    def __init__(self, login: str = "Operator", exc: Exception | None = None) -> None:
        self.login, self.exc = login, exc

    def viewer_login(self) -> str:
        if self.exc:
            raise self.exc
        return self.login


def _facts() -> Facts:
    return Facts(
        viewer="Operator", schema=3, scope="derio-net--super-fr", kind="repo",
        collected_at="2026-11-20T12:00:00+00:00", repos=[REPO], issues=[], prs=[], config={},
    )  # fmt: skip


def test_requester_is_the_factory_clients_viewer() -> None:
    seen: list[str] = []

    def factory(repo: str) -> _Client:
        seen.append(repo)
        return _Client("Someone")

    auth: QueueAuthority = ForgeLoginAuthority(client_for=factory)  # type: ignore[arg-type]
    assert auth.requester(REPO) == "Someone"
    assert seen == [REPO]


def test_requester_propagates_the_clients_exception_unchanged() -> None:
    boom = RuntimeError("forge down")
    auth = ForgeLoginAuthority(client_for=lambda repo: _Client(exc=boom))  # type: ignore[arg-type,return-value]
    with pytest.raises(RuntimeError) as err:
        auth.requester(REPO)
    assert err.value is boom


@pytest.mark.parametrize(
    ("adder", "operator"),
    [
        ("Operator", True),  # the collecting viewer, listed beside the bot
        ("operator", True),  # logins compare without case
        ("OPERATOR", True),
        ("x[bot]", True),  # a configured `pr_authors` bot
        ("app/x", True),  # the same bot in its other spelling
        ("X[bot]", True),
        ("x", False),  # a person named like the bot is not the bot
        ("stranger", False),
        ("", False),
    ],
)
def test_is_operator_is_the_viewer_or_a_listed_pr_author(adder: str, operator: bool) -> None:
    """Review l-tests-r6: literal expectations over a repo whose `pr_authors` lists a bot and
    the viewer."""
    listed = TriageConfig(pr_authors=["x[bot]", "operator"])
    facts = _facts().model_copy(update={"config": {REPO: listed}})
    auth = ForgeLoginAuthority(client_for=lambda repo: _Client())  # type: ignore[arg-type,return-value]
    assert auth.is_operator(adder, REPO, facts) is operator


@pytest.mark.parametrize(("adder", "operator"), [("OPERATOR", True), ("x[bot]", False)])
def test_with_no_pr_authors_only_the_viewer_is_an_operator(adder: str, operator: bool) -> None:
    auth = ForgeLoginAuthority(client_for=lambda repo: _Client())  # type: ignore[arg-type,return-value]
    assert auth.is_operator(adder, REPO, _facts()) is operator


def test_the_drivers_authority_judges_and_never_builds_a_client() -> None:
    """Review p3-r1, p3-r2: `command_ports()` fills `authority` with the forge-login rule,
    whose client factory refuses (the driver records no request and names no host)."""
    from fr.commands.triage_batch_cmd import command_ports
    from fr.triage.errors import TriageError
    from fr.triage.queue_authority import ForgeLoginAuthority

    authority = command_ports().authority
    assert isinstance(authority, ForgeLoginAuthority)
    with pytest.raises(TriageError, match="records no queue request on o/r"):
        authority.requester("o/r")
