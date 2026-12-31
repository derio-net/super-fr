"""The PR body's verification sections and the premature-close gate (spec
2026-10-06-verification-strategies §D, R12, R15)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from click.exceptions import Exit
from fr.acceptance.model import Matrix, Row
from fr.record.pr_body import (
    REQUIRED_SECTIONS,
    closing_refs,
    normalize_issue_ref,
    premature_closes,
    render_pr_body,
    shared_closing_keywords,
)
from fr.run.model import load_run_state

from tests.unit.acceptance_helpers import write_matrix_fragments
from tests.unit.test_verification_walk import RUN, SPEC_REF, _git, _repo

IDENTITY = ("o", "proj")


def _row(rid: str, *, verify: str | None = None, issues: tuple[str, ...] = (), walks=()) -> Row:
    return Row(
        id=rid,
        capability="c",
        acceptance=f"{rid} works",
        origin=(f"{SPEC_REF}#R1",),
        # Not an owed status: an owed row's `issues:` is its tracking issue, held
        # open on its own (exit-gates p3-r5) — these tests isolate `holds_open`.
        status="ci",
        verify=verify,
        issues=issues,
        walks=walks,
    )


def _live(row: Row) -> bool:
    return row.verify == "live" and not row.walks


# --- closing_refs ---------------------------------------------------------------


def test_closing_refs_pairs_each_reference_with_the_keyword_before_it() -> None:
    body = "Closes #1\nFixes: o/r#2 and resolves https://github.com/o/r/issues/3\n"

    assert closing_refs(body) == [
        ("Closes #1", "Closes", "#1"),
        ("Fixes: o/r#2 and resolves https://github.com/o/r/issues/3", "Fixes", "o/r#2"),
        (
            "Fixes: o/r#2 and resolves https://github.com/o/r/issues/3",
            "resolves",
            "https://github.com/o/r/issues/3",
        ),
    ]


@pytest.mark.parametrize(
    "body",
    [
        "```\nCloses #1\n```\n",
        "Quoting `Closes #1` here\n",
        "See #1 for context\n",
        "<!-- rendered by fr for run r1; edit above this line only -->\n- p1 fixed → #4\n",
        "Fixes the parser\n",
    ],
)
def test_closing_refs_skips_code_mentions_and_fr_renders(body: str) -> None:
    assert closing_refs(body) == []


def test_shared_closing_keywords_is_unchanged_by_the_factoring() -> None:
    [(bad, fixed)] = shared_closing_keywords("Closes #1, o/r#2 and #3\n")

    assert bad == "Closes #1, o/r#2 and #3"
    assert fixed == ["Closes #1", "Closes o/r#2", "Closes #3"]


# --- normalisation (no forge call) -------------------------------------------------


@pytest.mark.parametrize(
    ("written", "want"),
    [
        ("#7", "o/proj#7"),
        ("other/repo#7", "other/repo#7"),
        ("https://github.com/other/repo/issues/7", "other/repo#7"),
        ("https://gitlab.example.com/other/repo/-/issues/7", "other/repo#7"),
        ("https://gitlab.example.com/grp/sub/repo/-/issues/7", "grp/sub/repo#7"),
        ("nonsense", None),
    ],
)
def test_references_normalise_to_owner_repo_number(written: str, want: str | None) -> None:
    assert normalize_issue_ref(written, IDENTITY) == want


# --- premature_closes ----------------------------------------------------------------


def test_a_close_of_an_issue_a_live_row_holds_open_is_reported_with_the_refs_fix() -> None:
    matrix = Matrix(
        rows=(
            _row("held", verify="live", issues=("o/proj#7",)),
            _row("free", verify="candidate", issues=("o/proj#8",)),
        )
    )
    body = "Closes #7\nFixes o/proj#8\nCloses https://github.com/o/proj/issues/7\n"

    found = premature_closes(body, matrix, IDENTITY, _live)

    assert [(p.line, p.ref, p.rows, p.fix) for p in found] == [
        ("Closes #7", "o/proj#7", ("held",), "Refs o/proj#7"),
        (
            "Closes https://github.com/o/proj/issues/7",
            "o/proj#7",
            ("held",),
            "Refs o/proj#7",
        ),
    ]


def test_a_walk_verified_row_no_longer_holds_its_issue() -> None:
    from fr.acceptance.model import Walk

    walk = Walk(
        strategy="live", harness="h", model="m", outcome="pass", at="2026-10-06", evidence="n"
    )
    matrix = Matrix(rows=(_row("done", verify="live", issues=("o/proj#7",), walks=(walk,)),))

    assert premature_closes("Closes #7\n", matrix, IDENTITY, _live) == []


@pytest.mark.parametrize(
    "body",
    [
        # fr's own render is part of the body GitHub reads: a finding title
        # carrying a keyword closes on merge as surely as the prose does.
        "Summary.\n<!-- rendered by fr for run r1; edit above this line only -->\n"
        "- `p1-r1` (plan) — Fixes #7 — **fixed**\n",
        "Closes GH-7\n",
        "closes gh-7\n",
        "Closes O/Proj#7\n",
        "Closes https://github.com/O/PROJ/issues/7\n",
    ],
)
def test_every_spelling_github_closes_on_is_seen(body: str) -> None:
    """Review p3-r4: the gate must read the body as GitHub does — the whole
    of it, `GH-<n>` refs, and owner/repo case-insensitively."""
    matrix = Matrix(rows=(_row("held", verify="live", issues=("O/proj#7",)),))

    found = premature_closes(body, matrix, IDENTITY, _live)

    assert [(p.ref, p.rows) for p in found] == [("o/proj#7", ("held",))]


def test_shared_closing_keywords_still_skips_frs_render() -> None:
    body = "<!-- rendered by fr for run r1; edit above this line only -->\n- Fixes #1 and #2\n"

    assert shared_closing_keywords(body) == []


def test_a_mention_without_a_keyword_is_not_a_close() -> None:
    matrix = Matrix(rows=(_row("held", verify="live", issues=("o/proj#7",)),))

    assert premature_closes("Refs #7\nSee #7\n", matrix, IDENTITY, _live) == []


# --- the sections ---------------------------------------------------------------------


def test_the_pre_merge_section_is_required_and_precedes_the_post_merge_one() -> None:
    assert REQUIRED_SECTIONS.index("## Pre-merge verification owed") < REQUIRED_SECTIONS.index(
        "## Post-merge verification owed"
    )


def _matrix(root: Path, rows: list[dict[str, object]]) -> None:
    base = {"capability": "c", "origin": [f"{SPEC_REF}#R1"], "status": "not-implemented"}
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
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "matrix", "--no-verify")


def _body(root: Path) -> str:
    return render_pr_body(root, load_run_state(root, RUN))


def _with_ops(root: Path, ops: str) -> None:
    """The run's plan, holding *ops* as its `ops.yaml`."""
    from fr.artifacts.paths import ARTIFACT_ROOT
    from fr.run.model import StepRecord, save_run_state

    plan = f"{ARTIFACT_ROOT}/plans/p"
    (root / plan).mkdir(parents=True)
    (root / plan / "ops.yaml").write_text(ops)
    state = load_run_state(root, RUN)
    steps = {**state.steps, "plan": StepRecord(state="done", emitted={"plan": plan})}
    save_run_state(root, state.model_copy(update={"steps": steps}))


