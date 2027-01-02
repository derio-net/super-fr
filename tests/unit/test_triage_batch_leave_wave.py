"""What replaced `fr triage batch defer`, `requeue` and `queue-retry` (spec
2026-12-09-gates-and-queue R28): the first two are gone and say so in one line, the last is
`fr triage queue retry` (wave-merge-queue R28), and the old events still load. Every state
directory is tmp_path; no forge is touched."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands.triage_cmd import _scope
from fr.triage.model import Facts, Issue, QueueRetryEvent, load_judgements
from fr.triage.scope_config import scope_id
from fr.triage.wave_queue import halted_queue
from typer.testing import CliRunner

from tests.unit.triage_writer import confirm_writer

REPO = "derio-net/super-fr"
FACTS_SCOPE = "derio-net--super-fr"

QUEUE_OPEN = {"repo": REPO, "wave": 2, "base": "b" * 40,
              "events": [{"kind": "queue_open", "at": "2026-11-20T10:00:00Z"}]}  # fmt: skip
HALT = {"kind": "queue_halt", "at": "2026-11-20T10:05:00Z", "state": "held",
        "detail": "GH013 push refused", "land": "push", "main": "b" * 40}  # fmt: skip


def _facts() -> Facts:
    return Facts(
        viewer="operator", schema=3, scope=FACTS_SCOPE, kind="repo",
        collected_at="2026-11-20T12:00:00+00:00", repos=[REPO],
        issues=[Issue(repo=REPO, number=n, title=f"issue {n}", state="open",
                      url=f"https://github.com/{REPO}/issues/{n}", author_association="OWNER")
                for n in (1, 2)],
        prs=[], config={},
    )  # fmt: skip


def _state(tmp_path: Path, queues: list[dict[str, Any]] | None = None) -> Path:
    doc: dict[str, Any] = {
        "schema": 13,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {"super-fr#1": {"tier": 1}, "super-fr#2": {"tier": 1}},
        "batches": [
            {"id": "a", "title": "A", "ids": ["super-fr#1"], "wave": 1,
             "events": [{"kind": "dispatch", "at": "2026-11-20T09:00:00Z", "runner": "fake",
                         "handle": "h", "branch": "feat/batch-a"}]},
            {"id": "m", "title": "M", "ids": ["super-fr#2"], "wave": 2,
             "events": [{"kind": "dispatch", "at": "2026-11-20T09:00:00Z", "runner": "fake",
                         "handle": "h", "branch": "feat/batch-m"},
                        {"kind": "cancel", "at": "2026-11-20T09:30:00Z", "reason": "x"}]},
        ],
    }  # fmt: skip
    if queues:  # this host's id for the scope, read when the test runs (the suite fakes it)
        doc["queues"] = [{**q, "scope": scope_id(_scope(REPO, None))} for q in queues]
    (tmp_path / "judgements.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
    (tmp_path / "facts.json").write_text(json.dumps(_facts().to_json()), "utf-8")
    return confirm_writer(tmp_path, REPO)


def _run(tmp_path: Path, *args: str, group: str = "batch") -> tuple[int, str]:
    result = CliRunner().invoke(
        app, ["triage", group, *args, "--repo", REPO, "--dir", str(tmp_path)]
    )
    return result.exit_code, " ".join(result.output.split())


def _batch(tmp_path: Path, bid: str) -> Any:
    return next(b for b in load_judgements(tmp_path / "judgements.yaml").batches if b.id == bid)


# ------------------------------------------------------------------ the removed verbs


def test_defer_and_requeue_are_gone_and_say_what_replaces_them(tmp_path: Path) -> None:
    _state(tmp_path)
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _run(tmp_path, "defer", "a")
    assert code == 2 and "fr triage batch cancel" in out and "no waves" in out, out
    code, out = _run(tmp_path, "requeue", "a", "--wave", "3")
    assert code == 2 and "one queue" in out, out
    code, out = _run(tmp_path, "queue-retry", REPO, "--yes")
    assert code == 2 and "fr triage queue retry" in out, out
    assert (tmp_path / "judgements.yaml").read_bytes() == before  # nothing written


def test_old_deferred_and_requeued_events_still_load(tmp_path: Path) -> None:
    _state(tmp_path)
    path = tmp_path / "judgements.yaml"
    doc = yaml.safe_load(path.read_text("utf-8"))
    doc["batches"][0]["events"] += [
        {"kind": "deferred", "at": "2026-11-20T09:10:00Z", "wave": 1},
        {"kind": "requeued", "at": "2026-11-20T09:20:00Z", "wave": 3},
    ]
    path.write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
    assert [e.kind for e in _batch(tmp_path, "a").events][-2:] == ["deferred", "requeued"]
    assert _batch(tmp_path, "a").wave == 1  # the wave it was planned in: they move nothing


# ------------------------------------------------------------------ queue retry


def test_queue_retry_prints_the_plan_and_writes_only_with_yes(tmp_path: Path) -> None:
    record = {**QUEUE_OPEN, "events": [*QUEUE_OPEN["events"], HALT]}
    _state(tmp_path, [record])
    code, out = _run(tmp_path, "retry", REPO, group="queue")
    assert code == 0 and "GH013 push refused" in out and "nothing written" in out, out
    assert halted_queue(load_judgements(tmp_path / "judgements.yaml").queues[-1]) is not None
    code, out = _run(tmp_path, "retry", REPO, "--yes", group="queue")
    assert code == 0 and "retried 1" in out
    queues = load_judgements(tmp_path / "judgements.yaml").queues
    assert isinstance(queues[-1].events[-1], QueueRetryEvent)
    assert halted_queue(queues[-1]) is None
    code, out = _run(tmp_path, "retry", REPO, "--yes", group="queue")  # nothing halted any more
    assert code == 1 and "no halted merge queue" in out


def test_queue_retry_without_a_halted_queue_refuses(tmp_path: Path) -> None:
    _state(tmp_path, [QUEUE_OPEN])
    code, out = _run(tmp_path, "retry", "--yes", group="queue")
    assert code == 1 and "no halted merge queue" in out


def test_an_old_hold_write_halt_is_nothing_to_retry(tmp_path: Path) -> None:
    """An older fr's halt for a refused hold write stops nothing now (no hold exists)."""
    held = {**HALT, "detail": "hold write refused: the open hold: denied"}
    _state(tmp_path, [{**QUEUE_OPEN, "events": [*QUEUE_OPEN["events"], held]}])
    code, out = _run(tmp_path, "retry", "--yes", group="queue")
    assert code == 1 and "no halted merge queue" in out


