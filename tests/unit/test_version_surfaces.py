"""One version-surface list (spec 2026-09-26-version-bump-churn §3.B, §7 item 9).

`scripts/version_surfaces.py` is the single list of every place the workspace
version is written. `bump-version.py`, the change-fragment gate and the release
script all read it; the tripwire below fails when a manifest carries a version
the list does not know about.
"""

from __future__ import annotations

import dataclasses
import importlib.util
import json
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts" / "version_surfaces.py"
spec = importlib.util.spec_from_file_location("version_surfaces", SCRIPT)
assert spec and spec.loader
vs = importlib.util.module_from_spec(spec)
sys.modules["version_surfaces"] = vs
spec.loader.exec_module(vs)

MANIFEST_NAMES = {"pyproject.toml", "package.json", "plugin.json", "marketplace.json"}


def _root_version() -> str:
    return tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["version"]


def _lock_members() -> set[str]:
    # Hand-enumerated (review rp1-f2): the workspace's uv members today.
    return {
        "fr",
        "fr-claude-cloud",
        "fr-cncd",
        "fr-dispatch",
        "fr-herdr",
        "super-fr-workspace",
    }


def test_surfaces_cover_every_known_manifest_in_this_repo() -> None:
    files = {s.file for s in vs.version_surfaces(REPO)}
    # Hand-enumerated on purpose: re-deriving this with the module's own globs
    # would share any bug in them (review rp1-f2).
    expected = {
        "pyproject.toml",
        "packages/fr/pyproject.toml",
        "packages/fr-claude-cloud/pyproject.toml",
        "packages/fr-cncd/pyproject.toml",
        "packages/fr-dispatch/pyproject.toml",
        "packages/fr-herdr/pyproject.toml",
        "packages/fr-opencode-plugin/package.json",
        "packages/fr-harness-core/package.json",
        "packages/fr-omp-extension/package.json",
        "plugins/super-fr/.claude-plugin/plugin.json",
        "plugins/super-fr-dispatch/.claude-plugin/plugin.json",
        ".claude-plugin/marketplace.json",
        "uv.lock",
    }
    assert expected <= files


def test_both_marketplace_plugin_entries_are_surfaces() -> None:
    market = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
    entries = [s for s in vs.version_surfaces(REPO) if s.file == ".claude-plugin/marketplace.json"]
    assert len(entries) == len(market["plugins"]) >= 2
    assert len({s.locator for s in entries}) == len(entries)


def test_one_uv_lock_entry_per_workspace_member() -> None:
    lock_entries = [s for s in vs.version_surfaces(REPO) if s.file == "uv.lock"]
    members = _lock_members()
    assert members, "this repo's uv.lock has workspace members"
    assert len(lock_entries) == len(members)
    assert all(any(m in s.locator for s in lock_entries) for m in members)


def test_every_surface_value_equals_the_root_version() -> None:
    # One version, in each surface's own spelling: a release candidate is `X.Y.ZrcN` on
    # the Python surfaces and `X.Y.Z-rc.N` on the rest (spec 2026-10-14-exit-gates R25),
    # and the release runs this suite on a staged RC tree. A final reads the same on all.
    root = _root_version()
    surfaces = vs.version_surfaces(REPO)
    assert surfaces
    assert {vs.Version.parse(s.value) for s in surfaces} == {vs.Version.parse(root)}
    assert {(s.file, s.value) for s in surfaces} == {
        (s.file, vs.spelling(s.file, root)) for s in surfaces
    }


def test_surface_is_a_frozen_file_locator_value_record() -> None:
    s = vs.version_surfaces(REPO)[0]
    assert all((s.file, s.locator, s.value))
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.value = "0.0.0"  # type: ignore[misc]


