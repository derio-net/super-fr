"""The `fr` branch's bookkeeping is input from whoever can push to it (lens
l-security-r2): a `branch` in a `feature.yaml` that is no safe branch name
is ignored, a `base` or `heads` that is no full commit id makes the file invalid, and a branch
printed into a suggested shell command is quoted. Local sandboxes only; no forge is reached."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from fr.closeout import archive_branch_command
from fr.placement import merged
from fr.placement.quiet import owner_of

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import _home
from tests.unit.settings_repo import git

__all__ = ["_home", "clean_quiet"]

SHA = "a" * 40
CRAFTED = [
    "feat/a $(touch pwned)",
    "feat/a\nrm -rf ~",
    "feat/a\x1b[2Jx",
    "-oProxyCommand=x",
    "feat/a\tid",
]


def _owner(tmp_path: Path, text: str) -> Path:
    froot = tmp_path / "features/2026-12/a"
    froot.mkdir(parents=True, exist_ok=True)
    (froot / "feature.yaml").write_text(yaml.safe_dump({"fr_schema": 1, "branch": text}))
    return froot


@pytest.mark.parametrize("text", CRAFTED)
def test_a_crafted_owner_is_ignored_with_a_notice_that_does_not_echo_it(
    tmp_path: Path, text: str, capsys: pytest.CaptureFixture[str]
) -> None:
    _owner(tmp_path, text)
    assert owner_of(tmp_path, "2026-12-a") is None
    err = capsys.readouterr().err
    assert "feature.yaml" in err and "2026-12-a" in err
    assert text.strip() not in err and "pwned" not in err and "rm -rf" not in err


def test_a_valid_owner_still_reads(tmp_path: Path) -> None:
    _owner(tmp_path, "feat/a;x")
    assert owner_of(tmp_path, "2026-12-a") == "feat/a;x"


def test_the_archive_command_quotes_the_branch() -> None:
    assert archive_branch_command("feat/a") == "fr archive --branch feat/a"
    assert archive_branch_command("feat/a;x") == "fr archive --branch 'feat/a;x'"
    # a backtick is legal in a git branch name: quoted, it is inert
    assert archive_branch_command("feat/a`id`") == "fr archive --branch 'feat/a`id`'"


def test_a_base_or_a_head_that_is_no_full_sha_is_never_used(tmp_path: Path) -> None:
    froot = _owner(tmp_path, "feat/a")
    good = {"fr_schema": 1, "branch": "feat/a", "base": SHA, "heads": [SHA, "b" * 64]}
    (froot / "feature.yaml").write_text(yaml.safe_dump(good))
    assert merged.base_of(froot) == SHA
    assert merged.recorded_heads(froot) == [SHA, "b" * 64]
    for crafted in ({"base": "--output=/tmp/x"}, {"heads": [SHA, "-x"]}, {"heads": ["abc123"]}):
        (froot / "feature.yaml").write_text(yaml.safe_dump({**good, **crafted}))
        assert merged.base_of(froot) is None
        assert merged.recorded_heads(froot) == []


def test_a_crafted_owner_never_reaches_the_sweep_or_debt(clean_quiet: CleanProduct) -> None:
    from fr.archive import merge_evidence
    from fr.closeout import plan_sweep
    from fr.debt.engine import compute

    quiet = clean_quiet
    quiet.feature("a")
    plan = quiet.complete_plan("a").name
    quiet.fr_commit("a")
    quiet.merge("a")
    crafted = {"fr_schema": 1, "branch": "feat/a $(touch pwned)"}
    (quiet.feature_root("a") / "feature.yaml").write_text(yaml.safe_dump(crafted))
    git(quiet.space.root, "commit", "-qam", "crafted")
    sweep = plan_sweep(quiet.root, merge_evidence(quiet.root, fetch=False))
    assert all("pwned" not in c for c in sweep.commands.values())
    assert plan not in sweep.branches and "pwned" not in repr(sweep.branches)
    report = compute(quiet.root, forge=None, now=datetime.now(UTC))
    assert "pwned" not in repr(report)
