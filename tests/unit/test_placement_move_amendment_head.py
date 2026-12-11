"""A moved feature whose fragments carry amendments is dated by its newest amendment
(rehearse-cutover, 2026-12-11).

`fr placement move` dates each feature moved out of `repo` by a head, and the quiet fold
orders every feature's amendments by that head. The source fold orders each amendment by
the first-parent commit that introduced it. Dating a feature by its newest edit of ANY
file let an unrelated later edit (a spec heading fix, here) move a feature's amendments
after another feature's later amendment on the same row: the destination fold then
differed from the source's and the move refused at verify. A feature with no amendment is
still dated by its newest edit."""

from __future__ import annotations

import subprocess
from pathlib import Path

from fr.artifacts import paths
from fr.placement import move

REPO = "derio-net/super-fr"


def _git(root: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "user.name=fr-test", "-c", "user.email=fr-test@example.invalid", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return done.stdout.strip()


def _commit(root: Path, message: str) -> str:
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", message)
    return _git(root, "rev-parse", "HEAD")


def _spec(root: Path, slug: str, extra: str = "") -> None:
    path = root / paths.ARTIFACT_ROOT / "specs" / f"{slug}-design.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"# {slug}\n\nThe spec.\n{extra}")


def _fragment(root: Path, slug: str, *, rows: str = "", amendments: str = "") -> None:
    path = root / "docs" / "acceptance" / "features" / f"{slug}.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    body = f"schema_version: 2\nfeature: {slug}\nrepo: {REPO}\nrows:{rows or ' []'}\n"
    if amendments:
        body += f"amendments:{amendments}"
    path.write_text(body)


ROW = """
  - id: r1
    capability: CI
    acceptance: The thing holds
    origin:
    - spec:2026-01-01-alpha
    levels: {}
    status: walk-owed
    notes: born
"""


def _amend(base: int, note: str) -> str:
    return f"""
  - row: r1
    op: set-status
    base: {base}
    status: walk-owed
    notes: {note}
    why: {note}
"""


def _heads(root: Path) -> dict[str, str]:
    _git(root, "update-ref", "refs/remotes/origin/main", "HEAD")
    out: dict[str, str] = {}
    for g in move._repo_groups(root, "origin/main", emit=lambda _line: None):
        if paths.FEATURE_HEADS in g.files:
            out[g.owner] = g.files[paths.FEATURE_HEADS][1].decode().strip()
    return out


def _owner(heads: dict[str, str], slug: str) -> str:
    found = [o for o in heads if slug in o]
    assert len(found) == 1, heads
    return found[0]


def test_a_later_spec_edit_does_not_move_a_feature_past_a_later_amendment(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _spec(root, "2026-01-01-alpha")
    _fragment(root, "2026-01-01-alpha", rows=ROW)
    _commit(root, "feat: alpha")
    _spec(root, "2026-01-02-beta")
    _fragment(root, "2026-01-02-beta")
    _commit(root, "feat: beta")
    _fragment(root, "2026-01-01-alpha", rows=ROW, amendments=_amend(0, "first"))
    alpha_amended = _commit(root, "chore: amend r1 from alpha")
    _fragment(root, "2026-01-02-beta", amendments=_amend(1, "second"))
    beta_amended = _commit(root, "chore: amend r1 from beta")
    _spec(root, "2026-01-01-alpha", extra="\n## Test Plan\n")
    _commit(root, "docs: normalise alpha's heading")

    heads = _heads(root)

    assert heads[_owner(heads, "alpha")] == alpha_amended
    assert heads[_owner(heads, "beta")] == beta_amended


def test_a_feature_with_no_amendment_is_still_dated_by_its_newest_edit(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _spec(root, "2026-01-01-alpha")
    _fragment(root, "2026-01-01-alpha", rows=ROW)
    _commit(root, "feat: alpha")
    _spec(root, "2026-01-01-alpha", extra="\nEdited later.\n")
    edited = _commit(root, "docs: edit alpha")

    heads = _heads(root)

    assert heads[_owner(heads, "alpha")] == edited
