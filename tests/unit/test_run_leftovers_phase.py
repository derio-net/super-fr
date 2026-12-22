"""The generated leftovers phase (spec 2026-12-01-run-leftovers-phase R6–R9, R11–R13).

The size figures run over a real git repo with a local bare `origin`, the fixture
`tests/unit/test_plan_proportionality.py` builds; the run-level tests over the
record suite's started run. Nothing here touches the checkout under test.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.proportionality import SizeFigures, SizeUnreadable, build_report, size_figures

from tests.unit.test_plan_proportionality import (
    _commit_all,
    _git,
    _lines,
    _plan,
    _repo,
    _section,
    _write,
)

pytestmark = pytest.mark.own_artifacts

# ── R11: the one size function ───────────────────────────────────────────────


def test_size_figures_counts_the_branch_diff_against_the_summed_estimate(tmp_path: Path) -> None:
    repo = _repo(tmp_path, estimate=10)
    _write(repo, "src/big.py", _lines(25))
    _write(repo, "src/app.py", "import helper\nimport big\n")
    _commit_all(repo, "work")

    figures = size_figures(repo, _plan(repo), None)

    assert isinstance(figures, SizeFigures)
    assert (figures.changed, figures.estimate) == (26, 10)
    assert (figures.added, figures.deleted) == (26, 0)


def test_size_figures_has_no_estimate_when_no_phase_declares_one(tmp_path: Path) -> None:
    repo = _repo(tmp_path)
    _write(repo, "src/big.py", _lines(5))
    _commit_all(repo, "work")

    figures = size_figures(repo, _plan(repo), None)

    assert isinstance(figures, SizeFigures)
    assert (figures.changed, figures.estimate) == (5, None)


def test_size_figures_is_unreadable_without_a_merge_base(tmp_path: Path) -> None:
    repo = _repo(tmp_path, with_origin=False, estimate=10)

    figures = size_figures(repo, _plan(repo), None)

    assert isinstance(figures, SizeUnreadable)
    assert figures.reason


def test_size_figures_is_unreadable_for_an_unresolvable_base(tmp_path: Path) -> None:
    repo = _repo(tmp_path, estimate=10)

    figures = size_figures(repo, _plan(repo), "origin/nope")

    assert isinstance(figures, SizeUnreadable)


@pytest.mark.parametrize(
    ("estimate", "golden"),
    [
        (
            10,
            "26 lines changed (+26 -0; fr artifacts excluded) against an estimate of 10 "
            "(2.6×).\nFLAG: above 2× the estimate — add a justification line to the PR body.",
        ),
        (
            20,
            "26 lines changed (+26 -0; fr artifacts excluded) against an estimate of 20 (1.3×).",
        ),
        (None, "26 lines changed (+26 -0; fr artifacts excluded); no phase declares "
         "`estimate_lines`."),
        (0, "26 lines changed (+26 -0; fr artifacts excluded) against an estimate of 0 — no "
         "ratio against a zero estimate.\nFLAG: above 2× the estimate — add a justification "
         "line to the PR body."),
    ],
)  # fmt: skip
def test_the_size_section_is_byte_identical_to_the_one_before_size_figures(
    tmp_path: Path, estimate: int | None, golden: str
) -> None:
    """The golden text is what `_size` printed before it rendered from `size_figures`."""
    repo = _repo(tmp_path, estimate=estimate)
    _write(repo, "src/big.py", _lines(25))
    _write(repo, "src/app.py", "import helper\nimport big\n")
    _commit_all(repo, "work")

    section = _section(build_report(repo, _plan(repo), None), "Size")

    assert section == f"\n\n{golden}\n"
    assert _git(repo, "status", "--porcelain") == ""


# ── R12: the two-answer ask ──────────────────────────────────────────────────


def test_the_leftovers_request_kind_follows_the_request_id_form() -> None:
    from fr.git_policy.ask import request_id

    assert request_id("leftovers", "feat/x", "0123456789abcdef") == "leftovers-feat-x-0123456789ab"


@pytest.mark.parametrize(
    ("answers", "label", "expected"),
    [
        (["Grow leftovers-b-1"], "Grow", True),
        (["  Hand off leftovers-b-1 \n"], "Hand off", True),
        (["Grow leftovers-b-1"], "Hand off", False),
        (["Hand off leftovers-b-1"], "Grow", False),
        (["Grow leftovers-b-1 please"], "Grow", False),
        (["Grow leftovers-b-1", "Hand off leftovers-b-1"], "Grow", False),
        ([], "Grow", False),
    ],
)
def test_chose_is_true_only_for_exactly_the_label_and_the_request(
    answers: list[str], label: str, expected: bool
) -> None:
    from fr.git_policy.ask import chose

    assert chose(answers, "leftovers-b-1", label) is expected


def test_approves_is_chose_with_the_approve_label() -> None:
    from fr.git_policy.ask import approves, chose

    assert approves(["Approve push-b-1"], "push-b-1")
    assert chose(["Approve push-b-1"], "push-b-1", "Approve")
    assert not approves(["Grow push-b-1"], "push-b-1")


# ── R6–R9, R11–R13: collect, decide, generate, reopen, hand off ──────────────

SPEC_SLUG = "spec"
"""The started run's spec journal (`record_support._plan` writes it)."""


def _run_root(tmp_path: Path) -> Path:
    from tests.unit.record_support import started_run

    return started_run(tmp_path)


