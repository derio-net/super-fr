"""The `placement` finding (spec 2026-12-docs-placement-accuracy R5-R7, R9): a page that gives
the `repo` layout as the only truth in a quiet or stealth repo."""

from __future__ import annotations

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS, OLD_ARTIFACT_ROOT
from fr.docs.placement import placement_findings, tracked_roots

ACC = KIND_DIRS["acceptance"]
PLANS = f"{ARTIFACT_ROOT}/plans/x.yaml"
FRONT = "---\ntitle: P\ncovers:\n  - src/*.py\nreviewed: 2026-12-20 x\n---\n"


def found(
    body: str, placement: str = "quiet", tracked: tuple[str, ...] = ()
) -> list[tuple[int, str]]:
    """`(line, path)` of each finding for a page `FRONT + body` (lines count from the file)."""
    out = []
    for f in placement_findings("docs/p.md", FRONT + body, placement, tracked_roots(tracked)):
        assert f.kind == "placement" and f.page == "docs/p.md"
        assert f.message.startswith(f"docs/p.md:{f.message.split(':')[1]}: ")
        out.append((int(f.message.split(":")[1]), f.paths[0]))
    return out


# Front matter is six lines, so the body's first line is line 7.
L1 = 7


@pytest.mark.parametrize("root", [ARTIFACT_ROOT, OLD_ARTIFACT_ROOT, ACC])
@pytest.mark.parametrize(
    "shape",
    [
        "Plans live in {p}.\n",
        "- plans live in {p}\n",
        "| plans | {p} |\n",
        "> plans live in {p}\n",
    ],
    ids=["paragraph", "item", "row", "quote"],
)
def test_an_unqualified_unit_naming_a_repo_root_is_reported(root: str, shape: str) -> None:
    path = f"{root}/plans/x.yaml"
    assert found("# Title\n\n" + shape.format(p=path)) == [(L1 + 2, path)]


def test_the_message_names_page_line_path_placement_and_both_fixes() -> None:
    (f,) = placement_findings("docs/p.md", FRONT + f"See {PLANS}.\n", "quiet", frozenset())
    assert f.message.startswith(f"docs/p.md:{L1}: names {PLANS}, which exists only under ")
    assert "repo placement" in f.message and "this repo is quiet" in f.message
    assert "say which placement it belongs to" in f.message
    assert "`fr settings paths`" in f.message


@pytest.mark.parametrize(
    "body",
    [
        f"Under the repo placement plans live in {PLANS}.\n",
        f"Under `repo`, plans live in {PLANS}.\n",
        f"In a quiet repo this is not {PLANS}.\n",
        f"Stealth keeps nothing in {PLANS}.\n",
        f"Not {PLANS}: the configuration space says where.\n",
        f"Not {PLANS}: see fr-config.\n",
        f"`fr settings paths` names {PLANS} or another place.\n",
        f"`$FR_PLANS_DIR` is {PLANS} here.\n",
    ],
)
def test_a_unit_that_names_a_placement_is_qualified(body: str) -> None:
    assert found(body) == []


def test_the_paragraph_introducing_a_list_or_table_qualifies_it() -> None:
    body = f"Under the repo placement:\n\n- {PLANS}\n- more\n\nUnder `repo`:\n\n| a | {PLANS} |\n"
    assert found(body) == []


def test_a_heading_above_qualifies_every_unit_below_it() -> None:
    body = f"## Under quiet\n\n### Plans\n\nSee {PLANS}.\n\n- {PLANS}\n\n# Other\n\nSee {PLANS}.\n"
    assert found(body) == [(L1 + 10, PLANS)]


def test_an_item_beside_a_qualified_sibling_is_still_reported() -> None:
    body = f"Where:\n\n- under quiet, the fr branch\n- plans in {PLANS}\n"
    assert found(body) == [(L1 + 3, PLANS)]


def test_a_continuation_line_belongs_to_its_item() -> None:
    body = f"- plans in\n  {PLANS} under the repo placement\n- {PLANS}\n"
    assert found(body) == [(L1 + 2, PLANS)]


