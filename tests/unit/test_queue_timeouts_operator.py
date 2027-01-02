"""The operator's side of an infrastructure hold (spec 2026-12-batch-ci-reliability R13-R15):
the state `infrastructure hold: …` naming the run, the jobs, the attempts and the next action,
on the driver's line, the board, `fr triage queue list` and the PR's queue comment; one Need
per hold; and `fr triage queue retry`, which lifts holds as it lifts halts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from fr.cli import app
from fr.commands.triage_cmd import _scope
from fr.triage.model import QueueRetryEvent, load_judgements
from fr.triage.queue_comment import entry_comments
from fr.triage.readiness import in_queue_order
from fr.triage.scope_config import scope_id
from fr.triage.wave_queue import plan_queue, queue_line, queue_view, replay, state_kind, states
from typer.testing import CliRunner

from tests.unit.test_queue_timeouts_replay import _end, _open, release_timeout, timeout
from tests.unit.test_wave_queue_planner import GREEN, REPO, _abc, _built, _live, _record
from tests.unit.triage_writer import confirm_writer

LATER = "2026-11-20T10:30:00Z"
HELD = (_open("a", "b"), _built(1, "s1", "a"), _built(2, "s2", "b", parent="s1"),
        timeout("b", 7, 1, sha="s2"), timeout("b", 7, 2, sha="s2"),
        timeout("b", 7, 3, sha="s2", held=True, at=LATER), _end(at=LATER))  # fmt: skip
STATE = (f"infrastructure hold: run 7 timed out (test (3)) in 3 attempts; next: read those jobs' "
         f"logs, then `fr triage queue retry {REPO} --yes`, or push a new head")  # fmt: skip


def test_a_hold_names_the_failed_checks_it_excused_cleaned_wherever_it_is_shown() -> None:
    """l-security-r2: a failed required check that started after the cut-off jobs ended is
    excused as their gate; nothing in the checks tells a late ordinary job from one, so the
    hold names every check it excused beside the timed-out jobs, as the forge named them,
    cleaned, with the advice to read their logs."""
    held = {**HELD[5], "excused": ["ci-ok", "test (5)\x1b[31m\nhidden"]}
    events = (*HELD[:5], held, HELD[6])
    qs = _abc(*events)
    plan = plan_queue(qs)
    said = "also failed: ci-ok, test (5)"
    advice = "read those jobs' logs and the logs of what also failed"
    got = states(qs)["b"]
    assert said in got and advice in got and "\x1b" not in got and "\nhidden" not in got
    (need,) = [a for a in plan.actions if a.kind == "queue-need"]
    assert said in need.detail and advice in need.detail
    (comment,) = entry_comments(plan, _record(*events, wave=None), {"b": 101})
    assert said in comment.body and "\x1b" not in comment.body
    assert said in queue_line(plan, qs=qs)


def test_a_held_entry_has_its_own_state_naming_run_jobs_attempts_and_next_action() -> None:
    qs = _abc(*HELD)
    got = states(qs)["b"]
    assert got == STATE and state_kind(got) == "infrastructure hold"
    assert f"b {STATE}" in queue_line(plan_queue(qs), qs=qs)  # the driver's line


def test_the_board_shows_it_from_the_record_alone() -> None:
    """The board plans with no slot read: the state and the Need come from the events."""
    plan = plan_queue(_abc(*HELD))
    assert ("b", STATE) in plan.view.entries if plan.view else False
    alone = queue_view(plan, _record(*HELD, wave=None))  # no snapshot: the record alone
    assert ("b", STATE) in alone.entries


def test_a_new_head_lifts_its_own_hold() -> None:
    qs = _abc(*HELD, live={**_abc().live, "b": _live(101, "head-b2")})
    assert states(qs)["b"] == "ready"
    assert not [a for a in plan_queue(qs).actions if a.kind == "queue-need"]


def test_the_pass_that_holds_shows_the_state_at_once() -> None:
    from tests.unit.test_queue_timeouts_plan import _timed_out

    plan = plan_queue(_abc(*HELD[:5], slots={"s1": GREEN, "s2": _timed_out(3)}))
    assert "queue-timeout-hold" in [a.kind for a in plan.actions]
    assert dict(plan.view.entries if plan.view else ())["b"] == STATE


def test_one_need_per_hold_says_a_hanging_change_looks_the_same() -> None:
    plan = plan_queue(_abc(*HELD))
    (need,) = [a for a in plan.actions if a.kind == "queue-need"]
    assert need.entries == ("b",) and "PR #101" in need.detail and STATE in need.detail
    assert "hang" in need.detail and "keeps its approval" in need.detail


def test_forge_text_in_the_state_is_cleaned() -> None:
    dirty = {**HELD[5], "runs": [{"run": 7, "attempt": 3, "jobs": ["test (3)\x1b[31m\nx"]}]}
    got = states(_abc(*HELD[:5], dirty, HELD[6]))["b"]
    assert "\x1b" not in got and "\n" not in got and "test (3)" in got


def test_the_pr_comment_carries_the_state() -> None:
    qs = _abc(*HELD)
    plan = plan_queue(qs)
    (got,) = [c for c in entry_comments(plan, _record(*HELD, wave=None), {"b": 101})]
    assert STATE in got.body


def test_the_readiness_verdict_says_why_it_is_not_queued() -> None:
    from fr.triage.readiness import batch_readiness

    qs = _abc(*HELD)
    batch = next(b for b in qs.batches if b.id == "b")
    r = in_queue_order(batch_readiness(batch, qs), "b", plan_queue(qs).entries, qs)
    assert r.kind == "not-queued" and "timed out" in r.reason and "queue retry" in r.reason


def test_a_held_release_is_on_the_queue_line() -> None:
    from tests.unit.test_queue_timeouts_plan import TRAIN

    held = (release_timeout(9, 3, held=True), _end())
    qs = _abc(*held, config=TRAIN, stages=dict.fromkeys("abc", "merged"), live={})
    line = queue_line(plan_queue(qs), qs=qs)
    assert "release 9.6.0 infrastructure hold: run 9 timed out (test (4))" in line
    assert "or once main moves" in line and "new head" not in line  # p3-r5: no head to push


def test_a_hold_of_a_rerun_never_started_says_so_with_the_forges_refusal() -> None:
    """p3-r5: the operator is told to fix what stops the re-run, not to read test logs."""
    refused = "HTTP 403: Resource not accessible by integration\x1b[31m"
    unstarted = timeout("b", 7, 1, sha="s2", held=True, cause="unstarted", refused=refused)
    got = states(_abc(*HELD[:3], timeout("b", 7, 1, sha="s2"), unstarted, HELD[6]))["b"]
    assert got.startswith("infrastructure hold: run 7 timed out (test (3)) in 1 attempt, and "
                          "its re-run did not start (HTTP 403: Resource not accessible by "
                          "integration")  # fmt: skip
    assert "fix what stops the re-run" in got and "\x1b" not in got
    assert "read those jobs' logs" not in got
    assert "also failed" not in got  # it excused nothing


def test_a_hold_of_a_rerun_never_started_names_what_it_excused_too() -> None:
    """l-tests-r10: every hold names the failed checks it excused, one whose re-run never
    started included, with the advice to read their logs before fixing the re-run."""
    unstarted = timeout("b", 7, 1, sha="s2", held=True, cause="unstarted", refused="HTTP 403")
    held = {**unstarted, "excused": ["ci-ok", "test (5)\x1b[31m"]}
    events = (*HELD[:3], timeout("b", 7, 1, sha="s2"), held, HELD[6])
    qs = _abc(*events)
    got = states(qs)["b"]
    assert "its re-run did not start (HTTP 403); also failed: ci-ok, test (5)" in got
    assert "next: read the logs of what also failed, then fix what stops the re-run" in got
    assert "\x1b" not in got
    (need,) = [a for a in plan_queue(qs).actions if a.kind == "queue-need"]
    assert "also failed: ci-ok, test (5)" in need.detail


def test_queue_list_prints_the_hold(monkeypatch: Any, tmp_path: Path) -> None:
    """`fr triage queue list` prints what the board prints, from the facts and the record."""
    from fr.triage.model import CursorPosition

    from tests.unit import test_triage_queue_cmd as cmd

    monkeypatch.setattr(cmd.triage_queue_cmd, "local_ci_none", lambda facts: (frozenset(), []))
    done = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
    linked = [cmd._pr(17, "feat/batch-a", cursor=done, cursor_read="read")]
    cmd._state(tmp_path, linked=linked)
    path = tmp_path / "judgements.yaml"
    doc = yaml.safe_load(path.read_text("utf-8"))
    spent = [timeout("a", 7, n, head="h" * 40, held=n == 3) for n in (1, 2, 3)]
    doc |= {"schema": 22, "queues": [{"repo": REPO, "scope": cmd._sid(), "base": "m0" * 20,
                                      "events": spent}]}  # fmt: skip
    path.write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
    (tmp_path / "facts.json").write_text(json.dumps({**cmd._facts(linked).to_json(), "config": {
        REPO: {"queue": {"ci": "push"}}}}), "utf-8")  # fmt: skip

    code, out = cmd._run(monkeypatch, tmp_path, cmd.FakeClient(), "list")

    assert code == 0, out
    assert "a infrastructure hold: run 7 timed out (test (3)) in 3 attempts; next:" in out


# ------------------------------------------------------------------ fr triage queue retry

FACTS_SCOPE = "derio-net--super-fr"
HALT = {"kind": "queue_halt", "at": "2026-11-20T11:00:00Z", "state": "held",
        "detail": "GH013 push refused", "land": "push", "main": "m0" * 20}  # fmt: skip


def _state(tmp_path: Path, *records: list[dict[str, Any]]) -> Path:
    from fr.triage.model import Facts

    sid = scope_id(_scope(REPO, None))
    doc: dict[str, Any] = {
        "schema": 22, "tiers": [{"n": 1, "title": "Now"}], "issues": {},
        "queues": [{"repo": repo, "scope": sid, "base": "m0" * 20, "events": events}
                   for repo, events in zip((REPO, "derio-net/other"), records, strict=False)],
    }  # fmt: skip
    (tmp_path / "judgements.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), "utf-8")
    facts = Facts(viewer="operator", schema=3, scope=FACTS_SCOPE, kind="repo",
                  collected_at="2026-11-20T12:00:00+00:00", repos=[REPO], issues=[], prs=[],
                  config={})  # fmt: skip
    (tmp_path / "facts.json").write_text(json.dumps(facts.to_json()), "utf-8")
    return confirm_writer(tmp_path, REPO)


def _run(tmp_path: Path, *args: str) -> tuple[int, str]:
    result = CliRunner().invoke(
        app, ["triage", "queue", *args, "--repo", REPO, "--dir", str(tmp_path)]
    )
    return result.exit_code, " ".join(result.output.split())


def test_retry_previews_the_holds_it_lifts_and_writes_only_with_yes(tmp_path: Path) -> None:
    _state(tmp_path, list(HELD))
    path = tmp_path / "judgements.yaml"
    before = path.read_bytes()
    code, out = _run(tmp_path, "retry", REPO)
    assert code == 0, out
    assert "infrastructure hold on b" in out and "run 7" in out and "nothing written" in out
    assert f"every timeout count of {REPO}'s queue starts again" in out  # p3-r6
    assert path.read_bytes() == before
    code, out = _run(tmp_path, "retry", REPO, "--yes")
    assert code == 0 and "retried 1" in out, out
    record = load_judgements(path).queues[-1]
    assert isinstance(record.events[-1], QueueRetryEvent)
    assert replay(record).timeouts.held == {}
    code, out = _run(tmp_path, "retry", REPO, "--yes")  # nothing held any more
    assert code == 1 and "no halted merge queue and no infrastructure hold" in out, out


def test_retry_lifts_a_held_release_and_a_halt_together(tmp_path: Path) -> None:
    _state(tmp_path, [release_timeout(9, 3, held=True), _end(), HALT])
    code, out = _run(tmp_path, "retry", REPO)
    assert code == 0 and "release 9.6.0" in out and "GH013" in out, out
    code, out = _run(tmp_path, "retry", REPO, "--yes")
    assert code == 0 and "retried 1" in out, out


def test_retry_of_every_repo_lifts_each(tmp_path: Path) -> None:
    other = [timeout("x", 3, 3, held=True)]
    _state(tmp_path, list(HELD), other)
    code, out = _run(tmp_path, "retry")
    assert code == 0 and "infrastructure hold on b" in out and "infrastructure hold on x" in out
    code, out = _run(tmp_path, "retry", "--yes")
    assert code == 0 and "retried 2" in out, out


def _operator_hold(head: str) -> dict[str, Any]:
    return {**timeout("x", 7, 3, held=True), "entry": {"pr": 7, "kind": "operator"},
            "head": head}  # fmt: skip


def _with_pr(tmp_path: Path, head: str, state: str = "OPEN") -> None:
    """The facts read PR #7 at *head*, in *state*."""
    from tests.unit.test_triage_queue_cmd import _facts, _pr

    pr = _pr(7, "fix/seven").model_copy(update={"head_oid": head, "state": state})
    facts = _facts().model_copy(update={"prs": [pr]})
    (tmp_path / "facts.json").write_text(json.dumps(facts.to_json()), "utf-8")


