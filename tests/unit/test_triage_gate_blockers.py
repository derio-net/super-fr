"""The wave driver passes a post-merge gate through the one blocker check `fr gate pass` uses
(spec 2026-12-01-gate-blockers-shared R1-R5)."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.triage.errors import TriageError

from tests.unit.test_triage_exit_gates_drive import _git, _ledger_repo, landed_at


def test_the_modules_under_test_import() -> None:
    from fr.triage.ledger import read_cursors
    from fr.triage.pr_gates import gate_actions

    assert callable(gate_actions) and callable(read_cursors)


# -- R4: a malformed run cursor fails every ledger read at its ref -------------------------


def _corrupt(checkout: Any, text: str, name: str = "bad") -> None:
    clone = checkout.path
    (clone / f"{ARTIFACT_ROOT}/runs/{name}.yaml").write_text(text)
    _git(clone, "add", ARTIFACT_ROOT)
    _git(clone, "commit", "--quiet", "-m", "bad cursor")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")


@pytest.mark.parametrize("text", ["run: [unclosed\n  - : :\n", "- a\n- b\n"])
def test_r4_read_cursors_names_the_malformed_cursor(tmp_path: Path, text: str) -> None:
    from fr.triage.ledger import read_cursors

    checkout = _ledger_repo(tmp_path, walked=True)
    _corrupt(checkout, text)
    with pytest.raises(TriageError, match=rf"{ARTIFACT_ROOT}/runs/bad\.yaml"):
        read_cursors(checkout, "origin/main")


def test_r4_every_ledger_read_of_that_ref_fails(tmp_path: Path) -> None:
    from fr.triage.ledger import gated_rows_at

    checkout = _ledger_repo(tmp_path, walked=True)
    _corrupt(checkout, "- a\n")
    with pytest.raises(TriageError, match="bad.yaml"):
        gated_rows_at(checkout, "origin/main", "feat/batch-b1")


def test_r4_the_batch_read_reports_it_once_and_plans_nothing(tmp_path: Path) -> None:
    from fr.triage.wave_driver import WaveDriver

    checkout = _ledger_repo(tmp_path, walked=True)
    _corrupt(checkout, "- a\n")
    said: list[str] = []

    class Stub:
        _ledger_rows: dict[Any, Any] = {}

        def _fetched_reader(self, repo: str) -> Any:
            return checkout

        def _report_once(self, key: str, message: str) -> bool:
            if key in said:
                return False
            said.append(key)
            return True

        def _landing(self, *a: Any) -> Any:
            return landed_at(checkout.rev_parse("origin/main"))

    stub: Any = Stub()
    pr = SimpleNamespace(repo="example-org/alpha", number=1)
    for _ in range(2):
        assert WaveDriver._gated_rows(stub, None, None, pr, "feat/batch-b1", "b1") is None
    assert len(said) == 1 and "bad.yaml" in said[0]


def test_r4_the_loose_read_reports_the_error_once_per_pr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.commands import triage_batch_cmd, triage_drive_loose
    from fr.triage.batch_drive_types import GateLedger, LooseLedger

    checkout = _ledger_repo(tmp_path, walked=True)
    _corrupt(checkout, "- a\n")
    monkeypatch.setattr(triage_batch_cmd, "_checkout_refusal", lambda path, repo: None)
    said: list[str] = []

    class Stub:
        def path_of(self, repo: str) -> Path:
            return checkout.path

        def _fetched_reader(self, repo: str) -> Any:
            return checkout

        def _landing(self, *a: Any) -> Any:
            return landed_at(checkout.rev_parse("origin/main"))

        def _report_once(self, key: str, message: str) -> bool:
            said.append(message)
            return True

    loose = LooseLedger("example-org/alpha", 9, "feat/batch-b1", GateLedger(9, frozenset()))
    facts = SimpleNamespace(gated_prs=[SimpleNamespace(repo="example-org/alpha", number=9)])
    got = triage_drive_loose._read(Stub(), loose, {}, facts, None)  # type: ignore[arg-type]
    assert got is None
    assert len(said) == 1 and "example-org/alpha#9" in said[0] and "bad.yaml" in said[0]


def test_r4_a_clean_ref_still_reads(tmp_path: Path) -> None:
    from fr.triage.ledger import read_cursors

    assert len(read_cursors(_ledger_repo(tmp_path, walked=True), "origin/main")) == 1


# -- R1: the ledger read computes each instance's gate_blockers once ------------------------

SPEC = f"{ARTIFACT_ROOT}/specs/s.md"
TESTER = "strategy: candidate\ngate: tester\n- r-live: live — needs the merged build\n"


def _plan_repo(
    tmp_path: Path,
    *,
    section: str = TESTER,
    step: str = "[tester]",
    outcome: bool = False,
    ops: str | None = None,
    other: bool = False,
) -> Any:
    """`_ledger_repo` whose spec also carries a Test Plan step, optionally with its recorded
    outcome in the spec journal, and a plan whose ops file is *ops* verbatim."""
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path

    checkout = _ledger_repo(tmp_path, walked=True, section=section, ops=False, other=other)
    clone = checkout.path
    spec = clone / SPEC
    spec.write_text(spec.read_text() + f"\n## Test Plan\n\n- {step} (rows: r-live) click it\n")
    if ops is not None:
        (clone / f"{ARTIFACT_ROOT}/plans/p/ops.yaml").write_text(ops)
    if outcome:
        entry = JournalEntry(
            kind="discovery",
            scope="spec",
            id="test-plan-step-1",
            created="2026-10-02T00:00:00+00:00",
            title="ran",
            body="ran it",
        )
        append_journal_entry(journal_path(clone, "spec", "s"), "s", entry)
    _git(clone, "add", ARTIFACT_ROOT)
    _git(clone, "commit", "--quiet", "-m", "test plan")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")
    return checkout


def _read(checkout: Any, **kw: Any) -> Any:
    from fr.triage.ledger import gated_rows_at

    return gated_rows_at(checkout, "origin/main", "feat/batch-b1", **kw)


def test_r1_an_unrecorded_step_blocks_the_tester_gate(tmp_path: Path) -> None:
    read = _read(_plan_repo(tmp_path), blockers=True)
    assert list(read.blockers) == ["tester"]
    (line,) = read.blockers["tester"]
    assert "no recorded outcome" in line and "Test Plan step 1" in line
    assert read.blockers_unknown == {}


def test_r1_a_recorded_step_leaves_nothing_holding_it(tmp_path: Path) -> None:
    read = _read(_plan_repo(tmp_path, outcome=True), blockers=True)
    assert read.blockers == {"tester": ()}


def test_r1_a_scoped_instance_gets_its_own_key(tmp_path: Path) -> None:
    section = (
        "strategy: candidate\nenvironments: prod\ngate: tester@prod\n"
        "- r-live: live — needs the merged build\n"
    )
    read = _read(_plan_repo(tmp_path, section=section, step="[tester@prod]"), blockers=True)
    assert "tester@prod" in read.blockers and read.blockers["tester@prod"]


def test_r1_an_unreadable_ops_file_makes_the_devops_instance_unknown_only(
    tmp_path: Path,
) -> None:
    section = TESTER + "gate: r-other=ops-post\n"
    checkout = _plan_repo(tmp_path, section=section, other=True, ops="ops: [unclosed\n  - : :\n")
    read = _read(checkout, blockers=True)
    assert set(read.blockers_unknown) == {"ops-post"} and read.blockers_unknown["ops-post"]
    assert "tester" in read.blockers  # computed regardless


def test_r1_without_blockers_none_is_computed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.ops import holds

    def boom(*a: Any, **k: Any) -> Any:
        raise AssertionError("gate_blockers called")

    monkeypatch.setattr(holds, "gate_blockers", boom)
    read = _read(_plan_repo(tmp_path))
    assert read.blockers == {} and read.blockers_unknown == {}


def test_r1_the_exit_is_read_once_per_ledger_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.verification import exit as exit_mod

    real = exit_mod.run_exit
    calls: list[int] = []

    def counting(*a: Any, **k: Any) -> Any:
        calls.append(1)
        return real(*a, **k)

    monkeypatch.setattr(exit_mod, "run_exit", counting)
    _read(
        _plan_repo(tmp_path, section=TESTER + "gate: r-other=ops-post\n", other=True), blockers=True
    )
    assert len(calls) == 1


def test_r1_gate_blockers_uses_a_given_exit_and_does_not_read_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r5: given *exit_*, `gate_blockers` never calls `run_exit` itself."""
    from fr.ops.holds import gate_blockers
    from fr.run.model import parse_run_state
    from fr.verification import exit as exit_mod

    checkout = _plan_repo(tmp_path)
    root = tmp_path / "tree"
    checkout.snapshot_paths(
        "origin/main",
        ("docs", ".fr", f"{ARTIFACT_ROOT}/runs"),
        root,
    )
    state = parse_run_state((root / f"{ARTIFACT_ROOT}/runs/r1.yaml").read_text())
    held = exit_mod.run_exit(root, state)

    def boom(*a: Any, **k: Any) -> Any:
        raise AssertionError("run_exit called")

    monkeypatch.setattr(exit_mod, "run_exit", boom)
    assert gate_blockers(root, state, "tester", exit_=held)