def test_a_halt_an_older_fr_drained_since_is_nothing_to_retry(tmp_path: Path) -> None:
    """p4-r7: the drain rule of `wave_queue.current_record` holds for retry too: a record an
    older fr drained after an unretried halt is no queue, so retry refuses by name and never
    raises from the writer."""
    drain = {"kind": "queue_drain", "at": "2026-11-20T10:10:00Z"}
    _state(tmp_path, [{**QUEUE_OPEN, "events": [*QUEUE_OPEN["events"], HALT, drain]}])
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _run(tmp_path, "retry", "--yes", group="queue")
    assert code == 1 and "no halted merge queue" in out, out
    assert "Traceback" not in out
    assert (tmp_path / "judgements.yaml").read_bytes() == before


def test_a_retry_the_writer_refuses_is_a_named_refusal(tmp_path: Path, monkeypatch: Any) -> None:
    """p4-r7: a writer that cannot append (another writer drained or moved the record
    meanwhile) is a refusal naming why, never a traceback."""
    from fr.triage import queue_record
    from fr.triage.errors import TriageError

    _state(tmp_path, [{**QUEUE_OPEN, "events": [*QUEUE_OPEN["events"], HALT]}])

    def refusing(*_a: Any, **_k: Any) -> Any:
        def write(*_e: Any, **_kw: Any) -> None:
            raise TriageError("no queue record of x in scope y to append to")

        return write

    monkeypatch.setattr(queue_record, "queue_writer", refusing)
    code, out = _run(tmp_path, "retry", "--yes", group="queue")
    assert code == 2 and "no queue record" in out, out


