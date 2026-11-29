"""Every reader of the gate ledger reads gate instances (spec 2026-11-29-tester-gate-walker R5).

A merged PR's `gate:<instance>` labels are the ledger. A label scoped to an environment
(`gate:tester@prod`, `gate:devops@staging`) holds its gate as the unscoped label does: the
kind readers test the base gate, the equality readers compare instances.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

from fr.labels import held_gates, passed_gates, pre_merge_held

from tests.unit.test_triage_batch_drive import NOW, _dispatched, _kinds, _snap
from tests.unit.test_triage_batch_drive_cmd import REPO, World, _batch, _dispatch_event, _state

PROD = "gate:tester@prod"
STAGING = "gate:devops@staging"


def test_the_label_readers_read_instances() -> None:
    assert held_gates({PROD, STAGING}) == {"tester@prod", "devops@staging"}
    assert held_gates({PROD, f"{PROD}-passed"}) == frozenset()
    assert passed_gates({f"{STAGING}-passed"}) == {"devops@staging"}
    assert pre_merge_held({STAGING}) == {"devops"}


# -- release status (release_status.py:196) ------------------------------------------------


def test_release_status_holds_a_pr_labelled_with_an_env_instance() -> None:
    from fr.release_status import release_status

    from tests.unit.test_release_status import FakeForge, _pr

    forge = FakeForge([_pr(2, "2026-10-03T00:00:00Z")], {2: [PROD, "gate:tester-passed"]})
    status = release_status(
        repo=REPO,
        last_final="v5.26.0",
        since="2026-10-02T00:00:00+00:00",
        forge=forge,
        owed_rows=lambda branch: {"tester@prod": ("row-a",)},
    )
    (waiting,) = status.waiting
    assert waiting.gates == ("tester@prod",)
    assert waiting.owed_rows == {"tester@prod": ("row-a",)}


# -- the collected close-out (batch_closeout.py:190) --------------------------------------


def test_the_collected_closeout_owes_no_batch_an_env_instance_holds(tmp_path: Path) -> None:
    from fr.triage.batch_closeout import closeout_owed
    from fr.triage.model import load_judgements

    merged = (NOW - timedelta(hours=1)).isoformat()
    for labels, owed in (([STAGING], False), ([STAGING, f"{STAGING}-passed"], True)):
        world = World()
        world.issues[7] = "closed"
        world.pr(101, "feat/batch-b1", [7], state="MERGED", labels=labels, merged_at=merged)
        _state(tmp_path, world, _batch("b1", 7, events=_dispatch_event("b1")))
        batches = load_judgements(tmp_path / "judgements.yaml").batches
        doc = world.facts().model_dump(by_alias=True)
        for issue in doc["issues"]:
            for pr in issue["prs"]:
                pr["labels"] = labels  # the merged PR's ledger, as collect reads it
        facts = type(world.facts()).model_validate(doc)
        got = [b.id for b in closeout_owed(batches, facts)]
        assert got == (["b1"] if owed else []), labels


# -- the drive pass (batch_drive.py:181) ----------------------------------------------------


def _landed(*labels: str, **kw: Any) -> Any:
    from fr.triage.batch_drive_types import GateLedger

    ledgers = {"b1": GateLedger(pr=101, labels=frozenset(labels), rows=kw.pop("rows", None))}
    return _snap(
        [_dispatched("b1", 7)],
        {"b1": "merged"},
        merged_at={"b1": NOW - timedelta(hours=1)},
        ledgers=ledgers,
        **kw,
    )


def test_the_drive_pass_never_closes_out_a_batch_an_env_instance_holds() -> None:
    from fr.triage.batch_drive import drive_pass, is_gated

    snap = _landed(PROD)
    assert is_gated(snap.batches[0], snap)
    plan = drive_pass(snap)
    assert "closeout" not in [k for k, _ in _kinds(plan.actions)]
    assert plan.summary.gated == 1
    passed = _landed(PROD, f"{PROD}-passed")
    assert not is_gated(passed.batches[0], passed)


# -- collect (collect.py:1070, :1099) -------------------------------------------------------


def test_collect_keeps_a_merged_pr_an_env_instance_still_holds() -> None:
    from fr.triage.collect import collect_facts

    from tests.unit.test_triage_collect import GATED_SCOPE, _gated_forge, _gated_pr
    from tests.unit.triage_fixtures import NOW as COLLECT_NOW

    repo = "example-org/alpha"
    held = _gated_pr(1, ["gate:tester", "gate:tester-passed", PROD])
    settled = _gated_pr(2, ["gate:devops", "gate:devops-passed", STAGING, f"{STAGING}-passed"])
    forge = _gated_forge(gated={repo: [held, settled]})
    facts = collect_facts(forge, GATED_SCOPE, now=COLLECT_NOW)
    assert [p.number for p in facts.gated_prs] == [1]


def test_collect_rereads_a_known_pr_whose_env_instance_is_held() -> None:
    from fr.triage.collect import _ledger_reads, parse_prs

    from tests.unit.test_triage_collect import _gated_forge, _gated_pr
    from tests.unit.triage_fixtures import NOW as COLLECT_NOW

    repo = "example-org/alpha"
    forge = _gated_forge()
    forge.merged_labels = {(repo, 1): [PROD], (repo, 2): ["gate:tester-passed"]}
    prs = [p for p, _ in parse_prs(repo, [_gated_pr(1, [PROD]), _gated_pr(2, [])])]
    since = COLLECT_NOW - timedelta(days=30)
    known = {(repo, 1): [PROD], (repo, 2): ["gate:tester", "gate:tester-passed"]}
    out = _ledger_reads(
        forge, prs, [("alpha", p.head_ref, since) for p in prs], [repo], None, known
    )
    asked = [kw["number"] for name, kw in forge.calls if name == "pr_labels"]
    assert asked == [1]  # an env instance still held: its labels are read again
    assert out[(repo, 1)].labels == [PROD]


# -- the lanes (lanes.py:53, :78) ------------------------------------------------------------


def test_the_lanes_read_an_env_instance_by_its_base_gate() -> None:
    from fr.triage.lanes import gated_pr_lane

    from tests.unit.test_triage_board_lanes import _gated_pr_of

    tester = gated_pr_lane(_gated_pr_of(1, [PROD]))
    assert tester is not None and tester.lane == "needs-tester"
    assert "gate:tester@prod" in tester.reason
    assert "--gate tester@prod" in tester.reason
    devops = gated_pr_lane(_gated_pr_of(2, [STAGING]))
    assert devops is not None and devops.lane == "needs-devops"
    assert "--gate devops@staging" in devops.reason
    assert gated_pr_lane(_gated_pr_of(3, [PROD, f"{PROD}-passed"])) is None


# -- readiness (readiness.py:208) and the wave queue (wave_queue.py:926) --------------------


def test_readiness_and_the_queue_barrier_hold_a_devops_env_instance() -> None:
    from fr.triage.readiness import gated
    from fr.triage.wave_queue import _is_barrier

    from tests.unit.test_wave_queue_planner import _batch as qbatch
    from tests.unit.test_wave_queue_planner import _live, _qs

    d = qbatch("d", 2)
    live = {"d": _live(101, "head-d", labels=(STAGING,))}
    qs = _qs([d], {"d": "pr-open"}, live=live, numbers={"d": 101})
    assert gated(d, live["d"], qs)
    released = _qs([d], {"d": "pr-open"}, live=live, numbers={"d": 101}, released=frozenset({"d"}))
    assert not gated(d, live["d"], released)
    assert _is_barrier(d.id, released)
    passed = {"d": _live(101, "head-d", labels=(STAGING, f"{STAGING}-passed"))}
    assert not _is_barrier(d.id, _qs([d], {"d": "pr-open"}, live=passed, released=frozenset({"d"})))
