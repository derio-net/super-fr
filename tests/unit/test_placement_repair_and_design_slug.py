"""Two defects a live walk of 7.0.0rc5 found at the plan step (debug journal
2026-11-14-placement-repair-and-design-slug).

1. `fr repair --yes` under quiet and stealth asked the PRODUCT checkout's git about the
   superpowers dir, which sits in the `fr` worktree or the tracking clone: git exits 128
   and the guard raised a `CalledProcessError` traceback. `paths_dirty` now asks each
   path's own checkout, and a git failure is a refusal. A placement branch has no archive
   since, so there `fr repair` finds nothing.
2. A row citing `spec:<stem>-design#R<n>` resolves (the resolver tries `<slug>.md`) but
   matched no spec: `origin_fragment` compared it with the stem minus `-design`. Every
   reader of the rows citing a spec saw none, so `fr plan self-review` refused the plan.
   Not placement-specific; the stealth walk's agent happened to spell it that way.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml
from fr.archive import paths_dirty
from fr.artifacts.paths import KIND_DIRS
from fr.requirements import is_cited, origin_fragment

from tests.unit.settings_repo import make_repo
from tests.unit.test_placement_plan_paths import (  # noqa: F401
    PHASES,
    SPEC,
    SPEC_TEXT,
    _create,
    _fr,
    quiet,
)

SLUG = "2026-11-13-q"
SPEC_FILE = f"{SLUG}-design.md"
SPEC_REF = f"derio-net/q:{KIND_DIRS['spec']}/{SPEC_FILE}"


def _git(cwd: Path, *argv: str) -> None:
    subprocess.run(["git", "-C", str(cwd), *argv], check=True, capture_output=True)


def _repo(path: Path) -> Path:
    path.mkdir(parents=True)
    _git(path, "init", "-q", "-b", "main")
    _git(path, "config", "user.email", "t@example.com")
    _git(path, "config", "user.name", "t")
    (path / "a.txt").write_text("a\n")
    _git(path, "add", "-A")
    _git(path, "commit", "-qm", "seed")
    return path


# --- 1. paths_dirty asks the checkout that holds each path ------------------------------


def test_paths_dirty_reads_a_path_held_by_another_checkout(tmp_path: Path) -> None:
    product = _repo(tmp_path / "product")
    other = _repo(tmp_path / "other")
    assert paths_dirty(product, other / "a.txt") is False
    (other / "a.txt").write_text("changed\n")
    assert paths_dirty(product, other / "a.txt") is True
    assert paths_dirty(product, product / "a.txt") is False


def test_paths_dirty_refuses_rather_than_raising_when_git_cannot_answer(
    tmp_path: Path,
) -> None:
    product = _repo(tmp_path / "product")
    stray = tmp_path / "not-a-repo"
    stray.mkdir()
    from fr.archive import GitStatusError

    with pytest.raises(GitStatusError, match="cannot read the git status"):
        paths_dirty(product, stray)


@pytest.mark.parametrize("argv", [(), ("--yes",)])
def test_fr_repair_under_quiet_finds_nothing_to_repair(
    quiet: tuple[Path, Path],  # noqa: F811
    tmp_path: Path,
    argv: tuple[str, ...],
) -> None:
    """A spec of the placement branch never moves, so no reference to it goes stale."""
    worktree, _ = quiet
    meta = _create(worktree, tmp_path, SPEC) / "_meta.yaml"
    before = meta.read_bytes()
    code, out = _fr(worktree, "repair", *argv)
    assert code == 0 and "nothing to repair" in out, out
    assert meta.read_bytes() == before


# --- 2. a logical origin spelled with the spec file's `-design` stem --------------------


@pytest.mark.parametrize("slug", [SLUG, f"{SLUG}-design"])
def test_a_logical_origin_names_its_spec_with_or_without_design(slug: str) -> None:
    assert origin_fragment(f"spec:{slug}#R1", SPEC_REF) == "R1"


def test_is_cited_reads_a_design_spelled_origin() -> None:
    from fr.acceptance.model import Matrix, Row

    row = Row.model_validate(
        {
            "id": "q-hello",
            "capability": "hello",
            "acceptance": "the tool says hello",
            "origin": [f"spec:{SLUG}-design#R1"],
            "status": "not-implemented",
        }
    )
    assert is_cited("R1", Matrix(rows=[row]), SPEC_REF)


@pytest.fixture
def product(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A `repo` checkout with a dated spec: only there does a spec's file end in `-design`."""
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    spec = root / KIND_DIRS["spec"] / SPEC_FILE
    spec.parent.mkdir(parents=True)
    spec.write_text(SPEC_TEXT)
    for argv in (
        ("acceptance", "init"),
        ("acceptance", "add", "--id", "q-hello", "--capability", "hello",
         "--acceptance", "the tool says hello", "--origin", f"spec:{SLUG}-design#R1",
         "--status", "not-implemented", "--notes", "n", "--repo", "derio-net/q"),
    ):  # fmt: skip
        code, out = _fr(root, *argv)
        assert code == 0, out
    return root


def test_a_design_spelled_origin_is_written_canonically_in_the_runs_fragment(
    product: Path,
) -> None:
    frags = product / KIND_DIRS["acceptance-fragment"]
    assert not (frags / f"{SLUG}-design.yaml").exists(), sorted(p.name for p in frags.iterdir())
    (row,) = yaml.safe_load((frags / f"{SLUG}.yaml").read_text())["rows"]
    assert row["origin"] == [f"spec:{SLUG}#R1"]


def test_plan_self_review_passes_a_plan_whose_rows_spell_the_design_stem(
    product: Path, tmp_path: Path
) -> None:
    # A row as an agent wrote it before this fix: the fragment named after the `-design`
    # stem, the origin spelled the same way.
    frags = product / KIND_DIRS["acceptance-fragment"]
    own = frags / f"{SLUG}.yaml"
    doc = yaml.safe_load(own.read_text())
    doc["rows"][0]["origin"] = [f"spec:{SLUG}-design#R1"]
    if "feature" in doc:
        doc["feature"] = f"{SLUG}-design"
    (frags / f"{SLUG}-design.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    own.unlink()
    phases = tmp_path / "phases.yaml"
    phases.write_text(yaml.safe_dump(PHASES))
    code, out = _fr(
        product, "plan", "create", "--slug", SLUG, "--target-repo", "derio-net/q",
        "--spec", SPEC_FILE, "--phases-file", str(phases),
    )  # fmt: skip
    assert code == 0, out
    code, out = _fr(product, "plan", "self-review", str(product / KIND_DIRS["plan"] / SLUG))
    assert "serves no ask" not in out, out
    assert "no matrix row citing the spec" not in out, out
    assert code == 0, out
