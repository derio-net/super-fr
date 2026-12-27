"""The checker's ```fix-check block (spec 2026-12-batch-review-convergence R3, R4): every legal
file name can be given, and a block that is there but cannot be read is said to be so."""

from __future__ import annotations

import pytest
from fr.run.check_block import FixCheckBlockError, parse_fix_check, paths_in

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
