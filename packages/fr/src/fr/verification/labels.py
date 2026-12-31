"""Sync a run's exit onto its PR's labels — spec 2026-10-14 exit-gates R7, §B.

`sync_exit_labels` makes the PR carry exactly one `verification:<kind>` label
per kind of the run's exit and one `gate:<gate>` label per post-merge gate. A
`gate:<g>-passed` label is the record of a passed gate and is never removed.
The caller chooses what a failure means: `deliver` refuses on it, the earlier
sync points only warn.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from fr.gatebackfill.close import CloseReport, close_gate_trackers
from fr.gates import (
    PRE_MERGE_HOLD_GATES,
    GateInstance,
    instance_order,
    is_instance,
    read_old_gate,
)
from fr.ghclient import (
    GhClient,
    HostRefusedError,
    UnsupportedForgeOperation,
    require_supported,
)
from fr.hostclient import FORGE_ERRORS, client_for
from fr.labels import (
    GATE_LABEL_COLOR,
    GATE_PASSED_LABEL_COLOR,
    GATE_PREFIX,
    PASSED_SUFFIX,
    VERIFICATION_PREFIX,
    LabelDef,
    gate_label,
    held_gates,
    malformed_holds,
    pass_spelling,
    verification_label,
)

if TYPE_CHECKING:
    from fr.run.model import RunState
    from fr.verification.lifecycle import Lifecycle

__all__ = [
    "CloseReport",
    "ForgeUndeterminable",
    "LabelSyncError",
    "PrNotFound",
    "SyncOutcome",
    "GATE_PASS_MARKER",
    "GatePass",
    "parse_gate_pass",
    "GateOrderRefused",
    "order_refusal",
    "walker_command",
    "close_gate_trackers",
    "desired_labels",
    "gate_pass_comment",
    "pass_gate",
    "pr_target",
    "sync_exit_labels",
]

_PR_URL = re.compile(r"^https?://[^/]+/(?P<repo>.+?)/(?:-/merge_requests|pulls?)/(?P<n>\d+)")


_FORGE_FAILURES: tuple[type[Exception], ...] = (*FORGE_ERRORS, HostRefusedError)


class LabelSyncError(Exception):
    """The PR's labels could not be synced (a forge refusal or an unreadable remap)."""


class PrNotFound(LabelSyncError):  # noqa: N818 — a kind of sync failure, not a fault
    """The run has no open PR to label (yet): not a failure for a caller that syncs early."""


class ForgeUndeterminable(PrNotFound):  # noqa: N818 — same family
    """Which forge the PR is on cannot be told (no `origin` remote): nothing to label."""


@dataclass(frozen=True)
class SyncOutcome:
    synced: bool
    warning: str | None = None
    added: tuple[str, ...] = ()
    removed: tuple[str, ...] = ()
    unknown: bool = False
    """The run's exit could not be read, so its labels are not known (`warning` says why)."""
    off: str | None = None
    """The setting that turned PR labels off (`fr.settings.ledger_block`), when it did."""


def desired_labels(kinds: frozenset[str], gates: frozenset[str]) -> list[LabelDef]:
    """The labels a PR with this exit carries: every kind, one `gate:<instance>` per
    post-merge gate instance (spec 2026-11-29-tester-gate-walker R5) and `gate:ops-pre` when
    the gates hold the merge (spec 2026-12-09-gates-and-queue R29a)."""
    held = sorted(g for g in gates if is_instance(g) or g in PRE_MERGE_HOLD_GATES)
    return [verification_label(k) for k in sorted(kinds)] + [gate_label(g) for g in held]


def _is_managed(name: str) -> bool:
    """A label this sync owns: a `verification:*` or an unpassed `gate:*`."""
    if name.startswith(VERIFICATION_PREFIX):
        return True
    return name.startswith(GATE_PREFIX) and not name.endswith(PASSED_SUFFIX)


