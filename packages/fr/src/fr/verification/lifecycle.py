"""Qualified lifecycle passes and their joins (spec 2026-12-batch-workflow-solo §D, R11-R13).

A schema-2 run's typed obligations are published on its PR once, at delivery, as an
obligations marker a write-access account wrote: the run, the digest of the reviewed
obligations, whether `ops-pre` is owed and the post-merge instances owed. A removed label
never erases it, and a later delivery of the same run after a changed declaration replaces it
(the last marker per run counts), which voids every pass bound to the old digest. A digest
names its obligations, so two trusted markers of one run and one digest that disagree, or a
trusted comment opening with the marker that does not parse, are unknown
(`ObligationsUnknownError`), which every reader holds on; a reader that can read the run's
source compares the whole published set with it, never the digest alone. A run whose markers
name more than one digest is unknown too, unless the reader reads the run's own source and it
says the latest: a later marker's digest and set are only text a write-access account posted,
so a reader that cannot see the source cannot tell a later delivery from a fabricated one
that owes less.

Every pass of a schema-2 run is qualified: the `ops-pre` release marker names the run and the
digest beside its head and patch-id, and a post-merge gate-pass marker names the run, the
landing (the merged head the instance was walked for) and the digest. A pass counts for a run
only with all four equal; an unqualified historical pass credits no typed obligation. Several
runs may owe the same instance on one PR: the PR-level passage of an instance (its label) is
earned only by the complete join, every run that owes it passed.

Pure: comments arrive as data with an author predicate the caller supplies (writer authority,
association), so `fr gate pass`, the walkers, the driver and the release readers share one
reading. `scripts/release_forge.py` reads the same grammar independently; a test holds the two
to the same answers.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.gates import POST_MERGE_OPS_GATE, gate_of, is_instance

if TYPE_CHECKING:
    from fr.run.model import RunState

OWED_MARKER = "<!-- fr:obligations "
_DIGEST = r"[0-9a-f]{64}"
_RUN = r"[A-Za-z0-9][A-Za-z0-9._-]*"
_OWED_RE = re.compile(
    rf"<!-- fr:obligations run=(?P<run>{_RUN}) digest=(?P<digest>{_DIGEST}) "
    rf"pre=(?P<pre>yes|no) post=(?P<post>\S+) -->"
)


class ObligationsUnknownError(ValueError):
    """A PR's published obligations cannot be read: unknown, which holds (R13)."""


@dataclass(frozen=True)
class Owed:
    """One run's typed obligations as its delivery published them."""

    run: str
    digest: str
    pre: bool
    post: tuple[str, ...]


def owed_marker(owed: Owed) -> str:
    """The first line of the obligations comment (`parse_owed` reads it back)."""
    post = ",".join(owed.post) or "none"
    pre = "yes" if owed.pre else "no"
    return f"{OWED_MARKER}run={owed.run} digest={owed.digest} pre={pre} post={post} -->"


def parse_owed(body: str) -> Owed | None:
    """The obligations marker opening *body*, or None. A post list naming no instance, or a
    field fr never writes, is no marker (never an empty obligation)."""
    first = (body or "").lstrip().split("\n", 1)[0].rstrip()
    m = _OWED_RE.fullmatch(first)
    if m is None:
        return None
    post = () if m["post"] == "none" else tuple(m["post"].split(","))
    if any(not is_instance(i) or gate_of(i) == "ops-pre" for i in post) or len(set(post)) != len(
        post
    ):
        return None
    return Owed(m["run"], m["digest"], m["pre"] == "yes", post)


def owed_from_gates(run: str, digest: str, gates: Iterable[str]) -> Owed:
    """The obligations a run's exit gates give, in a stable order."""
    gates = set(gates)
    post = tuple(sorted(g for g in gates if is_instance(g) and gate_of(g) != "ops-pre"))
    return Owed(run, digest, "ops-pre" in gates, post)


