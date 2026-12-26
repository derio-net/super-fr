"""The wave driver passes a walked gate on a merged PR outside every batch (spec
2026-11-28-tester-gate-auto-pass R4, R6, R7): the whole-scope drive reads its rows through
the run cursor that delivered it and writes what a batch's gate pass writes."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd, triage_drive_loose
from fr.hostclient import FORGE_ERRORS
from fr.triage.batch_drive_types import GatedRow
from fr.triage.errors import TriageError
from fr.triage.ledger import LedgerRead
from fr.triage.model import Facts, PullRequest

from tests.unit.test_triage_batch_drive import NOW
from tests.unit.test_triage_batch_drive_cmd import (
    REPO,
    _batch,
    _dispatch_event,
    _drive,
    _lines,
    _state,
    clone_policy_from_forge,
)
from tests.unit.test_triage_exit_gates_drive import (  # noqa: F401 - the gworld fixture
    ISSUE,
    GatedWorld,
    gworld_fixture,
)
from tests.unit.triage_board_fixtures import NO_BLOCKERS

LOOSE = 55
BRANCH = "feat/solo"


class LooseWorld(GatedWorld):
    """Every merged PR holding a gate label is also in `facts.gated_prs`, batch PRs included,
    as collect lists it (`collect._gated_prs`)."""

    def facts(self) -> Facts:
        facts = super().facts()
        gated = [
            PullRequest(
                repo=REPO,
                number=n,
                title=p["head_ref"],
                state="MERGED",
                is_draft=False,
                merged_at=p["merged_at"],
                head_ref=p["head_ref"],
                url=f"https://github.com/{REPO}/pull/{n}",
                labels=list(p["labels"]),
                cross_repo=False,
            )
            for n, p in self.prs.items()
            if p["state"] == "MERGED" and any(x.startswith("gate:") for x in p["labels"])
        ]
        return facts.model_copy(update={"gated_prs": gated})


@pytest.fixture(name="lworld")
def lworld_fixture(gworld: GatedWorld, monkeypatch: pytest.MonkeyPatch) -> GatedWorld:
    gworld.__class__ = LooseWorld  # the fixture already wired this very object in
    return gworld


def _loose(
    world: GatedWorld,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    rows: tuple[GatedRow, ...] | Exception,
    *,
    batch: bool = False,
    labels: tuple[str, ...] = ("gate:tester",),
    **read: Any,
) -> list[Any]:
    """A merged gated PR no batch delivered (and, with *batch*, an unrelated one in flight)."""
    world.issues[7] = "open"
    world.issues[9] = "open"
    world.pr(LOOSE, BRANCH, [], state="MERGED", labels=list(labels),
             merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    _state(tmp_path, world, *([_batch("b9", 9, events=_dispatch_event("b9"))] if batch else []))
    seen: list[Any] = []

    def _rows(
        checkout: Any, ref: str, branch: str, *, pr: int | None = None, **_: Any
    ) -> LedgerRead:
        seen.append((ref, branch, pr))
        if isinstance(rows, Exception):
            raise rows
        return LedgerRead(
            rows,
            **{"run_gate": "none", "run_gate_inherited": False, "blockers": NO_BLOCKERS, **read},
        )

    monkeypatch.setattr(triage_drive_loose, "gated_rows_at", _rows)
    monkeypatch.setattr(triage_drive_loose, "read_cursors", lambda checkout, ref: [])
    return seen


WALKED = (GatedRow("row-a", "tester", True, (ISSUE,)),)


def test_a_whole_scope_drive_passes_a_loose_prs_walked_gate(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _loose(lworld, tmp_path, monkeypatch, WALKED)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert seen == [("origin/main", BRANCH, LOOSE)]
    assert f"pr labels {LOOSE} +['gate:tester-passed'] -['gate:tester']" in lworld.calls
    (comment,) = [c for c in lworld.calls if c.startswith(f"pr comment {LOOSE}")]
    assert "row-a" in comment
    assert "issue labels 7 +['fr:awaiting-live']" in lworld.calls
    assert lworld.prs[LOOSE]["labels"] == ["gate:tester-passed"]


def test_a_drive_narrowed_with_batch_writes_nothing_for_a_loose_pr(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _loose(lworld, tmp_path, monkeypatch, WALKED, batch=True)

    _drive(tmp_path, "b9", "--once", "--yes")

    assert seen == []
    assert not [c for c in lworld.calls if c.startswith(("pr labels", "pr comment"))]


def test_rows_unreadable_for_a_loose_pr_are_reported_once_and_plan_nothing(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _loose(lworld, tmp_path, monkeypatch, TriageError("more than one run cursor"))

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert out.count(f"{REPO}#{LOOSE}") == 1 and "more than one run cursor" in out
    assert not [c for c in lworld.calls if c.startswith(("pr labels", "pr comment"))]


def test_the_same_unreadable_read_is_not_reported_again_on_a_later_pass(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _loose(lworld, tmp_path, monkeypatch, TriageError("more than one run cursor"), batch=True)
    sleeps: list[float] = []

    def _sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise RuntimeError("stop after the third pass")

    monkeypatch.setattr(triage_batch_cmd, "_sleep", _sleep)
    code, out = _drive(tmp_path, "--yes", "--interval", "5")

    assert len(sleeps) >= 2, out  # at least two passes ran
    assert out.count(f"{REPO}#{LOOSE}") == 1, out


def test_a_failed_label_write_for_a_loose_pr_is_reported_and_exits_one(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _loose(lworld, tmp_path, monkeypatch, WALKED)

    def _refuse(*a: Any, **k: Any) -> None:
        raise FORGE_ERRORS[0]("HTTP 502")

    monkeypatch.setattr(lworld, "edit_pr_labels", _refuse)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 1, out
    assert "gate pass failed, retried later" in out
    assert _lines(out, "gate-pass")


def test_no_run_rows_plan_nothing_and_write_nothing(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.ledger import NO_RUN

    _loose(lworld, tmp_path, monkeypatch, WALKED)
    monkeypatch.setattr(triage_drive_loose, "gated_rows_at", lambda *a, **k: NO_RUN)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert not [c for c in lworld.calls if c.startswith(("pr labels", "pr comment", "issue"))]


def test_a_failed_gate_pass_for_a_loose_pr_is_planned_again_on_the_next_pass(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _loose(lworld, tmp_path, monkeypatch, WALKED, batch=True)  # b9 keeps the loop going

    def _refuse(*a: Any, **k: Any) -> None:
        raise FORGE_ERRORS[0]("HTTP 502")

    monkeypatch.setattr(lworld, "edit_pr_labels", _refuse)
    sleeps: list[float] = []

    def _sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise RuntimeError("stop after the second pass")

    monkeypatch.setattr(triage_batch_cmd, "_sleep", _sleep)
    _code, out = _drive(tmp_path, "--yes", "--interval", "5")

    assert len(sleeps) == 2, out  # two passes ran
    assert out.count("gate pass failed, retried later") == 2, out


def test_two_loose_prs_of_a_repo_placement_read_its_cursors_once_per_pass(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Review p1-r15: under `repo` every PR's cursor is read at the default branch's tip, so a
    pass reads them once for all the repo's loose PRs."""
    seen = _loose(lworld, tmp_path, monkeypatch, WALKED)
    lworld.pr(LOOSE + 1, "feat/solo-2", [], state="MERGED", labels=["gate:tester"],
              merged_at=(NOW - timedelta(hours=1)).isoformat())  # fmt: skip
    reads: list[str] = []
    monkeypatch.setattr(
        triage_drive_loose, "read_cursors", lambda checkout, ref: reads.append(ref) or []
    )

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert sorted(p for _, _, p in seen) == [LOOSE, LOOSE + 1]
    assert reads == ["origin/main"]


