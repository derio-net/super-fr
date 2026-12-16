"""The collected close-out (spec 2026-10-14-exit-gates R15, R16, §E).

`fr triage batch closeout` closes out every landed batch that is not gated, not held and
not yet closed out, in ONE session and ONE housekeeping PR, on the branch
`chore/closeout-<YYYY-MM-DD>-<n>`. For each batch, in order:

1. `fr isolation verify-merge --branch <b> --default-branch <default>`: exit 1 (not
   verified) holds the batch; an exit 2 saying the merged branch's ref cannot be resolved
   (deleted at merge) disproves nothing and goes on; any other exit 2 is transient;
2. a batch whose gates passed: `fr closeout outcome --ran --evidence <gate-pass comment>`
   for each Test Plan step with no outcome yet;
3. `fr archive --branch <b> --no-issues` (finding filing moved to `deliver`, R10).

A batch whose step fails, or that could not be read, is reset to where it started and
moves nothing. A deterministic failure (verify-merge exit 1, an archive refusal, an
unreadable matrix or section) gets a durable `closeout_hold` event (the reason and the
item); a transient one (any other) leaves the batch owed and is only reported. Then
one commit, one push and one PR whose body lists its member batches in an
informational block (`MEMBERS_MARKER`) and carries one `Closes <owner/repo#n>` line per issue a
passed gate's rows cite (never one a narrowing decision names), so those issues close
when the PR merges, not before. Only after the PR is open does each included batch get
its `closeout` event, whose `archive` is the shared branch.

This module decides and sequences; it runs nothing itself. The worktree (`CloseoutTree`,
`fr.triage.gitseam.Worktree`) runs git and this `fr`, and the forge is the `GhClient`
adapter, so the batch modules' forge and git tripwires hold here too.
"""

from __future__ import annotations

import re
import shlex
from collections.abc import Callable, Collection, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal, Protocol

from fr.gates import POST_MERGE_OPS_GATE as OPS
from fr.git_policy.writer import RemoteWrite, RemoteWriteGate
from fr.labels import gate_held
from fr.settle.managed import MANAGED_SENTENCE
from fr.triage.batch import derive_batch_stage
from fr.triage.batch_drive import (
    LANDED,
    closeout_hold,
    closeout_of,
    collected_branch,
    collected_name,
    fact_ledger_unknown,
    fact_ledgers,
    next_collected,
)
from fr.triage.batch_drive_types import Action, GatedRow
from fr.triage.gitseam import GitError
from fr.triage.model import Batch, CollectedCloseout, Facts

if TYPE_CHECKING:
    from fr.triage.batch_drive import Snapshot
    from fr.verification.labels import GatePass

__all__ = [
    "MEMBERS_MARKER",
    "CloseoutForge",
    "CloseoutResult",
    "CloseoutTree",
    "GatePassComments",
    "Member",
    "Step",
    "closeout_owed",
    "closeout_title",
    "closes_from_body",
    "collected_branch",
    "collected_name",
    "execute",
    "gate_pass_read",
    "handback_brief",
    "issues_to_close",
    "link_steps",
    "member_steps",
    "migrate_args",
    "members_from_body",
    "next_collected",
    "owed_gates",
    "owned_stale",
    "plan_lines",
    "REFUSED_HOLD",
    "UNREAD_CLONE",
    "UNREAD_PLACEMENT",
    "UNREAD_PLACEMENT",
    "hold_text",
    "quiet_closeout",
    "ran_steps",
    "recorded_closes",
    "step_ranges",
]

StepKind = Literal["verify-merge", "outcome", "link", "archive"]

MEMBERS_MARKER = "<!-- fr:closeout-members "
"""How the housekeeping PR body's member block begins (`<!-- fr:closeout-members a,b -->`):
informational only; membership is what the verb records on the marker (p6b-r3)."""

UNRESOLVABLE_REF = "cannot resolve branch ref"
"""verify-merge's words for a merged branch gone everywhere: its one tolerated exit 2."""

