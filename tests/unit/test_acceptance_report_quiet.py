"""GitHub report links name real files on the right branch, including in detached CI (#2116)."""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path
from urllib.parse import unquote

import pytest
from fr.acceptance.model import Matrix, Row
from fr.acceptance.report import render_report
from fr.artifacts.paths import ARTIFACT_ROOT, OLD_ARTIFACT_ROOT
from fr.placement.view import placement_view

from tests.unit import old_branch
from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git
from tests.unit.test_unconverted_read import publish

__all__ = ["_home", "clean_quiet"]


def test_mixed_report_destinations(
    clean_quiet: CleanProduct, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = clean_quiet
    product.feature("renamed")
    feature = product.feature_root("renamed")
    claim = (feature / "feature.yaml").read_text()
    folder = feature.relative_to(product.wt).as_posix()
    old_id = f"{product.feature_id('renamed')}--previous"
    evidence = "docs/acceptance/evidence/walk.txt"
    product.write(
        "renamed",
        {
            "feature.yaml": claim
            + f"""formerly:
  spec: 2026-01-03-original
  plans:
    current: 2026-01-04-first
    better: {old_id}
  paths:
    {evidence}: evidence/captured.txt
    docs/acceptance/evidence/test_old.py: evidence/test_new.py
""",
            "spec.md": "# Requirements\n",
            "spec-journal.md": "# Decisions\n",
            "plans/current/01.yaml": "phase: 1\n",
            "plans/better/01.yaml": "phase: 1\n",
            "evidence/captured.txt": "observed\n",
            "evidence/test_new.py": "# moved\n\ndef test_widget(): pass\n",
        },
    )
    # A local edit has not reached GitHub. Both checkouts must show the published version.
    (feature / "plans/current").rename(feature / "plans/unpublished")
    (feature / "evidence/test_new.py").write_text("def test_widget(): pass\n")
    root = product.root
    (root / "test_code.py").write_text("# code\ndef test_widget(): pass\n")
    git(root, "add", "test_code.py")
    git(root, "commit", "-qm", "product test")
    git(root, "push", "-q", "origin", "HEAD:main")
    sha = git(root, "rev-parse", "HEAD").strip()
    sibling = tmp_path / "sibling"
    git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(sibling))
    clone = tmp_path / "ci"
    git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(clone))
    git(clone, "checkout", "-q", "--detach", sha)

    plan_refs = tuple(
        f"widgets:{base}/{state}plans/2026-01-04-first{slash}"
        for base in (ARTIFACT_ROOT, OLD_ARTIFACT_ROOT)
        for state in ("", "implemented/")
        for slash in ("", "/")
    )
    row = Row(
        id="widget",
        capability="widgets",
        acceptance="Widget works",
        status="ci",
        origin=(
            "spec:2026-01-03-original#R1",
            f"WIDGETS:{OLD_ARTIFACT_ROOT}/implemented/specs/2026-01-03-original-design.md#R2",
            f"widgets:{ARTIFACT_ROOT}/implemented/journals/specs/2026-01-03-original.md#decision",
            "plan:2026-01-04-first",
            *plan_refs,
            f"plan:{old_id}",
            f"widgets:{folder}/plans/previous/01.yaml#L1",
            f"widgets:{ARTIFACT_ROOT}/implemented/plans/2026-01-04-first/01.yaml#L1",
            "sibling:README.md#overview",
        ),
        levels={
            "unit": ("widgets:test_code.py#test_widget",),
            "api": ("widgets:docs/acceptance/evidence/test_old.py#test_widget",),
            "ui": (f"widgets:{evidence}#L1",),
        },
    )
    matrix = Matrix(org="derio-net", repo="widgets", rows=(row,))
    expected = Counter(
        {
            f"widgets/blob/fr/{folder}/spec.md#R1": 1,
            f"widgets/blob/fr/{folder}/spec.md#R2": 1,
            f"widgets/blob/fr/{folder}/spec-journal.md#decision": 1,
            f"widgets/tree/fr/{folder}/plans/current": 1 + len(plan_refs),
            f"widgets/tree/fr/{folder}/plans/better": 1,
            f"widgets/blob/fr/{folder}/plans/better/01.yaml#L1": 1,
            f"widgets/blob/fr/{folder}/plans/current/01.yaml#L1": 1,
            "sibling/blob/main/README.md#overview": 1,
            f"widgets/blob/{sha}/test_code.py#L2": 2,  # chip and evidence
            f"widgets/blob/fr/{folder}/evidence/captured.txt#L1": 2,
            f"widgets/blob/fr/{folder}/evidence/test_new.py#L3": 2,
        }
    )
    for checkout in (root, clone):
        if checkout == clone:
            monkeypatch.setenv("HOME", str(tmp_path / "ci-home"))
            monkeypatch.setenv("CI", "true")
        for fmt in ("html", "md"):
            report = render_report(matrix, checkout, checkout, "..", "github", sha, fmt)
            links = re.findall(r'https://github.com/derio-net/([^">]+)', report)
            assert Counter(map(unquote, links)) == expected
        for link in expected:
            repo, kind, ref, path = link.partition("#")[0].split("/", 3)
            where = sibling if repo == "sibling" else checkout
            rev = "origin/fr" if ref == "fr" else ref
            assert git(where, "cat-file", "-t", f"{rev}:{path}").strip() == kind
    assert len(git(clone, "worktree", "list").splitlines()) == 1


