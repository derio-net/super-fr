"""The `placement` finding (spec 2026-12-docs-placement-accuracy R5-R7, R9): a page that gives
the `repo` layout as the only truth in a quiet or stealth repo."""

from __future__ import annotations

import pytest
from fr.artifacts.paths import ARTIFACT_ROOT, KIND_DIRS, OLD_ARTIFACT_ROOT
from fr.docs.placement import placement_findings

ACC = KIND_DIRS["acceptance"]
PLANS = f"{ARTIFACT_ROOT}/plans/x.yaml"
FRONT = "---\ntitle: P\ncovers:\n  - src/*.py\nreviewed: 2026-12-20 x\n---\n"


def found(
    body: str, placement: str = "quiet", tracked: tuple[str, ...] = ()
) -> list[tuple[int, str]]:
    """`(line, path)` of each finding for a page `FRONT + body` (lines count from the file)."""
    out = []
    for f in placement_findings("docs/p.md", FRONT + body, placement, tracked):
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
    (f,) = placement_findings("docs/p.md", FRONT + f"See {PLANS}.\n", "quiet", ())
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
    got = placement_findings("docs/p.md", text, "quiet", ())
    assert [(f.message.split(":")[1], f.paths) for f in got] == [("9", (PLANS,))]


def test_a_comment_line_splits_blocks_like_a_blank_line() -> None:
    body = f"Under quiet this is fine.\n<!-- a note -->\nSee {PLANS}.\n"
    assert found(body) == [(L1 + 2, PLANS)]


def test_a_comment_inside_a_fence_is_read() -> None:
    body = f"```\n<!-- {PLANS} -->\n```\n"
    assert found(body) == [(L1 + 1, PLANS)]