_MEMBERS_RE = re.compile(r"<!-- fr:closeout-members ([a-z0-9,-]*) -->")
_CLOSES_RE = re.compile(r"^Closes ([\w.-]+/[\w.-]+#\d+)$", re.M)


class CloseoutTree(Protocol):
    """The scratch worktree the close-out runs in (`gitseam.Worktree`)."""

    def head(self) -> str: ...

    def run_fr(self, args: list[str]) -> tuple[int, str]: ...

    def reset_hard(self, sha: str) -> None: ...

    def squash_all(self, base: str, message: str) -> str | None: ...

    def stale_artifacts(self) -> list[str]: ...

    def archive_moves(self, branch: str, default_ref: str) -> list[str] | None:
        """The live artifact paths `fr archive --branch <branch>` would move (its own
        classification of what the branch changed), or None when they cannot be read."""
        ...

    def commit_paths(self, paths: list[str], message: str) -> str | None: ...

    def push(self, branch: str, *, force: bool = False) -> None: ...


class GatePassComments(Protocol):
    """The forge read the gate-pass evidence makes (the `GhClient` adapter's method)."""

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]: ...

    def viewer_login(self) -> str: ...


class CloseoutForge(Protocol):
    """The forge write the close-out makes (the `GhClient` adapter's method)."""

    def pr_create(self, repo: str, *, head: str, base: str, title: str, body: str) -> int: ...


@dataclass(frozen=True)
class Member:
    """One batch of a collected close-out, as the command read it.

    `run` is None for a batch with no run cursor (a debug batch): it still verifies its
    merge and archives. `passed` are the merged PR's passed post-merge gates; `evidence`
    the gate-pass comment's URL; `missing` the Test Plan steps with no outcome yet;
    `closes` the issues (`owner/repo#n`) the passed gates' rows cite, narrowed ones
    already removed (`issues_to_close`).

    Spec 2026-12-03-metadata-off-product-branch R7: `owed` the passed gates whose pass
    says the walks are still owed, each with its tracker; `step_gates` each missing step's
    gate tag (an untagged step is absent); `rows` the run's gated rows; `feature` the
    run's spec slug, which a link amendment names."""

    batch: str
    branch: str
    run: str | None = None
    passed: tuple[str, ...] = ()
    evidence: str | None = None
    missing: tuple[int, ...] = ()
    closes: tuple[str, ...] = ()
    owed: tuple[tuple[str, str], ...] = ()
    step_gates: tuple[tuple[int, str], ...] = ()
    rows: tuple[GatedRow, ...] = ()
    feature: str | None = None


@dataclass(frozen=True)
class Step:
    kind: StepKind
    argv: tuple[str, ...]  # the `fr` arguments

    @property
    def line(self) -> str:
        return "fr " + shlex.join(self.argv)


@dataclass(frozen=True)
class CloseoutResult:
    branch: str
    done: tuple[str, ...]  # batch ids closed out, in order
    held: tuple[tuple[str, str], ...]  # (batch id, why): moved nothing, a hold event
    pr: int | None = None
    head: str | None = None  # the pushed head
    skipped: tuple[tuple[str, str], ...] = ()  # transient failures: owed still, no event


def closeout_owed(
    batches: Sequence[Batch],
    facts: Facts,
    closeouts: Iterable[CollectedCloseout] = (),
    *,
    named: Collection[str] = (),
    reserved: Collection[str] = (),
    resuming: str | None = None,
) -> list[Batch]:
    """R15's batches: landed, not gated, and not closed out (no close-out event, or one
    whose collected PR was closed unmerged). A batch held by an earlier close-out is owed
    only when *named* (the explicit retry). A landed batch whose merged PR's labels could
    not be read is not known ungated (p4-r1), so it waits. A batch whose close-out is the
    one on branch *resuming* is still that close-out's own work (gh#1496: its session
    re-records the head)."""
    stages = {b.id: derive_batch_stage(b, facts) for b in batches}
    ledgers = fact_ledgers(batches, facts, stages)
    unknown = fact_ledger_unknown(batches, facts, stages)
    markers = tuple(closeouts)
    out: list[Batch] = []
    for b in batches:
        if stages[b.id] not in LANDED or b.id in unknown:
            continue
        event = closeout_of(b, markers)
        if event is not None and (resuming is None or event.archive != resuming):
            continue
        if closeout_hold(b) is not None and b.id not in named:
            continue
        if b.id in reserved:  # another collected close-out under way plans it (p6b-r7)
            continue
        ledger = ledgers.get(b.id)
        if ledger is not None and gate_held(ledger.labels):
            continue
        out.append(b)
    return out