def test_local_conversion_never_appears_in_published_links(tmp_path: Path) -> None:
    root = tmp_path / "work"
    old_branch.old_branch(root)
    publish(root)
    git(root, "checkout", "-q", "--detach", "main")
    plan = f"{ARTIFACT_ROOT}/plans/{old_branch.PLAN}"
    journal = f"{ARTIFACT_ROOT}/journals/plans/{old_branch.PLAN}.md"
    ledger = f"ledger/feat__x/{journal}"
    evidence = "docs/acceptance/evidence/seen.md"
    row = Row(
        id="widget",
        capability="widgets",
        acceptance="Widget works",
        status="ci",
        origin=(
            f"spec:{old_branch.SPEC}#R1",
            f"plan:{old_branch.PLAN}",
            f"widgets:{plan}/01.yaml",
            f"widgets:{journal}#a",
            f"widgets:{ledger}#d",
            "epic:big",
            f"widgets:{old_branch.MOVED}/{ARTIFACT_ROOT}/specs/{old_branch.SPEC}-design.md#R2",
            f"widgets:{old_branch.X}/{plan}/#phase",
            f"widgets:features/moved__legacy/{evidence}#L1",
        ),
        levels={"ui": (f"widgets:{evidence}",)},
    )
    matrix = Matrix(org="derio-net", repo="widgets", rows=(row,))
    expected = {
        f"blob/fr/{old_branch.MOVED}/{ARTIFACT_ROOT}/specs/{old_branch.SPEC}-design.md#R1",
        f"tree/fr/{old_branch.X}/{plan}",
        f"blob/fr/{old_branch.X}/{plan}/01.yaml",
        f"blob/fr/{old_branch.X}/{journal}#a",
        f"blob/fr/{ledger}#d",
        f"blob/fr/epics/{ARTIFACT_ROOT}/epics/big.md",
        f"blob/fr/features/moved__legacy/{evidence}",
        f"blob/fr/{old_branch.MOVED}/{ARTIFACT_ROOT}/specs/{old_branch.SPEC}-design.md#R2",
        f"tree/fr/{old_branch.X}/{plan}#phase",
        f"blob/fr/features/moved__legacy/{evidence}#L1",
    }
    for fmt in ("html", "md"):
        report = render_report(matrix, root, root, "..", "github", "main", fmt)
        links = re.findall(r'https://github.com/derio-net/widgets/([^">]+)', report)
        assert set(links) == expected
    for link in expected:
        kind, _, path = link.partition("#")[0].split("/", 2)
        assert git(root, "cat-file", "-t", f"origin/fr:{path}").strip() == kind

    # Publish the same conversion. The old physical names must follow it without
    # conflating the post-merge journal with the file it continued.
    converted = placement_view(root).layout().pushed
    assert converted is not None
    git(root, "update-ref", "refs/remotes/origin/fr", converted[1])
    for fmt in ("html", "md"):
        report = render_report(matrix, root, root, "..", "github", "main", fmt)
        links = re.findall(r'https://github.com/derio-net/widgets/([^">]+)', report)
        assert len(links) == len(expected) + 1  # evidence appears as both chip and detail
        for link in links:
            kind, ref, name = link.partition("#")[0].split("/", 2)
            assert ref == "fr"
            assert git(root, "cat-file", "-t", f"origin/fr:{name}").strip() == kind
        assert "blob/fr/repo/evidence/seen.md#L1" in links
        for anchor in ("a", "d"):
            (dest,) = [link for link in links if link.endswith(f"#{anchor}")]
            name = dest.partition("#")[0].split("/", 2)[2]
            text = git(root, "show", f"origin/fr:{name}")
            assert f" id={anchor} " in text
            assert (" id=d " in text) == (anchor == "d")


