#!/usr/bin/env bash
# Row shared-ts-core (spec 2026-12-15-omp-harness R4, §C): the OpenCode plugin is
# delivered as the committed BUILD over the shared core, not a copy of its sources.
#
# What this scenario proves:
#   * scripts/deliver-opencode-plugin.sh writes the server bundle, the TUI entry and
#     its bundled module, each byte-equal to the committed packages/fr-opencode-plugin/dist/
#     (that dist/ is a fresh `scripts/build-ts.sh opencode` is CI's bun job, `--check`)
#   * the delivered bundle carries the core (no import of @derio-net/fr-harness-core
#     is left for a consumer to resolve)
#   * VERSION is the plugin package's version, and each named rule is the repo's copy
#
# That OpenCode 2.x loads what is delivered is tests/integration/test_opencode_plugin_live.py,
# run beside the real binary; this script needs no bun.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

repo="$(cd "$here/../.." && pwd)"
deliver="$repo/scripts/deliver-opencode-plugin.sh"
dist="$repo/packages/fr-opencode-plugin/dist"
[ -f "$deliver" ] || fail "no delivery script at $deliver"
[ -d "$dist" ] || fail "no committed bundles at $dist"

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home"
mkdir -p "$HOME"
plugins="$world/config/opencode/plugins"
mkdir -p "$(dirname "$plugins")"
rules="fr-plan-override.md docs-currency.md"

out="$(FR_OPENCODE_RULES="$rules" bash "$deliver" install "$plugins" 2>&1)" || fail "delivery failed: $out"
plugin="$plugins/fr-opencode-plugin"

for f in index.js tui/index.tsx tui/segment.js; do
  [ -f "$plugin/$f" ] || fail "delivered plugin has no $f"
  cmp -s "$plugin/$f" "$dist/$f" || fail "$f differs from the committed dist/$f"
done
[ ! -e "$plugin/index.ts" ] || fail "a source file was delivered beside the bundle"
refuse_grep 'fr-harness-core/src' "$(grep -h '^import' "$plugin/index.js" "$plugin/tui/segment.js")" \
  "the bundles import nothing from the core"

expected="$(sed -n 's/.*"version": *"\([^"]*\)".*/\1/p' "$repo/packages/fr-opencode-plugin/package.json")"
[ "$(cat "$plugin/VERSION")" = "$expected" ] || fail "VERSION is not the package version $expected"

for rule in $rules; do
  cmp -s "$plugin/rules/$rule" "$repo/.opencode/instructions/$rule" || fail "rule $rule is not the repo's copy"
done
[ -f "$plugin/tui/fr-statusline-segment.sh" ] || fail "no status-line script beside the TUI entry"
echo "ok: opencode-core-delivery"