def step_ranges(numbers: Sequence[int]) -> list[str]:
    """`fr closeout outcome --step` values: consecutive numbers folded to `N-M`."""
    out: list[str] = []
    for n in sorted(set(numbers)):
        if out and int(out[-1].rpartition("-")[2]) == n - 1:
            lo = out[-1].partition("-")[0]
            out[-1] = f"{lo}-{n}"
        else:
            out.append(str(n))
    return out


def issues_to_close(cited: Iterable[str], *, narrowed: Iterable[str]) -> tuple[str, ...]:
    """The issues to close: *cited*, never one a narrowing decision names (compared
    case-insensitively, as GitHub matches owner and repo)."""
    never = {n.lower() for n in narrowed}
    return tuple(dict.fromkeys(c for c in cited if c.lower() not in never))


def member_steps(m: Member, default: str) -> tuple[Step, ...]:
    """R15's steps for one batch, in order (the issue closes ride the PR body)."""
    verify = ("isolation", "verify-merge", "--repo", ".", "--branch", m.branch,
              "--default-branch", default)  # fmt: skip
    steps = [Step("verify-merge", verify)]
    if m.passed and m.run and m.evidence:
        ran = ran_steps(m)
        steps += [
            Step(
                "outcome",
                (
                    "closeout",
                    "outcome",
                    "--run",
                    m.run,
                    "--step",
                    r,
                    "--ran",
                    "--evidence",
                    m.evidence,
                ),
            )  # fmt: skip
            for r in step_ranges(ran)
        ]
        steps += link_steps(m)
    steps.append(Step("archive", ("archive", "--branch", m.branch, "--no-issues")))
    return tuple(steps)


def ran_steps(m: Member) -> list[int]:
    """The missing steps the close-out records as run (R7): every one whose effective gate
    (its tag, else the unscoped ops-post instance when devops passed, else tester's, as
    `fr.ops.testplan.effective_step_gate`) is not a gate whose walks are owed."""
    owed = {g for g, _ in m.owed}
    if not owed:
        return list(m.missing)
    tags = dict(m.step_gates)
    fallback = next((g for g in (OPS, "tester") if g in m.passed), None)
    return [n for n in m.missing if tags.get(n, fallback) not in owed]


def link_steps(m: Member) -> list[Step]:
    """One link-only `fr acceptance set-status --issue <tracker>` per row of a gate whose
    walks are owed (R7), unless the row already cites it: the row stays walk-owed, tracked.
    Under quiet and stealth the amendment lands in the merged feature's `after-merge/` directory
    (R6)."""
    if not m.feature:
        return []
    out: list[Step] = []
    for gate, tracker in m.owed:
        for row in m.rows:
            if row.gate == gate and tracker not in row.issues:
                argv = ("acceptance", "set-status", "--id", row.id, "--issue", tracker,
                        "--feature", m.feature)  # fmt: skip
                out.append(Step("link", argv))
    return out


def owed_gates(
    passes: Iterable[GatePass], ledger: Iterable[tuple[str, str]] = ()
) -> tuple[tuple[str, str], ...]:
    """(gate, tracker) for each gate whose walks are owed (R7): the latest of fr's
    gate-pass comments for that gate says so, or the `after-merge/` directory's record does
    (*ledger*, the record a pass leaves under `forge.comments: off`, review p4-r9). Owed wins."""
    latest = {p.gate: p for p in passes}
    out = {g: p.tracker for g, p in latest.items() if p.walks == "owed" and p.tracker}
    for gate, tracker in ledger:
        out.setdefault(gate, tracker)
    return tuple(out.items())


