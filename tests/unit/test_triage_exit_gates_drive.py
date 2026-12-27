"""The driver's gate routing (spec 2026-10-14-exit-gates R13, R14, §D `drive_pass` step 2).

A landed batch whose merged PR carries an unpassed `gate:tester` / `gate:ops-post` label
is gated: the driver never closes it out. The first pass that sees it labels the issues
its gated rows cite `fr:awaiting-live`, and once every row a gate gates reads `walked`
in the default branch's matrix it plans the gate pass (label swap + comment). The pass
is pure (`drive_pass` over a hand-built `Snapshot`); the executor's forge writes are
pinned against the in-memory forge of `test_triage_batch_drive_cmd`.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.commands import triage_batch_cmd
from fr.labels import held_gates
from fr.triage import ci_none, wave_driver_snapshot
from fr.triage.batch_drive import (
    GatedRow,
    GateLedger,
    action_line,
    awaiting_unlabelled,
    drive_pass,
    is_gated,
    summary_line,
)
from fr.triage.ledger import LedgerRead
from fr.triage.views import drive_snapshot
from fr.triage.wave_driver import WaveDriver

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive import NOW, _dispatched, _kinds, _snap
from tests.unit.test_triage_batch_drive_cmd import (
    REPO,
    DriveCheckout,
    World,
    _batch,
    _dispatch_event,
    _drive,
    _lines,
    _state,
    clone_policy_from_forge,
)
from tests.unit.triage_board_fixtures import NO_BLOCKERS

ISSUE = f"{REPO}#7"
DUE = {"merged_at": {"b1": NOW - timedelta(hours=1)}}  # past the close-out fallback


def _ledger(*labels: str, rows: tuple[GatedRow, ...] | None = None) -> dict[str, GateLedger]:
    return {"b1": GateLedger(pr=101, labels=frozenset(labels), rows=rows, blockers=NO_BLOCKERS)}


def _landed(**kw: Any) -> Any:
    b1 = _dispatched("b1", 7)
    return _snap([b1], {"b1": "merged"}, **DUE, **kw)


# ----------------------------------------------------------------- the predicate


def test_held_gates_are_the_unpassed_post_merge_gates() -> None:
    assert held_gates({"gate:tester", "gate:ops-post-passed", "gate:ops-post"}) == {"tester"}
    assert held_gates({"gate:tester", "gate:tester-passed"}) == frozenset()
    assert held_gates({"gate:owner", "verification:live"}) == frozenset()  # not post-merge


def test_is_gated_reads_the_ledger_of_a_landed_batch_only() -> None:
    snap = _landed(ledgers=_ledger("gate:tester"))
    assert is_gated(snap.batches[0], snap)
    assert not is_gated(snap.batches[0], _landed(ledgers=_ledger("gate:tester-passed")))
    assert not is_gated(snap.batches[0], _landed())  # labels never read: no evidence


# ------------------------------------------------------------------ step 2 (R13)


def test_a_gated_landed_batch_is_never_closed_out() -> None:
    plan = drive_pass(_landed(ledgers=_ledger("gate:tester")))

    assert "closeout-fr" not in [k for k, _ in _kinds(plan.actions)]
    assert plan.summary.gated == 1 and plan.summary.closing == 0
    assert plan.summary.done  # a gate waits on a person: it never keeps a drive alive
    assert summary_line(plan.summary).endswith("gated 1")


def test_a_passed_gate_closes_out_normally() -> None:
    plan = drive_pass(_landed(ledgers=_ledger("gate:tester", "gate:tester-passed")))
    assert ("closeout-fr", "b1") in _kinds(plan.actions)
    assert plan.summary.gated == 0


def test_the_first_gated_pass_labels_the_issues_its_gated_rows_cite() -> None:
    rows = (GatedRow("row-a", "tester", walked=False, issues=(ISSUE, f"{REPO}#8")),)
    plan = drive_pass(
        _landed(ledgers=_ledger("gate:tester", rows=rows), awaiting_unlabelled=frozenset({ISSUE}))
    )

    awaiting = [a for a in plan.actions if a.kind == "awaiting-live"]
    assert [(a.batch, a.key, a.pr) for a in awaiting] == [("b1", ISSUE, 101)]  # #8 has it
    assert action_line(awaiting[0]).startswith(f"awaiting-live b1: label {ISSUE}")


def test_every_gated_row_walked_plans_the_gate_pass() -> None:
    rows = (
        GatedRow("row-a", "tester", walked=True, issues=(ISSUE,)),
        GatedRow("row-b", "tester", walked=True),
        GatedRow("row-c", "ops-post", walked=False),
    )
    plan = drive_pass(_landed(ledgers=_ledger("gate:tester", "gate:ops-post", rows=rows)))

    (passing,) = [a for a in plan.actions if a.kind == "gate-pass"]
    assert (passing.batch, passing.gate, passing.pr) == ("b1", "tester", 101)
    assert "row-a, row-b" in passing.detail
    assert "closeout-fr" not in [k for k, _ in _kinds(plan.actions)]  # devops still holds


def test_a_gate_with_no_row_passes_only_explicitly() -> None:
    """R14: a run-level `gate: ops-post` has no row to walk: `fr gate pass` is its route."""
    plan = drive_pass(_landed(ledgers=_ledger("gate:ops-post", rows=())))
    assert [a for a in plan.actions if a.kind == "gate-pass"] == []


def test_unread_rows_plan_no_label_and_no_pass() -> None:
    plan = drive_pass(
        _landed(ledgers=_ledger("gate:tester"), awaiting_unlabelled=frozenset({ISSUE}))
    )
    assert [a for a in plan.actions if a.kind in ("awaiting-live", "gate-pass")] == []


# ---------------------------------------------------------- the board shares it


def test_the_boards_snapshot_reads_the_ledger_from_facts() -> None:
    """`views` builds its snapshot from facts alone; a merged PR's labels are there."""
    world = World()
    world.issues[7] = "open"
    world.pr(101, "feat/batch-b1", [7], state="MERGED", labels=["gate:tester"],
             merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    facts = _ledger_facts(world)
    judgements = _judgements()

    snap = drive_snapshot(facts, judgements)

    assert snap.ledgers["b1"] == GateLedger(pr=101, labels=frozenset({"gate:tester"}))
    assert is_gated(next(b for b in snap.batches if b.id == "b1"), snap)


def _ledger_facts(world: World) -> Any:
    facts = world.facts()
    issues = [
        i.model_copy(update={"prs": [p.model_copy(update={"labels": world.prs[p.number]["labels"]})
                                     for p in i.prs]})
        for i in facts.issues
    ]  # fmt: skip
    return facts.model_copy(update={"issues": issues})


def _judgements() -> Any:
    from fr.triage.model import Judgements

    return Judgements.model_validate(
        {"schema": 3, "tiers": [{"n": 1, "title": "Now"}], "issues": {"super-fr#7": {"tier": 1}},
         "batches": [{"id": "b1", "title": "b1", "ids": ["super-fr#7"], "wave": 1,
                      "events": [{"kind": "dispatch", "at": "2026-10-01T10:00:00Z",
                                  "runner": "fake", "handle": "h",
                                  "branch": "feat/batch-b1"}]}]}
    )  # fmt: skip


# ------------------------------------------------------------- the executor


class GatedWorld(World):
    """The in-memory forge, with a merged PR's labels in facts and the two PR writes."""

    def _pr(self, n: int) -> Any:
        pr = super()._pr(n)
        return pr.model_copy(update={"labels": list(self.prs[n]["labels"])})

    def edit_pr_labels(
        self, repo: str, pr: int, *, add: frozenset[str], remove: frozenset[str]
    ) -> None:
        self.calls.append(f"pr labels {pr} +{sorted(add)} -{sorted(remove)}")
        kept = [x for x in self.prs[pr]["labels"] if x not in remove]
        self.prs[pr]["labels"] = kept + sorted(add - set(kept))

    def comment_pr(self, repo: str, pr: int, body: str) -> None:
        self.calls.append(f"pr comment {pr}: {body}")

    def edit_issue_labels(self, repo: str, number: int, **kw: Any) -> None:
        self.calls.append(f"issue labels {number} +{sorted(kw.get('add', ()))}")

    def __init__(self, *a: Any, **k: Any) -> None:
        super().__init__(*a, **k)
        self.trackers: dict[int, str] = {}
        self.tracker_authors: dict[int, str] = {}  # a tracker's author, when not the viewer's
        self.adopted: dict[int, tuple[str, str]] = {}  # foreign issue -> (body, fr's comment)
        self.list_labels: list[Any] = []  # p3-r5: the `labels` each list_issues call carried
        self.list_error: Exception | None = None  # p3-r6

    def viewer_login(self) -> str:
        return "fr-bot"

    def list_issues(self, repo: str, state: str, limit: int, fields: Any = None,
                    labels: Any = None) -> list[dict[str, Any]]:  # fmt: skip
        self.list_labels.append(labels)
        if self.list_error is not None:
            raise self.list_error
        return [{"number": n, "body": b, "labels": [{"name": "fr:owed"}],
                 "author": {"login": self.tracker_authors.get(n, "fr-bot")}}
                for n, b in self.trackers.items()] + [
                {"number": n, "body": b, "labels": [{"name": "fr:owed"}],
                 "author": {"login": "someone-else"}} for n, (b, _c) in self.adopted.items()
        ]  # fmt: skip

    def close_issue(self, repo: str, number: int, comment: str) -> None:
        self.calls.append(f"issue close {number}: {comment}")

    def list_issue_comments(self, repo: str, number: int) -> list[dict[str, Any]]:
        if number in self.adopted:
            return [{"author": "fr-bot", "body": self.adopted[number][1]}]
        return super().list_issue_comments(repo, number)


LANDED = "1" * 40
"""The commit every merged PR of a gated world landed with (batch-landing-evidence R1): the
world's clone is a fake, so the landing is given; `test_triage_landing_drive.py` finds it."""


def landed_at(commit: str = LANDED, branch: str = "", pr: int = 1) -> Any:
    from fr.triage.baseline import Baseline
    from fr.triage.model import BaselineRecord

    record = BaselineRecord(repo=REPO, pr=pr, head="h" * 40, merge_commit="m" * 40,
                            merged_at="2026-12-20T10:00:00Z", placement="quiet", commit=commit,
                            feature="2026-12-x", run="r1")  # fmt: skip
    return Baseline(record, branch)


@pytest.fixture(name="gworld")
def gworld_fixture(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> GatedWorld:
    import json

    from fr.triage.wave_driver_landing import LandingMixin

    w = GatedWorld()
    monkeypatch.setattr(
        LandingMixin,
        "_landing",
        lambda self, f, j, c, pr: landed_at(branch=pr.head_ref, pr=pr.number),
    )

    def _recollect(scope: Any, target: Path, **_: Any) -> None:
        (target / "facts.json").write_text(json.dumps(w.facts().to_json()), "utf-8")

    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setattr(triage_batch_cmd, "_now", lambda: NOW)
    monkeypatch.setattr(ci_none, "ci_is_none", lambda path: False)
    monkeypatch.setattr(triage_batch_cmd, "recollect", _recollect)
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: w)
    fake = DriveCheckout(tmp_path / "clone", w)
    fake.path.mkdir()
    fake.released = True
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: fake)
    runner = FakeRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    w.runner = runner  # type: ignore[attr-defined]
    return w


