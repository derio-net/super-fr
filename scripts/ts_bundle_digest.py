#!/usr/bin/env python3
"""The digest a committed TypeScript bundle names on its first line (spec 2026-12-15-omp-harness §C).

One function, two targets. A target's inputs are the source files (every file under `src/`)
of the core and of the target's own package, each package's `bun.lock`, `tsconfig.json` and
`bunfig.toml` when it has them (the last two decide path mapping and inlining), and
`.bun-version`. The digest is sha256 over those files in sorted repo-relative order, each
contributing `<path>\\0<sha256 of its bytes>\\n`, so a renamed file moves it as surely as an
edited one.

`scripts/build-ts.sh` writes `header_line` as each bundle's first line; the Python tripwires
recompute it without bun, so a source change that was not rebuilt fails on every test shard.

Usage: ts_bundle_digest.py <target>   # prints the header line for <repo>/<target>
Stdlib only: build-ts.sh runs it with whatever python3 is on PATH.
"""

from __future__ import annotations

import hashlib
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


def header_line(root: Path, target: str) -> str:
    label, _ = TARGETS[target]
    return f"// {label} sha256:{bundle_digest(root, target)}"


def main(argv: list[str]) -> int:
    if len(argv) != 1 or argv[0] not in TARGETS:
        print(f"usage: ts_bundle_digest.py {'|'.join(TARGETS)}", file=sys.stderr)
        return 2
    print(header_line(Path(__file__).resolve().parents[1], argv[0]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
