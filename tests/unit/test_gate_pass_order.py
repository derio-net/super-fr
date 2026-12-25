"""One pass path with the order check (spec 2026-11-29-tester-gate-walker R6, R6a).

`fr.verification.labels.pass_gate` refuses, before any write, to pass a gate instance while
an instance earlier in R3's order still holds the PR. `fr gate pass` reads the environment
order from the run's spec at the default ref; the wave driver passes the batch run's. A PR
whose labels name only unscoped instances passes as it did before environments existed.
"""

from __future__ import annotations

import subprocess
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.commands import gate_cmd
from fr.verification.labels import GateOrderRefused, order_refusal, pass_gate
from typer.testing import CliRunner

from tests.unit.fakes import FakeGhClient
from tests.unit.test_triage_exit_gates_drive import (  # noqa: F401 - registers `gworld`
    ISSUE,
    NOW,
    GatedWorld,
    gworld_fixture,
)
from tests.unit.triage_board_fixtures import NO_BLOCKERS

REPO = "derio-net/super-fr"
SPEC = f"{ARTIFACT_ROOT}/specs/2026-11-29-o-design.md"
SCOPED = ["gate:ops-post@staging", "gate:tester@staging"]


def _fake(labels: list[str]) -> FakeGhClient:
    fake = FakeGhClient()
    fake.prs[(REPO, 5)] = {
        "state": "MERGED", "draft": False, "head_ref": "feat/x", "base_ref": "main",
        "mergeable": "UNKNOWN", "title": "t", "body": "b", "labels": list(labels),
    }  # fmt: skip
    return fake


def _git(cwd: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)


def _checkout(tmp_path: Path, *, run: bool = True, section: str | None = None) -> Path:
    """A checkout whose `main` holds run r1 on feat/x and its spec, which declares staging."""
    from fr.run.model import RunState, StepRecord, dump_run_state, run_path

    from tests.unit.requirements_support import write_matrix

    root = tmp_path / "checkout"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    for k, v in (("user.name", "t"), ("user.email", "t@example.com"), ("commit.gpgsign", "false")):
        _git(root, "config", k, v)
    (root / SPEC).parent.mkdir(parents=True)
    section = section or "strategy: none\nenvironments: staging\n"
    (root / SPEC).write_text(f"# O\n\n## Verification\n\n{section}")
    write_matrix(root, [])
    if run:
        brainstorm = StepRecord(state="done", emitted={"spec": SPEC})
        state = RunState(run="r1", workflow="fr-goal@1", branch="feat/x",
                         started="2026-11-29T00:00:00Z", cursor="deliver",
                         steps={"brainstorm": brainstorm})  # fmt: skip
        path = run_path(root, "r1")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(dump_run_state(state))
    _git(root, "add", ".")
    _git(root, "commit", "-qm", "merged")
    return root


