"""Driver-managed PRs (spec 2026-11-23-pr-readiness-wait R5).

A PR whose branch only the wave driver produces belongs to the driver's queue and
hand-backs, so `fr pr settle` reads nothing for it. Every prefix comes from its owner;
this module writes no branch name of its own (`tests/unit/test_settle_managed.py`).
The owners are imported inside `driver_managed`, because the driver's brief modules
import `MANAGED_SENTENCE` from here.
"""

from __future__ import annotations

from typing import Final

MANAGED_SENTENCE: Final = (
    "The wave driver owns this PR's mergeability and CI: run no `fr pr settle` loop."
)
"""The one sentence every driver brief carries (R5)."""

_MERGE_ONLY_FOR_A_BLOCKER: Final = (
    "Merge the target branch into this PR only for a named blocker: a conflict, an upstream "
    "fix the PR needs, or an integration failure that needs a change in the PR. Being behind, "
    "stale base metadata or a normal landing is none: a merge changes the revision, which then "
    "needs its own checks. "
)

MERGE_TARGET_SENTENCE: Final = (
    _MERGE_ONLY_FOR_A_BLOCKER + "If `deliver` refuses its proof because the base moved, fetch the "
    "target and give it a full-suite log. `tests: ci` then counts only from a newer pull-request "
    "run that also reports the new base: a re-run keeps the merge it first tested, and the forge "
    "may go on reporting the old base after a push."
)
"""The text beside `MANAGED_SENTENCE` in every driver brief (the queue-delivery-evidence
spec, R12). It reaches repos whose queue proves nothing (`queue.ci: none`) and runs under the
current-base rule, so it promises no queue proof and names the way to fresh proof."""

MERGE_TARGET_CI_SENTENCE: Final = (
    _MERGE_ONLY_FOR_A_BLOCKER + "If `deliver` refuses its proof because the base moved, the "
    "proof under `tests: ci` is a newer pull-request run that also reports the new base: a "
    "re-run keeps the merge it first tested. Only if the forge keeps reporting the old base "
    "after a push, fetch the target and give `deliver` a full-suite log."
)
"""`MERGE_TARGET_SENTENCE` in a recovery brief of a repo that declares `tests: ci` (super-fr#2391,
the handback-test-policy spec, R7): the newer pull-request run first, and a local full-suite log
only while the forge keeps reporting the old base. `deliver` accepts the same two proofs."""


def is_batch_branch(branch: str) -> bool:
    """True for a batch's own head, the only driver-managed PR the queue admits by its run's
    evidence (the queue-delivery-evidence spec, R1): narrower than `driver_managed`,
    whose close-out, archive, export and housekeeping heads have no admission hold."""
    from fr.triage.batch import BRANCH_PREFIX, FIX_BRANCH_PREFIX

    return branch.startswith((BRANCH_PREFIX, FIX_BRANCH_PREFIX))


def driver_managed(branch: str) -> bool:
    """True for a head only the wave driver produces: a batch branch, a collected
    close-out, a legacy per-batch archive head, a state export and a DevOps
    housekeeping PR. A hand-run close-out's archive head (a plan or run id) is not."""
    from fr.triage.batch import BRANCH_PREFIX, FIX_BRANCH_PREFIX
    from fr.triage.batch_drive import (
        COLLECTED_PREFIX,
        HOUSEKEEPING_PREFIX,
        collected_name,
    )
    from fr.triage.batch_drive_types import EXPORT_PREFIX

    batch = (BRANCH_PREFIX, FIX_BRANCH_PREFIX)
    legacy_archive = tuple(COLLECTED_PREFIX + p.replace("/", "-") for p in batch)
    if branch.startswith((*batch, *legacy_archive, EXPORT_PREFIX, HOUSEKEEPING_PREFIX)):
        return True
    return collected_name(branch) is not None
