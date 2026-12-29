"""The checker's ```fix-check block (spec 2026-12-batch-review-convergence R3, R4): every legal
file name can be given, and a block that is there but cannot be read is said to be so. What it
calls unrelated, in any form (spec 2026-12-batch-review-unrelated R1)."""

from __future__ import annotations

import pytest
from fr.run.check_block import (
    Changed,
    FixCheckBlockError,
    block_text,
    called_unrelated,
    parse_fix_check,
    paths_in,
    printed,
)

pytestmark = pytest.mark.own_artifacts


@pytest.mark.parametrize(
    ("text", "known", "found"),
    [
        ("src/a.py, src/b.py", ["src/a.py", "src/b.py"], ["src/a.py", "src/b.py"]),
        ("src/a,b.py", ["src/a,b.py"], ["src/a,b.py"]),
        ("src/a, src/a,b", ["src/a", "src/a,b"], ["src/a", "src/a,b"]),
        ("x, y.py, z", ["x, y.py", "z"], ["x, y.py", "z"]),
        ('"a","b","a,b"', ["a", "b", "a,b"], ["a", "b", "a,b"]),
        ('"src/\\303\\251.py"', ["src/é.py"], ["src/é.py"]),
        ("src/é.py", ["src/é.py"], ["src/é.py"]),
        ('"a\\nb"', ["a\nb"], ["a\nb"]),
        ("a|b", ["a|b"], ["a|b"]),
        ("src/a, other", ["src/a,b"], ["src/a", "other"]),
        ("", ["a"], []),
        ("`src/a.py`, ./src/b.py", ["src/a.py", "src/b.py"], ["src/a.py", "src/b.py"]),
        ("`./a,b`", ["a,b"], ["a,b"]),
        ("None", ["a"], []),
        ("`none`.", ["a"], []),
        ("None", ["None"], ["None"]),
        ("a (new)", ["a"], ["a (new)"]),
    ],
)
def test_the_known_paths_are_matched_first(text: str, known: list[str], found: list[str]) -> None:
    assert paths_in(text, known) == found


@pytest.mark.parametrize(
    ("text", "known", "found"),
    [
        ("a - new", ["a"], ["a"]),
        ("a b c", ["a", "a b"], ["a b"]),
        ("a new, b", ["a", "b"], ["a", "b"]),
        ("x, y.py new, z", ["x, y.py", "z"], ["x, y.py", "z"]),
        ("a: new", ["a"], ["a: new"]),
        ("ab new", ["a"], ["ab new"]),
        ("a (one, two)", ["a"], ["a", "two)"]),
    ],
)
def test_a_reason_after_a_known_path_is_no_part_of_it(
    text: str, known: list[str], found: list[str]
) -> None:
    assert paths_in(text, known, reasons=True) == found


def test_the_newest_block_decides_even_when_it_is_not_closed() -> None:
    whole = "```fix-check\nfrom: aaaaaaa\nto: bbbbbbb\nd-r1 | fixed | a\nunrelated: none\n```\n"
    block = parse_fix_check(whole)
    assert block is not None and block.answers() == "d-r1=fixed"
    assert parse_fix_check("no block") is None
    with pytest.raises(FixCheckBlockError, match="not a closed"):
        parse_fix_check(whole + "\n```fix-check\nfrom: aaaaaaa\n")


def _block(*lines: str) -> str:
    body = "\n".join(["from: aaaaaaa", "to: bbbbbbb", "d-r1 | fixed | src/fix.py", *lines])
    return f"Checked.\n\n```fix-check\n{body}\n```\n\n```review-findings\nnone\n```\n"


@pytest.mark.parametrize(
    ("lines", "unrelated"),
    [
        (["unrelated:", "- src/other.py"], "src/other.py"),
        (["unrelated:", "* src/other.py"], "src/other.py"),
        (["unrelated:", "  src/other.py"], "src/other.py"),
        (["unrelated:", "- src/a.py", "- src/b.py"], "src/a.py, src/b.py"),
        (["unrelated:", "src/a.py, src/b.py"], "src/a.py, src/b.py"),
        (["unrelated: none", "- src/other.py"], "src/other.py"),
        (["unrelated: none", "* src/a.py", "* src/b.py"], "src/a.py, src/b.py"),
        (["unrelated:", "- none"], ""),
        (["unrelated: none", "- none"], ""),
        (["unrelated:"], ""),
        (["unrelated:", "- src/other.py", "to: bbbbbbb"], "src/other.py"),
        (["unrelated:", "- src/a.py", "unrelated: src/b.py"], "src/a.py, src/b.py"),
    ],
)
def test_the_lines_after_an_empty_unrelated_line_are_its_value(
    lines: list[str], unrelated: str
) -> None:
    block = parse_fix_check(_block(*lines))
    assert block is not None and ", ".join(block.unrelated) == unrelated
    assert block.answers() == "d-r1=fixed"


