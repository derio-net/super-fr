"""A branch that is not in the clean layout is read and never written: every command that
writes refuses it and names `fr placement convert` (spec 2026-12-12-fr-branch-layout R19). The
one exception is what `fr ops` records, which goes where the older fr has it.

Every repo is a local sandbox with a bare remote.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
import typer
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.cli import app
from fr.isolation.hostworktree import HostWorktreeTarget
from fr.placement import modes
from fr.placement.modes import CONVERT, DRIVERS, EITHER, PATHS, READS, writes
from fr.settings import SettingsError
from typer.testing import CliRunner

from tests.unit.clean_product import clean_quiet
from tests.unit.placement_product import Product, _home, _row, quiet, stealthy
from tests.unit.settings_repo import feature_id_of, git
from tests.unit.test_ops_prove import Prompt, prompt

__all__ = ["_home", "clean_quiet", "prompt", "quiet", "stealthy"]

WRITES = frozenset(
    {
        "acceptance add", "acceptance amend", "acceptance init", "acceptance set-status",
        "apply", "archive",
        "change add",
        "closeout feature", "closeout outcome",
        "debt archive-pr",
        "epic close", "epic create", "epic edit", "epic publish", "epic save",
        "gate pass",
        "journal add", "journal file", "journal resolve",
        "migrate artifacts", "migrate dirs", "migrate v1-to-v2",
        "plan create", "plan edit", "plan rework", "plan rework-add",
        "pr create",
        "push",
        "repair",
        "run adopt", "run advance", "run claim", "run fix-check", "run reshape", "run resolve",
        "run start",
        "run target",
        "tester gate",
        "undispatch",
        "usage backfill",
        "verification set", "verification walk",
    }
)  # fmt: skip


def _commands(group: Any = None, names: tuple[str, ...] = ()) -> Iterator[str]:
    """Every command of fr, as `fr.placement.modes` names them."""
    group = typer.main.get_command(app) if group is None else group
    below = getattr(group, "commands", None)
    if below is None or (names and group.invoke_without_command):
        yield " ".join(names)
    for name, sub in (below or {}).items():
        yield from _commands(sub, (*names, name))


def test_every_command_is_a_decision() -> None:
    """A new command writes until someone lists it: list it here, or in `READS` with the
    reason that it changes nothing on the placement branch."""
    known = set(_commands())
    judged = {c for c in known if c.partition(" ")[0] in EITHER | DRIVERS or c == PATHS}
    assert {c for c in known if writes(c)} == WRITES
    assert known - judged - WRITES == READS, "a name in `READS` that is no command, or misses"
    assert {c.partition(" ")[0] for c in judged} == EITHER | DRIVERS | {"settings"}


# --- nothing is written -------------------------------------------------------------------


@pytest.fixture(params=["quiet", "stealthy"])
def old(request: pytest.FixtureRequest) -> Product:
    """A product whose placement branch holds the feature `a` in the old layout, with the
    checkout of `feat/a`."""
    product: Product = request.getfixturevalue(request.param)
    product.feature("a", rows=[_row("alpha-spins")])
    if request.param == "quiet":
        git(product.root, "checkout", "-q", "feat/a")
    return product


def _state(product: Product) -> dict[str, str]:
    """What a command could change: the placement's checkout, its branch here and on the
    remote, the product's tree and its refs, and the host's own configuration."""
    remote, branch = product.fr_push
    return {
        "tree": git(product.wt, "status", "--porcelain", "--ignored"),
        "files": "\n".join(sorted(p.as_posix() for p in product.space.root.rglob("*"))),
        "head": git(product.wt, "rev-parse", "HEAD"),
        "remote": git(product.wt, "ls-remote", remote, branch),
        "product": git(product.root, "status", "--porcelain"),
        "refs": git(product.root, "for-each-ref"),
    }


def _run(root: Path, *argv: str) -> Any:
    return CliRunner().invoke(app, list(argv), env={**os.environ, "FR_REPO_ROOT": str(root)})


WRITING_FORM = {"run reshape": ("--yes",)}
"""Flags a command needs before it writes: bare `run reshape` is a pure preview (spec
2026-12-batch-workflow-solo §B), which reads the old layout like any reader."""


def test_every_writing_command_refuses_and_changes_nothing(old: Product) -> None:
    before = _state(old)
    for command in sorted(WRITES):
        result = _run(old.root, *command.split(), *WRITING_FORM.get(command, ()))
        said = " ".join(result.output.split())
        assert result.exit_code == 2, (command, result.output, result.exception)
        assert CONVERT in said and "old layout" in said and "features/feat__a" in said, command
        assert "nothing was written" in said, command
    assert _state(old) == before


@pytest.mark.parametrize(
    "argv",
    [
        ("journal", "add", "--scope", "spec", "--slug", "x", "--kind", "decision", "--title", "t"),
        ("change", "add", "--bump", "patch", "--summary", "s"),
        ("run", "start", "fr-goal", "--branch", "feat/a"),
        ("acceptance", "set-status", "--id", "alpha-spins", "--status", "ci", "--notes", "n"),
        ("closeout", "feature", "--feature", "a", "--yes"),
        ("settings", "paths", "--shell"),
    ],
    ids=lambda argv: " ".join(argv[:2]),
)
def test_a_whole_command_line_is_refused_the_same_way(old: Product, argv: tuple[str, ...]) -> None:
    before = _state(old)
    result = _run(old.root, *argv)
    assert result.exit_code == 2, (result.output, result.exception)
    assert CONVERT in " ".join(result.output.split())
    assert _state(old) == before


def test_the_hooks_question_for_the_places_is_answered(old: Product) -> None:
    """`--no-create` is what the hooks call, in every checkout: it computes and writes nothing."""
    before = _state(old)
    result = _run(old.root, "settings", "paths", "--no-create", "--shell")
    assert result.exit_code == 0, result.output
    assert _state(old) == before


def test_a_branch_in_both_layouts_is_refused_to_readers_and_folded_by_a_writer(
    clean_quiet: Product,
) -> None:
    clean_quiet.feature("a")
    left = clean_quiet.wt / "features/feat__late/OWNER"
    left.parent.mkdir()
    left.write_text("feat/late\n")
    clean_quiet.wt_commit(left.parent, "chore(fr): a commit an older fr made")
    before = _state(clean_quiet)
    for command in ("status", "acceptance status", "validate artifacts", "debt"):
        result = _run(clean_quiet.root, *command.split())
        said = " ".join(result.output.split())
        assert result.exit_code != 0, (command, result.output)
        assert CONVERT in said and "features/feat__late" in said, said
    assert _state(clean_quiet) == before
    _run(clean_quiet.root, "acceptance", "add")  # it lacks its options, and is let this far
    assert not left.exists()
    tip = git(clean_quiet.wt, "rev-parse", "HEAD").strip()
    assert tip in git(clean_quiet.wt, "ls-remote", "origin", "refs/heads/fr"), "pushed at once"
    found = _run(clean_quiet.root, "acceptance", "status")
    assert "no acceptance rows" in found.output, found.output  # it reads again: there are none


def test_an_empty_branch_starts_clean(clean_quiet: Product) -> None:
    argv = ["change", "add", "--bump", "patch", "--summary", "s"]
    git(clean_quiet.root, "checkout", "-q", "-b", "feat/new")
    result = _run(clean_quiet.root, *argv)
    assert result.exit_code == 0, (result.output, result.exception)
    month, name = feature_id_of("new")[:7], "new"
    there = sorted(p.name for p in (clean_quiet.wt / "features" / month / name).iterdir())
    assert there == ["change.yaml", "feature.yaml"]


def test_a_writer_that_is_no_command_meets_the_same_refusal(old: Product) -> None:
    """The wave driver's close-out, and whoever asks for the layout to write in."""
    from fr.artifacts.layout import layout_for
    from fr.closeout import CloseOutRefused, close_out

    before = _state(old)
    with pytest.raises(SettingsError, match=CONVERT):
        layout_for(old.root)
    with modes.reading(), pytest.raises(CloseOutRefused, match=CONVERT):
        close_out(old.root, feature="feat__a")
    assert _state(old) == before


