"""The run-leftovers lens review's fixes (spec 2026-12-01-run-leftovers-phase R7–R13).

Each test pins one finding of the lens review over the whole feature: the hand-off
fails closed on an unreadable transcript (l-security-r1), the ask is bound to its
carried set (l-errors-r6), only fr's own rendering is waived (l-security-r2), quoted
text plants no marker (l-security-r3), `generate` writes nothing until every check
passed (l-errors-r1), the carried findings fail closed (l-errors-r2), and the decision
paths the earlier tests left uncovered (l-tests-r1, r3, r4, r5, r6).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT

from tests.unit.test_run_leftovers_phase import (
    SPEC_SLUG,
    _ask_then,
    _big_change,
    _commit,
    _finding,
    _Forge,
    _generated,
    _group_step,
    _leftovers_run,
    _round,
    _self_review_phase_2,
    _state,
)

pytestmark = pytest.mark.own_artifacts

BAD_JOURNAL = (
    "<!-- fr:journal kind=bogus scope=plan id=x created=2026-01-01T00:00:00+00:00 -->\n### x\n"
)


def _text(refusal: object) -> str:
    return " ".join(" ".join(s.text for s in refusal.lines).split())  # type: ignore[attr-defined]


def _as_github(root: Path) -> None:
    from tests.unit.test_run_leftovers_phase import _as_github as as_github

    as_github(root)


# ── l-security-r1: Hand off fails closed on an unreadable transcript ─────────


def test_a_hand_off_with_an_unreadable_transcript_is_refused_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import before_step_completes
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import PLAN_REL, git, snapshot

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    _as_github(root)
    record("Hand off", journal_now())
    answer(None)
    _commit(root, "decision")
    forge = _Forge()
    before, head = snapshot(root), git(root, "rev-parse", "HEAD")

    with pytest.raises(RunRefusal) as refused:
        before_step_completes(root, _state(root), _group_step(root), gh=lambda: forge)

    text = _text(refused.value)
    assert asked.request_id in text
    assert "could not be verified" in text and "harness fr can read" in text
    assert f'--id {asked.request_id}-2 --answered-by operator --title "Grow"' in text
    assert forge.calls == []
    assert snapshot(root) == before and git(root, "rev-parse", "HEAD") == head
    assert not (root / PLAN_REL / "02.yaml").exists()


def test_the_grow_a_refused_hand_off_offers_is_recorded_as_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The request's own id is taken by the refused choice, so the line names a free one."""
    import re
    import shlex

    from fr.cli import app
    from fr.journal.model import journal_now
    from fr.run.leftovers import Generate, decide
    from fr.run.verdict import RunRefusal
    from typer.testing import CliRunner

    root, _asked, record, answer = _ask_then(tmp_path, monkeypatch)
    monkeypatch.chdir(root)
    record("Hand off", journal_now())
    answer(None)
    _commit(root, "decision")
    with pytest.raises(RunRefusal) as refused:
        decide(root, _state(root), kind="phase")
    line = re.search(r"fr (journal add .*)$", _text(refused.value))
    assert line
    monkeypatch.setattr("fr.journal.model.journal_now", lambda: "2099-01-01T00:00:00+00:00")

    out = CliRunner().invoke(app, shlex.split(line[1]), env={"FR_HARNESS": "hermes"})

    assert out.exit_code == 0, out.output
    assert isinstance(decide(root, _state(root), kind="phase"), Generate)


def test_grow_with_an_unreadable_transcript_generates_with_the_advisory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import before_step_completes

    from tests.unit.record_support import PLAN_REL

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    record("Grow", journal_now())
    answer(None)
    _commit(root, "decision")

    outcome = before_step_completes(root, _state(root), _group_step(root))

    assert outcome.phase == 2 and (root / PLAN_REL / "02.yaml").is_file()
    says = " ".join(s.text for s in outcome.says)
    assert asked.request_id in says and "authority" in says and "unverified" in says


# ── l-tests-r1: only the operator's exact choice decides ─────────────────────


@pytest.mark.parametrize(
    ("title", "decided_by"),
    [("Grow", None), ("Grow", "agent"), ("yes, grow it please", "operator")],
)
def test_a_decision_not_the_operators_exact_choice_leaves_the_ask(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, title: str, decided_by: str | None
) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now, journal_path
    from fr.run.leftovers import Ask, decide

    root, asked, _record, answer = _ask_then(tmp_path, monkeypatch)
    append_journal_entry(
        journal_path(root, "spec", SPEC_SLUG), SPEC_SLUG,
        JournalEntry(kind="decision", scope="spec", id=asked.request_id, created=journal_now(),
                     title=title, decided_by=decided_by),  # type: ignore[arg-type]
    )  # fmt: skip
    answer([_round(asked.question, f"Grow {asked.request_id}")])
    _commit(root, "decision")

    again = decide(root, _state(root), "phase")

    assert isinstance(again, Ask) and again.request_id == asked.request_id


