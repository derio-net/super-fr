"""The committed omp bundle is current, and inert for Claude Code.

Spec 2026-12-15-omp-harness R5, §C.

omp loads `plugins/super-fr/hooks/pre/fr-omp.js` from the installed plugin as an extension
(plan journal omp-h2), and a consumer install copies the plugin and never runs bun, so the
bundle is committed. Its first line is `// fr-omp-extension sha256:<digest> body:<digest>`: the
digest of the inputs it was built from (the sorted source files of the core and the extension,
their `bun.lock`, `tsconfig.json` and `bunfig.toml` files and `.bun-version`), then the sha256 of
every byte after that line (review finding l-tests-r3). This tripwire recomputes both WITHOUT
bun, so a source change that was not rebuilt, or a body edited by hand under an intact header,
fails here, on every Python shard; CI's bun job runs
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
HOOKS_JSON = REPO_ROOT / "plugins" / "super-fr" / "hooks" / "hooks.json"

HOOKS_JSON_SHA256 = "ee52d0576ad7bdfba371aa6dc9a1bd0c1d1db94b98d51fbb9f41d9cddf52a40d"
"""Claude Code's hooks.json as the omp work found it (l-tests-r4): pinned here, not read from a
git ref, so the check runs on every checkout (no skip when `origin/main` is unreadable). The pin
moves only with a DELIBERATE hooks.json change, in the PR that makes it: the omp bundle must
never be the reason Claude Code's hook registrations change (R5)."""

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


def test_the_bundle_exists_and_names_the_digest_of_the_current_sources_and_its_body() -> None:
    first, _, body = BUNDLE.read_bytes().partition(b"\n")
    match = re.fullmatch(
        r"// fr-omp-extension sha256:([0-9a-f]{64}) body:([0-9a-f]{64})", first.decode()
    )
    assert match, f"first line of fr-omp.js is not a digest header: {first!r}"
    assert match.group(1) == _independent_digest(), (
        "plugins/super-fr/hooks/pre/fr-omp.js is stale: "
        "run `bash scripts/build-ts.sh omp` and commit it"
    )
    assert match.group(2) == hashlib.sha256(body).hexdigest(), (
        "plugins/super-fr/hooks/pre/fr-omp.js was edited after its build: "
        "run `bash scripts/build-ts.sh omp` and commit it"
    )
    assert first.decode() == digest_mod.header_line(REPO_ROOT, "omp", body)
    assert digest_mod.check_bundle(REPO_ROOT, "omp", BUNDLE) is None


def test_a_body_edit_under_an_intact_header_fails(tmp_path: Path) -> None:
    edited = tmp_path / "fr-omp.js"
    first, _, body = BUNDLE.read_bytes().partition(b"\n")
    edited.write_bytes(first + b"\n" + body.replace(b"fail closed", b"fail open", 1))

    assert edited.read_bytes() != BUNDLE.read_bytes()

    why = digest_mod.check_bundle(REPO_ROOT, "omp", edited)

    assert why is not None and "edited after the build" in why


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


def test_hooks_json_is_the_pinned_bytes() -> None:
    """Claude Code's hooks are unchanged by the omp bundle (R5), checked on every checkout."""
    assert hashlib.sha256(HOOKS_JSON.read_bytes()).hexdigest() == HOOKS_JSON_SHA256, (
        "plugins/super-fr/hooks/hooks.json changed: if that is deliberate, move "
        "HOOKS_JSON_SHA256 in this test in the same PR"
    )
