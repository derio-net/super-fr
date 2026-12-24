"""Review stamps in their own files (spec 2026-12-batch-reviewed-note-conflicts R1, R2, R5, R6)."""

from __future__ import annotations

import pytest
from fr.docs import stamps
from fr.docs.stamps import Stamp, StampError, is_stamp_file, mixed, no_file, parse_stamps, review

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
        ("reviewed: 2026-12-24\npages:\n  3: x\n", "no text but int"),
    ],
)
def test_a_bad_file_is_a_stamp_error_naming_the_file_and_the_field(
    text: str, fragment: str
) -> None:
    got = parse_stamps(F, text)
    assert isinstance(got, StampError)
    assert got.path == F
    assert fragment in got.message


def one_note(note: str, page: str = "docs/a.md") -> str:
    return f"reviewed: 2026-12-24\npages:\n  {page}: {note}\n"


@pytest.mark.parametrize("note", ["still true after #2182 split it", "#2182 split it", "a: b"])
def test_a_note_yaml_would_cut_or_misread_is_refused_and_told_to_quote(note: str) -> None:
    got = parse_stamps(F, one_note(note))
    assert isinstance(got, StampError) and "double quotes" in got.message
    quoted = parse_stamps(F, one_note(f'"{note}"'))
    assert isinstance(quoted, list) and quoted[0].note == note


def test_a_note_cut_where_it_wraps_is_refused_too() -> None:
    got = parse_stamps(F, one_note("still true after\n    #2182 split it"))
    assert isinstance(got, StampError) and "cut off" in got.message


@pytest.mark.parametrize("tail", ["  # next\n  docs/b.md: b\n", "\n# done\n"])
def test_a_comment_no_deeper_than_the_key_cuts_nothing(tail: str) -> None:
    got = parse_stamps(F, one_note("a") + tail)
    assert isinstance(got, list) and got[0].note == "a"


@pytest.mark.parametrize("text", [one_note("x", page="? 0x" + "f" * 5000 + "\n  "),
                                  GOOD + "? 0x" + "f" * 5000 + "\n: x\n"])  # fmt: skip
def test_a_key_too_long_to_print_is_an_error(text: str) -> None:
    got = parse_stamps(F, text)
    assert isinstance(got, StampError) and "int" in got.message


@pytest.mark.parametrize("key", ["null", "yes", "[a]", "{a: b}", '!!int {=: "5"}', "!!null {=: x}"])
@pytest.mark.parametrize("where", ["page", "key"])
def test_any_key_that_is_no_text_is_an_error(key: str, where: str) -> None:
    head = "reviewed: 2026-12-24\npages:\n  " if where == "page" else GOOD
    got = parse_stamps(F, f"{head}? {key}\n{'  ' if where == 'page' else ''}: x\n")
    assert isinstance(got, StampError) and "no text" in got.message


def test_integer_keys_that_collide_are_refused_before_they_are_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    built: list[object] = []
    monkeypatch.setattr(
        stamps.StrictLoader, "construct_mapping", lambda *a, **k: built.append(a) or {}
    )
    keys = ",".join(str(i * (2**61 - 1)) for i in range(1, 50))
    got = parse_stamps(F, f"{{{keys}}}")
    assert isinstance(got, StampError) and built == []


@pytest.mark.parametrize(
    "text",
    [GOOD + "  docs/a.md: again\n", GOOD + "---\nx: 1\n", one_note('"a\\tb"')],
    ids=["repeated-page", "second-document", "quoted-tab"],
)
def test_the_quoting_advice_is_not_given_where_it_cannot_help(text: str) -> None:
    got = parse_stamps(F, text)
    assert isinstance(got, StampError) and "double quotes" not in got.message


def test_a_comment_on_a_line_of_its_own_or_after_the_date_is_fine() -> None:
    text = "# why\nreviewed: 2026-12-24 # today\npages:\n  # the guide\n  docs/a.md: a#b\n"
    assert parse_stamps(F, text) == [Stamp("docs/a.md", "2026-12-24", "a#b", F)]


@pytest.mark.parametrize("escape", ["\\ud800", "\\r", "\\u2028", "\\e[2J", "\\n"])
@pytest.mark.parametrize("where", ["note", "page", "key"])
def test_control_characters_and_surrogates_are_an_error_that_prints(
    escape: str, where: str
) -> None:
    text = {
        "note": one_note(f'"x {escape} y"'),
        "page": one_note("x", page=f'"docs/{escape}.md"'),
        "key": GOOD + f'"k{escape}": 1\n',
    }[where]
    got = parse_stamps(F, text)
    assert isinstance(got, StampError)
    assert got.message.isprintable() and got.message.encode("utf-8")


def test_an_entry_that_is_no_regular_file_is_an_error_and_holds_nothing() -> None:
    odd = no_file(A)
    got = review({A: odd, B: FRESH}, {A: odd})
    assert [e.path for e in got.errors] == [A] and [s.file for s in got.new] == [B]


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


# --- which stamps a change adds (R2) and a mix of deletes and adds (R5) ---

A = ".docs-reviews/a.yaml"
B = ".docs-reviews/b.yaml"