def pr_target(
    repo_root: Path, state: RunState, pr: str | None, client: GhClient
) -> tuple[str, int]:
    """`(repo, number)` of the PR *pr* names (a URL or a number), else of the open PR of the
    run's branch. `ForgeUndeterminable` with no `origin`, `PrNotFound` with no open PR."""
    from fr._hosts import origin_slug

    slug = origin_slug(repo_root)
    if slug is None:  # a checkout with no `origin` has no forge to ask, whatever the PR ref
        raise ForgeUndeterminable("no `origin` remote, so the forge is unknown and no PR to label")
    ref = (pr or "").strip()
    if (m := _PR_URL.match(ref)) is not None:
        return m["repo"], int(m["n"])
    if ref.isdigit():
        return slug, int(ref)
    found = client.open_pr_for_head(slug, state.branch)
    if found is None:
        raise PrNotFound(f"no open PR for branch {state.branch!r} in {slug}")
    return slug, int(found["number"])


def sync_exit_labels(
    repo_root: Path,
    state: RunState,
    pr: str | None,
    *,
    client: GhClient | None = None,
    keep_passed: bool = False,
) -> SyncOutcome:
    """Bring the PR's `verification:*` / `gate:*` labels to the run's exit.

    These labels are the PR gate ledger, so `fr.settings.ledger_block` decides: a no-op
    under `forge.labels: off` (`SyncOutcome.off` names it); `tracking: none` does not
    stop them (R9). `SyncOutcome.warning` carries a forge that cannot
    label a PR (`UnsupportedForgeOperation`); `SyncOutcome.unknown` an exit that cannot
    be read (the section or matrix is `fr plan self-review`'s to report), which a caller
    that needs the labels treats as a failure. `ForgeUndeterminable` / `PrNotFound` say
    there is no forge or no open PR to label; any other forge failure, or an unreadable
    remap, raises `LabelSyncError`. With *keep_passed* (`fr ops publish`), a hold whose
    `-passed` label is on the PR is not added again: that pass still stands.

    A schema-2 run's obligations marker (`publish_obligations`) is published whether or not
    labels are on or the forge can label a PR: it is what the readers hold on. Where it
    cannot be published (no forge to ask, or one that cannot find the PR) while the run owes
    something, or what it owes cannot be read, this raises a plain `LabelSyncError`, never
    `ForgeUndeterminable`, so delivery holds. Under the stealth placement the target takes no
    comment (R7), so nothing is published there and nothing holds delivery for it; the
    post-merge gates hold where stealth forbids their pass (§D).
    """
    from fr.acceptance.model import AcceptanceError
    from fr.placement.forge_guard import in_stealth
    from fr.run.model import workflow_schema
    from fr.settings import ledger_block
    from fr.verification.exit import run_exit
    from fr.verification.spec_section import SectionError

    off = ledger_block(repo_root, "labels")
    typed = workflow_schema(state) == 2 and not in_stealth(repo_root)
    if off is not None and not typed:
        return SyncOutcome(synced=False, off=off)
    try:
        gh = client if client is not None else client_for(repo_root)
        repo, number = pr_target(repo_root, state, pr, gh)
    except UnsupportedForgeOperation as e:
        if typed:
            _hold_unpublished(repo_root, state, str(e))
        return SyncOutcome(synced=False, warning=f"PR labels not synced: {e}", off=off)
    except ForgeUndeterminable as e:  # no PR found stays `PrNotFound`, which deliver refuses
        if typed:
            _hold_unpublished(repo_root, state, str(e))
        raise
    except _FORGE_FAILURES as e:
        raise LabelSyncError(str(e)) from e
    try:
        exit_ = run_exit(repo_root, state)
    except (SectionError, AcceptanceError, OSError, ValueError) as e:
        return SyncOutcome(
            synced=False,
            unknown=True,
            warning=f"PR labels not synced: the exit cannot be read: {e}",
        )
    if off is not None:
        publish_obligations(repo_root, state, exit_.gates, gh, repo, number)
        return SyncOutcome(synced=False, off=off)
    if exit_.remap_problem:
        raise LabelSyncError(
            f"the gate remap is unreadable, so the exit is not known: {exit_.remap_problem}"
        )
    want = desired_labels(exit_.kinds, exit_.gates)
    try:
        require_supported(gh, "edit_pr_labels")  # else it would create labels for nothing
        have = {str(n) for n in gh.pr_view(repo, number).get("labels") or []}
        names = {d.name for d in want}
        add = frozenset(
            n for n in names - have if not (keep_passed and f"{n}{PASSED_SUFFIX}" in have)
        )
        remove = frozenset(n for n in have if _is_managed(n) and n not in names)
        if add:  # a definition is written on the repo, so only one the PR is about to need
            gh.ensure_labels(repo, [d for d in want if d.name in add])
        if add or remove:
            gh.edit_pr_labels(repo, number, add=add, remove=remove)
    except UnsupportedForgeOperation as e:
        if typed:
            publish_obligations(repo_root, state, exit_.gates, gh, repo, number)
        return SyncOutcome(synced=False, warning=f"PR labels not synced: {e}")
    except _FORGE_FAILURES as e:
        raise LabelSyncError(str(e)) from e
    if typed:
        publish_obligations(repo_root, state, exit_.gates, gh, repo, number)
    return SyncOutcome(synced=True, added=tuple(sorted(add)), removed=tuple(sorted(remove)))


