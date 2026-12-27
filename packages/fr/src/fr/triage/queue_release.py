"""The release a train's slot carries, as the queue asks the repo's release program for it
(spec 2026-12-09-gates-and-queue R35a, R56).

Pure: `slot_facts` turns what the driver read once for the train (`ReleaseInputs`: the tags,
the PRs merged since the last final with their labels, their fragments' `fr` commit, the
repo's environments) and the PRs of one slot into the facts document the program reads, and
`parse_answer` reads the program's one JSON answer back. Which gate instance waits is decided
here, by `fr.release_status` (the one rule, R36b), for the merged PRs plus the slot's: the
program applies R35a's rule to that verdict and computes the number from the tags.

The reads are `fr.triage.release_facts`'s; running the program, `fr.triage.queue_exec`'s.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

from fr.gates import FinalEnvs
from fr.release_status import release_status
from fr.triage.errors import TriageError

FACTS_SCHEMA = 1
"""The facts document's version (`scripts/release_program.py`'s `FACTS_SCHEMA`)."""
ANSWER_SCHEMA = 1


class ReleaseProgramError(TriageError):
    """The release program refused, failed or answered something fr cannot read: the slot is
    not built (fail closed: no slot is tested without the release it should carry)."""


class ReleaseMovedError(ReleaseProgramError):
    """An input of the release was read and is not the one the slot was approved with. Any other
    failure to read the inputs says nothing of the release, and a landing waits for it."""


class ReleaseRefusedError(ReleaseProgramError):
    """The program's own JSON error answer: it says why, so nothing else is added."""


@dataclass(frozen=True)
class ReleaseInputs:
    """What the driver read for one train: *tags* (name -> commit), the PRs merged since the
    last final (*merged*, each a forge record with its `labels` names, `opsPrePass: verified`
    when its ops-pre pass was verified, `lifecycleWaits`, what its runs' published obligations
    still owe, which a slot PR's record holds too, and under quiet `frCommit` and `frPrevious`,
    where `fr` stood for it: `fr.release_fragments.place`), the release's `fr` commit
    (*fr_sha*, None under `repo`), the repo's environments, and *unknown*: why the gate state
    cannot be read (None: it can)."""

    tags: Mapping[str, str]
    last_final: str | None
    since: str | None
    merged: Sequence[Mapping[str, Any]]
    fr_sha: str | None
    envs: FinalEnvs = None
    envs_missing: str | None = None
    unknown: str | None = None
    slot_prs: Mapping[int, Mapping[str, Any]] = field(default_factory=dict)


class _Forge:
    """`fr.release_status.ReleaseForge` over records already read."""

    def __init__(self, prs: Sequence[Mapping[str, Any]]) -> None:
        self.prs = [dict(p) for p in prs]

    def merged_prs(self) -> list[dict[str, Any]]:
        return self.prs

    def labels(self, number: int) -> list[str]:
        for p in self.prs:
            if int(p["number"]) == number:
                return [str(x) for x in p.get("labels") or []]
        return []

    def ops_pre_verified(self, number: int) -> bool:
        return any(int(p["number"]) == number and p.get("opsPrePass") == "verified"
                   for p in self.prs)  # fmt: skip

    def vouched_passes(self, number: int) -> list[str]:
        """`release_facts`' read (t8-a2): the record's `passesVouched`; none when absent."""
        for p in self.prs:
            if int(p["number"]) == number and isinstance(p.get("passesVouched"), list):
                return [str(x) for x in p["passesVouched"]]
        return []

    def lifecycle_waits(self, number: int) -> list[str]:
        """`release_facts`' read of what the PR's runs published and still owe (the record's
        `lifecycleWaits`), which holds a release whatever the labels say. A read that failed
        made the whole state unknown (`ReleaseInputs.unknown`), so none here is none owed."""
        for p in self.prs:
            if int(p["number"]) == number and isinstance(p.get("lifecycleWaits"), list):
                return [str(x) for x in p["lifecycleWaits"]]
        return []


def _fragment_record(pr: Mapping[str, Any]) -> dict[str, Any]:
    keys = ("number", "headRefName", "mergedAt", "isCrossRepository", "headRepositoryOwner",
            "frCommit", "frPrevious", "frPreviousCut")  # fmt: skip
    return {k: pr[k] for k in keys if k in pr}