def _pre(root: Path) -> str:
    return _body(root).split("## Pre-merge verification owed")[1].split("## Post-merge")[0]


def test_a_covered_row_names_its_ops_and_the_one_gate_command(tmp_path: Path) -> None:
    """Spec 2026-12-batch-premerge-ops-coverage R23: no hand-assembled walk or install line,
    and no checkbox: the op walks the row, and `fr ops gate` runs the op."""
    root = _repo(tmp_path)
    _matrix(
        root,
        [
            {"id": "client-row", "verify": "client-live"},
            {"id": "scripted", "verify": "candidate"},
            {"id": "after", "verify": "live"},
        ],
    )
    _with_ops(
        root,
        "schema_version: 4\nops:\n"
        "  - {id: walk-client-row, summary: Walk it, phase: pre-merge, check: proof,"
        " rows: [client-row]}\n",
    )

    body = _body(root)

    pre = body.split("## Pre-merge verification owed")[1].split("## Post-merge")[0]
    assert "`client-row` (client-live)" in pre and "`walk-client-row`" in pre
    assert f"`fr ops gate --run {RUN} --gate ops-pre`" in pre
    assert "fr verification walk" not in pre and "candidate-install" not in pre
    assert "- [ ]" not in pre
    assert "scripted" not in pre and "`after`" not in pre  # agent-driven / post-merge
    post = body.split("## Post-merge verification owed")[1].split("## Proportionality")[0]
    assert "`after`" in post and "no reason recorded (legacy)" in post