def gate_pass_read(
    client: GatePassComments, host: str, repo: str, pr: int, gates: Iterable[str], facts: Facts
) -> tuple[str, tuple[GatePass, ...]]:
    """PR *pr*'s gate-pass comments for *gates* (R15 step 2's evidence, R7): the URL of the
    first, else the PR's own URL (a pass recorded with no comment still has a label), and
    every pass they record, parsed, in comment order. Only a comment by the viewer or a
    trusted author counts (`fr.triage.claims.trusted_author` over *facts*' claim authors,
    review p4-r4): a stranger's marker sets neither the evidence nor the walks."""
    from fr.triage.batch import claim_authors
    from fr.triage.claims import trusted_author
    from fr.verification.labels import parse_gate_pass

    try:
        me = client.viewer_login()
    except Exception:  # a forge that cannot name the viewer: the trusted set alone
        me = ""
    allowed = {*claim_authors(repo, facts), *([me.lower()] if me else [])}
    wanted = set(gates)
    url: str | None = None
    found: list[GatePass] = []
    for c in client.list_issue_comments(repo, pr):
        read = parse_gate_pass(str(c.get("body") or ""))
        if read is None or read.gate not in wanted:
            continue
        if not (me and c.get("author") == me) and not trusted_author(c, allowed):
            continue
        found.append(read)
        if url is None and c.get("id"):
            url = f"https://{host}/{repo}/pull/{pr}#issuecomment-{c['id']}"
    return url or f"https://{host}/{repo}/pull/{pr}", tuple(found)


def plan_lines(members: Sequence[Member], branch: str, default: str) -> list[str]:
    """What `--yes` would do, without it."""
    lines = [f"collected close-out on {branch}, one PR:"]
    for m in members:
        lines += [f"  {m.batch}: {s.line}" for s in member_steps(m, default)]
        lines += [f"  {m.batch}: Closes {ref} when the PR merges" for ref in m.closes]
    return lines


def members_from_body(body: str) -> tuple[str, ...]:
    """The member batch ids a housekeeping PR body lists (`MEMBERS_MARKER`); () if none."""
    m = _MEMBERS_RE.search(body or "")
    return tuple(b for b in (m.group(1).split(",") if m else ()) if b)


def closes_from_body(body: str) -> tuple[str, ...]:
    """The `owner/repo#n` issues a housekeeping PR body closes (`Closes ...` lines)."""
    return tuple(_CLOSES_RE.findall(body or ""))


def recorded_closes(done: Sequence[Member], repo: str) -> tuple[str, ...]:
    """The issues the PR closes: the passed gates' row issues of its members (narrowed ones
    already out), in *repo* only (p6b-r5)."""
    mine = repo.lower() + "#"
    return tuple(dict.fromkeys(
        ref for m in done if m.passed for ref in m.closes if ref.lower().startswith(mine)
    ))  # fmt: skip


def pr_body(
    done: Sequence[Member], held: Sequence[tuple[str, str]], repo: str = "", report: str = ""
) -> str:
    """The housekeeping PR's body: its members (informational, never read back for
    membership); one `Closes` line per recorded issue. *report* is the wave's merge queue report
    (R28), a section after the rest that holds no `Closes` line, so `review_reasons` (which
    reads those alone) ignores it."""
    ids = [m.batch for m in done]
    closes = (
        list(recorded_closes(done, repo))
        if repo
        else list(dict.fromkeys(ref for m in done if m.passed for ref in m.closes))
    )
    lines = [f"Collected close-out of {len(ids)} landed batch(es) (exit-gates R15):", "",
             *(f"- {m.batch} ({m.branch})" for m in done), "",
             f"{MEMBERS_MARKER}{','.join(ids)} -->"]  # fmt: skip
    if closes:
        lines += ["", *(f"Closes {ref}" for ref in closes)]
    if held:
        lines += ["", "Held, not in this PR:", *(f"- {b}: {w}" for b, w in held)]
    if report:
        lines += ["", report.rstrip()]
    return "\n".join(lines)


