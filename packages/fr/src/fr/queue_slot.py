"""The queue's record on each combination CI tests (#2054).

Read only the pushed slot's first-parent history, never a PR's side of a merge,
a mutable slot ref or a forge-recreated landing. A rebase ends in a marked tip
and can span several replayed commits. The queue reserves the trailer name even
in user-supplied messages so they cannot provide a second interpretation.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, PositiveInt, TypeAdapter

from fr.artifacts.feature_kind import Branch, Sha, _fork
from fr.artifacts.view import ViewUnreachable, _git
from fr.git import CiHeadUnknownError, ci_head_event

PREFIX = "refs/heads/fr-queue/"
TRAILER = "fr-queue-v1: "
RELEASE_SUBJECT = re.compile(r"release: v(\d+\.\d+\.\d+(?:-rc\.\d+)?)")


class Candidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    method: Literal["merge", "squash", "rebase"]
    previous: Sha
    pr: PositiveInt
    head: Sha
    branch: Branch
    fork: Annotated[str, AfterValidator(_fork)] | None


class Release(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    previous: Sha
    only: bool


_RECORD: TypeAdapter[Candidate | Release] = TypeAdapter(Candidate | Release)


_RESERVED = re.compile(r"^\s*fr-queue-v(?![a-z])", re.IGNORECASE)


def _reserved(message: str) -> list[str]:
    return [line for line in message.split("\n") if _RESERVED.match(line)]


def merge_subject(pr: int, branch: str) -> str:
    return f"Merge pull request #{pr} from {branch}"


def marked(message: str, record: Candidate | Release, *, root: Path | None = None) -> str:
    if _reserved(message):
        raise ValueError("a supplied commit message already contains a queue identity")
    message = message.rstrip("\n")
    # Keep Git's final trailer paragraph intact (sign-offs, co-authors and release facts).
    separator = "\n\n"
    if "\n" in message:
        try:
            trailers = _git(
                root or Path.cwd(),
                ["interpret-trailers", "--parse", "--no-divider"],
                stdin=message.encode(),
            )
        except ViewUnreachable as e:
            raise ValueError(f"cannot identify existing Git trailers: {e}") from e
        if trailers:
            separator = "\n"
    return message + separator + TRAILER + record.model_dump_json()


def _record(message: str, footer: str) -> Candidate | Release:
    lines = _reserved(message)
    if len(lines) != 1 or not lines[0].startswith(TRAILER) or footer.rstrip("\n") != lines[0]:
        raise ValueError("missing, repeated or malformed queue identity")
    data = lines[0][len(TRAILER) :]
    record = _RECORD.validate_json(data, strict=True)
    # One spelling only, including no repeated JSON keys or continuation lines.
    if record.model_dump_json() != data or not message.rstrip("\n").endswith("\n" + lines[0]):
        raise ValueError("malformed queue identity")
    return record


def ci_heads(root: Path, default: str | None) -> tuple[tuple[str, str | None], ...] | None:
    """None means no matching event; () is a checked release-only slot."""
    event = ci_head_event(root, PREFIX)
    if event is None:
        return None
    if isinstance(event, tuple):
        return (event,)
    if not default:
        raise CiHeadUnknownError("queue push has no fetched default branch")
    try:
        return slot_heads(root, event, default)
    except (ValueError, ViewUnreachable) as e:
        raise CiHeadUnknownError(f"queue slot {event} cannot be read: {e}") from e


def slot_heads(root: Path, tip: str, default: str) -> tuple[tuple[str, str | None], ...]:
    """The contributing heads, front first. Only a release alone has no heads."""
    base = _git(root, ["rev-parse", "--verify", default]).decode().strip()
    # Ask Git, not the first line or a colon heuristic, what the subject and footer are.
    fmt = "--format=%H%x00%P%x00%s%x00%B%x00%(trailers:only,key=fr-queue-v1)"
    log = _git(root, ["log", "--first-parent", "--no-notes", "-z", fmt, f"{base}..{tip}"])
    fields = log.decode().split("\0")
    if fields.pop() or not fields or len(fields) % 5:
        raise ValueError("no readable slot history above the default branch")
    heads: list[tuple[str, str | None]] = []
    prs: set[int] = set()
    expected, skipping_to = tip, ""
    for i in range(0, len(fields), 5):
        sha, ancestry, subject, message, footer = fields[i : i + 5]
        parents = ancestry.split()
        if sha != expected or not parents:
            raise ValueError("broken first-parent history")
        expected = parents[0]
        if skipping_to:
            if len(parents) != 1 or _reserved(message):
                raise ValueError("a rebase spans another queue entry or merge")
            if expected == skipping_to:
                skipping_to = ""
            continue
        record = _record(message, footer)
        if isinstance(record, Release):
            if (
                i
                or parents != [record.previous]
                or record.only != (expected == base)
                or not RELEASE_SUBJECT.fullmatch(subject)
            ):
                raise ValueError("release does not match the slot's first-parent history")
            continue
        if record.method == "merge" and subject != merge_subject(record.pr, record.branch):
            raise ValueError("merge subject contradicts queue identity")
        if record.method == "squash" and not subject.endswith(f" (#{record.pr})"):
            raise ValueError("squash subject contradicts queue identity")
        if record.pr in prs or (record.branch, record.fork) in heads:
            raise ValueError("repeated queue entry")
        prs.add(record.pr)
        heads.append((record.branch, record.fork))
        if record.method == "rebase" and record.previous != expected:
            skipping_to = record.previous
        elif record.previous != expected:
            raise ValueError("wrong predecessor in queue entry")
        if parents != ([expected, record.head] if record.method == "merge" else [expected]):
            raise ValueError("queue entry does not match the commit's parents")
    if skipping_to or expected != base:
        raise ValueError("slot is not based on the fetched default branch")
    return tuple(reversed(heads))
