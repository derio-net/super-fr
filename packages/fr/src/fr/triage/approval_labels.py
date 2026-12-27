"""The operator's labels on a repo: creating them, and what the facts say of one fr took off."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fr.labels import APPROVED_FR, PREAPPROVED_FR, READY_FR
from fr.triage.approval import _labels_off
from fr.triage.model import Facts, PullRequest


def facts_without_label(facts: Facts, prs: set[tuple[str, int]], name: str) -> Facts:
    """*facts* with label *name* dropped from each PR in *prs* (`(OWNER/REPO, number)`),
    wherever the facts hold it: what the forge says once fr removed a voided approval's
    label, so a view rendered from this pass's facts never shows it (p1-r9)."""

    def drop(pr: PullRequest) -> PullRequest:
        if (pr.repo, pr.number) not in prs or pr.labels is None:
            return pr
        return pr.model_copy(update={"labels": [x for x in pr.labels if x != name]})

    return facts.model_copy(
        update={
            "prs": [drop(p) for p in facts.prs],
            "batch_prs": [drop(p) for p in facts.batch_prs],
            "judged_prs": [drop(p) for p in facts.judged_prs],
            "issues": [
                i.model_copy(update={"prs": [drop(p) for p in i.prs]}) for i in facts.issues
            ],
        }
    )


def approval_label_missing(client: Any, repo: str) -> bool:
    """Whether *repo* lacks the `approved-fr` label that fr would create there: a READ
    (gh#1268). `fr triage collect` reports it and writes nothing; the first batch
    dispatch to the repo creates it (R4's other call sites). A repo whose labels are off,
    or a forge that cannot say, is never reported missing."""
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS

    soft: tuple[type[Exception], ...] = (UnsupportedForgeOperation, *FORGE_ERRORS)
    if _labels_off(client, repo) is not None:
        return False
    try:
        return not client.label_exists(repo, APPROVED_FR.name)
    except soft:
        return False


def ensure_approval_label(
    client: Any, repo: str, say: Callable[[str], None], *, seen: set[str], listed: bool = False
) -> None:
    """Create the operator labels on *repo* when they are missing, saying so: `approved-fr`
    (§A "Label creation", R4) and `ready-fr`, which, with a matching admit marker, admits an
    outside author's issue (spec 2026-11-17-triage-intake R8, 2026-11-22-triage-hardening
    R4). Each is checked and created on its own, so one that cannot be created never hides
    the other. At most one check per repo per *seen* (a pass or
    a command). A forge that cannot check or create labels is a warning per label, never a
    failure. Here fr only creates `ready-fr`; `fr triage admit` is what applies it. *listed*: the
    repo has an `approvers:` list, so `preapproved-fr` is created too; fr never puts it on a PR."""
    if repo in seen:
        return
    seen.add(repo)
    from fr.ghclient import UnsupportedForgeOperation
    from fr.hostclient import FORGE_ERRORS

    soft: tuple[type[Exception], ...] = (UnsupportedForgeOperation, *FORGE_ERRORS)
    off = _labels_off(client, repo)
    for label in (APPROVED_FR, READY_FR, *((PREAPPROVED_FR,) if listed else ())):
        if off is not None:
            say(f"label {label.name} not ensured on {repo}: {off}")
            continue
        try:
            if client.label_exists(repo, label.name):
                continue
            client.ensure_labels(repo, [label])
        except soft as exc:
            say(f"warning: cannot ensure label {label.name} on {repo}: {exc}")
            continue
        say(f"created label {label.name} on {repo}")