def _finding(
    root: Path,
    scope: str,
    slug: str,
    fid: str,
    *,
    title: str = "a note",
    body: str = "the body",
    review_scope: str | None = None,
    out: bool = True,
    answered_by: str | None = None,
) -> None:
    """A finding moved out of scope by the run (a leftover unless *answered_by*)."""
    from fr.journal.model import (
        JournalEntry,
        append_journal_entry,
        journal_now,
        journal_path,
        parse_journal,
        resolution_entry,
    )

    path = journal_path(root, scope, slug)  # type: ignore[arg-type]
    phase = 1 if scope == "plan" else None
    entry = JournalEntry(
        kind="finding", scope=scope, id=fid, created=journal_now(), phase=phase,  # type: ignore[arg-type]
        title=title, body=body, state="open", review_scope=review_scope,  # type: ignore[arg-type]
    )  # fmt: skip
    append_journal_entry(path, slug, entry)
    if out:
        entries = parse_journal(path.read_text())
        record = resolution_entry(
            target=entry, scope=scope, taken={e.id for e in entries},  # type: ignore[arg-type]
            created=journal_now(), state="out-of-scope", body="not this change", phase=phase,
            answered_by=answered_by,  # type: ignore[arg-type]
        )  # fmt: skip
        append_journal_entry(path, slug, record)


def _estimate(root: Path, n: int | None, **header: object) -> None:
    """Phase 1's `estimate_lines` (and any other *header* field), to be committed (the
    size reads the plan at HEAD)."""
    import yaml

    from tests.unit.record_support import PLAN_REL

    path = root / PLAN_REL / "01.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["phase"].update({"estimate_lines": n, **header})
    path.write_text(yaml.safe_dump(doc, sort_keys=False))


def _commit(root: Path, message: str = "work") -> None:
    from tests.unit.record_support import commit_all

    commit_all(root, message)


def _state(root: Path):  # noqa: ANN202
    from fr.run.model import load_run_state

    from tests.unit.record_support import RUN

    return load_run_state(root, RUN)


def _leftovers_run(tmp_path: Path, *, estimate: int | None = 1000) -> Path:
    """The started run with one plan leftover (run-authored, moved out) and one spec
    leftover (a reviewer's `in` moved out), committed, under *estimate*."""
    from tests.unit.record_support import SLUG

    root = _run_root(tmp_path)
    _finding(root, "plan", SLUG, "note-1", title="edge case left", body="handle the empty list")
    _finding(root, "spec", SPEC_SLUG, "s1", title="spec gap", body="R2 says x", review_scope="in")
    _estimate(root, estimate)
    _commit(root, "leftovers")
    return root


def test_decide_completes_with_no_leftovers(tmp_path: Path) -> None:
    from fr.run.leftovers import Complete, decide

    root = _run_root(tmp_path)

    assert isinstance(decide(root, _state(root), kind="phase"), Complete)


def test_a_reviewers_out_finding_or_an_operator_answer_is_no_leftover(tmp_path: Path) -> None:
    from fr.run.leftovers import Complete, decide

    from tests.unit.record_support import SLUG

    root = _run_root(tmp_path)
    _finding(root, "plan", SLUG, "p1-r1", review_scope="out")
    _finding(root, "plan", SLUG, "note-1", answered_by="operator")
    _commit(root)

    assert isinstance(decide(root, _state(root), kind="phase"), Complete)


def test_decide_generates_below_the_budget(tmp_path: Path) -> None:
    from fr.run.leftovers import Generate, decide

    from tests.unit.record_support import SLUG

    root = _leftovers_run(tmp_path)

    decision = decide(root, _state(root), kind="phase")

    assert isinstance(decision, Generate)
    assert [c.qid for c in decision.carried] == [
        f"spec/{SPEC_SLUG}/s1",
        f"plan/{SLUG}/note-1",
    ] or [c.qid for c in decision.carried] == [f"plan/{SLUG}/note-1", f"spec/{SPEC_SLUG}/s1"]


def test_decide_completes_once_the_marker_exists(tmp_path: Path) -> None:
    from fr.run.leftovers import Complete, decide, generate

    root = _leftovers_run(tmp_path)
    decision = decide(root, _state(root), kind="phase")
    generate(root, _state(root), decision.carried, kind="phase")  # type: ignore[union-attr]
    _commit(root)
    from tests.unit.record_support import SLUG

    _finding(root, "plan", SLUG, "note-2")  # a new leftover after the marker
    _commit(root)

    assert isinstance(decide(root, _state(root), kind="phase"), Complete)


def _big_change(root: Path) -> None:
    (root / "src").mkdir(exist_ok=True)
    (root / "src" / "big.py").write_text("".join(f"X{i} = {i}\n" for i in range(60)))
    _commit(root, "big")


@pytest.mark.parametrize("estimate", [1, None])
def test_decide_asks_above_the_budget_or_without_an_estimate(
    tmp_path: Path, estimate: int | None
) -> None:
    from fr.run.leftovers import Ask, decide

    root = _leftovers_run(tmp_path, estimate=estimate)
    _big_change(root)

    decision = decide(root, _state(root), kind="phase")

    assert isinstance(decision, Ask)
    rid = decision.request_id
    assert rid.startswith("leftovers-feat-rec-")
    assert rid in decision.question
    assert decision.options == (f"Grow {rid}", f"Hand off {rid}")
    assert (
        f"fr journal add --scope spec --slug {SPEC_SLUG} --kind decision --id {rid} "
        "--answered-by operator --title"
    ) in decision.record_line
    text = "\n".join(s.text for s in decision.refusal().lines)
    for part in (rid, decision.question, *decision.options, decision.record_line):
        assert part in text