def handback_brief(*, pr: int, branch: str, base: str, checks: Sequence[str]) -> str:
    """R27's one hand-back to the collected close-out's session: what is wrong with its PR
    and where to fix it. A second failure goes to the operator, not back here."""
    what = (
        f"conflicts with {base}"
        if tuple(checks) == ("merge conflict",)
        else f"has failing checks: {', '.join(checks) or 'unknown'}"
    )
    return (
        f"The collected close-out PR #{pr} on {branch} {what}.\n"
        f"Fix it on {branch}: rebase its commits onto origin/{base} (never merge it in: "
        f"the driver queues a close-out unapproved only with the verb's own commits past the "
        f"base), "
        f"resolve, run the failing checks locally, and push with --force-with-lease; then "
        f"run `fr triage batch closeout --branch {branch} --yes`, which records the new "
        f"head (the driver merges only a head the verb recorded). "
        f"This is its one hand-back: a second failure goes to the operator.\n"
        f"{MANAGED_SENTENCE}"
    )


def closeout_title(branch: str, batches: Sequence[str]) -> str:
    return f"chore: collected close-out {branch.removeprefix('chore/')} ({', '.join(batches)})"


MIGRATION_SUBJECT = "chore(fr): migrate the artifacts this close-out archives"


def owned_stale(stale: Iterable[str], moves: Iterable[str]) -> list[str]:
    """The stale artifacts (repo-relative paths) the archive moves (R16): those that are
    one of *moves* (what `fr archive --branch <b>` will move for the members, derived from
    the archive's own classification) or sit under one that is a directory (a plan folder).
    Anything the archive leaves alone (an acceptance fragment) or no member moves is left
    for its own migration."""
    wanted = {m.rstrip("/") for m in moves}
    return [
        rel for rel in stale
        if rel in wanted or any(rel.startswith(w + "/") for w in wanted)
    ]  # fmt: skip


def unowned_stale(stale: Sequence[str], moves: Sequence[Sequence[str] | None]) -> list[str] | None:
    """The stale artifacts the close-out's own migration (R16) leaves alone, given what each
    member's archive moves: what makes `fr archive` refuse, so what a close-out waits for
    (gh#1569). None when some archive's moves are unknown (the verb then decides)."""
    if any(m is None for m in moves):
        return None
    owned = set(owned_stale(stale, [p for m in moves for p in m or ()]))
    return [p for p in stale if p not in owned]


def migrate_args(paths: Sequence[str]) -> list[str]:
    """`fr migrate artifacts --yes --path <p>…` over exactly *paths* (R16)."""
    out = ["migrate", "artifacts", "--yes"]
    for p in paths:
        out += ["--path", p]
    return out


def _migrate_first(
    members: Sequence[Member], tree: CloseoutTree, say: Callable[[str], None], default: str
) -> str:
    """R16: migrate the stale artifacts the *members*' archives move, as the close-out
    branch's first commit, so no stale artifact holds the close-out. Returns the commit the
    archive then builds on (the tree's head when nothing was stale or the migration was
    refused: a retiring hop is not per file, and the archive then holds as it always did)."""
    base = tree.head()
    stale = tree.stale_artifacts()
    if not stale:
        return base
    moves: list[str] = []
    for m in members:
        try:
            found = tree.archive_moves(m.branch, f"origin/{default}")
        except GitError as exc:  # l-errors-r11: the cause is said, not swallowed
            say(f"{m.batch}: what its archive moves could not be read ({exc}); "
                "nothing of it migrated")  # fmt: skip
            continue
        if found is None:
            say(f"{m.batch}: what its archive moves could not be read; nothing of it migrated")
        else:
            moves += found
    paths = owned_stale(stale, moves)
    if not paths:
        return base
    code, out = tree.run_fr(migrate_args(paths))
    if code != 0:
        tree.reset_hard(base)
        last = next((ln.strip() for ln in reversed(out.splitlines()) if ln.strip()), "")
        say(f"not migrated before the archive: `fr {shlex.join(migrate_args(paths))}` "
            f"exited {code}" + (f": {last}" if last else ""))  # fmt: skip
        return base
    head = tree.commit_paths(paths, MIGRATION_SUBJECT)
    if head is None:
        return base
    say(f"migrated {len(paths)} stale artifact(s) the archive moves, as {head[:12]}")
    return head


