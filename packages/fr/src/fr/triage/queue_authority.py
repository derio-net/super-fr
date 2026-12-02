"""Who a queue request is from, and whether that is an operator (spec
2026-11-29-queue-overlap-authority R9, R10, §D).

Today every holder of the forge credential may add, remove and preapprove (#1798); this
port is the one place that answer lives, so a later change moves it without touching the
verbs or the driver. It holds no facts: the caller passes them."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from fr.ghclient import GhClient
from fr.triage.batch import allowed_authors
from fr.triage.errors import TriageError
from fr.triage.logins import matches
from fr.triage.model import Facts


class QueueAuthority(Protocol):
    def requester(self, repo: str) -> str:
        """The login the forge credential acts as on *repo*."""
        ...

    def is_operator(self, adder: str, repo: str, facts: Facts) -> bool:
        """Whether *adder* may have a PR of *repo* approved on its request."""
        ...


class ForgeLoginAuthority:
    """The forge's own answer: the credential's login, and the repo's allowed authors."""

    def __init__(self, client_for: Callable[[str], GhClient]) -> None:
        self._client_for = client_for

    def requester(self, repo: str) -> str:
        return self._client_for(repo).viewer_login()

    def is_operator(self, adder: str, repo: str, facts: Facts) -> bool:
        return matches(adder, None, allowed_authors(repo, facts))


def no_requester(repo: str) -> GhClient:
    """The driver's client factory: the driver only judges requests (`is_operator`) and never
    records one, so it builds no forge client here and names no host (review p3-r1)."""
    raise TriageError(
        f"the driver records no queue request on {repo}: only `fr triage queue add|remove` "
        "ask who the requester is"
    )