def _gated(world: GatedWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
           rows: tuple[GatedRow, ...]) -> None:  # fmt: skip
    world.issues[7] = "open"
    world.pr(101, "feat/batch-b1", [7], state="MERGED", labels=["gate:tester"],
             merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    _state(tmp_path, world, _batch("b1", 7, events=_dispatch_event("b1")))
    seen: list[tuple[str, str]] = []

    def _rows(checkout: Any, ref: str, branch: str, **_: Any) -> LedgerRead:
        seen.append((ref, branch))
        return LedgerRead(rows, run_gate="none", run_gate_inherited=False, blockers=NO_BLOCKERS)

    monkeypatch.setattr(wave_driver_snapshot, "gated_rows_at", _rows)
    world.rows_read = seen  # type: ignore[attr-defined]


def test_without_yes_the_gate_actions_are_planned_and_nothing_is_written(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))

    code, out = _drive(tmp_path)

    assert code == 0, out
    assert _lines(out, "awaiting-live") == [f"awaiting-live b1: label {ISSUE} fr:awaiting-live"]
    assert _lines(out, "gate-pass")[0].startswith("gate-pass b1: PR #101")
    assert not [
        c for c in gworld.calls if c.startswith(("pr labels", "pr comment", "issue labels"))
    ]
    assert gworld.rows_read == [("origin/main", "feat/batch-b1")]  # type: ignore[attr-defined]
    assert _lines(out, "closeout") == []