def _why(step: Step, code: int, out: str) -> str:
    last = next((ln.strip() for ln in reversed(out.splitlines()) if ln.strip()), "")
    return f"`{step.line}` exited {code}" + (f": {last}" if last else "")


def release_pending(kind: str, code: int, out: str) -> bool:
    """Whether a close-out step was refused only by the artifact-migration gate (exit 2
    over stale artifacts): a release's migration fixes it, so the batch stays owed and is
    never held (gh#1569)."""
    from fr.artifacts.trigger import STALE_REFUSAL

    if kind != "archive" or code != 2:
        return False
    # The gate's own first line, never the sentence anywhere in the words (which may echo
    # repo text): `fr: artifacts in <root> <STALE_REFUSAL>`.
    first = " ".join(next((ln for ln in out.splitlines() if ln.strip()), "").split())
    return first.startswith("fr: artifacts in ") and first.endswith(STALE_REFUSAL)


def execute(
    members: Sequence[Member],
    *,
    tree: CloseoutTree,
    forge: CloseoutForge,
    repo: str,
    default: str,
    branch: str,
    record: Callable[[str, str], None],
    hold: Callable[[str, str], None],
    say: Callable[[str], None],
    unreadable: Sequence[tuple[str, str]] = (),
    transient: Sequence[tuple[str, str]] = (),
    report: str = "",
    gate: RemoteWriteGate | None = None,
) -> CloseoutResult:
    """Run every batch's steps in *tree* (on *branch*, cut from *default*), then one
    commit, one push and one PR. *hold*(batch id, why) each batch held (the *unreadable*
    ones first); *record*(batch id, branch) each batch the PR carries, only once it is
    open. A *gate* (from the operator-typed verb, the one caller; the driver never calls
    this) approves the push and the PR first (push-settings-gate R5); its refusal raises
    before either."""
    base = _migrate_first(
        members, tree, say, default
    )  # R16: its own commit; the archive builds on it
    done: list[Member] = []
    held: list[tuple[str, str]] = list(unreadable)
    skipped: list[tuple[str, str]] = list(transient)
    for m in members:
        start = tree.head()
        why = ""
        durable = False
        for step in member_steps(m, default):
            code, out = tree.run_fr(list(step.argv))
            if code == 0:
                continue
            if step.kind == "verify-merge" and code == 2 and UNRESOLVABLE_REF in out:
                say(f"{m.batch}: the merged branch {m.branch} is gone; verify-merge proves "
                    "nothing either way, the merged PR stands")  # fmt: skip
                continue
            why = _why(step, code, out)
            if release_pending(step.kind, code, out):  # gh#1569: owed, never held
                why = f"`{step.line}` waits for the release that migrates this repo's artifacts"
                break
            durable = (step.kind, code) == ("verify-merge", 1) or step.kind == "archive"
            break
        if why:
            tree.reset_hard(start)
            (held if durable else skipped).append((m.batch, why))
            continue
        done.append(m)
        say(f"{m.batch}: closed out on {branch}")
    for bid, why in held:
        hold(bid, why)
        say(f"{bid}: held, moved nothing: {why}")
    for bid, why in skipped:
        say(f"{bid}: not closed out this time (transient, still owed): {why}")
    ids = [m.batch for m in done]
    if not done:
        return CloseoutResult(branch, (), tuple(held), skipped=tuple(skipped))
    title = closeout_title(branch, ids)
    head = tree.squash_all(base, title)
    if head is None:
        say("nothing to commit: no PR opened")
        return CloseoutResult(branch, (), tuple(held), skipped=tuple(skipped))
    if gate is not None:
        gate.approve([RemoteWrite("push", branch), RemoteWrite("pr", branch)])
    tree.push(branch)
    pr = forge.pr_create(repo, head=branch, base=default, title=title,
                         body=pr_body(done, [*held, *skipped], repo, report))  # fmt: skip
    for m in done:
        record(m.batch, branch)
    return CloseoutResult(branch, tuple(ids), tuple(held), pr, head, tuple(skipped))