def test_r1_an_outcome_in_the_archived_spec_journal_clears_the_blocker(tmp_path: Path) -> None:
    """p1-r5: the archived spec journal is snapshotted and read."""
    checkout = _plan_repo(tmp_path, outcome=True)
    clone = checkout.path
    live = clone / f"{ARTIFACT_ROOT}/journals/specs/s.md"
    arch = clone / f"{ARTIFACT_ROOT}/implemented/journals/specs/s.md"
    arch.parent.mkdir(parents=True)
    _git(clone, "mv", str(live), str(arch))
    _git(clone, "commit", "--quiet", "-m", "archive journal")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")
    assert _read(checkout, blockers=True).blockers == {"tester": ()}


def test_r1_a_spec_journal_that_does_not_parse_holds_the_gate(tmp_path: Path) -> None:
    """p1-r5: an unreadable journal records no outcome."""
    checkout = _plan_repo(tmp_path, outcome=True)
    clone = checkout.path
    (clone / f"{ARTIFACT_ROOT}/journals/specs/s.md").write_text("not a journal\n\x00: [\n")
    _git(clone, "add", f"{ARTIFACT_ROOT}/journals")
    _git(clone, "commit", "--quiet", "-m", "break journal")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")
    read = _read(checkout, blockers=True)
    (line,) = read.blockers["tester"]
    assert "no recorded outcome" in line


