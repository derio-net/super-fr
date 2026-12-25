"""Trials ahead of the build through `fr triage batch drive` itself (spec
2026-11-29-queue-overlap-authority R5-R8, Test Plan rows queue-trial-handback).

The forge is the drive tests' in-memory `World`, its PR heads read from a real bare origin
(`test_queue_drive_cmd`'s `Origin` and `QueueWorld`), the clone a real `gitseam.Checkout`
and the runner a messenger that records each hand-back. The queue lands by push with
method `merge`, one slot deep, and its combinations never turn green (no check reports),
so the window stands and the passes after the build plan trials.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fr.commands import triage_batch_cmd
from fr.triage import ci_none, queue_exec, queue_trial
from fr.triage.model import ConflictEvent, QueueBuiltEvent, load_judgements
from fr.triage.queue_exec import slot_ref

from tests.integration.test_queue_drive_cmd import Origin, QueueCheckout, QueueWorld
from tests.unit.test_triage_batch_drive_cmd import (  # noqa: F401 - fixtures
    REPO,
    MessengerRunner,
    _batch,
    _dispatch_event,
    _lines,
    _sandbox,
    _state,
    world_fixture,
)

FILES = {"b1": {"a.txt": "b1\n"}, "b2": {"b2.txt": "b2\n"}, "b3": {"a.txt": "b3\n"}}


@pytest.fixture(autouse=True)
def _no_read_back_pause(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(queue_exec, "read_back_pause", lambda seconds: None)


@pytest.fixture(name="trial")
def trial_fixture(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> tuple[Origin, QueueWorld, MessengerRunner]:
    """b1 and b3 both change a.txt and conflict; b2 changes only b2.txt."""
    config = {"queue": {"ci": "push", "depth": 1}}
    origin = Origin(tmp_path, config)
    qw = QueueWorld(origin)
    qw.config = config
    monkeypatch.setattr(triage_batch_cmd, "make_client", lambda url: qw)

    def recollect(scope: Any, target: Path, **_: Any) -> None:
        (target / "facts.json").write_text(json.dumps(qw.facts().to_json()), "utf-8")

    monkeypatch.setattr(triage_batch_cmd, "recollect", recollect)
    monkeypatch.setattr(ci_none, "ci_is_none", lambda path: False)
    checkout = QueueCheckout(origin.clone)
    monkeypatch.setattr(triage_batch_cmd, "make_checkout", lambda path: checkout)
    runner = MessengerRunner()
    monkeypatch.setattr(triage_batch_cmd, "load_runner", lambda name: runner)
    for n, bid in ((1, "b1"), (2, "b2"), (3, "b3")):
        qw.issues[n] = "open"
        head = origin.branch(f"feat/batch-{bid}", FILES[bid])
        qw.pr(100 + n, f"feat/batch-{bid}", [n], head_oid=head, files=sorted(FILES[bid]))
        runner.status[f"{REPO}/run/batch-{bid}"] = "idle"
    _state(tmp_path, qw, *(_batch(bid, n, events=_dispatch_event(bid))
                           for n, bid in ((1, "b1"), (2, "b2"), (3, "b3"))))  # fmt: skip
    return origin, qw, runner


class _StopError(Exception):
    pass


def _loop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, passes: int,
    between: Callable[[int], None] | None = None,
) -> str:  # fmt: skip
    """One `fr triage batch drive --yes` that runs *passes* passes in ONE process, calling
    *between* with the number of the pass just done; its whole output."""
    from fr.cli import app
    from typer.testing import CliRunner

    done: list[float] = []

    def nap(seconds: float) -> None:
        done.append(seconds)
        if len(done) >= passes:
            raise _StopError
        if between is not None:
            between(len(done))

    monkeypatch.setattr(triage_batch_cmd, "_sleep", nap)
    argv = ["triage", "batch", "drive", "--yes", "--interval", "5", "--repo", REPO,
            "--dir", str(tmp_path)]  # fmt: skip
    result = CliRunner().invoke(app, argv)
    assert isinstance(result.exception, _StopError), result.output
    return result.output


def _slot(tmp_path: Path) -> str:
    (record,) = load_judgements(tmp_path / "judgements.yaml").queues
    built = [e for e in record.events if isinstance(e, QueueBuiltEvent)]
    return built[-1].sha


def _conflicts(tmp_path: Path, bid: str) -> list[ConflictEvent]:
    batch = next(b for b in load_judgements(tmp_path / "judgements.yaml").batches if b.id == bid)
    return [e for e in batch.events if isinstance(e, ConflictEvent)]


def test_a_trial_hands_back_a_conflicting_waiting_entry_before_its_build(
    tmp_path: Path, trial: tuple[Origin, QueueWorld, MessengerRunner],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    origin, qw, runner = trial
    out = _loop(tmp_path, monkeypatch, 5)
    slot = _slot(tmp_path)
    scope = load_judgements(tmp_path / "judgements.yaml").queues[0].scope
    (tried,) = _lines(out, "queue-trial")
    assert "b3" in tried and slot[:12] in tried and "conflicts in a.txt" in tried, out
    (eject,) = [line for line in _lines(out, "queue-eject") if "b3" in line]
    assert f"(found by a trial merge onto {slot[:12]} ahead of the build)" in eject, out
    lines = out.splitlines()
    assert lines.index(tried) < lines.index(eject)  # tried on one pass, used on a later one
    ((item, brief),) = runner.messages
    assert item == f"{REPO}/run/batch-b3"
    assert brief.startswith("Merge conflict on batch b3")  # HANDBACK_PREFIXES matches it
    assert slot in brief and f"fr-queue/{scope}/slot-1" in brief, brief
    (met,) = _conflicts(tmp_path, "b3")
    assert (met.onto, met.paths, met.delivered) == (slot, ["a.txt"], "session")
    assert origin.sha(slot_ref(scope, 1)) == slot  # a trial pushes nothing
    assert origin.sha("refs/heads/main") != slot  # nothing landed: b1's slot still pending
    # a word, not a substring: a trial line carries a hex sha, which may hold "b2" by chance
    assert not any(re.search(r"\bb2\b", line) for line in _lines(out, "queue-trial")), out


def test_a_target_that_moved_between_the_trial_and_its_use_is_trialled_again(
    tmp_path: Path, trial: tuple[Origin, QueueWorld, MessengerRunner],
    monkeypatch: pytest.MonkeyPatch,
) -> None:  # fmt: skip
    origin, qw, runner = trial
    onto: list[str] = []  # the target of each trial merge git ran
    real = queue_trial.trial_conflicts

    def spy(checkout: Any, main: str, *a: Any, **kw: Any) -> list[str]:
        onto.append(main)
        return real(checkout, main, *a, **kw)

    monkeypatch.setattr(queue_trial, "trial_conflicts", spy)

    def between(n: int) -> None:
        if len(onto) == 1 and origin.sha("refs/heads/main") == first_main:
            origin.configure(qw.config | {"pr_authors": []})  # main moves under the queue

    first_main = origin.sha("refs/heads/main")
    out = _loop(tmp_path, monkeypatch, 8, between)
    new = _slot(tmp_path)
    assert len(onto) == 2 and onto[1] == new != onto[0], (onto, out)  # tried again, once
    ejects = [line for line in _lines(out, "queue-eject") if "b3" in line]
    assert len(ejects) == 1 and new[:12] in ejects[0] and onto[0][:12] not in ejects[0], out
    (met,) = _conflicts(tmp_path, "b3")
    assert met.onto == new


def test_a_driver_that_runs_one_pass_per_process_trials_once_and_uses_the_result(
    tmp_path: Path, trial: tuple[Origin, QueueWorld, MessengerRunner],
) -> None:  # fmt: skip
    """gates-and-queue R34 (replacing review p2-r3's "no trial port"): a trial's result is a
    `queue_trial` event of the queue record, so a driver that runs one pass per process
    (`--once --yes` here; the cloud `drive pass` likewise) runs each trial once and the next
    process ejects on it, as the long-lived driver does."""
    from fr.cli import app
    from typer.testing import CliRunner

    _, _, runner = trial
    argv = ["triage", "batch", "drive", "--once", "--yes", "--single-pass", "--repo", REPO,
            "--dir", str(tmp_path)]  # fmt: skip
    out = "".join(CliRunner().invoke(app, argv).output for _ in range(5))
    (tried,) = _lines(out, "queue-trial")
    assert "b3" in tried and "conflicts in a.txt" in tried, out
    (eject,) = [line for line in _lines(out, "queue-eject") if "b3" in line]
    assert "found by a trial merge" in eject, out
    ((item, _brief),) = runner.messages
    assert item == f"{REPO}/run/batch-b3"
    (record,) = load_judgements(tmp_path / "judgements.yaml").queues
    assert [e.kind for e in record.events].count("queue_trial") == 1
