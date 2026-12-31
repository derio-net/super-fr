"""The two-PR regression of spec 2026-12-batch-queue-delivery-evidence R8 (plan P1.T5.S3), over
the queue executor with real git.

A's CI went green on `main` M0. B lands and moves `main` to M1. A's run delivered on that green
evidence (it relies on the merge queue) and is admitted with no new worker run: nothing is
pushed to A's branch. The queue proves the combination that lands exactly as before: A's
candidate is built on M1 behind the entry queued before it, so it holds B's change and that
entry's; an exact combination is reused only under the existing merge-ref trust rules, which
A's run on M0 does not meet; a changed predecessor is rebuilt and lands only on the rebuilt
candidate's own green checks; a conflict and a red candidate land nothing.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from fr.queue_enforcement import Enforcement
from fr.triage.batch_merge import MergeConflictError
from fr.triage.model import CursorPosition, QueueRecord
from fr.triage.queue_exec import Built, build, land_push, landings_of, merge_ref_prover, read_slots
from fr.triage.wave_queue import QueueConfig, QueuePlan, SlotCheck, plan_queue

from tests.integration.queue_git import REPO, SCOPE, World, git, world
from tests.unit.test_queue_exec import NOW, _check
from tests.unit.test_queue_exec import _git as _dated_git
from tests.unit.test_wave_queue_planner import _batch, _built, _live, _open, _record
from tests.unit.test_wave_queue_planner import _qs as _planner_qs

RELYING = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False,
                         queue_evidence=True)  # fmt: skip
PROVEN = Enforcement("proven", "")
GREEN = SlotCheck("green")
NUMBERS = {"a": 1, "b": 2, "c": 3}


def _advanced(tmp_path: Path, a_files: dict[str, str] | None = None) -> tuple[World, str, str]:
    """PRs A (#1), B (#2) and C (#3), all cut from M0; B lands through the queue, so `main`
    is M1. Returns (world, M0, M1)."""
    w = world(tmp_path)
    m0 = w.main()
    w.pr(1, a_files or {"a2.txt": "from a\n"}, title="A")
    w.pr(2, {"b.txt": "from b\n"}, title="B")
    w.pr(3, {"c.txt": "from c\n"}, title="C")
    w.fetch()
    b = _build(w, m0, "b")
    assert _land(w, b).outcome == "landed"
    w.fetch()
    return w, m0, w.main()


def _build(
    w: World, base: str, *keys: str, leases: dict[int, str | None] | None = None
) -> list[Built]:
    entries = [replace(w.entry(NUMBERS[k]), key=k) for k in keys]
    return build(w.checkout, base, entries, "merge", None, scope=SCOPE,
                 slots=tuple(range(1, len(keys) + 1)), scratch=w.scratch,
                 leases=leases)  # fmt: skip


def _land(w: World, built: list[Built]) -> Any:
    return land_push(w.checkout, default="main", base=built[0].parent,
                     landings=landings_of(built), method="merge")  # fmt: skip


def _plan(w: World, m1: str, *events: dict[str, Any], **kw: Any) -> QueuePlan:
    """The planner on M1 for C (approved first) and A, both relying on the queue, in a pass
    that proved the queue enforced: *events* after the queue opened on M1."""
    heads = {k: w.head(NUMBERS[k]) for k in ("c", "a")}
    batches = [
        _batch(k, NUMBERS[k], events=[{"kind": "approval", "at": f"2026-11-20T09:{m:02}:00Z",
                                       "pr": NUMBERS[k], "head": heads[k]}])
        for k, m in (("c", 10), ("a", 20))
    ]  # fmt: skip
    live = {k: _live(NUMBERS[k], heads[k]) for k in heads}
    qs = _planner_qs(batches, dict.fromkeys(heads, "pr-open"), live=live, numbers=NUMBERS,
                     records=(_record(_open(), *events, base=m1),), base=m1,
                     config=QueueConfig(ci="push"), **kw)  # fmt: skip
    cursors = {k: (heads[k], RELYING, "read") for k in heads}
    return plan_queue(replace(qs, cursors=cursors, enforcement=PROVEN))


def _events(built: list[Built], m1: str) -> list[dict[str, Any]]:
    return [_built(b.slot, b.sha, b.entry.key, head=b.entry.head, parent=b.parent, base=m1)
            for b in built]  # fmt: skip


def _kinds(plan: QueuePlan) -> list[str]:
    return [a.kind for a in plan.actions]


def _files(w: World, sha: str) -> set[str]:
    return set(git(w.clone, "ls-tree", "--name-only", sha).split())


def test_a_pr_green_on_the_old_main_lands_in_a_candidate_built_on_the_new_one(
    tmp_path: Path,
) -> None:
    w, m0, m1 = _advanced(tmp_path)
    a_head = w.head(1)
    plan = _plan(w, m1)
    (action,) = [a for a in plan.actions if a.kind == "queue-build"]
    assert (action.entries, action.base) == (("c", "a"), m1)
    built = _build(w, action.base, *action.entries)
    assert built[0].parent == m1 and built[1].parent == built[0].sha
    # A's candidate holds B's landed change, the earlier entry C's and its own
    assert {"b.txt", "c.txt", "a2.txt"} <= _files(w, built[1].sha)
    landing = _plan(w, m1, *_events(built, m1), slots={b.sha: GREEN for b in built})
    (land,) = [a for a in landing.actions if a.kind == "queue-land"]
    assert (land.entries, land.sha) == (("c", "a"), built[1].sha)
    assert _land(w, built).outcome == "landed" and w.main() == built[1].sha
    assert w.head(1) == a_head  # nothing was pushed to A's branch: no new worker run
    assert m0 != m1


class _MergeRefForge:
    """PR #1 (A) alone on `feat/pr-1`, its gate green on a `pull_request` run against main
    created at 09:30."""

    def __init__(self, head: str) -> None:
        self.head = head

    def commit_checks(self, repo: str, sha: str) -> list[dict[str, Any]]:
        run = {"run_id": 3, "run_event": "pull_request", "run_prs": [1],
               "run_pr_bases": {1: "main"}, "run_created_at": "2026-11-20T09:30:00Z"}  # fmt: skip
        return [{**_check("test"), **run}] if sha == self.head else []

    def required_check_names(self, repo: str, base: str) -> list[str]:
        return []

    def pr_view(self, repo: str, number: int) -> dict[str, Any]:
        return {"head_oid": self.head, "head_ref": "feat/pr-1"}

    def list_prs_by_head(self, repo: str, branch: str) -> list[dict[str, Any]]:
        return [{"number": 1, "isCrossRepository": False}]


def _merge_ref(w: World, tree: str, *parents: str) -> None:
    """GitHub's `refs/pull/1/merge`, written at 09:10."""
    argv = ["commit-tree", tree]
    for p in parents:
        argv += ["-p", p]
    sha = _dated_git(w.clone, *argv, "-m", "Merge feat/pr-1 into main")
    _dated_git(w.clone, "push", "-q", "--force", "origin", f"{sha}:refs/pull/1/merge")


def test_an_exact_combination_is_reused_only_under_the_trust_rules(tmp_path: Path) -> None:
    """A's own run tested the merge of M0 and A: it proves nothing about the candidate on M1,
    which waits for its own checks. Once GitHub's merge ref is the candidate's combination
    (M1, A) with its tree, and the run postdates it, the existing trust rule reuses it."""
    w, m0, m1 = _advanced(tmp_path)
    a_head = w.head(1)
    (combo,) = _build(w, m1, "a")
    tree = git(w.clone, "rev-parse", f"{combo.sha}^{{tree}}")
    record = QueueRecord.model_validate({"repo": REPO, "scope": SCOPE, "base": m1, "events": [
        _open("2026-11-20T09:00:00Z"),
        _built(1, combo.sha, "a", head=a_head, parent=m1, base=m1, at="2026-11-20T09:20:00Z"),
    ]})  # fmt: skip
    forge = _MergeRefForge(a_head)

    def slot() -> str:
        prove = merge_ref_prover(
            forge,
            w.checkout,
            REPO,
            record,
            [],
            default_now=m1,
            default_branch="main",
            pr_of=lambda _: (1, "feat/pr-1"),
        )
        out, _, _ = read_slots(forge, REPO, record, [], now=NOW, wait_minutes=60, prove=prove)
        return out[combo.sha].verdict

    # what A's own CI tested: A was cut from M0, so the merge of the two is A's own tree
    _merge_ref(w, git(w.clone, "rev-parse", f"{a_head}^{{tree}}"), m0, a_head)
    assert slot() == "pending"
    _merge_ref(w, tree, m1, a_head)  # GitHub recomputed it for the push that moved main
    assert slot() == "green"


def test_a_changed_predecessor_is_rebuilt_and_lands_only_on_its_own_green_checks(
    tmp_path: Path,
) -> None:
    w, _, m1 = _advanced(tmp_path)
    a_head = w.head(1)
    first = _build(w, m1, "c", "a")
    old = _events(first, m1)
    w.push_to(3, {"c.txt": "from c, edited\n"})  # C's session pushed after the build
    w.fetch()
    plan = _plan(w, m1, *old, slots={b.sha: GREEN for b in first})
    assert "queue-land" not in _kinds(plan), plan.actions
    (rebuild,) = [a for a in plan.actions if a.kind in ("queue-build", "queue-rebuild")]
    assert rebuild.entries[-1] == "a"
    leases: dict[int, str | None] = {b.slot: b.sha for b in first}
    again = _build(w, m1, *rebuild.entries, leases=leases)
    assert again[-1].sha != first[-1].sha
    assert "from c, edited" in git(w.clone, "show", f"{again[-1].sha}:c.txt")
    rebuilt = [*old, *_events(again, m1)]
    stale = _plan(w, m1, *rebuilt, slots={b.sha: GREEN for b in first})
    assert "queue-land" not in _kinds(stale)  # the old candidates' checks prove nothing
    green = _plan(w, m1, *rebuilt, slots={b.sha: GREEN for b in again})
    (land,) = [a for a in green.actions if a.kind == "queue-land"]
    assert land.sha == again[-1].sha
    assert w.head(1) == a_head


def test_a_candidate_that_conflicts_lands_nothing(tmp_path: Path) -> None:
    w, _, m1 = _advanced(tmp_path, {"b.txt": "a's own b\n"})  # B landed b.txt too
    with pytest.raises(MergeConflictError):
        _build(w, m1, "a")
    assert w.main() == m1


def test_a_red_candidate_lands_nothing(tmp_path: Path) -> None:
    w, _, m1 = _advanced(tmp_path)
    built = _build(w, m1, "c", "a")
    red = SlotCheck("failing", ("test",))
    plan = _plan(w, m1, *_events(built, m1), slots={built[0].sha: GREEN, built[1].sha: red})
    lands = [a for a in plan.actions if a.kind == "queue-land"]
    assert all("a" not in a.entries for a in lands), plan.actions
    assert w.main() == m1
