"""`runner.one_migration`: inside it a text is dated and migrated once (#2354). Its key is
everything the answer depends on: the kind, the suffix, the text and the root a migration
runs under; a refusal is the text's answer, an `OSError` is not (l-tests-r6)."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

import pytest
from fr.artifacts import registry as reg_mod
from fr.artifacts import runner

CALLS: Counter[str] = Counter()
FAIL: dict[str, object] = {}


def _read(path: Path) -> int | None:
    m = re.search(r"^v: (\d+)$", path.read_text(), re.M)
    return int(m.group(1)) if m else None


def _write(path: Path, version: int) -> None:
    path.write_text(re.sub(r"^v: \d+$", f"v: {version}", path.read_text(), flags=re.M))


def _kind(name: str) -> reg_mod.ArtifactKind:
    return reg_mod.ArtifactKind(
        name=name, current_version=2, locator=f"{name}/*.yaml", stamp="v",
        read_stamp=_read, write_version=_write, validate=lambda _p: [],
    )  # fmt: skip


def _hop(name: str):  # type: ignore[no-untyped-def]
    def hop(path: Path) -> None:
        CALLS[name] += 1
        failure = FAIL.pop(name, None)
        if isinstance(failure, BaseException):
            raise failure
        if failure == "always":
            FAIL[name] = "always"
            raise ValueError(f"{name} refuses this text")
        root = runner.MIGRATING_ROOT.get()
        path.write_text(path.read_text() + f"by: {name} under {root}\n")

    return hop


@pytest.fixture(autouse=True)
def shipped(monkeypatch: pytest.MonkeyPatch) -> None:
    """Two kinds in the registry fr ships, each with one counted hop from 1 to 2."""
    reg = runner.MigrationRegistry(kinds={"a": _kind("a"), "b": _kind("b")})
    for name in ("a", "b"):
        reg.register(runner.SchemaMigration(name, 1, 2, _hop(name)))
    monkeypatch.setattr(runner, "MIGRATIONS", reg)
    CALLS.clear()
    FAIL.clear()


TEXT = "v: 1\n"


def test_one_text_is_migrated_once_per_kind() -> None:
    with runner.one_migration():
        got = [runner.migrate_text(k, TEXT) for k in ("a", "b", "a", "b")]
        versions = [runner.text_version(k, TEXT) for k in ("a", "b", "a")]
    assert got[0] == got[2] and got[1] == got[3] and got[0] != got[1]
    assert got == [runner.migrate_text(k, TEXT) for k in ("a", "b", "a", "b")]  # as uncached
    assert versions == [1, 1, 1]
    assert CALLS == {"a": 1 + 2, "b": 1 + 2}  # in the scope once each, then twice each outside


def test_one_text_under_two_roots_is_migrated_under_each(tmp_path: Path) -> None:
    with runner.one_migration():
        said = []
        for root in (tmp_path / "one", tmp_path / "two", tmp_path / "one"):
            token = runner.MIGRATING_ROOT.set(root)
            try:
                said.append(runner.migrate_text("a", TEXT))
            finally:
                runner.MIGRATING_ROOT.reset(token)
    assert said[0] == said[2] != said[1]
    assert str(tmp_path / "two") in said[1]
    assert CALLS["a"] == 2


def test_a_refusal_is_raised_each_time_and_computed_once() -> None:
    FAIL["a"] = "always"
    with runner.one_migration():
        for _ in range(2):
            with pytest.raises(ValueError, match="a refuses this text"):
                runner.migrate_text("a", TEXT)
    assert CALLS["a"] == 1


def test_an_os_error_is_asked_again_and_then_kept() -> None:
    FAIL["a"] = OSError("no scratch copy")
    with runner.one_migration():
        with pytest.raises(OSError, match="no scratch copy"):
            runner.migrate_text("a", TEXT)
        first = runner.migrate_text("a", TEXT)
        assert runner.migrate_text("a", TEXT) == first
    assert CALLS["a"] == 2


def test_a_scope_inside_another_shares_its_answers_and_none_outlives_it() -> None:
    with runner.one_migration():
        runner.migrate_text("a", TEXT)
        with runner.one_migration():
            runner.migrate_text("a", TEXT)
    runner.migrate_text("a", TEXT)
    assert CALLS["a"] == 2


def _read_w(path: Path) -> int | None:
    m = re.search(r"^w: (\d+)$", path.read_text(), re.M)
    return int(m.group(1)) if m else None


def test_one_text_is_dated_by_each_kinds_own_stamp(monkeypatch: pytest.MonkeyPatch) -> None:
    """l-tests-r9: the same text declares version 1 to kind `a` and 2 to kind `w`, which reads
    another stamp: each kind's answer is its own, inside the scope as outside."""
    w = reg_mod.ArtifactKind(
        name="w", current_version=2, locator="w/*.yaml", stamp="w",
        read_stamp=_read_w, write_version=_write, validate=lambda _p: [],
    )  # fmt: skip
    monkeypatch.setattr(runner, "MIGRATIONS", runner.MigrationRegistry(kinds={"a": _kind("a"),
                                                                              "w": w}))  # fmt: skip
    both = "v: 1\nw: 2\n"
    with runner.one_migration():
        got = [runner.text_version(k, both) for k in ("a", "w", "a", "w")]
    assert got == [1, 2, 1, 2] == [runner.text_version(k, both) for k in ("a", "w", "a", "w")]