def run_owed(repo_root: Path, state: RunState, gates: Iterable[str]) -> Owed | None:
    """What a delivered schema-2 run publishes: its exit *gates* bound to the digest of the
    reviewed source (the declaration a planless fix pinned; for a planned run its gates and
    its plan's ops). None for a schema-1 run, which keeps the label-only reading. Raises
    `ValueError` when the source cannot be read: never an empty obligation."""
    import json

    from fr.ops.model import digest_fields
    from fr.ops.source import run_source
    from fr.run.followup import is_debug, obligations
    from fr.run.model import workflow_schema
    from fr.run.ticket_inputs import content_digest

    if workflow_schema(state) != 2:
        return None
    names = sorted(set(gates))
    digest: str | None
    if is_debug(state):
        digest = obligations(repo_root, state, reviewed=True).digest
    else:
        has_ops = any(g == "ops-pre" or g.startswith(POST_MERGE_OPS_GATE) for g in names)
        source = run_source(repo_root, state.run) if has_ops else None
        ops = [digest_fields(lo.op) for lo in source.load().ops] if source else []
        # json.dumps' default separators, not `digest`'s compact ones: published digests
        # already name these bytes.
        digest = content_digest(json.dumps({"gates": names, "ops": ops}, sort_keys=True))
    if digest is None:
        raise ValueError(f"run {state.run}: its obligations have no digest")
    return owed_from_gates(state.run, digest, names)


@dataclass(frozen=True)
class Pass:
    """A qualified post-merge pass, as a gate-pass marker names it."""

    gate: str
    run: str
    landing: str
    digest: str


@dataclass(frozen=True)
class Release:
    """An `ops-pre` release marker: the head and patch-id the pre unit verified and, for a
    schema-2 run, the run and obligations it verified them for."""

    head: str
    patch: str
    run: str | None = None
    digest: str | None = None


RELEASE_RE = re.compile(
    r"<!-- (?:fr:gate-pass ops-pre|fr-queue:release) head=(?P<head>[0-9a-f]+) "
    rf"patch-id=(?P<patch>[0-9a-f]*)(?: run=(?P<run>{_RUN}) obligations=(?P<digest>{_DIGEST}))?"
    r" -->"
)
"""The `ops-pre` release marker, old spelling included; the run and digest are a schema-2
run's (`fr.triage.approval` reads the same pattern)."""


def release_marker(
    head: str, patch_id: str, run: str | None = None, digest: str | None = None
) -> str:
    """The marker the pre unit writes; qualified when *run* and *digest* are given."""
    bound = f" run={run} obligations={digest}" if run and digest else ""
    return f"<!-- fr:gate-pass ops-pre head={head} patch-id={patch_id}{bound} -->"


def parse_release(body: str) -> Release | None:
    """The release marker opening *body*, or None."""
    m = RELEASE_RE.match((body or "").lstrip())
    return Release(m["head"], m["patch"], m["run"], m["digest"]) if m is not None else None


@dataclass(frozen=True)
class Lifecycle:
    """What a PR's trusted comments say: the latest obligations per run, the qualified
    passes and the release markers, oldest first."""

    owed: Mapping[str, Owed]
    passes: tuple[Pass, ...]
    releases: tuple[Release, ...]

    @property
    def typed(self) -> bool:
        """Whether any run published typed obligations here: then labels alone decide
        nothing (a legacy, row-only reading is only for a PR with none)."""
        return bool(self.owed)


Comment = Mapping[str, object]
Trusted = Callable[[Comment], bool]
Source = Callable[[str], "Owed | None"]
"""A run's obligations as its own source says them, when the reader can read that run's
source; None when it cannot."""


