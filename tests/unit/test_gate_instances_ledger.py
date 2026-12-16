"""Every reader of the gate ledger reads gate instances (spec 2026-11-29-tester-gate-walker R5).

A merged PR's `gate:<instance>` labels are the ledger. A label scoped to an environment
(`gate:tester@prod`, `gate:ops-post@staging`) holds its gate as the unscoped label does: the
kind readers test the base gate, the equality readers compare instances.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

from fr.artifacts.paths import ARTIFACT_ROOT
from fr.labels import held_gates, passed_gates, pre_merge_held

from tests.unit.test_triage_batch_drive import NOW, _dispatched, _kinds, _snap
from tests.unit.test_triage_batch_drive_cmd import REPO, World, _batch, _dispatch_event, _state
from tests.unit.triage_board_fixtures import NO_BLOCKERS

PROD = "gate:tester@prod"
STAGING = "gate:ops-post@staging"


def test_the_label_readers_read_instances() -> None:
    assert held_gates({PROD, STAGING}) == {"tester@prod", "ops-post@staging"}
    assert held_gates({PROD, f"{PROD}-passed"}) == frozenset()
    assert passed_gates({f"{STAGING}-passed"}) == {"ops-post@staging"}
    assert pre_merge_held({STAGING}) == set()  # gates-and-queue R29a: ops-post is after
    assert pre_merge_held({"gate:ops-pre"}) == {"ops-pre"}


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
    settled = _gated_pr(2, ["gate:ops-post", "gate:ops-post-passed", STAGING, f"{STAGING}-passed"])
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
    assert "--gate ops-post@staging" in devops.reason
    assert gated_pr_lane(_gated_pr_of(3, [PROD, f"{PROD}-passed"])) is None


# -- readiness (readiness.py:208) and the wave queue (wave_queue.py:926) --------------------


def test_readiness_holds_ops_pre_and_the_queue_barrier_an_ops_post_env_instance() -> None:
    """gates-and-queue R29a: `ops-pre` holds the merge; an `ops-post` instance does not, and
    still makes a released entry a barrier until it passes."""
    from fr.triage.readiness import gated
    from fr.triage.wave_queue import _is_barrier

    from tests.unit.test_wave_queue_planner import _batch as qbatch
    from tests.unit.test_wave_queue_planner import _live, _qs

    d = qbatch("d", 2)
    live = {"d": _live(101, "head-d", labels=(STAGING,))}
    qs = _qs([d], {"d": "pr-open"}, live=live, numbers={"d": 101})
    assert not gated(d, live["d"], qs)
    pre = {"d": _live(101, "head-d", labels=("gate:ops-pre", STAGING))}
    assert gated(d, pre["d"], _qs([d], {"d": "pr-open"}, live=pre, numbers={"d": 101}))
    live = pre
    released = _qs([d], {"d": "pr-open"}, live=live, numbers={"d": 101}, released=frozenset({"d"}))
    assert not gated(d, live["d"], released)
    assert _is_barrier(d.id, released)
    passed = {"d": _live(101, "head-d", labels=(STAGING, f"{STAGING}-passed"))}
    assert not _is_barrier(d.id, _qs([d], {"d": "pr-open"}, live=passed, released=frozenset({"d"})))


# == the instance readers (Task 2) ===========================================================

SPEC = f"{ARTIFACT_ROOT}/specs/2026-11-29-e-design.md"
PLAN_DIR = f"{ARTIFACT_ROOT}/plans/p"
ENV_SECTION = """## Verification

strategy: none
gate: developer
environments: staging
- rt: live — the tester walks it unscoped
- rs: live — the tester walks it at staging
- rd: live — the devops stage walks it at staging
gate: rs=tester@staging
gate: rd=ops-post@staging
"""
ENV_TEST_PLAN = """## Test Plan

- [tester] (rows: rt) click the page
- [tester@staging] (rows: rs) click the staging page
- [ops-post@staging] (rows: rd) walk the staging stage
"""
ENV_OPS = """schema_version: 3
ops:
  - id: k
    summary: unscoped
    phase: post-merge
  - id: ks
    summary: staging deploy
    phase: post-merge
    env: staging
