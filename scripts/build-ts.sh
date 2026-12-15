#!/bin/bash
# The one TypeScript build, on the one pinned bun (spec 2026-12-15-omp-harness R5, §C).
#
# `.bun-version` at the repo root pins bun; CI's setup-bun steps read the same file
# (`bun-version-file`), and this script refuses any other installed bun before it
# builds a byte, so a bundle is the same on every host that builds it.
#
#   build-ts.sh opencode --out <dir>
#       <dir>/index.js         the OpenCode server entry (src/index.ts) with the core
#       <dir>/tui/index.tsx    the TUI entry, as written: its JSX is Solid's, which only
#                              the opencode binary's own runtime compiles
#       <dir>/tui/segment.js   the TUI entry's one module (src/tui/segment.ts) with the core
#     scripts/deliver-opencode-plugin.sh calls this; nothing it writes is committed.
#
#   build-ts.sh omp [--check] [--out <file>]
#       the omp extension's bundle (packages/fr-omp-extension). It refuses while that
#       package has no sources.
#
# Each bundle is `bun build --target=bun --format=esm`. The core is reached through
# tsconfig `paths`, so a checkout builds with no `bun install`.

set -eu

usage="usage: build-ts.sh opencode --out <dir> | build-ts.sh omp [--check] [--out <file>]"
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

target="${1:-}"
[ $# -gt 0 ] && shift
check=0
out=""
while [ $# -gt 0 ]; do
  case "$1" in
    --check) check=1 ;;
    --out)
      [ $# -ge 2 ] || { echo "$usage" >&2; exit 2; }
      out="$2"
      shift
      ;;
    *) echo "$usage" >&2; exit 2 ;;
  esac
  shift
done
case "$target" in
  opencode)
    [ -n "$out" ] || { echo "build-ts: opencode needs --out <dir>; $usage" >&2; exit 2; }
    [ "$check" = 0 ] || { echo "build-ts: opencode builds nothing committed, so there is nothing to --check; $usage" >&2; exit 2; }
    ;;
  omp) ;;
  *) echo "$usage" >&2; exit 2 ;;
esac

pinned="$(tr -d '[:space:]' <"$root/.bun-version")"
if ! command -v bun >/dev/null 2>&1; then
  echo "build-ts: bun is required; .bun-version pins $pinned (install that version: https://bun.sh)" >&2
  exit 1
fi
have="$(bun --version)"
if [ "$have" != "$pinned" ]; then
  echo "build-ts: bun $have is installed, but .bun-version pins $pinned; install bun $pinned and re-run (nothing was built)" >&2
  exit 1
fi

# bun names each inlined module by its path from the working directory, so every build
# runs from the repo root: the same sources give the same bytes wherever it is called.
bundle() { # <entry> <outdir>
  (cd "$root" && bun build --target=bun --format=esm "$1" --outdir "$2" >/dev/null)
}

case "$target" in
  opencode)
    pkg="$root/packages/fr-opencode-plugin"
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/fr-build-ts.XXXXXX")"
    trap 'rm -rf "$tmp"' EXIT
    bundle "$pkg/src/index.ts" "$tmp"
    bundle "$pkg/src/tui/segment.ts" "$tmp/tui"
    cp "$pkg/src/tui/index.tsx" "$tmp/tui/index.tsx"
    mkdir -p "$out"
    cp -R "$tmp/." "$out/"
    ;;
  omp)
    entry="$root/packages/fr-omp-extension/src/index.ts"
    [ -f "$entry" ] || { echo "build-ts: no omp extension sources at $entry; nothing was built" >&2; exit 1; }
    echo "build-ts: the omp bundle is not built by this script yet; nothing was built" >&2
    exit 1
    ;;
esac
