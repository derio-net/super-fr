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

    url = hand_off(root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge)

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

    url = hand_off(root, _state(root), collect(root, _state(root), "phase"), "phase", gh=forge)

    assert url is None
    assert not [c for c in forge.calls if c[0] == "create_issue"]
    entries = parse_journal(journal_path(root, "plan", SLUG).read_text())
    last = [e for e in entries if e.resolves == "note-1"][-1]
    assert (last.out_of_scope, last.answered_by) == (True, "operator")
    assert effective_finding_states(entries)["note-1"] == "out-of-scope"
    assert collect(root, _state(root), "phase") == []