def test_a_line_with_a_bar_ends_the_list_and_is_a_finding() -> None:
    block = parse_fix_check(_block("unrelated:", "- src/other.py", "d-r2 | open | src/two.py"))
    assert block is not None and block.unrelated == ("src/other.py",)
    assert block.answers() == "d-r1=fixed,d-r2=open"


def test_after_unrelated_none_only_list_items_are_its_value() -> None:
    with pytest.raises(FixCheckBlockError, match="src/other.py is not related"):
        parse_fix_check(_block("unrelated: none", "src/other.py is not related"))


@pytest.mark.parametrize(
    ("text", "body", "closed"),
    [
        ("```fix-check\nfrom: a\n```\n", "from: a\n", True),
        ("```fix-check\nfrom: a\nsee ```x``` here\n```\n", "from: a\nsee ```x``` here\n", True),
        (
            "```fix-check\nfrom: a\nsaid\n\n```review-findings\nunrelated\n```\n",
            "from: a\nsaid\n\n",
            False,
        ),
        ("```fix-check\nfrom: a\nsee ```x``` here\n", "from: a\nsee ```x``` here\n", False),
        ("```fix-check\nold\n```\n```fix-check\nnew\n```\n", "new\n", True),
        ("```fix-check\nold\n\n```fix-check\nnew\n```\n", "new\n", True),
        ("no block", None, False),
    ],
)
def test_the_block_is_the_last_fence_up_to_the_next_fence_line(
    text: str, body: str | None, closed: bool
) -> None:
    assert block_text(text) == (None if body is None else (body, closed))


@pytest.mark.parametrize(
    ("paths", "line", "said"),
    [
        (["src/unrelatedé.py"], r'note | "src/unrelated\303\251.py"', False),
        (["src/unrelated é.py"], 'note | "src/unrelated é.py"', False),
        (["src/unrelated a/unrelated.py", "a/unrelated.py"],
         'note | "src/unrelated a/unrelated.py"', False),
        (["unrelated "], "src/other.py is unrelated", True),
        (["unrelated "], "unrelated files: src/other.py", True),
    ],
)  # fmt: skip
def test_a_path_that_holds_the_word_is_taken_out_only_where_it_is_one(
    paths: list[str], line: str, said: bool
) -> None:
    changed = Changed(("src/other.py", *paths))
    assert bool(called_unrelated(line, changed)) is said


@pytest.mark.parametrize(
    "path",
    ["src/unrelated.py", "app/[unrelated]/page.tsx", "src/unrelated(1).py", "src/unrelated,x.py",
     "unrelated-files", "src/my unrelated file.py", "is unrelated", "unrelated", "_none", "None"],
)  # fmt: skip
def test_a_path_written_as_the_brief_lists_it_says_nothing(path: str) -> None:
    assert not called_unrelated(f"note | {printed(path)}", Changed((path,)))


@pytest.mark.parametrize("bare", [False, True])
@pytest.mark.parametrize(
    "path", ["_none", "None", "_none_", "*none*", "none.", ".none", "_", "NONE", "none"]
)
def test_a_changed_path_that_looks_like_none_is_named(path: str, bare: bool) -> None:
    """Written as the brief lists it, and bare too, unless that is the word `none` itself."""
    name, changed = path if bare else printed(path), Changed(("src/fix.py", path))
    forms = (f"unrelated: {name}", f"unrelated:\n- {name}", f"unrelated:\n{name}")
    for form in (*forms, f"unrelated: none\n- {name}"):
        assert bool(called_unrelated(form, changed)) is (name != "none"), form
        block = parse_fix_check(
            f"```fix-check\nfrom: a\nto: b\np1-r1 | fixed | src/fix.py\n{form}\n```\n"
        )
        assert block is not None
        assert changed.stray(*block.unrelated) == ([] if name == "none" else [path]), form
    assert called_unrelated(f"**unrelated:** {name}", changed) or name == "none"