def _hold_unpublished(repo_root: Path, state: RunState, why: str) -> None:
    """Raise `LabelSyncError` when schema-2 *state* owes typed obligations that cannot be
    published (*why*: no forge to ask, or one that cannot find the PR), or cannot tell what
    it owes: nothing could ever pass them. Returns for a run that owes nothing."""
    from fr.settings import SettingsError
    from fr.verification.exit import run_exit
    from fr.verification.lifecycle import run_owed

    try:
        owed = run_owed(repo_root, state, run_exit(repo_root, state).gates)
    except (ValueError, OSError, SettingsError) as e:
        raise LabelSyncError(
            f"run {state.run}'s typed obligations cannot be read ({e}), and {why}"
        ) from e
    if owed is not None and (owed.pre or owed.post):
        owes = ", ".join(("ops-pre",) * owed.pre + owed.post)
        raise LabelSyncError(
            f"run {state.run} owes {owes}, and its obligations cannot be published: {why}; "
            "nothing could pass them"
        )


def publish_obligations(
    repo_root: Path, state: RunState, gates: Iterable[str], gh: GhClient, repo: str, number: int
) -> None:
    """Post a schema-2 run's obligations marker on its PR (spec 2026-12-batch-workflow-solo
    §D) unless this run's latest trusted marker, the one every lifecycle reader joins passes
    against, already says the same: a removed label cannot erase it. A run that owes nothing
    posts nothing, unless an earlier delivery published obligations, which `pre=no
    post=none` then replaces. Raises `LabelSyncError` when the source cannot be read, or the
    repo turned the forge's comments off while something is owed or an earlier marker must
    be replaced: the published obligations would be wrong, so delivery holds."""
    from fr.settings import SettingsError, ledger_block
    from fr.triage.approval import marker_writer, read_lifecycle_markers
    from fr.triage.label_trust import Trusted, TrustReader, self_trusted
    from fr.verification.lifecycle import (
        ObligationsUnknownError,
        owed_marker,
        parse_owed,
        run_owed,
    )

    try:
        owed = run_owed(repo_root, state, gates)
    except (ValueError, OSError, SettingsError) as e:
        raise LabelSyncError(f"the run's typed obligations cannot be read: {e}") from e
    if owed is None:
        return
    owes = owed.pre or bool(owed.post)
    off = ledger_block(repo_root, "comments")
    if off is not None and owes:
        raise LabelSyncError(
            f"run {state.run} owes {', '.join(('ops-pre',) * owed.pre + owed.post)}, and {off}: "
            "its obligations cannot be published, so nothing can pass them"
        )
    body = f"{owed_marker(owed)}\nTyped obligations of run `{state.run}`: nothing passes them "
    body += "but a pass bound to this run and digest."
    try:
        comments = gh.list_issue_comments(repo, number)
        reader = TrustReader(gh, repo)
        # this run's own source decides its markers; another run's say what they say
        life = read_lifecycle_markers(
            comments, marker_writer(reader), lambda name: owed if name == state.run else None
        )
        latest = life.owed.get(state.run)  # what every reader takes for this run
        if latest == owed or (not owes and (latest is None or not (latest.pre or latest.post))):
            return
        if off is not None:
            raise LabelSyncError(
                f"run {state.run} now owes nothing, and {off}: its earlier obligations cannot "
                "be replaced, so they would hold the PR"
            )
        # a marker from an account the readers do not trust is read by none of them: they
        # would fall back to labels, so the marker would publish nothing
        verdict = self_trusted(reader)
        if not isinstance(verdict, Trusted):
            raise LabelSyncError(
                f"the obligations of run {state.run} were not published: the account fr posts "
                f"as is not one the readers trust ({verdict.line()})"
            )
        # A later delivery replaces this run's own latest marker in place, so the PR keeps one
        # digest for the run: a second would hold every reader that cannot read its source.
        ours = [
            c
            for c in comments
            if (o := parse_owed(str(c.get("body") or ""))) is not None and o.run == state.run
        ]
        if ours and ours[-1].get("id") and ours[-1].get("author") == gh.viewer_login():
            gh.edit_issue_comment(repo, int(str(ours[-1]["id"])), body)
        else:
            gh.comment_pr(repo, number, body)
    except ObligationsUnknownError as e:
        raise LabelSyncError(f"the obligations published on PR #{number}: {e}") from e
    except UnsupportedForgeOperation as e:
        raise LabelSyncError(f"the obligations of run {state.run} were not published: {e}") from e
    except _FORGE_FAILURES as e:
        raise LabelSyncError(str(e)) from e


