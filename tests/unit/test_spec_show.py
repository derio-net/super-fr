"""`fr spec show <slug>` (spec 2026-12-03-metadata-off-product-branch R20): where a spec is,
under every placement, live or archived, with no worktree made.

Every repo is a local sandbox; a forge URL is made by pointing `origin` at a reserved name
after the objects are in place (nothing is fetched).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from fr.artifacts.paths import KIND_DIRS
from fr.cli import app
from typer.testing import CliRunner

from tests.unit.clean_product import CleanProduct, clean_quiet
from tests.unit.placement_product import Product, _home, quiet, stealthy
from tests.unit.settings_repo import git, make_repo

__all__ = ["_home", "clean_quiet", "quiet", "stealthy"]

SLUG = "2026-12-01-widgets"
NAME = f"{SLUG}-design.md"
FORGE = "https://forge.example/acme/widgets.git"
LINK = "https://forge.example/acme/widgets/blob"


def _show(*argv: str):
    return CliRunner().invoke(app, ["spec", "show", *argv], env={"FR_REPO_ROOT": os.getcwd()})


def _lines(out: str) -> list[str]:
    return [line for line in out.splitlines() if line.strip()]


def _spec(product: Product, feature: str, kind: str = "spec", name: str = NAME) -> None:
    d = product.feature_root(feature) / KIND_DIRS[kind]
    d.mkdir(parents=True, exist_ok=True)
    (d / name).write_text("# A spec\n")
    product.fr_commit(feature, f"chore(fr): {kind} of {feature}")


def test_repo_prints_the_path_and_the_url_of_a_live_and_an_archived_spec(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    live, archived = root / KIND_DIRS["spec"], root / KIND_DIRS["spec-archived"]
    live.mkdir(parents=True)
    archived.mkdir(parents=True)
    (live / NAME).write_text("# live\n")
    (archived / "2026-11-01-old-design.md").write_text("# old\n")
    git(root, "add", "-A")
    git(root, "commit", "-qm", "docs: specs")
    git(root, "remote", "set-url", "origin", FORGE)
    head = git(root, "rev-parse", "HEAD").strip()
    got = _show(SLUG)
    assert got.exit_code == 0, got.output
    path, url = _lines(got.stdout)
    assert Path(path).resolve() == (live / NAME).resolve()
    assert url == f"url: {LINK}/{head}/{KIND_DIRS['spec']}/{NAME}"
    old = _show("2026-11-01-old")
    assert (
        Path(_lines(old.stdout)[0]).resolve() == (archived / "2026-11-01-old-design.md").resolve()
    )
    assert f"/{KIND_DIRS['spec-archived']}/" in old.stdout
    assert _lines(_show(SLUG, "--path").stdout) == [path]  # the path alone


def test_repo_unknown_slug_exits_2_naming_the_placement(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = make_repo(tmp_path)
    monkeypatch.chdir(root)
    got = _show("no-such-spec")
    assert got.exit_code == 2
    assert "placement repo" in got.output and "no-such-spec" in got.output


@pytest.mark.parametrize("kind", ["spec", "spec-archived"])
def test_quiet_reads_the_fr_branch_and_links_below_features(quiet: Product, kind: str) -> None:
    from fr.placement.quiet import worktree_path

    _spec(quiet, "a", kind)
    git(quiet.root, "remote", "set-url", "origin", FORGE)
    tip = git(quiet.root, "rev-parse", "refs/remotes/origin/fr").strip()
    got = _show(SLUG)
    assert got.exit_code == 0, got.output
    path, url = _lines(got.stdout)
    assert path == str(worktree_path(quiet.root) / "features/feat__a" / KIND_DIRS[kind] / NAME)
    assert url == f"url: {LINK}/{tip}/features/feat__a/{KIND_DIRS[kind]}/{NAME}"


def test_quiet_unknown_slug_names_the_placement_and_the_ref(quiet: Product) -> None:
    _spec(quiet, "a")
    got = _show("nothing-here")
    assert got.exit_code == 2
    out = " ".join(got.output.split())
    assert "placement quiet" in out and "origin/fr" in out


def test_a_slug_two_features_hold_is_refused_naming_both(quiet: Product) -> None:
    _spec(quiet, "a")
    _spec(quiet, "b", "spec-archived")
    got = _show(SLUG)
    assert got.exit_code == 2
    out = " ".join(got.output.split())
    assert "feat__a" in out and "feat__b" in out and "more than one" in out


def test_stealth_links_the_tracking_repo(stealthy: Product) -> None:
    _spec(stealthy, "a")
    git(stealthy.wt, "remote", "set-url", "origin", "https://forge.example/acme/tracking.git")
    got = _show(SLUG)
    assert got.exit_code == 0, got.output
    path, url = _lines(got.stdout)
    assert Path(path).is_relative_to(stealthy.wt) and path.endswith(f"/{NAME}")
    assert url.startswith("url: https://forge.example/acme/tracking/blob/")
    assert url.endswith(f"/features/feat__a/{KIND_DIRS['spec']}/{NAME}")


def test_no_test_wrote_outside_its_sandbox(quiet: Product, tmp_path: Path) -> None:
    assert Path(os.getcwd()).resolve().is_relative_to(tmp_path.resolve())


@pytest.mark.parametrize("committed", [False, True], ids=["unsaved", "committed-unpushed"])
def test_quiet_finds_a_spec_the_fr_worktree_holds_but_the_branch_does_not_yet(
    quiet: Product, committed: bool
) -> None:
    """A spec written in this workspace's `fr` worktree and not pushed is the spec: R20's
    `--spec "$(fr spec show <slug> --path)"` is what fr-brainstorming-and-plan runs before
    anything is pushed (review p7-r4)."""
    from fr.placement.quiet import worktree_path

    quiet.feature("a")  # the feature root exists on the branch, with no spec yet
    d = quiet.feature_root("a") / KIND_DIRS["spec"]
    d.mkdir(parents=True, exist_ok=True)
    (d / NAME).write_text("# not pushed\n")
    if committed:
        quiet.fr_commit("a", "chore(fr): spec", push=False)
    got = _show(SLUG)
    assert got.exit_code == 0, got.output
    path, url = _lines(got.stdout)
    assert path == str(worktree_path(quiet.root) / "features/feat__a" / KIND_DIRS["spec"] / NAME)
    assert url.startswith("url: none")
    assert _lines(_show(SLUG, "--path").stdout) == [path]


def test_quiet_a_pushed_spec_is_still_linked_when_the_worktree_holds_it(quiet: Product) -> None:
    _spec(quiet, "a")
    git(quiet.root, "remote", "set-url", "origin", FORGE)
    got = _show(SLUG)
    assert got.exit_code == 0, got.output
    assert _lines(got.stdout)[1].startswith(f"url: {LINK}/")


def test_quiet_a_live_spec_with_an_unread_branch_says_the_branch_was_not_read(
    clean_quiet: CleanProduct,
) -> None:
    """l-errors-r13: with the artifact branch unreadable, a spec found in the live checkout
    printed `url: none` and nothing else: uniqueness was unchecked and nothing said so."""
    quiet = clean_quiet
    quiet.feature("a")
    (quiet.feature_root("a") / "spec.md").write_text("# not pushed\n")
    git(quiet.root, "update-ref", "-d", "refs/remotes/origin/fr")
    got = _show(quiet.feature_id("a"))
    assert got.exit_code == 0, got.output
    flat = " ".join(got.output.split())
    assert "the artifact branch was not read" in flat
    assert "refs/remotes/origin/fr" in flat