@pytest.mark.parametrize("value", ["none", "None", "`none`", "NONE.", "_none_", ""])
def test_a_plain_none_names_nothing(value: str) -> None:
    changed = Changed(("src/fix.py", "src/other.py"))
    for form in (
        f"unrelated: {value}",
        f"**unrelated:** {value}",
        f"unrelated:\n- {value or 'none'}",
    ):
        assert not called_unrelated(form, changed), form


@pytest.mark.parametrize(
    ("path", "value"),
    [
        *(("None", v) for v in ("`None`", "**None**", "None.", "`None`.", "_None_")),
        *(("_none", v) for v in ("**_none**", "_none.", "`_none`", "* _none", "**`_none`**")),
        ("none.", "`none.`"),
        ("_", "`_`"),
        ("none", "`none`"),
    ],
)
def test_marks_around_a_name_that_looks_like_none_hide_no_warning(path: str, value: str) -> None:
    changed = Changed(("src/fix.py", path))
    keys = ("unrelated:", "**unrelated:**", "**`unrelated:`**", "_unrelated:_", "__unrelated:__")
    for form in (*(f"{key} {value}" for key in keys), f"unrelated:\n- {value}",
                 f"unrelated: none\n- {value}", f"**unrelated: {value}**"):  # fmt: skip
        assert called_unrelated(form, changed), form
    for form in (f"unrelated: {value}", f"unrelated:\n- {value}\n- docs/own.yaml"):
        block = parse_fix_check(f"```fix-check\nfrom: a\nto: b\nx | fixed | y\n{form}\n```\n")
        assert block is not None and path in changed.stray(*block.unrelated), form


@pytest.mark.parametrize(
    "form",
    ["unrelated:\n- None\n- None", "unrelated: none\n- None\n- `none`", "unrelated: _none_",
     "unrelated:\n- None\n- docs/own.yaml", "unrelated: _none_\n- docs/own.yaml"],
)  # fmt: skip
def test_a_list_of_plain_nones_names_nothing(form: str) -> None:
    changed = Changed(("src/fix.py", "_", "_none"), ("docs/own.yaml",))
    block = parse_fix_check(f"```fix-check\nfrom: a\nto: b\nx | fixed | y\n{form}\n```\n")
    assert block is not None
    named = changed.apart(*block.unrelated)
    assert named == (["_none"] if "_none_" in form else [])
    assert bool(called_unrelated(form, changed)) is bool(named)


def test_a_file_in_backticks_that_looks_like_none_is_given_to_its_finding() -> None:
    assert paths_in("`None`", ["None"]) == ["None"]
    assert paths_in("`None`", ["src/a.py"]) == []


@pytest.mark.parametrize("value", ["*", "**", ".", "...", "`*`", "`.`", "_"])
def test_marks_alone_are_no_plain_none(value: str) -> None:
    """`*` or `.` may stand for every file: fr cannot tell, so the round is held."""
    changed = Changed(("src/fix.py",))
    for form in (f"unrelated: {value}", f"unrelated:\n- {value}", f"unrelated: none\n- {value}"):
        block = parse_fix_check(f"```fix-check\nfrom: a\nto: b\nx | fixed | y\n{form}\n```\n")
        assert block is not None and changed.apart(*block.unrelated), form
        assert called_unrelated(form, changed), form


@pytest.mark.parametrize(
    "key",
    ["**unrelated:**", "*unrelated:*", "_unrelated:_", "__unrelated:__", "- **`unrelated:`**",
     "**unrelated**:", "* **unrelated:**", "* `unrelated:`", "* unrelated:", "- unrelated:",
     "-  **unrelated:**", "*   **unrelated:**", "-\t_unrelated:_", "-**unrelated:**"],
)  # fmt: skip
def test_the_marks_around_the_key_are_no_part_of_its_value(key: str) -> None:
    changed = Changed(("src/fix.py", "src/other.py", "_", "*", "__", "**", "none"))
    for rest in ("", " none", "\n- none"):
        assert not called_unrelated(key + rest, changed), rest
    for rest in (" src/other.py", "\n- src/other.py", " _", " *", " **", " _none_"):
        assert called_unrelated(key + rest, Changed((*changed.code, "_none"))), rest


@pytest.mark.parametrize("path", ["none", "None", "_none", "none."])
def test_the_brief_quotes_a_file_that_looks_like_none(path: str) -> None:
    assert printed(path) == f'"{path}"'
