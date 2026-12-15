"""The committed omp bundle is current, and inert for Claude Code.

Spec 2026-12-15-omp-harness R5, §C.

omp loads `plugins/super-fr/hooks/pre/fr-omp.js` from the installed plugin as an extension
(plan journal omp-h2), and a consumer install copies the plugin and never runs bun, so the
bundle is committed. Its first line is `// fr-omp-extension sha256:<digest>`, the digest of the
inputs it was built from (the sorted source files of the core and the extension, their
`bun.lock`, `tsconfig.json` and `bunfig.toml` files and `.bun-version`). This tripwire
recomputes that digest WITHOUT bun, so a
source change that was not rebuilt fails here, on every Python shard; CI's bun job runs
`scripts/build-ts.sh omp --check`, which rebuilds and byte-compares the bundle. Claude Code
reads only `hooks/hooks.json`, which the bundle leaves unchanged.
"""

from __future__ import annotations

import hashlib
import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

pytestmark = pytest.mark.own_artifacts

REPO_ROOT = Path(__file__).resolve().parents[2]
BUNDLE = REPO_ROOT / "plugins" / "super-fr" / "hooks" / "pre" / "fr-omp.js"
HOOKS_JSON = "plugins/super-fr/hooks/hooks.json"

_spec = importlib.util.spec_from_file_location(
    "ts_bundle_digest", REPO_ROOT / "scripts" / "ts_bundle_digest.py"
)
assert _spec and _spec.loader
digest_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(digest_mod)


def _independent_digest() -> str:
    """The digest rule restated here, so a bug in ts_bundle_digest.py is not shared."""
    inputs: list[Path] = []
    for pkg in ("fr-harness-core", "fr-omp-extension"):
        base = REPO_ROOT / "packages" / pkg
        inputs.extend(p for p in (base / "src").rglob("*") if p.is_file())
        for name in ("bun.lock", "tsconfig.json", "bunfig.toml"):
            if (base / name).is_file():
                inputs.append(base / name)
    inputs.append(REPO_ROOT / ".bun-version")
    h = hashlib.sha256()
    for path in sorted(inputs, key=lambda p: p.relative_to(REPO_ROOT).as_posix()):
        rel = path.relative_to(REPO_ROOT).as_posix()
        h.update(
            rel.encode() + b"\0" + hashlib.sha256(path.read_bytes()).hexdigest().encode() + b"\n"
        )
    return h.hexdigest()


def test_the_bundle_exists_and_names_the_digest_of_the_current_sources() -> None:
    first = BUNDLE.read_text().split("\n", 1)[0]
    match = re.fullmatch(r"// fr-omp-extension sha256:([0-9a-f]{64})", first)
    assert match, f"first line of fr-omp.js is not a digest header: {first!r}"
    assert match.group(1) == _independent_digest(), (
        "plugins/super-fr/hooks/pre/fr-omp.js is stale: "
        "run `bash scripts/build-ts.sh omp` and commit it"
    )
    assert first == digest_mod.header_line(REPO_ROOT, "omp")


def test_the_bundle_is_tracked() -> None:
    result = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "ls-files", "--error-unmatch", str(BUNDLE)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_the_bundle_is_the_only_file_in_hooks_pre() -> None:
    """omp loads every .js/.ts there as an extension (omp-h2): nothing else may sit beside it."""
    assert sorted(p.name for p in BUNDLE.parent.iterdir()) == ["fr-omp.js"]


def test_hooks_json_is_byte_identical_to_the_default_branch() -> None:
    """Claude Code's hooks are unchanged by the omp bundle (R5)."""
    base = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "show", f"origin/main:{HOOKS_JSON}"],
        capture_output=True,
        check=False,
    )
    if base.returncode != 0:
        pytest.skip(
            f"origin/main:{HOOKS_JSON} is not readable here: {base.stderr.decode().strip()}"
        )
    assert (REPO_ROOT / HOOKS_JSON).read_bytes() == base.stdout
