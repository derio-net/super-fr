"""Post-merge operator steps written as spec prose (spec 2026-12-01-post-merge-steps R1-R3)."""

from __future__ import annotations

from pathlib import Path

import fr.ops.gap
import pytest
from fr.ops.prose import (
    PR_BODY_STEP_WORDS,
    SPEC_STEP_WORDS,
    ProseStep,
    names_step,
    post_merge_prose,
    prose_refusal,
    spec_prose_refusal,
)


def test_the_gap_heuristic_calls_a_kubectl_span_a_command() -> None:
    assert fr.ops.gap.span_is_command("kubectl apply -f x")


# --- R1: post_merge_prose ---------------------------------------------------------------

_FENCE = "```"


def _spec(*body: str) -> str:
    return "\n".join(["# A title", "", "## Background", "", "words", "", *body, ""])


def test_an_inline_command_under_rollout_is_one_step() -> None:
    cmd = "fr triage state import --from docs/triage --only history"
    text = _spec("## Rollout", "", f"Run `{cmd}`.")
    steps = post_merge_prose(text)
    assert steps == [
        ProseStep(
            heading="## Rollout",
            line=7,
            commands=(cmd,),
        )
    ]


@pytest.mark.parametrize("word", SPEC_STEP_WORDS)
@pytest.mark.parametrize("level", ["##", "###"])
def test_every_spec_word_names_a_step_at_level_two_and_three(word: str, level: str) -> None:
    text = _spec(f"{level} The {word.upper()} part", "", "`kubectl apply -f x.yaml`")
    steps = post_merge_prose(text)
    assert [s.commands for s in steps] == [("kubectl apply -f x.yaml",)]


def test_spec_words_are_the_requirement_list() -> None:
    assert set(SPEC_STEP_WORDS) == {
        "rollout",
        "roll-out",
        "after merge",
        "after-merge",
        "after merging",
        "after the merge",
        "once merged",
        "post-merge",
        "post merge",
        "deploy",
        "operator step",
    }
    assert set(PR_BODY_STEP_WORDS) == {
        "after merge",
        "after-merge",
        "after merging",
        "after the merge",
        "once merged",
        "post-merge",
        "post merge",
        "operator action",
        "rollout",
        "roll-out",
    }


def test_deployment_matches_through_deploy() -> None:
    steps = post_merge_prose(_spec("### Deployment", "", "`helm upgrade x ./chart`"))
    assert [s.heading for s in steps] == ["### Deployment"]


@pytest.mark.parametrize("tag", ["", "bash", "sh", "shell", "console", "zsh"])
def test_a_shell_fence_counts_each_command_line(tag: str) -> None:
    text = _spec("## Rollout", _FENCE + tag, "# a comment", "", "make deploy", "echo done", _FENCE)
    assert [s.commands for s in post_merge_prose(text)] == [("make deploy", "echo done")]


@pytest.mark.parametrize("tag", ["python", "yaml", "text"])
def test_a_fence_in_another_language_holds_no_command(tag: str) -> None:
    text = _spec("## Rollout", _FENCE + tag, "make deploy", _FENCE)
    assert post_merge_prose(text) == []


def test_the_document_title_is_never_a_section() -> None:
    text = "\n".join(["# Post-merge title", "", _FENCE, "make deploy", _FENCE, ""])
    assert post_merge_prose(text) == []


def test_a_prose_only_rollout_is_allowed() -> None:
    assert post_merge_prose(_spec("## Rollout", "", "It rolls out with the next release.")) == []


@pytest.mark.parametrize(
    "body",
    [
        ["## Test Plan", "", "1. Rollout: `kubectl apply -f x`"],
        ["## Verification", "", "`kubectl apply -f x`"],
        ["## Test Plan", "", "### Rollout", "", "`kubectl apply -f x`"],
        ["## Verification", "", "### Post-merge", _FENCE, "make deploy", _FENCE],
    ],
)
def test_the_test_plan_and_verification_are_never_searched(body: list[str]) -> None:
    assert post_merge_prose(_spec(*body)) == []


def test_a_section_ends_at_the_next_heading_of_the_same_level() -> None:
    text = _spec(
        "## Rollout",
        "",
        "### Steps",
        "",
        "`kubectl apply -f inside.yaml`",
        "",
        "## Out of scope",
        "",
        "`kubectl apply -f outside.yaml`",
    )
    assert [s.commands for s in post_merge_prose(text)] == [("kubectl apply -f inside.yaml",)]


def test_a_heading_inside_a_fence_is_not_a_heading() -> None:
    text = _spec("## Design", _FENCE, "## Rollout", "make deploy", _FENCE)
    assert post_merge_prose(text) == []


def test_names_step_is_case_insensitive() -> None:
    assert names_step("## AFTER MERGE (operator)", PR_BODY_STEP_WORDS)
    assert not names_step("## Deployment notes", PR_BODY_STEP_WORDS)


def test_the_refusal_names_spec_heading_line_commands_and_the_carrier() -> None:
    steps = [ProseStep(heading="## Rollout", line=12, commands=("make deploy", "fr x --y"))]
    msg = prose_refusal("docs/x.md", steps)
    for part in ("docs/x.md", "## Rollout", "12", "make deploy", "fr x --y", "ops.yaml", "fr ops"):
        assert part in msg


def test_spec_prose_refusal_reads_the_file(tmp_path: Path) -> None:
    clean = tmp_path / "clean.md"
    clean.write_text(_spec("## Rollout", "", "Nothing to run."))
    assert spec_prose_refusal("docs/clean.md", clean) is None
    dirty = tmp_path / "dirty.md"
    dirty.write_text(_spec("## Rollout", "", "`kubectl apply -f x`"))
    msg = spec_prose_refusal("docs/dirty.md", dirty)
    assert msg is not None and "docs/dirty.md" in msg and "kubectl apply -f x" in msg


def test_a_spec_that_is_not_utf8_or_cannot_be_opened_is_refused_naming_why(
    tmp_path: Path,
) -> None:
    """#1895: an unreadable spec used to pass here and fail later on a missing section."""
    from fr.shape import spec_shape_problem

    undecodable = tmp_path / "bad.md"
    undecodable.write_bytes(b"# spec\n\xff\xfe\n")
    msg = spec_prose_refusal("docs/bad.md", undecodable)
    assert msg is not None and "docs/bad.md" in msg and "cannot be read" in msg
    assert "utf-8" in msg and "0xff" in msg
    directory = tmp_path / "dir.md"
    directory.mkdir()
    msg = spec_prose_refusal("docs/dir.md", directory)
    assert msg is not None and "docs/dir.md cannot be read" in msg and "directory" in msg
    # the shape check leaves it to this one, so no refusal names a missing section
    assert spec_shape_problem(undecodable) is None and spec_shape_problem(directory) is None


def test_a_missing_spec_is_left_to_the_other_validators(tmp_path: Path) -> None:
    assert spec_prose_refusal("docs/missing.md", tmp_path / "missing.md") is None