@pytest.fixture
def forge(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Any:
    def install(labels: list[str], *, run: bool = True, section: str | None = None) -> Any:
        root = _checkout(tmp_path, run=run, section=section)
        monkeypatch.chdir(root)
        fake = _fake(labels)
        monkeypatch.setattr(gate_cmd, "client_for_target", lambda *a: fake)
        monkeypatch.setattr("fr._hosts.origin_slug", lambda root: None)
        return fake

    return install


def _pass(*args: str) -> Any:
    return CliRunner().invoke(
        app, ["gate", "pass", "--repo", REPO, "--pr", "5", "--notes", "walked", *args]
    )


def _writes(fake: FakeGhClient) -> list[str]:
    return [c[0] for c in fake.calls if c[0] in ("edit_pr_labels", "comment_pr", "ensure_labels")]


def test_pass_refuses_while_an_earlier_instance_is_held(forge: Any) -> None:
    fake = forge(SCOPED)

    result = _pass("--gate", "tester@staging", "--yes")

    assert result.exit_code == 2, result.output
    assert "gate:ops-post@staging still holds" in result.output
    assert "`fr ops gate --run r1`" in result.output
    assert _writes(fake) == []


def test_the_first_held_instance_passes(forge: Any) -> None:
    fake = forge(SCOPED)

    result = _pass("--gate", "ops-post@staging", "--yes")

    assert result.exit_code == 0, result.output
    (edit,) = [c[1] for c in fake.calls if c[0] == "edit_pr_labels"]
    assert edit["add"] == frozenset({"gate:ops-post@staging-passed"})
    assert edit["remove"] == frozenset({"gate:ops-post@staging"})
    assert "gate:tester@staging still holds PR #5" in result.output


def test_an_env_label_without_a_readable_spec_is_refused(forge: Any) -> None:
    fake = forge(["gate:tester@staging"], run=False)

    result = _pass("--gate", "tester@staging", "--yes")

    assert result.exit_code == 2, result.output
    assert "gate:tester@staging" in result.output and "no run resolves" in result.output
    assert _writes(fake) == []


def test_an_env_label_the_spec_does_not_declare_is_refused(forge: Any) -> None:
    fake = forge(["gate:tester@prod"])

    result = _pass("--gate", "tester@prod", "--yes")

    assert result.exit_code == 2, result.output
    assert "'prod'" in result.output and "does not declare" in result.output
    assert _writes(fake) == []


def test_unscoped_labels_pass_as_today(forge: Any) -> None:
    fake = forge(["gate:ops-post", "gate:tester"], run=False)

    result = _pass("--gate", "tester", "--yes")

    assert result.exit_code == 0, result.output
    assert [c[1]["add"] for c in fake.calls if c[0] == "edit_pr_labels"] == [
        frozenset({"gate:tester-passed"})
    ]


def test_pass_gate_checks_the_order_before_any_write() -> None:
    fake = _fake(SCOPED)
    with pytest.raises(GateOrderRefused, match="gate:ops-post@staging"):
        pass_gate(fake, REPO, 5, "tester@staging", why="w", envs=("staging",))
    with pytest.raises(GateOrderRefused, match="no run's spec"):
        pass_gate(fake, REPO, 5, "ops-post@staging", why="w")  # labels read, no order known
    assert _writes(fake) == []
    pass_gate(fake, REPO, 5, "ops-post@staging", why="w", envs=("staging",))
    assert _writes(fake) == ["comment_pr", "ensure_labels", "edit_pr_labels"]


def test_order_refusal_reads_r3_order() -> None:
    envs = ("staging", "prod")
    held = ["gate:tester@staging", "gate:ops-post@prod"]
    assert order_refusal(held, envs, "tester@staging") is None
    refused = order_refusal(held, envs, "ops-post@prod", run="r9")
    assert refused is not None and "gate:tester@staging" in refused
    assert "`fr tester gate --run r9`" in refused
    assert order_refusal(["gate:ops-post", "gate:tester"], None, "tester") is None


def test_the_driver_gate_pass_obeys_the_order(
    tmp_path: Path, gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import wave_driver_snapshot
    from fr.triage.batch_drive_types import GatedRow
    from fr.triage.ledger import LedgerRead

    from tests.unit.test_triage_batch_drive_cmd import _batch, _dispatch_event, _drive, _state

    gworld.issues[7] = "open"
    gworld.pr(101, "feat/batch-b1", [7], state="MERGED", labels=list(SCOPED),
              merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    _state(tmp_path, gworld, _batch("b1", 7, events=_dispatch_event("b1")))
    rows = (GatedRow("rs", "tester@staging", True, (ISSUE,)),)

    def _rows(checkout: Any, ref: str, branch: str, **_: Any) -> LedgerRead:
        return LedgerRead(
            rows,
            run_gate="none",
            run_gate_inherited=False,
            envs=("staging",),
            blockers=NO_BLOCKERS,
        )

    monkeypatch.setattr(wave_driver_snapshot, "gated_rows_at", _rows)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert "gate:tester@staging not passed: gate:ops-post@staging still holds" in out
    assert not [c for c in gworld.calls if c.startswith(("pr labels", "pr comment"))]
    assert gworld.prs[101]["labels"] == SCOPED


def test_pass_gate_refuses_when_the_labels_are_unread() -> None:
    """Review p2-r1: `labels: None` is unread, never "no labels": the order is unknown."""
    fake = _fake(SCOPED)
    real_view = fake.pr_view
    fake.pr_view = lambda repo, pr: {**real_view(repo, pr), "labels": None}  # type: ignore[method-assign]
    with pytest.raises(GateOrderRefused, match="could not be read"):
        pass_gate(fake, REPO, 5, "tester@staging", why="w", envs=("staging",))
    assert _writes(fake) == []


def test_gate_actions_plan_in_r3_order_with_the_run_and_only_promoted_devops_skipped() -> None:
    """Review p2-r3 and p2-r5: R3's order, the run carried, and only the promoted devops
    instance left to the ops' evidence."""
    from fr.triage.batch_drive_types import GatedRow, GateLedger
    from fr.triage.pr_gates import gate_actions

    labels = frozenset({"gate:ops-post@staging", "gate:ops-post@prod", "gate:tester"})
    rows = (
        GatedRow("a", "ops-post@staging", True),
        GatedRow("b", "ops-post@prod", True),
        GatedRow("c", "tester", True),
    )
    ledger = GateLedger(
        pr=5, labels=labels, rows=rows, ops_promoted=True,
        promoted=frozenset({"ops-post@prod"}), run="r9", envs=("staging", "prod"),
        blockers=NO_BLOCKERS,
    )  # fmt: skip
    acts = [a for a in gate_actions("b1", REPO, ledger, (), set()) if a.kind == "gate-pass"]
    assert [a.gate for a in acts] == ["tester", "ops-post@staging"]
    assert {a.run for a in acts} == {"r9"}


def test_the_lane_leads_with_the_instance_the_order_lets_pass() -> None:
    """Review p2-r4: an environment's devops instance comes before its tester instance."""
    from fr.triage.lanes import gated_pr_lane

    from tests.unit.test_triage_board_lanes import _gated_pr_of

    lane = gated_pr_lane(_gated_pr_of(1, ["gate:tester@staging", "gate:ops-post@staging"]))
    assert lane is not None and lane.lane == "needs-devops"
    unscoped = gated_pr_lane(_gated_pr_of(2, ["gate:tester", "gate:ops-post"]))
    assert unscoped is not None and unscoped.lane == "needs-tester"  # as before


# --- a fix with no plan (#2246) ------------------------------------------------------

STAGED = {
    "schema_version": 1,
    "environments": ["staging"],
    "ops": [{"id": "deploy", "phase": "post-merge", "env": "staging", "summary": "Deploy it",
             "check": "test -f ../deployed", "apply": "touch ../deployed"}],
    "tester": [{"id": "inspect", "phase": "post-merge", "env": "staging", "action": "Inspect it",
                "expect": "All ready"}],
}  # fmt: skip


def test_a_planless_tester_pass_behind_ops_post_names_the_commands_such_a_run_accepts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run.followup import Followup

    from tests.unit.test_ops_run_source import _commit
    from tests.unit.test_planless_post_merge import _forge
    from tests.unit.test_solo_debug import _delivering

    # the repo's own environment list is `fr settings`' concern, not this order's
    monkeypatch.setattr(Followup, "policy", lambda self, root: None)
    root, _ = _delivering(tmp_path, monkeypatch, STAGED)
    _commit(root)
    fake = _forge(root, SCOPED)
    published = _writes(fake)  # the obligations marker of the delivery
    monkeypatch.setattr(gate_cmd, "client_for_target", lambda *a: fake)
    monkeypatch.setattr("fr._hosts.origin_slug", lambda root: None)
    argv = ["gate", "pass", "--repo", "derio-net/super-fr", "--pr", "5", "--run", "r",
            "--notes", "w", "--gate", "tester@staging", "--walks", "owed",
            "--tracker", "derio-net/super-fr#9", "--yes"]  # fmt: skip

    result = CliRunner().invoke(app, argv)

    assert result.exit_code == 2, result.output
    flat = " ".join(result.output.split())
    assert "gate:ops-post@staging still holds" in flat
    assert "fr ops gate" not in flat
    apply_at = flat.index("`fr ops apply <op> --run r --yes` in an ops workspace")
    pass_at = flat.index(
        "`fr gate pass --pr 5 --gate ops-post@staging --run r --notes '<what passed it>' --yes`"
    )
    assert apply_at < pass_at
    assert _writes(fake) == published


def test_order_refusal_of_a_planless_run_names_the_ops_route_and_a_planned_one_the_walker() -> None:
    labels = ["gate:ops-post@staging", "gate:tester@staging"]
    planned = order_refusal(labels, ("staging",), "tester@staging", run="r1")
    assert planned is not None and "`fr ops gate --run r1`" in planned
    planless = order_refusal(labels, ("staging",), "tester@staging", run="r", planless=True, pr=5)
    assert planless is not None and "fr ops gate" not in planless
    assert "`fr ops apply <op> --run r --yes`" in planless
    assert "--gate ops-post@staging --run r" in planless