class _NoCloneWorld(LooseWorld):
    """A gated PR in a repo the driver has no clone of, beside the clone's own."""

    def facts(self) -> Facts:
        facts = super().facts()
        other = facts.gated_prs[0].model_copy(update={"repo": "acme/other", "number": 77})
        return facts.model_copy(update={"gated_prs": [*facts.gated_prs, other]})


def test_a_loose_pr_in_a_repo_with_no_clone_is_reported_and_the_pass_goes_on(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _loose(lworld, tmp_path, monkeypatch, WALKED)
    lworld.__class__ = _NoCloneWorld

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert out.count("no clone of acme/other") == 1, out
    assert f"pr labels {LOOSE} +['gate:tester-passed'] -['gate:tester']" in lworld.calls


# ----------------------------------------- loose_ledgers over a real default branch (R5)


def _real(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, **cursor: Any) -> Any:
    """`loose_ledgers` over a real `repo` clone, through the real landing read (review
    p1-r10): its merge commit is the default branch's tip."""
    from fr.triage.batch_drive_types import GateLedger, LooseLedger

    from tests.unit.landing_support import LandingDriver, SandboxForge, facts_of, merged_pr
    from tests.unit.test_triage_exit_gates_drive import _ledger_repo
    from tests.unit.test_triage_pr_gates import _cursor_pr

    monkeypatch.setattr(triage_batch_cmd, "_checkout_refusal", lambda path, repo: None)
    checkout = _ledger_repo(tmp_path, walked=True)
    _cursor_pr(checkout, **cursor)
    loose = LooseLedger(
        REPO, 9, "feat/batch-b1", GateLedger(pr=9, labels=frozenset({"gate:tester"}))
    )
    monkeypatch.setattr(triage_drive_loose.pr_gates, "loose_prs", lambda facts, batches: [loose])
    merge = checkout.rev_parse("origin/main")
    forge = SandboxForge(checkout.path, "origin/main", {9: {"head_oid": "h" * 40,
                                                           "merge_commit": merge}})  # fmt: skip
    driver = LandingDriver(checkout, forge, tmp_path)
    facts = facts_of(merged_pr(9, "feat/batch-b1", NOW.isoformat(), repo=REPO))
    got = triage_drive_loose.loose_ledgers(driver, facts, _Judgements(), ())  # type: ignore[arg-type]
    (only,) = got
    return only.ledger, driver.reported


class _Judgements:
    batches: list[Any] = []
    baselines: list[Any] = []


def test_loose_ledgers_reads_the_rows_of_the_cursor_naming_this_pr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ledger, reported = _real(tmp_path, monkeypatch, pr=f"https://github.com/{REPO}/pull/9")
    assert [r.id for r in ledger.rows] == ["r-live"] and reported == []


@pytest.mark.parametrize(
    ("cursor", "word"),
    [
        ({"pr": f"https://github.com/{REPO}/pull/19"}, "records PR #9"),
        ({"pr": "https://github.com/acme/fork/pull/9"}, "records PR #9"),
        ({"pr": None, "extra": "r2"}, "more than one run"),
    ],
    ids=["another-pr", "another-repos-pr", "two-runs"],
)
def test_loose_ledgers_hold_a_pr_whose_run_cannot_be_told_and_read_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, cursor: dict[str, Any], word: str
) -> None:
    ledger, reported = _real(tmp_path, monkeypatch, **cursor)
    assert ledger.rows is None and reported == []
    assert ledger.unknown is not None and word in ledger.unknown, ledger.unknown