"""
ISSUE = "derio-net/super-fr#9"


def _env_state() -> Any:
    from fr.run.model import RunState, StepRecord

    return RunState(
        run="run-1",
        workflow="fr-goal@1",
        branch="feat/x",
        started="2026-11-29T00:00:00+00:00",
        cursor="deliver",
        steps={
            "brainstorm": StepRecord(state="done", emitted={"spec": SPEC}),
            "plan": StepRecord(state="done", emitted={"plan": PLAN_DIR}),
        },
    )


def _env_repo(tmp_path: Path, **rows: dict[str, Any]) -> Path:
    from tests.unit.requirements_support import row, write_matrix

    root = tmp_path / "r"
    (root / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True)
    (root / SPEC).write_text(f"# E\n\n{ENV_SECTION}\n{ENV_TEST_PLAN}")
    write_matrix(
        root,
        [
            {**row(SPEC, rid=rid, status="walk-owed"), **rows.get(rid, {})}
            for rid in ("rt", "rs", "rd")
        ],
    )
    (root / PLAN_DIR).mkdir(parents=True)
    (root / PLAN_DIR / "ops.yaml").write_text(ENV_OPS)
    return root


def test_gate_items_filters_by_instance(tmp_path: Path) -> None:
    from fr.ops.holds import gate_items, gated_rows
    from fr.verification.exit import run_exit

    root, state = _env_repo(tmp_path), _env_state()
    staging = [i.what for i in gate_items(root, state, "ops-post@staging")]
    assert staging == [
        "op ks [post-merge]",
        "Test Plan step 3 (ops-post@staging)",
        "row rd (ops-post@staging)",
    ]
    assert [i.what for i in gate_items(root, state, "ops-post")] == ["op k [post-merge]"]
    tester = [i.what for i in gate_items(root, state, "tester@staging")]
    assert tester == ["Test Plan step 2 (tester@staging)", "row rs (tester@staging)"]
    assert [i.what for i in gate_items(root, state, "tester")] == [
        "Test Plan step 1 (tester)",
        "row rt (tester)",
    ]
    exit_ = run_exit(root, state)
    assert [r.id for r, _ in gated_rows(root, exit_, "tester@staging")] == ["rs"]


def test_dod_holds_on_an_env_instance(tmp_path: Path) -> None:
    from fr.run.dod import definition_of_done

    state = _env_state()
    state = state.model_copy(update={"steps": {"brainstorm": state.steps["brainstorm"]}})
    dod = definition_of_done(_env_repo(tmp_path), state)
    names = [g.name for g in dod.groups if g.name.startswith("gate:")]
    assert names == ["gate:tester", "gate:ops-post@staging", "gate:tester@staging"]  # R3 order
    staging = next(g for g in dod.groups if g.name == "gate:tester@staging")
    assert [i.what for i in staging.items] == [
        "Test Plan step 2 (tester@staging)",
        "row rs (tester@staging)",
    ]


def test_pr_body_owed_rows_read_instances(tmp_path: Path) -> None:
    from fr.acceptance.fold import load_effective
    from fr.record.pr_body import premature_closes, unaccounted
    from fr.verification.exit import run_exit

    root = _env_repo(tmp_path, rs={"status": "ci", "issues": [ISSUE]})
    state = _env_state()
    exit_ = run_exit(root, state)
    body = f"Closes {ISSUE}\n"
    (held,) = premature_closes(
        body, load_effective(root), ("derio-net", "super-fr"), lambda r: False, exit=exit_
    )
    assert held.ref == ISSUE and held.rows == ("rs",)
    owed_rows = [x.what for x in unaccounted(root, state, exit_) if x.kind == "row"]
    assert owed_rows == []  # rt, rs and rd are each held by a post-merge gate instance


def test_ledger_row_gate_equals_run_gate_by_instance(tmp_path: Path) -> None:
    from fr.triage.batch_drive_types import GatedRow
    from fr.triage.ledger import gated_rows_at

    from tests.unit.test_triage_exit_gates_drive import ISSUE as LEDGER_ISSUE
    from tests.unit.test_triage_exit_gates_drive import _ledger_repo

    section = (
        "strategy: candidate\nenvironments: staging\ngate: tester@staging\n"
        "- r-live: live — needs the merged build\ngate: r-live=tester\n"
    )
    read = gated_rows_at(_ledger_repo(tmp_path, walked=False, section=section), "origin/main",
                         "feat/batch-b1")  # fmt: skip
    assert read.run_gate == "tester@staging"
    assert read.rows[0] == GatedRow("r-live", "tester", walked=False, issues=(LEDGER_ISSUE,))
    # r-other inherits the run gate, an instance; r-live's own line names another one
    assert read.run_gate_inherited is True
    assert read.envs == ("staging",)


def test_pr_gates_actions_per_instance() -> None:
    from fr.triage.batch_drive_types import GatedRow, GateLedger
    from fr.triage.pr_gates import gate_actions

    rows = (
        GatedRow("rs", "tester@staging", walked=True),
        GatedRow("rt", "tester", walked=False),
        GatedRow("rd", "ops-post@staging", walked=True),
    )
    labels = frozenset({"gate:tester", "gate:tester@staging", "gate:ops-post@staging"})
    ledger = GateLedger(pr=7, labels=labels, rows=rows, ops_promoted=True, blockers=NO_BLOCKERS)
    passes = [a.gate for a in gate_actions("b1", REPO, ledger, (), set()) if a.kind == "gate-pass"]
    assert passes == ["tester@staging"]  # ops-post@staging is the ops' to pass (R13), by base
    unpromoted = GateLedger(pr=7, labels=labels, rows=rows, blockers=NO_BLOCKERS)
    got = [a.gate for a in gate_actions("b1", REPO, unpromoted, (), set()) if a.kind == "gate-pass"]
    assert got == ["ops-post@staging", "tester@staging"]


def test_backfill_tracker_markers_round_trip_an_instance() -> None:
    from fr.gatebackfill import trackers as t

    body = t.tracker_body("row:r-1", "title", "tester@staging", 41)
    assert t.fr_gate_marker(body) == ("tester@staging", 41)
    passed = f"x\n{t.passed_marker('tester@staging', 41)}\n<!-- fr-owed:row:r-1 -->"
    assert t.fr_passed_marker(passed) == ("tester@staging", 41)
    adopt = t.adopt_marker("row:r-1", "ops-post@prod", 41)
    assert "gate:ops-post@prod" in adopt


def test_backfill_candidates_read_a_devops_instance() -> None:
    from fr.gatebackfill.candidates import gate_for
    from fr.gatebackfill.model import _post_merge

    assert gate_for("spec:s", spec_run_gate="ops-post@prod") == "ops-post@prod"
    assert gate_for("spec:s", spec_run_gate="tester@prod") == "tester@prod"
    assert gate_for("spec:s", spec_run_gate="ops-post") == "ops-post"
    assert gate_for("spec:s", spec_run_gate="owner") == "tester"
    assert _post_merge("ops-post@prod") == "ops-post@prod"


def test_backfill_close_is_keyed_by_instance() -> None:
    from fr.gatebackfill import close
    from fr.gatebackfill import trackers as t

    from tests.unit.fakes import FakeGhClient

    fake = FakeGhClient()
    fake.comment_author = "fr-bot"
    for n, gate in ((5, "tester@staging"), (6, "tester")):
        fake.add_issue(
            REPO, n, labels={"fr:owed"}, body=t.tracker_body(f"row:r-{n}", "t", gate, 41)
        )
    report = close.close_gate_trackers(fake, REPO, 41, "tester@staging", "n")
    assert report.closed == [5]


def test_label_sync_writes_one_gate_label_per_instance() -> None:
    from fr.verification.labels import desired_labels

    names = [d.name for d in desired_labels(frozenset({"live"}), frozenset(
        {"developer", "tester", "tester@staging", "ops-post@staging"}))]  # fmt: skip
    assert names == [
        "verification:live",
        "gate:ops-post@staging",
        "gate:tester",
        "gate:tester@staging",
    ]


def test_a_run_gated_only_by_a_devops_instance_is_devops_gated(tmp_path: Path) -> None:
    from fr.run.closeout import devops_gated

    state = _env_state()
    state = state.model_copy(update={"steps": {"brainstorm": state.steps["brainstorm"]}})
    root = _env_repo(tmp_path)
    assert devops_gated(root, state)  # rd's ops-post@staging, with no plan ops at all


def test_collect_finds_a_pr_held_only_by_an_env_instance_label() -> None:
    """Review finding p2-collect-misses-env-only-gate-labels (R5): no unscoped label at all."""
    from fr.triage.collect import collect_facts

    from tests.unit.test_triage_collect import GATED_SCOPE, _gated_forge, _gated_pr
    from tests.unit.triage_fixtures import NOW as COLLECT_NOW

    repo = "example-org/alpha"
    only_env = _gated_pr(3, [PROD])
    passed = _gated_pr(4, [STAGING, f"{STAGING}-passed"])
    forge = _gated_forge(gated={repo: [only_env, passed]})
    facts = collect_facts(forge, GATED_SCOPE, now=COLLECT_NOW)
    assert [p.number for p in facts.gated_prs] == [3]
    read = [kw["label"] for name, kw in forge.calls if name == "list_merged_prs_by_label"]
    assert PROD in read and f"{STAGING}-passed" not in read


def test_rest_client_lists_label_names_by_prefix() -> None:
    from fr.real_ghrestclient import RealGhRestClient

    client = RealGhRestClient.__new__(RealGhRestClient)
    client._paged = lambda route, **_: [  # type: ignore[method-assign]
        {"name": "gate:tester@prod"},
        {"name": "bug"},
        {"name": "gate:tester"},
    ]
    assert client.list_label_names("example-org/alpha", "gate:") == [
        "gate:tester",
        "gate:tester@prod",
    ]


def test_an_unreadable_ops_carrier_passes_no_devops_instance_on_rows() -> None:
    """l-errors-r4: the ops could not be read, so ops-post@<env> may be one they promote:
    walked rows pass no devops instance, scoped or not; tester instances still pass."""
    from fr.triage.batch_drive_types import GatedRow, GateLedger
    from fr.triage.pr_gates import gate_actions

    rows = (
        GatedRow("rs", "tester@prod", walked=True),
        GatedRow("rd", "ops-post@prod", walked=True),
    )
    labels = frozenset({"gate:ops-post", "gate:ops-post@prod", "gate:tester@prod"})
    ledger = GateLedger(pr=7, labels=labels, rows=rows, ops_promoted=True,
                        promoted=frozenset({"ops-post"}), promotion_unknown=True,
                        blockers=NO_BLOCKERS)  # fmt: skip
    passes = [a.gate for a in gate_actions("b1", REPO, ledger, (), set()) if a.kind == "gate-pass"]
    assert passes == ["tester@prod"]
    known = GateLedger(pr=7, labels=labels, rows=rows, ops_promoted=True,
                       promoted=frozenset({"ops-post"}), blockers=NO_BLOCKERS)  # fmt: skip
    passes = [a.gate for a in gate_actions("b1", REPO, known, (), set()) if a.kind == "gate-pass"]
    assert passes == ["ops-post@prod", "tester@prod"]  # read: only the unscoped one is the ops'


def test_gh1833_the_lane_names_a_malformed_gate_label() -> None:
    from fr.triage.lanes import gated_pr_lane

    from tests.unit.test_triage_board_lanes import _gated_pr_of

    alone = gated_pr_lane(_gated_pr_of(4, ["gate:ops-post@Prod"]))
    assert alone is not None and alone.lane == "needs-devops"
    assert "malformed" in alone.reason and "gate:ops-post@Prod" in alone.reason
    assert "--gate" not in alone.reason  # no pass command for a label that is no instance
    beside = gated_pr_lane(_gated_pr_of(5, [PROD, "gate:ops-post@Prod"]))
    assert beside is not None and "gate:tester@prod" in beside.reason
    assert "gate:ops-post@Prod" in beside.reason


def test_gh1833_d_r1_the_driver_never_passes_a_gate_for_a_mistyped_hold() -> None:
    """Review d-r1: a mistyped hold is no instance, so the driver plans no `gate-pass` for
    it (a pass would add `gate:ops-post-passed`, close trackers and repeat every pass), nor
    for any instance beside it, whose order check it refuses: one `gate-held` report names
    the label until it is relabelled."""
    from fr.triage.batch_drive_types import GatedRow, GateLedger
    from fr.triage.pr_gates import gate_actions

    rows = (GatedRow("rd", "ops-post", walked=True),)
    for labels in ({"gate:ops-post@Prod"}, {"gate:ops-post", "gate:ops-post@Prod"}):
        ledger = GateLedger(pr=7, labels=frozenset(labels), rows=rows, blockers=NO_BLOCKERS)
        acts = gate_actions("b1", REPO, ledger, (), set())
        assert [a.kind for a in acts] == ["gate-held"], acts
        assert "gate:ops-post@Prod" in acts[0].detail


def test_gh1833_the_order_check_refuses_every_pass_beside_a_mistyped_hold() -> None:
    """Security review: a mistyped hold may be an earlier instance (`gate:ops-post@Prod` for
    ops-post@prod), so no instance passes while it is on the PR."""
    from fr.verification.labels import order_refusal

    labels = {"gate:tester@prod", "gate:ops-post@Prod"}
    refused = order_refusal(labels, ("prod",), "tester@prod")
    assert refused is not None and "gate:ops-post@Prod" in refused
    assert order_refusal({"gate:tester@prod"}, ("prod",), "tester@prod") is None


def test_gh1833_release_status_holds_a_release_on_a_mistyped_hold() -> None:
    from fr.release_status import release_status

    from tests.unit.test_release_status import FakeForge, _pr

    forge = FakeForge([_pr(9, "2026-10-03T00:00:00Z")], {9: ["gate:tester@Prod"]})
    status = release_status(
        repo=REPO,
        last_final="v5.26.0",
        since="2026-10-02T00:00:00+00:00",
        forge=forge,
        owed_rows=lambda branch: {},
    )
    (waiting,) = status.waiting
    assert waiting.gates == ("tester@Prod",)
