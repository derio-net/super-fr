"""Landing the longest green prefix over a real bare remote and a fake forge (spec
2026-11-19-wave-merge-queue R9, R10, R11, R22, R34, R35, §D; Test Plan 1-4, 14, 25).

`land_push` is ONE `git push --atomic`, leased on the base and on each head the
combination was built from; `land_merge` merges each PR through the forge at its
pinned head and then compares `main`'s tree with the tested one.
"""

from __future__ import annotations

import dataclasses
import os
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.ghclient import UnsupportedBatchOps
from fr.triage.batch_merge import MergeStopError
from fr.triage.gitseam import Checkout
from fr.triage.model import (
    QueueBuiltEvent,
    QueueEntryRef,
    QueueHaltEvent,
    QueueLandEvent,
    QueueRetryEvent,
    QueueTrainEndEvent,
    QueueTrainOpenEvent,
)
from fr.triage.queue_exec import (
    Built,
    QueueExecutor,
    Regen,
    build,
    forge_refusal,
    land_merge,
    land_push,
    landings_of,
    read_back,
    slot_ref,
)
from fr.triage.wave_queue import QueueAction, QueueConfig, QueuePlan, replay

from tests.integration.queue_git import (
    REPO,
    SCOPE,
    FakeForge,
    World,
    forge,
    git,
    identity,
    version_block,
    world,
)

AT = datetime(2026, 11, 20, 12, 0, tzinfo=UTC)


def _two(tmp_path: Path, method: str) -> tuple[World, list[Built]]:
    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"}, title="Add bravo")
    w.pr(2, {"c.txt": "charlie\n"}, title="Add charlie")
    w.fetch()
    built = build(w.checkout, w.main(), [w.entry(1), w.entry(2)], method, None,  # type: ignore[arg-type]
                  scope=SCOPE, slots=(1, 2), scratch=w.scratch)  # fmt: skip
    return w, built


def _land(w: World, built: list[Built], method: str, **kw: object):  # type: ignore[no-untyped-def]
    return land_push(w.checkout, default="main", base=built[0].base,
                     landings=landings_of(built), method=method, **kw)  # type: ignore[arg-type]  # fmt: skip


@pytest.mark.parametrize("kind", ["operator"])
def test_another_entry_lands_in_the_same_push_and_is_recorded_by_its_kind(
    tmp_path: Path, kind: str
) -> None:
    """R32: a PR the operator added is an entry like a batch's (since gates-and-queue R29 the
    one other kind). It is built behind the batch, lands in the same one atomic push, reads
    MERGED afterwards and is recorded as `{pr, kind}`; the forge's merge API is never called
    under `land: push`."""
    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"}, title="Add bravo")
    w.pr(2, {f"{ARTIFACT_ROOT}/implemented/plans/p.md": "archived\n"}, title="chore: archive p")
    w.fetch()
    other = replace(w.entry(2), key=f"{kind}#2", ref=QueueEntryRef(pr=2, kind=kind))  # type: ignore[arg-type]
    built = build(w.checkout, w.main(), [w.entry(1), other], "merge", None,  # type: ignore[arg-type]
                  scope=SCOPE, slots=(1, 2), scratch=w.scratch)  # fmt: skip
    recorded: list[QueueLandEvent] = []
    result = land_push(w.checkout, default="main", base=built[0].base,
                       landings=landings_of(built), method="merge",
                       record=recorded.append, now=lambda: AT)  # fmt: skip
    assert result.outcome == "landed" and w.main() == built[-1].sha  # the tested tip (R9)
    assert [(e.batch, e.pr, e.kind) for e in recorded[0].entries] == [
        ("b1", None, None), (None, 2, kind)]  # fmt: skip
    forge_ = forge(w, tmp_path)
    assert [forge_.pr_view("r", n)["state"] for n in (1, 2)] == ["MERGED", "MERGED"]
    assert forge_.merges == []
    assert (
        w.clone / f"{ARTIFACT_ROOT}/implemented/plans/p.md"
    ).exists() is False  # not yet fetched
    w.fetch()
    assert "archived" in git(w.clone, "show", f"origin/main:{ARTIFACT_ROOT}/implemented/plans/p.md")


def test_one_atomic_push_moves_main_to_the_tip_and_leaves_each_head(tmp_path: Path) -> None:
    w, built = _two(tmp_path, "merge")
    heads = (w.head(1), w.head(2))
    recorded: list[QueueLandEvent] = []
    result = _land(w, built, "merge", record=recorded.append, now=lambda: AT)
    assert result.outcome == "landed" and result.main == built[-1].sha
    assert w.main() == built[-1].sha  # exactly the tested commit (R9)
    assert (w.head(1), w.head(2)) == heads  # pushed unchanged: the merge commit holds them (R3)
    assert [e.main for e in recorded] == [built[-1].sha]
    assert [e.entries[0].batch for e in recorded] == ["b1"] and len(recorded[0].entries) == 2


def test_under_merge_the_heads_are_pushed_unchanged(tmp_path: Path) -> None:
    w, built = _two(tmp_path, "merge")
    heads = (w.head(1), w.head(2))
    assert _land(w, built, "merge").outcome == "landed"
    assert w.main() == built[-1].sha and (w.head(1), w.head(2)) == heads
    forge_ = FakeForge(w, tmp_path)
    assert [forge_.pr_view("r", n)["state"] for n in (1, 2)] == ["MERGED", "MERGED"]


def test_a_session_push_since_the_build_fails_the_whole_push(tmp_path: Path) -> None:
    method = "merge"
    w, built = _two(tmp_path, method)
    main = w.main()
    moved = w.push_to(2, {"c.txt": "charlie, edited\n"})
    result = _land(w, built, method)
    assert result.outcome == "lease"
    assert w.main() == main and w.head(2) == moved and w.head(1) == built[0].entry.head


