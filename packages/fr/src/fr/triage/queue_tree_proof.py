"""The queue proves the tree it lands (super-fr#2081).

A queue record names each combination by its commit, and whoever can push the state branch can
write that record. A commit's parents say which entries it claims to merge, never what its tree
holds, so just before a landing push `prove_trees` merges the entries again, as the build did,
and compares the trees. The release commit on top has its own check
(`fr.triage.queue_release_exec.release_changed`).
"""

from __future__ import annotations

import tempfile
from collections.abc import Sequence
from pathlib import Path

from fr.triage.batch_merge import MergeConflictError, MergeStopError
from fr.triage.errors import TriageError
from fr.triage.gitseam import Checkout, GitError, Worktree
from fr.triage.model import VersionBlock
from fr.triage.queue_exec import EntryInput, Landing, MirrorFailedError, Regen, _combine


class ProofUnreadError(TriageError):
    """A combination could not be made again, which says nothing about the recorded one: the
    landing waits for the next pass."""


class CombinationTamperedError(MergeStopError):
    """A recorded combination is not the merge of its entries: its tree differs from the one the
    queue makes now, or its entries do not merge. The queue halts and lands nothing."""


def prove_trees(
    checkout: Checkout,
    base: str,
    landings: Sequence[Landing],
    entries: Sequence[EntryInput],
    version: VersionBlock | None,
    regen: Regen,
) -> None:
    """Return when each of *landings*, front first on *base*, has the tree that merging its
    entry (*entries*, in the same order, at the head the combination was built from) on the
    commit before it makes. Raises `CombinationTamperedError` when one has another tree, and
    `ProofUnreadError` when a `mirrors:` or `version:` command failed or the version could not
    be read, which says nothing about the tree; a `GitError` is the caller's.

    Each proof merges in a directory of its own, so a merge a killed driver left half made
    never blocks a later one (review d-r2)."""
    with tempfile.TemporaryDirectory(prefix="fr-prove-") as tmp:
        where = Path(tmp) / "prove"
        wt = checkout.add_worktree(where, base)
        try:
            prev = base
            for x, entry in zip(landings, entries, strict=True):
                wt.reset_hard(prev)
                if _merged(checkout, wt, prev, x, entry, version, regen) != checkout.tree_of(
                    x.commit
                ):
                    raise CombinationTamperedError(
                        f"the recorded combination {x.commit[:12]} of {x.key} has another tree "
                        "than merging its entries makes. The queue record that names it is not "
                        "trusted, or a `mirrors:` or `version:` command changed or writes "
                        "varying output"
                    )
                prev = x.commit
        finally:
            checkout.remove_worktree(where)


def _merged(
    checkout: Checkout,
    wt: Worktree,
    prev: str,
    x: Landing,
    entry: EntryInput,
    version: VersionBlock | None,
    regen: Regen,
) -> str:
    """The tree of *entry* merged on *prev*, as the build makes it."""
    try:
        tree, _ = _combine(checkout, wt, prev, entry, "merge", version, regen)
    except MirrorFailedError as exc:  # before its base class: a command, not a conflict
        raise ProofUnreadError(str(exc)) from exc
    except MergeConflictError as exc:
        raise CombinationTamperedError(
            f"the recorded combination {x.commit[:12]} is not a merge of its entries: {exc}"
        ) from exc
    except GitError:
        raise
    except TriageError as exc:  # review d-r11: a version source with no such file or key
        raise ProofUnreadError(str(exc)) from exc
    return tree
