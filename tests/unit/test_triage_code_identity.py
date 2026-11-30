"""The driver's code identity (spec 2026-11-30-batch-driver-resilience R1-R3)."""

from __future__ import annotations

from pathlib import Path

import fr
from fr.triage.code_identity import CodeIdentity, changed, fingerprint, parse_identity, running


def test_parse_identity_reads_version_and_dir() -> None:
    assert parse_identity("9.1.0rc11 /x/fr") == ("9.1.0rc11", "/x/fr")
    assert parse_identity("") is None
    assert parse_identity("garbage") is None


def _tree(root: Path) -> Path:
    (root / "sub").mkdir(parents=True)
    (root / "a.py").write_text("a = 1\n")
    (root / "sub" / "b.py").write_text("b = 1\n")
    return root


def test_fingerprint_changes_with_a_file_byte_and_ignores_pycache(tmp_path: Path) -> None:
    root = _tree(tmp_path / "pkg")
    base = fingerprint(root)
    (root / "__pycache__").mkdir()
    (root / "__pycache__" / "x.pyc").write_bytes(b"\x00")
    (root / "sub" / "stray.pyc").write_bytes(b"\x01")
    assert fingerprint(root) == base
    (root / "sub" / "b.py").write_text("b = 2\n")
    changed_fp = fingerprint(root)
    assert changed_fp != base
    (root / "sub" / "b.py").rename(root / "sub" / "c.py")
    assert fingerprint(root) != changed_fp


def test_running_names_this_fr() -> None:
    now = running()
    assert now.version == fr.__version__
    assert now.package_dir == str(Path(fr.__file__).resolve().parent)


def _id(version: str = "9.1.0rc11", where: str = "/x", fp: str = "f") -> CodeIdentity:
    return CodeIdentity(version, where, fp)


def test_changed_is_none_when_equal_or_unknown() -> None:
    assert changed(None, _id()) is None
    assert changed(_id(), None) is None
    assert changed(None, None) is None
    assert changed(_id(), _id()) is None


def test_changed_names_the_version_when_it_moved() -> None:
    assert changed(_id(), _id("9.2.0")) == "fr 9.2.0"


def test_changed_names_new_code_when_only_the_tree_or_dir_moved() -> None:
    assert changed(_id(), _id(fp="g")) == "new code at fr 9.1.0rc11"
    assert changed(_id(), _id(where="/y")) == "new code at fr 9.1.0rc11"