def _write_tmp_repo(root: Path) -> None:
    (root / "pyproject.toml").write_text('[project]\nname = "demo"\nversion = "1.2.3"\n')
    (root / "packages" / "a").mkdir(parents=True)
    (root / "packages" / "a" / "pyproject.toml").write_text(
        '[project]\nname = "a"\nversion = "1.2.3"\n'
    )
    (root / "uv.lock").write_text(
        "version = 1\n\n"
        '[[package]]\nname = "a"\nversion = "1.2.3"\nsource = { editable = "packages/a" }\n\n'
        '[[package]]\nname = "demo"\nversion = "1.2.3"\nsource = { virtual = "." }\n\n'
        '[[package]]\nname = "pydantic"\nversion = "2.11.0"\n'
        'source = { registry = "https://pypi.org/simple" }\n'
    )
    (root / ".claude-plugin").mkdir()
    (root / ".claude-plugin" / "marketplace.json").write_text(
        '{"plugins": [{"name": "demo", "version": "1.2.3"}]}\n'
    )
    (root / "packages" / "fr-opencode-plugin").mkdir()
    (root / "packages" / "fr-opencode-plugin" / "package.json").write_text(
        '{"name": "demo-plugin", "version": "1.2.3"}\n'
    )
    (root / "packages" / "fr-harness-core").mkdir()
    (root / "packages" / "fr-harness-core" / "package.json").write_text(
        '{"name": "demo-core", "version": "1.2.3"}\n'
    )
    (root / "packages" / "fr-omp-extension").mkdir()
    (root / "packages" / "fr-omp-extension" / "package.json").write_text(
        '{"name": "demo-omp", "version": "1.2.3"}\n'
    )


@pytest.mark.parametrize(
    "missing",
    [
        ".claude-plugin/marketplace.json",
        "packages/fr-opencode-plugin/package.json",
        "packages/fr-harness-core/package.json",
        "packages/fr-omp-extension/package.json",
        "uv.lock",
    ],
)
def test_a_missing_single_instance_surface_fails_loudly(tmp_path: Path, missing: str) -> None:
    _write_tmp_repo(tmp_path)
    (tmp_path / missing).unlink()
    with pytest.raises(SystemExit, match="missing"):
        vs.version_surfaces(tmp_path)


def test_registry_packages_in_uv_lock_are_not_surfaces(tmp_path: Path) -> None:
    _write_tmp_repo(tmp_path)
    lock_entries = [s for s in vs.version_surfaces(tmp_path) if s.file == "uv.lock"]
    assert len(lock_entries) == 2
    assert all("pydantic" not in s.locator for s in lock_entries)
    assert {s.value for s in lock_entries} == {"1.2.3"}


def test_write_version_moves_every_surface_and_leaves_registry_packages(tmp_path: Path) -> None:
    _write_tmp_repo(tmp_path)
    vs.write_version(tmp_path, "1.3.0")
    assert {s.value for s in vs.version_surfaces(tmp_path)} == {"1.3.0"}
    lock = tomllib.loads((tmp_path / "uv.lock").read_text())
    pyd = next(p for p in lock["package"] if p["name"] == "pydantic")
    assert pyd["version"] == "2.11.0"


def _carries_version(path: Path) -> bool:
    text = path.read_text()
    if path.name == "pyproject.toml":
        return "version" in tomllib.loads(text).get("project", {})
    data = json.loads(text)
    if "version" in data:
        return True
    return any("version" in p for p in data.get("plugins", []) if isinstance(p, dict))


def test_tripwire_every_versioned_manifest_is_a_surface() -> None:
    """§7 item 9: a manifest carrying a version outside version_surfaces() fails."""
    tracked = subprocess.run(
        ["git", "ls-files"], cwd=REPO, capture_output=True, text=True, check=True
    ).stdout.splitlines()
    manifests = [
        f for f in tracked if Path(f).name in MANIFEST_NAMES and not f.startswith("tests/fixtures/")
    ]
    assert manifests
    covered = {s.file for s in vs.version_surfaces(REPO)}
    stray = [f for f in manifests if _carries_version(REPO / f) and f not in covered]
    assert not stray, (
        f"manifests carry a version outside scripts/version_surfaces.py: {stray} — "
        "add them to version_surfaces()"
    )


def test_bump_version_check_reports_uv_lock_members() -> None:
    out = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "bump-version.py"), "--check"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert out.returncode == 0, out.stdout + out.stderr
    assert "uv.lock" in out.stdout
    assert "ok — versions agree" in out.stdout


# --- [project]-anchored TOML rewrite (gh#669) ---------------------------------


def _member_repo(tmp_path: Path, member_toml: str) -> Path:
    _write_tmp_repo(tmp_path)
    (tmp_path / "packages" / "a" / "pyproject.toml").write_text(member_toml)
    return tmp_path


def _project_version(path: Path) -> str:
    return tomllib.loads(path.read_text())["project"]["version"]


# Puts a decoy version ahead of [project]: on the old first-match rewrite each
# scoping case below would edit this instead of [project].
_TOOL_FIRST = '[tool.y]\nversion = "0.0.2"\n\n'