def test_asking_again_names_the_same_request(tmp_path: Path) -> None:
    from fr.run.leftovers import Ask, decide

    root = _leftovers_run(tmp_path, estimate=1)
    _big_change(root)

    first = decide(root, _state(root), kind="phase")
    again = decide(root, _state(root), kind="phase")

    assert isinstance(first, Ask) and isinstance(again, Ask)
    assert first.request_id == again.request_id


def _decide_after(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, title: str, answer: str | None):  # noqa: ANN202
    """Ask, record the operator's *title*, answer the question with *answer* (`<label>`
    + the id; None: a transcript fr cannot read), and decide again."""
    from fr.git_policy import ask as ask_mod
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now, journal_path
    from fr.run.leftovers import Ask, decide
    from fr.run.telemetry import Round

    root = _leftovers_run(tmp_path, estimate=1)
    _big_change(root)
    asked = decide(root, _state(root), kind="phase")
    assert isinstance(asked, Ask)
    rid = asked.request_id
    append_journal_entry(
        journal_path(root, "spec", SPEC_SLUG),
        SPEC_SLUG,
        JournalEntry(
            kind="decision", scope="spec", id=rid, created=journal_now(), title=title,
            decided_by="operator",
        ),
    )  # fmt: skip
    _commit(root, "decision")

    def rounds(env, since):  # noqa: ANN001, ANN202
        if answer is None:
            return None
        q = f"{asked.question}"
        return [Round(question_texts=(q,), answer_texts=(q, f"{answer} {rid}"),
                      answer_pairs=((q, f"{answer} {rid}"),))]  # fmt: skip

    monkeypatch.setattr(ask_mod, "answered_rounds_since", rounds)
    return root, decide(root, _state(root), kind="phase")


def test_a_recorded_grow_generates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.run.leftovers import Generate

    _root, decision = _decide_after(tmp_path, monkeypatch, "Grow", "Grow")

    assert isinstance(decision, Generate)
    assert len(decision.carried) == 2


