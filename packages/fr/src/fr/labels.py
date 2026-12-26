"""Canonical label registry — single source of truth for label colors,
descriptions, and dynamic templates. Consumed by `fr apply` (which calls
`ensure_labels` on the target repo before it touches Issues).

Color scheme (lifecycle gradient, board reads visually as a progression):
  fr:ready     blue    queued for an agent to pick up
  in-progress  orange  agent is actively working
  pr-ready     green   PR is open, awaiting review

manual is gray (human-only). fr:synced is olive (system metadata, set by
the dispatch bridge). plan:<slug> is dark red (already in the wild,
preserved for compat). phase:<n> is yellow (attribute, not state).
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

_HEX_COLOR_RE = re.compile(r"^[0-9A-Fa-f]{6}$")

# GitHub rejects label names longer than this with a 422 at create time (#249).
MAX_LABEL_NAME_LEN = 50

# Date prefix + ALL dashes that follow it. Frank's slug convention is
# `YYYY-MM-DD--<layer>--<topic>` (double dash before the layer segment), so
# stripping the date plus exactly one dash left a leading `-` on the label
# (`spec:-auto--…`). Matching `-+` covers both single- and double-dash forms.
_DATE_PREFIX_DASHES_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-+")


def normalize_label_slug(slug: str) -> str:
    """Strip a leading `YYYY-MM-DD-` date prefix (plus any extra dashes).

    Single normalization point for slug-derived label names — both
    `plan_label` and `spec_label` call it, so every consumer (renderer,
    self-review lints) sees the same date-free, dash-clean shape:
    `2026-05-27--auto--awx-deployment` → `auto--awx-deployment`. Slugs
    without a date prefix pass through unchanged.
    """
    return _DATE_PREFIX_DASHES_RE.sub("", slug)


@dataclass(frozen=True)
class LabelDef:
    name: str  # the GitHub label string
    color: str  # 6-char hex without leading #
    description: str  # surfaces in the GitHub UI

    def __post_init__(self) -> None:
        if not _HEX_COLOR_RE.match(self.color):
            msg = f"LabelDef({self.name!r}): color {self.color!r} is not a 6-char hex string"
            raise ValueError(msg)
        # GitHub caps label names at 50 chars; a longer name 422s at
        # `gh label create`. Fail loud here rather than at dispatch (#249).
        # Slug-derived labels go through `_bounded_label_name`, so this guard
        # only trips on a bug that bypasses it.
        if len(self.name) > MAX_LABEL_NAME_LEN:
            msg = (
                f"LabelDef: name {self.name!r} is {len(self.name)} chars "
                f"(max {MAX_LABEL_NAME_LEN}). Use _bounded_label_name for slug-derived labels."
            )
            raise ValueError(msg)


def _bounded_label_name(prefix: str, value: str) -> str:
    """Return `<prefix><value>` capped at GitHub's 50-char label limit.

    When the full name fits, it's returned verbatim (no behavior change for
    short slugs). When it would overflow, the value is truncated and a short
    deterministic hash of the *full* value is appended so distinct long values
    don't collide. The label is an opaque routing key for the bridge, so a
    stable shortened form is fine — stable across runs because the hash is
    content-derived (#249).
    """
    name = f"{prefix}{value}"
    if len(name) <= MAX_LABEL_NAME_LEN:
        return name
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:6]
    # `max(0, …)` guards a pathologically long prefix making `keep` negative —
    # `value[:negative]` slices from the END, silently producing an over-length
    # label. Today only the 5-char `plan:`/`spec:` prefixes call this; the
    # LabelDef.__post_init__ length guard is the loud backstop otherwise.
    keep = max(0, MAX_LABEL_NAME_LEN - len(prefix) - 1 - len(digest))  # room for "-" + hash
    # Final clamp makes the ≤50 invariant hold for ANY prefix (a no-op for the
    # 5-char `plan:`/`spec:` callers, where the build is already exactly 50).
    return f"{prefix}{value[:keep]}-{digest}"[:MAX_LABEL_NAME_LEN]


# Queue lifecycle states (mutually exclusive — at most one on a given Issue).
# v3 taxonomy (super-fr split): protocol-owned `fr:*` labels, projected ONLY
# for phases that entered a runner queue (`fr apply --to <runner>`); plain
# tracking issues carry no lifecycle label.
FR_READY = LabelDef("fr:ready", "0E8AE6", "Queued for a runner to pick up")
FR_BLOCKED = LabelDef(
    "fr:blocked",
    "aaaaaa",
    "Blocked on dependency — waiting for predecessor phase(s) to complete",
)
MANUAL = LabelDef("manual", "BFBFBF", "Human-only; not routable to an agent")
FR_IN_PROGRESS = LabelDef("fr:in-progress", "D93F0B", "An agent is actively working on this")
FR_PR_READY = LabelDef("fr:pr-ready", "0E8A16", "PR is open; awaiting review")

# A triage scope's claim on an issue (spec 2026-10-06-triage-claims §3.C): the label
# beside a hidden marker comment naming the signer. Not a queue marker: it says which
# scope may act on the issue, not that a runner holds it.
FR_CLAIMED = LabelDef("fr:claimed", "5319E7", "Claimed by a triage scope; others keep hands off")

# Protocol-owned idempotency marker — set after the runner accepted the
# phase ("already handed to a runner, don't re-dispatch").
FR_SYNCED = LabelDef("fr:synced", "6A630D", "Handed to the runner")

# An issue whose fix has merged but whose post-merge acceptance row still waits
# for its walk (spec 2026-10-06-verification-strategies §F, R17). Not a queue
# marker: triage keeps it out of the ranked backlog, nothing dispatches on it.
FR_AWAITING_LIVE = LabelDef(
    "fr:awaiting-live",
    "FBCA04",
    "Merged; a post-merge acceptance row still awaits its live walk",
)

# An operator action that is owed (spec 2026-10-11-debt-engine R16, R21): a Test
# Plan step recorded `owed`, or a manual phase holding a plan. Filed by `fr
# archive`, closed by `fr journal resolve --state fixed`. Not a queue marker:
# triage keeps it out of the ranked backlog, nothing dispatches on it.
FR_OWED = LabelDef("fr:owed", "C5DEF5", "An operator action is owed (fr archive filed it)")

# The operator's merge approval on a batch PR (spec 2026-10-11-merge-train-safety §A, R1):
# every fr merge path merges only a PR carrying it at a head fr recorded. Never set by fr
# or an agent session; fr only creates the label and removes a voided one.
APPROVED_FR = LabelDef(
    "approved-fr",
    "0E8A16",
    "Operator approval: fr may merge this PR at its approved head",
)

# The operator's leave for the driver to approve a PR itself, in a repo whose `.fr/triage.yaml`
# lists `approvers:`. It counts only while one of them added it last. fr creates the label in the
# repo and never puts it on a PR.
PREAPPROVED_FR = LabelDef(
    "preapproved-fr",
    "0E8A16",
    "Operator: the merge queue may approve this PR at each green head",
)

# The DevOps stage's old words to the wave merge queue (spec 2026-11-19-wave-merge-queue R26),
# read only (gates-and-queue R29c, R29g): fr writes neither. An old `fr-queue:release` with its
# marker comment is read as the pass of `ops-pre` (`OPS_PRE_PASSED`, below); a recorded
# `fr-queue:postmerge-done` holds nothing.
QUEUE_RELEASE = LabelDef(
    "fr-queue:release",
    "0E8A16",
    "DevOps stage (old): the queue may land this PR at its head",
)
QUEUE_POSTMERGE_DONE = LabelDef(
    "fr-queue:postmerge-done",
    "0E8A16",
    "DevOps stage (old): the post-merge ops closed",
)

# The operator's admission of an outside author's issue (spec 2026-11-17-triage-intake R8):
# an issue that no login or association admits may still be batched when it carries this
# together with a trusted `fr-admit` marker pinned to its current text (triage-hardening R2).
# fr applies it only through `fr triage admit --yes`, as the operator; applying a label needs
# triage permission on GitHub, which an outside author lacks.
READY_FR = LabelDef("ready-fr", "5319E7", "Operator: admitted for batching by fr triage admit")

RUNNER_LABEL_COLOR = "1D76DB"


def runner_label(name: str) -> LabelDef:
    """`runner:<name>` — which registry runner a queued phase belongs to.

    Bounded like the other dynamic templates (#249)."""
    return LabelDef(
        _bounded_label_name("runner:", name)
        if len(f"runner:{name}") > MAX_LABEL_NAME_LEN
        else f"runner:{name}",
        RUNNER_LABEL_COLOR,
        f"Queued to the {name} runner",
    )


# The transitional dual-read of legacy vk-* spellings (LEGACY_QUEUE_ALIASES)
# was removed in migration step 7: the 2026-06 fleet sweep renamed every
# label GitHub-side, so old spellings no longer exist as live data. A stray
# legacy label is foreign data now — neither a queue marker nor managed.

# Templated label colors (name is dynamic)
SPEC_LABEL_COLOR = "5319E7"
PLAN_LABEL_COLOR = "B60205"
PHASE_LABEL_COLOR = "FBCA04"


def spec_label(slug: str) -> LabelDef:
    """Return the LabelDef for `spec:<slug>` — slug normalized (date prefix
    stripped), then capped at 50 chars (#249). Description keeps the raw slug."""
    return LabelDef(
        _bounded_label_name("spec:", normalize_label_slug(slug)),
        SPEC_LABEL_COLOR,
        f"Spec {slug}",
    )


def plan_label(slug: str) -> LabelDef:
    """Return the LabelDef for `plan:<slug>` — slug normalized (date prefix
    stripped), then capped at 50 chars (#249). Description keeps the raw slug."""
    return LabelDef(
        _bounded_label_name("plan:", normalize_label_slug(slug)),
        PLAN_LABEL_COLOR,
        f"Part of plan {slug}",
    )


def phase_label(n: int) -> LabelDef:
    """Return the LabelDef for `phase:<n>`."""
    return LabelDef(f"phase:{n}", PHASE_LABEL_COLOR, f"Plan phase {n}")


# Exit labels (spec 2026-10-14 exit-gates R7): what a run's PR is verified by and
# which post-merge gate holds it. `gate:<g>-passed` is the driver's/`fr gate
# pass`'s to write, so a sync never removes one.
VERIFICATION_PREFIX = "verification:"
GATE_PREFIX = "gate:"
PASSED_SUFFIX = "-passed"
VERIFICATION_LABEL_COLOR = "1D76DB"
GATE_LABEL_COLOR = "D93F0B"
GATE_PASSED_LABEL_COLOR = "0E8A16"


def verification_label(kind: str) -> LabelDef:
    """`verification:<kind>` — one kind of the run's exit."""
    return LabelDef(
        _bounded_label_name(VERIFICATION_PREFIX, kind),
        VERIFICATION_LABEL_COLOR,
        f"Verified by {kind}",
    )


def gate_label(gate: str, *, passed: bool = False) -> LabelDef:
    """`gate:<gate>` (held) or `gate:<gate>-passed` (the gate passed)."""
    if passed:
        return LabelDef(
            f"{GATE_PREFIX}{gate}{PASSED_SUFFIX}",
            GATE_PASSED_LABEL_COLOR,
            f"The {gate} gate passed",
        )
    return LabelDef(f"{GATE_PREFIX}{gate}", GATE_LABEL_COLOR, f"Held by the {gate} gate")


def _ops_pre_passed() -> LabelDef:
    from fr.gates import PRE_MERGE_GATE

    return gate_label(PRE_MERGE_GATE, passed=True)


# The pre-merge unit's pass (gates-and-queue R29c): `fr ops gate --gate ops-pre` adds it with a
# marker comment naming the verified head and patch-id; the driver counts it only when a
# write-access account added it and wrote the marker, and voids it when the diff moved.
OPS_PRE_PASSED = _ops_pre_passed()
PRE_PASS_LABELS = (OPS_PRE_PASSED.name, QUEUE_RELEASE.name)
"""The labels read as the pass of `ops-pre`, the new one first."""


def post_merge_passes(labels: Iterable[object] | None) -> tuple[str, ...]:
    """The pass labels of post-merge gates among *labels* (`gate:tester-passed`,
    `gate:ops-post[@<env>]-passed`, any `gate:<g>-passed` but `ops-pre`'s). Which of them
    count is `fr.triage.ops_pre_pass.vouched_passes`' to say."""
    return tuple(
        name for name in (str(n) for n in labels or ())
        if name.startswith(GATE_PREFIX) and name.endswith(PASSED_SUFFIX)
        and name not in PRE_PASS_LABELS
    )  # fmt: skip


def without_unvouched_passes(labels: Iterable[object], vouched: Iterable[str]) -> list[str]:
    """*labels* with each post-merge pass label not in *vouched* replaced by its hold
    (`gate:<i>-passed` by `gate:<i>`, in the pass label's own spelling): a pass that does not
    count is no pass, so its gate holds, also when the hold label it replaced is gone. One that
    names no gate instance is dropped, as before."""
    from fr.gates import is_instance, read_old_gate

    names = [str(n) for n in labels]
    drop = set(post_merge_passes(names)) - set(vouched)
    out: list[str] = []
    for name in names:
        kept: str | None = name
        if name in drop:  # a pass label that names no gate instance passes and holds nothing
            hold = name.removesuffix(PASSED_SUFFIX)
            kept = hold if is_instance(read_old_gate(hold.removeprefix(GATE_PREFIX))) else None
        if kept is not None and kept not in out:
            out.append(kept)
    return out


LABEL_MAX = 50
"""The forge's label length limit (GitHub's): fr writes no longer label name."""


def pass_spelling(gate: str, labels: Iterable[object]) -> tuple[str, str]:
    """The held and passed label names a pass of instance *gate* swaps on a PR carrying
    *labels* (R14): `gate:<gate>` and `gate:<gate>-passed`. An instance whose environment is
    longer than `fr.gates.ENV_MAX` has no new label that fits the forge's 50 (gates-and-queue
    R29a); only an old `gate:devops@<env>` hold has one, its own old `-passed`, which passes
    the same `ops-post` instance (R29b), so that is the swap (p1-r5); an old hold under its
    own name (`gate:tester@<env>`) passes as `-passed` when that fits `LABEL_MAX`. Any other
    raises `ValueError` naming the gate, the limit and the operator's pass by hand: fr never
    writes it."""
    from fr.gates import ENV_MAX, OLD_GATE_NAMES, GateInstance, env_fits

    instance = GateInstance.parse(gate)
    if instance.env is None or env_fits(instance.env):
        return gate_label(gate).name, gate_label(gate, passed=True).name
    have = {str(n) for n in labels}
    for old, new in OLD_GATE_NAMES.items():
        held = f"{GATE_PREFIX}{old}@{instance.env}"
        if new == instance.gate and (held in have or f"{held}{PASSED_SUFFIX}" in have):
            return held, f"{held}{PASSED_SUFFIX}"
    # lens l-errors-r2: a hold fr wrote before R29a, under the name it still has (tester),
    # passes in its own spelling while that fits the forge's limit
    held = f"{GATE_PREFIX}{gate}"
    passed = f"{held}{PASSED_SUFFIX}"
    if (held in have or passed in have) and len(passed) <= LABEL_MAX:
        return held, passed
    raise ValueError(
        f"environment {instance.env!r} of {instance.gate} has {len(instance.env)} characters, "
        f"over the {ENV_MAX} characters a new label allows: `{passed}` would not fit the "
        f"forge's label limit of {LABEL_MAX}, so fr writes no such label. Passing it by hand "
        f"is the operator's: removing `{held}` from the PR with a comment that says why"
    )


@dataclass(frozen=True)
class _GateLabels:
    """What a PR's gate labels say: the instances held (`gate:<i>`) and passed
    (`gate:<i>-passed`), the pre-merge gates held and passed (`gate:ops-pre`), and the
    malformed labels, with the base gate of each one that is a hold (`label -> gate`)."""

    held: frozenset[str]
    passed: frozenset[str]
    malformed_holds: Mapping[str, str]
    malformed: tuple[str, ...]
    pre_held: frozenset[str] = frozenset()
    pre_passed: frozenset[str] = frozenset()


def _gate_instances(names: Iterable[object] | None, *, old_pre: bool = True) -> _GateLabels:
    """The gate instances a PR's label *names* carry as `gate:<i>` and as `gate:<i>-passed`
    (spec 2026-11-29-tester-gate-walker R4), and the pre-merge gates (`gate:ops-pre`, spec
    2026-12-09-gates-and-queue R29a). A label naming no such gate (`gate:owner`) is not a
    gate label. An old name reads through `read_old_gate` (R29b): `gate:devops` is
    `ops-post`, and also `ops-pre` when *old_pre* says so (an open PR whose plan has a
    pre-merge op or cannot be read; the default fails closed); its `-passed` label passes the
    matching `ops-post` instance alone, never `ops-pre`, so an old hold and a new
    `ops-post` pass cancel. One that names such a gate, in any
    case, but does not parse (`gate:ops-post@Prod`, `gate:Ops-Post`, `gate:ops-pre@x`) is
    malformed (super-fr#1833): it is no instance, so nothing acts on it as one, but as a
    hold it keeps `gate_held` and `pre_merge_held` true, and as a pass it passes nothing, so
    a hand-written typo fails closed, never open."""
    from fr.gates import (
        OLD_GATE_NAMES,
        POST_MERGE_GATES,
        PRE_MERGE_GATE,
        PRE_MERGE_HOLD_GATES,
        GateInstance,
        gate_of,
        read_old_gate,
    )

    held: set[str] = set()
    passed: set[str] = set()
    pre_held: set[str] = set()
    pre_passed: set[str] = set()
    malformed_holds: dict[str, str] = {}
    malformed: list[str] = []
    for raw in names or ():
        name = str(raw)
        if not name.startswith(GATE_PREFIX):
            continue
        rest = name.removeprefix(GATE_PREFIX)
        into, pre_into = held, pre_held
        if rest.endswith(PASSED_SUFFIX):  # always the suffix, never part of an env name
            rest, into, pre_into = rest.removesuffix(PASSED_SUFFIX), passed, pre_passed
        if rest in PRE_MERGE_HOLD_GATES:
            pre_into.add(rest)
            continue
        # GitHub compares label names without case (d-r3): `gate:DevOps` is the old hold too.
        # An old `-passed` label passes ops-post alone: only R29c's pass passes ops-pre (p1-r3)
        if old_pre and into is held and rest.lower() in OLD_GATE_NAMES:  # a pre-merge op: no env
            pre_into.add(PRE_MERGE_GATE)
        try:
            into.add(str(GateInstance.parse(read_old_gate(rest))))
        except ValueError:
            base = read_old_gate(gate_of(rest).lower())
            if base not in POST_MERGE_GATES | PRE_MERGE_HOLD_GATES:
                continue
            malformed.append(name)
            if into is held:
                malformed_holds[name] = base
    return _GateLabels(
        frozenset(held),
        frozenset(passed),
        malformed_holds,
        tuple(sorted(malformed)),
        frozenset(pre_held),
        frozenset(pre_passed),
    )


def malformed_gate_labels(labels: Iterable[object] | None) -> tuple[str, ...]:
    """The labels of *labels* that name a gate but do not parse as a gate instance
    (`gate:ops-post@Prod`), sorted: each must be relabelled `gate:<gate>` or
    `gate:<gate>@<env>` (super-fr#1833)."""
    return _gate_instances(labels).malformed


def malformed_holds(labels: Iterable[object] | None) -> dict[str, str]:
    """Each malformed label of *labels* that is a hold (not `-passed`), with the gate it
    names: what keeps `gate_held` true until it is relabelled (super-fr#1833)."""
    return dict(sorted(_gate_instances(labels).malformed_holds.items()))


def held_gates(labels: Iterable[str]) -> frozenset[str]:
    """The post-merge gate instances a PR's *labels* hold unpassed: `gate:<i>` with no
    `gate:<i>-passed` beside it (exit-gates R13, R14; tester-gate-walker R4), an old name
    read as its new one (R29b). Only well-formed instances, which a caller may act on
    (pass, walk, name); whether the PR is held at all is `gate_held`, which a malformed
    hold also makes true."""
    read = _gate_instances(labels)
    return read.held - read.passed


def gate_held(labels: Iterable[object] | None) -> bool:
    """Whether *labels* hold the PR on any post-merge gate: an unpassed instance, or a
    malformed hold (`malformed_holds`) of a post-merge gate, which no pass releases
    (super-fr#1833). The one predicate a reader asks that only needs to know whether the
    gates settled."""
    from fr.gates import POST_MERGE_GATES

    read = _gate_instances(labels)
    malformed = {g for g in read.malformed_holds.values() if g in POST_MERGE_GATES}
    return bool(read.held - read.passed) or bool(malformed)


def pre_merge_held(labels: Iterable[object] | None, *, old_pre: bool = True) -> frozenset[str]:
    """The `PRE_MERGE_HOLD_GATES` a PR's *labels* hold unpassed (fr-ops R14,
    gates-and-queue R29a): `gate:ops-pre` with no `gate:ops-pre-passed`, and the gate a
    malformed hold names (super-fr#1833). An old `gate:devops` holds it too unless
    *old_pre* is False, which only a caller that read the PR's plan and found no pre-merge
    op may pass (R29b). The one predicate the merge path, the planner and the board read."""
    from fr.gates import PRE_MERGE_HOLD_GATES

    read = _gate_instances(labels, old_pre=old_pre)
    bases = (read.pre_held - read.pre_passed) | set(read.malformed_holds.values())
    return frozenset(b for b in bases if b in PRE_MERGE_HOLD_GATES)


def release_holds(labels: Iterable[object] | None) -> tuple[str, ...]:
    """What holds a final on a merged PR with *labels* (gates-and-queue R29a, super-fr#1833),
    as `fr release status` and the merge queue's waiting list both read it: an unpassed
    `gate:ops-pre` (its own label on the PR; an old `gate:devops` there is `ops-post` alone,
    R29b), every held post-merge instance, and each malformed hold by its label name. An
    `ops-pre` pass label counts as given: a caller that verifies passes (R29c) drops the ones
    it could not verify first."""
    names = [str(n) for n in labels or ()]
    early = sorted(g for g in pre_merge_held(names, old_pre=False) if GATE_PREFIX + g in names)
    bad = [name.removeprefix(GATE_PREFIX) for name in malformed_holds(names)]
    return (*early, *sorted(held_gates(names)), *bad)


def pre_merge_passed(labels: Iterable[object] | None, *, old_pre: bool = True) -> frozenset[str]:
    """The `PRE_MERGE_HOLD_GATES` a PR's *labels* record as passed (`gate:ops-pre-passed`;
    an old `gate:devops-passed` never is one, gates-and-queue R29b, R29c)."""
    return _gate_instances(labels, old_pre=old_pre).pre_passed


def awaiting_ops_pre(number: int) -> str:
    """The one line the planner, the board and the merge path say for a PR the ops-pre
    gate holds before merge (fr-ops R14, gates-and-queue R29a)."""
    from fr.gates import PRE_MERGE_GATE

    held = gate_label(PRE_MERGE_GATE).name
    passed = gate_label(PRE_MERGE_GATE, passed=True).name
    return (
        f"PR #{number} is awaiting DevOps: {held} holds its merge until {passed} "
        "(the queue lands it once the DevOps stage released it: `fr ops gate --run <id>`)"
    )


def passed_gates(labels: Iterable[str]) -> frozenset[str]:
    """The post-merge gate instances a PR's *labels* record as passed (`gate:<i>-passed`):
    the gates whose rows a close-out records and whose issues it closes (R15;
    tester-gate-walker R4). A malformed `-passed` label passes nothing (super-fr#1833)."""
    return _gate_instances(labels).passed


# Role-name → LabelDef map. Keys are the lifecycle slot names (snake_case);
# `.name` on each LabelDef is the GitHub label string (kebab-case). The
# diff/render projection looks up entries by GitHub name when computing
# label transitions.
LIFECYCLE: dict[str, LabelDef] = {
    "fr_ready": FR_READY,
    "fr_blocked": FR_BLOCKED,
    "manual": MANUAL,
    "in_progress": FR_IN_PROGRESS,
    "pr_ready": FR_PR_READY,
}

# Every name that marks a phase as queue-participating.
QUEUE_MARKER_NAMES: frozenset[str] = frozenset(
    {
        FR_READY.name,
        FR_BLOCKED.name,
        FR_IN_PROGRESS.name,
        FR_PR_READY.name,
        FR_SYNCED.name,
    }
)


def is_queued(observed_labels: frozenset[str] | set[str]) -> bool:
    """True iff the observed label set says this Issue entered a runner
    queue — any queue lifecycle label or a `runner:<name>` attribute."""
    return any(
        label in QUEUE_MARKER_NAMES or label.startswith("runner:") for label in observed_labels
    )