GATE_PASS_MARKER = "<!-- fr:gate-pass "
"""How a gate-pass comment begins (`<!-- fr:gate-pass <gate> -->`): the collected
close-out reads it back as the evidence of the pass (exit-gates R15 step 2)."""


WALKS = ("ran", "owed")
"""What a gate pass says of its walks (spec 2026-12-03-metadata-off-product-branch R7): they
ran, or they are still owed, tracked by an issue."""

_ISSUE_REF = r"[\w.-]+/[\w.-]+#\d+"
_GATE_PASS_RE = re.compile(
    r"<!-- fr:gate-pass (?P<gate>\S+)(?: walks=(?P<walks>\S+))?"
    r"(?: tracker=(?P<tracker>\S+))?"
    r"(?: run=(?P<run>[A-Za-z0-9][A-Za-z0-9._-]*) landing=(?P<landing>[0-9a-f]{7,64})"
    r" obligations=(?P<obligations>[0-9a-f]{64}))? -->"
)


@dataclass(frozen=True)
class Qualifier:
    """What binds a pass to one schema-2 run (spec 2026-12-batch-workflow-solo §D): the run,
    the landing it was walked for (the PR's merged head) and the reviewed obligations."""

    run: str
    landing: str
    obligations: str


@dataclass(frozen=True)
class GatePass:
    """A gate-pass comment's marker, read back (R7): the instance, whether its walks ran or
    are owed, and the tracker issue (`owner/repo#n`) of owed walks; for a schema-2 run the
    run, landing and obligations digest it is bound to."""

    gate: str
    walks: str = "ran"
    tracker: str | None = None
    run: str | None = None
    landing: str | None = None
    obligations: str | None = None

    @property
    def qualified(self) -> bool:
        return self.run is not None