def test_a_recorded_hand_off_hands_off(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.run.leftovers import HandOff

    _root, decision = _decide_after(tmp_path, monkeypatch, "Hand off", "Hand off")

    assert isinstance(decision, HandOff)


def test_an_unreadable_transcript_is_advisory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run.leftovers import Generate

    _root, decision = _decide_after(tmp_path, monkeypatch, "Grow", None)

    assert isinstance(decision, Generate)
    assert decision.notes


def test_a_title_the_answer_does_not_match_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run.verdict import RunRefusal

    with pytest.raises(RunRefusal) as refused:
        _decide_after(tmp_path, monkeypatch, "Grow", "Hand off")

    assert "Grow" in "\n".join(s.text for s in refused.value.lines)


def test_generate_writes_the_phase_the_marker_and_the_reopen_records(tmp_path: Path) -> None:
    import yaml
    from fr.journal.model import (
        effective_finding_states,
        journal_path,
        parse_journal,
    )
    from fr.run.leftovers import decide, generate
    from typer.testing import CliRunner

    from tests.unit.record_support import PLAN_REL, SLUG

    root = _leftovers_run(tmp_path)
    _estimate(root, 1000, tier="hard", files=["src/**", "tests/**"])
    _commit(root, "tier and files")
    decision = decide(root, _state(root), kind="phase")

    number = generate(root, _state(root), decision.carried, kind="phase")  # type: ignore[union-attr]

    assert number == 2
    doc = yaml.safe_load((root / PLAN_REL / "02.yaml").read_text())
    header = doc["phase"]
    assert header["number"] == 2
    assert header["tag"] == "agentic"
    assert header["depends_on"] == [1]
    assert header["estimate_lines"] == 0
    assert (header["tier"], header["files"]) == ("hard", ["src/**", "tests/**"])
    titles = [t["title"] for t in doc["tasks"]]
    assert f"plan/{SLUG}/note-1 — edge case left" in titles
    assert f"spec/{SPEC_SLUG}/s1 — spec gap" in titles
    for task in doc["tasks"]:
        assert [s["text"].split(":", 1)[0] for s in task["steps"]] == ["RED", "GREEN", "REFACTOR"]
    assert "handle the empty list" in yaml.safe_dump(doc)

    plan = parse_journal(journal_path(root, "plan", SLUG).read_text())
    marker = next(e for e in plan if e.id == "leftovers-phase")
    assert marker.kind == "decision"
    assert marker.phase == 2
    assert f"plan/{SLUG}/note-1" in marker.body and f"spec/{SPEC_SLUG}/s1" in marker.body
    assert effective_finding_states(plan)["note-1"] == "open"
    reopen = next(e for e in plan if e.resolves == "note-1" and e.state == "open"
                  and not e.out_of_scope)  # fmt: skip
    assert reopen.id == "note-1-reopen-1" and "phase 2" in reopen.body
    spec = parse_journal(journal_path(root, "spec", SPEC_SLUG).read_text())
    assert effective_finding_states(spec)["s1"] == "open"

    from fr.cli import app

    _commit(root, "generated")
    out = CliRunner().invoke(
        app, ["plan", "self-review", str(root / PLAN_REL)], env={"FR_REPO_ROOT": str(root)}
    )
    # The fixture's own floor errors (its fr_version predates `files`) are not phase 2's.
    about_phase_2 = [line for line in out.output.splitlines() if "phase 2" in line.lower()]
    assert about_phase_2 == [], out.output


class _Forge:
    """A `FakeGhClient` that lists no open issue and names its viewer."""

    def __new__(cls):  # noqa: ANN204
        from tests.unit.fakes import FakeGhClient

        class Forge(FakeGhClient):
            def viewer_login(self) -> str:
                return "me"

            def list_issues(self, repo, state, limit, fields=None, labels=None):  # noqa: ANN001, ANN201
                return []

        return Forge()


def _as_github(root: Path) -> None:
    from tests.unit.record_support import git

    bare = git(root, "remote", "get-url", "origin").strip()
    git(root, "config", f"url.{bare}.insteadOf", "https://github.com/t/t.git")
    git(root, "remote", "set-url", "origin", "https://github.com/t/t.git")


def test_hand_off_files_one_issue_and_defers_each_leftover(tmp_path: Path) -> None:
    from fr.journal.model import effective_finding_states, journal_path, parse_journal
    from fr.run.leftovers import collect, hand_off

    from tests.unit.record_support import SLUG

    root = _leftovers_run(tmp_path)
    _as_github(root)
    forge = _Forge()

    url, _says = hand_off(
        root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge
    )

    created = [kw for name, kw in forge.calls if name == "create_issue"]
    assert len(created) == 1
    assert created[0]["labels"] == frozenset({"follow-up"})
    body = created[0]["body"]
    for part in (f"plan/{SLUG}/note-1", "edge case left", "handle the empty list",
                 f"spec/{SPEC_SLUG}/s1", "spec gap", "R2 says x"):  # fmt: skip
        assert part in body
    assert body.rstrip().splitlines()[-1] == f"<!-- fr:journal plan/{SLUG}/leftovers-phase -->"
    for scope, slug, fid in (("plan", SLUG, "note-1"), ("spec", SPEC_SLUG, "s1")):
        entries = parse_journal(journal_path(root, scope, slug).read_text())  # type: ignore[arg-type]
        last = [e for e in entries if e.resolves == fid][-1]
        assert (last.tracked_by, last.answered_by) == (url, "operator")
        assert effective_finding_states(entries)[fid] == "deferred"
    assert collect(root, _state(root), "phase") == []


def test_hand_off_under_tracking_none_files_nothing_and_lets_each_stand(tmp_path: Path) -> None:
    from fr.journal.model import effective_finding_states, journal_path, parse_journal
    from fr.run.leftovers import collect, hand_off

    from tests.unit.record_support import SLUG

    root = _leftovers_run(tmp_path)
    (root / ".fr").mkdir(exist_ok=True)
    (root / ".fr/profiles.yaml").write_text(
        "schema_version: 2\nprofiles:\n  dev:\n    purpose: x\ntracking: {type: none}\n"
    )
    _commit(root, "tracking none")
    forge = _Forge()

    url, _says = hand_off(
        root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge
    )

    assert url is None
    assert not [c for c in forge.calls if c[0] == "create_issue"]
    entries = parse_journal(journal_path(root, "plan", SLUG).read_text())
    last = [e for e in entries if e.resolves == "note-1"][-1]
    assert (last.out_of_scope, last.answered_by) == (True, "operator")
    assert effective_finding_states(entries)["note-1"] == "out-of-scope"
    assert collect(root, _state(root), "phase") == []


# ── R6: every group-completion path calls the leftovers decision ─────────────

STEP = ["run", "resolve", "r1", "--step"]


def _implement_phase_1(root: Path, *, leftover: bool = True) -> None:
    """Resolve `implement-phase phase/1`, leaving the run-authored `note-1` out of scope."""
    from tests.unit.record_support import fr, implement_record, issued_ticket, write_record

    journal: list[dict[str, object]] = [
        {"kind": "decision", "id": "d-p1", "title": "kept it flat", "body": "why"}
    ]
    resolves: list[dict[str, object]] = []
    if leftover:
        journal.append({"kind": "finding", "id": "note-1", "title": "edge case left",
                        "body": "handle the empty list"})  # fmt: skip
        resolves.append({"id": "note-1", "state": "out-of-scope", "body": "later"})
    ticket = issued_ticket(root, "implement", "phase/1/implement-phase")
    record = write_record(
        root, implement_record(journal=journal, resolves=resolves or None, ticket=ticket)
    )
    out = fr(root, [*STEP, "implement-phase", "--item", "phase/1", "--record", str(record)])
    assert out.exit_code == 0, out.output


def _review_record(root: Path) -> Path:
    from tests.unit.record_support import RUN, _record_version, issued_ticket, write_record

    return write_record(
        root,
        {
            "schema_version": _record_version(), "run": RUN, "step": "review-phase",
            "item": "phase/1", "outcome": "done",
            "journal": [{"kind": "review", "id": "r-p1", "title": "review", "body": "none"}],
            "evidence": {"review": "r-p1", "reviewer": "reviewer-1"},
            "ticket": issued_ticket(root, "implement", "phase/1/review-phase"),
        },
    )  # fmt: skip


def _resolve_review(root: Path):  # noqa: ANN202
    from tests.unit.record_support import fr

    record = _review_record(root)
    _commit(root, "review record")
    return record, fr(root, [*STEP, "review-phase", "--item", "phase/1", "--record", str(record)])


def _at_review(tmp_path: Path, *, estimate: int | None = 1000, leftover: bool = True) -> Path:
    from tests.unit.record_support import reissue

    root = _run_root(tmp_path)
    _estimate(root, estimate)
    _commit(root, "estimate")
    # The plan changed under the open implement attempt: a new attempt is issued over it
    # (spec 2026-12-batch-workflow-solo §C: an issued input is immutable).
    reissue(root)
    _implement_phase_1(root, leftover=leftover)
    return root


def _brief(output: str) -> dict[str, object]:
    """The dispatch brief: stdout's last line."""
    import json

    return json.loads(output.strip().splitlines()[-1])


def _files_of(root: Path, rev: str) -> list[str]:
    from tests.unit.record_support import git

    return git(root, "show", "--name-only", "--format=", rev).split()


def test_the_last_review_generates_the_leftovers_phase_and_dispatches_it(tmp_path: Path) -> None:
    from tests.unit.record_support import PLAN_REL, SLUG, git

    root = _at_review(tmp_path)

    _record, out = _resolve_review(root)

    assert out.exit_code == 0, out.output
    assert (root / PLAN_REL / "02.yaml").is_file()
    state = _state(root)
    assert state.cursor == "implement"
    assert state.steps["journal-check"].state == "pending"
    brief = _brief(out.output)
    assert (brief["item"], brief["step"]) == ("phase/2", "implement-phase")
    sha = git(root, "log", "-1", "--format=%H", "--", f"{PLAN_REL}/02.yaml").strip()
    files = _files_of(root, sha)
    assert f"{PLAN_REL}/02.yaml" in files
    assert any(f.endswith(f"journals/plans/{SLUG}.md") for f in files), files
    assert any(f.endswith("runs/r1.yaml") for f in files), files
    assert git(root, "status", "--porcelain").strip() == ""


def test_with_the_marker_present_the_group_completes_and_journal_check_refuses(
    tmp_path: Path,
) -> None:
    from fr.journal.model import JournalEntry, append_journal_entry, journal_now, journal_path

    from tests.unit.record_support import PLAN_REL, SLUG, reissue

    root = _at_review(tmp_path)
    append_journal_entry(
        journal_path(root, "plan", SLUG), SLUG,
        JournalEntry(kind="decision", scope="plan", id="leftovers-phase", created=journal_now(),
                     phase=1, title="already generated", body="Phase 1 carries:\n"),
    )  # fmt: skip
    _commit(root, "marker")
    reissue(root)  # the marker changed the review's journal input (spec §C)

    _record, out = _resolve_review(root)

    assert not (root / PLAN_REL / "02.yaml").exists()
    state = _state(root)
    assert state.steps["implement"].state == "done"
    assert state.steps["journal-check"].state == "failed", out.output
    from tests.unit.record_support import fr

    check = fr(root, ["journal", "check", "--scope", "plan", "--slug", SLUG, "--require-reviews"])
    assert check.exit_code != 0 and "note-1" in check.output, check.output


def test_above_the_budget_the_review_refuses_and_changes_nothing(tmp_path: Path) -> None:
    from tests.unit.record_support import PLAN_REL, git, snapshot

    root = _at_review(tmp_path, estimate=None)
    record = _review_record(root)
    _commit(root, "review record")
    before, head = snapshot(root), git(root, "rev-parse", "HEAD")

    from tests.unit.record_support import fr

    out = fr(root, [*STEP, "review-phase", "--item", "phase/1", "--record", str(record)])

    assert out.exit_code == 2, out.output
    text = " ".join(out.output.split())
    assert "Grow leftovers-feat-rec-" in text and "Hand off leftovers-feat-rec-" in text
    assert "fr journal add --scope spec --slug spec --kind decision --id leftovers-" in text
    assert snapshot(root) == before and git(root, "rev-parse", "HEAD") == head
    assert git(root, "status", "--porcelain").strip() == ""
    assert record.is_file()
    assert not (root / PLAN_REL / "02.yaml").exists()


def _request_id(output: str) -> str:
    for word in output.replace("'", " ").split():
        if word.startswith("leftovers-feat-rec-"):
            return word.rstrip(".,:;")
    raise AssertionError(output)


@pytest.mark.parametrize("choice", ["Grow", "Hand off"])
def test_after_the_operators_choice_the_same_resolve_acts_on_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, choice: str
) -> None:
    from fr.git_policy import ask as ask_mod

    from tests.unit.record_support import PLAN_REL, fr, reissue

    root = _at_review(tmp_path, estimate=None)
    if choice == "Hand off":  # no tracker: nothing to file, each stands by the operator
        (root / ".fr").mkdir(exist_ok=True)
        (root / ".fr/profiles.yaml").write_text(
            "schema_version: 2\nprofiles:\n  dev:\n    purpose: x\ntracking: {type: none}\n"
        )
        _commit(root, "tracking none")
        reissue(root)  # the profile changed the code tree under the open review (spec §C)
    record, out = _resolve_review(root)
    assert out.exit_code == 2, out.output
    rid = _request_id(out.output)
    added = fr(root, ["journal", "add", "--scope", "spec", "--slug", SPEC_SLUG,
                      "--kind", "decision", "--id", rid, "--answered-by", "operator",
                      "--title", choice])  # fmt: skip
    assert added.exit_code == 0, added.output
    _commit(root, "decision")
    asked = _round(f"Request {rid}: grow or hand off?", f"{choice} {rid}")
    monkeypatch.setattr(ask_mod, "answered_rounds_since", lambda env, since: [asked])

    out = fr(root, [*STEP, "review-phase", "--item", "phase/1", "--record", str(record)])

    assert out.exit_code in (0, 1), out.output  # Hand off: journal-check runs next
    state = _state(root)
    if choice == "Grow":
        assert (root / PLAN_REL / "02.yaml").is_file()
        assert state.cursor == "implement" and state.steps["implement"].state == "running"
    else:
        assert not (root / PLAN_REL / "02.yaml").exists()
        assert state.steps["implement"].state == "done"
        assert state.steps["journal-check"].state == "done", out.output