def test_a_server_without_atomic_push_holds_the_queue(tmp_path: Path) -> None:
    w, built = _two(tmp_path, "merge")
    git(w.origin, "config", "receive.advertiseAtomic", "false")
    main = w.main()
    result = _land(w, built, "merge")
    assert result.outcome == "held" and "--atomic" in result.detail and "R22" in result.detail
    assert w.main() == main


def test_a_push_refused_by_protection_names_both_remedies_and_land_merge(tmp_path: Path) -> None:
    w, built = _two(tmp_path, "merge")
    hook = w.origin / "hooks" / "pre-receive"
    hook.write_text('#!/bin/sh\necho "error: GH013: Repository rule violations found" >&2\n'
                    "exit 1\n")  # fmt: skip
    hook.chmod(0o755)
    result = _land(w, built, "merge")
    assert result.outcome == "held"
    assert "GH013" in result.detail and "queue.land: merge" in result.detail
    assert "bypass" in result.detail and "require a pull request" in result.detail
    assert "never" in result.detail  # the operator's own credential is never a bypass actor


def test_a_push_refused_for_a_required_check_still_expected_is_a_wait(tmp_path: Path) -> None:
    """gh#1905: a rule that wants a check on the pushed commit, refused before that check
    reported, is a cause that clears by itself: `wait`, never `held`, and nothing moved."""
    w, built = _two(tmp_path, "merge")
    hook = w.origin / "hooks" / "pre-receive"
    hook.write_text('#!/bin/sh\necho "error: GH013: Repository rule violations found for '
                    'refs/heads/main." >&2\necho "- Required status check \\"ci-ok\\" is '
                    'expected." >&2\nexit 1\n')  # fmt: skip
    hook.chmod(0o755)
    main = w.main()
    result = _land(w, built, "merge")
    assert result.outcome == "wait", result
    assert "requires a check" in result.detail and "queue.land" not in result.detail
    assert w.main() == main


def test_land_merge_merges_each_pr_at_its_pinned_head_in_order(tmp_path: Path) -> None:
    w, built = _two(tmp_path, "squash")
    f = forge(w, tmp_path)
    recorded: list[QueueLandEvent] = []
    result = land_merge(
        f,
        w.checkout,
        "r",
        default="main",
        tip=built[-1].sha,
        landings=landings_of(built),
        method="squash",
        record=recorded.append,
    )
    assert [(n, h) for n, h, _ in f.merges] == [(1, built[0].entry.head), (2, built[1].entry.head)]
    assert result.outcome == "landed" and result.main == w.main()
    assert git(w.origin, "rev-parse", "main^{tree}") == built[-1].tree
    assert [e.main for e in recorded] == [w.main()]


def test_land_merge_stops_on_a_tree_mismatch(tmp_path: Path) -> None:
    w, built = _two(tmp_path, "squash")
    f = forge(w, tmp_path)
    f.main_after_merge = "drift.txt"
    result = land_merge(
        f,
        w.checkout,
        "r",
        default="main",
        tip=built[-1].sha,
        landings=landings_of(built),
        method="squash",
    )
    assert result.outcome == "stopped" and "tree" in result.detail
    assert len(f.merges) == 2  # the merges done are not undone, and none is retried


def test_land_merge_stops_on_a_refusal_and_lands_nothing_after_it(tmp_path: Path) -> None:
    w, built = _two(tmp_path, "squash")
    f = forge(w, tmp_path)
    f.refuse[1] = "Pull request is not up to date with its base"
    result = land_merge(
        f,
        w.checkout,
        "r",
        default="main",
        tip=built[-1].sha,
        landings=landings_of(built),
        method="squash",
    )
    assert result.outcome == "stopped" and "not up to date" in result.detail
    assert f.merges == []


def test_read_back_names_a_landed_pr_the_forge_still_shows_open(tmp_path: Path) -> None:
    w, built = _two(tmp_path, "merge")
    _land(w, built, "merge")
    f = forge(w, tmp_path)
    f.sticky.add(2)
    assert read_back(f, "r", [1, 2]) == (2,)


def test_a_glab_or_tea_client_is_held_naming_the_parity_issue() -> None:
    class Glab(UnsupportedBatchOps):
        backend = "glab"

    reason = forge_refusal(Glab())
    assert reason is not None and "gh#611" in reason and "glab" in reason
    assert forge_refusal(object()) is None


def test_a_tip_not_built_on_the_base_is_held_and_main_never_rewritten(tmp_path: Path) -> None:
    """p3-r7: a leased push moves a ref by any amount; the landing pushes only a tip that
    fast-forwards the queue's base (its chain's bottom built on it, the base its
    ancestor). Built on the old main, after a foreign move it is held, main untouched."""
    w, built = _two(tmp_path, "merge")
    moved = w.move_main({"f.txt": "foreign\n"})
    w.fetch()
    result = land_push(w.checkout, default="main", base=moved, landings=landings_of(built),
                       method="merge")  # fmt: skip
    assert result.outcome == "held" and "fast-forward" in result.detail
    assert w.main() == moved and w.head(1) == built[0].entry.head


def test_a_chain_whose_bottom_was_built_on_another_commit_is_held(tmp_path: Path) -> None:
    """The bottom landing claims a parent its commit does not have: the parents check
    (R2) refuses it first, before any ref moves."""
    w, built = _two(tmp_path, "merge")
    main = w.main()
    landings = landings_of(built)
    landings[0] = replace(landings[0], parent="f" * 40)
    result = land_push(w.checkout, default="main", base=main, landings=landings,
                       method="merge")  # fmt: skip
    assert result.outcome == "held" and "second parent" in result.detail and w.main() == main