def gate_pass_comment(
    gate: str,
    why: str,
    *,
    walks: str = "ran",
    tracker: str | None = None,
    qualifier: Qualifier | None = None,
) -> str:
    """The PR comment that records what passed *gate* (R14): its first line the marker,
    naming whether the walks ran or are owed and, when owed, the tracker (R7), and the run,
    landing and obligations a schema-2 pass is bound to."""
    fields = f" walks={walks}" + (f" tracker={tracker}" if tracker else "")
    if qualifier is not None:
        q = qualifier
        fields += f" run={q.run} landing={q.landing} obligations={q.obligations}"
    return f"{GATE_PASS_MARKER}{gate}{fields} -->\nThe **{gate}** gate passed: {why}"


def _already_posted(client: GhClient, repo: str, pr: int, want: GatePass) -> bool:
    """Whether fr already posted *want* on PR *pr*: a comment by the viewer whose marker
    reads exactly *want* (review p4-r5). Another author's marker, or fr's own for other
    walks or another tracker, does not stand in for this pass's record; a viewer the forge
    cannot name counts nothing, so the comment is posted."""
    try:
        me = client.viewer_login()
    except UnsupportedForgeOperation:
        me = None
    if not me:
        return False
    return any(
        c.get("author") == me and parse_gate_pass(str(c.get("body") or "")) == want
        for c in client.list_issue_comments(repo, pr)
    )


def parse_gate_pass(body: str) -> GatePass | None:
    """The marker of a gate-pass comment *body*, or None when its first line is none. The
    old marker (`<!-- fr:gate-pass <gate> -->`) reads as `walks=ran`, its meaning then; an
    owed pass names its tracker. Any other first line, or a field fr never writes, is None."""
    first = (body or "").lstrip().split("\n", 1)[0].rstrip()
    m = _GATE_PASS_RE.fullmatch(first)
    gate = read_old_gate(m["gate"]) if m is not None else ""  # R29b: an old marker reads too
    if m is None or not is_instance(gate):
        return None
    walks = m["walks"] or "ran"
    tracker = m["tracker"]
    if walks not in WALKS or (tracker is not None and not re.fullmatch(_ISSUE_REF, tracker)):
        return None
    if (walks == "owed") != (tracker is not None):
        return None
    if m["run"] is not None and walks != "ran":
        return None  # a typed obligation is never discharged with its walks owed
    return GatePass(gate, walks, tracker, m["run"], m["landing"], m["obligations"])


class GateOrderRefused(Exception):  # noqa: N818 — a refusal, not a fault
    """`pass_gate` wrote nothing: the instance may not pass yet (`order_refusal` says why)."""


def walker_command(instance: str, run: str | None = None) -> str:
    """The command that walks *instance* (spec 2026-11-29-tester-gate-walker R6, R22)."""
    walker = "tester" if GateInstance.parse(instance).gate == "tester" else "ops"
    return f"fr {walker} gate --run {run or '<id>'}"