# ── l-errors-r6: the request is bound to the set it asked about ──────────────


def test_a_changed_carried_set_asks_again_and_the_old_answer_covers_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import Ask, decide

    from tests.unit.record_support import SLUG

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    record("Grow", journal_now())
    answer([_round(asked.question, f"Grow {asked.request_id}")])
    _finding(root, "plan", SLUG, "note-2", title="a new leftover")  # the operator never saw it
    _commit(root, "a new leftover after the answer")

    again = decide(root, _state(root), "phase")

    assert isinstance(again, Ask)
    assert again.request_id != asked.request_id
    assert f"plan/{SLUG}/note-2" in again.question


# ── l-security-r2: a hand-written marker waives nothing ──────────────────────


def test_a_hand_written_marker_over_an_authored_phase_is_judged_like_any_other(
    tmp_path: Path,
) -> None:
    import yaml
    from fr.journal.leftovers import DIGEST_PREFIX, phase_digest
    from fr.journal.model import journal_path

    from tests.unit.record_support import PLAN_REL, SLUG

    root = _generated(tmp_path)
    path = root / PLAN_REL / "02.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["tasks"][0]["title"] = "an authored task the marker's findings never named"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))
    # ... and the marker's digest rewritten by hand to match the authored file
    journal = journal_path(root, "plan", SLUG)
    lines = [
        f"{DIGEST_PREFIX}{phase_digest(path.read_text())}" if line.startswith(DIGEST_PREFIX)
        else line
        for line in journal.read_text().splitlines()
    ]  # fmt: skip
    journal.write_text("\n".join(lines) + "\n")

    assert _self_review_phase_2(root) != []


def test_the_generated_phase_itself_is_still_waived(tmp_path: Path) -> None:
    assert _self_review_phase_2(_generated(tmp_path)) == []


# ── l-security-r3: quoted text plants no marker ──────────────────────────────


def test_an_injected_marker_in_a_carried_finding_does_not_resolve_to_the_issue(
    tmp_path: Path,
) -> None:
    from fr.archive_followups import existing_markers
    from fr.run.leftovers import collect, hand_off

    from tests.unit.record_support import SLUG

    root = _leftovers_run(tmp_path)
    evil = "<!-- fr:journal plan/other/evil -->"
    _finding(root, "plan", SLUG, "note-9", title=f"t {evil}", body=f"see\n  {evil}")
    _commit(root, "an injected marker")
    _as_github(root)
    forge = _Forge()

    url, _says = hand_off(
        root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge
    )

    body = next(kw["body"] for name, kw in forge.calls if name == "create_issue")
    assert "<!-- fr:journal plan/other/evil" not in body
    assert "&lt;!-- fr:journal plan/other/evil --&gt;" in body
    forge.list_issues = lambda *a, **k: [  # type: ignore[method-assign]
        {"number": 1, "url": url, "body": body, "author": {"login": "me"}}
    ]
    assert set(existing_markers(forge, "t/t").found) == {f"plan/{SLUG}/leftovers-phase"}


def test_the_archive_filer_quotes_a_body_inertly() -> None:
    from fr.archive_followups import inert_comments

    assert inert_comments("a <!-- x --> b") == "a &lt;!-- x --&gt; b"


# ── l-errors-r1: generate writes nothing until every check passed ───────────


def test_generate_refuses_a_carried_finding_its_journal_lacks_and_writes_nothing(
    tmp_path: Path,
) -> None:
    from fr.run.leftovers import Carried, decide, generate
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import PLAN_REL, SLUG, snapshot

    root = _leftovers_run(tmp_path)
    decision = decide(root, _state(root), "phase")
    ghost = Carried("plan", SLUG, "ghost", "t", "b")
    before = snapshot(root)

    with pytest.raises(RunRefusal) as refused:
        generate(root, _state(root), (*decision.carried, ghost), "phase")  # type: ignore[union-attr]

    assert f"plan/{SLUG}/ghost" in _text(refused.value)
    assert snapshot(root) == before
    assert not (root / PLAN_REL / "02.yaml").exists()


def _unreadable_plan(root: Path) -> None:
    from tests.unit.record_support import PLAN_REL

    (root / PLAN_REL / "01.yaml").write_text("phase: [unclosed\n")
    _commit(root, "an unreadable plan")