def test_retry_lists_only_holds_that_stand(tmp_path: Path) -> None:
    """p3-r6: a PR hold at a head the facts no longer give, and a release hold on a `main` the
    queue has moved from, stand no more: nothing to retry. A hold whose PR head cannot be read
    is listed."""
    moved = {"kind": "train_open", "at": "2026-11-20T11:30:00Z", "base": "m2" * 20,
             "members": [{"batch": "c"}]}  # fmt: skip
    _state(tmp_path, [_operator_hold("old" * 13 + "d"), release_timeout(9, 3, held=True), _end(),
                      moved])  # fmt: skip
    _with_pr(tmp_path, "new" * 13 + "w")
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _run(tmp_path, "retry", "--yes")
    assert code == 1 and "no halted merge queue and no infrastructure hold" in out, out
    assert (tmp_path / "judgements.yaml").read_bytes() == before
    _state(tmp_path, [_operator_hold("h" * 40)])
    _with_pr(tmp_path, "h" * 40)
    code, out = _run(tmp_path, "retry")
    assert code == 0 and "infrastructure hold on operator#7" in out, out
    _state(tmp_path, [_operator_hold("h" * 40)])  # facts list no PR #7: its head is unread
    code, out = _run(tmp_path, "retry")
    assert code == 0 and "infrastructure hold on operator#7" in out, out
    _state(tmp_path, [_operator_hold("h" * 40)])
    _with_pr(tmp_path, "")  # listed, but its head cannot be read
    code, out = _run(tmp_path, "retry")
    assert code == 0 and "infrastructure hold on operator#7" in out, out