def test_a_chain_whose_second_commit_does_not_follow_the_first_is_held(tmp_path: Path) -> None:
    """R2: each commit's first parent is the one before it; a second landing that is not
    built on the first is held with nothing moved."""
    w, built = _two(tmp_path, "merge")
    main, heads = w.main(), (w.head(1), w.head(2))
    landings = landings_of(built)
    landings[1] = replace(landings[1], commit=landings[0].commit)  # not a child of the first
    result = land_push(w.checkout, default="main", base=main, landings=landings,
                       method="merge")  # fmt: skip
    assert result.outcome == "held" and "second parent" in result.detail
    assert w.main() == main and (w.head(1), w.head(2)) == heads


def test_a_correctly_built_chain_on_a_moved_base_is_held_as_not_built_on_the_base(
    tmp_path: Path,
) -> None:
    """p3-r7 stays reachable behind the parents check: the chain is a well-formed merge
    chain on its own parent, but main moved, so the tip would not fast-forward."""
    w, built = _two(tmp_path, "merge")
    built_on = w.main()
    moved = w.move_main({"z.txt": "zulu\n"})
    assert moved != built_on
    heads = (w.head(1), w.head(2))
    result = land_push(w.checkout, default="main", base=moved, landings=landings_of(built),
                       method="merge")  # fmt: skip
    assert result.outcome == "held" and "is not built on the queue's base" in result.detail
    assert w.main() == moved and (w.head(1), w.head(2)) == heads


@pytest.mark.parametrize("method", ["squash", "rebase"])
def test_a_push_landing_in_squash_or_rebase_is_held_and_moves_nothing(
    tmp_path: Path, method: str
) -> None:
    """R2, gh#1705: GitHub marks a pushed PR merged only for a merge commit, so a squash or
    rebase landing by push is held with the reason, before any ref moves."""
    w, built = _two(tmp_path, method)
    main, heads = w.main(), (w.head(1), w.head(2))
    result = _land(w, built, method)
    assert result.outcome == "held" and "merge" in result.detail
    assert w.main() == main and (w.head(1), w.head(2)) == heads


def test_a_combination_built_in_squash_is_held_when_landed_as_merge(tmp_path: Path) -> None:
    """R2: the commit must be a merge whose second parent is the PR's head."""
    w, built = _two(tmp_path, "squash")
    main, heads = w.main(), (w.head(1), w.head(2))
    result = _land(w, built, "merge")
    assert result.outcome == "held" and "second parent" in result.detail
    assert w.main() == main and (w.head(1), w.head(2)) == heads


# ------------------------------------ the lease read again before the landing (R34a)


def test_a_runner_whose_lease_was_taken_before_its_landing_push_pushes_nothing(
    tmp_path: Path,
) -> None:
    """gates-and-queue R34a: between the runner's read and its landing push another holder
    took the lease. The runner pushes nothing, records nothing and stops naming the holder;
    the new holder lands the same train."""
    from fr.triage.lease import LeaseLost

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()  # both built
    main, events = d.w.main(), len(d.records[-1].events)

    def taken() -> None:
        raise LeaseLost("the drive lease was taken by s host:other", "s host:other")

    d.lease = taken
    d.executor = QueueExecutor(d.ports())
    with pytest.raises(LeaseLost, match="host:other"):
        d.one_pass()
    assert d.w.main() == main and len(d.records[-1].events) == events  # nothing pushed or written
    d.lease = None  # the new holder, from the same stored state
    d.executor = QueueExecutor(d.ports())
    d.one_pass()
    (land,) = d.events(QueueLandEvent)
    assert [e.batch for e in land.entries] == ["b1", "b2"] and d.w.main() == land.main


def test_a_lease_that_cannot_be_read_again_lands_nothing_this_pass(tmp_path: Path) -> None:
    from fr.triage.errors import TriageError

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()
    main, events = d.w.main(), len(d.records[-1].events)

    def unread() -> None:
        raise TriageError("the state ref could not be read: network down")

    d.lease = unread
    d.executor = QueueExecutor(d.ports())
    lines = d.one_pass()
    assert any("lease" in line and "network down" in line and "nothing landed" in line
               for line in lines), lines  # fmt: skip
    assert d.w.main() == main and len(d.records[-1].events) == events


# ------------------------------------- a train is the only writer of main (gates-and-queue R35d)


class _MovesMainFirst(Checkout):
    """The clone, where someone pushes to `main` outside the queue just before the queue's
    landing push, once: the push is then leased on a tip `main` has left."""

    world: World | None = None
    moved: str = ""

    def push_leased(self, refspecs: Any, leases: Any, *, atomic: bool) -> None:  # type: ignore[override]
        if (
            self.world is not None
            and not self.moved
            and any(dst == "refs/heads/main" for _sha, dst in refspecs)
        ):
            self.moved = self.world.move_main({"f.txt": "foreign\n"})
        super().push_leased(refspecs, leases, atomic=atomic)


def test_a_train_pushed_onto_a_moved_main_is_refused_as_stale_and_built_again(
    tmp_path: Path,
) -> None:
    """R35d: the landing is one push, leased on the tip the train was built on. A push outside
    the queue moved `main` meanwhile, so the push is refused as stale and nothing lands; the
    same members are built again as a new train on the new tip, which then lands."""
    from tests.integration.test_queue_resume import Driver

    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"})
    w.pr(2, {"c.txt": "charlie\n"})
    w.fetch()
    checkout = _MovesMainFirst(w.clone)
    checkout.world = w
    d = Driver(w, forge(w, tmp_path), config=QueueConfig(ci="none"), checkout=checkout)
    d.one_pass()  # the train closes and is built
    lines = d.one_pass()  # its push meets a moved main
    assert checkout.moved and w.main() == checkout.moved
    assert d.events(QueueLandEvent) == [] and d.events(QueueHaltEvent) == []
    assert any("a lease failed" in line for line in lines)
    for _ in range(3):
        d.one_pass()
    first, again = d.events(QueueTrainOpenEvent)[:2]
    assert [e.batch for e in again.members] == [e.batch for e in first.members] == ["b1", "b2"]
    assert (first.base, again.base) != (checkout.moved, checkout.moved)
    assert again.base == checkout.moved
    (land,) = d.events(QueueLandEvent)
    assert [e.batch for e in land.entries] == ["b1", "b2"] and w.main() == land.main
    assert checkout.moved in git(w.clone, "rev-list", land.main)
    assert len(d.events(QueueTrainEndEvent)) == 1


