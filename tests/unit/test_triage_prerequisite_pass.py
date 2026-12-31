"""The pass with proofs (spec 2026-12-batch-prerequisite-ancestry R1-R6, R10, R13).

`drive_pass` is pure: it reads `Snapshot.proofs`. A dependent whose landings are not proven is
`held` before the in-flight cap is counted, so it takes no slot and stops no other batch; a
proof missing from a pass that read proofs is a hold too. `pass_proofs` asks only for a
proposed batch whose prerequisites are satisfied, and the driver keeps a merged PR's answer
for the process.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from fr.isolation.requires import Landing
from fr.triage.batch_drive import drive_pass
from fr.triage.model import Facts, Issue, Judgements, PullRequest
from fr.triage.prerequisites import (
    NOT_CHECKED,
    NOT_PROVEN,
    Hold,
    StartProof,
    hold_text,
    pass_proofs,
)
from fr.triage.views import drive_snapshot
from fr.triage.wave_driver_reads import ReadsMixin

from tests.unit.test_triage_prerequisites import Forge, merged, origin
from tests.unit.test_triage_prerequisites import _hermetic as _hermetic  # an autouse fixture

REPO = "example-org/demo"
HOLD = Hold("not-landed", "pre", "m on origin/main", "it is not in the clone", "the next pass")


def _issue(n: int, state: str = "open") -> Issue:
    return Issue(
        repo=REPO,
        number=n,
        title=f"i{n}",
        state=state,  # type: ignore[arg-type]
        url=f"https://github.com/{REPO}/issues/{n}",
        author_association="OWNER",
    )


def _world(*extra: dict[str, Any], closed: tuple[int, ...] = (1,)) -> tuple[Facts, Judgements]:
    """`pre` merged (#1 closed, PR #10), `dep` after it, `free` with none, and *extra*."""
    pr = PullRequest(
        repo=REPO,
        number=10,
        title="pre",
        state="MERGED",
        is_draft=False,
        url=f"https://github.com/{REPO}/pull/10",
        head_ref="feat/batch-pre",
        head_oid="0" * 40,
        author="operator",
        cross_repo=False,
        created_at="2026-12-29T11:00:00Z",
    )
    pre = merged("pre", 1).model_dump(mode="json", exclude_defaults=True)
    batches = [
        pre,
        {"id": "dep", "title": "dep", "ids": ["demo#2"], "after": ["pre"], "wave": 1},
        {"id": "free", "title": "free", "ids": ["demo#3"], "wave": 1},
        *extra,
    ]
    keys = {k for b in batches for k in b["ids"]}
    issues = [
        _issue(int(k.split("#")[1]), "closed" if int(k.split("#")[1]) in closed else "open")
        for k in keys
    ]
    facts = Facts(
        viewer="operator",
        schema=22,
        scope="example-org--demo",
        kind="repo",
        collected_at="2026-12-30T09:00:00+00:00",
        repos=[REPO],
        issues=issues,
        prs=[pr],
        config={},
    )
    judgements = Judgements.model_validate(
        {
            "schema": 21,
            "tiers": [{"n": 1, "title": "Now"}],
            "issues": {k: {"tier": 1} for k in keys},
            "batches": batches,
        }
    )
    return facts, judgements


def _kinds(snap: Any) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for a in drive_pass(snap).actions:
        out.setdefault(a.batch, []).append((a.kind, a.detail))
    return out


def test_an_unproven_batch_is_held_takes_no_slot_and_an_independent_one_starts() -> None:
    facts, judgements = _world()
    held = StartProof("dep", "feat/batch-dep", local=True, hold=HOLD)
    snap = replace(
        drive_snapshot(facts, judgements), max_inflight=1, proofs={"dep": held}, proofs_read=True
    )
    plan = drive_pass(snap)
    actions = {a.batch: (a.kind, a.detail) for a in plan.actions if a.batch in ("dep", "free")}
    assert actions["dep"] == ("held", hold_text(HOLD))
    assert actions["free"][0] == "dispatch"  # the cap of 1 is not taken by the hold
    assert plan.summary.pending >= 1 and "dep" not in plan.outstanding


def test_a_proven_batch_is_dispatched() -> None:
    facts, judgements = _world()
    proven = StartProof("dep", "feat/batch-dep", local=True, landings=(Landing("m" * 40, "pre"),))
    snap = replace(drive_snapshot(facts, judgements), proofs={"dep": proven}, proofs_read=True)
    assert _kinds(snap)["dep"][0][0] == "dispatch"


def test_a_missing_answer_is_held_when_proofs_were_read_and_not_checked_when_not() -> None:
    facts, judgements = _world()
    read = replace(drive_snapshot(facts, judgements), proofs_read=True)
    assert _kinds(read)["dep"] == [("held", NOT_PROVEN)]
    assert _kinds(drive_snapshot(facts, judgements))["dep"] == [("held", NOT_CHECKED)]


def test_an_unwaived_obsolete_prerequisite_is_blocked() -> None:
    facts, judgements = _world(
        {"id": "gone", "title": "gone", "ids": ["demo#4"]},
        {"id": "after-gone", "title": "x", "ids": ["demo#5"], "after": ["gone"], "wave": 1},
        closed=(1, 4),
    )
    snap = replace(drive_snapshot(facts, judgements), proofs_read=True)
    [(kind, detail)] = _kinds(snap)["after-gone"]
    assert kind == "blocked" and detail.startswith("waits on gone is obsolete; waive it with")


def test_proofs_are_asked_only_for_a_proposed_batch_whose_prerequisites_are_satisfied(
    tmp_path: Path,
) -> None:
    facts, judgements = _world(
        {"id": "waits", "title": "w", "ids": ["demo#6"], "after": ["free"], "wave": 1},
    )
    o = origin(tmp_path)
    _, landing = o.land("feat/batch-pre")
    forge = Forge()
    forge.merged(REPO, 10, landing)
    snap = drive_snapshot(facts, judgements)
    asked: list[str] = []

    def clone(repo: str) -> Any:
        asked.append(repo)
        return o.fetched()

    proofs = pass_proofs(
        judgements.batches,
        judgements.batches,
        facts,
        stages=snap.stages,
        labels=snap.dep_labels,
        lifecycle={},
        view=forge.view,
        clone=clone,
        local=lambda b: True,
    )
    assert list(proofs) == ["dep"]  # not `waits` (free is proposed), not `free` (no after)
    assert proofs["dep"].hold is None and forge.calls == [(REPO, 10)] and asked == [REPO]


def test_a_hold_is_asked_again_each_pass_and_an_unrelated_move_holds_nothing(
    tmp_path: Path,
) -> None:
    facts, judgements = _world()
    o = origin(tmp_path)
    forge = Forge()
    forge.merged(REPO, 10, "e" * 40)  # the forge names a commit origin does not have yet
    snap = drive_snapshot(facts, judgements)

    def proofs() -> dict[str, StartProof]:
        return pass_proofs(
            judgements.batches,
            judgements.batches,
            facts,
            stages=snap.stages,
            labels=snap.dep_labels,
            lifecycle={},
            view=forge.view,
            clone=lambda r: o.fetched(),
            local=lambda b: True,
        )

    first = proofs()["dep"]
    assert first.hold is not None and first.hold.kind == "not-landed"
    _, landing = o.land("feat/batch-pre")
    forge.merged(REPO, 10, landing)
    assert proofs()["dep"].hold is None  # the next pass: proven, nothing more from anyone
    o.move()
    assert proofs()["dep"].hold is None


def test_the_driver_keeps_a_merged_answer_for_the_process_and_an_unproving_one_for_the_pass() -> (
    None
):
    calls: list[int] = []
    answers = {
        10: {"state": "MERGED", "merge_commit": "m" * 40, "base_ref": "main"},
        11: {"state": "MERGED", "merge_commit": "", "base_ref": "main"},
    }

    class Client:
        def pr_view(self, repo: str, number: int) -> dict[str, Any]:
            calls.append(number)
            return answers[number]

    driver = SimpleNamespace(_landings={}, client=lambda facts, repo: Client())
    view = ReadsMixin._landing_view(driver, None)  # type: ignore[arg-type]
    for _ in range(3):
        view(REPO, 10)
        view(REPO, 11)
    again = ReadsMixin._landing_view(driver, None)  # type: ignore[arg-type]  # a later pass
    again(REPO, 10)
    again(REPO, 11)  # an answer that proves nothing is asked again on the next pass (p2-r17)
    assert calls == [10, 11, 11]
