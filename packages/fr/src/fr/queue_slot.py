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
from fr.artifacts.view import _git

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


def _reserved(message: str) -> list[str]:
    return [line for line in message.split("\n") if line.lstrip().lower().startswith("fr-queue-v")]


def marked(message: str, record: Candidate | Release) -> str:
    if _reserved(message):
        raise ValueError("a supplied commit message already contains a queue identity")
    return message.rstrip("\n") + f"\n\n{TRAILER}{record.model_dump_json()}"


def _record(message: str) -> Candidate | Release:
    lines = _reserved(message)
    if len(lines) != 1 or not lines[0].startswith(TRAILER):
        raise ValueError("missing, repeated or malformed queue identity")
    data = lines[0][len(TRAILER) :]
    record = _RECORD.validate_json(data, strict=True)
    # One spelling only, including no repeated JSON keys or continuation lines.
    if record.model_dump_json() != data or not message.rstrip("\n").endswith("\n\n" + lines[0]):
        raise ValueError("malformed queue identity")
    return record


def slot_heads(root: Path, tip: str, default: str) -> tuple[tuple[str, str | None], ...]:
    """The contributing heads, front first. Only a release alone has no heads."""
    base = _git(root, ["rev-parse", "--verify", default]).decode().strip()
    log = _git(
        root,
        ["log", "--first-parent", "--no-notes", "-z", "--format=%H%x00%P%x00%B", f"{base}..{tip}"],
    )
    fields = log.decode().split("\0")
    if fields.pop() or not fields or len(fields) % 3:
        raise ValueError("no readable slot history above the default branch")
    heads: list[tuple[str, str | None]] = []
    prs: set[int] = set()
    expected, skipping_to = tip, ""
    for i in range(0, len(fields), 3):
        sha, ancestry, message = fields[i : i + 3]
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
        record = _record(message)
        if isinstance(record, Release):
            if (
                i
                or parents != [record.previous]
                or record.only != (expected == base)
                or (record.only and not RELEASE_SUBJECT.fullmatch(message.partition("\n")[0]))
            ):
                raise ValueError("release does not match the slot's first-parent history")
            continue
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
