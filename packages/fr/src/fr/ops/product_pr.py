"""An op's product change under quiet and stealth: its code PR (spec
2026-12-03-metadata-off-product-branch R8a).

Under quiet and stealth the stages' evidence goes to the placement and the ops branch
`chore/ops-<slug>` is never pushed for it (spec 2026-12-01-gate-blockers-shared R14). An op
can still change product files in the ops workspace (a deploy that rewrites a lockfile, a
migration that bumps a version). R8a: "When an op did change product files,
`chore/ops-<slug>` holds only those and is a code PR like any other." `carry` is that step,
run by stage 8 before the walk's close-out:

- what the ops changed is what the ops branch itself committed that still differs from the
  default branch's tip (`OpsTree.product_changes`): after stage 3's reset the branch holds
  nothing else, and a change the default branch already holds (the code PR landed) is not
  carried again;
- an uncommitted change refuses, named: fr never commits a file an op left behind on the
  operator's behalf, so it is committed on the ops branch (and carried) or removed;
- a path only fr writes refuses, named: the code PR carries product files only, never fr's
  evidence or artifacts;
- under stealth the push is scanned first (`refuse_stealth_content`, the one pusher's own
  scan: no fr path, no commit message naming fr), and the PR's title and body name nothing
  of fr;
- the push and the PR ask through the invocation's remote-write gate (`Gate.approve_remote`),
  which stealth always sets to `ask`; the push creates the branch, or moves it forward
  leased on the remote sha it extends, and never replaces a branch the head does not hold;
- the PR is opened through the gate's forge port unless one is already open from the
  branch. Any failure is the stage's (exit 2 for a refusal), so the close-out waits until
  the code PR exists.

No change: no push and no PR. Repo placement never calls in here: its ops-branch PR
carries evidence and product changes together, as before.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from fr.artifacts import paths
from fr.git_policy.product import refuse_stealth_content
from fr.git_policy.writer import RemoteWrite

if TYPE_CHECKING:
    from fr.ops.gate import Gate, OpsTree

MAX_NAMED = 5


def _named(files: list[str]) -> str:
    more = len(files) - MAX_NAMED
    return ", ".join(files[:MAX_NAMED]) + (f" and {more} more" if more > 0 else "")


def _refusals(gate: Gate, committed: list[str], uncommitted: list[str]) -> None:
    """Refuse (exit 2) an uncommitted product change and an fr path on the ops branch."""
    from fr.ops.gate import StageFailed
    from fr.placement.stealth import is_fr_owned

    branch = gate.target.ops_branch
    if uncommitted:
        raise StageFailed(
            f"the ops workspace {branch} has uncommitted changes ({_named(uncommitted)}): "
            f"commit them on {branch} to carry them in its code PR, or remove them, then "
            "re-run; nothing was pushed and the close-out waits",
            code=2,
        )
    if owned := [f for f in committed if is_fr_owned(f)]:
        raise StageFailed(
            f"{branch} carries files only fr writes ({_named(owned)}); its code PR carries "
            "product files only, and fr's evidence goes to the artifact branch. Drop them "
            f"from {branch}, then re-run; nothing was pushed",
            code=2,
        )


def _push(gate: Gate, tree: OpsTree) -> None:
    """Push the ops branch: a new branch, or forward from the remote sha it extends."""
    from fr.git_policy.push import PushRefusedError
    from fr.ops.gate import StageFailed

    branch = gate.target.ops_branch
    remote = tree.remote_head(branch)
    if remote is not None and remote == tree.head():
        return  # pushed by an earlier run of the stage
    if remote is not None and not tree.is_ancestor(remote):
        raise StageFailed(
            f"origin holds {branch} at {remote[:12]}, which the ops branch does not hold; "
            "fr never replaces a branch it did not push. Remove or merge it, then re-run; "
            "nothing was pushed",
            code=2,
        )
    if gate.target.placement == paths.STEALTH:
        try:
            refuse_stealth_content(tree.path, "origin", branch)
        except PushRefusedError as exc:
            raise StageFailed(f"{exc}; nothing was pushed", code=2) from exc
    gate.approve_remote(RemoteWrite("push", branch))
    try:
        tree.push(branch, lease=remote)
    except Exception as exc:  # noqa: BLE001 — git's own words
        raise StageFailed(f"the push of {branch} was refused ({exc})", code=2) from exc


def _open(gate: Gate, files: list[str]) -> int:
    """The open PR from the ops branch, or a new one; its number."""
    from fr.ops.gate import StageFailed

    t = gate.target
    branch = t.ops_branch
    try:
        found = gate.forge.open_pr_for_head(t.repo, branch)
        if found is not None and isinstance(found.get("number"), int):
            return int(found["number"])
        # plain words: under stealth neither line may name fr (R24)
        title = f"Changes made by the post-merge operations of #{t.pr}"
        body = f"The post-merge operations of #{t.pr} changed these files:\n\n" + "\n".join(
            f"- `{f}`" for f in files
        )
        gate.approve_remote(RemoteWrite("pr", branch))
        return gate.forge.pr_create(t.repo, head=branch, base=gate.default, title=title, body=body)
    except StageFailed:  # the remote-write gate's refusal, already worded
        raise
    except Exception as exc:  # noqa: BLE001 — the forge's own words
        raise StageFailed(
            f"cannot open the code PR from {branch}: {exc}; the close-out waits for it"
        ) from exc


def carry(gate: Gate, tree: OpsTree) -> int | None:
    """R8a under quiet and stealth: push the ops branch and open its code PR when the ops
    changed product files; the PR's number, or None when they changed none."""
    from fr.ops.gate import StageFailed

    try:
        committed, uncommitted = tree.product_changes(gate.default)
    except Exception as exc:  # noqa: BLE001 — git's own words; unread is never "none"
        raise StageFailed(
            f"cannot read what the ops changed on {gate.target.ops_branch} ({exc}); nothing "
            "was pushed and the close-out waits",
            code=2,
        ) from exc
    _refusals(gate, committed, uncommitted)
    if not committed:
        return None
    _push(gate, tree)
    number = _open(gate, committed)
    gate.say(
        f"code PR #{number} from {gate.target.ops_branch} carries the ops' product changes "
        f"({_named(committed)})"
    )
    return number