def test_a_row_left_out_says_it_is_not_walked_and_why(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _matrix(root, [{"id": "pr-row", "verify": "prerelease"}])
    _with_ops(root, "schema_version: 4\nrows_without_op: {pr-row: only a lab can walk it}\n")

    pre = _pre(root)

    assert "`pr-row` (prerelease)" in pre
    assert "not walked before this merge: only a lab can walk it" in pre
    assert "fr ops gate" not in pre and "- [ ]" not in pre


def test_a_run_with_no_operator_row_renders_none(tmp_path: Path) -> None:
    root = _repo(tmp_path)

    pre = _body(root).split("## Pre-merge verification owed")[1].split("## Post-merge")[0]

    assert pre.strip() == "None."


# --- the gate ---------------------------------------------------------------------------


def _gate(root: Path, live: str) -> None:
    from fr.commands import run_cmd
    from fr.run import deliver

    with run_cmd._refusals():
        deliver.refuse_premature_closes(root, load_run_state(root, RUN), live)


def test_the_gate_refuses_a_premature_close_printing_the_line_and_the_fix(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    root = _repo(tmp_path)
    _matrix(root, [{"id": "after", "verify": "live", "issues": ["o/proj#7"]}])

    with pytest.raises(Exit) as exc:
        _gate(root, "Summary\n\nCloses #7\n")

    assert exc.value.exit_code == 2
    err = capsys.readouterr().err.replace("\n", " ")
    assert "Closes #7" in err and "Refs o/proj#7" in err and "after" in err


def test_the_gate_passes_refs_and_unrelated_closes(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _matrix(root, [{"id": "after", "verify": "live", "issues": ["o/proj#7"]}])

    _gate(root, "Refs #7\nCloses #9\n")  # no raise


def test_the_gate_is_inert_without_a_matrix_citing_an_issue(tmp_path: Path) -> None:
    root = _repo(tmp_path)  # rows cite no issue

    _gate(root, "Closes #7\n")  # no raise, and no identity lookup needed


def test_a_walk_verified_row_lets_the_close_through(tmp_path: Path) -> None:
    root = _repo(tmp_path)
    _matrix(
        root,
        [
            {
                "id": "after",
                "verify": "live",
                "status": "walked",
                "issues": ["o/proj#7"],
                "walks": [
                    {
                        "strategy": "live",
                        "harness": "h",
                        "model": "m",
                        "outcome": "pass",
                        "at": "2026-10-06T00:00:00+00:00",
                        "evidence": "note",
                    }
                ],
            }
        ],
    )

    _gate(root, "Closes #7\n")


@pytest.mark.parametrize(
    ("written", "host", "want"),
    [
        ("https://github.com/o/proj/issues/7", "github.com", "o/proj#7"),
        ("https://GitHub.com/o/proj/issues/7", "github.com", "o/proj#7"),
        ("https://evil.example/o/proj/issues/7", "github.com", None),
        ("https://github.com.evil.example/o/proj/issues/7", "github.com", None),
        ("https://github.com/o/proj/issues/7", "", None),  # the forge host is unknown
        ("#7", "", "o/proj#7"),
        ("o/proj#7", "github.com", "o/proj#7"),
    ],
)
def test_a_url_on_another_host_does_not_normalise_when_the_host_is_given(
    written: str, host: str, want: str | None
) -> None:
    """super-fr#1488: `_URL_REF` kept only the path, so a lookalike URL on any host
    normalised to this repo's issue. Given the forge host, a URL on another host (or
    any URL, when the host is unknown) names no issue here."""
    assert normalize_issue_ref(written, IDENTITY, host=host) == want


def test_with_gates_off_the_body_still_lists_the_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p1-r2: R8 turns off the refusals, never the row's trace in the body."""
    root = _repo(tmp_path)
    _matrix(root, [{"id": "client-row", "verify": "client-live"}])
    monkeypatch.setattr("fr.settings.disabled", lambda r, f: f == "gates")
    pre = _pre(root)
    assert "`client-row` (client-live)" in pre and "artifacts.gates: off" in pre


def test_a_strategy_that_does_not_resolve_is_printed(tmp_path: Path) -> None:
    """p1-r4: a misspelled strategy is said, never `None.`."""
    root = _repo(tmp_path)
    _matrix(root, [{"id": "typo", "verify": "client-lvie"}])
    pre = _pre(root)
    assert "`typo` (client-lvie)" in pre and "does not resolve" in pre


def test_a_walked_row_with_a_reason_reads_as_walked() -> None:
    """p1-r9: a reason on a walked row never makes the body say it was not walked."""
    from fr.ops.coverage import OwedRow, coverage
    from fr.record.pr_body import pre_merge_rows_lines

    walked = OwedRow("done", "prerelease", walked=True, acceptance="it holds")
    (line,) = pre_merge_rows_lines(coverage([walked], [], {"done": "a lab walked it"}, None), "r")
    assert "— walked" in line and "not walked" not in line