def test_physical_references_after_feature_rename(
    clean_quiet: CleanProduct, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = clean_quiet
    product.feature("before")
    product.write("before", {"spec.md": "# R1\n", "spec-journal.md": "# Notes\n"})
    original = product.feature_id("before")
    feature = product.feature_root("before")
    old = feature.relative_to(product.wt).as_posix()
    renamed = feature.with_name("after")
    feature.rename(renamed)
    new = renamed.relative_to(product.wt).as_posix()
    with (renamed / "feature.yaml").open("a") as out:
        out.write(f"formerly:\n  spec: {original}\n")
    shared = product.wt / "repo/evidence"
    shared.mkdir(parents=True, exist_ok=True)
    (shared / "seen.md").write_text("seen\n")
    (shared / "product.md").write_text("not product\n")
    git(product.wt, "add", "-A")
    git(product.wt, "commit", "-qm", "rename feature and publish shared evidence")
    git(product.wt, "push", "-q", "origin", "HEAD:fr")
    code = product.root / "repo/evidence/product.md"
    code.parent.mkdir(parents=True)
    code.write_text("product\n")
    git(product.root, "add", "repo")
    git(product.root, "commit", "-qm", "same path in product")
    git(product.root, "push", "-q", "origin", "HEAD:main")
    sha = git(product.root, "rev-parse", "HEAD").strip()
    clone = tmp_path / "ci"
    git(tmp_path, "clone", "-q", str(tmp_path / "origin.git"), str(clone))
    git(clone, "checkout", "-q", "--detach", sha)
    row = Row(
        id="physical",
        capability="widgets",
        acceptance="Widget works",
        status="ci",
        origin=(
            f"widgets:{old}/spec.md#R1",
            f"widgets:{old}/spec-journal.md#notes",
            "widgets:repo/evidence/seen.md#L1",
            "widgets:repo/evidence/product.md#L1",
        ),
    )
    matrix = Matrix(org="derio-net", repo="widgets", rows=(row,))
    expected = {
        f"fr/{new}/spec.md#R1",
        f"fr/{new}/spec-journal.md#notes",
        "fr/repo/evidence/seen.md#L1",
        f"{sha}/repo/evidence/product.md#L1",
    }
    for root in (product.root, clone):
        if root == clone:
            monkeypatch.setenv("HOME", str(tmp_path / "ci-home"))
            monkeypatch.setenv("CI", "true")
        for fmt in ("html", "md"):
            report = render_report(matrix, root, root, "..", "github", sha, fmt)
            links = re.findall(r'https://github.com/derio-net/widgets/blob/([^">]+)', report)
            assert set(links) == expected
        for link in expected:
            ref, path = link.partition("#")[0].split("/", 1)
            rev = "origin/fr" if ref == "fr" else ref
            assert git(root, "cat-file", "-t", f"{rev}:{path}").strip() == "blob"