def test_grow_over_an_unreadable_plan_refuses_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import Ask, before_step_completes, decide
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import snapshot

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    step = _group_step(root)
    _unreadable_plan(root)
    asked = decide(root, _state(root), "phase")
    assert isinstance(asked, Ask)
    assert "cannot be read (" in asked.why  # the cause is named
    record("Grow", journal_now())
    answer([_round(asked.question, f"Grow {asked.request_id}")])
    _commit(root, "decision")
    before = snapshot(root)

    with pytest.raises(RunRefusal) as refused:
        before_step_completes(root, _state(root), step)

    assert "cannot be read" in _text(refused.value) and "nothing was written" in _text(
        refused.value
    )
    assert snapshot(root) == before


def test_a_half_written_generate_is_refused_naming_the_finding_never_reopened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The marker landed, one reopen did not (the process stopped between writes):
    `decide` refuses, naming it with its way out, rather than completing the group."""
    import fr.run.leftovers as mod
    from fr.run.leftovers import decide, generate
    from fr.run.verdict import RunRefusal

    root = _leftovers_run(tmp_path)
    decision = decide(root, _state(root), "phase")
    carried = decision.carried  # type: ignore[union-attr]
    real, calls = mod.append_journal_entry, []

    def stops_after_two(*args: object, **kw: object) -> None:
        calls.append(args)
        if len(calls) == 3:  # the marker and the first reopen landed
            raise KeyboardInterrupt
        real(*args, **kw)  # type: ignore[arg-type]

    monkeypatch.setattr(mod, "append_journal_entry", stops_after_two)
    with pytest.raises(KeyboardInterrupt):
        generate(root, _state(root), carried, "phase")
    monkeypatch.setattr(mod, "append_journal_entry", real)
    _commit(root, "half written")

    with pytest.raises(RunRefusal) as refused:
        decide(root, _state(root), "phase")

    text = _text(refused.value)
    missing = carried[1]
    assert missing.qid in text and "never reopened" in text
    assert f"--resolves {missing.id} --state open" in text
    assert carried[0].qid not in text


# ── l-errors-r2: the carried findings fail closed ────────────────────────────


def _marker_for(root: Path, *qids: str) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now, journal_path

    from tests.unit.record_support import SLUG

    body = "Phase 2 carries:\n\n" + "\n".join(f"- {q}" for q in qids)
    append_journal_entry(
        journal_path(root, "plan", SLUG), SLUG,
        JournalEntry(kind="decision", scope="plan", id="leftovers-phase", created=journal_now(),
                     phase=2, title="phase 2 carries", body=body),
    )  # fmt: skip


@pytest.mark.parametrize(
    "qid",
    ["not-a-qid", "bogus/slug/f1", "plan/2026-09-25-rec/ghost", "spec/no-such-spec/s1"],
)
def test_carried_states_refuses_what_it_cannot_read(tmp_path: Path, qid: str) -> None:
    from fr.run.leftovers import carried_states
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import PLAN_REL

    root = _leftovers_run(tmp_path)
    _marker_for(root, qid)

    with pytest.raises(RunRefusal) as refused:
        carried_states(root, PLAN_REL, 2)

    assert qid in _text(refused.value)


def _unparseable_carried(root: Path) -> str:
    from fr.journal.model import journal_path

    path = journal_path(root, "debug", "dbg")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(BAD_JOURNAL)
    _marker_for(root, "debug/dbg/x")
    _commit(root, "a carried journal that does not parse")
    return "debug/dbg/x"


def test_an_unparseable_carried_journal_refuses_the_review_and_adopt(tmp_path: Path) -> None:
    from fr.journal.model import JournalParseError
    from fr.run.adopt import AdoptError, _open_carried
    from fr.run.leftovers import carried_states
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import PLAN_REL

    root = _leftovers_run(tmp_path)
    qid = _unparseable_carried(root)

    with pytest.raises(RunRefusal) as refused:
        carried_states(root, PLAN_REL, 2)
    assert qid in _text(refused.value)
    assert not isinstance(refused.value.__cause__, RunRefusal)
    assert isinstance(refused.value.__cause__, JournalParseError)
    with pytest.raises(AdoptError, match="debug/dbg/x"):
        _open_carried(root, PLAN_REL, 2)


def test_the_findings_witness_refuses_an_unparseable_carried_journal(tmp_path: Path) -> None:
    from fr.journal.model import JournalParseError

    from tests.unit.record_support import RUN, _record_version, fr, write_record
    from tests.unit.test_run_leftovers_phase import STEP, _at_review

    root = _at_review(tmp_path, leftover=False)
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now, journal_path

    from tests.unit.record_support import SLUG, issued_ticket, reissue

    path = journal_path(root, "debug", "dbg")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(BAD_JOURNAL)
    append_journal_entry(
        journal_path(root, "plan", SLUG), SLUG,
        JournalEntry(kind="decision", scope="plan", id="leftovers-phase", created=journal_now(),
                     phase=1, title="phase 1 carries", body="Phase 1 carries:\n\n- debug/dbg/x"),
    )  # fmt: skip
    _commit(root, "the carried marker")
    # Spec 2026-12-batch-workflow-solo §C: the marker changed the open review's plan-journal
    # input, so the review is issued again over it and returns with the new ticket.
    reissue(root)
    review = write_record(
        root,
        {"schema_version": _record_version(), "run": RUN, "step": "review-phase",
         "item": "phase/1", "outcome": "done",
         "ticket": issued_ticket(root, "implement", "phase/1/review-phase"),
         "journal": [{"kind": "review", "id": "r-p1", "title": "review", "body": "none"}],
         "evidence": {"review": "r-p1", "reviewer": "reviewer-1"}},
    )  # fmt: skip
    _commit(root, "review record")

    out = fr(root, [*STEP, "review-phase", "--item", "phase/1", "--record", str(review)])

    assert out.exit_code == 2, out.output
    assert not isinstance(out.exception, JournalParseError)
    assert "debug/dbg/x" in " ".join(out.output.split())


# ── l-errors-r3: an unlabeled hand-off says so ───────────────────────────────


def test_a_label_that_cannot_be_ensured_is_reported(tmp_path: Path) -> None:
    from fr.run.leftovers import collect, hand_off

    root = _leftovers_run(tmp_path)
    _as_github(root)
    forge = _Forge()

    def no_labels(*_a: object, **_k: object) -> None:
        raise RuntimeError("labels are off")

    forge.ensure_labels = no_labels  # type: ignore[method-assign]

    url, says = hand_off(
        root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge
    )

    assert url is not None
    created = [kw for name, kw in forge.calls if name == "create_issue"]
    assert created[0]["labels"] == frozenset()
    text = " ".join(s.text for s in says)
    assert "follow-up" in text and "unlabeled" in text and "labels are off" in text


# ── l-tests-r3: hand_off and decide refusals ─────────────────────────────────


def test_hand_off_refuses_a_services_error_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.settings
    from fr.run.leftovers import collect, hand_off
    from fr.run.verdict import RunRefusal
    from fr.services import ServicesError

    from tests.unit.record_support import snapshot

    root = _leftovers_run(tmp_path)

    def broken(*_a: object, **_k: object) -> None:
        raise ServicesError("profiles.yaml does not parse")

    monkeypatch.setattr(fr.settings, "require_forge", broken)
    before, forge = snapshot(root), _Forge()

    with pytest.raises(RunRefusal) as refused:
        hand_off(root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge)

    assert "profiles.yaml does not parse" in _text(refused.value)
    assert snapshot(root) == before and forge.calls == []


def test_hand_off_refuses_without_a_repo_identity(tmp_path: Path) -> None:
    from fr.run.leftovers import collect, hand_off
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import snapshot

    root = _leftovers_run(tmp_path)  # origin is a local path: no owner/repo
    before, forge = snapshot(root), _Forge()

    with pytest.raises(RunRefusal) as refused:
        hand_off(root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge)

    assert "cannot hand off the leftovers" in _text(refused.value)
    assert snapshot(root) == before and forge.calls == []


def test_hand_off_refuses_a_failed_create_and_records_nothing(tmp_path: Path) -> None:
    from fr.run.leftovers import collect, hand_off
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import snapshot

    root = _leftovers_run(tmp_path)
    _as_github(root)
    forge = _Forge()

    def failing(*_a: object, **_k: object) -> str:
        raise RuntimeError("HTTP 502")

    forge.create_issue = failing  # type: ignore[method-assign]
    before = snapshot(root)

    with pytest.raises(RunRefusal) as refused:
        hand_off(root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge)

    assert "HTTP 502" in _text(refused.value)
    assert snapshot(root) == before


def test_a_rerun_hand_off_reuses_the_marker_issue(tmp_path: Path) -> None:
    from fr.archive_followups import marker_for
    from fr.run.leftovers import collect, hand_off

    from tests.unit.record_support import SLUG

    root = _leftovers_run(tmp_path)
    _as_github(root)
    forge = _Forge()
    existing = "https://github.com/t/t/issues/7"
    forge.list_issues = lambda *a, **k: [  # type: ignore[method-assign]
        {"number": 7, "url": existing, "author": {"login": "me"},
         "body": f"filed before\n\n{marker_for(f'plan/{SLUG}/leftovers-phase')}"}
    ]  # fmt: skip

    url, _says = hand_off(
        root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge
    )

    assert url == existing
    assert not [c for c in forge.calls if c[0] == "create_issue"]


def test_decide_refuses_an_ask_with_no_spec_journal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import fr.run.leftovers as mod
    from fr.run.leftovers import decide
    from fr.run.verdict import RunRefusal

    root = _leftovers_run(tmp_path, estimate=1)
    _big_change(root)
    real = mod._journals
    monkeypatch.setattr(
        mod, "_journals", lambda r, s: {k: v for k, v in real(r, s).items() if k[0] != "spec"}
    )
    _finding(root, "plan", "2026-09-25-rec", "note-2")
    _commit(root)

    with pytest.raises(RunRefusal) as refused:
        decide(root, _state(root), "phase")

    assert "no spec journal" in _text(refused.value)


def test_decide_refuses_when_git_cannot_name_the_git_dir_and_head(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import subprocess

    import fr.git
    from fr.run.leftovers import decide
    from fr.run.verdict import RunRefusal

    root = _leftovers_run(tmp_path)
    monkeypatch.setattr(
        fr.git,
        "git_answer",
        lambda *a, **k: subprocess.CompletedProcess(a, 128, "", "fatal: not a git repository"),
    )

    with pytest.raises(RunRefusal) as refused:
        decide(root, _state(root), "phase")

    assert "git dir and HEAD" in _text(refused.value)


# ── l-tests-r4, r5: why fr asks, and the 2× boundary, through `decide` ───────


def test_an_unreadable_plan_and_an_unreadable_size_each_ask_saying_why(tmp_path: Path) -> None:
    from fr.run.leftovers import Ask, decide

    from tests.unit.record_support import git

    plan_root = _leftovers_run(tmp_path / "plan")
    _unreadable_plan(plan_root)
    size_root = _leftovers_run(tmp_path / "size")
    git(size_root, "remote", "remove", "origin")

    by_plan = decide(plan_root, _state(plan_root), "phase")
    by_size = decide(size_root, _state(size_root), "phase")

    assert isinstance(by_plan, Ask) and isinstance(by_size, Ask)
    assert "plan" in by_plan.why and "cannot be read" in by_plan.why
    assert "size cannot be read" in by_size.why
    assert by_plan.why != by_size.why


@pytest.mark.parametrize(("added", "asks"), [(20, False), (21, True)])
def test_the_budget_boundary_through_decide(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, added: int, asks: bool
) -> None:
    import fr.proportionality
    from fr.proportionality import SizeFigures
    from fr.run.leftovers import Ask, Generate, decide

    root = _leftovers_run(tmp_path)
    monkeypatch.setattr(
        fr.proportionality,
        "size_figures",
        lambda *_a: SizeFigures(added=added, deleted=0, estimate=10),
    )

    decision = decide(root, _state(root), "phase")

    assert isinstance(decision, Ask if asks else Generate)


# ── l-tests-r6: unparseable journals refuse ──────────────────────────────────


def test_the_deliver_leftovers_gate_refuses_an_unparseable_journal(tmp_path: Path) -> None:
    from types import SimpleNamespace

    from fr.journal.model import journal_path
    from fr.run.deliver import deliver_run_leftovers_gate
    from fr.run.verdict import RunRefusal

    path = journal_path(tmp_path, "plan", "P")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(BAD_JOURNAL)
    state = SimpleNamespace(
        run="r1", steps={"s": SimpleNamespace(emitted={"plan": f"{ARTIFACT_ROOT}/plans/P"})}
    )

    with pytest.raises(RunRefusal) as refused:
        deliver_run_leftovers_gate(tmp_path, state)  # type: ignore[arg-type]

    assert "P" in _text(refused.value) and refused.value.exit_code == 2


def test_journal_check_fails_on_an_unparseable_spec_journal(tmp_path: Path) -> None:
    from fr.journal.model import journal_path

    from tests.unit.record_support import SLUG, fr

    root = _leftovers_run(tmp_path)
    journal_path(root, "spec", SPEC_SLUG).write_text(BAD_JOURNAL)
    _commit(root, "an unparseable spec journal")

    out = fr(root, ["journal", "check", "--scope", "plan", "--slug", SLUG, "--require-reviews"])

    assert out.exit_code != 0
    assert f"cannot check the spec journal {SPEC_SLUG} for leftovers" in " ".join(
        out.output.split()
    )