def slot_facts(
    inputs: ReleaseInputs, prs: Sequence[int], at: datetime, *, version: str | None = None
) -> dict[str, Any]:
    """The facts for a slot holding the PRs *prs* (front first), each read as merged at *at*
    (the slot's build): the merged PRs since the last final plus the slot's, whose fragments
    are read at the `fr` tip. A slot PR whose
    labels were not read, or a gate state already unknown, makes `waiting` null (R35a: an
    unknown gate state gives a candidate, never a final). `slot` names the slot's own PRs, which
    the release commit records as landed with it (`fr.release_fragments`). *version*: the number
    the operator asked for (`fr triage queue release --version`, R52), else none."""
    stamp = at.isoformat().replace("+00:00", "Z")
    slot = []
    unread = inputs.unknown
    for n in prs:
        record = inputs.slot_prs.get(n)
        if record is None or record.get("labels") is None:
            unread = unread or f"the labels of PR #{n} were not read"
            record = {"number": n, "labels": []} if record is None else record
        tip = {} if inputs.fr_sha is None else {"frCommit": inputs.fr_sha}
        slot.append({**record, "number": n, "mergedAt": stamp, **tip})
    every = [*inputs.merged, *slot]
    waiting: list[dict[str, Any]] | None = None
    if unread is None:
        status = release_status(
            repo="", last_final=inputs.last_final, since=inputs.since, forge=_Forge(every),
            owed_rows=lambda _branch: None, final_envs=inputs.envs,
            envs_missing=inputs.envs_missing,
        )  # fmt: skip
        waiting = [
            {"number": w.number, "gates": list(w.gates), "final": list(w.final)}
            for w in status.waiting
        ]
    extra = {} if version is None else {"version": version}
    return {
        **extra,
        "schema": FACTS_SCHEMA,
        "tags": dict(inputs.tags),
        "waiting": waiting,
        "unknown": unread,
        "environments": None if inputs.envs is None else dict(inputs.envs),
        "fr_sha": inputs.fr_sha,
        "slot": list(prs),
        "prs": [_fragment_record(p) for p in every],
    }


@dataclass(frozen=True)
class ReleaseAnswer:
    """The program's answer: *kind* `final`, `rc` or `none`, the *version* (semver), the
    release commit's *message* (None for `none`), why, and its *notes* for the operator (none
    from a program that has no such key). The program's own commit, made in its
    sandbox, is not taken: fr takes the files it left and makes the commit itself (security
    review p9), so an answer's `commit` is read by nobody."""

    kind: Literal["final", "rc", "none"]
    version: str | None
    message: str | None
    why: str
    github_actions_bot: bool = False
    notes: tuple[str, ...] = ()


def parse_answer(text: str) -> ReleaseAnswer:
    """The one JSON answer the program printed; anything else is a `ReleaseProgramError`."""
    try:
        raw = json.loads(text.strip().splitlines()[-1]) if text.strip() else None
    except ValueError as exc:
        raise ReleaseProgramError(f"the release program printed no JSON answer: {exc}") from None
    if not isinstance(raw, dict) or raw.get("schema") != ANSWER_SCHEMA:
        raise ReleaseProgramError(f"the release program's answer is not schema {ANSWER_SCHEMA}")
    if "error" in raw:
        raise ReleaseRefusedError(f"the release program refused: {raw['error']}")
    bot = raw.get("github_actions_bot", False)
    if not isinstance(bot, bool):
        raise ReleaseProgramError("the release program's github_actions_bot must be a boolean")
    notes = raw.get("notes", [])
    if not isinstance(notes, list) or not all(isinstance(n, str) for n in notes):
        raise ReleaseProgramError("the release program's notes must be a list of lines")
    kind, version, message = raw.get("release"), raw.get("version"), raw.get("message")
    if kind not in ("final", "rc", "none"):
        raise ReleaseProgramError(f"the release program answered an unknown release {kind!r}")
    if kind == "none":
        if raw.get("commit") is not None or message is not None:
            raise ReleaseProgramError("the release program made a commit for no release")
        return ReleaseAnswer("none", None, None, str(raw.get("why") or ""), notes=tuple(notes))
    if not isinstance(version, str) or not isinstance(message, str) or not message.strip():
        raise ReleaseProgramError(f"the release program's {kind} names no version or message")
    return ReleaseAnswer(kind, version, message, str(raw.get("why") or ""), bot, tuple(notes))
