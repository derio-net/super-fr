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
