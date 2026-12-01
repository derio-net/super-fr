"""`fr.run.review_return` — the `review-findings` block a phase reviewer ends
its return with, read out of its final message (spec
2026-10-02-opencode-observe-2 §E, R7)."""

from __future__ import annotations

import pytest
from fr.run.review_return import (
    ReviewFindingsBlockError,
    parse_review_findings,
    review_findings_rule,
)


def test_a_block_parses_to_id_scope_summary() -> None:
    text = "Reviewed phase 2.\n\n```review-findings\np2a-r1 | in | x\np2a-r2 | out | y | z\n```\n"
    assert parse_review_findings(text) == [("p2a-r1", "in", "x"), ("p2a-r2", "out", "y | z")]


def test_none_is_an_empty_block_and_no_block_is_none() -> None:
    assert parse_review_findings("Done.\n\n```review-findings\nnone\n```") == []
    assert parse_review_findings("Reviewed phase 2 and found nothing to raise.") is None


def test_a_plain_findings_fence_is_not_the_block() -> None:
    """`findings` is the step's DERIVED evidence; the reviewer's fence is
    `review-findings`, so the two are never confused (spec §E)."""
    assert parse_review_findings("```findings\np2-r1 | in | x\n```") is None


def test_the_trailing_block_is_the_one_read() -> None:
    text = (
        "```review-findings\np1-r1 | in | old\n```\nthen\n```review-findings\np2-r1 | in | new\n```"
    )
    assert parse_review_findings(text) == [("p2-r1", "in", "new")]


@pytest.mark.parametrize(
    "line",
    [
        "p2-r1 | maybe | bad scope",
        "p2-r1 | in",
        "p2-r1 in x",
        "finding-1 | in | not the brief's id",
        "p2ab-r1 | in | two letters",
        "p2-r1 | in |",
    ],
)
def test_a_malformed_line_raises_naming_it(line: str) -> None:
    with pytest.raises(ReviewFindingsBlockError, match="review-findings block"):
        parse_review_findings(f"```review-findings\n{line}\n```")


def test_an_empty_block_is_malformed() -> None:
    with pytest.raises(ReviewFindingsBlockError, match="review-findings block"):
        parse_review_findings("```review-findings\n```")


def test_the_rule_names_the_fence_and_this_phases_ids() -> None:
    rule = review_findings_rule(3)
    assert "```review-findings" in rule
    assert "p3-r<k>" in rule and "p3a-r<k>" in rule
    assert "none" in rule
    # p2-r3: the check accepts a finding journaled against this phase OR LATER.
    assert "for phase 3 or a later phase" in " ".join(rule.split())
    # The rule's own example parses with the parser it prescribes for.
    example = rule[rule.index("```review-findings") :]
    assert parse_review_findings(example) == [("p3-r1", "in", "<one-line summary>")]


def test_an_id_repeated_within_one_block_is_malformed() -> None:
    """Review p2-r1: one reviewer listing an id twice is a malformed block, not
    two reviewers returning the same id."""
    text = "```review-findings\np2-r1 | in | a\np2-r1 | out | b\n```"
    with pytest.raises(ReviewFindingsBlockError, match="p2-r1.*more than once"):
        parse_review_findings(text)


def test_a_lens_grammar_accepts_lens_ids_and_refuses_phase_ids() -> None:
    """Spec 2026-11-12-review-lenses §3.C: the id grammar is an argument, the
    phase grammar its default."""
    from fr.lenses.review import LENS_FINDING_ID_RE

    text = "```review-findings\nl-security-r1 | in | x\n```"
    assert parse_review_findings(text, id_re=LENS_FINDING_ID_RE) == [("l-security-r1", "in", "x")]
    with pytest.raises(ReviewFindingsBlockError, match="l-<lens>-r<k>"):
        parse_review_findings(
            "```review-findings\np2-r1 | in | x\n```",
            id_re=LENS_FINDING_ID_RE,
            id_hint="l-<lens>-r<k>",
        )
    with pytest.raises(ReviewFindingsBlockError, match="p<N>-r<k>"):
        parse_review_findings(text)