def test_a_fence_is_qualified_by_its_lead_in() -> None:
    body = f"Under the repo placement:\n\n```bash\ncat {PLANS}\n```\n"
    assert found(body) == []


@pytest.mark.parametrize("comment", ["# under quiet", "// stealth", "<!-- repo placement -->"])
def test_a_fence_is_qualified_by_a_comment_line_in_it(comment: str) -> None:
    body = f"Run:\n\n```\n{comment}\ncat {PLANS}\n```\n"
    assert found(body) == []


def test_a_command_line_never_qualifies_a_fence() -> None:
    body = f"Run:\n\n```bash\nfr settings init --quiet\ncat {PLANS}\n```\n"
    assert found(body) == [(L1 + 4, PLANS)]


def test_an_unqualified_fence_reports_each_line() -> None:
    body = f"```\nls {PLANS}\nls {ACC}/features\n```\n"
    assert found(body) == [(L1 + 1, PLANS), (L1 + 2, f"{ACC}/features")]


def test_one_finding_per_line_and_path() -> None:
    assert found(f"{PLANS} and {PLANS} again\n") == [(L1, PLANS)]


def test_a_list_telling_the_reader_to_commit_a_config_file_without_its_space() -> None:
    body = "Adopt it:\n\n1. Write `.fr/docs.yaml`.\n2. `git add` it and open a PR.\n"
    assert found(body) == [(L1 + 2, ".fr/docs.yaml")]


@pytest.mark.parametrize(
    "body",
    [
        "Adopt it:\n\n1. Write `.fr/docs.yaml` on the fr-config branch.\n2. `git add` it.\n",
        "Under the repo placement:\n\n1. Write `.fr/docs.yaml`.\n2. `git add` it.\n",
        "## In the configuration space\n\nWrite `.fr/docs.yaml` and commit it.\n",
        "Under `repo`:\n\n```\ngit add .fr/docs.yaml\n```\n",
    ],
)
def test_a_config_commit_that_says_its_space_is_not_reported(body: str) -> None:
    assert found(body) == []


def test_a_config_commit_in_a_fence_without_its_space_is_reported() -> None:
    body = "Then:\n\n```\ngit add .fr/docs.yaml\ngit commit -m docs\n```\n"
    assert found(body) == [(L1 + 3, ".fr/docs.yaml")]


@pytest.mark.parametrize(
    "body",
    [
        "The page list is `.fr/docs.yaml`.\n",
        "The build reads `.fr/docs.yaml` at the built commit.\n",
        "- reads `.fr/docs.yaml`\n- links a file at the one commit named in the ref\n",
        "With `.fr/docs.yaml`, each entry is a commit that nothing pushes.\n",
    ],
)
def test_a_config_file_named_without_telling_the_reader_to_commit_it(body: str) -> None:
    assert found(body) == []


@pytest.mark.parametrize("verb", ["commit it", "commit `.fr/docs.yaml`", "git commit -m x"])
def test_each_way_of_telling_the_reader_to_commit(verb: str) -> None:
    assert found(f"Write `.fr/docs.yaml`, then {verb}.\n") == [(L1, ".fr/docs.yaml")]


@pytest.mark.parametrize(
    "text",
    [
        "docs/fr-writer-trust.md",
        "docs/acceptance.md",
        f"my{ARTIFACT_ROOT}/x",
        f"site/{ARTIFACT_ROOT}/x",
        f"{ARTIFACT_ROOT}-writer.md",
    ],
)
def test_a_name_that_only_starts_like_a_root_is_another_path(text: str) -> None:
    assert found(f"See {text}.\n") == []


@pytest.mark.parametrize("end", ["", ".", " here", "`"])
def test_a_root_that_ends_the_path_is_reported(end: str) -> None:
    assert found(f"See `{ARTIFACT_ROOT}{end}\n") == [(L1, ARTIFACT_ROOT)]


