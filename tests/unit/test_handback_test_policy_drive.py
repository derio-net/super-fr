"""The wave driver hands a PR back with the test policy of the PR's repo, and holds a
hand-back whose policy it cannot read (spec 2026-12-batch-handback-test-policy R1, R6, R8).

Over the fakes of test_triage_batch_drive_cmd.py: the fixture clone is a real git repository
(one empty commit) under the `repo` placement, so the policy is `.fr/ci.yaml` at its HEAD, and
`origin/main`, when the test names it, is its default ref. A conflict met by the queue reaches
the driver as the queue's executor hands it back: `RecordingQueue` for the briefs, the real
`QueueExecutor` for a hold, which is the executor's to report.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.settle.managed import MERGE_TARGET_CI_SENTENCE, MERGE_TARGET_SENTENCE
from fr.triage.model import QueueBlock, QueueOpenEvent, load_judgements
from fr.triage.recovery_tests import PolicyUnreadError
from fr.triage.wave_driver import WaveDriver

from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    BATCH_ITEM_B1,
    NEW_SHA,
    REPO,
    SLOT_SHA,
    DriveCheckout,
    MessengerRunner,
    RecordingQueue,
    World,
    _at_14,
    _conflict_error,
    _dirty_draft,
    _drive,
    _drive_named,
    _lines,
    _one_conflicted,
    _queue_action,
    _queue_stub,
    _red,
    _sandbox,
    _StopError,
    checkout_fixture,
    world_fixture,
)
from tests.unit.triage_driver_helpers import make_driver

TIER = "pytest --fr-scope {base} -q"
TIER_COMMAND = "pytest --fr-scope origin/main -q"
CI_TIER = f"gate_checks: [test]\ntests: ci\nfast_tier: '{TIER}'\n"
CI_ONLY = "gate_checks: [test]\ntests: ci\n"
UNREAD = "gate_checks: [test]\ntests: nope\n"
REFUSED = "declares tests: 'nope'"
NO_BASE = "git cannot name it"
T0 = "2026-10-01T10:00:00+00:00"


@pytest.fixture
def messenger(monkeypatch: pytest.MonkeyPatch) -> MessengerRunner:
    fake = MessengerRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: fake)
    return fake


def _git(root: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
        cwd=root, check=True, capture_output=True,
    )  # fmt: skip


def _policy(root: Path, body: str | None, *, base: bool = True) -> None:
    """`.fr/ci.yaml` at the clone's HEAD is *body* (None: no file); `origin/main` is its
    default ref unless *base* is False."""
    ci = root / ".fr" / "ci.yaml"
    if body is None:
        ci.unlink(missing_ok=True)
    else:
        ci.parent.mkdir(exist_ok=True)
        ci.write_text(body)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", "policy")
    remotes = subprocess.run(
        ["git", "remote"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.split()
    if base and "origin" not in remotes:
        _git(root, "remote", "add", "origin", str(root))
    if base:
        _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
        _git(root, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/main")
    if not base and "origin" in remotes:
        _git(root, "remote", "remove", "origin")


# ------------------------------------------------- each path, set up to hand back once


def _eject(world: World, tmp_path: Path, checkout: DriveCheckout, messenger: Any) -> None:
    _one_conflicted(world, tmp_path)
    messenger.status[BATCH_ITEM_B1] = "idle"
    RecordingQueue.script[101] = _conflict_error()


def _fresh(world: World, tmp_path: Path, checkout: DriveCheckout, messenger: Any) -> None:
    _one_conflicted(world, tmp_path)
    messenger.status[BATCH_ITEM_B1] = "absent"
    RecordingQueue.script[101] = _conflict_error()


def _reissue(world: World, tmp_path: Path, checkout: DriveCheckout, messenger: Any) -> None:
    _one_conflicted(world, tmp_path, events=(
        "      - {kind: conflict, at: '2026-10-01T11:00:00Z', head: sha-101, paths: [src/a.py], "
        f"delivered: session, handle: h, onto: '{SLOT_SHA}'}}\n"))  # fmt: skip
    _at_14(tmp_path)
    messenger.status[BATCH_ITEM_B1] = "idle"
    RecordingQueue.script[101] = _queue_action("queue-reissue", base=NEW_SHA, slots=(1,),
                                               decision="reissue")  # fmt: skip


def _carry(world: World, tmp_path: Path, checkout: DriveCheckout, messenger: Any) -> None:
    _one_conflicted(world, tmp_path, events=(
        "      - {kind: conflict, at: '2026-10-01T11:00:00Z', head: sha-100, paths: [src/a.py], "
        f"delivered: session, handle: h, onto: '{SLOT_SHA}'}}\n"))  # fmt: skip
    _at_14(tmp_path)
    messenger.status[BATCH_ITEM_B1] = "idle"
    RecordingQueue.script[101] = _queue_action("queue-carry", base=NEW_SHA, slots=(), paths=(),
                                               carried=(SLOT_SHA,))  # fmt: skip


def _probe(world: World, tmp_path: Path, checkout: DriveCheckout, messenger: Any) -> None:
    _dirty_draft(world, tmp_path, checkout)
    messenger.status[BATCH_ITEM_B1] = "idle"


def _red_pr(world: World, tmp_path: Path, checkout: DriveCheckout, messenger: Any) -> None:
    _red(world, tmp_path)
    messenger.status[BATCH_ITEM_B1] = "idle"


PATHS = {
    "eject": _eject,
    "fresh": _fresh,
    "reissue": _reissue,
    "carry": _carry,
    "probe": _probe,
    "red": _red_pr,
}


def _sent(messenger: MessengerRunner) -> list[str]:
    """Every brief the pass sent: a message, or a fresh conflict session's brief."""
    return [t for _, t in messenger.messages] + [i.payload["brief"] for i in messenger.dispatched]


