#!/usr/bin/env python3
"""The digest a committed TypeScript bundle names on its first line.

Spec 2026-12-15-omp-harness §C.

One function, two targets. A target's inputs are the source files (every file under `src/`)
of the core and of the target's own package, each package's `bun.lock`, `tsconfig.json` and
`bunfig.toml` when it has them (the last two decide path mapping and inlining), and
`.bun-version`. The digest is sha256 over those files in sorted repo-relative order, each
contributing `<path>\\0<sha256 of its bytes>\\n`, so a renamed file moves it as surely as an
edited one.

The header also names the bundle's BODY (review finding l-tests-r3): `body:<sha256>` over every
byte after the header line, so an edit to the committed bundle that keeps its header fails too.

`scripts/build-ts.sh` writes `header_line` as each bundle's first line; the Python tripwires
recompute it without bun (`check_bundle`), so a source change that was not rebuilt, or a body
edited by hand, fails on every test shard.

Usage: ts_bundle_digest.py <target> <body file>   # prints the header line for <repo>/<target>
                                                 # over the bundled <body file>
Stdlib only: build-ts.sh runs it with whatever python3 is on PATH.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

CORE = "fr-harness-core"

# target -> (the label the header names, the target's own package)
TARGETS: dict[str, tuple[str, str]] = {
    "opencode": ("fr-opencode-plugin", "fr-opencode-plugin"),
    "omp": ("fr-omp-extension", "fr-omp-extension"),
}


def digest_inputs(root: Path, target: str) -> list[Path]:
    """The files a target's bundle is built from, sorted by repo-relative path."""
    _, package = TARGETS[target]
    inputs: list[Path] = []
    for pkg in (CORE, package):
        base = root / "packages" / pkg
        src = base / "src"
        if src.is_dir():
            inputs.extend(p for p in src.rglob("*") if p.is_file())
        for name in ("bun.lock", "tsconfig.json", "bunfig.toml"):
            config = base / name
            if config.is_file():
                inputs.append(config)
    inputs.append(root / ".bun-version")
    return sorted(inputs, key=lambda p: p.relative_to(root).as_posix())


def bundle_digest(root: Path, target: str) -> str:
    h = hashlib.sha256()
    for path in digest_inputs(root, target):
        rel = path.relative_to(root).as_posix()
        h.update(
            rel.encode() + b"\0" + hashlib.sha256(path.read_bytes()).hexdigest().encode() + b"\n"
        )
    return h.hexdigest()


def body_digest(body: bytes) -> str:
    """sha256 of a bundle's body: every byte after its header line."""
    return hashlib.sha256(body).hexdigest()


def header_line(root: Path, target: str, body: bytes) -> str:
    label, _ = TARGETS[target]
    return f"// {label} sha256:{bundle_digest(root, target)} body:{body_digest(body)}"


def check_bundle(root: Path, target: str, bundle: Path) -> str | None:
    """Why the committed `bundle` is not what its sources and its own body say, or None."""
    data = bundle.read_bytes()
    first, sep, body = data.partition(b"\n")
    label, _ = TARGETS[target]
    match = re.fullmatch(
        rf"// {re.escape(label)} sha256:([0-9a-f]{{64}}) body:([0-9a-f]{{64}})", first.decode()
    )
    if not sep or not match:
        return f"its first line is not a digest header: {first[:120]!r}"
    if match.group(1) != bundle_digest(root, target):
        return "its sources changed since it was built"
    if match.group(2) != body_digest(body):
        return "its body is not the one its header names (edited after the build)"
    return None


def main(argv: list[str]) -> int:
    if len(argv) != 2 or argv[0] not in TARGETS:
        print(f"usage: ts_bundle_digest.py {'|'.join(TARGETS)} <body file>", file=sys.stderr)
        return 2
    body = Path(argv[1]).read_bytes()
    print(header_line(Path(__file__).resolve().parents[1], argv[0], body))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
