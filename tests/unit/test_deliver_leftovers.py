"""`deliver` accounts for leftovers (spec 2026-10-14 exit-gates R9, R11, §C).

R9: an out-of-scope finding, an owed journal entry, an owed row citing the spec
and a narrowing decision are each refused until accounted for, each printed
with the command that accounts for it. R11: `Closes #n` is refused when a gated
row cites #n, and when a narrowing decision the operator did not answer names it.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from click.exceptions import Exit
from fr.acceptance.model import Matrix, Row
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.commands import run_cmd
from fr.journal.model import JournalEntry, append_journal_entry, journal_path, owed_body
from fr.record.pr_body import premature_closes, unaccounted
from fr.run import deliver
from fr.run.model import load_run_state
from fr.verification.exit import Exit as RunExit
from fr.verification.exit import run_exit

from tests.unit.acceptance_helpers import write_matrix_fragments
from tests.unit.config_paths import profiles_file
from tests.unit.test_verification_walk import RUN, SPEC, SPEC_REF, _git, _repo

IDENTITY = ("o", "proj")
STAMP = "2026-10-14T00:00:00+00:00"


def _rows(root: Path, rows: list[dict[str, object]]) -> None:
    base = {"capability": "c", "origin": [f"{SPEC_REF}#R1"]}
    write_matrix_fragments(
        root,
        yaml.safe_dump(
            {
                "schema_version": 4,
                "org": "o",
                "repo": "proj",
                "rows": [{**base, "acceptance": f"{r['id']} works", **r} for r in rows],
            }
        ),
    )


def _spec(root: Path, section: str) -> None:
    (root / SPEC).write_text(f"# S\n\n## Verification\n\n{section}")


def _journal(root: Path, *entries: JournalEntry) -> None:
    path = journal_path(root, "spec", "s")
    for e in entries:
        append_journal_entry(path, "s", e)


def _commit(root: Path) -> None:
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "seed", "--no-verify")


def _leftovers(root: Path):
    state = load_run_state(root, RUN)
    return unaccounted(root, state, run_exit(root, state))


def _out_of_scope(fid: str = "s1") -> tuple[JournalEntry, JournalEntry]:
    # A spec reviewer's finding it tagged `out`: truly out of scope, so it is filed. A
    # run-authored id, or a reviewer's `in`, would be a leftover (spec
    # 2026-12-01-run-leftovers-phase R1), which is fixed or answered, never filed.
    return (
        JournalEntry(
            kind="finding", scope="spec", id=fid, created=STAMP, title="old bug", state="open",
            review_scope="out",
        ),
        JournalEntry(
            kind="finding", scope="spec", id=f"{fid}-resolved", created=STAMP,
            title=f"resolves {fid}", state="open", resolves=fid, out_of_scope=True,
        ),
    )  # fmt: skip


def _owed(oid: str = "o1") -> JournalEntry:
    return JournalEntry(
        kind="owed", scope="spec", id=oid, created=STAMP, title="walk it",
        body=owed_body(what="walk", why="main", how="resolve", key="spec:s#step1"),
    )  # fmt: skip


def _narrowing(did: str = "d1", **kw: object) -> JournalEntry:
    return JournalEntry(
        kind="decision", scope="spec", id=did, created=STAMP, title="ships half",
        narrows=("#4",), **kw,  # type: ignore[arg-type]
    )  # fmt: skip


# --- R9: unaccounted ---------------------------------------------------------------


def test_each_kind_of_leftover_is_listed_with_its_fix(tmp_path: Path) -> None:
    root = _repo(tmp_path, rows={"owed-row": None})
    _rows(root, [{"id": "owed-row", "status": "walk-owed", "verify": "candidate"}])
    _journal(root, *_out_of_scope(), _owed(), _narrowing())
    _commit(root)

    found = {(left.kind, left.id): left for left in _leftovers(root)}

    assert set(found) == {
        ("finding", "s1"),
        ("owed", "o1"),
        ("row", "owed-row"),
        ("narrowing", "d1"),
    }
    for key in [("finding", "s1"), ("owed", "o1"), ("narrowing", "d1")]:
        assert f"fr journal file --scope spec --slug s --id {key[1]}" in found[key].fix
    row_fix = found[("row", "owed-row")].fix
    assert "fr verification set --run w1 --row owed-row --gate tester" in row_fix
    assert "fr acceptance set-status --id owed-row --status walk-owed --issue" in row_fix


def test_an_open_owed_entry_counts_as_recorded_when_the_forge_cannot_list_issues(
    tmp_path: Path,
) -> None:
    """R13: an owed entry on a forge whose adapter cannot list issues (a GitLab origin,
    declared as such) stays in the journal, as under `forge.issues: off`; `deliver` does
    not ask for it to be filed. Nothing is monkeypatched: the adapter decides."""
    root = _repo(tmp_path, rows={})
    _journal(root, *_out_of_scope(), _owed())
    _commit(root)
    assert ("owed", "o1") in {(left.kind, left.id) for left in _leftovers(root)}

    _git(root, "remote", "add", "origin", "https://gitlab.example.com/acme/widgets.git")
    (root / ".devcontainer").mkdir()
    profiles_file(root).write_text(
        "profiles:\n  dev:\n    purpose: x\nforge: {type: gitlab, host: gitlab.example.com}\n"
    )
    _commit(root)
    kinds = {(left.kind, left.id) for left in _leftovers(root)}
    assert ("owed", "o1") not in kinds
    assert ("finding", "s1") in kinds  # only the owed entry is let off


@pytest.mark.parametrize(
    ("backend", "api"), [("github", "graphql"), ("github", "rest"), ("gitlab", ""), ("gitea", "")]
)
def test_deliver_and_the_archive_read_one_definition_of_listing_issues(
    backend: str, api: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """R13: `deliver` asks the adapter's declaration; `fr archive` / `fr journal file`
    call `list_issues` and catch `UnsupportedForgeOperation`. One method answers both."""
    if api:
        monkeypatch.setenv("FR_FORGE_API", api)
    from fr.ghclient import UnsupportedForgeOperation, declares_unsupported
    from fr.hostclient import client_for_backend

    client = client_for_backend(backend)  # type: ignore[arg-type]
    declared = declares_unsupported(client, "list_issues")
    assert declared is (backend != "github")
    if declared:
        with pytest.raises(UnsupportedForgeOperation):
            client.list_issues("acme/widgets", "open", 1, labels=["fr:owed"])


def test_accounted_leftovers_are_not_listed(tmp_path: Path) -> None:
    root = _repo(tmp_path, rows={"gated": None, "issued": None, "walked": None})
    _spec(root, "strategy: candidate\ngate: gated=tester\n")
    _rows(
        root,
        [
            {"id": "gated", "status": "walk-owed"},
            {"id": "issued", "status": "unwired", "issues": ["o/proj#9"]},
            {"id": "walked", "status": "ci"},
        ],
    )
    s1, oos = _out_of_scope()
    deferred = JournalEntry(
        kind="finding", scope="spec", id="s1-resolved-2", created=STAMP, title="resolves s1",
        state="open", resolves="s1", tracked_by="o/proj#10",
    )  # fmt: skip
    filed = JournalEntry(
        kind="finding", scope="spec", id="o1-resolved", created=STAMP, title="resolves o1",
        state="open", resolves="o1", filed_as="o/proj#11",
    )  # fmt: skip
    files = _narrowing("d1-filed", remainder_tracked_by="o/proj#12")
    _journal(root, s1, oos, deferred, _owed(), filed, _narrowing(), files)
    _commit(root)

    assert _leftovers(root) == []


def test_under_tracking_none_only_the_gate_route_applies(tmp_path: Path) -> None:
    root = _repo(tmp_path, rows={"owed-row": None, "issued": None})
    _rows(
        root,
        [
            {"id": "owed-row", "status": "not-implemented"},
            {"id": "issued", "status": "unwired", "issues": ["o/proj#9"]},
        ],
    )
    (root / ".devcontainer").mkdir()
    profiles_file(root).write_text(
        "schema_version: 2\nprofiles:\n  dev:\n    purpose: x\ntracking: {type: none}\n"
    )
    _journal(root, *_out_of_scope(), _owed(), _narrowing())
    _commit(root)

    found = _leftovers(root)

    assert {(left.kind, left.id) for left in found} == {("row", "owed-row"), ("row", "issued")}
    for left in found:
        # No issue route; this repo has no CI, so `local` is offered (R6 of spec
        # 2026-11-14-acceptance-local-status), which needs no tracker.
        assert "fr verification set" in left.fix and "--issue" not in left.fix


def _row_fix(root: Path, rid: str) -> str:
    return next(left.fix for left in _leftovers(root) if left.id == rid)


def test_under_ci_none_the_row_fix_offers_local_first(tmp_path: Path) -> None:
    """Spec 2026-11-14-acceptance-local-status R6: a repo with no CI is offered `local`,
    with the `--feature` flag of the issue route, before the tester gate."""
    root = _repo(tmp_path, rows={"owed-row": None})
    _rows(root, [{"id": "owed-row", "status": "unwired"}])
    _commit(root)

    fix = _row_fix(root, "owed-row")

    local = (
        "fr acceptance set-status --id owed-row --status local "
        '--level unit=<repo>:<path>#<test> --notes "<which test verifies it>" --feature '
    )
    assert fix.startswith(local), fix
    first = fix.split("  — or —  ")[0]
    issue = next(p for p in fix.split("  — or —  ") if "--issue" in p)
    assert first.rpartition("--feature ")[2] == issue.rpartition("--feature ")[2]
    assert fix.index("--status local") < fix.index("fr verification set")


def test_with_ci_the_row_fix_is_unchanged(tmp_path: Path) -> None:
    root = _repo(tmp_path, rows={"owed-row": None})
    _rows(root, [{"id": "owed-row", "status": "unwired"}])
    (root / ".github/workflows").mkdir(parents=True)
    (root / ".github/workflows/ci.yml").write_text("on: push\njobs: {}\n")
    _commit(root)

    fix = _row_fix(root, "owed-row")

    assert "--status local" not in fix
    assert fix.startswith("fr verification set --run w1 --row owed-row --gate tester")


def test_the_deliver_gate_refuses_printing_every_leftover_and_its_fix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path, rows={})
    _journal(root, *_out_of_scope())
    _commit(root)

    with pytest.raises(Exit) as exc:
        with run_cmd._refusals():
            deliver.deliver_leftovers_gate(root, load_run_state(root, RUN))

    assert exc.value.exit_code == 2
    err = capsys.readouterr().err.replace("\n", " ")
    assert "s1" in err and "fr journal file --scope spec --slug s --id s1" in err


# --- R11: premature_closes ---------------------------------------------------------


def _row(rid: str, *, verify: str | None, issues: tuple[str, ...], status: str = "ci") -> Row:
    return Row(
        id=rid,
        capability="c",
        acceptance=f"{rid} works",
        origin=(f"{SPEC_REF}#R1",),
        status=status,
        verify=verify,
        issues=issues,
    )


def _exit(row_gates: dict[str, str]) -> RunExit:
    return RunExit(
        kinds=frozenset({"candidate"}),
        run_gate="none",
        gates=frozenset(g for g in row_gates.values() if g != "none"),
        gated_rows=(),
        rank=1,
        rows=(),
        row_gates=row_gates,
        row_kinds={},
        run_kind="candidate",
    )


def _never(_row: Row) -> bool:
    return False


def test_a_close_over_a_gated_rows_issue_is_refused_even_when_pre_merge() -> None:
    matrix = Matrix(rows=(_row("gated", verify="candidate", issues=("o/proj#7",)),))

    found = premature_closes(
        "Closes #7\n", matrix, IDENTITY, _never, exit=_exit({"gated": "tester"})
    )

    assert [(p.ref, p.rows, p.fix) for p in found] == [("o/proj#7", ("gated",), "Refs o/proj#7")]


def test_a_pre_merge_gate_holds_nothing() -> None:
    matrix = Matrix(rows=(_row("rev", verify="candidate", issues=("o/proj#7",)),))
    assert (
        premature_closes("Closes #7\n", matrix, IDENTITY, _never, exit=_exit({"rev": "owner"}))
        == []
    )


def test_a_narrowing_the_operator_did_not_answer_holds_its_issue_open() -> None:
    found = premature_closes(
        "Closes #4\nCloses #5\n",
        Matrix(),
        IDENTITY,
        _never,
        narrowings=(_narrowing(), _narrowing("d2", decided_by="operator").model_copy(
            update={"narrows": ("#5",)}
        )),
    )  # fmt: skip

    assert [(p.ref, p.decisions, p.fix) for p in found] == [("o/proj#4", ("d1",), "Refs o/proj#4")]


# --- review p3-r5: an owed row's tracking issue ---------------------------------------


@pytest.mark.parametrize("status", ["not-implemented", "unwired", "walk-owed"])
def test_p3_r5_a_close_over_an_owed_rows_tracking_issue_is_refused(status: str) -> None:
    matrix = Matrix(rows=(_row("owed", verify="candidate", issues=("o/proj#9",), status=status),))

    found = premature_closes("Closes #9\n", matrix, IDENTITY, _never)

    assert [(p.ref, p.tracks, p.fix) for p in found] == [("o/proj#9", ("owed",), "Refs o/proj#9")]


def test_p3_r5_a_finished_rows_issue_may_close() -> None:
    matrix = Matrix(rows=(_row("done", verify="candidate", issues=("o/proj#9",)),))
    assert premature_closes("Closes #9\n", matrix, IDENTITY, _never) == []


# --- review p3-r4: a journal that does not parse ------------------------------------


@pytest.mark.parametrize("gate", ["leftovers", "closes"])
def test_p3_r4_an_unparseable_journal_refuses_the_deliver_gates_naming_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], gate: str
) -> None:
    root = _repo(tmp_path, rows={})
    _rows(root, [{"id": "r", "status": "ci", "issues": ["o/proj#1"]}])
    path = journal_path(root, "spec", "s")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        "# Journal: s\n<!-- fr:journal kind=finding scope=spec id=f1 created=x -->\n"
        "### f1 · finding · no state\n"
    )
    _commit(root)
    state = load_run_state(root, RUN)

    with pytest.raises(Exit) as exc:
        if gate == "leftovers":
            with run_cmd._refusals():
                deliver.deliver_leftovers_gate(root, state)
        else:
            with run_cmd._refusals():
                deliver.refuse_premature_closes(root, state, "Closes #4\n")

    assert exc.value.exit_code == 2
    err = capsys.readouterr().err.replace("\n", " ")
    assert f"{ARTIFACT_ROOT}/journals/specs/s.md" in err and "does not parse" in err


def test_the_gate_refuses_a_gated_row_close_under_a_remap_to_pre_merge(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path, rows={"r1": None})
    (root / ".fr/triage.yaml").write_text("exit:\n  gates:\n    candidate: tester\n")
    _rows(root, [{"id": "r1", "status": "ci", "verify": "candidate", "issues": ["o/proj#7"]}])
    _commit(root)

    with pytest.raises(Exit):
        with run_cmd._refusals():
            deliver.refuse_premature_closes(root, load_run_state(root, RUN), "Closes #7\n")
    assert "Refs o/proj#7" in capsys.readouterr().err.replace("\n", " ")


def test_the_gate_still_refuses_an_unwalked_post_merge_row_under_a_remap_to_none(
    tmp_path: Path,
) -> None:
    root = _repo(tmp_path, rows={"r1": None})
    (root / ".fr/triage.yaml").write_text("exit:\n  gates:\n    live: none\n")
    _rows(root, [{"id": "r1", "status": "walk-owed", "verify": "live", "issues": ["o/proj#7"]}])
    _commit(root)

    with pytest.raises(Exit):
        with run_cmd._refusals():
            deliver.refuse_premature_closes(root, load_run_state(root, RUN), "Closes #7\n")


def test_the_gate_refuses_a_close_over_an_unanswered_narrowing(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path, rows={})
    _journal(root, _narrowing())
    _commit(root)

    with pytest.raises(Exit):
        with run_cmd._refusals():
            deliver.refuse_premature_closes(root, load_run_state(root, RUN), "Closes #4\n")
    err = capsys.readouterr().err.replace("\n", " ")
    assert "d1" in err and "Refs o/proj#4" in err


def test_an_unreadable_ci_declaration_offers_no_local(tmp_path: Path) -> None:
    """Lens docs-accuracy r5: `local` is offered only when fr KNOWS the repo has no CI;
    a services file it cannot read fails closed, as `ci` does."""
    root = _repo(tmp_path, rows={"owed-row": None})
    _rows(root, [{"id": "owed-row", "status": "unwired"}])
    (root / ".devcontainer").mkdir()
    profiles_file(root).write_text(
        "schema_version: 2\nprofiles:\n  dev:\n    purpose: x\nci: {type: bogus}\n"
    )
    _journal(root, *_out_of_scope(), _owed(), _narrowing())
    _commit(root)

    assert "--status local" not in _row_fix(root, "owed-row")


def test_a_row_the_pending_record_sets_names_the_record(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """gh#1456: the deliver record is applied before this gate reads the fold, so a row
    its `acceptance:` entry sets wins over the fragment; the refusal says so."""
    root = _repo(tmp_path, rows={"owed-row": None})
    _rows(root, [{"id": "owed-row", "status": "unwired"}])
    _commit(root)

    token = deliver.RECORD_ROWS.set(
        (f"{ARTIFACT_ROOT}/runs/r.records/deliver.yaml", {"owed-row": "unwired"})
    )
    try:
        with pytest.raises(Exit) as exc:
            with run_cmd._refusals():
                deliver.deliver_leftovers_gate(root, load_run_state(root, RUN))
    finally:
        deliver.RECORD_ROWS.reset(token)

    assert exc.value.exit_code == 2
    err = " ".join(capsys.readouterr().err.split())
    assert f"the record {ARTIFACT_ROOT}/runs/r.records/deliver.yaml sets this row unwired" in err
    assert "wins over the fragment" in err
    # the usual fixes still follow
    assert "--status local" in err


def test_record_rows_reads_rows_and_amendments(tmp_path: Path) -> None:
    from fr.record.apply import _record_rows
    from fr.record.model import StepRecord

    record = StepRecord.model_validate(
        {
            "run": RUN,
            "step": "deliver",
            "outcome": "done",
            "acceptance": [
                {"id": "a", "status": "unwired", "notes": "n"},
                {"row": "b", "op": "set-status", "why": "w", "status": "walk-owed", "notes": "n"},
            ],
        }  # fmt: skip
    )
    rec = tmp_path / "docs" / "deliver.yaml"
    assert _record_rows(tmp_path, record, rec) == (
        "docs/deliver.yaml",
        {"a": "unwired", "b": "walk-owed"},
    )
    assert (
        _record_rows(
            tmp_path,
            StepRecord.model_validate({"run": RUN, "step": "deliver", "outcome": "done"}),
            rec,
        )
        is None
    )