def test_a_push_the_hook_refuses_halts_until_retry_even_when_main_moves(tmp_path: Path) -> None:
    """R35d: a refusal that is not a stale tip (a rule, a permission) halts the queue with a
    Need that quotes it; no train is built on later passes, also after `main` moves (a hand
    merge), until `fr triage queue retry` clears it."""
    from tests.integration.test_queue_resume import Driver

    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"})
    w.pr(2, {"c.txt": "charlie\n"})
    w.fetch()
    d = Driver(w, forge(w, tmp_path), config=QueueConfig(ci="none"))
    hook = w.origin / "hooks" / "pre-receive"
    d.one_pass()  # the train is built
    hook.write_text('#!/bin/sh\nwhile read old new ref; do\n  [ "$ref" = refs/heads/main ] && '
                    '{ echo "error: permission to main denied to queue-bot" >&2; exit 1; }\n'
                    "done\nexit 0\n")  # fmt: skip
    hook.chmod(0o755)
    d.one_pass()  # the landing push is refused
    (halt,) = d.events(QueueHaltEvent)
    assert halt.refused and "permission to main denied" in halt.detail
    hook.write_text("#!/bin/sh\nexit 0\n")
    w.move_main({"f.txt": "a hand merge\n"})  # main moves: before R35d this lifted the halt
    built = len(d.events(QueueBuiltEvent))
    for _ in range(3):
        d.one_pass()
    assert len(d.events(QueueBuiltEvent)) == built and d.events(QueueLandEvent) == []
    (need,) = d.last_plan.actions
    assert need.kind == "queue-need" and "permission to main denied" in need.detail
    assert "fr triage queue retry" in need.detail
    d.record(QueueRetryEvent(kind="queue_retry", at=d.now(), detail="operator"))
    for _ in range(4):
        d.one_pass()
    (land,) = d.events(QueueLandEvent)
    assert [e.batch for e in land.entries] == ["b1", "b2"] and w.main() == land.main


# ------------------------------------------------------------ a train lands its release (R35a)


def _released(tmp_path: Path) -> tuple[World, list[Built]]:
    from tests.integration.test_queue_build import _built_on, _release_world, _run

    w = _release_world(tmp_path)
    return w, _built_on(w, w.main(), [1, 2], release=_run())


def test_the_landing_push_moves_main_to_the_last_slots_release_commit(tmp_path: Path) -> None:
    w, (one, two) = _released(tmp_path)
    base = w.main()
    assert one.release is not None and two.release is not None
    result = land_push(w.checkout, default="main", base=base, landings=landings_of([one, two]),
                       method="merge", release=two.release.sha)  # fmt: skip
    assert result.outcome == "landed" and result.main == two.release.sha
    assert w.main() == two.release.sha
    assert (w.head(1), w.head(2)) == (one.entry.head, two.entry.head)  # heads pushed unchanged


def test_a_landing_whose_release_is_not_on_the_last_combination_is_held(tmp_path: Path) -> None:
    w, (one, two) = _released(tmp_path)
    base = w.main()
    assert one.release is not None
    # slot 1's release commit is not on slot 2's combination: any other shape is refused
    result = land_push(w.checkout, default="main", base=base, landings=landings_of([one, two]),
                       method="merge", release=one.release.sha)  # fmt: skip
    assert result.outcome == "held" and "release commit" in result.detail
    assert w.main() == base


def test_a_driven_train_lands_at_its_release_commit_and_a_resume_repushes_it(
    tmp_path: Path,
) -> None:
    from tests.integration.queue_git import forge as make_forge
    from tests.integration.test_queue_build import _release_world, _run
    from tests.integration.test_queue_resume import Driver, KilledError

    w = _release_world(tmp_path)
    run = _run()

    class TrainDriver(Driver):
        def ports(self):  # type: ignore[no-untyped-def]
            from dataclasses import replace as with_

            return with_(super().ports(), release=run)

    d = TrainDriver(w, make_forge(w, tmp_path), config=QueueConfig(ci="none"), fresh=True)
    d.kill_on = lambda e: isinstance(e, QueueBuiltEvent)
    with pytest.raises(KilledError):
        d.one_pass()  # slot 1 recorded with its release, never pushed
    d.kill_on = lambda e: False
    for _ in range(5):
        d.one_pass()
    (land,) = d.events(QueueLandEvent)
    built = [e for e in d.events(QueueBuiltEvent) if e.release is not None]
    assert built and all(w.remote(f"refs/heads/fr-queue/{SCOPE}/slot-{e.slot}") for e in built)
    last = next(e for e in reversed(built) if [x.batch for x in land.entries][-1] == e.entry.batch)
    assert last.release is not None and land.main == last.release.sha == w.main()
    assert git(w.origin, "rev-list", "--parents", "-1", w.main()).split()[1:] == [last.sha]


# ------------------------------------------------------------ the facts of a slot (review p9-r1)