def test_advance_over_a_finished_group_generates_the_phase(tmp_path: Path) -> None:
    """`_advance_group`'s nothing-pending branch: every unit done, the group still open."""
    from fr.run.model import save_run_state

    from tests.unit.record_support import PLAN_REL, SLUG, fr

    root = _at_review(tmp_path, leftover=False)
    record = _review_record(root)
    _commit(root, "review record")
    # Spec 2026-12-batch-workflow-solo §C: no unit is issued past the group, so the
    # hand-reopened cursor below holds no attempt a seal would bind.
    argv = [*STEP, "review-phase", "--item", "phase/1", "--record", str(record), "--no-advance"]
    out = fr(root, argv)
    assert out.exit_code == 0, out.output
    state = _state(root)
    order = list(state.steps)
    later = order[order.index("implement") + 1 :]
    steps = {
        **state.steps,
        "implement": state.steps["implement"].model_copy(update={"state": "running"}),
        **{k: state.steps[k].model_copy(update={"state": "pending", "exit": None}) for k in later},
    }
    reopened = state.model_copy(update={"cursor": "implement", "steps": steps})
    save_run_state(root, reopened)
    _finding(root, "plan", SLUG, "note-1")
    _commit(root, "a leftover after the group's last unit")

    out = fr(root, ["run", "advance", "r1"])

    assert out.exit_code == 0, out.output
    assert (root / PLAN_REL / "02.yaml").is_file()
    assert _brief(out.output)["item"] == "phase/2"