def test_write_version_ignores_a_tool_table_ahead_of_project(tmp_path: Path) -> None:
    tool = '[tool.x]\nversion = "0.0.1"\n\n'
    member = tool + '[project]\nname = "a"\nversion = "1.2.3"\n'
    repo = _member_repo(tmp_path, member)
    vs.write_version(repo, "1.3.0")
    text = (repo / "packages" / "a" / "pyproject.toml").read_text()
    assert text.startswith(tool)
    assert _project_version(repo / "packages" / "a" / "pyproject.toml") == "1.3.0"


@pytest.mark.parametrize(
    "member",
    [
        _TOOL_FIRST
        + '[project]\nname = "a"\nversion = "1.2.3"\n\n[project.urls]\nversion = "0.0.1"\n',
        _TOOL_FIRST + '[project]\nname = "a"\nversion = "1.2.3"\n\n[tool.x]\nversion = "0.0.1"\n',
        _TOOL_FIRST
        + '[project]  # p\nname = "a"\nversion = "1.2.3"\n\n[tool.x]\nversion = "0.0.1"\n',
    ],
    ids=["project-urls", "tool-after", "header-comment"],
)
def test_write_version_scopes_to_the_project_table(tmp_path: Path, member: str) -> None:
    repo = _member_repo(tmp_path, member)
    path = repo / "packages" / "a" / "pyproject.toml"
    vs.write_version(repo, "1.3.0")
    data = tomllib.loads(path.read_text())
    assert data["project"]["version"] == "1.3.0"
    assert data["tool"]["y"]["version"] == "0.0.2"
    assert "0.0.1" in path.read_text()  # the other table's version is untouched


def test_write_version_survives_a_bracket_line_inside_a_project_array(tmp_path: Path) -> None:
    member = _TOOL_FIRST + (
        '[project]\nname = "a"\nkeywords = [\n  "x",\n  ["nested"],\n]\n'
        'version = "1.2.3"\n\n[tool.x]\nversion = "0.0.1"\n'
    )
    repo = _member_repo(tmp_path, member)
    path = repo / "packages" / "a" / "pyproject.toml"
    vs.write_version(repo, "1.3.0")
    data = tomllib.loads(path.read_text())
    assert data["project"]["version"] == "1.3.0"
    assert data["tool"]["x"]["version"] == "0.0.1"
    assert data["tool"]["y"]["version"] == "0.0.2"


def test_a_single_quoted_version_refuses_and_writes_nothing(tmp_path: Path) -> None:
    repo = _member_repo(tmp_path, "[project]\nname = \"a\"\nversion = '1.2.3'\n")
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="pyproject.toml"):
        vs.write_version(repo, "1.3.0")
    assert {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()} == before


def test_a_misread_table_boundary_refuses_rather_than_rewriting_wrongly(tmp_path: Path) -> None:
    # A column-0 `["nested"]` array element reads as a table header and truncates
    # [project]; the post-rewrite parse check turns that into a refusal.
    member = '[project]\nname = "a"\nkeywords = [\n"x",\n["nested"]\n]\nversion = "1.2.3"\n'
    repo = _member_repo(tmp_path, member)
    before = (repo / "packages" / "a" / "pyproject.toml").read_bytes()
    with pytest.raises(ValueError, match="pyproject.toml"):
        vs.write_version(repo, "1.3.0")
    assert (repo / "packages" / "a" / "pyproject.toml").read_bytes() == before


# --- [project] spelling variants (gh#681) ---------------------------------------


@pytest.mark.parametrize(
    "member",
    [
        '[ project ]\nname = "a"\nversion = "1.2.3"\n',
        '[project]\t# p\nname = "a"\nversion = "1.2.3"\n',
        _TOOL_FIRST.replace("[tool.y]", "") + 'project.name = "a"\nproject.version = "1.2.3"\n',
        'project.name = "a"\nproject . version = "1.2.3"\n\n[tool.x]\nversion = "0.0.1"\n',
    ],
    ids=["spaced-header", "tab-comment-header", "dotted-key", "spaced-dotted-key"],
)
def test_write_version_accepts_the_spellings_toml_allows(tmp_path: Path, member: str) -> None:
    """TOML admits these for `[project].version`; the old matcher refused each
    with `no [project] table`."""
    repo = _member_repo(tmp_path, member)
    path = repo / "packages" / "a" / "pyproject.toml"
    vs.write_version(repo, "1.3.0")
    assert _project_version(path) == "1.3.0"