def test_a_pass_that_reads_every_repo_keeps_no_fold_of_an_earlier_one(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A fold asks which pass labels count, and that answer changes with no tip moving."""
    from fr.triage import ledger

    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", False),))
    monkeypatch.setitem(ledger._FOLDS, ("an earlier pass",), None)  # type: ignore[arg-type]
    code, out = _drive(tmp_path)
    assert code == 0, out
    assert ("an earlier pass",) not in ledger._FOLDS


def test_with_yes_the_driver_labels_the_issue_and_swaps_the_gate(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert "issue labels 7 +['fr:awaiting-live']" in gworld.calls
    assert "pr labels 101 +['gate:tester-passed'] -['gate:tester']" in gworld.calls
    (comment,) = [c for c in gworld.calls if c.startswith("pr comment 101")]
    assert "tester" in comment and "row-a" in comment
    assert gworld.prs[101]["labels"] == ["gate:tester-passed"]
    assert gworld.runner.dispatched == []  # type: ignore[attr-defined]  # no close-out yet


def test_with_yes_the_rows_walked_pass_also_closes_the_prs_trackers(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.gatebackfill.trackers import tracker_body

    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    gworld.trackers = {
        31: tracker_body("row:row-a", "t", "tester", 101),
        32: tracker_body("row:row-b", "t", "tester", 102),  # another PR: left open
    }

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    closes = [c for c in gworld.calls if c.startswith("issue close")]
    assert [c.split(":")[0] for c in closes] == ["issue close 31"]
    assert "Gate tester passed on #101" in closes[0]
    assert "closed trackers #31" in "\n".join(_lines(out, "gate-pass"))
    assert gworld.list_labels == [["fr:owed"]]  # p3-r5: narrowed on the forge


def test_the_driver_route_prints_the_adopt_close_and_discharge_lines(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p3-r2: R12 asks both routes for the adopt `gh issue close` and the discharge lines."""
    from fr.gatebackfill.trackers import adopt_comment, tracker_body

    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    monkeypatch.setattr(WaveDriver, "path_of", lambda self, repo: tmp_path)
    gworld.trackers = {31: tracker_body("row:row-a", "t", "tester", 101)}
    gworld.adopted = {  # type: ignore[attr-defined]
        40: ("a human's issue", adopt_comment("row:row-b", "tester", 101))
    }

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    lines = out.splitlines()
    at = next(i for i, x in enumerate(lines) if x.startswith("gate-pass "))
    after = "\n".join(lines[at + 1 :])
    assert "gh issue close 40 --repo" in after
    assert "fr acceptance set-status --id row-a" in after
    assert "fr acceptance set-status --id row-b" in after


def test_a_tracker_close_failure_leaves_the_gate_pass_a_success(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p3-r6: the pass already happened; a tracker error is reported, never a failed write."""
    from tests.unit.fakes import FakeGhError

    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    gworld.list_error = FakeGhError("rate limited")

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert gworld.prs[101]["labels"] == ["gate:tester-passed"]
    (line,) = _lines(out, "gate-pass")
    assert "gate:tester -> gate:tester-passed" in line and "rate limited" in line
    assert "failed" not in line.split(";")[0]


def test_a_tracker_close_oserror_completes_the_pass_and_prints_the_gate_pass_line(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R12 (gh#1299): an error outside the forge's family never aborts the driver's pass."""
    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    gworld.list_error = OSError("disk gone")  # type: ignore[assignment]

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    (line,) = _lines(out, "gate-pass")
    assert "gate:tester -> gate:tester-passed" in line and "disk gone" in line


# ------------------------------------------- the default branch's rows (gitseam)


def _git(cwd: Path, *args: str) -> str:
    import subprocess

    return subprocess.run(
        ["git", *args], cwd=cwd, check=True, capture_output=True, text=True
    ).stdout.strip()


def _ledger_repo(tmp_path: Path, *, walked: bool, section: str | None = None,
                 other: bool = True, ops: bool | None = None,
                 later_fail: bool = False) -> Any:  # fmt: skip
    """A clone whose `origin/main` holds a run on feat/batch-b1, its spec and the matrix."""
    from fr.run.model import RunState, StepRecord, dump_run_state, run_path
    from fr.triage.gitseam import Checkout

    from tests.unit.requirements_support import row, write_matrix

    origin = tmp_path / "origin.git"
    _git(tmp_path, "init", "--quiet", "--bare", "--initial-branch=main", str(origin))
    clone = tmp_path / "clone"
    _git(tmp_path, "clone", "--quiet", str(origin), str(clone))
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(clone, "config", k, v)
    spec = f"{ARTIFACT_ROOT}/specs/s.md"
    (clone / spec).parent.mkdir(parents=True)
    section = section or "strategy: candidate\n- r-live: live — needs the merged build\n"
    (clone / spec).write_text(f"# Spec\n\n## Requirements\n\nR1. x\n\n## Verification\n\n{section}")
    live = {**row(spec, rid="r-live"), "issues": [ISSUE],
            "status": "walked" if walked else "walk-owed"}  # fmt: skip
    if walked:
        live["walks"] = [{"strategy": "live", "harness": "claude-code", "model": "m",
                          "outcome": "pass", "at": "2026-10-02", "evidence": "log"}]  # fmt: skip
        if later_fail:
            live["walks"].append({"strategy": "live", "harness": "claude-code", "model": "m",
                                  "outcome": "fail", "at": "2026-10-03",
                                  "evidence": "log"})  # fmt: skip
    write_matrix(clone, [live, *([row(spec, rid="r-other")] if other else [])])
    brainstorm = StepRecord(state="done", emitted={"spec": spec})
    steps = {"brainstorm": brainstorm}
    if ops is not None:  # a plan, with or without one op (fr-ops R13)
        plan = clone / f"{ARTIFACT_ROOT}/plans/p"
        plan.mkdir(parents=True)
        (plan / "_prose.md").write_text("# p\n")
        if ops:
            (plan / "ops.yaml").write_text(
                "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: post-merge\n"
            )
        steps["plan"] = StepRecord(state="done", emitted={"plan": f"{ARTIFACT_ROOT}/plans/p"})
    state = RunState(run="r1", workflow="fr-goal@1", branch="feat/batch-b1",
                     started="2026-10-01T00:00:00Z", cursor="deliver",
                     steps=steps)  # fmt: skip
    path = run_path(clone, "r1")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(dump_run_state(state))
    _git(clone, "add", ".")
    _git(clone, "commit", "--quiet", "-m", "merged")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")
    # The working tree moves on: the read is the default branch's, never the checkout's.
    for fragment in (clone / "docs/acceptance/features").glob("*.yaml"):
        fragment.write_text("not: a matrix\n")
    return Checkout(clone)


@pytest.mark.parametrize("walked", [False, True])
def test_the_gated_rows_are_read_on_the_default_branch_through_gitseam(
    tmp_path: Path, walked: bool
) -> None:
    from fr.triage.ledger import gated_rows_at

    checkout = _ledger_repo(tmp_path, walked=walked)

    read = gated_rows_at(checkout, "origin/main", "feat/batch-b1")

    assert read.rows == (GatedRow("r-live", "tester", walked=walked, issues=(ISSUE,)),)
    assert (read.run_gate, read.run_gate_inherited) == ("none", True)
    assert _git(checkout.path, "worktree", "list").count("\n") == 0  # the scratch tree is gone


def test_a_walked_row_whose_latest_walk_failed_reads_not_walked(tmp_path: Path) -> None:
    """ops-gate-truth R10: the ledger reads `row_walked`, not the bare status."""
    from fr.triage.ledger import gated_rows_at

    checkout = _ledger_repo(tmp_path, walked=True, later_fail=True)

    read = gated_rows_at(checkout, "origin/main", "feat/batch-b1")

    assert read.rows == (GatedRow("r-live", "tester", walked=False, issues=(ISSUE,)),)


def test_gh1399_an_archived_run_keeps_its_gated_rows(tmp_path: Path) -> None:
    """gh#1399: the close-out archives a run before its post-merge gate passes, so the
    ledger must find the cursor (and spec) under `implemented/` too, or an unwalked row
    reads as no row at all."""
    from fr.acceptance.model import archive_twin
    from fr.triage.ledger import gated_rows_at

    checkout = _ledger_repo(tmp_path, walked=False)
    clone = checkout.path
    spec = f"{ARTIFACT_ROOT}/specs/s.md"
    for old, new in (
        (f"{ARTIFACT_ROOT}/runs/r1.yaml", f"{ARTIFACT_ROOT}/implemented/runs/r1.yaml"),
        (spec, archive_twin(spec)),
    ):
        (clone / new).parent.mkdir(parents=True, exist_ok=True)
        _git(clone, "mv", old, new)
    _git(clone, "commit", "--quiet", "-m", "archive")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")

    read = gated_rows_at(checkout, "origin/main", "feat/batch-b1")

    assert read.rows == (GatedRow("r-live", "tester", walked=False, issues=(ISSUE,)),)


def test_a_branch_no_run_names_has_no_gated_row(tmp_path: Path) -> None:
    from fr.triage.ledger import gated_rows_at

    assert gated_rows_at(_ledger_repo(tmp_path, walked=False), "origin/main", "fix/x").rows == ()


def test_p4_r2_the_board_shows_a_gated_batchs_unfinished_post_merge() -> None:
    """post_merge runs at merge, gated or not (p4-r2): a gated batch whose post_merge has
    not succeeded is a need like any other."""
    from fr.triage.views import needs_you

    world = World()
    world.config = {"post_merge": ["./scripts/install.sh"]}
    world.issues[7] = "open"
    world.pr(101, "feat/batch-b1", [7], state="MERGED", labels=["gate:tester"],
             merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    gated = [n for n in needs_you(_ledger_facts(world), _judgements()) if n.kind == "post-merge"]
    world.prs[101]["labels"] = ["gate:tester-passed"]
    passed = [n for n in needs_you(_ledger_facts(world), _judgements()) if n.kind == "post-merge"]

    assert [n.ref for n in gated] == ["b1"] and [n.ref for n in passed] == ["b1"]


def test_a_gate_in_another_repo_never_labels_a_workflow_refused_issue() -> None:
    world = World()
    world.config = {"queue": {"release": "workflow"}}
    world.issues[7] = "open"
    facts = world.facts()
    other = "example-org/allowed"
    allowed = facts.issues[0].model_copy(update={"repo": other})
    facts = facts.model_copy(update={"issues": [*facts.issues, allowed], "repos": [REPO, other]})
    row = GatedRow("row-a", "tester", walked=False, issues=(ISSUE, f"{other}#7"))
    plan = drive_pass(
        _landed(
            ledgers=_ledger("gate:tester", rows=(row,)),
            repos={"b1": other},
            awaiting_unlabelled=awaiting_unlabelled(facts),
        )
    )
    assert [a.key for a in plan.actions if a.kind == "awaiting-live"] == [f"{other}#7"]


def test_p4_r8_every_pass_re_adds_a_missing_awaiting_live_label() -> None:
    """R13 (amended): not only the first pass. An issue whose label was removed is
    labelled again; one that carries it is left alone."""
    rows = (GatedRow("row-a", "tester", walked=False, issues=(ISSUE,)),)
    ledger = _ledger("gate:tester", rows=rows)
    first = drive_pass(_landed(ledgers=ledger, awaiting_unlabelled=frozenset({ISSUE})))
    labelled = drive_pass(_landed(ledgers=ledger, awaiting_unlabelled=frozenset()))
    removed = drive_pass(_landed(ledgers=ledger, awaiting_unlabelled=frozenset({ISSUE})))

    def keys(plan: Any) -> list[str]:
        return [a.key for a in plan.actions if a.kind == "awaiting-live"]

    assert (keys(first), keys(labelled), keys(removed)) == ([ISSUE], [], [ISSUE])


# ------------------------------------------------------------- review p4-r1..r7


def test_p4_r1_a_ledger_that_could_not_be_read_holds_the_closeout() -> None:
    plan = drive_pass(_landed(ledger_unknown=frozenset({"b1"})))

    assert "closeout-fr" not in [k for k, _ in _kinds(plan.actions)]
    (unread,) = [a for a in plan.actions if a.kind == "ledger-unread"]
    assert unread.batch == "b1" and "labels" in unread.detail
    assert not plan.summary.done  # read again next pass


def test_p4_r1_the_facts_mark_an_unread_merged_pr_label_set_unknown() -> None:
    world = World()
    world.issues[7] = "open"
    world.pr(101, "feat/batch-b1", [7], state="MERGED",
             merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    facts = world.facts().model_copy(update={"schema_": 12})  # labels None: a failed read

    snap = drive_snapshot(facts, _judgements())

    assert snap.ledger_unknown == {"b1"} and "b1" not in snap.ledgers


def test_p4_r2_a_gated_batch_gets_its_post_merge_at_merge_but_no_closeout() -> None:
    plan = drive_pass(_landed(ledgers=_ledger("gate:tester"), post_merge_repos=frozenset({REPO})))
    assert ("post-merge", "b1") in _kinds(plan.actions)
    assert "closeout-fr" not in [k for k, _ in _kinds(plan.actions)]


def test_p4_r2_post_merge_comes_before_the_closeout_and_only_once() -> None:
    plan = drive_pass(_landed(post_merge_repos=frozenset({REPO})))
    kinds = [k for k, b in _kinds(plan.actions) if b == "b1"]
    assert kinds.index("post-merge") < kinds.index("closeout-fr")
    assert not hasattr(plan.actions[0], "post_merge")  # the close-out never runs it itself

    done = _dispatched("b1", 7, events=[{"kind": "post_merge", "at": "2026-10-02T11:00:00Z"}])
    again = drive_pass(_snap([done], {"b1": "merged"}, post_merge_repos=frozenset({REPO}), **DUE))
    assert "post-merge" not in [k for k, _ in _kinds(again.actions)]


def test_p4_r2_the_driver_runs_a_gated_batchs_post_merge_and_holds_its_closeout(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.model import load_judgements

    gworld.config = {"post_merge": ["./scripts/install.sh"]}
    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", False, (ISSUE,)),))
    checkout = triage_batch_cmd.make_checkout(None)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert checkout.commands == [["./scripts/install.sh"]]
    (b1,) = load_judgements(tmp_path / "judgements.yaml").batches
    assert [e.kind for e in b1.events] == ["dispatch", "post_merge"]
    assert gworld.runner.dispatched == []  # type: ignore[attr-defined]


def test_p4_r3_a_run_gate_no_row_inherits_never_auto_passes() -> None:
    rows = (GatedRow("r-line", "tester", walked=True),)
    alone = {"b1": GateLedger(pr=101, labels=frozenset({"gate:tester"}), rows=rows,
                              run_gate="tester", run_gate_inherited=False,
                              blockers=NO_BLOCKERS)}  # fmt: skip
    inherited = {"b1": GateLedger(pr=101, labels=frozenset({"gate:tester"}), rows=rows,
                                  run_gate="tester", run_gate_inherited=True,
                                  blockers=NO_BLOCKERS)}  # fmt: skip

    assert [a for a in drive_pass(_landed(ledgers=alone)).actions if a.kind == "gate-pass"] == []
    assert [a.gate for a in drive_pass(_landed(ledgers=inherited)).actions
            if a.kind == "gate-pass"] == ["tester"]  # fmt: skip


def test_p4_r3_the_ledger_read_names_the_run_gate_and_whether_a_row_inherits_it(
    tmp_path: Path,
) -> None:
    from fr.triage.ledger import gated_rows_at

    section = "strategy: candidate\ngate: tester\n- r-live: live — needs the merged build\n"
    checkout = _ledger_repo(tmp_path, walked=True, section=section, other=False)

    read = gated_rows_at(checkout, "origin/main", "feat/batch-b1")

    assert [r.id for r in read.rows] == ["r-live"]
    assert (read.run_gate, read.run_gate_inherited) == ("tester", False)


def test_p4_r7_the_ledger_read_adds_no_worktree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.gitseam import Checkout
    from fr.triage.ledger import gated_rows_at

    checkout = _ledger_repo(tmp_path, walked=True)

    def _no_worktree(*_: Any, **__: Any) -> Any:
        raise AssertionError("the ledger read added a worktree")

    monkeypatch.setattr(Checkout, "add_worktree", _no_worktree)
    assert [r.id for r in gated_rows_at(checkout, "origin/main", "feat/batch-b1").rows] == [
        "r-live"
    ]


def test_p4_r7_a_pass_fetches_each_repo_once_however_many_batches_are_gated(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    gworld.issues.update({7: "open", 8: "open"})
    for n, bid in ((101, "b1"), (102, "b2")):
        merged = (NOW - timedelta(hours=1)).isoformat()
        gworld.pr(n, f"feat/batch-{bid}", [7 if bid == "b1" else 8], state="MERGED",
                  labels=["gate:tester"], merged_at=merged)  # fmt: skip
    _state(tmp_path, gworld, _batch("b1", 7, events=_dispatch_event("b1")),
           _batch("b2", 8, events=_dispatch_event("b2")))  # fmt: skip
    monkeypatch.setattr(wave_driver_snapshot, "gated_rows_at",
                        lambda c, ref, branch, **kw: LedgerRead((), "none", False))  # fmt: skip
    checkout = triage_batch_cmd.make_checkout(None)
    fetches: list[int] = []
    monkeypatch.setattr(checkout, "fetch", lambda: fetches.append(1))

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert fetches == [1]


# ------------------------------------- fr-ops R13 (p3-r2): ops own the devops pass


@pytest.mark.parametrize("ops", [True, False])
def test_p3_r2_the_ledger_reads_the_plan_and_says_whether_ops_promoted(
    tmp_path: Path, ops: bool
) -> None:
    from fr.triage.ledger import gated_rows_at

    checkout = _ledger_repo(tmp_path, walked=True, ops=ops)
    assert gated_rows_at(checkout, "origin/main", "feat/batch-b1").ops_promoted is ops


def test_p3_r2_a_devops_gate_ops_promoted_is_never_passed_by_walked_rows() -> None:
    rows = (GatedRow("row-d", "ops-post", walked=True),)
    ledger = {"b1": GateLedger(pr=101, labels=frozenset({"gate:ops-post"}), rows=rows,
                               run_gate="developer", ops_promoted=True)}  # fmt: skip
    plan = drive_pass(_landed(ledgers=ledger))
    assert [a for a in plan.actions if a.kind == "gate-pass"] == []


def test_p3_r2_a_devops_gate_with_no_ops_still_passes_by_walked_rows() -> None:
    rows = (GatedRow("row-d", "ops-post", walked=True),)
    ledger = {"b1": GateLedger(pr=101, labels=frozenset({"gate:ops-post"}), rows=rows,
                               run_gate="developer", blockers=NO_BLOCKERS)}  # fmt: skip
    (passing,) = [a for a in drive_pass(_landed(ledgers=ledger)).actions if a.kind == "gate-pass"]
    assert passing.gate == "ops-post"


def test_p2_r1_a_settings_refusal_in_the_exit_read_is_a_triage_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.settings import SettingsError
    from fr.triage.errors import TriageError
    from fr.triage.ledger import gated_rows_at
    from fr.verification import exit as exit_mod

    checkout = _ledger_repo(tmp_path, walked=False)

    def _refuse(*_a: object, **_k: object) -> None:
        raise SettingsError("cannot find the default branch")

    monkeypatch.setattr(exit_mod, "run_exit", _refuse)
    with pytest.raises(TriageError, match="cannot be read: cannot find the default branch"):
        gated_rows_at(checkout, "origin/main", "feat/batch-b1")


# --- R9 (amended): the driver reads the batch repo's policy through the forge (p3-r2, p3-r5)

SETTINGS = ".fr/settings.yaml"


def test_p3_r5_labels_off_on_the_repo_writes_neither_the_awaiting_label_nor_the_gate(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    clone_policy_from_forge(monkeypatch, gworld, REPO)
    gworld.files[SETTINGS] = "forge:\n  labels: 'off'\n"

    code, out = _drive(tmp_path, "--once", "--yes")

    # the batch's claim is refused too (a claim is a label and a comment): reported, exit 1
    assert code == 1, out
    assert "no claim is written — forge.labels: off" in out
    assert not [c for c in gworld.calls if c.startswith(("pr labels", "issue labels"))]
    assert not [c for c in gworld.calls if c.startswith("pr comment")]
    assert f"not labelled {ISSUE}: forge.labels: off" in out
    assert "gate:tester not passed: forge.labels: off" in out


def test_p3_r5_comments_off_passes_the_gate_with_no_comment_and_closes_no_tracker(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.gatebackfill.trackers import tracker_body

    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    gworld.trackers[40] = tracker_body("row:row-a", "t", "tester", 101)
    clone_policy_from_forge(monkeypatch, gworld, REPO)
    gworld.files[SETTINGS] = "forge:\n  comments: 'off'\n"

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 1, out  # the batch's claim is refused (its marker is a comment)
    assert "no claim is written — forge.comments: off" in out
    assert "pr labels 101 +['gate:tester-passed'] -['gate:tester']" in gworld.calls
    assert not [c for c in gworld.calls if c.startswith(("pr comment", "issue close"))]
    assert "trackers not closed: forge.comments: off" in out


def test_p3_r2_an_unreadable_policy_refuses_the_drivers_writes(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A defaulted driver reads its policy from its clone (spec 2026-11-30-queue-followups-2
    R1): the clone's policy read itself failing (`SettingsError`) is the unknown policy."""
    from fr.settings import SettingsError, remote

    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))

    def broken(path: Path, **_: object) -> object:
        raise SettingsError(".fr/settings.yaml: unreadable")

    monkeypatch.setattr(remote, "local_policy", broken)

    code, out = _drive(tmp_path, "--once", "--yes")

    # the batch's claim obeys the driver's own answer too (2026-12-batch-forge-writes R1):
    # nothing is written, the claim included
    writes = [c for c in gworld.calls if c.startswith(("pr labels", "issue labels", "pr comm"))]
    assert writes == []
    assert "no claim is written — its forge policy is unknown" in out
    assert f"not labelled {ISSUE}: its forge policy is unknown, so nothing was written" in out


# ---- 2026-12-batch-forge-writes R1: the batch's claim obeys the driver's own policy ----


def test_a_clone_that_forbids_comments_writes_no_claim_though_the_forge_allows(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.triage_claim_fixtures import clone_policy

    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    clone_policy(monkeypatch, "forge:\n  comments: 'off'\n")  # the forge's: no settings

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 1, out
    assert "no claim is written — forge.comments: off" in out
    assert not [c for c in gworld.calls if "fr:claimed" in c], gworld.calls


def test_a_clone_that_allows_comments_writes_the_claim_though_the_forge_forbids(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    from tests.unit.triage_claim_fixtures import clone_policy

    clone_policy(monkeypatch, "")
    gworld.files[SETTINGS] = "forge:\n  comments: 'off'\n"

    code, out = _drive(tmp_path, "--once", "--yes")

    assert "no claim is written" not in out, out
    assert [c for c in gworld.calls if "fr:claimed" in c], gworld.calls


# ---- 2026-12-batch-forge-writes R7: the driver's gate pass and the collected pr_authors ----


@pytest.mark.parametrize(("author", "closed"), [("fr-two", ["issue close 31"]), ("eve", [])])
def test_the_drivers_gate_pass_closes_a_tracker_by_a_collected_pr_authors_login(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch,
    author: str, closed: list[str],
) -> None:  # fmt: skip
    from fr.gatebackfill.trackers import tracker_body
    from fr.triage import config_trust

    def no_read(*a: object, **k: object) -> None:
        raise AssertionError("the driver reads no configuration of its own for the pass")

    from fr.triage.model import Facts

    monkeypatch.setattr(config_trust, "reviewed_config", no_read)
    collected = Facts.config_for
    listed = {"pr_authors": ["operator", "fr-two"]}  # a second host's account is listed
    monkeypatch.setattr(
        Facts, "config_for", lambda self, repo: collected(self, repo).model_copy(update=listed)
    )
    _gated(gworld, tmp_path, monkeypatch, (GatedRow("row-a", "tester", True, (ISSUE,)),))
    gworld.trackers = {31: tracker_body("row:row-a", "t", "tester", 101)}
    gworld.tracker_authors = {31: author}

    code, out = _drive(tmp_path, "--once", "--yes")

    assert [c.split(":")[0] for c in gworld.calls if c.startswith("issue close")] == closed, out
