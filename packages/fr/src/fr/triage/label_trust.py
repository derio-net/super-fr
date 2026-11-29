"""Who added a trust label, and whether that account may (spec
2026-11-29-release-app-hardening-2 R1-R3).

Three labels carry trust in the merge queue: `approved-fr`, `fr-queue:release` and
`fr-queue:postmerge-done`. GitHub lets an account with the triage role add labels, so the
label alone is not the word of anyone who may merge. fr records an approval, a release or
a lift only when the account that most recently added the label holds write, maintain or
admin permission on the repo (GitHub reports maintain as `write` and triage as `read`), and
counts a marker comment only from an author who does (R2).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Final

WRITE_PERMISSIONS: Final = frozenset({"admin", "write"})
"""The permissions `repos/<repo>/collaborators/<login>/permission` reports for an account
that may push: maintain reads as `write`."""


def label_adder(events: Sequence[Mapping[str, Any]], label: str) -> str | None:
    """The actor of the newest `labeled` event for *label* in *events* (`{event, label,
    actor, created_at}`), newest by `created_at`, ties by list order; None when no event
    added it."""
    newest: tuple[str, int] | None = None
    actor: str | None = None
    for i, e in enumerate(events):
        if e.get("event") != "labeled" or e.get("label") != label:
            continue
        key = (str(e.get("created_at") or ""), i)
        if newest is None or key >= newest:
            newest, actor = key, str(e.get("actor") or "")
    return actor
