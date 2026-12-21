"""`fr lenses reset` (spec 2026-12-docs-placement-accuracy R11): drop a repo's own definition
of a shipped lens so the shipped text applies, keeping the rest of `.fr/lenses.yaml`."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
import yaml
from fr.cli import app
from fr.commands import lenses_cmd
from fr.config import migrate
from fr.config.space import ConfigSpace
from fr.lenses.model import LensError, parse_config
from fr.lenses.reset import reset_config
from fr.settings import SettingsError
from typer.testing import CliRunner

runner = CliRunner()

SHIPPED = {"security", "tests", "simplicity", "errors", "docs-accuracy"}

CONFIG = """\
# the house rules
require:
  - paths: ["docs/*.md"]
    lenses: [docs-accuracy]
lenses:
  docs-accuracy:
    title: Docs accuracy (house)
    brief: |
      House text.
  a11y:
    title: Accessibility
    brief: |
      Look for missing labels.
      And for contrast.
disable: [errors]
"""


# ── the pure edit ───────────────────────────────────────────────────────────


def test_drops_the_one_definition_and_keeps_every_other_key_in_order() -> None:
    out = reset_config(CONFIG, "docs-accuracy", SHIPPED)

    assert list(yaml.safe_load(out)) == ["require", "lenses", "disable"]
    got = parse_config(out)
    before = parse_config(CONFIG)
    assert list(got.lenses) == ["a11y"]
    assert got.lenses["a11y"] == before.lenses["a11y"]
    assert got.require == before.require
    assert got.disable == before.disable


def test_an_emptied_lenses_key_goes_and_the_rest_stays() -> None:
    text = (
        "lenses:\n  security:\n    title: S\n    brief: mine\n"
        "require:\n  - paths: [a]\n    lenses: [security]\n"
    )

    out = reset_config(text, "security", SHIPPED)

    assert list(yaml.safe_load(out)) == ["require"]
    assert parse_config(out).require == parse_config(text).require


def test_nothing_left_is_an_empty_mapping() -> None:
    out = reset_config("lenses:\n  tests:\n    title: T\n    brief: b\n", "tests", SHIPPED)

    assert yaml.safe_load(out) == {}
    assert parse_config(out) == parse_config("")


def test_an_id_fr_does_not_ship_is_refused() -> None:
    with pytest.raises(LensError, match="does not ship.*a11y"):
        reset_config(CONFIG, "a11y", SHIPPED)


@pytest.mark.parametrize("text", [CONFIG, None, ""])
def test_a_shipped_id_the_repo_does_not_define_is_refused(text: str | None) -> None:
    with pytest.raises(LensError, match="does not define.*security"):
        reset_config(text, "security", SHIPPED)


def test_a_broken_config_is_refused_not_rewritten() -> None:
    with pytest.raises(LensError):
        reset_config("bogus: 1\nlenses:\n  tests:\n    title: T\n    brief: b\n", "tests", SHIPPED)


# ── the command under `repo` ────────────────────────────────────────────────


def _git(root: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
        cwd=root,
        capture_output=True,
        text=True,
        check=True,
    ).stdout


@pytest.fixture
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "work"
    root.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    (root / ".fr").mkdir()
    (root / ".fr" / "lenses.yaml").write_text(CONFIG)
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    monkeypatch.setenv("FR_SKIP_MIGRATION", "1")
    return root


def test_without_yes_it_previews_and_writes_nothing(repo: Path) -> None:
    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy"])

    assert r.exit_code == 0, r.output
    assert "comments" in r.output and "not kept" in r.output
    assert "a11y" in r.output and "House text" not in r.output
    assert "--yes" in r.output
    assert (repo / ".fr" / "lenses.yaml").read_text() == CONFIG


def test_with_yes_it_rewrites_the_checkout_file(repo: Path) -> None:
    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 0, r.output
    got = parse_config((repo / ".fr" / "lenses.yaml").read_text())
    assert list(got.lenses) == ["a11y"]
    assert got.require == parse_config(CONFIG).require
    assert "commit" in r.output
    shown = runner.invoke(app, ["lenses", "list"]).output
    assert any("docs-accuracy" in ln and "[shipped]" in ln for ln in shown.splitlines())


@pytest.mark.parametrize(
    ("lens_id", "says"), [("a11y", "does not ship"), ("security", "does not define")]
)
def test_a_refusal_exits_2_and_writes_nothing(repo: Path, lens_id: str, says: str) -> None:
    r = runner.invoke(app, ["lenses", "reset", lens_id, "--yes"])

    assert r.exit_code == 2
    assert says in r.output
    assert (repo / ".fr" / "lenses.yaml").read_text() == CONFIG


def test_an_undecodable_file_is_refused_with_exit_2_not_a_traceback(repo: Path) -> None:
    (repo / ".fr" / "lenses.yaml").write_bytes(b"\xff\xfe\x00bad")

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 2, r.output
    assert not isinstance(r.exception, UnicodeDecodeError)
    assert "cannot read" in r.output
    assert (repo / ".fr" / "lenses.yaml").read_bytes() == b"\xff\xfe\x00bad"


def test_a_file_it_cannot_write_is_refused_with_exit_2(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = repo / ".fr" / "lenses.yaml"
    real = Path.write_text

    def write_text(self: Path, *args: object, **kwargs: object) -> int:
        if self == target:
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(Path, "write_text", write_text)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 2, r.output
    assert "cannot write" in r.output and "Permission denied" in r.output
    assert target.read_text() == CONFIG


# ── the command under quiet, through the configuration writer ───────────────


class _Writer:
    """The configuration branch's remote: what was fetched, its tip, what was proposed."""

    def __init__(self, tip: str | None, *, exists: bool = True) -> None:
        self._tip = tip
        self._exists = exists
        self.fetched = False
        self.asked: list[str] = []
        self.proposed: list[tuple[str, str, str]] = []

    def fetch(self) -> None:
        self.fetched = True

    def exists(self) -> bool:
        assert self.fetched, "the branch is read only after a fetch"
        return self._exists

    def tip(self, tree_path: str) -> str | None:
        assert self.fetched, "the tip is read only after a fetch"
        self.asked.append(tree_path)
        return self._tip

    def propose(self, tree_path: str, text: str, message: str, *, executable: bool = False) -> str:
        self.proposed.append((tree_path, text, message))
        return "https://example.com/pr/7"