def test_a_whole_group_resolve_generates_instead_of_completing(tmp_path: Path) -> None:
    from tests.unit.record_support import PLAN_REL, fr

    root = _at_review(tmp_path)
    # Spec 2026-12-batch-workflow-solo §C: the whole-group resolve never closes or strands
    # the issued review-phase attempt; it is abandoned first, then the group resolves.
    refused = fr(root, [*STEP, "implement", "--state", "done"])
    assert refused.exit_code == 2 and "phase/1/review-phase" in refused.output, refused.output
    assert not (root / PLAN_REL / "02.yaml").exists()
    claim = ["run", "claim", "r1", "--step", "review-phase", "--item", "phase/1", "--abandoned"]
    abandoned = fr(root, claim)
    assert abandoned.exit_code == 0, abandoned.output

    out = fr(root, [*STEP, "implement", "--state", "done"])

    assert out.exit_code == 0, out.output
    assert (root / PLAN_REL / "02.yaml").is_file()
    state = _state(root)
    assert state.cursor == "implement" and state.steps["implement"].state == "running"
    # review p2-r3: the earlier units are done, so the generated phase dispatches next
    nxt = fr(root, ["run", "advance", "r1"])
    assert nxt.exit_code == 0, nxt.output
    assert (_brief(nxt.output)["item"], _brief(nxt.output)["step"]) == (
        "phase/2",
        "implement-phase",
    )


# ── security review: the decision window, and the marker's provenance ───────


def _ask_then(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):  # noqa: ANN202
    """A run that was just asked, and the seam to record decisions and answers."""
    from fr.git_policy import ask as ask_mod
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path
    from fr.run.leftovers import Ask, decide

    root = _leftovers_run(tmp_path, estimate=1)
    _big_change(root)
    asked = decide(root, _state(root), kind="phase")
    assert isinstance(asked, Ask)

    def record(title: str, created: str) -> None:
        append_journal_entry(
            journal_path(root, "spec", SPEC_SLUG), SPEC_SLUG,
            JournalEntry(kind="decision", scope="spec", id=asked.request_id, created=created,
                         title=title, decided_by="operator"),
        )  # fmt: skip

    def answer(rounds: object) -> None:
        monkeypatch.setattr(ask_mod, "answered_rounds_since", lambda env, since: rounds)

    return root, asked, record, answer


def _write_raw_decision(root: Path, rid: str, title: str, created: str) -> None:
    """A decision at an explicit time (`fr journal add` stamps now)."""
    from fr.journal.model import JournalEntry, append_journal_entry, journal_path

    entry = JournalEntry(
        kind="decision", scope="spec", id=rid, created=created, title=title,
        decided_by="operator",
    )  # fmt: skip
    append_journal_entry(journal_path(root, "spec", SPEC_SLUG), SPEC_SLUG, entry)


def test_a_decision_older_than_the_request_is_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.run.leftovers import Ask, decide

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    record("Grow", "2000-01-01T00:00:00+00:00")
    answer(None)
    _commit(root, "an old decision")

    assert isinstance(decide(root, _state(root), kind="phase"), Ask)


