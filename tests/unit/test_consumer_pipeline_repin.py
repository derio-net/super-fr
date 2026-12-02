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
