"""One path matcher for plan and wave overlap (spec 2026-11-29-queue-overlap-authority R2)."""

from __future__ import annotations

import random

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


# ------------------------------- by suffix lookup, not pairwise (triage-board-fixes R11)


def _pairwise(a: Expected, b: Expected) -> tuple[str, ...]:
    """The rule `shared_paths` had: every literal pair compared by `same_file`."""
    from fr.triage.batch import same_file
    from fr.triage.path_match import _is_glob, matches

    suffix = "plan" != a.source or "plan" != b.source
    lit_a = {p for p in a.paths if not _is_glob(p)}
    lit_b = {p for p in b.paths if not _is_glob(p)}
    glob_a = [p for p in a.paths if _is_glob(p)]
    glob_b = [p for p in b.paths if _is_glob(p)]
    common: set[str] = set(lit_a & lit_b)
    if suffix:
        common |= {max(p, q, key=len) for p in lit_a for q in lit_b if same_file(p, q)}
    common |= {p for p in lit_b if matches(p, glob_a)}
    common |= {p for p in lit_a if matches(p, glob_b)}
    return tuple(sorted(common))


_EDGES = ["", "/", "a", "a/", "/a", "a/b", "xa/b", "/a/b", "a/b/", "src/a/b", "b", "a//b",
          "src/*.py", "a/**/*.py", "?", "src/x.py", "x.py", "src/a/x.py"]  # fmt: skip


def _random_paths(rng: random.Random, n: int) -> frozenset[str]:
    parts = ["a", "b", "xa", "src", "x.py", "", "*.py", "**", "c?"]
    out = set(rng.sample(_EDGES, k=min(len(_EDGES), rng.randint(0, 8))))
    for _ in range(n):
        path = "/".join(rng.choice(parts) for _ in range(rng.randint(1, 4)))
        out.add(("/" if rng.random() < 0.1 else "") + path + ("/" if rng.random() < 0.1 else ""))
    return frozenset(out)


@pytest.mark.parametrize("sources", [(x, y) for x in ("pr", "plan", "cited")
                                     for y in ("pr", "plan", "cited")])  # fmt: skip
def test_shared_paths_gives_the_pairwise_answer(sources: tuple[str, str]) -> None:
    rng = random.Random(f"shared-{sources}")
    for _ in range(150):
        a = _e(sources[0], *_random_paths(rng, rng.randint(0, 12)))
        b = _e(sources[1], *_random_paths(rng, rng.randint(0, 12)))
        assert shared_paths(a, b) == _pairwise(a, b), (a, b)


def test_shared_paths_looks_suffixes_up_instead_of_comparing_pairs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """review p1-r12: the suffixes walked are bounded by the paths' own segments, never by
    the product of the two sides; a pairwise loop walks none and fails here."""
    walked = 0
    real = path_match._suffixes

    def counting(path: str):  # type: ignore[no-untyped-def]
        nonlocal walked
        for s in real(path):
            walked += 1
            yield s

    monkeypatch.setattr(path_match, "_suffixes", counting)
    a = _e("pr", *(f"pkg{i}/mod/file{i}.py" for i in range(3000)))
    b = _e("pr", *(f"mod/file{i}.py" for i in range(0, 6000, 2)))
    shared = shared_paths(a, b)
    assert len(shared) == 1500
    segments = sum(p.count("/") for p in (*a.paths, *b.paths))
    assert 0 < walked <= segments
