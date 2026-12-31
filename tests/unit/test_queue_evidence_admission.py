"""The driver holds what relied on a lapsed queue (spec 2026-12-batch-queue-delivery-evidence
R7, R8; plan P1.T5).

A batch whose `deliver` evidence relies on the merge queue (`CursorPosition.queue_evidence`) is
admitted only in a pass whose driver proved R1's facts for its repo (`QueueSnapshot.enforcement`).
The hold is an admission condition with its own verdict, never a `Delivered` state: an
unapproved batch and a red one read as they do without it.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest
from fr.queue_enforcement import Enforcement
from fr.triage.approval import DriverVerdicts, Unlabelled
from fr.triage.cursor import cursor_position, fold_positions
from fr.triage.label_trust import Unread
from fr.triage.model import CursorPosition, Facts
from fr.triage.readiness import batch_readiness
from fr.triage.wave_queue import QueueConfig, SlotCheck, plan_queue, states

from tests.unit.test_triage_readiness import HEAD, _batch, _live, _qs
from tests.unit.test_wave_queue_planner import (
    MAIN,
    _built,
    _land,
    _open,
    _record,
)
from tests.unit.test_wave_queue_planner import _batch as _qbatch
from tests.unit.test_wave_queue_planner import _qs as _planner_qs

QUEUE = "ci:" + "a" * 40 + "+" + "b" * 40 + ";landing=queue;proof=" + "c" * 40 + ".d;tree=t"
CURRENT = "ci:" + "a" * 40 + "+" + "b" * 40 + ";proof=" + "c" * 40 + ".d;tree=t"
RELYING = CursorPosition(run="r1", step="deliver", kind="deliver-done", pre_ops=False,
                         queue_evidence=True)  # fmt: skip
PROVEN = Enforcement("proven", "")
LAPSED = Enforcement("lapsed", "ruleset 7 lets 1 actor(s) bypass it")
UNREAD = Enforcement("unread", "a forge read failed: HTTP 502")


def _doc(tests: Any) -> dict[str, Any]:
    unit = {"state": "done", "evidence": {"tests": tests}}
    deliver = {"state": "done", "units": {"step/deliver": unit}}
    return {"run": "r1", "branch": "feat/batch-b1", "cursor": "deliver",
            "steps": {"deliver": deliver}}  # fmt: skip


# ── the cursor carries it (P1.T5.S1) ───────────────────────────────────────


@pytest.mark.parametrize(
    ("tests", "relies"),
    [
        (QUEUE, True),
        (CURRENT, False),
        (f"reused:phase/1:{QUEUE}", True),
        (f"reused:phase/1:{CURRENT}", False),
        ("log@0123456789ab;base=b;landing=queue;tree=t", True),
        ("log@0123456789ab;base=b;tree=t", False),
        # p1b-r4: a form this fr cannot read, as a newer one may write, may rely on the queue
        (QUEUE.replace(";tree=t", ";runs=3;tree=t"), True),
        (f"reused:phase/1:{QUEUE};runs=3", True),
        (CURRENT.replace(";tree=t", ";runs=3;tree=t"), True),
        ({"ci": "a"}, True),
        # what an older fr recorded reads
        ("ci:" + "a" * 40 + "+unknown;tree=t", False),
        ("full.log@0123456789ab", False),
        ("ci", False),
        (None, False),
    ],  # fmt: skip
)
def test_the_cursor_reads_queue_evidence_from_delivers_tests_evidence(
    tests: Any, relies: bool
) -> None:
    position = cursor_position(_doc(tests), "feat/batch-b1")
    assert position is not None and position.kind == "deliver-done"
    assert position.queue_evidence is relies


def test_a_cursor_short_of_deliver_relies_on_nothing() -> None:
    doc = _doc(QUEUE)
    doc["steps"]["deliver"]["state"] = "running"
    position = cursor_position(doc, "feat/batch-b1")
    assert position is not None and position.queue_evidence is False


def test_several_cursors_fold_to_true_when_any_relies() -> None:
    plain = replace_position(RELYING, queue_evidence=False)
    assert fold_positions([plain, RELYING]).queue_evidence is True  # type: ignore[union-attr]
    assert fold_positions([plain, plain]).queue_evidence is False  # type: ignore[union-attr]


def replace_position(p: CursorPosition, **kw: Any) -> CursorPosition:
    return p.model_copy(update=kw)


def _facts(schema: int, cursor: dict[str, Any]) -> Facts:
    pr = {"repo": "derio-net/super-fr", "number": 101, "state": "OPEN", "head_ref": "feat/batch-b1",
          "head_oid": HEAD, "cursor": cursor, "cursor_read": "read", "title": "b1",
          "is_draft": False, "url": "https://github.com/derio-net/super-fr/pull/101"}  # fmt: skip
    return Facts.model_validate({
        "schema": schema, "scope": "s", "kind": "repo", "collected_at": "2026-12-01T00:00:00Z",
        "repos": ["derio-net/super-fr"], "issues": [], "batch_prs": [pr]})  # fmt: skip


@pytest.mark.parametrize("schema", [27, 28])  # 28 was released without `queue_evidence`
def test_an_older_facts_file_reads_queue_evidence_true(schema: int) -> None:
    cursor = {"run": "r1", "step": "deliver", "kind": "deliver-done", "pre_ops": False}
    old = _facts(schema, cursor).batch_prs[0].cursor
    assert old is not None and old.queue_evidence is True
    new = _facts(29, {**cursor, "queue_evidence": False}).batch_prs[0].cursor
    assert new is not None and new.queue_evidence is False


# ── admission (P1.T5.S2) ───────────────────────────────────────────────────


def _relying(**kw: Any) -> Any:
    return _qs(_batch(), cursor=(HEAD, RELYING, "read"), **kw)


def test_a_batch_relying_on_the_queue_is_admitted_once_proven() -> None:
    r = batch_readiness(_batch(), _relying(enforcement=PROVEN))
    assert (r.kind, r.admits) == ("merges-next", True)


@pytest.mark.parametrize(("answer", "said"), [(LAPSED, "bypass"), (UNREAD, "HTTP 502")])
def test_an_approved_relying_batch_is_held_with_the_reason(answer: Enforcement, said: str) -> None:
    r = batch_readiness(_batch(), _relying(enforcement=answer))
    assert r.kind == "queue-unproven" and not r.admits
    assert r.verdict.startswith("Approved, held: its evidence relies on the merge queue, and ")
    assert said in r.verdict
    assert r.delivered.ok  # the hold is no `Delivered` state


def test_a_lapsed_hold_names_the_next_move() -> None:
    r = batch_readiness(_batch(), _relying(enforcement=LAPSED))
    said = r.facts.next_action
    assert "restore" in said and "current base" in said
    # p1b-r7: the run is delivered, so the route opens `deliver` again and names fresh proof
    assert "--supersede" in said and "--reopen-debug" in said
    # l-docs-accuracy-r1, r5: the log leads, the run must report the new base, and the debug
    # command reopens the review
    assert said.index("full-suite log") < said.index("tests: ci")
    assert "newer pull-request run that also reports the new base" in said
    assert "reopens the declaration and the review too" in said
    assert r.facts.whose_move == "the operator"


def test_an_unread_hold_is_the_drivers_move() -> None:
    r = batch_readiness(_batch(), _relying(enforcement=UNREAD))
    assert r.facts.whose_move == "the driver" and "reads it again" in r.facts.next_action


def test_a_snapshot_nobody_filled_reads_unread() -> None:
    r = batch_readiness(_batch(), _relying())
    assert r.kind == "queue-unproven" and not r.admits and "not read" in r.verdict


@pytest.mark.parametrize(("answer", "tone"), [(LAPSED, "tone-move"), (UNREAD, "tone-wait")])
def test_the_queue_line_and_the_card_say_whose_move_a_hold_is(
    answer: Enforcement, tone: str
) -> None:
    """p1b-r8: the queue line keeps what "it" is, and a lapse has the operator's colour."""
    from fr.triage.kanban_render import _tone

    qs = _relying(enforcement=answer)
    assert _tone(batch_readiness(_batch(), qs)) == tone
    line = states(qs)[_batch().id]
    assert line.startswith("waiting: its evidence relies on the merge queue, and ")
    assert answer.why in line