FACTS_PROGRAM = """\
import argparse, json, pathlib, subprocess
p = argparse.ArgumentParser()
p.add_argument("--tree"); p.add_argument("--facts")
a = p.parse_args()
facts = json.loads(pathlib.Path(a.facts).read_text())
prs = sorted(pr["number"] for pr in facts["prs"])
waits = sorted(w["number"] for w in facts["waiting"] or [])
tree = pathlib.Path(a.tree)
(tree / "release.txt").write_text("prs=%s waiting=%s\\n" % (prs, waits))
git = ["git", "-c", "user.name=bot", "-c", "user.email=bot@example.invalid"]
subprocess.run([*git, "add", "-A"], cwd=tree, check=True)
subprocess.run([*git, "commit", "-qm", "release"], cwd=tree, check=True)
kind = "rc" if waits else "final"
print(json.dumps({"schema": 1, "release": kind, "version": "1.0.0", "message": "release: v1"}))
"""


def _facts_driver(tmp_path: Path, ci: str = "none") -> Any:
    """A train of PR 1 (gate:tester) and PR 2 (no gate), whose program writes what its facts
    said: the PRs whose fragments count and those still waiting on a gate."""
    from dataclasses import replace as with_

    from fr.triage.queue_exec import ReleaseRun
    from fr.triage.queue_release import ReleaseInputs

    from tests.integration.queue_git import forge as make_forge
    from tests.integration.test_queue_resume import Driver

    w = world(tmp_path)
    w.move_main({"scripts/rel.py": FACTS_PROGRAM})
    w.pr(1, {"b.txt": "bravo\n"})
    w.pr(2, {"c.txt": "charlie\n"})
    w.fetch()
    labels = {1: ["gate:tester"], 2: []}

    def inputs(entries: Any) -> ReleaseInputs:
        slot = {e.pr: {"number": e.pr, "labels": labels[e.pr], "headRefName": e.head_ref}
                for e in entries}  # fmt: skip
        return ReleaseInputs(tags={}, last_final=None, since=None, merged=[],
                             fr_sha=None, slot_prs=slot)  # fmt: skip

    run = ReleaseRun(program=(sys.executable, "scripts/rel.py"), inputs=inputs)

    class TrainDriver(Driver):
        def ports(self):  # type: ignore[no-untyped-def]
            return with_(super().ports(), release=run)

    config = QueueConfig(ci=ci)  # type: ignore[arg-type]
    return TrainDriver(w, make_forge(w, tmp_path), config=config, fresh=True)


def _slot_two_said(d: Any) -> list[str]:
    return [git(d.w.origin, "show", f"{e.release.sha}:release.txt")
            for e in d.events(QueueBuiltEvent) if e.slot == 2 and e.release]  # fmt: skip


def test_a_slot_built_on_a_standing_combination_counts_the_members_ahead(tmp_path: Path) -> None:
    """Review p9-r1: slot 2 built on its own pass on slot 1's combination (the partial build)
    still counts PR 1: its gate waits, so the release is an RC, never a final."""
    from tests.integration.test_queue_resume import KilledError

    d = _facts_driver(tmp_path)
    d.kill_on = lambda e: isinstance(e, QueueBuiltEvent) and e.slot == 1
    with pytest.raises(KilledError):
        d.one_pass()  # slot 1 recorded; slot 2 is built by the next pass on its own
    d.kill_on = lambda e: False
    d.one_pass()
    said = _slot_two_said(d)
    assert said and all(s == "prs=[1, 2] waiting=[1]" for s in said), said
    assert {e.release.kind for e in d.events(QueueBuiltEvent) if e.release} == {"rc"}


def test_a_red_slot_is_tested_again_without_its_release_on_the_green_one(tmp_path: Path) -> None:
    """gates-and-queue R53: R13's fresh rebuild of a red slot 2 that carried a release, built on
    green slot 1, is tested without it, recording the release it left out and its checks."""
    from fr.triage.wave_queue import SlotCheck

    d = _facts_driver(tmp_path, ci="push")
    d.one_pass()  # both built
    first = next(e.sha for e in d.events(QueueBuiltEvent) if e.slot == 2)
    base_snapshot = d.snapshot

    def snapshot():  # type: ignore[no-untyped-def]
        snap = base_snapshot()
        slots = {c.sha: SlotCheck("failing", ("test",)) if c.sha == first else SlotCheck("green")
                 for c in replay(d.records[-1]).combos.values()}  # fmt: skip
        return dataclasses.replace(snap, slots=slots)

    d.snapshot = snapshot  # type: ignore[method-assign]
    d.one_pass()  # slot 2 red: rebuilt once, fresh, on slot 1
    builds = [e for e in d.events(QueueBuiltEvent) if e.slot == 2]
    assert len(builds) == 2, builds
    said = _slot_two_said(d)
    assert said == ["prs=[1, 2] waiting=[1]"], said  # the program ran for the first build only
    assert builds[0].release is not None and builds[1].release is None
    assert builds[1].retest_of == builds[0].release and builds[1].retest_checks == ["test"]
    assert builds[1].parent == next(e.sha for e in d.events(QueueBuiltEvent) if e.slot == 1)


# ------------------------------- a slot with no release is checked too (review p1-r28)

OWED_PROGRAM = """\
import argparse, json, pathlib
p = argparse.ArgumentParser()
p.add_argument("--tree"); p.add_argument("--facts")
a = p.parse_args()
facts = json.loads(pathlib.Path(a.facts).read_text())
owed = any(pr["number"] == 99 for pr in facts["prs"])
if owed:
    (pathlib.Path(a.tree) / "release.txt").write_text("9.9.9\\n")
print(json.dumps({"schema": 1, "release": "final" if owed else "none",
                  "version": "9.9.9" if owed else None,
                  "message": "release: v9.9.9" if owed else None, "why": "test",
                  "notes": ["left out: #3", "\\x1b[31mred"]}))
"""


