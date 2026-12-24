"""Review stamps in their own files (spec 2026-12-batch-reviewed-note-conflicts R1, R2, R5, R6)."""

from __future__ import annotations

import pytest
from fr.docs.stamps import Stamp, StampError, is_stamp_file, parse_stamps

F = ".docs-reviews/feat-a.yaml"
GOOD = "reviewed: 2026-12-24\npages:\n  docs/a.md: still true after the cache fix\n"


def test_a_good_file_gives_one_stamp_per_page() -> None:
    text = GOOD + "  docs/b.md: 'quoted, still true'\n"
    assert parse_stamps(F, text) == [
        Stamp("docs/a.md", "2026-12-24", "still true after the cache fix", F),
        Stamp("docs/b.md", "2026-12-24", "quoted, still true", F),
    ]


def test_a_quoted_date_and_padded_note_read_as_the_plain_ones() -> None:
    text = "reviewed: '2026-12-24'\npages:\n  docs/a.md: '  still true after the cache fix '\n"
    assert parse_stamps(F, text) == parse_stamps(F, GOOD)


@pytest.mark.parametrize(
    ("text", "fragment"),
    [
        ("reviewed: [unclosed\n", "unreadable"),
        ("- a\n- b\n", "not a mapping"),
        ("", "not a mapping"),
        (GOOD + "extra: 1\n", "`extra`"),
        ("pages:\n  docs/a.md: x\n", "`reviewed`"),
        ("reviewed: 2026-12-24\n", "`pages`"),
        (GOOD + "  docs/a.md: again\n", "docs/a.md"),
        ("reviewed: yesterday\npages:\n  docs/a.md: x\n", "`reviewed`"),
        ("reviewed: '2026-02-30'\npages:\n  docs/a.md: x\n", "`reviewed`"),
        ("reviewed: 2026-02-30\npages:\n  docs/a.md: x\n", "unreadable"),
        ("reviewed: 2026-12-24 10:00:00\npages:\n  docs/a.md: x\n", "`reviewed`"),
        ("reviewed: 2026-12-24\npages: {}\n", "`pages`"),
        ("reviewed: 2026-12-24\npages: [docs/a.md]\n", "`pages`"),
        ("reviewed: 2026-12-24\npages:\n  docs/a.md: 3\n", "docs/a.md"),
        ("reviewed: 2026-12-24\npages:\n  docs/a.md: '  '\n", "docs/a.md"),
        ("reviewed: 2026-12-24\npages:\n  docs/a.md: |\n    one\n    two\n", "docs/a.md"),
        ("reviewed: 2026-12-24\npages:\n  3: x\n", "`pages`"),
    ],
)
def test_a_bad_file_is_a_stamp_error_naming_the_file_and_the_field(
    text: str, fragment: str
) -> None:
    got = parse_stamps(F, text)
    assert isinstance(got, StampError)
    assert got.path == F
    assert fragment in got.message


def test_aliases_that_expand_without_end_are_a_stamp_error() -> None:
    lines = ["a0: &a0 [x, x, x, x, x, x, x, x, x, x]"]
    lines += [f"a{i}: &a{i} [*a{i - 1}, *a{i - 1}, *a{i - 1}, *a{i - 1}]" for i in range(1, 12)]
    text = "\n".join(lines) + "\nreviewed: 2026-12-24\npages:\n  docs/a.md: *a11\n"
    got = parse_stamps(F, text)
    assert isinstance(got, StampError) and "unreadable" in got.message


@pytest.mark.parametrize("path", [".docs-reviews/a.yaml", ".docs-reviews/feat-a-2.yaml"])
def test_a_yaml_file_directly_in_the_directory_is_a_stamp_file(path: str) -> None:
    assert is_stamp_file(path)


@pytest.mark.parametrize(
    "path",
    [".docs-reviews/a.yml", ".docs-reviews/sub/a.yaml", "docs/a.yaml", ".docs-reviews/.yaml"],
)
def test_anything_else_is_no_stamp_file(path: str) -> None:
    assert not is_stamp_file(path)
