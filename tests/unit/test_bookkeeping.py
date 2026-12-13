"""`fr.artifacts.bookkeeping`: what fr keeps about a feature, as values (spec
2026-12-12-fr-branch-layout R4; phase 2 review p2-r3)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fr.artifacts.bookkeeping import (
    bookkeeping_in,
    bookkeeping_problems,
    is_bookkeeping,
    merge_records_of,
    new_bookkeeping,
)
from fr.artifacts.paths import ARTIFACT_ROOT

A, B, C = "a" * 40, "b" * 40, "c" * 40


def test_a_claim_is_read_back_as_values(tmp_path: Path) -> None:
    book = bookkeeping_in(tmp_path / "features" / "feat__x")
    assert (book.claimed, book.branch_text, book.base, list(book.heads)) == (False, None, None, [])
    written = book.claim("feat/x", A)
    assert written and all(p.is_file() for p in written)
    assert book.claimed
    assert (book.branch_text or "").strip() == "feat/x"
    assert book.base == A


def test_a_claim_with_no_base_records_the_owner_alone(tmp_path: Path) -> None:
    book = bookkeeping_in(tmp_path)
    book.claim("feat/x", None)
    assert book.claimed and book.base is None


def test_heads_are_added_once_and_in_order(tmp_path: Path) -> None:
    book = bookkeeping_in(tmp_path)
    book.claim("feat/x", A)
    assert book.add_head(B) is not None
    assert book.add_head(C) is not None
    assert book.add_head(B) is None
    assert list(book.heads) == [B, C]
    assert (book.base, (book.branch_text or "").strip()) == (A, "feat/x")  # nothing overwritten


@pytest.mark.parametrize("claimed", [False, True])
def test_restore_undoes_a_write_byte_for_byte(tmp_path: Path, claimed: bool) -> None:
    book = bookkeeping_in(tmp_path)
    if claimed:
        book.claim("feat/x", A)
        book.add_head(B)
    tree = {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()}
    before = book.snapshot()
    book.claim("feat/other", B)
    book.add_head(C)
    book.restore(before)
    assert {p: p.read_bytes() for p in tmp_path.rglob("*") if p.is_file()} == tree


def test_the_stamp_moves_with_every_item(tmp_path: Path) -> None:
    book = bookkeeping_in(tmp_path)
    seen = [book.stamp]
    book.claim("feat/x", A)
    seen.append(book.stamp)
    book.add_head(B)
    seen.append(book.stamp)
    book.merge_records.write_text(f"- merged: {C}\n")
    seen.append(book.stamp)
    assert len(set(map(repr, seen))) == 4


def test_the_files_a_move_writes_are_the_ones_read_back(tmp_path: Path) -> None:
    files = new_bookkeeping("feat/x", base=A, head=B, records=f"- merged: {C}\n")
    assert all(is_bookkeeping(rel) for rel in files)
    assert not is_bookkeeping(f"{ARTIFACT_ROOT}/specs/a.md")
    assert bookkeeping_problems("feat__x", files) == []
    assert merge_records_of(files) == f"- merged: {C}\n".encode()
    for rel, data in files.items():
        (tmp_path / rel).write_bytes(data)
    book = bookkeeping_in(tmp_path)
    assert ((book.branch_text or "").strip(), book.base, list(book.heads)) == ("feat/x", A, [B])
    assert book.merge_records.read_text() == f"- merged: {C}\n"


def test_a_move_with_no_commit_to_name_writes_the_owner_alone() -> None:
    files = new_bookkeeping("moved/x")
    assert merge_records_of(files) is None and len(files) == 1