def test_a_root_the_product_tracks_is_the_repos_own_content() -> None:
    body = f"See {ARTIFACT_ROOT}/index.md and {PLANS}.\n"
    assert found(body, tracked=(f"{ARTIFACT_ROOT}/index.md", "README.md")) == []
    assert found(body, tracked=(f"{ACC}/x.yaml",)) == [
        (L1, f"{ARTIFACT_ROOT}/index.md"),
        (L1, PLANS),
    ]


def test_the_repo_placement_reports_nothing() -> None:
    body = f"See {PLANS}.\n\n1. Write `.fr/docs.yaml`.\n2. `git add` it.\n"
    assert found(body, "repo") == []
    assert found(body, "stealth") == [(L1, PLANS), (L1 + 2, ".fr/docs.yaml")]
    assert found(body, "quiet") == [(L1, PLANS), (L1 + 2, ".fr/docs.yaml")]


def test_front_matter_and_comments_are_not_read_and_keep_line_numbers() -> None:
    text = (
        f"---\ntitle: {PLANS}\ncovers:\n  - {PLANS}\nreviewed: 2026-12-20 x\n---\n"
        f"<!-- {PLANS}\nstill a comment {PLANS} -->\nSee {PLANS} <!-- quiet -->.\n"
    )
    got = placement_findings("docs/p.md", text, "quiet", frozenset())
    assert [(f.message.split(":")[1], f.paths) for f in got] == [("9", (PLANS,))]


def test_a_comment_line_splits_blocks_like_a_blank_line() -> None:
    body = f"Under quiet this is fine.\n<!-- a note -->\nSee {PLANS}.\n"
    assert found(body) == [(L1 + 2, PLANS)]


def test_a_comment_inside_a_fence_is_read() -> None:
    body = f"```\n<!-- {PLANS} -->\n```\n"
    assert found(body) == [(L1 + 1, PLANS)]


# --- review p1-r1 .. p1-r4: list structure and the imperative "commit" ---


def test_a_fence_and_its_explanation_inside_an_item_keep_the_list_open() -> None:
    """p1-r1: the indented line after an item's fence continues that item, so the next
    sibling item keeps the list's lead-in."""
    body = (
        "Under `repo`:\n\n1. Run:\n\n   ```\n   fr x\n   ```\n\n"
        f"   It prints.\n2. Plans are in {PLANS}.\n"
    )
    assert found(body) == []


def test_an_indented_quote_inside_an_item_keeps_the_list_open() -> None:
    """p1-r1: a quote indented inside an item does not end the list."""
    body = f"Under `repo`:\n\n- Run it.\n\n  > a note\n\n- Plans are in {PLANS}.\n"
    assert found(body) == []


def test_a_continuation_after_an_items_fence_is_still_reported_when_unqualified() -> None:
    body = f"Steps:\n\n1. Run:\n\n   ```\n   fr x\n   ```\n\n   It writes {PLANS}.\n"
    assert found(body) == [(L1 + 8, PLANS)]


def test_a_nested_list_is_qualified_by_the_item_that_introduces_it() -> None:
    """p1-r2: R5's "paragraph that introduces its list" is the parent item for a nested list."""
    body = f"Where:\n\n- Under quiet:\n  - {PLANS}\n- Under nothing:\n  - {PLANS}\n"
    assert found(body) == [(L1 + 5, PLANS)]


@pytest.mark.parametrize(
    "noun",
    [
        "The `.fr/ci.yaml` change rides the commit the queue builds.\n",
        "`.fr/ci.yaml` is part of the commit it makes.\n",
    ],
)
def test_the_noun_commit_followed_by_a_clause_is_not_an_instruction(noun: str) -> None:
    """p1-r3."""
    assert found(noun) == []