def test_p1_r1_an_unreadable_cwd_marker_does_not_affect_the_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    checkout = _plan_repo(tmp_path)
    cwd = tmp_path / "elsewhere"
    cwd.mkdir()
    (cwd / ".fr-isolation").write_text("{ not: [valid\n")
    monkeypatch.chdir(cwd)
    assert _read(checkout, blockers=True).blockers["tester"]


def test_p1_r2_unknown_reasons_name_no_temp_root(tmp_path: Path) -> None:
    section = TESTER + "gate: r-other=ops-post\n"
    checkout = _plan_repo(tmp_path, section=section, other=True, ops="ops: [unclosed\n  - : :\n")
    one = _read(checkout, blockers=True).blockers_unknown
    two = _read(checkout, blockers=True).blockers_unknown
    assert one == two and one["ops-post"]
    assert "fr-ledger-" not in one["ops-post"] and "/tree" not in one["ops-post"]


def test_p1_r6_a_runbook_outside_dot_fr_is_snapshotted(tmp_path: Path) -> None:
    section = TESTER + "gate: r-other=ops-post\n"
    ops = (
        "schema_version: 1\nops:\n  - id: k\n    summary: s\n    phase: post-merge\n"
        "    needs: [rb]\n"
    )
    checkout = _plan_repo(tmp_path, section=section, other=True, ops=ops)
    clone = checkout.path
    (clone / ".fr").mkdir(exist_ok=True)
    (clone / ".fr/ops.yaml").write_text("runbook: docs/runbook.yaml\n")
    (clone / "docs/runbook.yaml").write_text("- id: rb\n  summary: do it\n  phase: post-merge\n")
    _git(clone, "add", ".fr/ops.yaml", "docs/runbook.yaml")
    _git(clone, "commit", "--quiet", "-m", "runbook")
    _git(clone, "push", "--quiet", "origin", "HEAD:main")
    _git(clone, "fetch", "--quiet", "origin")
    read = _read(checkout, blockers=True)
    assert "ops-post" in read.blockers and "ops-post" not in read.blockers_unknown


