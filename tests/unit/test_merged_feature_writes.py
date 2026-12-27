"""A feature that has merged stays as it was at its merge, whoever writes (spec
2026-12-12-fr-branch-layout R5): each writing command of fr is run on one, from the branch that
merged, and is refused or writes below `after-merge/` alone.

Every repo is a local sandbox with a bare origin; the forge is not there.
"""

from __future__ import annotations

import os
from contextlib import chdir
from pathlib import Path
from typing import Any

import pytest
from fr.cli import app
from fr.placement import stealth
from fr.records_commit import commit_records
from typer.testing import CliRunner

from tests.unit.settings_repo import feature_id_of, git
from tests.unit.stealth_repo import approved_asks, stealth_home
from tests.unit.test_feature_ownership import (
    HERE,
    ID,
    PLAN,
    SPEC,
    STEALTH_PUSHED,
    Shop,
    make_shop,
    quiet,
)
from tests.unit.test_unconverted_refusal import WRITES

__all__ = ["approved_asks", "quiet", "stealth_home"]

pytestmark = pytest.mark.usefixtures("approved_asks")


@pytest.fixture(params=["quiet", STEALTH_PUSHED])
def shop(request: pytest.FixtureRequest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Shop:
    """The shop of `test_feature_ownership`: the merged feature `fr push`ed its run's work
    before the merge, so under stealth its run is an `@1` one (`STEALTH_PUSHED`)."""
    return make_shop(request.param, tmp_path, monkeypatch)


ROWS = {f"{HERE}/acceptance.yaml": f"""schema_version: 1
feature: {ID}
repo: derio-net/widget
rows:
  - id: idea-works
    capability: ideas
    acceptance: it works.
    origin: ['spec:{ID}#R1']
    status: not-implemented
amendments: []
"""}  # fmt: skip
SPECIFIED = {**SPEC, f"{HERE}/spec.md": SPEC[f"{HERE}/spec.md"] + """
## Implementation Plans

| Plan | Repo | File | Depends on |
|---|---|---|---|

## Verification

strategy: none
- idea-works: none — it is an idea
"""}  # fmt: skip
PLAN_ID = f"{ID}--idea"
UNIT = ("--step", "implement", "--item", "phase/1")

REFUSED: dict[str, tuple[str, ...]] = {
    "acceptance add": ("--id", "new", "--capability", "c", "--acceptance", "a", "--status",
                       "not-implemented", "--origin", f"spec:{ID}#R1"),
    "change add": ("--bump", "patch", "--summary", "s"),
    "plan create": ("--slug", "more", "--target-repo", "derio-net/widget", "--spec", ID),
    "plan edit": ("PLAN_DIR", "--tick", "P1.T1.S1"),
    "plan rework": ("PLAN_DIR",),
    "run advance": (ID,),
    "run claim": (ID, *UNIT, "--agent", "a", "--harness", "claude-code"),
    "run reshape": (ID, "--yes"),
    "run resolve": (ID, *UNIT, "--state", "done"),
    "run start": ("fr-goal-light", "--branch", "feat/build", "--no-fetch"),
    "run target": (ID, "--base", "main"),
    "verification set": ("--run", ID, "--strategy", "live", "--reason", "r"),
}  # fmt: skip
"""What would change the feature: refused, saying that it has merged."""
RECORDS: dict[str, tuple[str, ...]] = {
    "acceptance amend": ("--id", "idea-works", "--op", "set-status", "--status", "manual",
                         "--notes", "n", "--why", "w", "--feature", ID),
    "acceptance set-status": ("--id", "idea-works", "--status", "manual", "--notes", "n",
                              "--feature", ID),
    "journal add": ("--scope", "plan", "--slug", PLAN_ID, "--kind", "decision", "--title", "t",
                    "--global"),
    "push": (),
}  # fmt: skip
"""What is recorded after a merge: it succeeds, below `after-merge/`."""
OTHER: dict[str, tuple[str, ...]] = {
    "acceptance init": (),
    "apply": ("PLAN_DIR", "--yes"),
    "archive": ("PLAN_DIR",),
    "closeout feature": ("--feature", ID),
    "closeout outcome": ("--run", ID, "--step", "1", "--ran", "--evidence", "e"),
    "debt archive-pr": ("--yes",),
    "epic close": ("e", "--yes", "--offline"),
    "epic create": ("e",),
    "epic edit": ("e",),
    "epic publish": ("e", "--yes"),
    "epic save": ("e",),
    "gate pass": ("--pr", "7", "--gate", "tester", "--notes", "n", "--run", ID, "--yes"),
    "journal file": ("--scope", "plan", "--plan-dir", "PLAN_DIR", "--id", "x"),
    "journal resolve": ("--scope", "plan", "--slug", PLAN_ID, "--id", "f", "--state", "fixed",
                        "--note", "n"),
    "migrate artifacts": ("--yes", "--adopt"),
    "migrate dirs": ("--yes",),
    "migrate v1-to-v2": ("--yes",),
    "plan rework-add": ("PLAN_DIR", "--item", "i", "--source", "s"),
    "pr create": ("--title", "feat: t", "--body-file", "body.md"),
    "repair": ("--yes",),
    "run adopt": (PLAN_ID, "--supersede", "--yes"),
    "run fix-check": (ID, "--step", "review-phase", "--item", "phase/1", "--ticket", "t",
                      "--revision", "r", "--fixes", "p1-r1"),
    "tester gate": ("--run", ID, "--yes"),
    "undispatch": ("PLAN_DIR", "--yes"),
    "usage backfill": (),
    "verification walk": ("--run", ID, "--model", "m"),
}  # fmt: skip
"""What says something else, or changes something else; whatever it does, not what merged."""


def test_every_writing_command_is_judged_here() -> None:
    """A new one is put where it belongs, and is run."""
    assert {*REFUSED, *RECORDS, *OTHER} == WRITES
    assert len(REFUSED) + len(RECORDS) + len(OTHER) == len(WRITES)


@pytest.fixture
def merged(shop: Shop, tmp_path: Path) -> tuple[Shop, Path]:
    """The feature of `feat/build`, with a run, pushed and merged; its own workspace, which
    does not hold the merge."""
    shop.write(tmp_path, SPECIFIED | PLAN | ROWS)
    at = shop.on("feat/build")
    shop.fr(at, "run", "adopt", PLAN_ID)
    (at / "a.txt").write_text("a\n")
    git(at, "add", "a.txt")
    git(at, "commit", "-qm", "feat: a")
    shop.fr(at, "push")
    if shop.ref == "main":  # under stealth the run's last step records the pushed head
        with chdir(at):
            commit_records(at, stealth.write_product_head(at, ID, "feat/build"), "chore(fr): head")
    _merge(shop, at)
    return shop, at


def _merge(shop: Shop, at: Path) -> None:
    git(shop.product, "merge", "-q", "--no-ff", "-m", "Merge feat/build", "feat/build")
    git(shop.product, "push", "-q", "origin", "HEAD:main")
    git(at, "fetch", "-q", "origin")


def _feature(shop: Shop, at: Path) -> Path:
    return Path(shop.fr(at, "spec", "show", ID, "--path")).parent


def _frozen(shop: Shop, feature: Path) -> dict[str, Any]:
    """The feature but for `after-merge/`: in this clone's checkout, its HEAD, and at origin."""

    def of(names: list[str]) -> list[str]:
        return [n for n in names if f"{HERE}/" in n and f"{HERE}/after-merge/" not in n]

    files = {p.relative_to(feature).as_posix(): p.read_bytes()
             for p in feature.rglob("*") if p.is_file()}  # fmt: skip
    return {
        "here": {k: v for k, v in files.items() if not k.startswith("after-merge/")},
        "head": of(git(feature, "ls-tree", "-r", "--full-tree", "HEAD").splitlines()),
        "origin": of(git(shop.remote, "ls-tree", "-r", shop.ref).splitlines()),
    }


def _run(at: Path, argv: list[str]) -> Any:
    env = {**os.environ, "FR_REPO_ROOT": str(at), "FR_ISOLATION_TARGET": "worktree"}
    with chdir(at):
        return CliRunner().invoke(app, argv, env=env)


@pytest.mark.parametrize("command", sorted(WRITES))
def test_no_command_changes_what_merged(merged: tuple[Shop, Path], command: str) -> None:
    shop, at = merged
    feature = _feature(shop, at)
    (at / "body.md").write_text("b\n")
    if command == "push":
        (at / "b.txt").write_text("b\n")
        git(at, "add", "b.txt")
        git(at, "commit", "-qm", "feat: late")
    args = (REFUSED | RECORDS | OTHER)[command]
    argv = [*command.split(), *(str(feature / "plans/idea") if a == "PLAN_DIR" else a
                                for a in args)]  # fmt: skip
    before = _frozen(shop, feature)

    result = _run(at, argv)

    said = " ".join(result.output.split())
    if command in REFUSED:
        assert result.exit_code == 2 and "has merged" in said, (said, result.exception)
    if command in RECORDS:
        assert result.exit_code == 0, (said, result.exception)
        # a stealth push records no head: the step that committed the state did
        assert (command, shop.ref) == ("push", "main") or any(feature.glob("after-merge/*"))
    assert "Traceback" not in said
    assert result.exception is None or isinstance(result.exception, SystemExit), said
    assert _frozen(shop, feature) == before, said
    checked = shop.fr(at, "validate", "artifacts", "--allow-migratable")
    assert "has merged, and" not in checked


def test_the_base_clone_changes_it_as_little(merged: tuple[Shop, Path]) -> None:
    """A checkout that writes no feature: the plan is named by its path."""
    shop, at = merged
    feature = _feature(shop, at)
    before = _frozen(shop, feature)
    result = _run(shop.product, ["plan", "edit", str(feature / "plans/idea"), "--tick", "P1.T1.S1"])
    assert result.exit_code == 2 and "has merged" in " ".join(result.output.split())
    assert _frozen(shop, feature) == before


def test_a_branch_used_again_starts_its_next_feature(merged: tuple[Shop, Path]) -> None:
    """Once its checkout holds the merge, which nobody recorded, the branch works on something
    new."""
    shop, at = merged
    feature = _feature(shop, at)
    git(at, "merge", "-q", "--ff-only", "origin/main")
    before = _frozen(shop, feature)

    shop.fr(at, *("change", "add", "--bump", "patch", "--summary", "s"))

    month = feature_id_of("x")[:7]
    assert f"features/{month}/build/change.yaml" in shop.tree()
    assert _frozen(shop, feature) == before


def test_a_run_resumed_after_its_merge_records_the_head_after_it(
    merged: tuple[Shop, Path],
) -> None:
    """`fr isolation up --resume` of a stealth run whose branch went on."""
    shop, at = merged
    feature = _feature(shop, at)
    (at / "b.txt").write_text("b\n")
    git(at, "add", "b.txt")
    git(at, "commit", "-qm", "feat: late")
    git(at, "push", "-q", "origin", "HEAD:feat/build")
    before = _frozen(shop, feature)

    written = stealth.write_product_head(at, ID, "feat/build")

    assert written == [feature / "after-merge/merged.yaml"]
    assert git(at, "rev-parse", "HEAD").strip() in written[0].read_text()
    assert _frozen(shop, feature) == before
    assert stealth.write_product_head(at, ID, "feat/build") == []


DEBUG = ("journal", "add", "--scope", "debug", "--slug", "why", "--kind", "decision", "--title",
         "t")  # fmt: skip


def test_a_debug_journal_goes_to_the_next_feature_or_is_refused(
    merged: tuple[Shop, Path],
) -> None:
    shop, at = merged
    feature = _feature(shop, at)
    before = _frozen(shop, feature)

    said = shop.fr(at, *DEBUG, code=2)
    assert "has merged" in said and "is recorded after a feature's merge" not in said

    git(at, "merge", "-q", "--ff-only", "origin/main")
    shop.fr(at, *DEBUG)
    month = feature_id_of("x")[:7]
    assert (feature.parents[1] / month / "build/debug/why.md").is_file()
    assert _frozen(shop, feature) == before


def test_a_debug_journal_of_the_merged_feature_takes_no_entry(shop: Shop, tmp_path: Path) -> None:
    shop.write(tmp_path, SPECIFIED | PLAN | ROWS)
    at = shop.on("feat/build")
    shop.fr(at, "run", "adopt", PLAN_ID)
    shop.fr(at, *DEBUG)
    (at / "a.txt").write_text("a\n")
    git(at, "add", "a.txt")
    git(at, "commit", "-qm", "feat: a")
    shop.fr(at, "push")
    _merge(shop, at)
    feature = _feature(shop, at)
    before = _frozen(shop, feature)
    argv = list(DEBUG)
    argv[argv.index("why")] = f"{ID}--why"
    assert "has merged" in shop.fr(at, *argv, code=2)
    assert _frozen(shop, feature) == before
