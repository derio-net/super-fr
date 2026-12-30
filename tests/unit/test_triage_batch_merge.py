"""`fr triage batch merge` (spec 2026-11-19-wave-merge-queue R22, R23; the order and the method
choice of 2026-09-25-triage-batches §3.F).

There is no second merge path: `batch merge` opens the wave merge queue for its named or
approved batches and drives it in the foreground, as the driver does, until they landed or
the queue stopped. The retired merge loop's own tests (updates, version re-slotting, the
strict-checks exemption) are gone with it; the queue's equivalents are in
`tests/unit/test_wave_queue_planner.py` and `tests/integration/`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.commands import triage_batch_cmd
from fr.ghclient import BaseRules
from fr.triage import wave_driver_queue
from fr.triage.batch import merge_order
from fr.triage.model import PullRequest, TriageConfig, load_judgements
from typer.testing import CliRunner

from tests.unit.test_triage_batch_dispatch import FakeRunner
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    NOW,
    REPO,
    DriveCheckout,
    RecordingQueue,
    World,
    _batch,
    _dispatch_event,
    _queued,
    _recording_queue,
    _sandbox,
    _state,
    runner_fixture,
    world_fixture,
)


def _pr(n: int, bid: str, head: str, files: list[str]) -> PullRequest:
    return PullRequest(
        author="operator", cross_repo=False, repo=REPO, number=n, title=bid, state="OPEN",
        is_draft=False, url=f"https://github.com/{REPO}/pull/{n}", head_ref=f"feat/batch-{bid}",
        head_oid=head, files=files,
    )  # fmt: skip


def _merge(tmp_path: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(
        app, ["triage", "batch", "merge", *args, "--repo", REPO, "--dir", str(tmp_path)]
    )
    return result.exit_code, result.output


@pytest.fixture(name="clone")
def clone_fixture(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, world: World, runner: FakeRunner
) -> DriveCheckout:
    """The drive tests' fake clone and forge, with the queue's executor recording what it
    is asked to do; `queue.ci: push` is declared unless a test says it is not."""
    fake = DriveCheckout(tmp_path / "clone", world)
    fake.path.mkdir()
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: fake)
    _recording_queue(monkeypatch, world)
    return fake


def _ready(world: World, tmp_path: Path, *ids: int) -> None:
    for i in ids:
        world.issues[i] = "open"
        world.pr(100 + i, f"feat/batch-b{i}", [i])
    _state(tmp_path, world, *(_batch(f"b{i}", i, events=_dispatch_event(f"b{i}")) for i in ids))


def _land_on_the_second_nap(
    monkeypatch: pytest.MonkeyPatch, world: World, *numbers: int
) -> list[float]:
    """The queue lands the PRs while `batch merge` waits: the forge reads them MERGED."""
    naps: list[float] = []

    def _nap(seconds: float) -> None:
        naps.append(seconds)
        if len(naps) == 2:
            for n in numbers:
                world.prs[n].update(state="MERGED", merged_at=NOW.isoformat())
        assert len(naps) < 6, "batch merge did not end"

    monkeypatch.setattr(triage_batch_cmd, "_sleep", _nap)
    return naps


# ------------------------------------------------------------------ the foreground queue (R23)


def test_batch_merge_drives_the_queue_in_the_foreground_until_the_batches_landed(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready(world, tmp_path, 1, 2)
    naps = _land_on_the_second_nap(monkeypatch, world, 101, 102)
    code, out = _merge(tmp_path, "b1", "b2", "--yes")
    assert code == 0, out
    assert "queue-build" in out and "merged 2 batches" in out
    assert len(naps) >= 2  # it waited while the combinations ran
    assert not [c for c in world.calls if c.startswith("pr_merge")] and world.merged == []
    batches = load_judgements(tmp_path / "judgements.yaml").batches
    assert not [e for b in batches for e in b.events if e.kind in ("update", "enqueue")]


def test_batch_merge_without_yes_prints_the_queues_plan_and_writes_nothing(
    tmp_path: Path, world: World, clone: DriveCheckout
) -> None:
    _ready(world, tmp_path, 1)
    code, out = _merge(tmp_path)
    assert code == 0, out
    assert "queue-build" in out and "nothing done" in out
    assert world.queue_plans == [] and load_judgements(tmp_path / "judgements.yaml").queues == []


def test_batch_merge_acts_on_the_queue_alone_it_dispatches_and_closes_nothing(
    tmp_path: Path, world: World, clone: DriveCheckout, runner: FakeRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    _ready(world, tmp_path, 1)
    world.issues[9] = "open"
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")), _batch("b9", 9))
    _land_on_the_second_nap(monkeypatch, world, 101)
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 0, out
    assert runner.dispatched == [] and "dispatch b9" not in out


def test_batch_merge_reads_no_worker_and_leaves_no_limits_record(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """batch-worker-capacity: `batch merge` starts nothing, so it reads no worker, and it has
    no limits of its own to replace the drive's record with."""

    read: list[Any] = []
    monkeypatch.setattr(triage_batch_cmd, "observe", lambda runner, items: read.append(items))
    _ready(world, tmp_path, 1)
    _land_on_the_second_nap(monkeypatch, world, 101)
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 0, out
    assert read == [] and "worker limit" not in out
    assert "outstanding" not in out and "workers " not in out  # p1-r8: no counts, no limits
    assert not (tmp_path / "drive-limits.json").exists()