@pytest.mark.parametrize("state", ["CLOSED", "MERGED"])
def test_a_hold_on_a_pr_that_is_no_longer_open_does_not_stand(tmp_path: Path, state: str) -> None:
    """p3-r6: a closed or merged PR has no standing hold, at whatever head the facts give it;
    with nothing else held or halted the verb refuses and writes nothing."""
    for head in ("h" * 40, ""):
        _state(tmp_path, [_operator_hold("h" * 40)])
        _with_pr(tmp_path, head, state)
        before = (tmp_path / "judgements.yaml").read_bytes()
        code, out = _run(tmp_path, "retry", "--yes")
        assert code == 1 and "no halted merge queue and no infrastructure hold" in out, out
        assert (tmp_path / "judgements.yaml").read_bytes() == before


def test_the_attempts_a_hold_reports_are_the_ci_runs_that_timed_out_across_a_rebuild() -> None:
    """p3-r9: two retries, the second on a rebuilt candidate (a new run, attempt 1), then the
    hold of a third timeout: three CI runs timed out, wherever the hold is said."""
    rebuilt = _built(2, "s2b", "b", parent="s1", at=LATER)
    events = (*HELD[:3], timeout("b", 7, 1, sha="s2"), rebuilt,
              timeout("b", 8, 1, sha="s2b", at=LATER),
              timeout("b", 9, 1, sha="s2b", held=True, at=LATER), _end(at=LATER))  # fmt: skip
    qs = _abc(*events)
    plan = plan_queue(qs)
    assert "in 3 attempts" in states(qs)["b"]
    (need,) = [a for a in plan.actions if a.kind == "queue-need"]
    assert "in 3 attempts" in need.detail
    (got,) = entry_comments(plan, _record(*events, wave=None), {"b": 101})
    assert "in 3 attempts" in got.body
    from fr.triage.readiness import batch_readiness

    batch = next(b for b in qs.batches if b.id == "b")
    r = in_queue_order(batch_readiness(batch, qs), "b", plan.entries, qs)
    assert "in 3 attempts" in r.reason


@pytest.mark.parametrize("events", [[], [timeout("b", 7, 1)]])
def test_retry_refuses_with_neither_a_halt_nor_a_hold(
    tmp_path: Path, events: list[dict[str, Any]]
) -> None:
    _state(tmp_path, [_open("b"), *events])
    before = (tmp_path / "judgements.yaml").read_bytes()
    code, out = _run(tmp_path, "retry", "--yes")
    assert code == 1 and "no halted merge queue and no infrastructure hold" in out, out
    assert (tmp_path / "judgements.yaml").read_bytes() == before
