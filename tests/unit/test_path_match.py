"""One path matcher for plan and wave overlap (spec 2026-11-29-queue-overlap-authority R2)."""

from __future__ import annotations

import pytest
from fr.triage import path_match, plan_overlap
from fr.triage.path_match import Expected, shared_paths


def test_unread_is_one_class_re_exported() -> None:
    assert plan_overlap.Unread is path_match.Unread
    assert path_match.Unread("x").reason == "x"


def _e(source: str, *paths: str) -> Expected:
    return Expected(frozenset(paths), source)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("a", "b", "want"),
    [
        (_e("pr", "a.py"), _e("pr", "a.py"), ("a.py",)),
        (_e("pr", "src/x.py"), _e("cited", "x.py"), ("src/x.py",)),
        (_e("plan", "src/x.py"), _e("pr", "x.py"), ("src/x.py",)),
        (_e("plan", "src/x.py"), _e("plan", "x.py"), ()),
        (_e("plan", "src/**/*.py"), _e("pr", "src/a/b.py"), ("src/a/b.py",)),
        (_e("plan", "src/**/*.py"), _e("pr", "src/b.py"), ("src/b.py",)),
        (_e("pr", "src/b.py"), _e("plan", "src/*.py"), ("src/b.py",)),
        (_e("plan", "src/*.py"), _e("plan", "src/**/*.py"), ()),
        (_e("plan", "app/[id]/p.tsx"), _e("plan", "app/[id]/p.tsx"), ("app/[id]/p.tsx",)),
        (_e("pr", "z.py", "a.py"), _e("pr", "a.py", "z.py"), ("a.py", "z.py")),
        (_e("pr", "a.py"), _e("pr", "b.py"), ()),
    ],
)
def test_shared_paths_table(a: Expected, b: Expected, want: tuple[str, ...]) -> None:
    assert shared_paths(a, b) == want
    assert shared_paths(b, a) == want
