"""`fr.acceptance.pin.repin`: an older pin moves forward, never backward (spec
2026-12-02-consumer-ci-pin R5, R7).

`fr.acceptance.pin.default_ls_remote` is stubbed by `tests/conftest.py` to answer every
tag with one commit; these tests pass their own resolver where they need to see it called.
"""

from __future__ import annotations

from pathlib import Path

import fr
import pytest
from fr.acceptance.ci import SCAFFOLD_PATHS
from fr.acceptance.pin import FrPin, FrPinError, older_pins, repin

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "consumer-pipeline"
SHA = "0123456789abcdef0123456789abcdef01234567"
OLD_SHA = "a" * 40
MAIN_SPAN = (
    'uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"'
)


def _pinned(tag: str, sha: str = OLD_SHA) -> str:
    return FrPin(sha, tag).install_line()


def _seed(root: Path, ci_type: str, text: str) -> Path:
    path = root / SCAFFOLD_PATHS[ci_type]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())
    return path


def _github_v2(root: Path, tag: str) -> Path:
    from fr.artifacts.consumer_pipeline import migrated_text

    rel = SCAFFOLD_PATHS["github-actions"]
    path = _seed(root, "github-actions", (FIXTURES / "github-2026-main.yml").read_text())
    text = migrated_text(path, path.read_text(), rel)
    assert text is not None
    text = text.replace(FrPin(SHA, _tag_of_running()).install_line(), _pinned(tag))
    path.write_bytes(text.encode())
    from fr.artifacts.registry import artifact_kind

    assert artifact_kind("consumer-pipeline").read_version(path) == 2
    return path


def _tag_of_running() -> str:
    from fr.acceptance.pin import tag_for_version

    return tag_for_version(fr.__version__)


def _resolver(calls: list[str]):
    def ls_remote(tag: str) -> str:
        calls.append(tag)
        return f"{SHA}\trefs/tags/{tag}\n"

    return ls_remote


def test_an_older_pin_moves_to_the_running_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0rc12")
    path = _github_v2(tmp_path, "v9.0.0")
    before = path.read_text()
    calls: list[str] = []

    changed = repin(tmp_path, ls_remote=_resolver(calls))

    want = before.replace(_pinned("v9.0.0"), FrPin(SHA, "v9.1.0-rc.12").install_line())
    assert path.read_text() == want
    assert want != before
    assert changed == [SCAFFOLD_PATHS["github-actions"]]
    assert calls == ["v9.1.0-rc.12"]


@pytest.mark.parametrize("tag", ["v9.1.0", "v9.1.0-rc.12"])
def test_an_equal_or_newer_pin_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tag: str
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0rc12")
    path = _github_v2(tmp_path, tag)
    before = path.read_bytes()
    calls: list[str] = []

    assert repin(tmp_path, ls_remote=_resolver(calls)) == []
    assert path.read_bytes() == before
    assert calls == []
    assert not older_pins(tmp_path, "9.1.0rc12")