@pytest.mark.parametrize("answer", [LAPSED, UNREAD])
def test_an_unapproved_relying_batch_reads_as_today(answer: Enforcement) -> None:
    r = batch_readiness(_batch(), _relying(enforcement=answer, approved=None))
    assert r.kind == "ready-for-approval"


@pytest.mark.parametrize("answer", [LAPSED, UNREAD])
def test_a_red_relying_batch_reads_red(answer: Enforcement) -> None:
    pr = _live(checks="failing", failing=("lint",))
    r = batch_readiness(_batch(), _relying(enforcement=answer, pr=pr))
    assert r.kind == "ci-red"


def test_a_batch_on_current_base_evidence_needs_no_proof() -> None:
    plain = replace_position(RELYING, queue_evidence=False)
    r = batch_readiness(_batch(), _qs(_batch(), cursor=(HEAD, plain, "read"), enforcement=LAPSED))
    assert (r.kind, r.admits) == ("merges-next", True)


# ── the train (P1.T5.S2, S5) ───────────────────────────────────────────────

A, B = _qbatch("a", 1), _qbatch("b", 2)
OPEN = {"a": "pr-open", "b": "pr-open"}


def _train_qs(answer: Enforcement, relies: set[str], **kw: Any) -> Any:
    record = _record(_open(), {"kind": "train_open", "at": "2026-11-20T10:00:00Z",
                               "members": [{"batch": "a"}, {"batch": "b"}], "base": MAIN},
                     _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"))  # fmt: skip
    qs = _planner_qs([A, B], OPEN, records=(record,), config=QueueConfig(ci="push"),
                     slots={"s1": SlotCheck("green"), "s2": SlotCheck("green")}, **kw)  # fmt: skip
    cursors = {k: (h, replace_position(p, queue_evidence=k in relies), r)  # type: ignore[union-attr]
               for k, (h, p, r) in qs.cursors.items()}  # fmt: skip
    return replace(qs, cursors=cursors, enforcement=answer)


def test_an_unread_answer_leaves_an_open_train_with_a_relying_member_as_it_is() -> None:
    plan = plan_queue(_train_qs(UNREAD, {"b"}))
    assert plan.train_waits
    (warn,) = plan.actions  # green slots and all: it lands, rebuilds and ends nothing
    assert warn.kind == "queue-warn" and "enforces" in warn.detail and "HTTP 502" in warn.detail
    landed = plan_queue(_train_qs(PROVEN, {"b"}))
    assert "queue-land" in [a.kind for a in landed.actions]


def test_an_answer_unread_for_stall_hours_is_a_need_every_pass() -> None:
    """p1b-r6: the escalation of an unread approval, from when the driver saw it first."""
    qs = _train_qs(UNREAD, {"b"})
    (warn,) = plan_queue(replace(qs, enforcement_since=qs.now)).actions
    for hours in (4, 24 * 30):
        late = replace(qs, now=qs.now + timedelta(hours=hours), enforcement_since=qs.now,
                       warned=frozenset({warn.key}))  # fmt: skip
        (need,) = plan_queue(late).actions
        assert (need.kind, need.entries, need.batch) == ("queue-need", ("b",), "b")
        assert "HTTP 502" in need.detail and "approved-fr label off b" in need.detail
        recent = late.now - timedelta(hours=1)
        assert plan_queue(replace(late, enforcement_since=recent)).actions == ()


def test_the_unread_cause_is_said_once() -> None:
    qs = _train_qs(UNREAD, {"b"})
    first = plan_queue(qs)
    said = frozenset(a.key for a in first.actions if a.kind == "queue-warn")
    again = plan_queue(replace(qs, warned=said))
    assert not [a for a in again.actions if a.kind == "queue-warn" and "enforces" in a.detail]


def test_a_train_with_no_relying_member_goes_on_while_unread() -> None:
    assert not plan_queue(_train_qs(UNREAD, set())).train_waits


def test_a_proven_answer_lets_the_train_go_on() -> None:
    assert not plan_queue(_train_qs(PROVEN, {"a", "b"})).train_waits


def test_a_lapsed_answer_takes_the_relying_entry_out_of_its_train() -> None:
    plan = plan_queue(_train_qs(LAPSED, {"b"}))
    assert not plan.train_waits
    assert "b" not in plan.entries


# ── the two-PR regression (P1.T5.S3) ───────────────────────────────────────


def test_a_relying_batch_green_on_an_older_main_is_built_on_the_landed_one() -> None:
    # B landed at M1; A's CI tested M0 and its run delivered with no new worker run. A is an
    # entry, built on M1 behind the entry queued before it (C), so its candidate holds B's
    # change and C's.
    def approved(bid: str, n: int, pr: int, hour: int) -> Any:
        return _qbatch(bid, n, events=[{"kind": "approval", "at": f"2026-11-20T{hour:02}:00:00Z",
                                        "pr": pr, "head": f"head-{bid}"}])  # fmt: skip

    c, a = approved("c", 3, 100, 9), approved("a", 1, 101, 10)  # C became ready first
    m1 = "m1" * 20
    record = _record(_open(), _built(1, "s-b", "b"), _land(m1, "b"))
    qs = _planner_qs([c, a], {"a": "pr-open", "c": "pr-open"}, records=(record,), base=m1,
                     config=QueueConfig(ci="push"))  # fmt: skip
    cursors = {k: (h, replace_position(p, queue_evidence=True), r)  # type: ignore[union-attr]
               for k, (h, p, r) in qs.cursors.items()}  # fmt: skip
    plan = plan_queue(replace(qs, cursors=cursors, enforcement=PROVEN))
    assert plan.entries[:2] == ("c", "a")
    builds = [a for a in plan.actions if a.kind == "queue-build"]
    assert [(a.entries, a.base) for a in builds] == [(("c", "a"), m1)], plan.actions


def test_an_unread_approval_holds_the_train_by_the_same_rule() -> None:
    qs = _train_qs(PROVEN, set())
    held = Unlabelled("label read failed", kept=True, unread=Unread("label read failed"))
    assert plan_queue(replace(qs, approvals={**qs.approvals, "b": held})).train_waits


# ── the driver's read (P1.T5.S2, S4) ───────────────────────────────────────


def _config(block: Any = "push") -> Any:
    from fr.triage.model import QueueBlock, TriageConfig

    return TriageConfig(queue=QueueBlock(ci=block)) if block else TriageConfig()


def _read(tmp_path: Any, config: Any = None, **kw: Any) -> Enforcement:
    from fr.triage.gitseam import Checkout
    from fr.triage.queue_exec import read_enforcement

    from tests.unit.test_queue_ci_evidence import world

    w = world(tmp_path)
    for name, reply in kw.items():
        setattr(w.client, name, reply)
    return read_enforcement(w.client, Checkout(w.root), REPO, config or _config())


REPO = "derio-net/super-fr"


def test_the_driver_proves_the_captured_repo_enforced(tmp_path: Any) -> None:
    assert _read(tmp_path) == Enforcement("proven", "")


def test_a_repo_with_no_queue_block_has_lapsed(tmp_path: Any) -> None:
    answer = _read(tmp_path, _config(None))
    assert answer.state == "lapsed" and "no `queue:` block" in answer.why


def test_a_failed_forge_read_is_unread_never_lapsed(tmp_path: Any) -> None:
    from fr.gh import GhError

    outage = {(REPO, "main"): GhError("HTTP 502: Bad Gateway")}
    answer = _read(tmp_path, branch_rule_replies=outage)
    assert answer.state == "unread" and "502" in answer.why


def test_a_hidden_bypass_list_has_lapsed(tmp_path: Any) -> None:
    from tests.unit.test_queue_enforcement import REQUIRE, RULESETS

    hidden = {k: dict(v) for k, v in RULESETS.items()}
    del hidden[REQUIRE]["bypass_actors"]
    answer = _read(tmp_path, rulesets={(REPO, k): v for k, v in hidden.items()})
    assert answer.state == "lapsed" and "hidden" in answer.why


@pytest.mark.parametrize("cause", ["protection-read", "unchecked-tip", "other"])
def test_a_gate_set_read_that_failed_for_now_is_unread(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch, cause: str
) -> None:
    from fr.config.protection import ProtectionError, ProtectionReadError, UncheckedTipError
    from fr.triage import queue_exec
    from fr.triage.errors import TriageError

    error = {"protection-read": ProtectionReadError("HTTP 502"),
             "unchecked-tip": UncheckedTipError("cannot fetch fr-config"),
             "other": ProtectionError("fr-config is not protected")}[cause]  # fmt: skip

    def failed(*_: Any) -> list[str]:
        raise TriageError(f"{REPO}: its .fr/ci.yaml cannot be read: {error}") from error

    monkeypatch.setattr(queue_exec, "required_names", failed)
    answer = _read(tmp_path)
    assert answer.state == ("lapsed" if cause == "other" else "unread")


def _gate_read(tmp_path: Any, monkeypatch: pytest.MonkeyPatch, error: Exception) -> Enforcement:
    from fr.triage import queue_exec

    def failed(*_: Any) -> list[str]:
        raise error

    monkeypatch.setattr(queue_exec, "required_names", failed)
    return _read(tmp_path)


def test_a_failed_git_read_of_the_gate_set_is_unread(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage.gitseam import GitError

    answer = _gate_read(tmp_path, monkeypatch, GitError("git show failed: cannot fork"))
    assert answer.state == "unread" and "cannot fork" in answer.why


def test_git_that_could_not_answer_for_the_configuration_space_is_unread(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.git import GitUnavailableError
    from fr.settings import SettingsError

    def space(*_: Any) -> Any:
        try:
            raise GitUnavailableError("git timed out")
        except GitUnavailableError as exc:
            raise SettingsError(str(exc)) from exc

    monkeypatch.setattr("fr.config.space.config_space", space)
    answer = _read(tmp_path)
    assert answer.state == "unread" and "timed out" in answer.why


def test_a_forge_that_cannot_name_the_gate_set_has_lapsed(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.ghclient import UnsupportedForgeOperation

    error = UnsupportedForgeOperation("required_check_names", "gitlab")
    answer = _gate_read(tmp_path, monkeypatch, error)
    assert answer.state == "lapsed" and "gitlab" in answer.why


def test_a_gate_set_reply_that_is_not_json_has_lapsed(
    tmp_path: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r4: a malformed answer is a named reason, not a pass that failed."""
    import json

    answer = _gate_read(tmp_path, monkeypatch, json.JSONDecodeError("Expecting value", "<html>", 0))
    assert answer.state == "lapsed" and "malformed" in answer.why


def test_an_unreadable_default_branch_is_unread() -> None:
    from fr.triage.errors import TriageError
    from fr.triage.queue_exec import read_enforcement

    class _NoDefault:
        def default_branch(self) -> str:
            raise TriageError("origin/HEAD is not set")

    answer = read_enforcement(object(), _NoDefault(), REPO, _config())  # type: ignore[arg-type]
    assert answer.state == "unread" and "origin/HEAD" in answer.why


class _Driver:
    """The few `WaveDriver` parts `_enforcement_reads` uses."""

    def __init__(self, checkout: Any, client: Any) -> None:
        self._queue_again: set[str] = set()
        self.reads: list[str] = []
        self.checkout, self.forge = checkout, client
        self._told = DriverVerdicts()
        self.time = datetime(2026, 12, 1, tzinfo=UTC)
        self.ports = SimpleNamespace(now=lambda: self.time)

    def _fetched_reader(self, repo: str) -> Any:
        self.reads.append(repo)
        return self.checkout

    def client(self, facts: Any, repo: str) -> Any:
        return self.forge


def _entry(cursor: CursorPosition | None, repo: str = REPO) -> Any:
    from fr.triage.batch import QueueEntry
    from fr.triage.model import PullRequest

    pr = PullRequest(repo=repo, number=101, state="OPEN", title="b1", is_draft=False,
                     url=f"https://github.com/{repo}/pull/101", head_ref="feat/batch-b1",
                     head_oid=HEAD, cursor=cursor, cursor_read="read")  # fmt: skip
    return QueueEntry(_batch(), pr)


class _Facts:
    def config_for(self, repo: str) -> Any:
        return _config()


def test_the_driver_asks_once_per_repo_and_never_without_a_relying_batch(tmp_path: Any) -> None:
    from fr.triage.gitseam import Checkout
    from fr.triage.wave_driver_queue import QueueMixin

    from tests.unit.test_queue_ci_evidence import world

    w = world(tmp_path)
    driver = _Driver(Checkout(w.root), w.client)
    plain = replace_position(RELYING, queue_evidence=False)
    repos = {"b1": REPO}
    none = QueueMixin._enforcement_reads(driver, _Facts(), [_entry(plain)], repos, ())  # type: ignore[arg-type]
    assert none == {} and driver.reads == []
    two = [_entry(RELYING), _entry(RELYING)]
    got = QueueMixin._enforcement_reads(driver, _Facts(), two, repos, ())  # type: ignore[arg-type]
    assert got == {REPO: Enforcement("proven", "")} and driver.reads == [REPO]
    skipped = QueueMixin._enforcement_reads(driver, _Facts(), two, repos, (REPO,))  # type: ignore[arg-type]
    assert skipped[REPO] == Enforcement("unread", "collect did not read it this pass")
    assert driver.reads == [REPO]  # a skipped repo is not read


def test_the_driver_remembers_since_when_the_answer_is_unread(tmp_path: Any) -> None:
    """p1b-r6: the first pass that could not read it, whatever each read then said; a pass
    that read it, or that relies on nothing, starts afresh."""
    from fr.gh import GhError
    from fr.triage.gitseam import Checkout

    from tests.unit.test_queue_ci_evidence import world

    w = world(tmp_path)
    driver = _Driver(Checkout(w.root), w.client)
    rules, start = w.client.branch_rule_replies, driver.time  # type: ignore[attr-defined]
    relying, repos = [_entry(RELYING)], {"b1": REPO}
    for hour in (0, 1):
        driver.time = start + timedelta(hours=hour)
        down = {(REPO, "main"): GhError(f"HTTP 50{hour}")}
        w.client.branch_rule_replies = down  # type: ignore[attr-defined]
        assert _reads(driver, _Facts(), relying, repos)[REPO].state == "unread"
        assert driver._told.enforcement_since == {REPO: start}
    w.client.branch_rule_replies = rules  # type: ignore[attr-defined]
    assert _reads(driver, _Facts(), relying, repos)[REPO].state == "proven"
    assert driver._told.enforcement_since == {}


def test_an_unread_answer_is_read_again_and_a_clone_that_failed_proves_nothing(
    tmp_path: Any,
) -> None:
    """l-tests-r3: every failed read holds, and asks for the repo's queue again."""
    from fr.gh import GhError
    from fr.triage.gitseam import Checkout, GitError

    from tests.unit.test_queue_ci_evidence import world

    w = world(tmp_path)
    relying, repos = [_entry(RELYING)], {"b1": REPO}
    proven = _Driver(Checkout(w.root), w.client)
    assert _reads(proven, _Facts(), relying, repos)[REPO].state == "proven"
    assert proven._queue_again == set()

    down = _Driver(Checkout(w.root), w.client)
    w.client.branch_rule_replies = {(REPO, "main"): GhError("HTTP 502")}  # type: ignore[attr-defined]
    assert _reads(down, _Facts(), relying, repos)[REPO].state == "unread"
    assert down._queue_again == {REPO}

    class _NoFetch(_Driver):
        def _fetched_reader(self, repo: str) -> Any:
            raise GitError("git fetch failed: no route to host")

    lost = _NoFetch(None, w.client)
    answer = _reads(lost, _Facts(), relying, repos)[REPO]
    assert answer.state == "unread" and "no route to host" in answer.why
    assert lost._queue_again == {REPO}


SECRET = "ghp_" + "c" * 36
HOSTILE = f"HTTP 502 https://u:{SECRET}@github.com/o/r \x1b[31mred /Users/someone/clone"


def _assert_clean(why: str) -> None:
    assert SECRET not in why and "\x1b" not in why and "/Users/someone" not in why
    assert "HTTP 502" in why


def test_the_reasons_the_driver_repeats_are_clean(tmp_path: Any) -> None:
    """l-security-r2: a held action, a queue line and a Need repeat the reason."""
    from fr.gh import GhError
    from fr.triage.gitseam import Checkout, GitError

    from tests.unit.test_queue_ci_evidence import world

    w = world(tmp_path)
    w.client.branch_rule_replies = {(REPO, "main"): GhError(HOSTILE)}  # type: ignore[attr-defined]
    relying, repos = [_entry(RELYING)], {"b1": REPO}

    class _NoFetch(_Driver):
        def _fetched_reader(self, repo: str) -> Any:
            raise GitError(HOSTILE)

    for driver in (_Driver(Checkout(w.root), w.client), _NoFetch(None, w.client)):
        _assert_clean(_reads(driver, _Facts(), relying, repos)[REPO].why)


def test_the_reasons_the_board_shows_are_clean(tmp_path: Any) -> None:
    """l-security-r2: a published card's verdict repeats the reason."""
    from fr.gh import GhError
    from fr.triage.board_reads import _Clone, _enforcement

    from tests.unit.test_queue_ci_evidence import world

    w = world(tmp_path)
    w.client.branch_rule_replies = {(REPO, "main"): GhError(HOSTILE)}  # type: ignore[attr-defined]
    for clone in (_Clone(w.root), _Clone(None, f"the clone here could not be read ({HOSTILE})")):
        got = _enforcement([_entry(RELYING)], _Facts(), lambda r: w.client,  # type: ignore[arg-type]
                           lambda r, c=clone: c)  # type: ignore[misc]  # fmt: skip
        _assert_clean(got[REPO].why)
        assert got[REPO].state == "unread"


def test_a_block_collect_ignored_is_not_said_to_be_missing() -> None:
    """l-errors-r7: collect drops the `queue:` block of an unprotected configuration branch,
    so the reason names that cause beside an absent block, and what to restore."""

    class _Dropped:
        def config_for(self, repo: str) -> Any:
            return _config(None)

    answer = _reads(_Driver(object(), object()), _Dropped(), [_entry(RELYING)], {"b1": REPO})[REPO]
    assert answer.state == "lapsed" and "no `queue:` block" in answer.why
    assert "absent" in answer.why and "configuration branch is not protected" in answer.why


def test_an_offline_board_holds_a_relying_batch() -> None:
    from fr.triage.board_reads import _Clone, _enforcement

    got = _enforcement([_entry(RELYING)], _Facts(), lambda r: None,  # type: ignore[arg-type]
                       lambda r: _Clone(None, "no local clone here"))  # fmt: skip
    assert got == {REPO: Enforcement("unread", "no local clone here")}
    r = batch_readiness(_batch(), _relying(enforcement=got[REPO]))
    assert r.kind == "queue-unproven" and not r.admits


def test_a_repo_with_no_queue_block_costs_the_driver_no_read() -> None:
    class _NoQueue:
        def config_for(self, repo: str) -> Any:
            return _config(None)

    driver = _Driver(object(), object())
    got = _reads(driver, _NoQueue(), [_entry(RELYING)], {"b1": REPO})
    assert got[REPO].state == "lapsed" and "no `queue:` block" in got[REPO].why
    assert driver.reads == []


def _reads(driver: Any, facts: Any, queue: Any, repos: Any) -> Any:
    from fr.triage.wave_driver_queue import QueueMixin

    return QueueMixin._enforcement_reads(driver, facts, queue, repos, ())


def test_the_board_reads_no_clone_for_a_relying_batch_in_a_repo_with_no_queue() -> None:
    from tests.unit.test_triage_board_reads import _read, _world
    from tests.unit.triage_board_fixtures import DELIVERED
    from tests.unit.triage_board_fixtures import REPO as BOARD_REPO

    relying = {**DELIVERED["cursor"], "queue_evidence": True}
    reads, _, cloned = _read(*_world(queue=False, cursor=relying))
    assert cloned == []
    answer = reads.enforcement[BOARD_REPO]
    assert answer.state == "lapsed" and "no `queue:` block" in answer.why


def test_an_older_facts_file_holds_a_batch_whose_pr_its_issue_links() -> None:
    """l-tests-r4: a batch PR is looked for in its members' `prs` first."""
    from fr.triage.batch import pr_open_queue
    from fr.triage.batch_drive import drive_pass
    from fr.triage.views import drive_snapshot

    from tests.unit.test_triage_board_reads import _APPROVAL
    from tests.unit.triage_board_fixtures import REPO as BOARD_REPO
    from tests.unit.triage_board_fixtures import batch, dispatch, facts, issue, j, judgements, pr

    cursor = {"run": "r1", "step": "deliver", "kind": "deliver-done", "pre_ops": False}
    linked = pr(20, "feat/batch-x", labels=["approved-fr"], cursor=cursor, cursor_read="read")
    f = facts([issue(1, prs=[linked])], schema=27, config={BOARD_REPO: {"queue": {"ci": "push"}}})
    x = batch("x", [1], wave=1, events=[dispatch("x"), _APPROVAL])
    jd = judgements({"widgets#1": j(1)}, [x], schema=9)
    (entry,) = pr_open_queue(jd.batches, f, jd.issues)
    assert entry.pr.cursor is not None and entry.pr.cursor.queue_evidence is True
    plan = drive_pass(drive_snapshot(f, jd))
    assert "x" in plan.awaiting and "x" not in plan.ready
    (held,) = [a for a in plan.actions if a.kind == "held" and a.batch == "x"]
    assert held.detail.startswith("Approved, held: its evidence relies on the merge queue")


@pytest.mark.parametrize("schema", [27, 28])
def test_an_older_facts_file_holds_its_delivered_batch(tmp_path: Any, schema: int) -> None:
    import json

    from fr.triage.batch import QueueEntry
    from fr.triage.model import load_facts
    from fr.triage.readiness import fact_cursors

    cursor = {"run": "r1", "step": "deliver", "kind": "deliver-done", "pre_ops": False}
    doc = _facts(29, cursor).model_dump(mode="json", by_alias=True) | {"schema": schema}
    del doc["batch_prs"][0]["cursor"]["queue_evidence"]  # an older writer had no such key
    (tmp_path / "facts.json").write_text(json.dumps(doc))
    (loaded,) = load_facts(tmp_path / "facts.json").batch_prs
    b = _batch()
    cursors = fact_cursors([QueueEntry(batch=b, pr=loaded)])
    r = batch_readiness(b, _qs(b, cursor=cursors[b.id]))
    assert r.kind == "queue-unproven" and not r.admits


@pytest.mark.parametrize(
    ("answer", "said", "move"), [(LAPSED, "bypass", "restore"), (UNREAD, "HTTP 502", "again")]
)
def test_the_pass_and_the_merge_command_say_the_reason_and_the_next_move(
    answer: Enforcement, said: str, move: str
) -> None:
    from fr.triage.batch_drive import drive_pass
    from fr.triage.readiness import merge_refusal

    from tests.unit.test_triage_batch_drive import REPO as DRIVE_REPO
    from tests.unit.test_triage_batch_drive import _batch as drive_batch
    from tests.unit.test_triage_batch_drive import _snap

    snap = _snap([drive_batch("a", 1)], {"a": "pr-open"})
    snap = replace(snap, cursors={"a": (snap.live["a"].head, RELYING, "read")})
    got = drive_pass(replace(snap, queue_enforcement={DRIVE_REPO: answer}))
    assert "a" in got.awaiting and "a" not in got.ready
    (action,) = [a for a in got.actions if a.kind == "held" and a.batch == "a"]
    assert action.detail.startswith("Approved, held: its evidence relies on the merge queue")
    assert said in action.detail and move in action.detail
    refused = merge_refusal(["a"], got)
    assert refused.startswith("not ready: a: ") and said in refused and move in refused
    assert "a" in drive_pass(replace(snap, queue_enforcement={DRIVE_REPO: PROVEN})).ready


def test_the_drivers_board_says_since_when_the_answer_is_unread() -> None:
    """p1b-r6: the page the driver writes shows the Need it raised, from its own memory."""
    from tests.unit.test_triage_board_reads import _read, _world
    from tests.unit.triage_board_fixtures import DELIVERED
    from tests.unit.triage_board_fixtures import REPO as BOARD_REPO

    told, since = DriverVerdicts(), datetime(2026, 12, 1, tzinfo=UTC)
    told.enforcement_since = {BOARD_REPO: since}
    relying = {**DELIVERED["cursor"], "queue_evidence": True}
    reads, _, _ = _read(*_world(cursor=relying), told=told)
    assert reads.enforcement[BOARD_REPO].state == "unread"
    assert reads.enforcement_since == {BOARD_REPO: since}


@pytest.mark.parametrize("bypassed", [False, True])
def test_the_board_shows_the_answer_the_forge_gave(tmp_path: Any, bypassed: bool) -> None:
    """l-tests-r6: read with a real clone and the captured rulesets, a proven queue merges the
    batch next on its card and a bypass holds it, as in the driver's pass."""
    import copy

    from fr.triage.batch_drive import drive_pass
    from fr.triage.views import drive_snapshot

    from tests.unit.test_queue_ci_evidence import world
    from tests.unit.test_queue_enforcement import REQUIRE, RULES, RULESETS
    from tests.unit.test_triage_board_reads import _APPROVAL, Forge, _card, _read, _world
    from tests.unit.triage_board_fixtures import DELIVERED
    from tests.unit.triage_board_fixtures import REPO as BOARD_REPO

    rulesets = copy.deepcopy(RULESETS)
    if bypassed:
        rulesets[REQUIRE]["bypass_actors"] = [{"actor_type": "RepositoryRole"}]

    class _Rules(Forge):
        def branch_rules(self, repo: str, base: str) -> Any:
            return copy.deepcopy(RULES)

        def ruleset(self, repo: str, ruleset_id: int) -> Any:
            return rulesets[ruleset_id]

    relying = {**DELIVERED["cursor"], "queue_evidence": True}
    f, jd = _world(labels=["approved-fr"], events=[_APPROVAL], cursor=relying)
    reads, _, _ = _read(f, jd, _Rules(), clone=world(tmp_path).root)
    assert reads.enforcement[BOARD_REPO].state == ("lapsed" if bypassed else "proven")
    readiness = _card(f, jd, reads).readiness
    assert readiness.kind == ("queue-unproven" if bypassed else "merges-next")
    assert ("lets 1 actor(s) bypass it" in readiness.verdict) is bypassed
    assert ("x" in drive_pass(drive_snapshot(f, jd, reads=reads)).ready) is not bypassed