# -- the ledger copies carry the blockers on both routes (R1) -------------------------------


def test_the_loose_route_copies_the_blockers_onto_its_ledger(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fr.commands import triage_drive_loose
    from fr.triage.batch_drive_types import GateLedger, LooseLedger
    from fr.triage.ledger import LedgerRead

    read = LedgerRead(
        (), "none", False, blockers={"tester": ("x",)}, blockers_unknown={"ops-post": "y"}
    )
    monkeypatch.setattr(triage_drive_loose, "_read", lambda *a: read)
    monkeypatch.setattr(
        triage_drive_loose.pr_gates,
        "loose_prs",
        lambda facts, batches: [LooseLedger("o/r", 5, "feat/x", GateLedger(5, frozenset()))],
    )

    class Driver:
        named: Any = None

    (loose,) = triage_drive_loose.loose_ledgers(
        Driver(), None, type("J", (), {"batches": []})(), ()
    )  # type: ignore[arg-type]
    assert loose.ledger.blockers == {"tester": ("x",)}
    assert loose.ledger.blockers_unknown == {"ops-post": "y"}


def test_the_batch_route_reads_with_blockers_and_copies_them(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    from fr.artifacts.view import ArtifactView
    from fr.triage import wave_driver_snapshot
    from fr.triage.batch_drive_types import GateLedger
    from fr.triage.ledger import LedgerRead
    from fr.triage.wave_driver import WaveDriver

    read = LedgerRead(
        (), "none", False, blockers={"tester": ()}, blockers_unknown={"ops-post": "y"}
    )
    asked: list[Any] = []

    class Checkout:
        def default_branch(self) -> str:
            return "main"

        def rev_parse(self, ref: str) -> str:
            return "sha"

        def view(self) -> ArtifactView:
            return ArtifactView("repo", tmp_path, None, "")

    def fake(checkout: Any, tip: str, branch: str, **kw: Any) -> Any:
        asked.append(kw)
        return read

    monkeypatch.setattr(wave_driver_snapshot, "gated_rows_at", fake)

    landing = landed_at()

    class Stub:
        _ledger_rows: dict[Any, Any] = {}

        def _fetched_reader(self, repo: str) -> Any:
            return Checkout()

        def _landing(self, *a: Any) -> Any:
            return landing

    pr = SimpleNamespace(repo="o/r", number=1)
    got = WaveDriver._gated_rows(Stub(), None, None, pr, "feat/x", "b1")  # type: ignore[arg-type]
    assert asked == [{"blockers": True, "baseline": landing}] and got is read
    assert replace(GateLedger(1, frozenset()), blockers=got.blockers).blockers == {"tester": ()}


# -- R2, R3: the auto-pass reads the blockers; gate-held reports the rest -------------------

from fr.triage import pr_gates  # noqa: E402
from fr.triage.batch_drive_types import GatedRow, GateLedger  # noqa: E402

REPO = "example-org/alpha"
WALKED = (GatedRow("row-a", "tester", True, ()),)


def _plan(owner: str = "b1", **kw: Any) -> list[Any]:
    ledger = GateLedger(pr=50, labels=frozenset({"gate:tester"}), rows=WALKED, run="r1", **kw)
    return pr_gates.gate_actions(owner, REPO, ledger, frozenset(), set())


@pytest.mark.parametrize("owner", ["b1", ""])
def test_r2_known_empty_blockers_pass_the_gate(owner: str) -> None:
    (action,) = _plan(owner, blockers={"tester": ()})
    assert action.kind == "gate-pass"


@pytest.mark.parametrize("owner", ["b1", ""])
def test_r2_a_blocker_holds_the_pass_and_is_reported(owner: str) -> None:
    (action,) = _plan(
        owner, blockers={"tester": ("Test Plan step 1 (tester): no recorded outcome",)}
    )
    assert action.kind == "gate-held" and action.gate == "tester" and action.pr == 50
    assert action.repo == (REPO if not owner else "")
    for part in ("PR #50", "tester", "no recorded outcome", "fr tester gate --run r1"):
        assert part in action.detail


def test_r2_a_devops_instance_names_the_ops_walker() -> None:
    rows = (GatedRow("row-d", "ops-post", True, ()),)
    ledger = GateLedger(
        pr=50,
        labels=frozenset({"gate:ops-post"}),
        rows=rows,
        run="r1",
        blockers={"ops-post": ("op k [post-merge]: open",)},
    )
    (action,) = pr_gates.gate_actions("b1", REPO, ledger, frozenset(), set())
    assert action.kind == "gate-held" and "fr ops gate --run r1" in action.detail


def test_r2_unknown_blockers_hold_with_the_reason() -> None:
    (action,) = _plan(blockers_unknown={"tester": "the ops file is unreadable"})
    assert action.kind == "gate-held" and "the ops file is unreadable" in action.detail


def test_r2_blockers_never_read_hold_the_pass() -> None:
    (action,) = _plan()
    assert action.kind == "gate-held" and "run r1's exit holds no tester gate" in action.detail
    assert "record them with `fr tester gate --run r1`" in action.detail


def test_r2_issue_1050_walked_rows_and_an_unrecorded_step_pass_nothing(tmp_path: Path) -> None:
    """#1050: the rows read walked, step 1 was never recorded; `fr gate pass --run` refuses,
    so the driver plans no pass."""
    read = _read(_plan_repo(tmp_path, other=False), blockers=True)
    assert all(r.walked for r in read.rows)
    ledger = GateLedger(
        pr=50,
        labels=frozenset({"gate:tester"}),
        rows=read.rows,
        run=read.run,
        blockers=read.blockers,
        blockers_unknown=read.blockers_unknown,
    )
    kinds = [a.kind for a in pr_gates.gate_actions("b1", REPO, ledger, frozenset(), set())]
    assert kinds == ["gate-held"]


def test_r3_the_executor_says_a_held_gate_once_and_writes_nothing() -> None:
    from fr.triage.batch_drive_types import Action
    from fr.triage.wave_driver import WaveDriver

    class Stub:
        warned: set[str] = set()

        def client(self, *a: Any, **k: Any) -> Any:
            raise AssertionError("a gate-held report writes nothing")

    stub: Any = Stub()
    action = Action("gate-held", "", "PR #50: held", pr=50, gate="tester", repo=REPO)
    first = WaveDriver._act(stub, action, None, 0)  # type: ignore[arg-type]
    again = WaveDriver._act(stub, action, None, 0)  # type: ignore[arg-type]
    assert first == ("PR #50: held", False, 0) and again == ("", False, 0)
    other = Action("gate-held", "", "PR #50: held differently", pr=50, gate="tester", repo=REPO)
    assert WaveDriver._act(stub, other, None, 0)[0] == "PR #50: held differently"  # type: ignore[arg-type]


def test_r3_the_board_has_a_phrase_for_gate_held() -> None:
    from fr.triage import kanban

    assert "gate-held" in kanban._ACTION_PHRASES


# -- R5: the Tester hint no longer promises that walking rows passes ----------------------


def test_r5_the_tester_hint_names_steps_rows_and_the_walker() -> None:
    from fr.triage.lanes import gated_pr_lane

    from tests.unit.test_triage_board_lanes import _gated_pr_of

    tester = gated_pr_lane(_gated_pr_of(1, ["gate:tester"]))
    assert tester is not None
    assert "record its Test Plan steps and rows" in tester.reason
    assert "fr tester gate --run <run>" in tester.reason
    assert "`fr gate pass --pr 1 --gate tester" in tester.reason
    assert "walk its gated rows" not in tester.reason
    devops = gated_pr_lane(_gated_pr_of(1, ["gate:ops-post"]))
    assert devops is not None and "Test Plan" not in devops.reason
