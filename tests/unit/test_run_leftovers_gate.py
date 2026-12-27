"""The leftovers gate (spec 2026-12-01-run-leftovers-phase, R1–R5)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.journal.model import (
    JournalEntry,
    effective_finding_states,
    leftover_ids,
    resolution_entry,
)

from tests.unit.session_store import claude_projects


def test_an_empty_journal_folds_to_nothing() -> None:
    assert effective_finding_states([]) == {}


# --- R1: leftover_ids, the one definition ---------------------------------

_T = "2026-12-01T10:00:00Z"


def _finding(fid: str, scope_tag: str | None = None, *, state: str = "open") -> JournalEntry:
    return JournalEntry(
        kind="finding",
        scope="plan",
        id=fid,
        created=_T,
        phase=1,
        title=f"finding {fid}",
        state=state,  # type: ignore[arg-type]
        review_scope=scope_tag,  # type: ignore[arg-type]
    )


def _resolve(
    entries: list[JournalEntry], fid: str, state: str, *, operator: bool = False, **kw: str
) -> JournalEntry:
    target = next(e for e in entries if e.id == fid)
    return resolution_entry(
        target=target,
        scope="plan",
        taken={e.id for e in entries},
        created=_T,
        state=state,
        body="why",
        answered_by="operator" if operator else None,
        **kw,  # type: ignore[arg-type]
    )


def _journal(*specs: tuple[str, str | None, list[tuple[str, bool]]]) -> list[JournalEntry]:
    """Each spec: (id, review_scope tag, [(state, operator), ...] records)."""
    entries: list[JournalEntry] = []
    for fid, tag, records in specs:
        entries.append(_finding(fid, tag))
        for state, operator in records:
            extra = {"tracked_by": "#1"} if state == "deferred" else {}
            entries.append(_resolve(entries, fid, state, operator=operator, **extra))
    return entries


def test_a_reviewer_in_finding_moved_out_of_scope_without_the_operator_is_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", [("out-of-scope", False)]))) == ["p1-r2"]


def test_the_operator_on_the_out_of_scope_record_lets_it_stand() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", [("out-of-scope", True)]))) == []


def test_a_reviewer_out_finding_out_of_scope_is_not_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r3", "out", [("out-of-scope", False)]))) == []


@pytest.mark.parametrize("tag", [None, "in", "out"])
def test_a_run_authored_note_out_of_scope_is_a_leftover(tag: str | None) -> None:
    assert leftover_ids(_journal(("followup-x", tag, [("out-of-scope", False)]))) == ["followup-x"]


@pytest.mark.parametrize("fid", ["d-r1", "s2", "l-tests-r1", "p3a-r1"])
def test_every_reviewer_grammar_tagged_out_is_not_a_leftover(fid: str) -> None:
    assert leftover_ids(_journal((fid, "out", [("out-of-scope", False)]))) == []


@pytest.mark.parametrize("fid", ["s-r1-13", "s-r4"])
def test_the_spec_reviewers_legacy_spelling_tagged_out_is_not_a_leftover(fid: str) -> None:
    # review p1-r3: `s-r<k>` / `s-r<k>-<n>`, what fr-spec-reviewer returned before `s<k>`
    # (e.g. alacarte-settings' s-r1-13, out of scope), is a reviewer's id, not a note.
    assert leftover_ids(_journal((fid, "out", [("out-of-scope", False)]))) == []
    assert leftover_ids(_journal((fid, "in", [("out-of-scope", False)]))) == [fid]


@pytest.mark.parametrize("later", ["fixed", "refuted", "deferred"])
def test_a_leftover_later_closed_another_way_is_not_one(later: str) -> None:
    operator = later == "fixed"  # a fix out of out-of-scope needs the operator anyway
    entries = _journal(
        ("p1-r2", "in", [("out-of-scope", False), (later, operator)]),
        ("followup-x", None, [("out-of-scope", False), (later, operator)]),
    )
    assert leftover_ids(entries) == []


def test_an_open_finding_is_not_a_leftover() -> None:
    assert leftover_ids(_journal(("p1-r2", "in", []), ("followup-x", None, []))) == []


def test_the_last_out_of_scope_record_decides() -> None:
    # operator once, then reopened and moved out again without the operator
    entries = _journal(
        ("p1-r2", "in", [("out-of-scope", True), ("open", False), ("out-of-scope", False)])
    )
    assert leftover_ids(entries) == ["p1-r2"]


def test_leftovers_come_in_first_appearance_order() -> None:
    entries = _journal(
        ("followup-b", None, []),
        ("p1-r2", "in", [("out-of-scope", False)]),
    )
    entries.append(_resolve(entries, "followup-b", "out-of-scope"))
    assert leftover_ids(entries) == ["followup-b", "p1-r2"]


# --- R2: an out-of-scope operator claim is verified on every write path ----
#
# Pins existing behaviour: `fr.record.apply._verify` checks `answered_by:
# operator` on an out-of-scope record too, in the window that opens at the
# finding's LAST out-of-scope record, else at the finding itself.


@pytest.fixture
def _no_orphan_check(monkeypatch: pytest.MonkeyPatch) -> None:
    from fr.commands import journal_cmd

    monkeypatch.setattr(journal_cmd, "_orphan_refusal", lambda *a, **k: None)


def _repo_with(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *entries: JournalEntry) -> Path:
    from fr.journal.model import append_journal_entry

    root = tmp_path / "repo"
    root.mkdir()
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    monkeypatch.chdir(root)
    path = root / f"{ARTIFACT_ROOT}/journals/plans/S.md"
    for e in entries:
        append_journal_entry(path, "S", e)
    return path


def _at(stamp: str, fid: str = "f1", **kw: object) -> JournalEntry:
    base: dict[str, object] = {
        "kind": "finding",
        "scope": "plan",
        "created": stamp,
        "phase": 1,
        "state": "open",
    }
    base.update(kw)
    if "resolves" in base:
        base.setdefault("id", f"{fid}-resolved-{stamp[:4]}")
        base.setdefault("title", f"resolves {fid}")
    else:
        base.setdefault("id", fid)
        base.setdefault("title", "a leftover")
        base.setdefault("review_scope", "in")
    return JournalEntry(**base)  # type: ignore[arg-type]


def _out_with_operator(env: dict[str, str]):  # type: ignore[no-untyped-def]
    from fr.cli import app
    from typer.testing import CliRunner

    return CliRunner().invoke(
        app,
        [
            *("journal", "resolve", "--scope", "plan", "--slug", "S", "--id", "f1"),
            *("--state", "out-of-scope", "--note", "the operator said so"),
            *("--answered-by", "operator"),
        ],
        env=env,
    )


def _claude(tmp_path: Path, session: str) -> dict[str, str]:
    return {
        "FR_HARNESS": "claude-code",
        "CLAUDE_CODE_SESSION_ID": session,
    }


@pytest.mark.usefixtures("_no_orphan_check")
class TestOutOfScopeOperatorClaim:
    def test_no_answer_since_the_last_out_of_scope_record_is_refused(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from tests.unit.transcript_sessions import asked_at

        # finding 2001, out-of-scope 2050, reopened 2051; the answer (2030) sits
        # after the finding but before its last out-of-scope record.
        path = _repo_with(
            tmp_path,
            monkeypatch,
            _at("2001-01-01T00:00:00Z"),
            _at("2050-01-01T00:00:00Z", resolves="f1", out_of_scope=True),
            _at("2051-01-01T00:00:00Z", resolves="f1"),
        )
        asked_at(claude_projects(), "2030-01-01T00:00:00.000Z", session_id="s-q")
        before = path.read_text()
        res = _out_with_operator(_claude(tmp_path, "s-q"))
        assert res.exit_code == 2, res.output
        assert "no answered question" in " ".join(res.output.split())
        assert path.read_text() == before

    def test_with_no_out_of_scope_record_the_window_opens_at_the_finding(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from tests.unit.transcript_sessions import asked_at

        path = _repo_with(tmp_path, monkeypatch, _at("2001-01-01T00:00:00Z"))
        asked_at(claude_projects(), "2000-01-01T00:00:00.000Z", session_id="s-q")
        before = path.read_text()
        res = _out_with_operator(_claude(tmp_path, "s-q"))
        assert res.exit_code == 2, res.output
        assert path.read_text() == before

    def test_an_answer_since_is_accepted_and_the_leftover_stands(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from fr.journal.model import parse_journal

        from tests.unit.transcript_sessions import asked_at

        path = _repo_with(tmp_path, monkeypatch, _at("2001-01-01T00:00:00Z"))
        asked_at(claude_projects(), "2030-01-01T00:00:00.000Z", session_id="s-q")
        res = _out_with_operator(_claude(tmp_path, "s-q"))
        assert res.exit_code == 0, res.output
        assert "answered_by=operator" in path.read_text()
        assert leftover_ids(parse_journal(path.read_text())) == []

    def test_an_unobservable_answer_is_refused_and_the_leftover_stays(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """R3 (super-fr#1908): letting a leftover stand closes it in the operator's
        name, so a session fr cannot read refuses it."""
        path = _repo_with(tmp_path, monkeypatch, _at("2001-01-01T00:00:00Z"))
        before = path.read_text()
        res = _out_with_operator(_claude(tmp_path, "no-such-session"))
        assert res.exit_code == 2, res.output
        assert "cannot read the operator's answer" in " ".join(res.output.split())
        assert path.read_text() == before


# --- R1a: the reverse reviewer-return check ---------------------------------
#
# A reviewer-grammar id the step's reviewers did not return, journaled since the
# step opened, is the orchestrator's own note wearing a reviewer's id: refused.

_OPENED = "2026-06-01T00:00:00+00:00"
_BEFORE = "2026-05-01T00:00:00+00:00"
_SINCE = "2026-06-02T00:00:00+00:00"


class _View:
    def __init__(self, found: list[object]) -> None:
        self.found = found
        self.session = "s-1"

    def dispatches(self, _start: object) -> list[object]:
        return self.found

    def children(self) -> list[object]:
        from fr.run.observed import ChildRecord

        # one answer per child: its `returned`
        return [ChildRecord(d, [], []) for d in self.found]  # type: ignore[arg-type]


def _child(agent: str, returned: str | None) -> object:
    import datetime as dt

    from fr.run.observed import ChildDispatch

    return ChildDispatch(agent, "reviewer", dt.datetime(2026, 6, 1, 1, tzinfo=dt.UTC), returned)


def _block(*rows: str) -> str:
    return "done.\n```review-findings\n" + "\n".join(rows) + "\n```\n"


def _observe(monkeypatch: pytest.MonkeyPatch, view: _View | None) -> None:
    import fr.run.observed as observed

    monkeypatch.setattr(observed, "observed_session", lambda _env: view)
    monkeypatch.setattr(observed, "why_unobservable", lambda _h, _env, what: f"no {what} here")


def _f(fid: str, created: str, *, scope: str = "plan", phase: int | None = None) -> JournalEntry:
    return JournalEntry(
        kind="finding",
        scope=scope,  # type: ignore[arg-type]
        id=fid,
        created=created,
        phase=phase,
        title=f"finding {fid}",
        state="open",
        review_scope="out",
    )


def _check(entries: list[JournalEntry], target: object, reviewer: str = "rev-1") -> list[str]:
    """Run the forward + reverse check; the refusal's lines, or [] when it passes."""
    from fr.run.evidence.review import check_returned_findings
    from fr.run.verdict import RunRefusal

    warned: list[str] = []
    try:
        check_returned_findings(
            "k",
            entries,
            target,  # type: ignore[arg-type]
            _OPENED,
            reviewer,
            warn=lambda s: warned.append(str(s.text)),
        )
    except RunRefusal as r:
        return [line.text for line in r.lines]
    return []


def _flat(lines: list[str]) -> str:
    return " ".join(" ".join(lines).split())


def _target(scope: str, phase: int | None, feature: bool = False) -> object:
    from fr.run.evidence.target import EvidenceTarget

    return EvidenceTarget(scope=scope, phase=phase, feature=feature)  # type: ignore[arg-type]


class TestReverseReviewerReturn:
    def test_a_phase_id_no_block_named_journaled_since_open_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        entries = [_f("p2-r1", _SINCE, phase=2), _f("p2-r2", _SINCE, phase=2)]
        flat = _flat(_check(entries, _target("plan", 2)))
        assert "p2-r2" in flat
        assert "outside the reviewer grammars" in flat

    def test_a_phase_review_owns_every_phases_ids_not_only_its_own(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # p1-r1 (review finding): phase 2's review refuses a `p1-r9` and a `p3-r9`
        # minted in its window that no block returned — no phase id is a minting route.
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        entries = [
            _f("p2-r1", _SINCE, phase=2),
            _f("p1-r9", _SINCE, phase=2),
            _f("p3-r9", _SINCE, phase=3),
        ]
        flat = _flat(_check(entries, _target("plan", 2)))
        assert "p1-r9" in flat and "p3-r9" in flat
        assert "outside the reviewer grammars" in flat

    def test_a_reviewer_files_a_later_phases_finding_under_its_own_phase(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # reverse-check-window: a finding filed against a later phase keeps its
        # reviewer's phase in its id; returned by the block, it passes.
        _observe(monkeypatch, _View([_child("rev-1", _block("p1-r3 | out | later"))]))
        entries = [_f("p1-r3", _SINCE, phase=2)]
        assert _check(entries, _target("plan", 1)) == []

    def test_a_phase_id_from_before_the_unit_opened_is_not_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        entries = [_f("p2-r2", _BEFORE, phase=2), _f("p2-r1", _SINCE, phase=2)]
        assert _check(entries, _target("plan", 2)) == []

    def test_a_run_authored_id_is_not_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        entries = [_f("p2-r1", _SINCE, phase=2), _f("note-cache", _SINCE, phase=2)]
        assert _check(entries, _target("plan", 2)) == []

    def test_a_debug_id_no_block_named_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("d-r1 | out | real"))]))
        entries = [_f("d-r1", _SINCE, scope="debug"), _f("d-r2", _SINCE, scope="debug")]
        flat = _flat(_check(entries, _target("debug", None)))
        assert "d-r2" in flat and "outside the reviewer grammars" in flat
        before = [_f("d-r1", _SINCE, scope="debug"), _f("d-r2", _BEFORE, scope="debug")]
        assert _check(before, _target("debug", None)) == []

    def test_a_spec_id_no_block_named_is_refused(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("s1 | out | real"))]))
        entries = [_f("s1", _SINCE, scope="spec"), _f("s2", _SINCE, scope="spec")]
        flat = _flat(_check(entries, _target("spec", None)))
        assert "s2" in flat and "outside the reviewer grammars" in flat
        before = [_f("s1", _SINCE, scope="spec"), _f("s2", _BEFORE, scope="spec")]
        assert _check(before, _target("spec", None)) == []

    def test_a_legacy_spec_id_no_block_named_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # review p1-r3: the frozen `s-r<k>-<n>` spelling is the spec review's own, so
        # minting one in its window is no route around R1a.
        _observe(monkeypatch, _View([_child("rev-1", _block("s1 | out | real"))]))
        entries = [_f("s1", _SINCE, scope="spec"), _f("s-r1-13", _SINCE, scope="spec")]
        flat = _flat(_check(entries, _target("spec", None)))
        assert "s-r1-13" in flat and "outside the reviewer grammars" in flat

    def test_an_unreadable_return_is_noted_and_passes(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from fr.run import unobserved

        noted: list[str] = []
        monkeypatch.setattr(unobserved, "note_unobserved", noted.append)
        import fr.run.evidence.review as review

        monkeypatch.setattr(review, "note_unobserved", noted.append)
        _observe(monkeypatch, _View([_child("rev-1", None)]))
        entries = [_f("p2-r2", _SINCE, phase=2)]
        assert _check(entries, _target("plan", 2)) == []
        assert "reviewer-return" in noted

    @pytest.mark.parametrize("returned", ["done, no block at all.", _block("not a row")])
    def test_a_malformed_or_missing_block_makes_the_reverse_direction_wait(
        self, monkeypatch: pytest.MonkeyPatch, returned: str
    ) -> None:
        # l-tests-r2: the named reviewer's block is refused on its own; its re-dispatch
        # is judged afresh, so the minted id is not reported against it yet.
        _observe(monkeypatch, _View([_child("rev-1", returned)]))
        entries = [_f("p2-r2", _SINCE, phase=2)]
        flat = _flat(_check(entries, _target("plan", 2)))
        assert "rev-1" in flat
        assert "outside the reviewer grammars" not in flat

    def test_an_unnamed_childs_unreadable_return_is_noted_unobserved(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # l-tests-r2: a helper child whose return fr cannot read may have returned the
        # minted id, so the reverse direction is noted, never refused or skipped silently.
        import fr.run.evidence.review as review

        noted: list[str] = []
        monkeypatch.setattr(review, "note_unobserved", noted.append)
        _observe(
            monkeypatch,
            _View([_child("rev-1", _block("p2-r1 | out | real")), _child("helper", None)]),
        )
        entries = [_f("p2-r1", _SINCE, phase=2), _f("p2-r2", _SINCE, phase=2)]
        assert _check(entries, _target("plan", 2)) == []
        assert "reviewer-return" in noted

    def test_a_refuted_minted_id_no_longer_refuses(self, monkeypatch: pytest.MonkeyPatch) -> None:
        _observe(monkeypatch, _View([_child("rev-1", _block("p2-r1 | out | real"))]))
        minted = _f("p2-r2", _SINCE, phase=2)
        entries = [_f("p2-r1", _SINCE, phase=2), minted]
        entries.append(
            resolution_entry(
                target=minted,
                scope="plan",
                taken={e.id for e in entries},
                created=_SINCE,
                state="refuted",
                body="no reviewer returned it; journaled again as note-x",
            )
        )
        assert _check(entries, _target("plan", 2)) == []


class TestReverseLensReturn:
    def _check(self, monkeypatch: pytest.MonkeyPatch, entries: list[JournalEntry]) -> list[str]:
        from fr.lenses.accumulate import LensEntry, LensSet
        from fr.lenses.model import Lens
        from fr.run.evidence.lenses import check_lens_returns
        from fr.run.verdict import RunRefusal

        lenses = LensSet(
            lenses=tuple(
                LensEntry(i, rule=("src/**",), file="src/a.py") for i in ("tests", "security")
            ),
            changed=("src/a.py",),
            definitions={
                i: Lens(id=i, title=f"{i} title", brief=f"look at {i}")
                for i in ("tests", "security")
            },
        )
        lens_block = "```review-lens\nlens: {lens}\nexamined: src/a.py\n```\n"
        _observe(
            monkeypatch,
            _View(
                [
                    _child(
                        "a1", lens_block.format(lens="tests") + _block("l-tests-r1 | out | real")
                    ),
                    _child("a2", lens_block.format(lens="security") + _block("none")),
                ]
            ),
        )
        try:
            check_lens_returns(
                "k",
                Path("."),
                lenses,
                entries,
                {"tests": "a1", "security": "a2"},
                _OPENED,
                warn=lambda _s: None,
            )
        except RunRefusal as r:
            return [line.text for line in r.lines]
        return []

    def test_a_lens_id_its_reviewer_did_not_return_is_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        entries = [_f("l-tests-r1", _SINCE), _f("l-tests-r2", _SINCE)]
        flat = _flat(self._check(monkeypatch, entries))
        assert "l-tests-r2" in flat and "outside the reviewer grammars" in flat

    def test_another_lens_grammar_is_judged_by_its_own_lens(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        entries = [_f("l-tests-r1", _SINCE), _f("l-security-r1", _SINCE)]
        flat = _flat(self._check(monkeypatch, entries))
        assert "l-security-r1" in flat
        assert "l-tests-r1" not in flat

    def test_a_lens_id_from_before_the_step_opened_is_not_refused(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        entries = [_f("l-tests-r1", _SINCE), _f("l-tests-r2", _BEFORE)]
        assert self._check(monkeypatch, entries) == []


# --- R3: journal-check --require-reviews -------------------------------------

_SPEC_SLUG = "2026-12-01-x"


def _leftover_pair(scope: str, fid: str, *, phase: int | None = None) -> list[JournalEntry]:
    finding = JournalEntry(
        kind="finding",
        scope=scope,  # type: ignore[arg-type]
        id=fid,
        created=_T,
        phase=phase,
        title=f"the run's own note {fid}",
        state="open",
    )
    return [
        finding,
        resolution_entry(
            target=finding,
            scope=scope,  # type: ignore[arg-type]
            taken={fid},
            created=_T,
            state="out-of-scope",
            body="not this change's",
        ),
    ]


def _plan_with_leftovers(root: Path, slug: str = "P") -> Path:
    from fr.journal.model import append_journal_entry, journal_path
    from fr.plan_ops import PhaseSpec, create
    from fr.version_floor import CEILING_VERSION

    (root / f"{ARTIFACT_ROOT}/specs").mkdir(parents=True, exist_ok=True)
    (root / f"{ARTIFACT_ROOT}/specs/{_SPEC_SLUG}-design.md").write_text("# x\n")
    plan_dir = create(
        repo_root=root,
        slug=slug,
        spec=None,
        target_repo="derio-net/test",
        fr_version=f">=3.0.0,<{CEILING_VERSION}",
        phases=[PhaseSpec(number=1, title="One", tasks=())],
        prose="# x\n",
    )
    del plan_dir
    meta = root / f"{ARTIFACT_ROOT}/plans" / slug / "_meta.yaml"
    meta.write_text(meta.read_text().replace("spec: null", f"spec: {_SPEC_SLUG}-design.md"))
    if f"spec: {_SPEC_SLUG}-design.md" not in meta.read_text():
        meta.write_text(meta.read_text() + f"spec: {_SPEC_SLUG}-design.md\n")
    for e in _leftover_pair("plan", "note-plan", phase=1):
        append_journal_entry(journal_path(root, "plan", slug), slug, e)
    for e in _leftover_pair("spec", "note-spec"):
        append_journal_entry(journal_path(root, "spec", _SPEC_SLUG), _SPEC_SLUG, e)
    return root


def _journal_check(*extra: str):  # type: ignore[no-untyped-def]
    from fr.cli import app
    from typer.testing import CliRunner

    return CliRunner().invoke(app, ["journal", "check", "--scope", "plan", "--slug", "P", *extra])


@pytest.mark.usefixtures("_no_orphan_check")
class TestJournalCheckLeftovers:
    def _repo(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
        root = tmp_path / "repo"
        root.mkdir()
        subprocess.run(["git", "init", "-q"], cwd=root, check=True)
        monkeypatch.chdir(root)
        return _plan_with_leftovers(root)

    def test_a_leftover_in_the_plan_or_spec_journal_fails_require_reviews(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._repo(tmp_path, monkeypatch)
        res = _journal_check("--require-reviews")
        assert res.exit_code != 0, res.output
        flat = " ".join(res.output.split())
        assert "plan/P/note-plan" in flat
        assert f"spec/{_SPEC_SLUG}/note-spec" in flat
        assert "--resolves note-plan --state open" in flat  # fix it: reopen first
        assert "--state out-of-scope --answered-by operator" in flat  # or the operator

    def test_without_require_reviews_the_leftover_rule_does_not_fire(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        self._repo(tmp_path, monkeypatch)
        res = _journal_check()
        assert res.exit_code == 0, res.output
        assert "plan/P/note-plan" not in res.output

    def test_fixed_or_carrying_the_operator_it_passes(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        from fr.journal.model import append_journal_entry, journal_path, parse_journal

        root = self._repo(tmp_path, monkeypatch)
        plan_path = journal_path(root, "plan", "P")
        plan = parse_journal(plan_path.read_text())
        target = plan[0]
        for state in ("open", "fixed"):
            plan.append(
                resolution_entry(
                    target=target,
                    scope="plan",
                    taken={e.id for e in plan},
                    created=_T,
                    state=state,
                    body="reopened, then fixed",
                    phase=1,
                )
            )
            append_journal_entry(plan_path, "P", plan[-1])
        spec_path = journal_path(root, "spec", _SPEC_SLUG)
        spec = parse_journal(spec_path.read_text())
        append_journal_entry(
            spec_path,
            _SPEC_SLUG,
            resolution_entry(
                target=spec[0],
                scope="spec",
                taken={e.id for e in spec},
                created=_T,
                state="out-of-scope",
                body="the operator lets it stand",
                answered_by="operator",
            ),
        )
        res = _journal_check("--require-reviews")
        assert res.exit_code == 0, res.output

    def test_the_printed_reopen_and_fix_lines_work_twice(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        # review p1-r4: each reopen line carries a fresh `--id <fid>-reopen-<n>`, so a
        # finding moved back out of scope can be reopened and fixed again, through the
        # real CLI, by pasting what fr printed.
        import shlex

        from fr.cli import app
        from fr.journal.model import journal_path, parse_journal
        from typer.testing import CliRunner

        root = self._repo(tmp_path, monkeypatch)
        for cfg in (["user.email", "t@example.com"], ["user.name", "T"]):
            subprocess.run(["git", "config", *cfg], cwd=root, check=True)

        def fr(argv: list[str]):  # type: ignore[no-untyped-def]
            res = CliRunner().invoke(app, argv)
            assert res.exit_code == 0, (argv, res.output)
            return res

        def paste_fix() -> None:
            res = _journal_check("--require-reviews")
            assert res.exit_code != 0, res.output
            line = next(
                ln for ln in res.output.splitlines() if "fix it:" in ln and "note-plan" in ln
            )
            reopen, _, rest = line.split("fix it: ", 1)[1].partition("; fix it in this change; ")
            fix = rest.removeprefix("then ")
            for cmd in (reopen, fix):
                argv = shlex.split(cmd)
                assert argv[0] == "fr", cmd
                fr(argv[1:])

        paste_fix()
        fr(["journal", "resolve", "--scope", "plan", "--slug", "P", "--id", "note-plan",
            "--state", "out-of-scope", "--note", "out again"])  # fmt: skip
        paste_fix()

        ids = [e.id for e in parse_journal(journal_path(root, "plan", "P").read_text())]
        assert "note-plan-reopen-1" in ids and "note-plan-reopen-2" in ids


# --- R4: deliver, the unaccounted gate and the PR body ------------------------


def _run_state(emitted: dict[str, str]):  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    return SimpleNamespace(run="r1", steps={"s": SimpleNamespace(emitted=emitted)})


def _three_journals(root: Path) -> dict[str, str]:
    from fr.journal.model import append_journal_entry, journal_path

    for e in _leftover_pair("spec", "note-spec"):
        append_journal_entry(journal_path(root, "spec", _SPEC_SLUG), _SPEC_SLUG, e)
    for e in _leftover_pair("plan", "note-plan", phase=1):
        append_journal_entry(journal_path(root, "plan", "P"), "P", e)
    for e in _leftover_pair("debug", "note-debug"):
        append_journal_entry(journal_path(root, "debug", "D"), "D", e)
    # a true out-of-scope reviewer finding beside them: filed as today
    reviewer = JournalEntry(
        kind="finding", scope="plan", id="p1-r1", created=_T, phase=1, title="old bug",
        state="open", review_scope="out",
    )  # fmt: skip
    append_journal_entry(journal_path(root, "plan", "P"), "P", reviewer)
    append_journal_entry(
        journal_path(root, "plan", "P"),
        "P",
        resolution_entry(
            target=reviewer, scope="plan", taken={"p1-r1", "note-plan", "note-plan-resolved"},
            created=_T, state="out-of-scope", body="pre-existing",
        ),
    )  # fmt: skip
    return {
        "spec": f"{ARTIFACT_ROOT}/specs/{_SPEC_SLUG}-design.md",
        "plan": f"{ARTIFACT_ROOT}/plans/P",
        "debug": f"{ARTIFACT_ROOT}/journals/debug/D.md",
    }


def test_the_deliver_leftover_gate_refuses_naming_every_journal(tmp_path: Path) -> None:
    from fr.run.deliver import deliver_run_leftovers_gate
    from fr.run.verdict import RunRefusal

    state = _run_state(_three_journals(tmp_path))
    with pytest.raises(RunRefusal) as exc:
        deliver_run_leftovers_gate(tmp_path, state)  # type: ignore[arg-type]
    flat = " ".join(str(exc.value).split())
    assert exc.value.exit_code == 2
    for q in (f"spec/{_SPEC_SLUG}/note-spec", "plan/P/note-plan", "debug/D/note-debug"):
        assert q in flat
    assert "p1-r1" not in flat
    assert "--answered-by operator" in flat


def test_the_deliver_leftover_gate_passes_with_no_leftover(tmp_path: Path) -> None:
    from fr.run.deliver import deliver_run_leftovers_gate

    deliver_run_leftovers_gate(tmp_path, _run_state({}))  # type: ignore[arg-type]


def test_unaccounted_asks_no_filing_for_a_leftover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.record import pr_body

    monkeypatch.setattr(pr_body, "_has_tracker", lambda _root: True)
    monkeypatch.setattr(pr_body, "_forge_lists_issues", lambda _root: True)
    state = _run_state(_three_journals(tmp_path))
    left = pr_body.unaccounted(tmp_path, state, None)  # type: ignore[arg-type]
    assert [(x.kind, x.id) for x in left] == [("finding", "p1-r1")]


def test_the_pr_bodys_out_of_scope_section_holds_no_leftover(tmp_path: Path) -> None:
    from fr.record.pr_body import _findings

    inside, outside, _defects = _findings(tmp_path, _run_state(_three_journals(tmp_path)))  # type: ignore[arg-type]
    assert any("`p1-r1`" in line for line in outside)
    for fid in ("note-spec", "note-plan", "note-debug"):
        assert not any(f"`{fid}`" in line for line in outside)
        assert any(f"`{fid}`" in line and "leftover" in line for line in inside)


# --- R5: filing ----------------------------------------------------------------


def _filing_repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, gh: object) -> Path:
    from fr.journal.model import append_journal_entry, journal_path

    from tests.unit.test_journal_file import SLUG
    from tests.unit.test_journal_file import _repo as file_repo

    root = file_repo(tmp_path, monkeypatch, gh)  # type: ignore[arg-type]
    for e in _leftover_pair("spec", "note-x"):
        append_journal_entry(journal_path(root, "spec", SLUG), SLUG, e)
    subprocess.run(["git", "-C", str(root), "commit", "-qam", "leftover"], check=True)
    return root


def test_journal_file_refuses_a_leftover_and_files_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_journal_file import ListingGh, _created, _file

    gh = ListingGh()
    _filing_repo(tmp_path, monkeypatch, gh)
    res = _file("note-x")
    assert res.exit_code == 2, res.output
    flat = " ".join(res.output.split())
    assert "note-x" in flat
    assert "--resolves note-x --state open" in flat
    assert "--state out-of-scope --answered-by operator" in flat
    assert _created(gh) == []


def test_journal_file_still_files_a_reviewer_out_finding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from tests.unit.test_journal_file import ListingGh, _created, _file

    gh = ListingGh()
    _filing_repo(tmp_path, monkeypatch, gh)
    res = _file("s1")
    assert res.exit_code == 0, res.output
    assert len(_created(gh)) == 1


def test_archive_files_a_leftover_saying_it_is_an_unauthorized_leftover(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.archive_followups import file_open_ends, open_ends

    from tests.unit.test_journal_file import OWN, SLUG, ListingGh, _created

    gh = ListingGh()
    root = _filing_repo(tmp_path, monkeypatch, gh)
    ends = {e.id: e for e in open_ends(root, [("spec", SLUG)])}
    assert ends["note-x"].leftover is True
    assert ends["s1"].leftover is False
    file_open_ends(root, [ends["note-x"], ends["s1"]], gh, OWN)  # type: ignore[arg-type]
    bodies = {kw["title"]: kw["body"] for kw in _created(gh)}
    first = bodies[ends["note-x"].title].splitlines()[0]
    assert "unauthorized leftover" in first.lower()
    assert bodies[ends["s1"].title].splitlines()[0] == ends["s1"].body.strip()