@pytest.mark.parametrize(
    "imperative",
    [
        "Write `.fr/ci.yaml`. Commit it.\n",
        "- Write `.fr/ci.yaml`\n- Commit it\n",
        "Write `.fr/ci.yaml` and commit.\n",
        "Remember to commit `.fr/ci.yaml`.\n",
    ],
)
def test_commit_in_imperative_position_is_an_instruction(imperative: str) -> None:
    """p1-r3: "commit" opening a sentence or an item, or after then, and or to."""
    assert [p for _, p in found(imperative)] == [".fr/ci.yaml"]


def test_a_list_item_never_introduces_the_table_after_it() -> None:
    """p1-r4: only a paragraph introduces a table."""
    body = f"Intro.\n\n- under quiet the plans\n\n| a | {ARTIFACT_ROOT}/x |\n"
    assert found(body) == [(L1 + 4, f"{ARTIFACT_ROOT}/x")]


def test_a_thematic_break_ends_what_introduces_the_list_after_it() -> None:
    """p1-r4: a rule resets the lead-in, so the next list is not the previous list's."""
    body = f"- quiet\n\n---\n\n- {ARTIFACT_ROOT}/x\n"
    assert found(body) == [(L1 + 4, f"{ARTIFACT_ROOT}/x")]


def test_tracked_roots_names_the_roots_the_product_tracks() -> None:
    tracked = (f"{ARTIFACT_ROOT}/index.md", f"{ACC}.md", "README.md")
    assert tracked_roots(tracked) == frozenset({ARTIFACT_ROOT})


# --- lens review l-errors-r1, l-tests-r1 .. r3 ---


def test_an_unclosed_comment_opener_in_a_code_span_hides_nothing() -> None:
    """l-errors-r1: `<!--` inside a code span is text, so the page after it is still read."""
    body = f"A marker starts with `<!--`.\n\nSee {PLANS}.\n"
    assert found(body) == [(L1 + 2, PLANS)]


def test_a_comment_after_a_code_span_on_the_same_line_is_still_blanked() -> None:
    body = f"Use `a` here <!-- {PLANS} -->.\n"
    assert found(body) == []


@pytest.mark.parametrize(
    "wrapped",
    [
        "The `.fr/ci.yaml` change rides the\ncommit the queue builds.\n",
        "fr reads `.fr/ci.yaml` and the change rides one\ncommit on the queue branch.\n",
    ],
)
def test_a_wrapped_noun_commit_at_a_line_start_is_not_an_instruction(wrapped: str) -> None:
    """l-tests-r1, l-docs-accuracy-r1: a unit's lines are read as one sentence, so a wrapped
    noun is a noun."""
    assert found(wrapped) == []


def test_a_wrapped_imperative_commit_is_still_an_instruction() -> None:
    assert found("Write `.fr/ci.yaml`.\nCommit it.\n") == [(L1, ".fr/ci.yaml")]


@pytest.mark.parametrize("underline", ["===========", "-----------"])
def test_a_setext_heading_qualifies_the_units_below_it(underline: str) -> None:
    """l-tests-r2: a setext heading joins the heading chain like an ATX one."""
    assert found(f"Under quiet\n{underline}\n\nSee {PLANS}.\n") == []
    assert found(f"Elsewhere\n{underline}\n\nSee {PLANS}.\n") == [(L1 + 3, PLANS)]


def test_each_row_of_a_pipeless_table_is_its_own_unit() -> None:
    """l-tests-r2: a header row naming a placement does not qualify the other rows."""
    body = f"Under quiet | x\n--- | ---\na | {ARTIFACT_ROOT}/x\n"
    assert found(body) == [(L1 + 2, f"{ARTIFACT_ROOT}/x")]


def test_the_paragraph_before_a_pipeless_table_introduces_it() -> None:
    body = f"Under the repo placement:\n\nwhat | where\n--- | ---\nplans | {PLANS}\n"
    assert found(body) == []


def test_a_dot_slash_config_path_is_a_config_path() -> None:
    """l-tests-r3: `./.fr/<file>` is the same file as `.fr/<file>`."""
    body = "Then:\n\n```\ngit add ./.fr/docs.yaml\n```\n"
    assert found(body) == [(L1 + 3, "./.fr/docs.yaml")]