def test_mixed_pins_move_only_the_older_line(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    text = (FIXTURES / "gitlab-2026-shallow.yml").read_text()
    text = text.replace(
        "  image: python:3.12\n", '  image: python:3.12\n  variables:\n    GIT_DEPTH: "0"\n'
    )
    text = text.replace(
        f"    - {MAIN_SPAN}\n",
        f"    - {_pinned('v9.0.0')}\n    - {_pinned('v9.2.0')}\n",
    )
    path = _seed(tmp_path, "gitlab-ci", text)
    from fr.artifacts.registry import artifact_kind

    assert artifact_kind("consumer-pipeline").read_version(path) == 2

    changed = repin(tmp_path, ls_remote=_resolver([]))

    assert changed == [SCAFFOLD_PATHS["gitlab-ci"]]
    after = path.read_text()
    assert FrPin(SHA, "v9.1.0").install_line() in after
    assert _pinned("v9.2.0") in after
    assert _pinned("v9.0.0") not in after
    assert after == text.replace(_pinned("v9.0.0"), FrPin(SHA, "v9.1.0").install_line())


def test_an_unparseable_tag_stays(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    path = _github_v2(tmp_path, "vnext")
    before = path.read_bytes()
    calls: list[str] = []
    assert repin(tmp_path, ls_remote=_resolver(calls)) == []
    assert path.read_bytes() == before
    assert calls == []


def test_a_version_1_pipeline_is_the_migrations_not_repins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    path = _seed(tmp_path, "github-actions", (FIXTURES / "github-2026-main.yml").read_text())
    before = path.read_bytes()
    calls: list[str] = []
    assert repin(tmp_path, ls_remote=_resolver(calls)) == []
    assert path.read_bytes() == before
    assert calls == []


def test_a_failed_tag_read_writes_nothing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    path = _github_v2(tmp_path, "v9.0.0")
    before = path.read_bytes()

    def boom(tag: str) -> str:
        raise FrPinError("no network")

    with pytest.raises(FrPinError, match="v9.1.0"):
        repin(tmp_path, ls_remote=boom)
    assert path.read_bytes() == before


def test_a_repo_with_no_pipeline_is_unchanged(tmp_path: Path) -> None:
    assert repin(tmp_path, "9.1.0", ls_remote=_resolver([])) == []
    assert not older_pins(tmp_path, "9.1.0")


def test_crlf_endings_survive_the_repin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    path = _github_v2(tmp_path, "v9.0.0")
    crlf = path.read_text().replace("\n", "\r\n")
    path.write_bytes(crlf.encode())
    repin(tmp_path, ls_remote=_resolver([]))
    want = crlf.replace(_pinned("v9.0.0"), FrPin(SHA, "v9.1.0").install_line())
    assert path.read_bytes() == want.encode()


def test_every_fr_url_of_a_line_moves_with_its_tag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    other = "https://example.com/tool@" + "c" * 40

    def line(shas: tuple[str, str], tag: str) -> str:
        first, last = (FrPin(s, tag).url() for s in shas)
        first = first.replace("super-fr@", "super-fr.git@")
        return f'uvx --from "{first}" fr && uv tool install "{last}" && x {other}  # {tag}'

    path = _github_v2(tmp_path, "v9.0.0")
    before = path.read_text()
    text = before.replace(_pinned("v9.0.0"), line(("b" * 40, OLD_SHA), "v9.0.0"))
    path.write_text(text)

    assert repin(tmp_path, ls_remote=_resolver([])) == [SCAFFOLD_PATHS["github-actions"]]
    assert path.read_text() == before.replace(_pinned("v9.0.0"), line((SHA, SHA), "v9.1.0"))


# ── `fr acceptance repin` (R6, R7) ──────────────────────────────────────────


def _git(root: Path, *args: str) -> str:
    import subprocess

    return subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    ).stdout


def _repo(tmp_path: Path, tag: str | None) -> Path:
    """A repo on a feature branch whose committed GitHub pipeline pins `tag` (none when
    `tag` is None)."""
    root = tmp_path / "demo"
    root.mkdir()
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.com")
    _git(root, "config", "user.name", "t")
    _git(root, "remote", "add", "origin", "https://github.com/example-org/demo.git")
    (root / "README.md").write_text("demo\n")
    if tag is not None:
        _github_v2(root, tag)
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "init")
    _git(root, "checkout", "-q", "-b", "feat/x")
    return root


def _invoke(root: Path, monkeypatch: pytest.MonkeyPatch):
    from fr.cli import app
    from typer.testing import CliRunner

    monkeypatch.setenv("FR_REPO_ROOT", str(root))
    return CliRunner().invoke(app, ["acceptance", "repin"])


def test_repin_command_rewrites_and_commits_the_older_pin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    root = _repo(tmp_path, "v9.0.0")
    rel = SCAFFOLD_PATHS["github-actions"]

    result = _invoke(root, monkeypatch)

    assert result.exit_code == 0, result.output
    assert f"repinned {rel} to v9.1.0" in result.output
    assert FrPin(SHA, "v9.1.0").install_line() in (root / rel).read_text()
    assert _git(root, "log", "-1", "--format=%s").startswith(
        "chore(fr): repin consumer pipeline to v9.1.0"
    )
    assert _git(root, "show", "--name-only", "--format=", "HEAD").split() == [rel]
    assert _git(root, "status", "--porcelain") == ""


