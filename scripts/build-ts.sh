#!/bin/bash
# The one TypeScript build, on the one pinned bun (spec 2026-12-15-omp-harness R5, §C).
#
# `.bun-version` at the repo root pins bun; CI's setup-bun steps read the same file
# (`bun-version-file`), and this script refuses any other installed bun before it
# builds a byte, so a bundle is the same on every host that builds it.
#
#   build-ts.sh opencode [--check] [--out <dir>]
#       writes packages/fr-opencode-plugin/dist/ (or <dir>), which is COMMITTED:
#       index.js         the OpenCode server entry (src/index.ts) with the core
#       tui/index.tsx    the TUI entry, as written: its JSX is Solid's, which only
#                        the opencode binary's own runtime compiles
#       tui/segment.js   the TUI entry's one module (src/tui/segment.ts) with the core
#     Each .js starts with `// fr-opencode-plugin sha256:<digest> body:<digest>`
#     (scripts/ts_bundle_digest.py: the sources' digest, then the digest of the file's own bytes
#     after that line), which tests/unit/test_tripwire_opencode_bundle.py recomputes without bun. A consumer
#     install copies dist/ (scripts/deliver-opencode-plugin.sh) and never runs bun.
#     --check rebuilds into a temp dir and fails on any byte difference from dist/ (CI's bun job).
#
#   build-ts.sh omp [--check] [--out <file>]
#       writes plugins/super-fr/hooks/pre/fr-omp.js (or <file>), which is COMMITTED: the omp
#       extension (packages/fr-omp-extension/src/index.ts) with the core, one module. omp loads
#       it from the installed plugin's hooks/pre/ as an extension; Claude Code reads only
#       hooks.json, so the file is inert there. Its first line is
#       `// fr-omp-extension sha256:<digest> body:<digest>`, which
#       tests/unit/test_tripwire_omp_bundle.py recomputes without bun. --check rebuilds into a temp file and fails on any byte
#       difference (CI's bun job).
#
# Each bundle is `bun build --target=bun --format=esm`. The core is reached through
# tsconfig `paths`, so a checkout builds with no `bun install`.

set -eu

usage="usage: build-ts.sh opencode [--check] [--out <dir>] | build-ts.sh omp [--check] [--out <file>]"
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
  opencode) [ -n "$out" ] || out="$root/packages/fr-opencode-plugin/dist" ;;
  omp) [ -n "$out" ] || out="$root/plugins/super-fr/hooks/pre/fr-omp.js" ;;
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
    bundle "$pkg/src/index.ts" "$tmp/raw"
    bundle "$pkg/src/tui/segment.ts" "$tmp/raw/tui"
    mkdir -p "$tmp/dist/tui"
    for js in index.js tui/segment.js; do
      header="$(python3 "$root/scripts/ts_bundle_digest.py" opencode "$tmp/raw/$js")"
      { printf '%s\n' "$header"; cat "$tmp/raw/$js"; } >"$tmp/dist/$js"
    done
    cp "$pkg/src/tui/index.tsx" "$tmp/dist/tui/index.tsx"
    if [ "$check" = 1 ]; then
      if ! diff -r "$tmp/dist" "$out" >/dev/null 2>&1; then
        echo "build-ts: $out differs from a fresh build; run scripts/build-ts.sh opencode and commit it" >&2
        exit 1
      fi
      echo "build-ts: $out matches a fresh build"
    else
      rm -rf "$out"
      mkdir -p "$out"
      cp -R "$tmp/dist/." "$out/"
    fi
    ;;
  omp)
    entry="$root/packages/fr-omp-extension/src/index.ts"
    [ -f "$entry" ] || { echo "build-ts: no omp extension sources at $entry; nothing was built" >&2; exit 1; }
    tmp="$(mktemp -d "${TMPDIR:-/tmp}/fr-build-ts.XXXXXX")"
    trap 'rm -rf "$tmp"' EXIT
    bundle "$entry" "$tmp/raw"
    header="$(python3 "$root/scripts/ts_bundle_digest.py" omp "$tmp/raw/index.js")"
    { printf '%s\n' "$header"; cat "$tmp/raw/index.js"; } >"$tmp/fr-omp.js"
    if [ "$check" = 1 ]; then
      if ! cmp -s "$tmp/fr-omp.js" "$out"; then
        echo "build-ts: $out differs from a fresh build; run scripts/build-ts.sh omp and commit it" >&2
        exit 1
      fi
      echo "build-ts: $out matches a fresh build"
    else
      mkdir -p "$(dirname "$out")"
      cp "$tmp/fr-omp.js" "$out"
    fi
    ;;
esac