# ------------------------------------------ the close-out under quiet and stealth (R8, R9)


UNREAD_PLACEMENT = "unread: "
"""The placement the driver records for a repo whose settings it could not read (review
p8-r4), followed by why: no `repo`, so no collected close-out starts for it."""
REFUSED_HOLD = "refused: "
"""How a `closeout_hold` the executor recorded for a refused close-out starts (l-errors-r7):
nothing was written, so it is a Need that is tried again each pass, not one that waits for
the feature's inputs to change."""


def hold_text(hold: Any) -> str:
    """One `fr.closeout.Hold` as a `closeout_hold` reason: its reason, then the commands that
    record what it names (l-errors-r14), so the Need carries the exact command."""
    commands = tuple(getattr(hold, "commands", ()) or ())
    if not commands:
        return str(hold.reason)
    return f"{hold.reason} (record it: {' or '.join(f'`{c}`' for c in commands)})"


UNREAD_CLONE = "unread clone: "
"""The placement of a repo whose clone itself could not be read (a fetch that failed, no
clone): no `repo` either, and every other read of that clone fails the same way, so the
driver's clone-unread handling (gh#991, gh#921) decides the pass, as before."""


def quiet_closeout(batch: Batch, snap: Snapshot, due: bool) -> tuple[list[Action], int]:
    """What `drive_pass` plans for a landed, ungated batch of a quiet or stealth repo, or of
    one whose placement could not be read (spec 2026-12-03-metadata-off-product-branch R8,
    R9), and whether it is held (0 or 1).

    The close-out is one in-process write to the placement branch (`fr.closeout.close_out`,
    run by the executor as a `closeout-fr` action): no session, no branch, no pull request,
    no wave or repo to wait for. Not before it is due (`closeout_due`, as under `repo`). An
    unread placement is a Need naming the read failure at once, and nothing starts (p8-r4). A
    `closeout_hold` the executor recorded is a Need, and the close-out is planned again only
    once the feature's inputs on the placement ref changed after it (`Snapshot.
    closeout_retry`, p8-r5), or when the operator runs `fr closeout feature` by hand."""
    from fr.triage.batch import recorded_branch

    feature = recorded_branch(batch)
    repo = snap.repos.get(batch.id, "")
    if (place := snap.placements.get(repo, "repo")).startswith((UNREAD_PLACEMENT, UNREAD_CLONE)):
        why = place.removeprefix(UNREAD_CLONE).removeprefix(UNREAD_PLACEMENT)  # due or not
        detail = (f"close-out of {feature} waits: the placement of {repo} cannot be read "
                  f"({why}), so neither the in-process "
                  "close-out nor a collected one starts until it can")  # fmt: skip
        return [Action("closeout-held", batch.id, detail, key=feature)], 1
    if not due:
        return [], 0
    hold = closeout_hold(batch)
    detail = f"close {feature} out in process: one write to the placement branch"
    if hold is not None and hold.reason.startswith(REFUSED_HOLD):  # nothing written: again
        need = (f"close-out of {feature} {hold.reason}; nothing was written, so the driver "
                "tries it again each pass: fix what it names, or run `fr closeout feature "
                f"--feature {feature}` yourself")  # fmt: skip
        return [Action("closeout-held", batch.id, need, key=hold.item),
                Action("closeout-fr", batch.id, detail, key=feature)], 1  # fmt: skip
    if hold is not None and batch.id not in snap.closeout_retry:
        detail = (f"close-out of {feature} held: {hold.reason}; record what it names (an "
                  "outcome with `fr closeout outcome`): the driver tries again once the "
                  "feature's files or its `after-merge/` directory change on the "
                  "placement branch, or run "
                  f"`fr closeout feature --feature {feature}` to retry now")  # fmt: skip
        return [Action("closeout-held", batch.id, detail, key=hold.item)], 1
    return [Action("closeout-fr", batch.id, detail, key=feature)], 0