# --- `fr ops`' own records ------------------------------------------------------------------

PLAN = "2026-12-01-a"
OPS = """schema_version: 1
ops:
  - id: rehearse
    summary: Rehearse the conversion
    phase: pre-merge
    check: proof
"""


@pytest.fixture
def with_ops(
    quiet: Product, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, prompt: Prompt
) -> Product:
    """The old feature `a` with a plan that has one op, and the workspace that acts for it."""
    from tests.unit.test_placement_merged_archive import _complete_plan

    monkeypatch.setenv("FR_OPS_TRUST_DIR", str(tmp_path / "trust"))
    monkeypatch.setenv("FR_ISOLATION_TARGET", "worktree")
    monkeypatch.setattr("fr.ops.profile.in_ops_profile", lambda *a, **k: True)
    monkeypatch.setattr("fr.ops.load._tip_text", lambda *a, **k: None)
    monkeypatch.setattr("fr.ops.trust.repo_key", lambda _root: "work")
    quiet.feature("a")
    plan = _complete_plan(quiet.feature_root("a"), PLAN)
    (plan / "ops.yaml").write_text(OPS)
    quiet.fr_commit("a")
    return quiet


def _trust(at: Path, plan_dir: Path) -> None:
    """The operator's grant, in the test's own trust directory."""
    from fr.ops import trust
    from fr.ops.load import load_ops, load_ops_config

    tree = dict(sorted({**trust.head_tree(at), **trust.artifact_tree(at, plan_dir)}.items()))
    ops, digest = load_ops(plan_dir, at).ops, trust.tree_digest(tree)
    fp = trust.fingerprint(ops, load_ops_config(at), at, code_tree=digest)
    trust.grant_trust(at, PLAN, fp, tree=tree)


def test_what_fr_ops_records_goes_to_the_old_plan_journal(
    with_ops: Product, monkeypatch: pytest.MonkeyPatch
) -> None:
    at = Path(HostWorktreeTarget(with_ops.root).up(profile=None, branch="feat/a").worktree)
    monkeypatch.chdir(at)
    _trust(at, with_ops.feature_root("a") / ARTIFACT_ROOT / "plans" / PLAN)
    with_ops.fr_commit("a")  # the grant's own entry, which `fr ops trust` commits
    head = git(with_ops.wt, "rev-parse", "HEAD").strip()
    proved = _run(at, "ops", "prove", "rehearse", "--note", "seen", "--plan", PLAN)
    assert proved.exit_code == 0, (proved.output, proved.exception)
    journal = f"features/feat__a/{ARTIFACT_ROOT}/journals/plans/{PLAN}.md"
    assert git(with_ops.wt, "diff", "--name-only", head, "HEAD").split() == [journal]
    assert "id=op-rehearse-1 " in (with_ops.wt / journal).read_text()
    assert git(with_ops.wt, "status", "--porcelain") == ""  # committed by the command

    shown = _run(at, "ops", "status", "--plan", PLAN)
    assert "DONE (proof)" in shown.output, shown.output
    # nothing else is written there, from that workspace either
    argv = ["journal", "add", "--scope", "plan", "--slug", PLAN, "--kind", "decision"]
    assert _run(at, *argv, "--title", "t").exit_code == 2
    assert git(with_ops.wt, "status", "--porcelain") == ""