def _bare_driver(tmp_path: Path, state: dict[str, Any]) -> Any:
    """A train of PRs 1 and 2, approved with no change fragment, whose slots carry no release.
    *state*: `owed` (the program makes one now) and `unread` (the inputs cannot be read)."""
    from dataclasses import replace as with_

    from fr.triage.approved_fragment import NONE
    from fr.triage.queue_exec import ReleaseRun
    from fr.triage.queue_release import ReleaseInputs, ReleaseProgramError
    from fr.triage.release_facts import approved_fragments

    from tests.integration.queue_git import forge as make_forge
    from tests.integration.test_queue_resume import Driver

    w = world(tmp_path)
    w.move_main({"scripts/rel.py": OWED_PROGRAM})
    w.pr(1, {"b.txt": "bravo\n"})
    w.pr(2, {"c.txt": "charlie\n"})
    git(w.origin, "update-ref", "refs/heads/fr", "main")
    w.fetch()

    class Fragments:
        """What the head's fragment is at a commit of `fr`: its file, by name."""

        def at_commit(self, head: Any, commit: str) -> str:
            name = f"{head[0].replace('/', '-')}.yaml"
            return git(w.clone, "ls-tree", commit, "--", name).strip() or NONE

    def inputs(entries: Any) -> ReleaseInputs:
        if state.get("unread"):
            raise ReleaseProgramError("HTTP 502")
        w.checkout.refresh_remote_branch("fr")
        sha = w.checkout.rev_parse("refs/remotes/origin/fr")
        approved_fragments(Fragments(), sha, [with_(e, fragment=NONE) for e in entries])  # type: ignore[arg-type]
        slot = {e.pr: {"number": e.pr, "labels": [], "headRefName": e.head_ref} for e in entries}
        owed = [{"number": 99, "labels": [], "headRefName": "x"}] if state.get("owed") else []
        return ReleaseInputs(tags={}, last_final=None, since=None, merged=owed, fr_sha=sha,
                             slot_prs=slot)  # fmt: skip

    run = ReleaseRun(program=(sys.executable, "scripts/rel.py"), inputs=inputs,
                     say=state.setdefault("said", []).append)  # fmt: skip

    class TrainDriver(Driver):
        def ports(self):  # type: ignore[no-untyped-def]
            return with_(super().ports(), release=run)

    d = TrainDriver(w, make_forge(w, tmp_path), config=QueueConfig(ci="push"), fresh=True)
    d.green = lambda sha: True
    return d


def _push_fragment(d: Any) -> None:
    """A writer pushes a change fragment for PR 2, which was approved with none."""
    writer = d.w.clone.parent / "writer"
    git(d.w.clone.parent, "clone", "-q", "-b", "fr", str(d.w.origin), str(writer))
    identity(writer)
    (writer / f"{d.w.prs[2].replace('/', '-')}.yaml").write_text("bump: major\n")
    git(writer, "add", "-A")
    git(writer, "commit", "-qm", "a fragment nobody approved")
    git(writer, "push", "-q", "origin", "fr")


@pytest.mark.parametrize("change", ["none", "fragment", "owed", "unread"])
def test_a_slot_with_no_release_lands_only_what_was_approved(tmp_path: Path, change: str) -> None:
    from fr.triage.model import QueueTrainEndEvent, QueueWaitEvent

    state: dict[str, Any] = {}
    d = _bare_driver(tmp_path, state)
    base = d.w.main()
    d.one_pass()  # both slots built, with no release
    built = d.events(QueueBuiltEvent)
    assert [e.release for e in built] == [None, None] and d.w.main() == base
    # review p1-r31: what the program says of the release, for each slot, safe to print
    assert state["said"][:2] == ["left out: #3", "[31mred"] and len(state["said"]) == 4
    if change == "fragment":  # after the pass that planned the landing fetched `fr`
        _push_fragment(d)
    elif change != "none":
        state[change] = True
    lines = d.one_pass()
    if change == "none":
        assert d.w.main() == built[-1].sha
        return
    assert d.w.main() == base and not d.events(QueueLandEvent), lines
    if change == "unread":
        assert not d.events(QueueTrainEndEvent) and d.events(QueueWaitEvent)
        state.clear()
        d.one_pass()
        assert d.w.main() == built[-1].sha
        return
    (end,) = d.events(QueueTrainEndEvent)
    said = "PR #2's change fragment" if change == "fragment" else "a release is owed now (9.9.9)"
    assert said in end.detail
    if change == "owed":  # and the train built again carries it
        d.one_pass()
        d.one_pass()
        assert d.events(QueueBuiltEvent)[-1].release.version == "9.9.9"
        assert d.w.main() == d.events(QueueBuiltEvent)[-1].release.sha


@pytest.mark.parametrize("pushed", [False, True])
def test_a_train_that_leaves_an_owed_release_out_lands_without_it(
    tmp_path: Path, pushed: bool
) -> None:
    """R53: while a release is blocked its trains carry none, so an owed one ends no train; a
    fragment nobody approved still does."""
    from fr.triage.model import QueueRecord, QueueReleaseBlockedEvent, QueueTrainEndEvent

    d = _bare_driver(tmp_path, {"owed": True})
    base = d.w.main()
    blocked = QueueReleaseBlockedEvent(kind="release_blocked", at=d.now(), version="9.9.9")
    d.records.append(QueueRecord(repo=REPO, scope=SCOPE, base=base, events=[blocked]))
    d.one_pass()
    if pushed:
        _push_fragment(d)
    d.one_pass()
    built = d.events(QueueBuiltEvent)
    assert [e.release for e in built] == [None, None], built
    (end,) = d.events(QueueTrainEndEvent)
    assert d.w.main() == (base if pushed else built[-1].sha)
    assert ("PR #2's change fragment" if pushed else "landed b1, b2") in end.detail


# ------------------------------------------ a landing proves each combination's tree (#2081)


