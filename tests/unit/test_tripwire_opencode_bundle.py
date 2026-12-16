"""The committed OpenCode bundles are current (spec 2026-12-15-omp-harness §C, finding p2-r1).

A consumer install copies `packages/fr-opencode-plugin/dist/` and never runs bun, so the
bundles are committed. Each starts with `// fr-opencode-plugin sha256:<digest> body:<digest>`:
the digest of the inputs it was built from (the sorted source files of the core and the plugin,
their `bun.lock`, `tsconfig.json` and `bunfig.toml` files and `.bun-version`), then the sha256 of
the file's own bytes after that line (review finding l-tests-r3). This tripwire recomputes both
WITHOUT bun, so a source change that was not rebuilt, or a body edited under an intact header,
fails here, on every Python shard. CI's bun job runs
`scripts/build-ts.sh opencode --check`, which rebuilds and byte-compares the whole bundle.
"""

from __future__ import annotations

import hashlib
import importlib.util
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]
PLUGIN = REPO_ROOT / "packages" / "fr-opencode-plugin"
DIST = PLUGIN / "dist"

_spec = importlib.util.spec_from_file_location(
    "ts_bundle_digest", REPO_ROOT / "scripts" / "ts_bundle_digest.py"
)
assert _spec and _spec.loader
digest_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(digest_mod)


@pytest.mark.parametrize("bundle", ["index.js", "tui/segment.js"])
def test_each_committed_bundle_names_the_digest_of_the_current_sources(bundle: str) -> None:
    first, _, body = (DIST / bundle).read_bytes().partition(b"\n")
    assert first.decode() == digest_mod.header_line(REPO_ROOT, "opencode", body), (
        f"dist/{bundle} is stale: run `bash scripts/build-ts.sh opencode` and commit dist/"
    )
    assert digest_mod.check_bundle(REPO_ROOT, "opencode", DIST / bundle) is None
    assert first.decode().endswith(f" body:{hashlib.sha256(body).hexdigest()}")


@pytest.mark.parametrize("bundle", ["index.js", "tui/segment.js"])
def test_a_body_edit_under_an_intact_header_fails(bundle: str, tmp_path: Path) -> None:
    edited = tmp_path / "edited.js"
    first, _, body = (DIST / bundle).read_bytes().partition(b"\n")
    edited.write_bytes(first + b"\n" + body + b"// appended by hand\n")

    why = digest_mod.check_bundle(REPO_ROOT, "opencode", edited)

    assert why is not None and "edited after the build" in why


def test_the_tui_entry_is_the_source_copied_unbundled() -> None:
    assert (DIST / "tui" / "index.tsx").read_bytes() == (
        PLUGIN / "src" / "tui" / "index.tsx"
    ).read_bytes()


def test_dist_holds_exactly_the_three_delivered_files() -> None:
    files = sorted(str(p.relative_to(DIST)) for p in DIST.rglob("*") if p.is_file())
    assert files == ["index.js", "tui/index.tsx", "tui/segment.js"]


def test_dist_is_tracked_not_ignored() -> None:
    result = subprocess.run(
        [
            "git",
            "-C",
            str(REPO_ROOT),
            "ls-files",
            "--error-unmatch",
            "packages/fr-opencode-plugin/dist/index.js",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_the_digest_moves_with_any_input(tmp_path: Path) -> None:
    """One function, two targets: each input of a target moves its digest, and only its own."""
    for pkg in ("fr-harness-core", "fr-opencode-plugin", "fr-omp-extension"):
        (tmp_path / "packages" / pkg / "src").mkdir(parents=True)
        (tmp_path / "packages" / pkg / "src" / "a.ts").write_text("export const a = 1;\n")
        (tmp_path / "packages" / pkg / "bun.lock").write_text("{}\n")
        (tmp_path / "packages" / pkg / "tsconfig.json").write_text("{}\n")
        (tmp_path / "packages" / pkg / "bunfig.toml").write_text("[test]\n")
    (tmp_path / ".bun-version").write_text("1.0.0\n")

    def both() -> tuple[str, str]:
        return digest_mod.bundle_digest(tmp_path, "opencode"), digest_mod.bundle_digest(
            tmp_path, "omp"
        )

    seen = {both()}
    (tmp_path / "packages" / "fr-opencode-plugin" / "src" / "a.ts").write_text(
        "export const a = 2;\n"
    )
    after = both()
    assert after[0] != next(iter(seen))[0] and after[1] == next(iter(seen))[1]
    for path in (
        "packages/fr-harness-core/src/a.ts",
        "packages/fr-harness-core/bun.lock",
        "packages/fr-harness-core/tsconfig.json",
        "packages/fr-harness-core/bunfig.toml",
        ".bun-version",
    ):
        before = both()
        (tmp_path / path).write_text((tmp_path / path).read_text() + "// moved\n")
        moved = both()
        assert moved[0] != before[0] and moved[1] != before[1], path
    before = both()
    (tmp_path / "packages" / "fr-omp-extension" / "src" / "b.ts").write_text(
        "export const b = 1;\n"
    )
    moved = both()
    assert moved[0] == before[0] and moved[1] != before[1]
    # A target package's own tsconfig.json and bunfig.toml decide path mapping and inlining.
    for pkg, own in (("fr-opencode-plugin", 0), ("fr-omp-extension", 1)):
        for name in ("tsconfig.json", "bunfig.toml"):
            before = both()
            path = tmp_path / "packages" / pkg / name
            path.write_text(path.read_text() + "# moved\n")
            moved = both()
            assert moved[own] != before[own] and moved[1 - own] == before[1 - own], (pkg, name)
    # An absent bunfig.toml is no input, never an error.
    (tmp_path / "packages" / "fr-omp-extension" / "bunfig.toml").unlink()
    assert both()[1] != moved[1]


def test_an_unknown_target_is_refused(tmp_path: Path) -> None:
    with pytest.raises(KeyError):
        digest_mod.bundle_digest(tmp_path, "frobnicate")