def test_a_named_batch_without_the_approval_label_is_refused(
    tmp_path: Path, world: World, clone: DriveCheckout
) -> None:
    _ready(world, tmp_path, 1)
    world.prs[101]["labels"] = []
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 2 and "not approved: b1" in out and "approved-fr" in out
    assert world.queue_plans == []


def test_a_named_approved_batch_whose_run_has_not_delivered_is_held_for_that_reason(
    tmp_path: Path, world: World, clone: DriveCheckout
) -> None:
    """p1-r1: an approved PR whose run has not delivered is not "not approved": `batch merge`
    names the readiness reason (batch-merge-readiness R1, R2) and opens no queue."""
    _ready(world, tmp_path, 1)
    world.prs[101]["delivered"] = False
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 2, out
    assert "not approved" not in out
    assert "b1: approved, not delivered: no run cursor names feat/batch-b1" in out
    assert world.queue_plans == []


def test_a_named_batch_that_is_not_pr_open_is_refused(
    tmp_path: Path, world: World, clone: DriveCheckout
) -> None:
    _ready(world, tmp_path, 1)
    world.issues[2] = "open"
    _state(tmp_path, world, _batch("b1", 1, events=_dispatch_event("b1")), _batch("b2", 2))
    code, out = _merge(tmp_path, "b2", "--yes")
    assert code == 2 and "not a pr-open batch here: b2" in out


@pytest.mark.parametrize("named", [False, True])
def test_retired_release_stops_foreground_merge_before_a_pass(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch, named: bool
) -> None:
    world.config = {"queue": {"release": "workflow"}}
    _ready(world, tmp_path, 1)
    monkeypatch.setattr(triage_batch_cmd, "one_pass", lambda _: pytest.fail("pass started"))
    code, out = _merge(tmp_path, *(["b1"] if named else []), "--yes")
    assert code == 2 and "release: workflow" in " ".join(out.split()), out
    assert not world.queue_plans and not world.merged


@pytest.mark.parametrize("first_landed", [False, True])
def test_foreground_merge_stops_if_release_mode_retires_while_waiting(
    tmp_path: Path,
    world: World,
    clone: DriveCheckout,
    monkeypatch: pytest.MonkeyPatch,
    first_landed: bool,
) -> None:
    _ready(world, tmp_path, 1, 2)
    naps = []

    def retire(seconds: float) -> None:
        naps.append(seconds)
        assert world.config is None, "polled after the refusal"
        if first_landed:  # b1 still represents the repo's Need, but only b2 waits
            world.prs[101].update(state="MERGED", merged_at=NOW.isoformat())
        world.config = {"queue": {"ci": "push", "release": "workflow"}}

    monkeypatch.setattr(triage_batch_cmd, "_sleep", retire)
    code, out = _merge(tmp_path, "b1", "b2", "--yes")
    assert len(naps) == 1 and code == 1 and "stopped:" in out, out
    assert "release: workflow" in " ".join(out.split()), out
    assert not world.merged