def _with_file(w: World, sha: str, name: str) -> str:
    """A commit with *sha*'s parents whose tree also holds *name*: what `land_push`'s parents
    check cannot tell from the tested combination."""
    blob = w.clone.parent / "planted"
    blob.write_text("planted\n")
    oid = git(w.clone, "hash-object", "-w", str(blob))
    git(w.clone, "read-tree", "--index-output=" + str(w.clone.parent / "planted.index"), sha)
    env = {**os.environ, "GIT_INDEX_FILE": str(w.clone.parent / "planted.index")}
    for args in (["update-index", "--add", "--cacheinfo", f"100644,{oid},{name}"],):
        subprocess.run(["git", *args], cwd=w.clone, check=True, env=env)
    tree = subprocess.run(["git", "write-tree"], cwd=w.clone, check=True, env=env, text=True,
                          capture_output=True).stdout.strip()  # fmt: skip
    first, second = w.checkout.parents(sha)
    return git(w.clone, "commit-tree", tree, "-p", first, "-p", second, "-m", "planted")


def _planted(tmp_path: Path, slot: int):  # type: ignore[no-untyped-def]
    """A driver whose train stands, with slot *slot*'s combination replaced, in the queue
    record and on the slot branch, by a commit of the same parents and another tree."""
    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()  # builds and records both slots
    (good,) = [e for e in d.events(QueueBuiltEvent) if e.slot == slot]
    evil = _with_file(d.w, good.sha, "planted.txt")
    assert d.w.checkout.parents(evil) == d.w.checkout.parents(good.sha)
    git(d.w.clone, "push", "--quiet", "--force", "origin", f"{evil}:{slot_ref(SCOPE, slot)}")
    d.records[-1] = d.records[-1].model_copy(update={"events": [
        e.model_copy(update={"sha": evil}) if e is good else e for e in d.records[-1].events
    ]})  # fmt: skip
    return d, evil


def test_a_planted_combination_with_the_tested_parents_halts_the_queue(tmp_path: Path) -> None:
    """#2081: equal parents do not prove an equal tree. The combination is made again from its
    entries just before the push; another tree halts the queue and nothing moves."""
    d, evil = _planted(tmp_path, 2)
    base, heads = d.w.main(), (d.w.head(1), d.w.head(2))
    lines = d.one_pass()
    assert d.w.main() == base and (d.w.head(1), d.w.head(2)) == heads
    (halt,) = d.events(QueueHaltEvent)
    assert halt.state == "held" and evil[:12] in halt.detail and "tree" in halt.detail
    assert any("held" in line and evil[:12] in line for line in lines)
    d.one_pass()
    assert d.w.main() == base and len(d.events(QueueHaltEvent)) == 1  # it stays halted


def test_a_retry_after_a_planted_combination_builds_it_again_and_lands_the_real_one(
    tmp_path: Path,
) -> None:
    """The halt ends the train too: a retry that kept the recorded combination would halt on
    it again, without end."""
    d, evil = _planted(tmp_path, 2)
    d.one_pass()
    d.record(QueueRetryEvent(kind="queue_retry", at=d.now(), detail="operator"))
    for _ in range(4):
        d.one_pass()
    assert len(d.events(QueueHaltEvent)) == 1
    lands = d.events(QueueLandEvent)
    assert [e.batch for x in lands for e in x.entries] == ["b1", "b2"]
    files = git(d.w.origin, "ls-tree", "--name-only", "refs/heads/main").split()
    assert {"b.txt", "c.txt"} <= set(files) and "planted.txt" not in files


def test_a_landing_that_cannot_make_the_combination_again_waits_and_halts_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A git failure while proving the tree is no verdict on it: the pass lands nothing, and
    the next one lands."""
    from fr.triage.gitseam import GitError

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()
    base = d.w.main()
    real = Checkout.add_worktree

    def broken(self: Checkout, path: Path, rev: str) -> Any:
        if path.name == "prove":
            raise GitError("disk full")
        return real(self, path, rev)

    monkeypatch.setattr(Checkout, "add_worktree", broken)
    lines = d.one_pass()
    assert d.w.main() == base and d.events(QueueHaltEvent) == []
    assert d.events(QueueTrainEndEvent) == []
    assert any("disk full" in line and "later pass" in line for line in lines)
    assert set(lines) <= d.executor.quiet  # review d-r4: such a pass has not acted
    assert d.executor.cut_short
    monkeypatch.setattr(Checkout, "add_worktree", real)
    d.one_pass()
    assert len(d.events(QueueLandEvent)) == 1


def test_a_proof_that_keeps_failing_halts_naming_its_cause(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r3: tried again without end, a proof that can never be made held every PR
    behind it and told no one. The halt keeps the tested train, so a retry lands it."""
    from fr.triage.gitseam import GitError

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()
    real = Checkout.add_worktree

    def broken(self: Checkout, path: Path, rev: str) -> Any:
        if path.name == "prove":
            raise GitError("uv: not found")
        return real(self, path, rev)

    monkeypatch.setattr(Checkout, "add_worktree", broken)
    d.one_pass()
    d.clock += timedelta(minutes=d.config.check_wait_minutes)
    d.one_pass()
    (halt,) = d.events(QueueHaltEvent)
    assert "uv: not found" in halt.detail and "check_wait_minutes" in halt.detail
    monkeypatch.setattr(Checkout, "add_worktree", real)
    built = len(d.events(QueueBuiltEvent))
    d.record(QueueRetryEvent(kind="queue_retry", at=d.now(), detail="operator"))
    d.one_pass()
    assert len(d.events(QueueLandEvent)) == 1 and len(d.events(QueueBuiltEvent)) == built