def test_of_two_decisions_the_newer_wins(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import HandOff, decide

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    record("Grow", journal_now())
    # a later decision supersedes under `<id>-<k>`, the form journal ids allow
    _write_raw_decision(root, f"{asked.request_id}-2", "Hand off", "2999-01-01T00:00:00+00:00")
    answer([_round(asked.question, f"Hand off {asked.request_id}")])
    _commit(root, "two decisions")

    assert isinstance(decide(root, _state(root), kind="phase"), HandOff)


def test_answers_that_do_not_pair_on_a_readable_transcript_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import decide
    from fr.run.telemetry import Round
    from fr.run.verdict import RunRefusal

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    record("Grow", journal_now())
    q = asked.question
    answer([Round(question_texts=(q,), answer_texts=(q, "x"), answer_pairs=None)])
    _commit(root, "decision")

    with pytest.raises(RunRefusal):
        decide(root, _state(root), kind="phase")


@pytest.mark.parametrize("fid", ["leftovers-phase", "leftovers-lens", "leftovers-phase-2"])
def test_the_marker_ids_are_reserved_to_fr(tmp_path: Path, fid: str) -> None:
    from tests.unit.record_support import SLUG, fr

    root = _run_root(tmp_path)

    out = fr(root, ["journal", "add", "--scope", "plan", "--slug", SLUG, "--kind", "decision",
                    "--id", fid, "--title", "forged", "--global"])  # fmt: skip

    assert out.exit_code != 0, out.output
    assert "reserved" in out.output


def _self_review_phase_2(root: Path) -> list[str]:
    from fr.cli import app
    from typer.testing import CliRunner

    from tests.unit.record_support import PLAN_REL

    out = CliRunner().invoke(
        app, ["plan", "self-review", str(root / PLAN_REL)], env={"FR_REPO_ROOT": str(root)}
    )
    return [line for line in out.output.splitlines() if "phase 2" in line.lower()]


def _generated(tmp_path: Path) -> Path:
    from fr.run.leftovers import decide, generate

    root = _leftovers_run(tmp_path)
    _estimate(root, 1000, tier="hard", files=["src/**"])
    _commit(root, "tier")
    decision = decide(root, _state(root), kind="phase")
    generate(root, _state(root), decision.carried, kind="phase")  # type: ignore[union-attr]
    _commit(root, "generated")
    return root


def test_ticking_the_generated_phase_keeps_its_waiver(tmp_path: Path) -> None:
    import yaml

    from tests.unit.record_support import PLAN_REL

    root = _generated(tmp_path)
    path = root / PLAN_REL / "02.yaml"
    doc = yaml.safe_load(path.read_text())
    first = next(iter(doc["state"]["steps"]))
    doc["state"]["steps"][first] = {"state": "x", "ticked_at": "2026-12-02T00:00:00", "note": None}
    path.write_text(yaml.safe_dump(doc, sort_keys=False))

    assert _self_review_phase_2(root) == []


def test_an_edited_generated_phase_is_judged_like_any_other(tmp_path: Path) -> None:
    import yaml

    from tests.unit.record_support import PLAN_REL

    root = _generated(tmp_path)
    path = root / PLAN_REL / "02.yaml"
    doc = yaml.safe_load(path.read_text())
    doc["tasks"][0]["title"] = "something else entirely"
    path.write_text(yaml.safe_dump(doc, sort_keys=False))

    assert _self_review_phase_2(root) != []


def test_a_marker_without_the_phase_digest_waives_nothing(tmp_path: Path) -> None:
    from fr.journal.model import journal_path

    from tests.unit.record_support import SLUG

    root = _generated(tmp_path)
    path = journal_path(root, "plan", SLUG)
    path.write_text(
        "\n".join(line for line in path.read_text().splitlines() if "digest" not in line) + "\n"
    )

    assert _self_review_phase_2(root) != []


# ── R9: the carried findings gate the leftovers phase's review ───────────────


def _at_leftovers_review(tmp_path: Path) -> tuple[Path, Path]:
    """Phase 2 generated (carrying plan `note-1` and spec `s1`) and implemented; its
    review record written, unresolved."""
    from tests.unit.record_support import (
        RUN,
        _record_version,
        fr,
        implement_record,
        reissue,
        write_record,
    )

    root = _run_root(tmp_path)
    _estimate(root, 1000)
    _finding(root, "spec", SPEC_SLUG, "s1", title="spec gap", review_scope="in")
    _commit(root, "estimate and a spec leftover")
    reissue(root)  # the plan changed under the open attempt (2026-12-batch-workflow-solo §C)
    _implement_phase_1(root)
    _record, out = _resolve_review(root)
    assert out.exit_code == 0, out.output
    ticks = [f"P2.T{t}.S{k}" for t in (1, 2) for k in (1, 2, 3)]
    impl = implement_record(item="phase/2", ticks=ticks, refactor=None, journal=None,
                            resolves=None)  # fmt: skip
    rec = write_record(root, impl)
    out = fr(root, [*STEP, "implement-phase", "--item", "phase/2", "--record", str(rec)])
    assert out.exit_code == 0, out.output
    review = write_record(
        root,
        {"schema_version": _record_version(), "run": RUN, "step": "review-phase",
         "item": "phase/2", "outcome": "done",
         "journal": [{"kind": "review", "id": "r-p2", "title": "review", "body": "none"}],
         "evidence": {"review": "r-p2", "reviewer": "reviewer-2"}},
    )  # fmt: skip
    _commit(root, "phase 2 review record")
    return root, review


def test_the_leftovers_review_is_refused_while_a_carried_finding_is_open(tmp_path: Path) -> None:
    from tests.unit.record_support import SLUG, fr

    root, review = _at_leftovers_review(tmp_path)

    out = fr(root, [*STEP, "review-phase", "--item", "phase/2", "--record", str(review)])

    assert out.exit_code == 2, out.output
    text = " ".join(out.output.split())
    assert f"fr journal resolve --scope spec --slug {SPEC_SLUG} --id s1 --state fixed" in text
    assert f"fr journal resolve --scope plan --slug {SLUG} --id note-1 --state fixed" in text

    for scope, slug, fid in (("spec", SPEC_SLUG, "s1"), ("plan", SLUG, "note-1")):
        fixed = fr(root, ["journal", "resolve", "--scope", scope, "--slug", slug, "--id", fid,
                          "--state", "fixed", "--note", "fixed with a test"])  # fmt: skip
        assert fixed.exit_code == 0, fixed.output
    _commit(root, "fixed")

    out = fr(root, [*STEP, "review-phase", "--item", "phase/2", "--record", str(review)])

    assert "unauthorized" not in out.output, out.output
    from fr.run import units

    record = _state(root).steps["implement"]
    assert units.unit_state(record, "phase/2/review-phase") == "done", out.output


# ── review p2-r1: a change of mind; the request is consumed once acted on ────


def _round(question: str, answer: str):  # noqa: ANN202
    from fr.run.telemetry import Round

    return Round(question_texts=(question,), answer_texts=(question, answer),
                 answer_pairs=((question, answer),))  # fmt: skip


def test_a_change_of_mind_on_a_readable_transcript_acts_on_the_newest_answer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import HandOff, decide

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    rid, q = asked.request_id, asked.question
    record("Grow", journal_now())
    _write_raw_decision(root, f"{rid}-2", "Hand off", "2999-01-01T00:00:00+00:00")
    answer([_round(q, f"Grow {rid}"), _round(q, f"Hand off {rid}")])
    _commit(root, "a change of mind")

    assert isinstance(decide(root, _state(root), kind="phase"), HandOff)


def test_a_free_text_answer_to_an_earlier_round_does_not_block_the_latest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import Generate, decide

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    rid, q = asked.request_id, asked.question
    record("Grow", journal_now())
    answer([_round(q, "what would the phase hold?"), _round(q, f"Grow {rid}")])
    _commit(root, "asked twice")

    decision = decide(root, _state(root), kind="phase")

    assert isinstance(decision, Generate) and decision.notes == ()


def _group_step(root: Path):  # noqa: ANN202
    """The run's grouped `for_each: phase` step, from its own manifest."""
    from fr.run.steps import resolve_manifest_for_state

    manifest = resolve_manifest_for_state(root, _state(root))
    return next(s for s in manifest.steps if s.for_each == "phase")


def _request_file(root: Path) -> Path:
    from fr.git_policy.ask import _store

    from tests.unit.record_support import git

    git_dir = Path(git(root, "rev-parse", "--absolute-git-dir").strip())
    return _store(git_dir, "leftovers", f"{_state(root).branch}--leftovers-phase")


@pytest.mark.parametrize("choice", ["Grow", "Hand off"])
def test_acting_on_the_choice_consumes_the_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, choice: str
) -> None:
    from fr.journal.model import journal_now
    from fr.run.leftovers import before_step_completes

    root, asked, record, answer = _ask_then(tmp_path, monkeypatch)
    assert _request_file(root).is_file()
    if choice == "Hand off":  # no tracker: nothing to file, each stands by the operator
        (root / ".fr").mkdir(exist_ok=True)
        (root / ".fr/profiles.yaml").write_text(
            "schema_version: 2\nprofiles:\n  dev:\n    purpose: x\ntracking: {type: none}\n"
        )
    record(choice, journal_now())
    answer([_round(asked.question, f"{choice} {asked.request_id}")])
    _commit(root, "decision")

    before_step_completes(root, _state(root), _group_step(root))

    assert not _request_file(root).exists()