def test_r2_a_loose_prs_run_gate_no_row_inherits_is_never_passed_by_walked_rows(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    _loose(lworld, tmp_path, monkeypatch, WALKED, run_gate="tester")

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert not [c for c in lworld.calls if c.startswith(f"pr labels {LOOSE}")]
    assert not _lines(out, "gate-pass")


def test_r2_a_loose_prs_ops_promoted_devops_gate_is_never_passed_by_walked_rows(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = (GatedRow("row-a", "devops", True, (ISSUE,)),)
    _loose(lworld, tmp_path, monkeypatch, rows, labels=("gate:devops",), ops_promoted=True)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    assert not [c for c in lworld.calls if c.startswith(f"pr labels {LOOSE}")]
    assert not _lines(out, "gate-pass")


def _batch_gated(world: GatedWorld, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                 *, closeout: bool) -> list[Any]:  # fmt: skip
    """b1's merged PR #101 holds a walked tester gate; collect lists it in gated_prs too."""
    from tests.unit.test_triage_exit_gates_drive import _gated

    _gated(world, tmp_path, monkeypatch, WALKED)
    if closeout:
        event = (
            "      - {kind: closeout, at: 2026-10-02T11:59:00Z, runner: fake, handle: h, "
            "archived: 0}\n"
        )
        _state(tmp_path, world, _batch("b1", 7, events=_dispatch_event("b1") + event))
    seen: list[Any] = []

    def _rows(checkout: Any, ref: str, branch: str, **kw: Any) -> LedgerRead:
        seen.append((branch, kw.get("pr")))
        return LedgerRead(WALKED, run_gate="none", run_gate_inherited=False, blockers=NO_BLOCKERS)

    monkeypatch.setattr(triage_drive_loose, "gated_rows_at", _rows)
    monkeypatch.setattr(triage_drive_loose, "read_cursors", lambda checkout, ref: [])
    return seen


def test_a_landed_gated_batchs_pr_in_gated_prs_is_passed_once_by_its_batch(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    loose_reads = _batch_gated(lworld, tmp_path, monkeypatch, closeout=False)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    swaps = [
        c for c in lworld.calls if c == "pr labels 101 +['gate:tester-passed'] -['gate:tester']"
    ]
    assert len(swaps) == 1, lworld.calls
    assert loose_reads == []  # the batch covers it: never read as loose
    assert [ln.split(":")[0] for ln in _lines(out, "gate-pass")] == ["gate-pass b1"]


def test_r8_a_closed_out_batchs_gated_pr_is_passed_once_through_the_loose_route(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    loose_reads = _batch_gated(lworld, tmp_path, monkeypatch, closeout=True)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    swaps = [
        c for c in lworld.calls if c == "pr labels 101 +['gate:tester-passed'] -['gate:tester']"
    ]
    assert len(swaps) == 1, lworld.calls
    assert loose_reads == [("feat/batch-b1", 101)]
    assert lworld.rows_read == []  # type: ignore[attr-defined]  # the batch route skipped it


def test_r4_a_loose_gate_pass_closes_the_prs_trackers(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.gatebackfill.trackers import tracker_body

    _loose(lworld, tmp_path, monkeypatch, WALKED)
    lworld.trackers = {
        31: tracker_body("row:row-a", "t", "tester", LOOSE),
        32: tracker_body("row:row-b", "t", "tester", 102),  # another PR: left open
    }

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code == 0, out
    closes = [c for c in lworld.calls if c.startswith("issue close")]
    assert [c.split(":")[0] for c in closes] == ["issue close 31"]
    assert "closed trackers #31" in "\n".join(_lines(out, "gate-pass"))


def test_r4_labels_off_writes_no_gate_pass_for_a_loose_pr(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_triage_exit_gates_drive import SETTINGS

    _loose(lworld, tmp_path, monkeypatch, WALKED)
    clone_policy_from_forge(monkeypatch, lworld, REPO)
    lworld.files[SETTINGS] = "forge:\n  labels: 'off'\n"

    _code, out = _drive(tmp_path, "--once", "--yes")

    assert not [c for c in lworld.calls if c.startswith(("pr labels", "issue labels"))]
    assert "gate:tester not passed: forge.labels: off" in out


def test_a_repo_failure_is_reported_once_per_repo_and_a_pr_failure_names_its_repo() -> None:
    from fr.triage.batch_drive_types import GateLedger, LooseLedger

    from tests.unit.landing_support import LandingDriver

    driver = LandingDriver(None, None, Path("."))  # type: ignore[arg-type]
    keys: list[str] = []
    driver._report_once = lambda key, message: keys.append(key) or True  # type: ignore[method-assign]
    reads: dict[str, Any] = {"a/one": TriageError("no fetch"), "b/two": TriageError("no fetch")}
    for repo in ("a/one", "a/one", "b/two"):
        loose = LooseLedger(repo, 5, "x", GateLedger(pr=5, labels=frozenset({"gate:tester"})))
        assert triage_drive_loose._read(driver, loose, reads, None, None) is None  # type: ignore[arg-type]
    assert sorted(set(keys)) == ["ledger\0a/one\0no fetch", "ledger\0b/two\0no fetch"]


def test_a_gate_label_fr_may_not_write_is_reported_once_and_fails_no_pass(
    tmp_path: Path, lworld: GatedWorld, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens l-errors-r2: `pass_spelling`'s refusal (no label that fits) is said once, with the
    way out, and is no failure of the pass."""
    from fr.triage import wave_driver_execute

    _loose(lworld, tmp_path, monkeypatch, WALKED)

    def refuse(*a: Any, **k: Any) -> None:
        raise ValueError("fr writes no such label. To pass it by hand, remove it")

    monkeypatch.setattr(wave_driver_execute, "pass_gate", refuse)
    code, out = _drive(tmp_path, "--once", "--yes")

    assert code != 1, out
    assert out.count("To pass it by hand") == 1, out
    assert "gate pass failed" not in out