# --- spec 2026-11-29-batch-ci-evidence-truth R8-R10: every reviewer's grammar ----


@pytest.mark.parametrize("fid", ["d-r1", "d-r12"])
def test_the_debug_grammar_accepts_d_r_ids(fid: str) -> None:
    from fr.run.review_return import DEBUG_FINDING_ID_RE

    assert DEBUG_FINDING_ID_RE.match(fid)


@pytest.mark.parametrize("fid", ["p1-r1", "d-r0", "d-1", "s1"])
def test_the_debug_grammar_refuses_other_ids(fid: str) -> None:
    from fr.run.review_return import DEBUG_FINDING_ID_RE

    assert DEBUG_FINDING_ID_RE.match(fid) is None


@pytest.mark.parametrize("fid", ["s1", "s10"])
def test_the_spec_grammar_accepts_s_ids(fid: str) -> None:
    from fr.run.review_return import SPEC_FINDING_ID_RE

    assert SPEC_FINDING_ID_RE.match(fid)


@pytest.mark.parametrize("fid", ["s0", "d-r1", "p1-r1", "s1a"])
def test_the_spec_grammar_refuses_other_ids(fid: str) -> None:
    from fr.run.review_return import SPEC_FINDING_ID_RE

    assert SPEC_FINDING_ID_RE.match(fid) is None


def test_the_rule_for_a_debug_target_names_d_ids_and_the_debug_journal() -> None:
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.review_return import DEBUG_FINDING_ID_RE, review_findings_rule_for

    rule = review_findings_rule_for(EvidenceTarget("debug", None))
    flat = " ".join(rule.split())
    assert "```review-findings" in rule and "d-r<k>" in rule and "none" in rule
    assert "debug journal" in flat and "p<N>" not in rule
    example = rule[rule.index("```review-findings") :]
    assert parse_review_findings(example, id_re=DEBUG_FINDING_ID_RE) == [
        ("d-r1", "in", "<one-line summary>")
    ]


def test_the_rule_for_a_spec_target_names_s_ids_and_the_spec_journal() -> None:
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.review_return import SPEC_FINDING_ID_RE, review_findings_rule_for

    rule = review_findings_rule_for(EvidenceTarget("spec", None))
    flat = " ".join(rule.split())
    assert "```review-findings" in rule and "s<k>" in rule and "none" in rule
    assert "spec journal" in flat and "since this step opened" in flat
    example = rule[rule.index("```review-findings") :]
    assert parse_review_findings(example, id_re=SPEC_FINDING_ID_RE) == [
        ("s1", "in", "<one-line summary>")
    ]


def test_the_rule_for_a_phase_target_is_the_phase_rule() -> None:
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.review_return import review_findings_rule_for

    assert review_findings_rule_for(EvidenceTarget("plan", 4)) == review_findings_rule(4)


def test_the_feature_target_has_no_rule() -> None:
    from fr.run.evidence.target import EvidenceTarget
    from fr.run.review_return import review_findings_rule_for

    with pytest.raises(ValueError, match="lens"):
        review_findings_rule_for(EvidenceTarget("plan", None, feature=True))


def test_a_block_in_another_reviews_grammar_is_foreign() -> None:
    """Phase 3 review: an unnamed child's phase block reviewed a phase, not this spec
    review; a block malformed in every grammar is not foreign (it is refused)."""
    from fr.run.evidence.review import _foreign_block
    from fr.run.review_return import FINDING_ID_RE, SPEC_FINDING_ID_RE

    phase_block = "x\n\n```review-findings\np2a-r1 | in | y\n```"
    assert _foreign_block(phase_block, SPEC_FINDING_ID_RE)
    assert not _foreign_block(phase_block, FINDING_ID_RE)
    assert not _foreign_block("```review-findings\nzz | in | y\n```", SPEC_FINDING_ID_RE)