def test_a_pr_red_on_a_planted_combination_is_not_handed_back(tmp_path: Path) -> None:
    """Review d-r5: b2 failed on top of a commit the queue then refuses, which says nothing
    about b2, so the halt ends the pass."""
    d, evil = _planted(tmp_path, 1)
    (second,) = [e for e in d.events(QueueBuiltEvent) if e.slot == 2]
    on_evil = git(d.w.clone, "commit-tree", d.w.checkout.tree_of(second.sha), "-p", evil,
                  "-p", second.head, "-m", "b2 on the planted commit")  # fmt: skip
    git(d.w.clone, "push", "--quiet", "--force", "origin", f"{on_evil}:{slot_ref(SCOPE, 2)}")
    d.records[-1] = d.records[-1].model_copy(update={"events": [
        e.model_copy(update={"sha": on_evil, "parent": evil}) if e is second else e
        for e in d.records[-1].events
    ]})  # fmt: skip
    record = d.records[-1]
    plan = QueuePlan(REPO, (
        QueueAction("queue-land", REPO, "land b1", entries=("b1",), sha=evil),
        QueueAction("queue-eject", REPO, "eject b2", entries=("b2",), reason="red", batch="b2"),
        QueueAction("queue-train-end", REPO, "the train ends"),
    ))  # fmt: skip
    d.executor.execute(plan, record, d.records)
    after = d.records[-1].events[len(record.events) :]
    assert [e.kind for e in after] == ["train_end", "queue_halt"]
    assert d.executor.cut_short  # review d-r8: the driver comments on no PR from this plan


def test_a_proof_failure_long_after_an_earlier_one_was_made_good_starts_its_own_clock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review d-r9: two one-off failures an hour apart, with a proof made between them, are no
    hour of failing."""
    from fr.triage.gitseam import GitError, TransientPushError

    from tests.integration.test_queue_resume import _driver

    d = _driver(tmp_path)
    d.one_pass()
    real_add, real_push = Checkout.add_worktree, Checkout.push_leased
    broken = {"proof": True, "push": True}

    def add(self: Checkout, path: Path, rev: str) -> Any:
        if path.name == "prove" and broken["proof"]:
            raise GitError("busy")
        return real_add(self, path, rev)

    def push(self: Checkout, refspecs: Any, leases: Any, *, atomic: bool) -> Any:
        if atomic and broken["push"]:
            raise TransientPushError("reset by peer")
        return real_push(self, refspecs, leases, atomic=atomic)

    monkeypatch.setattr(Checkout, "add_worktree", add)
    monkeypatch.setattr(Checkout, "push_leased", push)
    d.one_pass()  # the proof fails once
    broken["proof"] = False
    d.one_pass()  # made, but the push does not go through
    d.clock += timedelta(minutes=d.config.check_wait_minutes + 1)
    broken["proof"] = True
    d.one_pass()
    assert d.events(QueueHaltEvent) == []
    broken["proof"] = broken["push"] = False
    d.one_pass()
    assert len(d.events(QueueLandEvent)) == 1


def test_the_proof_applies_the_version_slot_the_build_applied(tmp_path: Path) -> None:
    from fr.triage.queue_tree_proof import prove_trees

    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"})
    w.pr(2, {"c.txt": "charlie\n"})
    w.fetch()
    entries = [w.entry(1, bump="minor"), w.entry(2, bump="patch")]
    built = build(w.checkout, w.main(), entries, "merge", version_block(),
                  scope=SCOPE, slots=(1, 2), scratch=w.scratch)  # fmt: skip
    prove_trees(w.checkout, w.main(), landings_of(built), entries, version_block(), Regen())
    with pytest.raises(MergeStopError, match="tree"):  # the bump is part of the tree
        prove_trees(w.checkout, w.main(), landings_of(built), [w.entry(1), w.entry(2)],
                    version_block(), Regen())  # fmt: skip


@pytest.mark.parametrize("source", [{"key": "project.nope"}, {"file": "gone.toml"}])
def test_a_version_that_cannot_be_read_accuses_nothing(
    tmp_path: Path, source: dict[str, str]
) -> None:
    """Review d-r11: the configuration may change after the build; that is no other tree, and
    no error to end the driver's pass with."""
    from fr.triage.queue_tree_proof import ProofUnreadError, prove_trees

    w = world(tmp_path)
    w.pr(1, {"b.txt": "bravo\n"})
    w.fetch()
    entries, block = [w.entry(1, bump="minor")], version_block()
    built = build(w.checkout, w.main(), entries, "merge", block,
                  scope=SCOPE, slots=(1,), scratch=w.scratch)  # fmt: skip
    moved = block.model_copy(update={"source": block.source.model_copy(update=source)})
    with pytest.raises(ProofUnreadError, match=next(iter(source.values()))):
        prove_trees(w.checkout, w.main(), landings_of(built), entries, moved, Regen())


def test_a_recorded_combination_whose_entries_conflict_is_refused(tmp_path: Path) -> None:
    """Entries that do not merge cannot have been the tested combination."""
    from fr.triage.queue_tree_proof import prove_trees

    w = world(tmp_path)
    w.pr(1, {"a.txt": "one\n"})
    w.pr(2, {"a.txt": "two\n"})
    w.fetch()
    (one,) = build(w.checkout, w.main(), [w.entry(1)], "merge", None,
                   scope=SCOPE, slots=(1,), scratch=w.scratch)  # fmt: skip
    fake = git(w.clone, "commit-tree", w.checkout.tree_of(one.sha), "-p", one.sha,
               "-p", w.head(2), "-m", "never merged")  # fmt: skip
    two = replace(one, sha=fake, parent=one.sha, entry=w.entry(2))
    with pytest.raises(MergeStopError, match="a.txt"):
        prove_trees(w.checkout, w.main(), landings_of([one, two]), [w.entry(1), w.entry(2)],
                    None, Regen())  # fmt: skip