def _handbacks(tmp_path: Path) -> list[Any]:
    batch = next(b for b in load_judgements(tmp_path / "judgements.yaml").batches if b.id == "b1")
    return [e for e in batch.events if e.kind in ("conflict", "red_handback")]


@pytest.mark.parametrize("path", PATHS)
@pytest.mark.parametrize("policy", ["tier", "none"])
def test_each_hand_back_carries_the_policy_of_its_repo(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    path: str, policy: str,
) -> None:  # fmt: skip
    _policy(checkout.path, CI_TIER if policy == "tier" else None)
    PATHS[path](world, tmp_path, checkout, messenger)

    code, out = _drive(tmp_path, "--once", "--yes")

    (text,) = _sent(messenger)
    assert len(_handbacks(tmp_path)) == (2 if path in ("reissue", "carry") else 1), out
    if policy == "tier":
        assert text.count(f"`{TIER_COMMAND}`") == 1 and MERGE_TARGET_CI_SENTENCE in text, text
        assert "run the test suite" not in text.lower()
    else:
        assert "fast tier" not in text and MERGE_TARGET_SENTENCE in text, text
        assert ("run the test suite" in text.lower()) == (path != "red")


# ------------------------------------------------- R6: a policy it cannot read holds


def _held_first(world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The queue held, so a pass's only work is the hand-back: `--once` exits 3 unless it
    acted. The first pass records what a PR's first read records (its approval)."""
    _drive(tmp_path, "--once", "--yes")
    monkeypatch.setattr(WaveDriver, "_queue_block", staticmethod(lambda facts, repo: QueueBlock()))


def _two_passes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> str:
    """Two passes of one driver; the output of both."""
    naps: list[float] = []

    def _nap(seconds: float) -> None:
        naps.append(seconds)
        if len(naps) == 2:
            raise _StopError

    monkeypatch.setattr(triage_batch_cmd, "_sleep", _nap)
    result = _drive_named(tmp_path, "--yes", "--interval", "5")
    assert isinstance(result.exception, _StopError), result.output
    return str(result.output)


CAUSES = [pytest.param(UNREAD, True, REFUSED, id="refused"),
          pytest.param(CI_TIER, False, NO_BASE, id="no-base")]  # fmt: skip


@pytest.mark.parametrize("path", ["probe", "red"])
@pytest.mark.parametrize(("body", "base", "reason"), CAUSES)
def test_an_unread_policy_holds_a_probe_or_red_hand_back_says_why_once_and_retries(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch, path: str, body: str,
    base: bool, reason: str,
) -> None:  # fmt: skip
    _policy(checkout.path, body, base=base)
    PATHS[path](world, tmp_path, checkout, messenger)
    _held_first(world, tmp_path, monkeypatch)

    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 3, out  # held: the pass did nothing
    out = _two_passes(tmp_path, monkeypatch)

    assert _sent(messenger) == [] and _handbacks(tmp_path) == [], out
    assert sum(reason in line for line in out.splitlines()) == 1, out
    assert "handed to the red recovery" not in out
    _policy(checkout.path, CI_ONLY)
    _drive(tmp_path, "--once", "--yes")
    (text,) = _sent(messenger)
    assert "names no fast tier" in text
    (event,) = _handbacks(tmp_path)
    assert event.delivered == "session"


@pytest.mark.parametrize(("body", "base", "reason"), CAUSES)
def test_an_unread_policy_holds_an_ejections_hand_back_which_stays_owed(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch, body: str, base: bool,
    reason: str,
) -> None:  # fmt: skip
    """The real `QueueExecutor._eject`: the ejection is recorded and owes its hand-back, and
    its line gives the reason, for `batch merge` makes no owed retry (l-errors-r1). The owed
    retry of the same driver says it no more, and hands it back once the policy reads again."""
    from fr.triage.queue_exec import QueueExecutor
    from fr.triage.wave_queue import QueueAction

    _policy(checkout.path, body, base=base)
    _one_conflicted(world, tmp_path)
    messenger.status[BATCH_ITEM_B1] = "idle"
    _drive(tmp_path, "--once", "--yes")
    ports = RecordingQueue.ports
    ports.record(QueueOpenEvent(kind="queue_open", at=T0), base="m0" * 20)
    (record,) = load_judgements(tmp_path / "judgements.yaml").queues
    action = QueueAction(
        "queue-eject", REPO, "eject b1: PR #101 (batch b1) conflicts in src/a.py",
        entries=("b1",), reason="conflict", paths=("src/a.py",), batch="b1", head="sha-101",
        decision="handback",
    )  # fmt: skip

    line = QueueExecutor(ports)._eject(action, record)

    assert line.startswith("ejected; its hand-back is held: ") and reason in line, line
    assert str(checkout.path) in line  # l-errors-r2: which clone, of the several it may hold
    assert ("git remote set-head" in line) == (reason == NO_BASE), line
    batch = next(b for b in load_judgements(tmp_path / "judgements.yaml").batches if b.id == "b1")
    assert [e.kind for e in batch.events].count("handback_owed") == 1
    assert _sent(messenger) == [] and _handbacks(tmp_path) == []
    monkeypatch.setattr(WaveDriver, "_queue_block", staticmethod(lambda facts, repo: QueueBlock()))
    code, out = _drive(tmp_path, "--once", "--yes")
    assert code == 3, out
    out = _two_passes(tmp_path, monkeypatch)
    said = [x for x in out.splitlines() if reason in x]
    assert len(said) == 1 and said[0].startswith("eject-handback "), out
    assert _sent(messenger) == [] and _handbacks(tmp_path) == []
    _policy(checkout.path, CI_ONLY)
    _drive(tmp_path, "--once", "--yes")
    (text,) = _sent(messenger)
    assert "names no fast tier" in text
    (event,) = _handbacks(tmp_path)
    assert event.delivered == "session"


@pytest.mark.parametrize("path", ["probe", "red"])
def test_a_git_timeout_naming_the_base_holds_the_hand_back_not_the_pass(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch, path: str,
) -> None:  # fmt: skip
    """p1-r1: a git that does not answer raises; the pass goes on and says it holds."""
    from fr.git import GitUnavailableError

    def _hangs(root: Path) -> str:
        raise GitUnavailableError("git timed out after 30 s")

    _policy(checkout.path, CI_TIER)
    PATHS[path](world, tmp_path, checkout, messenger)
    monkeypatch.setattr("fr.run.ci_evidence.remote_default_ref", _hangs)

    code, out = _drive(tmp_path, "--once", "--yes")

    assert code in (0, 3) and "git timed out after 30 s" in out, out
    assert "its hand-back is held" in out
    assert _sent(messenger) == [] and _handbacks(tmp_path) == []


def test_a_forge_message_that_varies_is_one_reason(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """l-errors-r3: a failed protection read carries the forge's words, a request id among
    them; two passes of one outage say it once."""
    from fr.config.protection import ProtectionReadError
    from fr.run.ci_evidence import CiEvidenceRefused
    from fr.triage import wave_driver_recovery

    ids = iter(range(100))

    def _outage(root: Path) -> None:
        cause = ProtectionReadError(f"HTTP 502 (request id {next(ids)})")
        raise CiEvidenceRefused(f"fr will not read tests: {cause}") from cause

    monkeypatch.setattr(wave_driver_recovery, "suite_policy", _outage)
    _red_pr(world, tmp_path, checkout, messenger)
    _held_first(world, tmp_path, monkeypatch)
    before = next(ids)

    out = _two_passes(tmp_path, monkeypatch)

    assert next(ids) - before >= 3, out  # read on both passes
    assert out.count("HTTP 502") == 1, out
    assert _sent(messenger) == []


def test_each_kind_of_failed_read_has_its_own_key() -> None:
    """l-errors-r6: a request id, a time and a countdown are one failure; a lost login, another
    HTTP status and a wrong origin, all of the same class, are others."""
    from fr.config.protection import ProtectionReadError
    from fr.run.ci_evidence import CiEvidenceRefused
    from fr.triage.wave_driver_recovery import _read_cause

    def key(words: str) -> str:
        cause = ProtectionReadError(words)
        refused = CiEvidenceRefused(f"fr will not read tests: {words}")
        refused.__cause__ = cause
        return _read_cause(refused)

    limited = "HTTP 403: rate limit, request C0DE:1A2B:3F at 2026-12-31T16:19:12Z, retry in 37 s"
    again = "HTTP 403: rate limit, request F00D:9C8D:7E at 2026-12-31T16:24:12Z, retry in 9 s"
    assert key(limited) == key(again)
    others = ["HTTP 403: resource not accessible", "HTTP 502: bad gateway", "HTTP 404: bad gateway",
              "origin is not the repository whose rules are read"]  # fmt: skip
    assert len({key(limited), *map(key, others)}) == 5
    git = "unable to access 'https://example.com/r.git/': The requested URL returned error: "
    assert key(f"{git}403") != key(f"{git}503")  # l-errors-r7: git's own words for a status
    # a refused value is fr's own words about the file: every change of it is another cause
    assert _read_cause(CiEvidenceRefused("tests: 'a1'")) != _read_cause(
        CiEvidenceRefused("tests: 'b2'")
    )


def test_a_pass_that_meets_no_hold_forgets_the_unread_policy(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    """l-errors-r5: the session starts to work, so the red hand-back waits for it and reads no
    policy; the driver's pages then name the session, not the old error."""
    _policy(checkout.path, UNREAD)
    _red_pr(world, tmp_path, checkout, messenger)
    _held_first(world, tmp_path, monkeypatch)
    seen: list[dict[str, str]] = []
    settle = WaveDriver._write_owed

    def _look(self: WaveDriver) -> None:
        seen.append(dict(self._told.policy_unread))
        messenger.status[BATCH_ITEM_B1] = "working"
        settle(self)

    monkeypatch.setattr(WaveDriver, "_write_owed", _look)

    out = _two_passes(tmp_path, monkeypatch)

    assert [list(s) for s in seen] == [[REPO], []], out
    assert _sent(messenger) == []


def test_a_held_red_ejection_says_so_also_when_its_reason_was_said(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
) -> None:  # fmt: skip
    """p1-r2: the pass's red warning said the reason at this head; the same driver's queue then
    ejects it red. The line says that the hand-back is held, never that it was handed over."""
    from fr.triage.queue_exec import QueueExecutor
    from fr.triage.wave_queue import QueueAction

    _policy(checkout.path, UNREAD)
    _red_pr(world, tmp_path, checkout, messenger)
    _code, out = _drive(tmp_path, "--once", "--yes")
    assert REFUSED in out
    ports = RecordingQueue.ports
    ports.record(QueueOpenEvent(kind="queue_open", at=T0), base="m0" * 20)
    (record,) = load_judgements(tmp_path / "judgements.yaml").queues
    action = QueueAction(
        "queue-eject", REPO, "eject b1: PR #101 (batch b1) fails test", entries=("b1",),
        reason="red", checks=("test",), batch="b1", head="sha-101",
    )  # fmt: skip

    assert QueueExecutor(ports)._eject(action, record) == "ejected; its hand-back is held"
    assert _sent(messenger) == [] and _handbacks(tmp_path) == []


@pytest.mark.parametrize("path", ["reissue", "carry"])
def test_another_drivers_session_is_left_to_it_before_the_policy_is_read(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    monkeypatch: pytest.MonkeyPatch, path: str,
) -> None:  # fmt: skip
    """p1-r5: this driver will not send there, so an unread policy is not its to report."""
    from fr.triage.driver import HostDriver

    _policy(checkout.path, CI_ONLY)
    PATHS[path](world, tmp_path, checkout, messenger)
    action = RecordingQueue.script.pop(101)
    _drive(tmp_path, "--once", "--yes")
    _policy(checkout.path, UNREAD)
    monkeypatch.setattr(HostDriver, "carries", lambda self, name: False)

    said = RecordingQueue.ports.hand_back(action)

    assert "left to that runner's driver" in said and REFUSED not in said, said
    assert _sent(messenger) == []


@pytest.mark.parametrize("path", ["reissue", "carry"])
@pytest.mark.parametrize(("body", "base", "reason"), CAUSES)
def test_an_unread_policy_holds_a_reissue_or_carry_quietly_once_and_retries(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    path: str, body: str, base: bool, reason: str,
) -> None:  # fmt: skip
    """The real `QueueExecutor.execute`: one line with the reason, in `quiet` (the pass has
    not acted), said once per head and reason; nothing sent or recorded, and no budget used
    by the hold when it hands back after."""
    from fr.triage.handback_rules import handbacks_since, spends_handback
    from fr.triage.queue_exec import QueueExecutor
    from fr.triage.wave_queue import QueuePlan

    _policy(checkout.path, CI_ONLY)
    PATHS[path](world, tmp_path, checkout, messenger)
    action = RecordingQueue.script.pop(101)
    _drive(tmp_path, "--once", "--yes")  # a pass with nothing to hand back: its ports
    ports = RecordingQueue.ports
    _policy(checkout.path, body, base=base)
    plan = QueuePlan(REPO, (action,))
    before = len(_handbacks(tmp_path))

    first = QueueExecutor(ports)
    lines = first.execute(plan, None)
    again = QueueExecutor(ports)

    (line,) = lines
    assert reason in line and line in first.quiet, line
    assert "handed to the red recovery" not in line
    assert again.execute(plan, None) == []
    assert _sent(messenger) == [] and len(_handbacks(tmp_path)) == before
    _policy(checkout.path, CI_ONLY)
    (line,) = QueueExecutor(ports).execute(plan, None)
    (text,) = _sent(messenger)
    assert "names no fast tier" in text and "handed back to its session" in line, line
    assert len(_handbacks(tmp_path)) == before + 1
    batch = next(b for b in load_judgements(tmp_path / "judgements.yaml").batches if b.id == "b1")
    assert handbacks_since(batch.events, spends_handback) == 1  # a reissue or carry is free


@pytest.mark.parametrize(("body", "base", "reason"), CAUSES)
def test_an_unread_policy_starts_no_fresh_conflict_session(
    tmp_path: Path, world: World, checkout: DriveCheckout, messenger: MessengerRunner,
    body: str, base: bool, reason: str,
) -> None:  # fmt: skip
    from fr.triage.queue_exec import QueueExecutor
    from fr.triage.wave_queue import QueueAction

    _policy(checkout.path, body, base=base)
    _one_conflicted(world, tmp_path)
    messenger.status[BATCH_ITEM_B1] = "absent"
    _drive(tmp_path, "--once", "--yes")
    ports = RecordingQueue.ports
    ports.record(QueueOpenEvent(kind="queue_open", at=T0), base="m0" * 20)
    (record,) = load_judgements(tmp_path / "judgements.yaml").queues
    action = QueueAction(
        "queue-eject", REPO, "eject b1: PR #101 (batch b1) conflicts in src/a.py",
        entries=("b1",), reason="conflict", paths=("src/a.py",), batch="b1", head="sha-101",
        decision="handback",
    )  # fmt: skip

    line = QueueExecutor(ports)._eject(action, record)
    assert line.startswith("ejected; its hand-back is held: ") and reason in line, line
    assert messenger.dispatched == [] and _handbacks(tmp_path) == []


# ------------------------------------------------- per repo (R1, R6)


def _driver_over(tmp_path: Path, roots: dict[str, Path]) -> Any:
    """A driver whose clone of each repo is *roots*' (only its path is read here)."""
    state = tmp_path / "state"
    state.mkdir()
    driver = make_driver(
        triage_batch_cmd._scope(next(iter(roots)), None), state, named=None,
        checkouts=dict(roots), max_inflight=1, yes=True,
    )  # fmt: skip
    driver._checkouts.update({repo: SimpleNamespace(path=root) for repo, root in roots.items()})
    return driver


def test_each_repo_of_one_driver_hands_back_with_its_own_policy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two repos of one pass, `tests: ci` with a tier and no `tests` key, get different text;
    a third whose policy cannot be read is held alone."""
    from fr.triage.batch_drive_types import Action
    from fr.triage.model import Batch

    roots = {}
    for name, body in (("o/tier", CI_TIER), ("o/plain", None), ("o/unread", UNREAD)):
        root = tmp_path / name.replace("/", "-")
        root.mkdir()
        _git(root, "init", "-q", "-b", "main")
        _policy(root, body)
        roots[name] = root
    driver = _driver_over(tmp_path, roots)
    sent: dict[str, str] = {}
    events: list[Any] = []
    monkeypatch.setattr(driver, "_append", lambda judgements, facts, b, event: events.append(event))
    batch = Batch.model_validate({"id": "b1", "title": "t", "ids": ["x#1"]})
    action = Action("warn", "b1", "PR #1 CI failing at h: test", pr=1, head="h", red=True,
                    checks=("test",))  # fmt: skip
    facts = World().facts()

    lines, held = {}, {}
    for repo in roots:
        runner = SimpleNamespace(message=lambda target, text, repo=repo: sent.update({repo: text}))
        target = SimpleNamespace(id=f"{repo}/run/batch-b1")
        try:
            lines[repo] = driver._red_hand_back(
                action, facts, None, batch, repo, "fake", target, runner
            )
        except PolicyUnreadError as exc:
            held[repo] = exc.reason

    assert f"`{TIER_COMMAND}`" in sent["o/tier"] and "fast tier" not in sent["o/plain"]
    assert sent["o/tier"] != sent["o/plain"] and "o/unread" not in sent
    assert list(held) == ["o/unread"] and REFUSED in held["o/unread"]
    assert [lines[r][1] for r in ("o/tier", "o/plain")] == [True, True] and len(events) == 2
    # p1-r4: the next paced pass reads the held repo again, and only that one
    assert driver._queue_again == {"o/unread"}
    # l-errors-r4: the driver's pages say why, until a read succeeds
    assert list(driver._told.policy_unread) == ["o/unread"]
    assert REFUSED in driver._told.policy_unread["o/unread"]
    _policy(roots["o/unread"], CI_ONLY)
    assert driver._suite_policy("o/unread") is not None and driver._told.policy_unread == {}
