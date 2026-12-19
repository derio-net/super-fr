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

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git

__all__ = ["_home", "clean_quiet"]


def test_mixed_report_destinations(
    clean_quiet: CleanProduct, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    product = clean_quiet
    product.feature("renamed")
    feature = product.feature_root("renamed")
    claim = (feature / "feature.yaml").read_text()
    evidence = "docs/acceptance/evidence/walk.txt"
    product.write(
        "renamed",
        {
            "feature.yaml": claim
            + f"""formerly:
  spec: 2026-01-03-original
  plans:
    current: 2026-01-04-first
  paths:
    {evidence}: evidence/captured.txt
""",
            "spec.md": "# Requirements\n",
            "spec-journal.md": "# Decisions\n",
            "plans/current/01.yaml": "phase: 1\n",
            "evidence/captured.txt": "observed\n",
        },
    )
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
            f"widgets:{ARTIFACT_ROOT}/implemented/plans/2026-01-04-first/01.yaml#L1",
            "sibling:README.md#overview",
        ),
        levels={"unit": ("widgets:test_code.py#test_widget",), "ui": (f"widgets:{evidence}#L1",)},
    )
    matrix = Matrix(org="derio-net", repo="widgets", rows=(row,))
    folder = feature.relative_to(product.wt).as_posix()
    expected = Counter(
        {
            f"widgets/blob/fr/{folder}/spec.md#R1": 1,
            f"widgets/blob/fr/{folder}/spec.md#R2": 1,
            f"widgets/blob/fr/{folder}/spec-journal.md#decision": 1,
            f"widgets/tree/fr/{folder}/plans/current": 1,
            f"widgets/blob/fr/{folder}/plans/current/01.yaml#L1": 1,
            "sibling/blob/main/README.md#overview": 1,
            f"widgets/blob/{sha}/test_code.py#L2": 2,  # chip and evidence
            f"widgets/blob/fr/{folder}/evidence/captured.txt#L1": 2,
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