# ── review p2-r2: the hand-off honours the archive lookup's fail-closed reason ─


def test_hand_off_files_nothing_when_the_issue_listing_fails(tmp_path: Path) -> None:
    from fr.run.leftovers import collect, hand_off
    from fr.run.verdict import RunRefusal

    from tests.unit.record_support import git, snapshot

    root = _leftovers_run(tmp_path)
    _as_github(root)
    forge = _Forge()

    def broken(*_a: object, **_k: object) -> list[object]:
        raise RuntimeError("listing failed")

    forge.list_issues = broken  # type: ignore[method-assign]
    before, head = snapshot(root), git(root, "rev-parse", "HEAD")

    with pytest.raises(RunRefusal) as refused:
        hand_off(root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge)

    assert "listing failed" in "\n".join(s.text for s in refused.value.lines)
    assert not [c for c in forge.calls if c[0] in ("create_issue", "ensure_labels")]
    assert snapshot(root) == before and git(root, "rev-parse", "HEAD") == head


# ── review p2-r4: one budget comparison ──────────────────────────────────────


@pytest.mark.parametrize(
    ("added", "estimate", "over"),
    [(20, 10, False), (21, 10, True), (0, 0, False), (1, 0, True), (5, None, False)],
)
def test_over_budget_is_the_size_flags_comparison(
    added: int, estimate: int | None, over: bool
) -> None:
    from fr.proportionality import over_budget

    assert over_budget(SizeFigures(added=added, deleted=0, estimate=estimate)) is over