def order_refusal(
    labels: Iterable[str],
    envs: tuple[str, ...] | None,
    instance: str,
    *,
    run: str | None = None,
    planless: bool = False,
    pr: int | None = None,
) -> str | None:
    """Why *instance* may not pass on a PR carrying *labels*, or None (spec
    2026-11-29-tester-gate-walker R6, R6a). *envs* is the run's spec's environment order,
    None when no run or no readable section gives one. When neither the labels nor the
    instance name an environment, nothing is checked, as before environments existed. Else
    an environment no declared order holds refuses, and so does an instance earlier in R3's
    order that the labels still hold, naming it and the command that walks it (*run*). A
    *planless* run has no DevOps stage: its earlier ops-post instance is passed by the
    commands of `ops_post_route`, on PR *pr*."""
    target = GateInstance.parse(instance)
    if bad := malformed_holds(labels):
        # super-fr#1833: a mistyped hold is no instance, so its place in the order cannot be
        # read and it may come before *instance*: nothing passes until it is relabelled
        return (
            f"{', '.join(bad)} is not a gate instance, so where it falls in the gate order "
            "cannot be read: relabel it `gate:<gate>` or `gate:<gate>@<env>` first"
        )
    held = held_gates(labels)
    named = [GateInstance.parse(h) for h in sorted(held | {str(target)})]
    scoped = [i for i in named if i.env is not None]
    if not scoped:
        return None
    if envs is None:
        return (
            f"gate:{scoped[0]} is scoped to an environment, and no run's spec gives the "
            "environment order: the order of its gates cannot be checked"
        )
    undeclared = [i for i in scoped if i.env not in envs]
    if undeclared:
        declared = ", ".join(envs) or "none"
        return (
            f"gate:{undeclared[0]} names environment {undeclared[0].env!r}, which the run's "
            f"spec does not declare (environments: {declared})"
        )
    order = [str(i) for i in instance_order(envs)]
    for earlier in order[: order.index(str(target))]:
        if earlier in held:
            if planless and GateInstance.parse(earlier).gate != "tester":
                from fr.run.followup import ops_post_route

                first = f"pass it first: {ops_post_route(run or '<id>', pr, earlier)}"
            else:
                first = f"walk it first (`{walker_command(earlier, run)}`)"
            return (
                f"gate:{earlier} still holds the PR and comes before {target} in the gate "
                f"order: {first}"
            )
    return None