@pytest.mark.parametrize("tag", ["v9.1.0", None])
def test_repin_command_with_nothing_older_says_so_and_commits_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tag: str | None
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    root = _repo(tmp_path, tag)
    head = _git(root, "rev-parse", "HEAD")

    result = _invoke(root, monkeypatch)

    assert result.exit_code == 0, result.output
    if tag is None:
        assert "no consumer pipeline" in result.output
    else:
        assert "consumer pipeline already pins fr 9.1.0 or newer" in result.output
    assert _git(root, "rev-parse", "HEAD") == head


def test_repin_command_refuses_a_failed_tag_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fr.acceptance import pin

    monkeypatch.setattr(fr, "__version__", "9.1.0")
    root = _repo(tmp_path, "v9.0.0")
    rel = SCAFFOLD_PATHS["github-actions"]
    before = (root / rel).read_bytes()

    def boom(tag: str) -> str:
        raise FrPinError("no network")

    monkeypatch.setattr(pin, "default_ls_remote", boom)
    result = _invoke(root, monkeypatch)

    assert result.exit_code == 2, result.output
    assert "v9.1.0" in result.output
    assert (root / rel).read_bytes() == before


def test_repin_command_on_the_default_branch_writes_but_does_not_commit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fr, "__version__", "9.1.0")
    root = _repo(tmp_path, "v9.0.0")
    _git(root, "checkout", "-q", "main")
    head = _git(root, "rev-parse", "HEAD")
    rel = SCAFFOLD_PATHS["github-actions"]

    result = _invoke(root, monkeypatch)

    assert result.exit_code == 0, result.output
    assert FrPin(SHA, "v9.1.0").install_line() in (root / rel).read_text()
    assert "not committed" in result.output
    assert _git(root, "rev-parse", "HEAD") == head


def test_repin_command_names_the_migration_for_an_unpinned_pipeline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r2: a version-1 pipeline is not reported as already pinned."""
    root = _repo(tmp_path, None)
    _seed(
        root,
        "github-actions",
        "name: acceptance-report\non: push\njobs:\n  matrix:\n    steps:\n"
        "      - uses: actions/checkout@v7\n"
        '      - run: uv tool install "git+https://github.com/derio-net/super-fr@main'
        '#subdirectory=packages/fr"\n',
    )
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "old pipeline")
    result = _invoke(root, monkeypatch)
    assert result.exit_code == 1, result.output
    assert "already pins" not in result.output
    assert "fr migrate artifacts --yes" in result.output


def test_a_failed_write_restores_the_files_already_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """p2-r3: a write that fails part-way leaves every file as it was."""
    from fr.acceptance import pin as pin_mod
    from fr.artifacts import atomic

    monkeypatch.setattr(fr, "__version__", "9.1.0")
    first = _github_v2(tmp_path, "v9.0.0")
    second = _seed(tmp_path, "gitea-actions", first.read_text())
    before = {first: first.read_bytes(), second: second.read_bytes()}
    real = atomic.write_text_atomic
    calls: list[Path] = []

    def flaky(path: Path, text: str) -> None:
        calls.append(path)
        if len(calls) == 2:
            raise OSError("disk full")
        real(path, text)

    monkeypatch.setattr(atomic, "write_text_atomic", flaky)
    with pytest.raises(pin_mod.FrPinError, match="disk full"):
        pin_mod.repin(tmp_path, "9.1.0")
    assert {p: p.read_bytes() for p in before} == before


def test_a_failed_restore_names_the_files_left_moved(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """l-errors-r2: a restore that fails too is reported, never a raw OSError."""
    from fr.acceptance import pin as pin_mod
    from fr.artifacts import atomic

    monkeypatch.setattr(fr, "__version__", "9.1.0")
    first = _github_v2(tmp_path, "v9.0.0")
    _seed(tmp_path, "gitea-actions", first.read_text())
    real = atomic.write_text_atomic
    calls: list[Path] = []

    def flaky(path: Path, text: str) -> None:
        calls.append(path)
        if len(calls) == 2:
            raise OSError("disk full")
        real(path, text)

    def no_restore(self: Path, data: bytes) -> int:
        raise OSError("read-only")

    monkeypatch.setattr(atomic, "write_text_atomic", flaky)
    monkeypatch.setattr(Path, "write_bytes", no_restore)
    with pytest.raises(pin_mod.FrPinError) as err:
        pin_mod.repin(tmp_path, "9.1.0")
    msg = str(err.value)
    assert "disk full" in msg
    assert ".github/workflows/acceptance-report.yml" in msg
    assert "could not be put back" in msg