def read_lifecycle(
    comments: Sequence[Comment], trusted: Trusted, source: Source | None = None
) -> Lifecycle:
    """The lifecycle markers of *comments* whose author *trusted* accepts, each at the start
    of its body (a quoted marker is none). *trusted* is asked only of a comment carrying one.
    Raises `ObligationsUnknownError` for a trusted obligations marker that does not parse, one
    that names a run and digest an earlier one named with other obligations, or a run whose
    markers name more than one digest when *source* cannot say the latest is that run's."""
    from fr.verification.labels import parse_gate_pass

    owed: dict[str, Owed] = {}
    seen: dict[tuple[str, str], Owed] = {}
    passes: list[Pass] = []
    releases: list[Release] = []
    for c in comments:
        body = str(c.get("body") or "")
        found_owed = parse_owed(body)
        if found_owed is None and body.lstrip().startswith(OWED_MARKER) and trusted(c):
            first = body.lstrip().split("\n", 1)[0][:200]
            raise ObligationsUnknownError(
                f"a comment by {c.get('author') or '?'} opens with an obligations marker fr "
                f"cannot read ({first!r}): the published obligations are unknown"
            )
        found_pass = parse_gate_pass(body)
        if found_pass is not None and not found_pass.qualified:
            found_pass = None  # an unqualified pass credits no typed obligation
        found_release = parse_release(body)
        if found_owed is None and found_pass is None and found_release is None:
            continue
        if not trusted(c):
            continue
        if found_owed is not None:
            earlier = seen.setdefault((found_owed.run, found_owed.digest), found_owed)
            if earlier != found_owed:
                raise ObligationsUnknownError(
                    f"run {found_owed.run}'s obligations markers for digest "
                    f"{found_owed.digest[:12]} disagree ({owed_marker(earlier)} then "
                    f"{owed_marker(found_owed)}): the published obligations are unknown"
                )
            owed.pop(found_owed.run, None)
            owed[found_owed.run] = found_owed
        if found_pass is not None:
            assert found_pass.run and found_pass.landing and found_pass.obligations
            passes.append(
                Pass(found_pass.gate, found_pass.run, found_pass.landing, found_pass.obligations)
            )
        if found_release is not None:
            releases.append(found_release)
    for run, latest in owed.items():
        digests = [d for r, d in seen if r == run]
        if len(digests) > 1 and (source is None or source(run) != latest):
            raise ObligationsUnknownError(
                f"run {run} published obligations under {len(digests)} digests "
                f"({', '.join(d[:12] for d in digests)}), and this reader cannot tell from "
                "the run's own source that the latest is its delivery's: check them from a "
                f"checkout of the run (`fr run dod {run}`), then delete the obligations "
                "comments that are not its delivery's"
            )
    return Lifecycle(owed, tuple(passes), tuple(releases))


def stealth_unpublished(run: str, pr: int) -> str:
    """Why a typed pass of a stealth run holds (§D: missing trust holds where stealth forbids
    the action): stealth publishes no obligations, so delivering again cannot help."""
    return (
        f"run {run} delivered under the stealth placement, which publishes no obligations on "
        f"the target's PR #{pr} (its forge takes only the code and one draft PR): nothing can "
        "pass them there, so the gate holds; delivering again publishes nothing under stealth"
    )


def missing_post(life: Lifecycle, landing: str) -> dict[str, tuple[str, ...]]:
    """run -> its post-merge instances with no qualified pass for this *landing* and its
    current digest; a run that owes nothing more is absent."""
    out: dict[str, tuple[str, ...]] = {}
    for run, owed in life.owed.items():
        done = {
            p.gate
            for p in life.passes
            if p.run == run and p.digest == owed.digest and p.landing == landing
        }
        left = tuple(i for i in owed.post if i not in done)
        if left:
            out[run] = left
    return out


def instance_owers(life: Lifecycle, instance: str, landing: str) -> tuple[str, ...]:
    """The runs that owe *instance* and have not passed it: the label may pass only when
    this is empty (the complete join)."""
    return tuple(
        sorted(run for run, left in missing_post(life, landing).items() if instance in left)
    )


def ops_dependency_why(life: Lifecycle, landing: str) -> str:
    """Why a landed dependency with post-merge operations does not yet satisfy an `after` on
    it: an `ops-post` instance some run still owes. "" when every one passed. A tester
    instance is no ops dependency."""
    left = sorted(
        f"{inst} ({run})"
        for run, insts in missing_post(life, landing).items()
        for inst in insts
        if gate_of(inst) == POST_MERGE_OPS_GATE
    )
    return f"its post-merge ops are owed: {', '.join(left)} not passed" if left else ""


def closeout_why(life: Lifecycle, landing: str) -> str:
    """Why the close-out waits: a post-merge instance, ops or tester, some run still owes.
    "" when every one passed (the owed outcomes are the close-out owner's own check)."""
    left = sorted(
        f"{inst} ({run})" for run, insts in missing_post(life, landing).items() for inst in insts
    )
    return f"post-merge passes are owed: {', '.join(left)}" if left else ""


def unbound_pre(life: Lifecycle, head: str, patch: str | None) -> tuple[str, ...]:
    """The runs that owe `ops-pre` with no release marker naming that run, its current digest
    and the verified *head* (or, when the live patch-id is known, the same *patch*). Only the
    latest marker per run counts: a release for a changed declaration is void."""
    out = []
    for run, owed in life.owed.items():
        if not owed.pre:
            continue
        latest = next((r for r in reversed(life.releases) if r.run == run), None)
        if (
            latest is None
            or latest.digest != owed.digest
            or (latest.head != head and (patch is None or latest.patch != patch))
        ):
            out.append(run)
    return tuple(sorted(out))