@pytest.fixture
def quiet(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The product checkout `repo` under quiet, its `fr-config` worktree holding a STALE
    `.fr/lenses.yaml` (no docs-accuracy at all) that reset must never read."""
    worktree = tmp_path / "fr-config"
    (worktree / ".fr").mkdir(parents=True)
    (worktree / ".fr" / "lenses.yaml").write_text("disable: [tests]\n")
    space = ConfigSpace(
        placement="quiet",
        dir=worktree / ".fr",
        checkout=worktree,
        product=repo,
        ref="origin/fr-config",
    )
    monkeypatch.setattr(lenses_cmd, "config_space", lambda _root: space)
    return worktree


def _writer(monkeypatch: pytest.MonkeyPatch, writer: _Writer) -> None:
    monkeypatch.setattr(migrate, "writer_for", lambda _p: writer)


def test_quiet_builds_from_the_fetched_tip_and_proposes_it(
    repo: Path, quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = _Writer(CONFIG)
    _writer(monkeypatch, writer)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 0, r.output
    assert writer.asked == [".fr/lenses.yaml"]
    [(path, text, message)] = writer.proposed
    assert path == ".fr/lenses.yaml"
    assert text == reset_config(CONFIG, "docs-accuracy", SHIPPED)
    assert "docs-accuracy" in message
    # its subject went through the template seam, which adds fr's trailer (R14)
    assert message.rstrip("\n").splitlines()[-1] == "Fr-Commit: bookkeeping"
    assert "https://example.com/pr/7" in r.output
    assert (quiet / ".fr" / "lenses.yaml").read_text() == "disable: [tests]\n"
    assert (repo / ".fr" / "lenses.yaml").read_text() == CONFIG


def test_quiet_without_yes_previews_from_the_tip_and_proposes_nothing(
    repo: Path, quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = _Writer(CONFIG)
    _writer(monkeypatch, writer)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy"])

    assert r.exit_code == 0, r.output
    assert writer.proposed == []
    assert "a11y" in r.output and "not kept" in r.output
    assert "origin/fr-config" in r.output


def test_quiet_with_no_configuration_branch_refuses_naming_how_to_create_one(
    repo: Path, quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = _Writer(None, exists=False)
    _writer(monkeypatch, writer)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 2
    assert "no configuration branch" in r.output
    assert "fr migrate artifacts --yes" in r.output
    assert writer.proposed == []


def test_stealth_reads_and_proposes_the_file_below_the_target_dir(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clone = tmp_path / "stealth--x-config"
    (clone / "target" / ".fr").mkdir(parents=True)
    (clone / "target" / ".fr" / "lenses.yaml").write_text("disable: [tests]\n")
    space = ConfigSpace(
        placement="stealth",
        dir=clone / "target" / ".fr",
        checkout=clone,
        product=repo,
        ref="origin/main-config",
        prefix="target/.fr",
        tracking="o/t@main",
    )
    monkeypatch.setattr(lenses_cmd, "config_space", lambda _root: space)
    writer = _Writer(CONFIG)
    _writer(monkeypatch, writer)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 0, r.output
    assert writer.asked == ["target/.fr/lenses.yaml"]
    [(path, text, _message)] = writer.proposed
    assert path == "target/.fr/lenses.yaml"
    assert text == reset_config(CONFIG, "docs-accuracy", SHIPPED)
    assert "origin/main-config" in r.output


@pytest.mark.parametrize("failing", ["fetch", "tip", "propose"])
def test_a_writer_that_fails_is_refused_with_exit_2_and_proposes_nothing(
    repo: Path, quiet: Path, monkeypatch: pytest.MonkeyPatch, failing: str
) -> None:
    writer = _Writer(CONFIG)
    proposed = writer.proposed

    def boom(*_args: object, **_kwargs: object) -> None:
        raise SettingsError(f"{failing} failed: the remote is unreachable")

    monkeypatch.setattr(writer, failing, boom)
    _writer(monkeypatch, writer)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 2, r.output
    assert f"{failing} failed: the remote is unreachable" in r.output
    assert proposed == []


def test_quiet_refuses_an_id_the_tip_does_not_define(
    repo: Path, quiet: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    writer = _Writer(None)  # the branch holds no lenses.yaml at all
    _writer(monkeypatch, writer)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 2
    assert "does not define" in r.output
    assert writer.proposed == []


def test_a_symlinked_config_is_refused_and_nothing_is_written(repo: Path, tmp_path: Path) -> None:
    """Lens review l-tests-r5: the write never follows a link out of the checkout."""
    outside = tmp_path / "outside.yaml"
    outside.write_text(CONFIG)
    link = repo / ".fr" / "lenses.yaml"
    link.unlink()
    link.symlink_to(outside)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 2, r.output
    assert "symlink" in r.output and "replace the link first" in r.output
    assert outside.read_text() == CONFIG and link.is_symlink()


def test_an_unreadable_placement_is_refused_and_nothing_is_written(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lens review l-tests-r5: the placement cannot be read, so fr cannot tell where the file is."""

    def unreadable(_root: Path) -> ConfigSpace:
        raise SettingsError("origin/fr-config:.fr/settings.yaml: placement: [loud] is unknown")

    monkeypatch.setattr(lenses_cmd, "config_space", unreadable)

    r = runner.invoke(app, ["lenses", "reset", "docs-accuracy", "--yes"])

    assert r.exit_code == 2, r.output
    assert "cannot tell where .fr/lenses.yaml lives" in r.output and "loud" in r.output
    assert (repo / ".fr" / "lenses.yaml").read_text() == CONFIG
