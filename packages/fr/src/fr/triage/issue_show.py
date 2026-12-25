"""`fr triage issue show`'s rendering: one issue as an operator or a worker may read it
(spec 2026-11-30-forge-text-redaction R8, §F).

Pure: no forge, no clock. The header (key, URL, state, labels, author and the intake
verdict) sits outside the block; inside it, under `UNTRUSTED_RULE`, every line is `> `
quoted and passed through `visible`, so a forged marker or a hidden character changes
nothing outside the block. The title and body show only for an eligible issue
(`intake_reason`); a comment shows only when its author is trusted (a configured login or
an owner, member or collaborator) or the issue holds a valid `ready-fr` admission, whose
digest covers the outside comments that were there. Anything not known to be trusted is
withheld: the verb fails closed.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from fr.triage.admit import content_digest, latest_admit
from fr.triage.batch_dispatch import (
    UNTRUSTED_CLOSE,
    UNTRUSTED_OPEN,
    UNTRUSTED_RULE,
    quote_untrusted,
    visible,
)
from fr.triage.claims import TRUSTED_ASSOCIATIONS
from fr.triage.intake import intake_reason, intake_trusted
from fr.triage.logins import matches, record_is_bot, typed_login
from fr.triage.model import TriageConfig

OUTSIDE = "withheld: outside author"


def _label_names(raw: object) -> list[str]:
    names: list[str] = []
    for label in raw if isinstance(raw, list) else []:
        name = label.get("name") if isinstance(label, Mapping) else label
        if name:
            names.append(str(name))
    return names


def _author(issue: Mapping[str, object]) -> tuple[str | None, bool | None]:
    author = issue.get("author")
    if isinstance(author, Mapping):
        login = author.get("login")
        return (str(login) if login else None), record_is_bot(author)
    return (str(author) if author else None), None


def _comment_trusted(comment: Mapping[str, object], trusted: frozenset[str]) -> bool:
    if str(comment.get("association") or "").upper() in TRUSTED_ASSOCIATIONS:
        return True
    return matches(str(comment.get("author") or ""), record_is_bot(comment), trusted)


def render_issue(
    issue: Mapping[str, object],
    comments: Sequence[Mapping[str, object]],
    config: TriageConfig,
    viewer: str | None,
    *,
    key: str,
) -> list[str]:
    """The lines `fr triage issue show` prints for *issue* (the forge's record, its
    `authorAssociation` filled in when known) and its *comments*."""
    title, body = str(issue.get("title") or ""), str(issue.get("body") or "")
    labels = _label_names(issue.get("labels"))
    author, author_bot = _author(issue)
    association = str(issue.get("authorAssociation") or "").upper() or None
    trusted = intake_trusted(config, viewer)
    # A comment is trusted as the admission pin and THREAD_RULE trust it: an OWNER, MEMBER
    # or COLLABORATOR, or a `pr_authors` login; the viewer alone is not (p4-r2).
    pinned_logins = frozenset(a.lower() for a in config.pr_authors)
    current = content_digest(title, body, comments=comments, pinned_authors=config.pr_authors)
    admitted = latest_admit(comments, trusted)
    reason = intake_reason(
        typed_login(author, author_bot),
        association,
        labels,
        trusted,
        body,
        key=key,
        content_digest=current,
        admit_digest=admitted,
        admit_read=True,
    )
    valid_admission = (
        any(label.lower() == "ready-fr" for label in labels)
        and admitted is not None
        and admitted == current
    )
    lines = [
        f"issue {visible(key)}",
        f"url {visible(str(issue.get('url') or 'unknown'))}",
        f"state {visible(str(issue.get('state') or 'unknown'))}",
        f"labels {visible(', '.join(labels)) if labels else 'none'}",
        f"author {visible(author or 'unknown')} ({visible(association or 'unknown')})",
        "intake eligible" if reason is None else f"intake not eligible: {visible(reason)}",
        "",
        UNTRUSTED_RULE,
        UNTRUSTED_OPEN,
    ]
    block: list[str]
    if reason is None:
        block = [visible(title), "", visible(body)]
    else:
        block = [f"title and body withheld: {visible(reason)}"]
    for comment in comments:
        login = str(comment.get("author") or "ghost")
        assoc = str(comment.get("association") or "unknown")
        stamp = str(comment.get("created_at") or "unknown time")
        block += ["", f"comment by {visible(login)} ({visible(assoc)}), {visible(stamp)}:"]
        if valid_admission or _comment_trusted(comment, pinned_logins):
            block.append(visible(str(comment.get("body") or "")))
        else:
            block.append(OUTSIDE)
    lines += quote_untrusted(block)
    lines.append(UNTRUSTED_CLOSE)
    return lines