def stamp_text(page: str, note: str, date: str = "2026-12-24") -> str:
    return f"reviewed: {date}\npages:\n  {page}: {note}\n"


OLD = stamp_text("docs/a.md", "old note")
FRESH = stamp_text("docs/a.md", "still true after the cache fix")


def test_a_stamp_in_a_file_the_merge_base_lacks_is_new() -> None:
    got = review({A: OLD, B: FRESH}, {A: OLD})
    assert got.new == (Stamp("docs/a.md", "2026-12-24", "still true after the cache fix", B),)
    assert got.void == ()


def test_an_untouched_file_holds_nothing_new() -> None:
    got = review({A: OLD}, {A: OLD})
    assert got.new == () and got.void == ()
    assert got.stamps == (Stamp("docs/a.md", "2026-12-24", "old note", A),)


@pytest.mark.parametrize(
    "after",
    [
        {B: OLD},
        {A: OLD, B: OLD},
        {B: "reviewed: '2026-12-24'\npages:\n  docs/a.md: ' old note '\n"},
        {B: 'pages:\n  docs/a.md: "old note"\nreviewed:   2026-12-24\n'},
    ],
    ids=["renamed", "copied", "requoted", "reordered"],
)
def test_an_old_stamp_under_a_new_file_name_is_not_new(after: dict[str, str]) -> None:
    got = review(after, {A: OLD})
    assert got.new == ()
    ((stamp, why),) = got.void
    assert stamp.file == B and A in why and "already there" in why


@pytest.mark.parametrize(
    "after",
    [{A: OLD + "  docs/b.md: still true\n"}, {A: OLD.replace("old note", "a new note")}],
    ids=["added-entry", "changed-entry"],
)
def test_a_stamp_written_into_a_file_already_there_is_not_new(after: dict[str, str]) -> None:
    got = review(after, {A: OLD})
    assert got.new == ()
    written = [why for stamp, why in got.void if stamp.note != "old note"]
    assert written and all(A in why and "does not hold yet" in why for why in written)
    assert not any("give it a note" in why for _, why in got.void)


def test_a_stamp_already_held_by_another_file_is_not_new() -> None:
    got = review({A: OLD, B: OLD}, {A: OLD})
    assert got.new == ()


@pytest.mark.parametrize(
    "text",
    [stamp_text("docs/a.md", "old note", "2026-12-25"), stamp_text("docs/b.md", "old note")],
    ids=["another-day", "another-page"],
)
def test_an_old_note_on_another_day_or_page_is_new(text: str) -> None:
    got = review({A: OLD, B: text}, {A: OLD})
    assert [s.file for s in got.new] == [B] and got.void == ()


def test_a_copy_of_any_old_stamp_is_not_new() -> None:
    second = stamp_text("docs/a.md", "another old note")
    before = {A: OLD, B: second}
    got = review({**before, ".docs-reviews/c.yaml": second}, before)
    assert got.new == ()
    ((_, why),) = got.void
    assert f"in {B}" in why


def test_an_alias_does_not_scan_its_anchors_blank_tail_again(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    seen: list[object] = []
    real = stamps._comment_column
    monkeypatch.setattr(stamps, "_comment_column", lambda n: seen.append(n) or real(n))
    text = "reviewed: 2026-12-24\npages:\n  docs/a.md: &x same note" + "\n" * 50
    text += "".join(f"  docs/{i}.md: *x\n" for i in range(40))
    got = parse_stamps(F, text)
    assert isinstance(got, list) and len(got) == 41
    assert len(seen) < 10
    seen.clear()
    assert isinstance(parse_stamps(F, "a: &x t\nb:\n" + "- {a: *x}\n" * 40), StampError)
    assert len(seen) < 10


@pytest.mark.parametrize("text", [GOOD, "- a\n"], ids=["good", "malformed"])
def test_a_file_name_with_a_control_character_is_an_error_on_one_line(text: str) -> None:
    got = review({".docs-reviews/a\n::error::forged\x1b[31m.yaml": text}, {})
    (error,) = got.errors
    assert error.path.isprintable() and got.new == ()


def test_without_a_base_only_the_files_themselves_are_judged() -> None:
    got = review({A: OLD, B: "- a\n"})
    assert got.new == () and got.void == () and got.mixed is None
    assert got.stamps == (Stamp("docs/a.md", "2026-12-24", "old note", A),)
    assert [e.path for e in got.errors] == [B]


def test_a_bad_file_at_the_merge_base_hides_nothing_new() -> None:
    assert review({B: FRESH}, {A: "- a\n"}).new == (
        Stamp("docs/a.md", "2026-12-24", "still true after the cache fix", B),
    )


def test_a_file_gone_and_another_added_is_a_mix() -> None:
    assert mixed({A: OLD}, {B: FRESH}) == ((A,), (B,))


@pytest.mark.parametrize(
    "after",
    [{A: OLD, B: FRESH}, {}, {A: FRESH}],
    ids=["only-additions", "only-deletions", "edit-in-place"],
)
def test_anything_else_is_no_mix(after: dict[str, str]) -> None:
    assert mixed({A: OLD}, after) is None
    assert review(after, {A: OLD}).mixed is None