def pass_gate(
    client: GhClient,
    repo: str,
    pr: int,
    gate: str,
    *,
    why: str,
    comment: bool = True,
    labels: Iterable[str] | None = None,
    envs: tuple[str, ...] | None = None,
    run: str | None = None,
    planless: bool = False,
    walks: str = "ran",
    tracker: str | None = None,
    qualifier: Qualifier | None = None,
    life: Lifecycle | None = None,
    on_pr: Iterable[str] | None = None,
) -> tuple[str, ...]:
    """R14, both routes: swap PR *pr*'s `gate:<gate>` for `gate:<gate>-passed` and comment
    what passed it, and whether its walks ran or are owed (*walks*, *tracker*: R7). The
    merged PR's labels are the gate ledger, so a pass needs no commit.
    *life* is what the PR's trusted comments publish (`fr.verification.lifecycle`). When a
    schema-2 run published typed obligations owing *gate*, only a *qualifier*'d pass of one
    of those runs passes, and the label moves only once every run owing it passed (the
    complete join): the runs still owing it are returned, and the label stays held. An
    unqualified pass of such an instance raises `GateOrderRefused`: nothing is written.
    Forge failures propagate: the caller decides what one means.
    *gate* is an instance; before any write `order_refusal` over the PR's *labels* (read
    from the forge when not given), the run's *envs* and whether it is *planless* raises
    `GateOrderRefused` (spec
    2026-11-29-tester-gate-walker R6, R6a): `fr gate pass` and the driver share this check.
    The comment goes FIRST and the labels after (p4-r4): a failed comment leaves the
    gate held, so the pass is retried and its record is never lost; a comment already
    carrying this gate's marker (a pass whose swap failed) is not posted twice.
    With *comment* False (`forge.comments: off`, R9) only the labels move.
    *labels* are the PR's counted labels (`fr.triage.ops_pre_pass.counted_labels`), *on_pr*
    the ones on the PR; each is read when not given, and a count that cannot be read raises
    `OpsPreUnreadError` before any write. A pass label on the PR that does not count
    (spec 2026-12-batch-only-operator-approves R8) is first swapped back for its hold: adding a
    label that is already on records nobody, so only a new add makes the pass count. The hold is
    added before the pass is removed, so a failure at any point leaves the gate held.
    """
    gate = read_old_gate(gate)  # R29b: the old name is written only by `pass_spelling`
    owers: tuple[str, ...] = ()
    if life is not None and life.typed:
        owers = _typed_owers(life, gate, qualifier)
    if labels is not None and on_pr is None:
        on_pr = labels  # the caller's labels are the ones on the PR
    if labels is None or on_pr is None:
        read = client.pr_view(repo, pr).get("labels")
        if read is None:  # unread, never "no labels" (review p2-r1): the order is unknown
            raise GateOrderRefused(
                f"PR #{pr}'s labels could not be read, so the gate order cannot be checked: "
                "nothing was passed; try again"
            )
        on_pr = [str(n) for n in read] if on_pr is None else on_pr
        if labels is None:
            from fr.triage.ops_pre_pass import counted_labels

            labels = counted_labels(client, repo, pr, list(on_pr))  # a failed read propagates
    refused = order_refusal(labels, envs, gate, run=run, planless=planless, pr=pr)
    if refused is not None:
        raise GateOrderRefused(refused)
    require_supported(client, "edit_pr_labels")  # before the first write
    labels = list(labels)
    # before any write (p1-r5): an old long-env hold passes in its own spelling, and a new
    # label that would not fit is never written (ValueError)
    held, passed_name = pass_spelling(gate, labels)
    if passed_name in set(on_pr) and passed_name not in labels:  # R8: an uncounted pass
        client.ensure_labels(repo, [LabelDef(held, GATE_LABEL_COLOR, f"Held by the {gate} gate")])
        if held not in set(on_pr):  # its own write: a forge may apply one edit in part
            client.edit_pr_labels(repo, pr, add=frozenset({held}), remove=frozenset())
        client.edit_pr_labels(repo, pr, add=frozenset(), remove=frozenset({passed_name}))
        labels = [*labels, held] if held not in labels else labels
    q = qualifier
    want = GatePass(gate, walks, tracker, *((q.run, q.landing, q.obligations) if q else ()))
    posted = not comment or _already_posted(client, repo, pr, want)
    if not posted:
        client.comment_pr(
            repo, pr, gate_pass_comment(gate, why, walks=walks, tracker=tracker, qualifier=q)
        )
    left = tuple(r for r in owers if q is None or r != q.run)
    if left:  # the complete join: another run still owes this instance
        return left
    passed = LabelDef(passed_name, GATE_PASSED_LABEL_COLOR, f"The {gate} gate passed")
    client.ensure_labels(repo, [passed])
    # a typed pass may find the hold already removed or moved by hand (review p5-r3)
    remove = frozenset({held}) if held in labels or not (life and life.typed) else frozenset()
    client.edit_pr_labels(repo, pr, add=frozenset({passed.name}), remove=remove)
    return ()


def _typed_owers(life: Lifecycle, gate: str, qualifier: Qualifier | None) -> tuple[str, ...]:
    """The runs that owe *gate* by their published obligations and have not passed it;
    refuses (`GateOrderRefused`) an unqualified pass of a typed instance, a qualifier for a
    run that does not owe it, or one bound to a superseded declaration."""
    from fr.verification.lifecycle import instance_owers

    if qualifier is None:
        if any(gate in o.post for o in life.owed.values()):
            raise GateOrderRefused(
                f"{gate} is owed by typed obligations of run(s) "
                f"{', '.join(sorted(r for r, o in life.owed.items() if gate in o.post))}: pass "
                "it for each run with `fr gate pass --run <id>` (its walker does); nothing was "
                "passed"
            )
        return ()
    owed = life.owed.get(qualifier.run)
    if owed is None or gate not in owed.post:
        raise GateOrderRefused(
            f"run {qualifier.run} published no obligation {gate} on this PR: an unbound pass "
            "discharges nothing; nothing was passed"
        )
    if owed.digest != qualifier.obligations:
        raise GateOrderRefused(
            f"run {qualifier.run}'s obligations changed since this pass was walked: walk "
            f"{gate} again for the reviewed declaration; nothing was passed"
        )
    return instance_owers(life, gate, qualifier.landing)