def test_a_repo_whose_queue_is_held_stops_batch_merge_with_the_reason(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R22: a base that requires a forge merge queue holds the queue; there is no other way
    to merge, so `batch merge` stops and says what to change."""
    world.rules = BaseRules(merge_queue=True)  # type: ignore[attr-defined]
    _ready(world, tmp_path, 1)
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 1, out
    assert "requires a forge merge queue" in out
    assert world.queue_plans == [] and world.merged == []


def test_a_repo_without_queue_ci_is_refused_with_what_to_add(
    tmp_path: Path, world: World, runner: FakeRunner, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = DriveCheckout(tmp_path / "clone", world)
    fake.path.mkdir()
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: fake)
    RecordingQueue.world, RecordingQueue.script = world, {}
    monkeypatch.setattr(wave_driver_queue, "QueueExecutor", RecordingQueue)
    _ready(world, tmp_path, 1)
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 1, out
    assert "queue.ci" in out and "ci: push" in out
    assert world.queue_plans == []


def test_batch_merge_uses_the_method_it_is_given_or_the_repos_default(
    tmp_path: Path, world: World, clone: DriveCheckout
) -> None:
    _ready(world, tmp_path, 1)
    code, out = _merge(tmp_path, "b1", "--yes", "--method", "rebase")
    # R2: a method that cannot be chosen holds the queue with the error's text (no raise)
    assert code == 1
    assert "queue is held" in out and "rebase" in out and "allowed: merge" in out
    assert world.queue_plans == []


# ---------------------------------------- triage-claims: merge keeps hands off (R6, R7)


def _hold(tmp_path: Path, *issue_indexes: int) -> None:
    from fr.triage.model import load_facts

    from tests.unit.triage_claim_fixtures import FAR, OTHER, held, marker

    path = tmp_path / "facts.json"
    facts = load_facts(path)
    issues = [
        i.model_copy(update=held(marker(OTHER, "theirs", expires=FAR))) if n in issue_indexes else i
        for n, i in enumerate(facts.issues)
    ]
    path.write_text(json.dumps(facts.model_copy(update={"issues": issues}).to_json()), "utf-8")


def _ready_held(world: World, tmp_path: Path, *ids: int) -> None:
    _ready(world, tmp_path, *ids)
    (tmp_path / "facts.json").write_text(json.dumps(world.facts().to_json()), "utf-8")


def test_merge_refuses_a_batch_held_elsewhere(
    tmp_path: Path, world: World, clone: DriveCheckout
) -> None:
    from tests.unit.triage_claim_fixtures import OTHER

    _ready_held(world, tmp_path, 1)
    _hold(tmp_path, 0)
    code, out = _merge(tmp_path, "b1", "--yes")  # naming it: still a refusal (R7)
    assert code == 2 and "cannot be merged" in out and OTHER in out
    assert world.queue_plans == []


def test_merge_with_no_ids_skips_a_held_batch_and_queues_the_rest(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.triage_claim_fixtures import OTHER

    _ready_held(world, tmp_path, 1, 2)
    _hold(tmp_path, 0)
    _land_on_the_second_nap(monkeypatch, world, 102)
    code, out = _merge(tmp_path, "--yes")
    assert code == 0, out
    assert f"skipped b1: held by {OTHER}" in out
    assert _queued(world) == [] or "b1" not in _queued(world)


def test_merge_with_no_ids_says_nothing_to_merge_when_every_batch_is_held(
    tmp_path: Path, world: World, clone: DriveCheckout
) -> None:
    _ready_held(world, tmp_path, 1, 2)
    _hold(tmp_path, 0, 1)
    code, out = _merge(tmp_path, "--yes")
    assert code == 0, out
    assert "skipped b1: held by" in out and "skipped b2: held by" in out
    assert "nothing to merge" in out and world.queue_plans == []


# ------------------------------------------------------------------ one verdict rule


@pytest.mark.parametrize(
    ("required", "every", "ci_none"),
    [
        ([{"name": "test", "bucket": "pass"}], None, False),
        ([{"name": "test", "bucket": "fail"}], None, False),
        ([{"name": "test", "bucket": "pending"}], None, False),
        ([], [{"name": "lint", "bucket": "fail"}, {"name": "x", "bucket": "pass"}], False),
        ([], [], False),
        ([{"name": "test", "bucket": "fail"}], None, True),
    ],
)
def test_pr_checks_verdict_matches_live_checks(
    tmp_path: Path, required: list[dict[str, Any]], every: Any, ci_none: bool
) -> None:
    """`pr_checks_verdict` holds the rule `live_checks` judges by: the driver reads a PR the
    facts do not hold through it, with no MergeContext to hand."""
    from fr.triage.batch_merge import MergeContext, live_checks, pr_checks_verdict

    class Forge:
        def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
            return required

        def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
            return every or []

    ctx = MergeContext(
        client=Forge(),  # type: ignore[arg-type]
        checkout=None,  # type: ignore[arg-type]
        repo="derio-net/super-fr", version=None, method="squash",
        ci_none=ci_none,
    )  # fmt: skip
    direct = pr_checks_verdict(Forge(), "derio-net/super-fr", 7, ci_none=ci_none)  # type: ignore[arg-type]
    assert direct == live_checks(ctx, 7)


# ------------------------------------------------------------------ order (§3.F)


def _entry(bid: str, files: list[str], *, order: int | None = None, tier: int = 2) -> Any:
    from fr.triage.batch import QueueEntry
    from fr.triage.model import Batch

    batch = Batch.model_validate({"id": bid, "title": bid, "ids": ["super-fr#1"], "order": order})
    return QueueEntry(batch=batch, pr=_pr(1, bid, "h", files), tier=tier)


def test_explicit_order_is_a_hard_constraint() -> None:
    entries = [
        _entry("zeta", ["a.py"], order=1),
        _entry("alpha", ["b.py"]),
        _entry("mid", ["a.py", "c.py"], order=2),
    ]
    assert [e.batch.id for e in merge_order(entries)] == ["zeta", "mid", "alpha"]


def test_overlapping_batches_are_not_adjacent_when_avoidable() -> None:
    entries = [_entry("a", ["x.py"]), _entry("b", ["x.py"]), _entry("c", ["y.py"])]
    order = [e.batch.id for e in merge_order(entries)]
    assert order == ["a", "c", "b"]


def test_ties_break_on_fewest_overlaps_then_lowest_tier_then_id() -> None:
    entries = [
        _entry("d", ["p.py"], tier=2),
        _entry("c", ["q.py"], tier=1),
        _entry("b", ["r.py"], tier=2),
        _entry("a", ["p.py"], tier=1),
    ]
    # a and d share p.py (1 overlap each) -> they go after b, c, which have none;
    # c before b on tier; a before d on tier; a and d are kept apart where possible.
    assert [e.batch.id for e in merge_order(entries)] == ["c", "a", "b", "d"]


def test_the_order_is_deterministic() -> None:
    entries = [_entry(x, ["f.py"]) for x in "edcba"]
    once = [e.batch.id for e in merge_order(entries)]
    assert once == [e.batch.id for e in merge_order(list(reversed(entries)))]


def test_the_config_takes_an_optional_merge_method() -> None:
    assert TriageConfig().merge_method is None
    assert TriageConfig.model_validate({"merge_method": "rebase"}).merge_method == "rebase"
    with pytest.raises(ValueError, match="merge_method"):
        TriageConfig.model_validate({"merge_method": "fast-forward"})


@pytest.mark.parametrize(
    ("methods", "configured", "want"),
    [
        ({"default": None, "allowed": ["merge", "squash"]}, "squash", "squash"),
        ({"default": None, "allowed": ["merge", "rebase", "squash"]}, "rebase", "rebase"),
        # The configured method is the repo's decision: it beats the forge's default (gh#1702).
        ({"default": "merge", "allowed": ["merge", "squash"]}, "squash", "squash"),
        # One allowed method needs no setting.
        ({"default": None, "allowed": ["squash"]}, None, "squash"),
    ],
)
def test_choose_method_lets_the_configured_method_win_over_the_forge_default(
    methods: dict[str, Any], configured: str | None, want: str
) -> None:
    from fr.triage.batch_merge import choose_method

    assert choose_method(None, methods, configured=configured) == want


def test_choose_method_refuses_a_configured_method_the_repo_disallows() -> None:
    from fr.triage.batch_merge import choose_method
    from fr.triage.errors import TriageError

    with pytest.raises(TriageError, match=r"merge_method: rebase.*\.fr/triage\.yaml"):
        choose_method(None, {"default": None, "allowed": ["merge", "squash"]}, configured="rebase")


def test_several_allowed_and_no_default_names_the_config_key_and_the_flag() -> None:
    from fr.triage.batch_merge import choose_method
    from fr.triage.errors import TriageError

    with pytest.raises(TriageError) as exc:
        choose_method(None, {"default": None, "allowed": ["merge", "squash"]})
    assert "--method" in str(exc.value)
    assert "merge_method" in str(exc.value) and ".fr/triage.yaml" in str(exc.value)


def test_the_merges_check_counts_read_a_cancelled_check_as_pending() -> None:
    """Spec 2026-11-24-ci-economy R3: with no required checks, a cancelled check is
    pending, a skipped one passes and only the `fail` bucket fails."""
    from fr.checkstate import FAILING_BUCKETS
    from fr.triage.batch_merge import pr_checks_verdict

    class Forge:
        def pr_required_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
            return []

        def pr_checks(self, repo: str, number: int) -> list[dict[str, Any]]:
            return [{"name": "a", "bucket": "cancel"}, {"name": "b", "bucket": "skipping"}]

    verdict, _ = pr_checks_verdict(Forge(), "derio-net/super-fr", 7, ci_none=False)  # type: ignore[arg-type]
    assert verdict == "pending"
    assert FAILING_BUCKETS == {"fail"}


_ALL = {"default": "squash", "allowed": ["merge", "rebase", "squash"]}


@pytest.mark.parametrize(
    ("explicit", "methods", "configured", "want", "source"),
    [
        (None, _ALL, "merge", "merge", "merge_method in .fr/triage.yaml"),
        ("rebase", _ALL, "merge", "rebase", "--method"),
        (None, _ALL, None, "squash", "the forge's default"),
        (None, {"default": None, "allowed": ["squash"]}, None, "squash", "the one allowed method"),
    ],
)
def test_choose_method_source_names_where_the_method_came_from(
    explicit: str | None,
    methods: dict[str, Any],
    configured: str | None,
    want: str,
    source: str,
) -> None:
    from fr.triage.batch_merge import choose_method_source

    assert choose_method_source(explicit, methods, configured=configured) == (want, source)


def test_choose_method_source_refuses_when_nothing_chooses() -> None:
    from fr.triage.batch_merge import choose_method_source
    from fr.triage.errors import ConfigError

    with pytest.raises(ConfigError, match=r"merge_method.*--method"):
        choose_method_source(None, {"default": None, "allowed": ["merge", "squash"]})
    with pytest.raises(ConfigError, match="does not allow"):
        choose_method_source("rebase", {"default": None, "allowed": ["merge"]})


# ------------------------------- the state-write lock (queue-followups-2 R12, p4-r1)


def test_batch_merge_holds_the_state_lock_through_every_pass_under_yes(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import operation_lock
    from fr.triage.wave_driver import WaveDriver

    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(tmp_path / "locks"))
    seen: list[Any] = []
    real = WaveDriver.run_pass

    def spy(self: WaveDriver) -> Any:
        seen.append(operation_lock.state_lock_holder(self.target))
        return real(self)

    monkeypatch.setattr(WaveDriver, "run_pass", spy)
    _ready(world, tmp_path, 1)
    _land_on_the_second_nap(monkeypatch, world, 101)
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 0, out
    assert len(seen) >= 2 and all(s is not None and s["what"] == "driver pass" for s in seen)
    assert operation_lock.state_lock_holder(tmp_path) is None  # released between and after


def test_batch_merge_without_yes_takes_no_state_lock(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import operation_lock

    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(tmp_path / "locks"))
    _ready(world, tmp_path, 1)
    with operation_lock.state_write_lock(tmp_path, wait=0, say=print, what="state import"):
        code, out = _merge(tmp_path)
    assert code == 0, out
    assert "state import" not in out


def test_batch_merge_whose_state_lock_stays_held_stops_with_exit_2_naming_the_holder(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.triage import operation_lock

    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setattr(operation_lock, "PASS_WAIT", 1.0)
    clock = [0.0]
    monkeypatch.setattr(operation_lock, "_clock", lambda: clock[0])
    monkeypatch.setattr(operation_lock, "_sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(triage_batch_cmd, "_sleep", lambda s: pytest.fail("a pass ran"))
    _ready(world, tmp_path, 1)
    with operation_lock.state_write_lock(tmp_path, wait=0, say=print, what="state import"):
        code, out = _merge(tmp_path, "b1", "--yes")
    flat = " ".join(out.split())
    assert code == 2, out
    assert "locked by pid" in flat and "(state import)" in flat
    assert world.queue_plans == []


def test_batch_merge_on_an_unenforced_lock_stops_with_exit_2(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextlib import contextmanager

    from fr.file_lock import FileLockError
    from fr.triage import operation_lock

    @contextmanager
    def unenforced(path: Path) -> Any:
        raise FileLockError("filesystem does not enforce lock")
        yield  # pragma: no cover

    monkeypatch.setenv("FR_TRIAGE_LOCK_DIR", str(tmp_path / "locks"))
    monkeypatch.setattr(operation_lock, "exclusive_file_lock", unenforced)
    monkeypatch.setattr(triage_batch_cmd, "_sleep", lambda s: pytest.fail("a pass ran"))
    _ready(world, tmp_path, 1)
    code, out = _merge(tmp_path, "b1", "--yes")
    assert code == 2, out
    assert "does not enforce" in " ".join(out.split())
    assert world.queue_plans == []


# ------------------------------------------------------------------ R30: the placement gate


@pytest.mark.placement_strict
@pytest.mark.parametrize("placement", ["repo", "unread: settings.yaml is not valid"])
def test_batch_merge_refuses_a_repo_the_engine_does_not_serve_at_once_and_writes_nothing(
    tmp_path: Path, world: World, clone: DriveCheckout, monkeypatch: pytest.MonkeyPatch,
    placement: str,
) -> None:  # fmt: skip
    """gates-and-queue R30: the foreground queue of a refused repo can never land, so `batch
    merge --yes` refuses (exit 2) before its first pass instead of waiting on it."""
    from fr.triage import placement_gate

    monkeypatch.setattr(placement_gate, "read_placement", lambda root: placement)
    _ready(world, tmp_path, 1)
    before = (tmp_path / "judgements.yaml").read_bytes()

    def _nap(seconds: float) -> None:
        raise AssertionError("batch merge waited on a queue that cannot land")

    monkeypatch.setattr(triage_batch_cmd, "_sleep", _nap)
    code, out = _merge(tmp_path, "b1", "--yes", "--checkout", str(clone.path))
    assert code == 2, out
    assert (placement_gate.MOVE in out) is (placement == "repo")
    assert world.queue_plans == [] and world.merged == []  # type: ignore[attr-defined]
    assert (tmp_path / "judgements.yaml").read_bytes() == before