# ------------------------------------------------ queue release (gates-and-queue R52, R53)

BLOCKED = {"kind": "release_blocked", "at": "2026-11-20T11:00:00Z", "version": "9.6.0",
           "checks": ["test"]}  # fmt: skip


def _retired(tmp_path: Path) -> None:
    facts = _facts().to_json()
    facts["config"] = {REPO: {"queue": {"release": "workflow"}}}
    (tmp_path / "facts.json").write_text(json.dumps(facts))


@pytest.mark.parametrize(
    "request_args", [("release", "--version", "10.0.0"), ("release", "--retry"), ("retry",)]
)
def test_retired_workflow_records_no_new_request(
    tmp_path: Path, request_args: tuple[str, ...]
) -> None:
    _state(tmp_path, [{"repo": REPO, "base": "b" * 40, "events": [HALT, BLOCKED]}])
    _retired(tmp_path)
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text().replace("schema: 13", "schema: 17", 1))
    before = path.read_bytes()
    for flags in ((), ("--yes",)):
        code, out = _run(tmp_path, *request_args, *flags, group="queue")
        assert code == 2 and "release: workflow" in out, out
        assert path.read_bytes() == before


def test_queue_release_retry_lifts_a_blocked_release_only_with_yes(tmp_path: Path) -> None:
    from fr.triage.wave_queue import replay

    _state(tmp_path, [{"repo": REPO, "base": "b" * 40, "events": [BLOCKED]}])
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text().replace("schema: 13", "schema: 17", 1))
    code, out = _run(tmp_path, "release", REPO, "--retry", group="queue")
    assert code == 0 and "9.6.0" in out and "nothing written" in out, out
    code, out = _run(tmp_path, "release", REPO, "--retry", "--yes", group="queue")
    assert code == 0, out
    rep = replay(load_judgements(tmp_path / "judgements.yaml").queues[-1])
    assert rep.blocked is None
    code, out = _run(tmp_path, "release", REPO, "--retry", "--yes", group="queue")
    assert code == 1 and "not blocked" in out


def test_queue_release_version_asks_for_a_release_only_train(tmp_path: Path) -> None:
    from fr.triage.wave_queue import replay

    _state(tmp_path, [QUEUE_OPEN])
    code, out = _run(tmp_path, "release", "--version", "10.0.0", "--yes", group="queue")
    assert code == 0, out
    assert replay(load_judgements(tmp_path / "judgements.yaml").queues[-1]).asked == "10.0.0"


@pytest.mark.parametrize("args", [(), ("--retry", "--version", "1.0.0"), ("--version", "v1")])
def test_queue_release_needs_exactly_one_valid_request(
    tmp_path: Path, args: tuple[str, ...]
) -> None:
    _state(tmp_path, [QUEUE_OPEN])
    code, _ = _run(tmp_path, "release", *args, group="queue")
    assert code == 2


@pytest.mark.parametrize("retired", [False, True])
def test_queue_release_cancel_drops_a_pending_or_refused_ask(tmp_path: Path, retired: bool) -> None:
    """Review p10-r1: an asked release can be dropped; with no ask there is nothing to drop."""
    from fr.triage.wave_queue import replay

    asked = {"kind": "release_retry", "at": "2026-11-20T11:00:00Z", "version": "9.6.0"}
    _state(tmp_path, [{"repo": REPO, "base": "b" * 40, "events": [asked]}])
    if retired:
        _retired(tmp_path)
    path = tmp_path / "judgements.yaml"
    path.write_text(path.read_text().replace("schema: 13", "schema: 17", 1))
    code, out = _run(tmp_path, "release", REPO, "--cancel", "--yes", group="queue")
    assert code == 0, out
    assert replay(load_judgements(path).queues[-1]).asked is None
    code, out = _run(tmp_path, "release", REPO, "--cancel", "--yes", group="queue")
    assert code == 1 and "no asked release" in out
