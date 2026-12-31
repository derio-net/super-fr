"""The `tests` witness, parsed and formatted in one place (spec
2026-12-batch-queue-delivery-evidence §C).

Forms, each field after the first optional and in this order:

- CI: `ci:<tested head>+<base>[;landing=queue][;proof=<merge>.<digest>][;tree=<code tree>]`
  (`fr.run.ci_evidence.verify_ci`; `<base>` may be `unknown`);
- a suite log: `<log>[;base=<base>][;landing=queue][;tree=<code tree>]`
  (`fr.run.evidence.suite`);
- a reuse of either: `reused:<unit>:<witness>`.

`;landing=queue` says the witness relies on the merge queue: its base is the one CI (or the
log) tested, not the target's tip when it was recorded, and the queue proves the landing.
A text that does not read back exactly as it was written is no witness. Neither is one that
relies on the queue and names a tested head, base or merge that is not a full object id: its
recheck hands them to git, and a run file is text anyone who can push it may write.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, replace
from typing import Literal

REUSED_PREFIX = "reused:"
QUEUE_LANDING = "landing=queue"

FULL_ID = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
"""A full git object id, sha1 or sha256: what a value must be (`fullmatch`) to reach git."""


@dataclass(frozen=True)
class Witness:
    """One parsed witness. *tested* is the CI head (a log has none); *base* the base it was
    bound to (None: the form names none); *proof* `<merge>.<digest>` ("" none); *queue*
    whether it relies on the merge queue; *reused_from* the unit a reuse names."""

    kind: Literal["ci", "log"]
    tested: str = ""
    base: str | None = None
    proof: str = ""
    log: str = ""
    queue: bool = False
    tree: str | None = None
    reused_from: str | None = None

    @property
    def merge(self) -> str:
        return self.proof.partition(".")[0]

    @property
    def digest(self) -> str:
        return self.proof.partition(".")[2]

    def inner(self) -> Witness:
        """The witness a reuse names, or this one."""
        return replace(self, reused_from=None)

    def text(self) -> str:
        fields: list[str] = []
        if self.kind == "ci":
            head = f"ci:{self.tested}+{self.base}"
        else:
            head = self.log
            if self.base is not None:
                fields.append(f"base={self.base}")
        if self.queue:
            fields.append(QUEUE_LANDING)
        if self.proof:
            fields.append(f"proof={self.proof}")
        if self.tree is not None:
            fields.append(f"tree={self.tree}")
        body = ";".join([head, *fields])
        return body if self.reused_from is None else f"{REUSED_PREFIX}{self.reused_from}:{body}"


def parse_witness(text: str) -> Witness | None:
    """*text* as a `Witness`, or None when it is none of the forms."""
    unit: str | None = None
    body = text
    if text.startswith(REUSED_PREFIX):
        unit, sep, body = text.removeprefix(REUSED_PREFIX).partition(":")
        if not sep or not unit:
            return None
    head, *rest = body.split(";")
    found = _fields(rest)
    if found is None or not head:
        return None
    base, queue, proof, tree = found
    if head.startswith("ci:"):
        tested, plus, ci_base = head.removeprefix("ci:").partition("+")
        if not plus or not tested or not ci_base or base is not None:
            return None
        parsed = Witness("ci", tested=tested, base=ci_base, proof=proof, queue=queue, tree=tree)
    else:
        if proof:
            return None
        parsed = Witness("log", base=base, log=head, queue=queue, tree=tree)
    if queue and not _names_objects(parsed):
        return None
    parsed = replace(parsed, reused_from=unit)
    return parsed if parsed.text() == text else None


def _names_objects(witness: Witness) -> bool:
    ids = [witness.base or ""]
    if witness.kind == "ci":
        ids += [witness.tested, witness.merge]
    return all(FULL_ID.fullmatch(i) for i in ids)


def _fields(rest: list[str]) -> tuple[str | None, bool, str, str | None] | None:
    """`(base, queue, proof, tree)` of the fields after the first, None for any other."""
    base: str | None = None
    queue = False
    proof = ""
    tree: str | None = None
    for field in rest:
        key, eq, value = field.partition("=")
        if field == QUEUE_LANDING:
            queue = True
        elif eq and key == "base" and value:
            base = value
        elif eq and key == "proof" and value:
            proof = value
        elif eq and key == "tree" and value:
            tree = value
        else:
            return None
    return base, queue, proof, tree
