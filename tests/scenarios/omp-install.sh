#!/usr/bin/env bash
# Row omp-install (spec 2026-12-15-omp-harness R19): scripts/install.sh hands the plugin to the
# real omp, and --uninstall takes exactly that back.
#
# Runs install.sh in a throwaway HOME (never the operator's ~/.omp, ~/.claude or ~/.config) with
# the real `omp` and stub `uv` and `herdr` programs, then checks `omp plugin list --json` and that
# the installed plugin carries the skills, rules, agents and hooks/pre/fr-omp.js omp discovers.
#
# Needs `omp` on PATH. Without it the script prints why and exits 3 (not run), which
# tests/integration/test_scenarios.py reports as a skip, never a pass.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

repo="$(cd "$here/../.." && pwd)"
omp_bin="$(command -v omp || true)"
if [ -z "$omp_bin" ]; then
  echo "not run: omp-install needs \`omp\` on PATH (the real plugin install)"
  exit 3
fi

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home"
mkdir -p "$HOME/bin" "$HOME/.claude/plugins"
printf '{"version": 2, "plugins": {}}' >"$HOME/.claude/plugins/installed_plugins.json"
printf '{}' >"$HOME/.claude/settings.json"
printf '#!/bin/sh\nexit 0\n' >"$HOME/bin/uv"
printf '#!/bin/sh\necho "$*" >> "$HOME/herdr.log"\nexit 0\n' >"$HOME/bin/herdr"
chmod +x "$HOME/bin/uv" "$HOME/bin/herdr"
export PATH="$HOME/bin:$(dirname "$omp_bin"):/usr/bin:/bin:/usr/local/bin"
export XDG_CONFIG_HOME="$HOME/.config" FR_INSTALL_SKIP_PREFLIGHT=1

out="$(bash "$repo/scripts/install.sh" </dev/null 2>&1)" || { printf '%s\n' "$out" >&2; fail "install.sh failed"; }
list="$(cd "$world" && omp plugin list --json </dev/null 2>&1)" || fail "omp plugin list: $list"
expect_grep 'super-fr@derio-net--super-fr' "$list" "omp lists the installed plugin"
dir="$(printf '%s' "$list" | jq -r '.marketplace[] | select(.id=="super-fr@derio-net--super-fr") | .entries[0].installPath')"
[ -d "$dir" ] || fail "no install path for super-fr: $dir"
for sub in skills rules agents; do
  [ -d "$dir/plugins/super-fr/$sub" ] || [ -d "$dir/$sub" ] || fail "the installed plugin has no $sub"
done
bundle="$(find "$dir" -path '*hooks/pre/fr-omp.js' | head -n 1)"
[ -n "$bundle" ] || fail "the installed plugin has no hooks/pre/fr-omp.js"
expect_grep 'integration install omp' "$(cat "$HOME/herdr.log")" "herdr's omp integration is installed"
[ ! -e "$HOME/.omp/agent/RULES.md" ] || fail "install.sh wrote a RULES.md into omp"

out="$(bash "$repo/scripts/install.sh" --uninstall </dev/null 2>&1)" || { printf '%s\n' "$out" >&2; fail "uninstall failed"; }
list="$(cd "$world" && omp plugin list --json </dev/null 2>&1)"
refuse_grep 'super-fr@derio-net--super-fr' "$list" "uninstall removed the plugin from omp"
echo "ok: omp-install"
