#!/usr/bin/env bash
# Canonical super-fr installer, normally invoked by scripts/bootstrap.sh.
# Handles Claude Code marketplace/plugin registration, OpenCode skill/command
# delivery, rules, MCP config, the fr CLI, stale cache cleanup, and the
# PostToolUse hook hint.
set -euo pipefail

# Channel: which version this run installs. The default is the newest stable release,
# on every path; a release candidate or main only when --version asks for it.
#   (none)          a clean, detached checkout of a vX.Y.Z / vX.Y.Z-rc.N tag installs
#                   that tag (how bootstrap.sh runs a tag's install.sh); anything
#                   else, a clone on main included, installs the newest release
#   --version main  this checkout: main, clean and in sync with origin/main
#   --version <v>   RC, X.Y.Z, X.Y.Z-RC, X.Y.Z-rc.N, as bootstrap.sh resolves them
# A clone on main follows main, and the queue lands `release: vX.Y.Z-rc.N` commits onto
# main while a gate is pending: installing the checkout installed that RC. So only
# `--version main` installs it; every other choice is bootstrap.sh's, which checks the
# chosen tag out in its managed checkout (FR_SRC_DIR) and leaves this clone alone.
# --uninstall and --install-bridge choose no version, and FR_INSTALL_SKIP_PREFLIGHT=1
# (tests only) installs the checkout as it is.
FR_CHANNEL=""
FR_HAVE_CHANNEL=0
FR_PASS_ARGS=()
while [ "$#" -gt 0 ]; do
  case "$1" in
    --version)
      if [ "$#" -lt 2 ] || [ -z "$2" ]; then
        echo "ERROR: --version needs a value (RC, X.Y.Z, X.Y.Z-RC, X.Y.Z-rc.N or main)." >&2
        exit 1
      fi
      FR_CHANNEL="$2"; FR_HAVE_CHANNEL=1; shift 2 ;;
    --version=*) FR_CHANNEL="${1#--version=}"; FR_HAVE_CHANNEL=1; shift ;;
    *) FR_PASS_ARGS+=("$1"); shift ;;
  esac
done
set -- ${FR_PASS_ARGS[@]+"${FR_PASS_ARGS[@]}"}
fr_here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
fr_delegate=0
case "${1:-}" in
  --uninstall | --install-bridge) ;;
  *)
    if [ "${FR_INSTALL_SKIP_PREFLIGHT:-}" = "1" ]; then
      :
    elif [ "$FR_HAVE_CHANNEL" = 1 ]; then
      case "$(printf '%s' "$FR_CHANNEL" | tr '[:upper:]' '[:lower:]')" in
        main) ;;
        *) fr_delegate=1 ;;
      esac
    else
      # Read first: `git tag | grep -q` under pipefail can lose git to SIGPIPE, which
      # would read a tagged checkout as untagged.
      fr_head_tags="$(git -C "$fr_here" tag --points-at HEAD 2>/dev/null || true)"
      if git -C "$fr_here" symbolic-ref -q HEAD >/dev/null 2>&1 \
         || ! printf '%s\n' "$fr_head_tags" | grep -qE '^v[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?$'; then
        fr_delegate=1
      fi
    fi ;;
esac
if [ "$fr_delegate" = 1 ]; then
  if [ -n "${FR_INSTALL_DELEGATED:-}" ]; then
    echo "ERROR: install.sh was handed back to itself without a version to install." >&2
    echo "  Run it with --version main to install this checkout, or with --version <v>." >&2
    exit 1
  fi
  if [ "$FR_HAVE_CHANNEL" = 1 ]; then
    echo "install.sh: --version $FR_CHANNEL: resolving it with bootstrap.sh"
    set -- --version "$FR_CHANNEL" "$@"
  else
    echo "install.sh: installing the newest stable release (--version main installs this checkout, --version RC the newest release candidate)"
  fi
  if [ -z "${FR_SRC_REMOTE:-}" ]; then
    FR_SRC_REMOTE="$(git -C "$fr_here" remote get-url origin 2>/dev/null || true)"
  fi
  [ -z "${FR_SRC_REMOTE:-}" ] || export FR_SRC_REMOTE
  export FR_INSTALL_DELEGATED=1
  # bootstrap.sh checks a tag out in its managed checkout, which can be this very
  # clone (the cloud setup script's), and bash reads a script file as it runs. So it
  # runs from memory, as it does piped from curl; it never names its own path. Read
  # by an assignment, so a failed read stops here (set -e ignores one in an argument).
  fr_bootstrap="$(cat "$fr_here/scripts/bootstrap.sh")"
  exec bash -c "$fr_bootstrap" bootstrap.sh "$@"
fi
# The guard is for the one hand-off above; this run installs, so nothing it starts
# inherits it.
unset FR_INSTALL_DELEGATED

# One install per machine at a time (gh#938). Every release is followed by a
# reinstall — by hand, by a watcher, by `fr triage batch drive`'s post_merge —
# and two of them overlapping share the fixed `<file>.tmp` sidecars below and
# rebuild the same fr env and plugin cache at once. A mkdir lock, because
# flock(1) is not on a stock macOS. A lock whose holder is gone is reclaimed;
# a live one is waited on for FR_INSTALL_LOCK_TIMEOUT seconds, then refused.
INSTALL_LOCK="$HOME/.cache/fr/install.lock"
INSTALL_LOCK_HELD=""
acquire_install_lock() {
  local timeout="${FR_INSTALL_LOCK_TIMEOUT:-900}" waited=0 holder announced=""
  case "$timeout" in ''|*[!0-9]*) timeout=900 ;; esac
  mkdir -p "$(dirname "$INSTALL_LOCK")"
  while ! mkdir "$INSTALL_LOCK" 2>/dev/null; do
    holder="$(cat "$INSTALL_LOCK/pid" 2>/dev/null || true)"
    # Stale: the holder is gone, or it died between mkdir and writing its pid
    # (no pid a minute on). Reclaim by renaming the lock aside first, so two
    # waiters that both saw it stale cannot remove each other's fresh lock:
    # only one rename of that directory can succeed.
    if { [ -n "$holder" ] && ! kill -0 "$holder" 2>/dev/null; } \
       || { [ -z "$holder" ] && [ -n "$(find "$INSTALL_LOCK" -maxdepth 0 -mmin +1 2>/dev/null)" ]; }; then
      if mv "$INSTALL_LOCK" "$INSTALL_LOCK.stale.$$" 2>/dev/null; then
        echo "Reclaiming stale install lock $INSTALL_LOCK (holder pid ${holder:-unknown} is gone)" >&2
        rm -rf "$INSTALL_LOCK.stale.$$"
      fi
      continue
    fi
    if [ -z "$announced" ]; then
      echo "Another super-fr install is running (pid ${holder:-unknown}); waiting up to ${timeout}s for $INSTALL_LOCK" >&2
      announced=1
    fi
    if [ "$waited" -ge "$timeout" ]; then
      echo "ERROR: install lock $INSTALL_LOCK still held by pid ${holder:-unknown} after ${timeout}s." >&2
      echo "  Wait for that install to finish, or remove the lock if no install is running." >&2
      exit 1
    fi
    sleep 1
    waited=$((waited + 1))
  done
  echo "$$" > "$INSTALL_LOCK/pid"
  INSTALL_LOCK_HELD=1
}
release_install_lock() {
  [ -n "$INSTALL_LOCK_HELD" ] || return 0
  if [ "$(cat "$INSTALL_LOCK/pid" 2>/dev/null)" = "$$" ]; then
    rm -rf "$INSTALL_LOCK"
  fi
  INSTALL_LOCK_HELD=""
}

# Repoint a live symlink to a FILE with rename(2), never `ln -sf` — that
# unlinks, then creates, and a call resolving the path in between finds nothing
# (gh#938). Files only: `mv` onto a link to a directory would move into it, and
# the flags that stop that (GNU -T, BSD -h) are not portable (busybox has
# neither).
atomic_symlink() {
  local target="$1" link="$2" tmp="$2.tmp.$$"
  rm -f "$tmp"
  ln -s "$target" "$tmp"
  mv -f "$tmp" "$link"
}

# Every WARNING this script prints is also recorded in a file, because the
# install is long and a warning scrolls past long before "Installation complete."
# A file, not an array: a warning printed from a `$( … )` or a subshell must still
# reach the closing summary. `warn` takes one argument per line of ONE warning.
FR_INSTALL_WARNINGS="$(mktemp "${TMPDIR:-/tmp}/fr-install-warnings.XXXXXX")"
FR_INSTALL_STDERR="$(mktemp "${TMPDIR:-/tmp}/fr-install-stderr.XXXXXX")"
warn() {
  local line
  for line in "$@"; do
    printf '%s\n' "$line" >&2
    printf '%s\n' "$line" >> "$FR_INSTALL_WARNINGS"
  done
}
# Warnings recorded so far: each starts with WARNING: (at most two spaces in).
warning_count() {
  grep -cE '^ {0,2}WARNING:' "$FR_INSTALL_WARNINGS" 2>/dev/null || true
}
# The recorded warnings under their heading (nothing when there are none).
print_warnings() {
  local n
  n="$(warning_count)"
  [ -s "$FR_INSTALL_WARNINGS" ] || return 0
  echo "Warnings (${n:-0}):"
  cat "$FR_INSTALL_WARNINGS"
}

# Clean up any .tmp sidecar files on failure so a rerun starts clean.
cleanup_tmps() {
  local rc=$?
  if [ "$rc" -ne 0 ]; then
    # Only sidecars of files this run named: an exit before they are set (a
    # timed-out lock wait) must not remove a stray `.tmp` from the cwd.
    for f in "${SETTINGS:-}" "${MCP_CONFIG:-}" "${KNOWN_MARKETPLACES:-}" "${INSTALLED_PLUGINS:-}"; do
      [ -z "$f" ] || rm -f "$f.tmp" 2>/dev/null || true
    done
    print_warnings >&2
    echo "install.sh failed (exit $rc). Rerun after fixing." >&2
  fi
  rm -f "$FR_INSTALL_WARNINGS" "$FR_INSTALL_STDERR" 2>/dev/null || true
  release_install_lock
  exit "$rc"
}
trap cleanup_tmps EXIT
acquire_install_lock

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLUGIN_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
# `--with` for every workspace package that registers an `fr.runners` entry
# point, derived rather than listed: a hand-kept list silently missed fr-cncd
# and fr-herdr, and `uv run fr` (what the tests use) sees the whole workspace,
# so nothing noticed the installed `fr` could not load them (#650). The
# scaffold's POST_CREATE keeps the same set as a literal, pinned by
# tests/integration/test_runner_package_lists.py.
FR_RUNNER_WITH=()
for pyproject in "$PLUGIN_ROOT"/packages/*/pyproject.toml; do
  if grep -q '^\[project\.entry-points\."fr\.runners"\]' "$pyproject"; then
    FR_RUNNER_WITH+=(--with "$(dirname "$pyproject")")
  fi
done
# `uv tool install --with` exposes only the main package's scripts, so the one
# console script a workspace package ships for the operator (`fr-herdr
# restart-idle`, spec 2026-10-06-driver-sessions §A) is asked for by name. It
# rides the same `--with` set above, so it resolves to the workspace package.
# An older uv has no such flag and refuses the whole install over it, so it is only
# passed when `uv tool install --help` lists it. Without it the `--with` package's
# script still lands in the tool env's bin, and `relink_herdr` links it from there.
FR_EXECUTABLES_FROM=()
fr_uv_install_help="$(uv tool install --help 2>&1 || true)"
case "$fr_uv_install_help" in
  *--with-executables-from*) FR_EXECUTABLES_FROM=(--with-executables-from fr-herdr) ;;
esac
CLAUDE_DIR="$HOME/.claude"
RULES_DIR="$CLAUDE_DIR/rules"
SETTINGS="$CLAUDE_DIR/settings.json"
MCP_CONFIG="$CLAUDE_DIR/.mcp.json"
# A Claude Code marketplace name is a 1:1 namespace over ONE source repo: its
# manifest (marketplaces/<name>/.claude-plugin/marketplace.json) is a single
# file listing every plugin of that marketplace, and the rsync that populates
# it is `--delete` — replace, never merge. So the name encodes org AND repo.
#
# It used to be the bare org name `derio-net`, which the sibling blog-craft
# repo also claimed; both installers rsync'd their own repo root into the same
# directory and evicted each other. The bare name is now RETIRED — no repo owns
# an org-level namespace — and both installers purge it on sight. See
# docs/fr/implemented/journals/debug/2026-07-23-marketplace-config-clobber.md.
MARKETPLACE_NAME="derio-net--super-fr"
MARKETPLACE_DIR="$CLAUDE_DIR/plugins/marketplaces/$MARKETPLACE_NAME"
OMP_PLUGIN_ID="super-fr@$MARKETPLACE_NAME"
# omp's own copy of the plugin, the marketplace install.sh registers with omp (spec
# 2027-01-omp-plugin-recovery R1-R4). omp names a plugin's directory after its version and
# deletes the old one on an upgrade, and an open omp session keeps the directory it started with,
# so in the copy the version is always `current` (in the catalog and in plugin.json, which omp
# 19.9.2 reads for a local source) and the real release is in hooks/VERSION.
OMP_MARKETPLACE_DIR="$HOME/.cache/fr/omp/marketplace"
# Written only when install.sh itself added herdr's omp integration, so --uninstall removes no more.
OMP_HERDR_MARKER="$HOME/.cache/fr/install/omp-herdr-integration"
CACHE_BASE="$CLAUDE_DIR/plugins/cache/$MARKETPLACE_NAME"
PLUGIN_NAMES=(super-fr super-fr-dispatch)
# The retired shared namespace. Purged wholesale: with no owner left, every
# `*@derio-net` registration is dangling by definition.
LEGACY_MARKETPLACE_NAME="derio-net"
LEGACY_MARKETPLACE_DIR="$CLAUDE_DIR/plugins/marketplaces/$LEGACY_MARKETPLACE_NAME"
LEGACY_CACHE_BASE="$CLAUDE_DIR/plugins/cache/$LEGACY_MARKETPLACE_NAME"
OPENCODE_SKILLS_DIR="$HOME/.config/opencode/skills"
OPENCODE_COMMANDS_DIR="$HOME/.config/opencode/commands"
OPENCODE_AGENTS_DIR="$HOME/.config/opencode/agent"
OPENCODE_PLUGINS_DIR="$HOME/.config/opencode/plugins"
HERMES_HOME="${HERMES_HOME:-$HOME/.hermes}"
PLUGINS_DIR="$CLAUDE_DIR/plugins"
KNOWN_MARKETPLACES="$PLUGINS_DIR/known_marketplaces.json"
INSTALLED_PLUGINS="$PLUGINS_DIR/installed_plugins.json"
# fr's WorktreeCreate/WorktreeRemove hooks are ALSO registered in settings.json.
# Live on 2026-09-24 (Claude Code 2.1.281), `claude --worktree <name>` never
# invoked the plugin-registered WorktreeCreate, and the session landed in
# Claude's native worktree outside fr. The same scripts registered in
# settings.json do fire. The command points at the cache's `current` link, so
# upgrades need no rewrite. WT_HOOKS_STRIP removes every entry naming fr's
# scripts (current or stale path) and drops an event left empty, leaving a
# group without a `hooks` array (not ours to judge) untouched; install strips,
# then appends, so it converges. The path is quoted inside the command because
# Claude Code runs it through a shell, and a HOME may contain a space.
WT_HOOKS_DIR="$CACHE_BASE/super-fr/current/hooks"
WT_HOOKS_STRIP='
  def strip(ev; s):
    if .hooks[ev] == null then .
    else .hooks[ev] |= [ .[]
           | if (.hooks | type) != "array" then .
             else (.hooks |= map(select((.command // "") | contains(s) | not)))
                  | select((.hooks | length) > 0)
             end ]
         | if (.hooks[ev] | length) == 0 then del(.hooks[ev]) else . end
    end;
  strip("WorktreeCreate"; "fr-worktree-create.sh")
  | strip("WorktreeRemove"; "fr-worktree-remove.sh")'
# Authoritative list of Claude rules to install to ~/.claude/rules/.
# Used for both install copy operations and --uninstall removal.
CLAUDE_RULES=(
  docs-currency.md
  fr-plan-override.md
  fr-isolation-required.md
  no-claude-p-batch.md
  fr-worktree-override.md
)
# Retired OpenCode agents: fr-phase-reviewer (4.29–4.40) was removed in 5.0.0
# (spec 2026-09-29-spec-is-the-contract). Its copies told the agent to fetch the
# operator input first, so install and uninstall both purge them.
RETIRED_OPENCODE_AGENTS=(
  fr-phase-reviewer.md
  fr-phase-reviewer-mechanical.md
  fr-phase-reviewer-standard.md
  fr-phase-reviewer-hard.md
)

# Earlier installs wrote these for the VibeKanban runner, which is removed (spec
# 2026-11-14 R5, retiring the VK runner). Remove the MCP entry, and the bridge wrapper
# only when its exec line is the one fr wrote. Install and --uninstall both call it.
# The config is written back in place (cat into it, not mv over it), so its mode
# and a symlink at its path survive. The edited copy is made 0600 and checked to
# parse before it is written back. A failure only warns: the install goes on. When
# the write-back fails, the copy stays as the recoverable edit (cleanup_tmps still
# removes it if the install later fails). The crontab is never edited, only named.
# The plan-validation PostToolUse hook's command: either artifact root's plans (spec
# 2026-12-09-quiet-cutover R48: a repo not yet renamed keeps the previous root).
fr_plan_hook_command() {
  cat <<'CMD'
bash -c 'FILE=$(cat | jq -r ".tool_input.file_path // .tool_response.filePath // empty"); case "$FILE" in */docs/fr/plans/*.md|*/docs/superpowers/plans/*.md) REPO_ROOT=$(git -C "$(dirname "$FILE")" rev-parse --show-toplevel 2>/dev/null); [ -x "$REPO_ROOT/scripts/validate-plans.sh" ] && "$REPO_ROOT/scripts/validate-plans.sh" "$FILE" 2>&1 || true;; esac'
CMD
}
# fr's own older command, byte for byte, which named only the old root: replaced in place.
fr_old_plan_hook_command() {
  cat <<'CMD'
bash -c 'FILE=$(cat | jq -r ".tool_input.file_path // .tool_response.filePath // empty"); case "$FILE" in */docs/superpowers/plans/*.md) REPO_ROOT=$(git -C "$(dirname "$FILE")" rev-parse --show-toplevel 2>/dev/null); [ -x "$REPO_ROOT/scripts/validate-plans.sh" ] && "$REPO_ROOT/scripts/validate-plans.sh" "$FILE" 2>&1 || true;; esac'
CMD
}
# The hook in settings.json: fr's older one is rewritten to match both roots, the current one
# is left as it is, a hook fr did not write is left alone, and none prints the hint.
ensure_plan_hook() {
  local settings="$1" new old tmp
  if [ ! -f "$settings" ]; then
    warn "  WARNING: $settings not found — skipping hook check"
    return 0
  fi
  new="$(fr_plan_hook_command)"
  old="$(fr_old_plan_hook_command)"
  if command -v jq &>/dev/null \
     && jq -e --arg c "$new" '[.. | strings | select(. == $c)] | length > 0' "$settings" >/dev/null 2>&1; then
    echo "  PostToolUse plan hook already present — skipping"
    return 0
  fi
  if command -v jq &>/dev/null \
     && jq -e --arg c "$old" '[.. | strings | select(. == $c)] | length > 0' "$settings" >/dev/null 2>&1; then
    tmp="$(mktemp "${settings}.XXXXXX")"
    if jq --arg o "$old" --arg n "$new" \
         'walk(if type == "string" and . == $o then $n else . end)' "$settings" > "$tmp" \
       && [ -s "$tmp" ] && jq -e . "$tmp" >/dev/null 2>&1; then
      # In place (cat into it, not mv over it), so a symlink at its path and its mode survive.
      if cat "$tmp" > "$settings"; then
        rm -f "$tmp" 2>/dev/null || true
        echo "  PostToolUse plan hook updated to match both artifact roots"
      else
        warn "  WARNING: could not update the plan hook in $settings; the edited copy is kept at $tmp"
      fi
    else
      rm -f "$tmp"
      warn "  WARNING: could not update the plan hook in $settings; edit it by hand"
    fi
    return 0
  fi
  if grep -q "validate-plans" "$settings"; then
    echo "  PostToolUse hook naming validate-plans already present (not fr's own) — left alone"
    return 0
  fi
  echo ""
  echo "  NOTE: Manual settings.json edit required. Add this PostToolUse hook:"
  if command -v jq &>/dev/null; then
    jq -n --arg c "$new" \
      '{matcher: "Edit|Write", hooks: [{type: "command", command: $c, statusMessage: "Validating plan..."}]}'
  else
    printf '%s\n' "  command: $new"
  fi
}

cleanup_vk_residue() {
  local vk_wrapper="${VK_BRIDGE_WRAPPER_PATH:-$HOME/.local/bin/vk-bridge}"
  local tmp="$MCP_CONFIG.tmp" had_wrapper=0 cron=""
  local warn="WARNING: could not remove vibe_kanban from $MCP_CONFIG; delete mcpServers.vibe_kanban by hand"
  if [ -f "$MCP_CONFIG" ] && command -v jq &>/dev/null \
     && jq -e '.mcpServers.vibe_kanban' "$MCP_CONFIG" &>/dev/null; then
    rm -f "$tmp" 2>/dev/null || true
    if ! (umask 077; jq 'del(.mcpServers.vibe_kanban)' "$MCP_CONFIG" > "$tmp") \
       || [ ! -s "$tmp" ] || ! jq -e . "$tmp" >/dev/null 2>&1; then
      rm -f "$tmp" 2>/dev/null || true
      warn "$warn"
    elif cat "$tmp" > "$MCP_CONFIG"; then
      rm -f "$tmp" 2>/dev/null || true
      echo "  Removed vibe_kanban (VibeKanban support was removed) from $MCP_CONFIG"
    else
      warn "$warn (the edited copy is kept at $tmp)"
    fi
  fi
  [ -e "$vk_wrapper" ] && had_wrapper=1
  # `install.sh --install-bridge` wrote: exec "<python>" -m fr_vk.bridge "$@"
  if [ -f "$vk_wrapper" ] && grep -qE '^exec .*-m fr_vk\.bridge( |$)' "$vk_wrapper"; then
    if rm -f "$vk_wrapper"; then
      echo "  Removed $vk_wrapper (VibeKanban support was removed)"
    else
      warn "WARNING: could not remove $vk_wrapper; delete it by hand"
    fi
  fi
  if [ "$had_wrapper" = 1 ]; then
    cron="$(crontab -l 2>/dev/null || true)"
    if grep -v '^[[:space:]]*#' <<<"$cron" | grep -qF -e "$vk_wrapper" -e vk-bridge; then
      echo "  Your crontab still runs $vk_wrapper or vk-bridge: remove that entry (crontab -e)"
    fi
  fi
}

if [[ "${1:-}" == "--install-bridge" ]]; then
  echo "VibeKanban support was removed; there is no bridge to install." >&2
  echo "Remove any crontab entry that runs vk-bridge (crontab -e); a normal install.sh run removes the old wrapper and MCP entry." >&2
  exit 2
fi

if [[ "${1:-}" == "--uninstall" ]]; then
  echo "Uninstalling super-fr extras..."
  # Remove all currently installed rules
  for rule in "${CLAUDE_RULES[@]}"; do
    rm -f "$RULES_DIR/$rule"
  done
  echo "  Removed Claude rules"
  if [ -f "$SETTINGS" ] && command -v jq &>/dev/null; then
    jq "$WT_HOOKS_STRIP" "$SETTINGS" > "${SETTINGS}.tmp" && mv "${SETTINGS}.tmp" "$SETTINGS"
    echo "  Removed fr's WorktreeCreate/WorktreeRemove hooks from $SETTINGS"
  fi
  cleanup_vk_residue
  if [ -d "$OPENCODE_SKILLS_DIR" ]; then
    for skill_dir in "$PLUGIN_ROOT"/plugins/super-fr/skills/*/; do
      skill="$(basename "$skill_dir")"
      if [ -d "$OPENCODE_SKILLS_DIR/$skill" ]; then
        rm -rf "$OPENCODE_SKILLS_DIR/$skill"
        echo "  Removed $OPENCODE_SKILLS_DIR/$skill"
      fi
    done
  fi
  if [ -d "$OPENCODE_COMMANDS_DIR" ]; then
    for skill_dir in "$PLUGIN_ROOT"/plugins/super-fr/skills/*/; do
      skill="$(basename "$skill_dir")"
      if [ -f "$OPENCODE_COMMANDS_DIR/$skill.md" ]; then
        rm -f "$OPENCODE_COMMANDS_DIR/$skill.md"
        echo "  Removed $OPENCODE_COMMANDS_DIR/$skill.md"
      fi
    done
  fi
  if [ -d "$OPENCODE_AGENTS_DIR" ]; then
    for agent_file in "$PLUGIN_ROOT"/.opencode/agent/*.md; do
      agent="$(basename "$agent_file")"
      if [ -f "$OPENCODE_AGENTS_DIR/$agent" ]; then
        rm -f "$OPENCODE_AGENTS_DIR/$agent"
        echo "  Removed $OPENCODE_AGENTS_DIR/$agent"
      fi
    done
    for agent in "${RETIRED_OPENCODE_AGENTS[@]}"; do
      if [ -f "$OPENCODE_AGENTS_DIR/$agent" ]; then
        rm -f "$OPENCODE_AGENTS_DIR/$agent"
        echo "  Removed retired $OPENCODE_AGENTS_DIR/$agent"
      fi
    done
  fi
  # Unconditional: the cli.json entry can outlive the plugin directory (removed
  # by hand or another tool), and only `deliver uninstall` drops it. It is a
  # no-op when nothing is installed.
  bash "$PLUGIN_ROOT/scripts/deliver-opencode-plugin.sh" uninstall "$OPENCODE_PLUGINS_DIR"
  echo "  Removed fr-opencode-plugin (if present) from $OPENCODE_PLUGINS_DIR and its cli.json entry"
  # omp: reverse exactly what the install below did, and nothing else (spec
  # 2026-12-15-omp-harness R19). The herdr integration goes only when install.sh made it.
  if command -v omp >/dev/null 2>&1; then
    omp plugin uninstall "$OMP_PLUGIN_ID" </dev/null || true
    omp plugin marketplace remove "$MARKETPLACE_NAME" </dev/null || true
    echo "  Removed $OMP_PLUGIN_ID and its marketplace from omp"
  fi
  # The .new and .old directories are an interrupted build's (omp_build_copy).
  rm -rf "$OMP_MARKETPLACE_DIR.new" "$OMP_MARKETPLACE_DIR.old"
  if [ -e "$OMP_MARKETPLACE_DIR" ]; then
    rm -rf "$OMP_MARKETPLACE_DIR"
    echo "  Removed omp's copy of the plugin, $OMP_MARKETPLACE_DIR"
  fi
  rmdir "$(dirname "$OMP_MARKETPLACE_DIR")" 2>/dev/null || true
  if [ -f "$OMP_HERDR_MARKER" ]; then
    if command -v herdr >/dev/null 2>&1; then
      herdr integration uninstall omp </dev/null || true
      echo "  Removed the herdr omp integration install.sh added"
    fi
    rm -f "$OMP_HERDR_MARKER"
  fi
  # Hermes: run the uninstall from THIS checkout, not whichever `fr` happens
  # to be installed globally. Upgrade removals may rename shipped inputs; a
  # stale binary then cannot parse the new tree and used to fail silently,
  # leaving active hooks behind while deleting only the skills.
  if [ -d "$HERMES_HOME" ]; then
    if ! command -v uv &>/dev/null; then
      echo "  ERROR: uv is required to remove Hermes hooks with this checkout's fr code" >&2
      exit 1
    fi
    if uv run --project "$PLUGIN_ROOT/packages/fr" fr hermes uninstall --source "$PLUGIN_ROOT" --home "$HERMES_HOME"; then
      echo "  Removed Hermes hooks/rules ($HERMES_HOME)"
    else
      echo "  ERROR: failed to remove Hermes hooks/rules; Hermes skills left intact" >&2
      exit 1
    fi
  fi
  if [ -d "$HERMES_HOME/skills/fr" ]; then
    rm -rf "$HERMES_HOME/skills/fr"
    echo "  Removed $HERMES_HOME/skills/fr"
  fi
  echo "Done. Note: Plugin and PostToolUse hook in settings.json were NOT removed (manual cleanup)."
  exit 0
fi

# >>> prereq preflight (keep identical in scripts/install.sh and scripts/bootstrap.sh)
# Name EVERY missing prerequisite and the command that installs it on this host,
# then exit 1 (gh#1087). Stopping at the first one with "install it first" cost a
# round trip per tool and left the reader to work out the package manager.
require_prereqs() {
  local cmd missing=() pkgs=() os sudo=""
  for cmd in "$@"; do
    command -v "$cmd" >/dev/null 2>&1 || missing+=("$cmd")
  done
  [ "${#missing[@]}" -eq 0 ] && return 0
  for cmd in "${missing[@]}"; do
    echo "ERROR: '$cmd' not found in PATH." >&2
    [ "$cmd" = uv ] || pkgs+=("$cmd")
  done
  echo "Install the missing prerequisites, then re-run:" >&2
  if [ "${#pkgs[@]}" -gt 0 ]; then
    os="$(uname -s 2>/dev/null || echo unknown)"
    [ "$(id -u 2>/dev/null || echo 0)" = 0 ] || sudo="sudo "
    case "$os" in
      Darwin)
        command -v brew >/dev/null 2>&1 || echo "  (Homebrew first: https://brew.sh)" >&2
        echo "  brew install ${pkgs[*]}" >&2 ;;
      *)
        if command -v apt-get >/dev/null 2>&1; then
          echo "  ${sudo}apt-get update && ${sudo}apt-get install -y ${pkgs[*]}" >&2
        elif command -v dnf >/dev/null 2>&1; then
          echo "  ${sudo}dnf install -y ${pkgs[*]}" >&2
        elif command -v yum >/dev/null 2>&1; then
          echo "  ${sudo}yum install -y ${pkgs[*]}" >&2
        elif command -v apk >/dev/null 2>&1; then
          echo "  ${sudo}apk add ${pkgs[*]}" >&2
        elif command -v pacman >/dev/null 2>&1; then
          echo "  ${sudo}pacman -S --needed ${pkgs[*]}" >&2
        elif command -v zypper >/dev/null 2>&1; then
          echo "  ${sudo}zypper install -y ${pkgs[*]}" >&2
        else
          echo "  install with your system's package manager: ${pkgs[*]}" >&2
        fi ;;
    esac
  fi
  case " ${missing[*]} " in
    *" uv "*)
      echo "  curl -LsSf https://astral.sh/uv/install.sh | sh   # uv; then put ~/.local/bin on PATH" >&2 ;;
  esac
  exit 1
}
# <<< prereq preflight
# Preflight: every one is used unconditionally downstream; continuing past a
# missing one yields a half-install that looks successful.
require_prereqs jq uv rsync git

# The two files Claude Code registers a plugin in. Without them steps 2 and 4
# used to skip with a warning and exit 0, so a cloud environment's setup script
# reported success over a session with no plugin (spec 2026-10-07-cloud-triage
# R19). A fresh container has neither; seed them rather than guess their shape.
#
# Refused only when Claude Code is in play: an OpenCode- or Hermes-only install
# (README) has neither file and keeps the old warn-and-skip (p7-r2). In play means
# FR_REQUIRE_PLUGIN=1 (the cloud setup script sets it), `claude` on PATH, or a
# `~/.claude` holding anything install.sh does not itself create. It makes
# `rules/`, `.mcp.json` and `plugins/{marketplaces,cache}` on every run, so their
# presence alone would turn an OpenCode-only home's second install into a refusal.
claude_code_in_play() {
  [ "${FR_REQUIRE_PLUGIN:-}" = "1" ] && return 0
  command -v claude &>/dev/null && return 0
  [ -f "$HOME/.claude.json" ] && return 0
  local entry
  for entry in "$CLAUDE_DIR"/* "$CLAUDE_DIR"/.[!.]*; do
    [ -e "$entry" ] || continue
    case "${entry##*/}" in rules | plugins | .mcp.json) ;; *) return 0 ;; esac
  done
  for entry in "$PLUGINS_DIR"/* "$PLUGINS_DIR"/.[!.]*; do
    [ -e "$entry" ] || continue
    case "${entry##*/}" in marketplaces | cache) ;; *) return 0 ;; esac
  done
  return 1
}
missing_registration=0
if claude_code_in_play; then
  for f in "$INSTALLED_PLUGINS" "$SETTINGS"; do
    if [ ! -f "$f" ]; then
      echo "ERROR: $f not found — install.sh cannot register the super-fr plugin without it." >&2
      missing_registration=1
    fi
  done
fi
if [ "$missing_registration" -ne 0 ]; then
  echo "  Seed them (a fresh Claude Code home has neither), then re-run install.sh:" >&2
  echo "    mkdir -p \"$PLUGINS_DIR\"" >&2
  echo "    [ -f \"$INSTALLED_PLUGINS\" ] || echo '{\"version\":2,\"plugins\":{}}' > \"$INSTALLED_PLUGINS\"" >&2
  echo "    [ -f \"$SETTINGS\" ] || echo '{}' > \"$SETTINGS\"" >&2
  echo "  In a Claude Code cloud environment, use the setup script \`fr cloud setup-script\` prints." >&2
  exit 1
fi

# fr-install-channels: 1
# (The marker above tells scripts/bootstrap.sh --version that a tag's install.sh
# accepts a clean, detached checkout of a v* tag; older tags refuse it.)
#
# Preflight: PLUGIN_ROOT must be a clean checkout of main, in sync with origin,
# or a clean, detached HEAD exactly at a v* release/RC tag (--version channels).
# This script clobbers $MARKETPLACE_DIR with PLUGIN_ROOT's contents, so anything
# uncommitted, unpushed, or off-main gets baked into the cache. Past incidents
# (cache stuck with a transient "Status: Not Started" revert that broke every
# subsequent `git pull --ff-only`) trace back to running this from a dirty tree.
#
# Escape hatch: integration tests (and only integration tests) set
# FR_INSTALL_SKIP_PREFLIGHT=1 to bypass these checks. CI runs this script from
# a detached HEAD on a PR ref, which would always fail the branch/sync gates.
echo ""
if [ "${FR_INSTALL_SKIP_PREFLIGHT:-}" = "1" ]; then
  echo "Preflight: SKIPPED (FR_INSTALL_SKIP_PREFLIGHT=1 — testing only)"
else
echo "Preflight: validating source repo at $PLUGIN_ROOT..."

if [ ! -d "$PLUGIN_ROOT/.git" ]; then
  echo "ERROR: $PLUGIN_ROOT is not a git checkout." >&2
  echo "  install.sh must be run from a git clone of derio-net/super-fr." >&2
  exit 1
fi

PREFLIGHT_FAILED=0
report_preflight_failure() {
  PREFLIGHT_FAILED=1
  echo "  - $1" >&2
  if [ -n "${2:-}" ]; then
    echo "    Fix: $2" >&2
  fi
}

CURRENT_BRANCH="$(git -C "$PLUGIN_ROOT" symbolic-ref --short HEAD 2>/dev/null || echo "DETACHED")"
CHANNEL_TAG=""
if [ "$CURRENT_BRANCH" = "DETACHED" ]; then
  CHANNEL_TAG="$(git -C "$PLUGIN_ROOT" tag --points-at HEAD 2>/dev/null | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+(-rc\.[0-9]+)?$' | sort -V | tail -n 1 || true)"
fi

if [ -n "$CHANNEL_TAG" ]; then
  # Tagged checkout: no branch or origin/main sync to check, only cleanliness.
  if [ -n "$(git -C "$PLUGIN_ROOT" status --porcelain)" ]; then
    report_preflight_failure \
      "Working tree has uncommitted or untracked files." \
      "git -C $PLUGIN_ROOT status   # then commit, stash --include-untracked, or clean"
  fi
else
if [ "$CURRENT_BRANCH" != "main" ]; then
  report_preflight_failure \
    "Current branch is '$CURRENT_BRANCH', expected 'main'." \
    "git -C $PLUGIN_ROOT checkout main"
fi

if [ -n "$(git -C "$PLUGIN_ROOT" status --porcelain)" ]; then
  report_preflight_failure \
    "Working tree has uncommitted or untracked files." \
    "git -C $PLUGIN_ROOT status   # then commit, stash --include-untracked, or clean"
fi

if ! git -C "$PLUGIN_ROOT" fetch --quiet origin main 2>/dev/null; then
  report_preflight_failure \
    "Could not fetch origin/main." \
    "check network/SSH access to origin"
else
  LOCAL_SHA="$(git -C "$PLUGIN_ROOT" rev-parse HEAD)"
  ORIGIN_SHA="$(git -C "$PLUGIN_ROOT" rev-parse origin/main)"
  if [ "$LOCAL_SHA" != "$ORIGIN_SHA" ]; then
    BEHIND="$(git -C "$PLUGIN_ROOT" rev-list --count HEAD..origin/main)"
    AHEAD="$(git -C "$PLUGIN_ROOT" rev-list --count origin/main..HEAD)"
    if [ "$BEHIND" -gt 0 ] && [ "$AHEAD" -eq 0 ]; then
      report_preflight_failure \
        "Local main is behind origin/main by $BEHIND commit(s)." \
        "git -C $PLUGIN_ROOT pull --ff-only"
    elif [ "$AHEAD" -gt 0 ] && [ "$BEHIND" -eq 0 ]; then
      report_preflight_failure \
        "Local main is ahead of origin/main by $AHEAD commit(s) (unpushed work)." \
        "git -C $PLUGIN_ROOT push origin main"
    else
      report_preflight_failure \
        "Local main has diverged from origin/main (ahead $AHEAD, behind $BEHIND)." \
        "reconcile (rebase/merge/reset) before installing"
    fi
  fi
fi
fi

if [ "$PREFLIGHT_FAILED" -ne 0 ]; then
  echo "" >&2
  echo "Preflight failed. install.sh refuses to run from a dirty / out-of-sync source" >&2
  echo "because it clobbers \$MARKETPLACE_DIR with PLUGIN_ROOT's contents — anything" >&2
  echo "uncommitted ends up baked into the cache." >&2
  exit 1
fi
if [ -n "$CHANNEL_TAG" ]; then
  echo "  OK: detached at $CHANNEL_TAG, clean"
  echo "Channel: $CHANNEL_TAG"
else
  echo "  OK: on main, clean, in sync with origin/main"
  echo "Channel: main"
fi
fi  # end FR_INSTALL_SKIP_PREFLIGHT guard


echo ""
echo "Installing super-fr..."

# 2. Register the marketplace so the plugin system knows where to find it.
#
# These writes are UNCONDITIONAL, not skip-if-present. `if ! jq -e '."<key>"'`
# reads as idempotence but means first-writer-wins: a wrong `source.repo` left
# by anyone else survives every reinstall, and a later
# `/plugin marketplace update` then re-fetches the wrong repo. Idempotence for
# a key we own means converging on our value, not deferring to whatever is
# already there.
echo ""
echo "Registering marketplace..."
if command -v jq &>/dev/null; then
  MARKETPLACE_SOURCE='{"source":"github","repo":"derio-net/super-fr"}'

  # Add to extraKnownMarketplaces in settings.json
  if [ -f "$SETTINGS" ]; then
    jq --arg name "$MARKETPLACE_NAME" --argjson src "$MARKETPLACE_SOURCE" \
      '.extraKnownMarketplaces[$name] = {"source":$src}' \
      "$SETTINGS" > "${SETTINGS}.tmp" && mv "${SETTINGS}.tmp" "$SETTINGS"
    echo "  Registered $MARKETPLACE_NAME in extraKnownMarketplaces"
  fi

  # Add to known_marketplaces.json. `lastUpdated` is required: Claude Code's
  # `/plugin` rejects the WHOLE file ("Marketplace configuration file is
  # corrupted: <name>.lastUpdated: Invalid input") when one entry lacks it,
  # and this line replaces the entry wholesale, so it must write every field.
  # This same install re-syncs the marketplace dir below, so "now" is true.
  if [ -f "$KNOWN_MARKETPLACES" ]; then
    jq --arg name "$MARKETPLACE_NAME" --argjson src "$MARKETPLACE_SOURCE" \
      --arg loc "$MARKETPLACE_DIR" --arg now "$(date -u +%Y-%m-%dT%H:%M:%S.000Z)" \
      '.[$name] = {"source":$src,"installLocation":$loc,"lastUpdated":$now}' \
      "$KNOWN_MARKETPLACES" > "${KNOWN_MARKETPLACES}.tmp" && mv "${KNOWN_MARKETPLACES}.tmp" "$KNOWN_MARKETPLACES"
    echo "  Registered $MARKETPLACE_NAME in known_marketplaces.json"
  fi

  # Enable both plugins in settings.json
  if [ -f "$SETTINGS" ]; then
    for plugin_name in "${PLUGIN_NAMES[@]}"; do
      jq --arg id "$plugin_name@$MARKETPLACE_NAME" '.enabledPlugins[$id] = true' \
        "$SETTINGS" > "${SETTINGS}.tmp" && mv "${SETTINGS}.tmp" "$SETTINGS"
      echo "  Enabled $plugin_name@$MARKETPLACE_NAME in settings.json"
    done
  fi

  # Worktree hooks in settings.json too; see WT_HOOKS_STRIP above for why.
  if [ -f "$SETTINGS" ]; then
    jq --arg c "bash \"$WT_HOOKS_DIR/fr-worktree-create.sh\"" \
      --arg r "bash \"$WT_HOOKS_DIR/fr-worktree-remove.sh\"" \
      "$WT_HOOKS_STRIP"' | .hooks.WorktreeCreate += [{"hooks":[{"type":"command","command":$c}]}]
        | .hooks.WorktreeRemove += [{"hooks":[{"type":"command","command":$r}]}]' \
      "$SETTINGS" > "${SETTINGS}.tmp" && mv "${SETTINGS}.tmp" "$SETTINGS"
    echo "  Registered fr's WorktreeCreate/WorktreeRemove hooks in settings.json"
  fi

  # Purge the retired bare-org marketplace. Two repos claimed `derio-net` and
  # rsync --delete'd each other out of it; the name is retired rather than
  # awarded to either, so no repo owns an org-level namespace. With no owner
  # left, EVERY `*@derio-net` registration is dangling by definition — including
  # blog-craft's, which its own installer re-registers under
  # `derio-net--blog-craft`. Removing the whole key is therefore safe by
  # construction, not us reaching into another repo's state.
  purged_ids=""
  for state_file in "$INSTALLED_PLUGINS" "$SETTINGS"; do
    [ -f "$state_file" ] || continue
    if [ "$state_file" = "$INSTALLED_PLUGINS" ]; then
      key_path='.plugins'
    else
      key_path='.enabledPlugins'
    fi
    while IFS= read -r plugin_id; do
      [ -n "$plugin_id" ] || continue
      case " $purged_ids " in *" $plugin_id "*) ;; *) purged_ids="$purged_ids $plugin_id" ;; esac
    done < <(jq -r "($key_path // {}) | keys[] | select(endswith(\"@$LEGACY_MARKETPLACE_NAME\"))" \
               "$state_file" 2>/dev/null || true)
    jq --arg suffix "@$LEGACY_MARKETPLACE_NAME" \
      "$key_path |= with_entries(select(.key | endswith(\$suffix) | not))" \
      "$state_file" > "${state_file}.tmp" && mv "${state_file}.tmp" "$state_file"
  done
  if [ -f "$KNOWN_MARKETPLACES" ]; then
    jq --arg name "$LEGACY_MARKETPLACE_NAME" 'del(.[$name])' \
      "$KNOWN_MARKETPLACES" > "${KNOWN_MARKETPLACES}.tmp" && mv "${KNOWN_MARKETPLACES}.tmp" "$KNOWN_MARKETPLACES"
  fi
  if [ -f "$SETTINGS" ]; then
    jq --arg name "$LEGACY_MARKETPLACE_NAME" 'del(.extraKnownMarketplaces[$name])' \
      "$SETTINGS" > "${SETTINGS}.tmp" && mv "${SETTINGS}.tmp" "$SETTINGS"
  fi
  if [ -n "$purged_ids" ] || [ -d "$LEGACY_MARKETPLACE_DIR" ] || [ -d "$LEGACY_CACHE_BASE" ]; then
    rm -rf "$LEGACY_MARKETPLACE_DIR" "$LEGACY_CACHE_BASE"
    echo "  Retired the '$LEGACY_MARKETPLACE_NAME' marketplace (registry, cache, directory)"
    for plugin_id in $purged_ids; do
      echo "    - dropped $plugin_id"
    done
    case " $purged_ids " in
      *"@$LEGACY_MARKETPLACE_NAME"*)
        if [ -n "$(echo "$purged_ids" | tr ' ' '\n' | grep -v "^super-fr@\|^super-fr-dispatch@\|^$" || true)" ]; then
          echo "  NOTE: some of those belong to sibling repos. Re-run their installers" >&2
          echo "  to re-register them under their own 'derio-net--<repo>' marketplace." >&2
        fi
        ;;
    esac
  fi
else
  warn "  WARNING: jq not found — cannot register marketplace automatically"
fi

# 3. Copy plugin into marketplace directory (decoupled from source repo).
# The cache is treated as ephemeral — it holds nothing worth preserving across
# runs, so we wipe any stale .git from older installs and clobber the rest.
echo ""
echo "Setting up marketplace directory..."
# The rsync below is `--delete`: it replaces the whole tree, it does not merge
# manifests. `derio-net--super-fr` names exactly one repo so nothing else should
# ever be here — but a name collision is silent and total, so check rather than
# assume. If a foreign manifest is squatting, we still reclaim (refusing would
# let a squat permanently break super-fr installs) and name whose plugins just
# went dark.
OCCUPANT_MANIFEST="$MARKETPLACE_DIR/.claude-plugin/marketplace.json"
if [ -f "$OCCUPANT_MANIFEST" ] && command -v jq &>/dev/null; then
  occupant_name="$(jq -r '.name // empty' "$OCCUPANT_MANIFEST" 2>/dev/null || true)"
  if [ -n "$occupant_name" ] && [ "$occupant_name" != "$MARKETPLACE_NAME" ]; then
    warn "  WARNING: foreign marketplace '$occupant_name' occupies $MARKETPLACE_DIR." \
      "  super-fr owns '$MARKETPLACE_NAME' and is reclaiming this directory;" \
      "  '$occupant_name' plugins installed from here will stop resolving." \
      "  Fix on that repo's side: a marketplace name is a 1:1 namespace over one" \
      "  source repo — use 'derio-net--<its own repo>', matching its own" \
      "  .claude-plugin/marketplace.json 'name'."
  fi
fi
mkdir -p "$MARKETPLACE_DIR"
# Remove stale symlinks from older installs
if [ -L "$MARKETPLACE_DIR" ]; then
  rm "$MARKETPLACE_DIR"
  mkdir -p "$MARKETPLACE_DIR"
  echo "  Replaced stale symlink with standalone copy"
fi
# Drop any leftover .git so the cache cannot accumulate locally-modified state
# that would make a future operation refuse to update it.
if [ -e "$MARKETPLACE_DIR/.git" ]; then
  rm -rf "$MARKETPLACE_DIR/.git"
  echo "  Removed stale .git from cache (cache is ephemeral)"
fi
# Local state never ships (gh#630): coverage data, which a parallel test run
# creates and deletes mid-copy (rsync exit 23), and the devcontainer's venv.
rsync -a --delete --exclude='.git' --exclude='__pycache__' --exclude='.venv' \
  --exclude='.venv-container' --exclude='.coverage*' \
  "$PLUGIN_ROOT/" "$MARKETPLACE_DIR/"
echo "  Copied plugin into $MARKETPLACE_DIR"
# Shipped defaults (plugins/super-fr/defaults/{workflows,verifications,lenses}/,
# spec 2026-11-19-event-driven-a-la-carte R15) ride this same wholesale rsync — no
# separate cp line, unlike rules/ or the OpenCode skill mirror below, both of which
# target a destination OUTSIDE this tree. fr._shipped's marketplace fallback
# ($HOME/.claude/plugins/marketplaces/derio-net--super-fr/plugins/super-fr/
# defaults/<kind>) is exactly $MARKETPLACE_DIR/plugins/super-fr/defaults/<kind> —
# pinned by tests/integration/test_install_sh.py's TestInstallWorkflows so a
# future --exclude here can't silently unship a manifest.

# 4. Register each plugin in installed_plugins.json + sync per-plugin cache
echo ""
echo "Registering plugins..."
if command -v jq &>/dev/null && [ -f "$INSTALLED_PLUGINS" ]; then
  for plugin_name in "${PLUGIN_NAMES[@]}"; do
    plugin_src="$PLUGIN_ROOT/plugins/$plugin_name"
    CURRENT_VERSION=$(jq -r '.version' "$plugin_src/.claude-plugin/plugin.json" 2>/dev/null || echo "unknown")
    PLUGIN_CACHE="$CACHE_BASE/$plugin_name"
    CACHE_CURRENT="$PLUGIN_CACHE/current"
    mkdir -p "$PLUGIN_CACHE"

    # installPath is ONE real directory, `current`, synced in place — never a
    # symlink to a version dir (gh#938). Claude Code resolves installPath when it
    # loads the plugin and runs every hook of that session from the resolved
    # path, so with `current -> <version>` a session held <version>, and the
    # prune that kept only current + one previous deleted it under the session
    # two releases later: "Plugin directory does not exist", on every Stop,
    # PreToolUse and PostToolUse hook, the guards failing open. A path nothing
    # ever deletes cannot go missing. --delay-updates moves the changed files
    # into place together at the end, each by rename, and --delete-after drops
    # removed ones only then. --checksum, because the quick check (size and
    # mtime) skips a same-length edit made within the same second, and in
    # place a skipped file stays stale for good.
    if [ -L "$CACHE_CURRENT" ]; then
      # One-time move off the versioned layout. A session started before it
      # holds some version dir, and a dir's mtime is the SOURCE's (rsync -a),
      # not when it was installed — so restart every one's 7-day clock (below).
      for legacy in "$PLUGIN_CACHE"/*/; do
        [ -L "${legacy%/}" ] || touch "${legacy%/}"
      done
      cache_stage="$PLUGIN_CACHE/.current.new.$$"
      rm -rf "$cache_stage"
      mkdir -p "$cache_stage"
      rsync -a --exclude='__pycache__' "$plugin_src/" "$cache_stage/"
      rm "$CACHE_CURRENT"
      mv "$cache_stage" "$CACHE_CURRENT"
      echo "  Moved $plugin_name/current from a version symlink to a directory"
    else
      mkdir -p "$CACHE_CURRENT"
      rsync -a --checksum --delete-after --delay-updates --exclude='__pycache__' \
        "$plugin_src/" "$CACHE_CURRENT/"
    fi
    echo "  Synced $plugin_name v$CURRENT_VERSION to $CACHE_CURRENT"

    INSTALL_ENTRY='[{"scope":"user","installPath":"'"$CACHE_CURRENT"'","version":"'"$CURRENT_VERSION"'","installedAt":"'"$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"'","lastUpdated":"'"$(date -u +%Y-%m-%dT%H:%M:%S.000Z)"'"}]'
    jq --argjson entry "$INSTALL_ENTRY" --arg id "$plugin_name@$MARKETPLACE_NAME" \
      '.plugins[$id] = $entry' \
      "$INSTALLED_PLUGINS" > "${INSTALLED_PLUGINS}.tmp" && mv "${INSTALLED_PLUGINS}.tmp" "$INSTALLED_PLUGINS"
    echo "  Registered $plugin_name@$MARKETPLACE_NAME v$CURRENT_VERSION in installed_plugins.json"

    # Version dirs are legacy: only sessions started before the move above can
    # hold one. Remove each once it is 7 days old — no session lives that long —
    # and never sooner, whatever number of releases landed meanwhile.
    for version_dir in "$PLUGIN_CACHE"/*/; do
      vd="${version_dir%/}"
      [ "$vd" = "$CACHE_CURRENT" ] && continue
      [ -L "$vd" ] && continue
      if [ -n "$(find "$vd" -maxdepth 0 -mtime +7 2>/dev/null)" ]; then
        rm -rf "$vd"
        echo "  cleared legacy cache: $plugin_name/$(basename "$vd")"
      fi
    done
  done

  # Report — never delete — `X@derio-net--super-fr` registrations our own
  # manifest doesn't list. Ours is the only repo that can legitimately write
  # this namespace, so an unknown id here means a stale plugin name from an
  # older super-fr, or a genuine collision. Name it rather than guess: silently
  # deleting a registration is how the original bug hid for two months.
  OWNED_IDS=""
  for plugin_name in "${PLUGIN_NAMES[@]}"; do
    OWNED_IDS="$OWNED_IDS $plugin_name@$MARKETPLACE_NAME"
  done
  orphans=""
  for source_file in "$INSTALLED_PLUGINS" "$SETTINGS"; do
    [ -f "$source_file" ] || continue
    if [ "$source_file" = "$INSTALLED_PLUGINS" ]; then
      jq_path='.plugins // {}'
    else
      jq_path='.enabledPlugins // {}'
    fi
    while IFS= read -r plugin_id; do
      [ -n "$plugin_id" ] || continue
      case " $OWNED_IDS " in *" $plugin_id "*) continue ;; esac
      case " $orphans " in *" $plugin_id "*) continue ;; esac
      orphans="$orphans $plugin_id"
    done < <(jq -r "$jq_path | keys[] | select(endswith(\"@$MARKETPLACE_NAME\"))" \
               "$source_file" 2>/dev/null || true)
  done
  if [ -n "$orphans" ]; then
    orphan_lines=()
    for plugin_id in $orphans; do
      orphan_lines+=("    - $plugin_id  (not listed in super-fr's marketplace.json)")
    done
    echo "" >&2
    warn "  WARNING: orphaned plugin registration(s) in the $MARKETPLACE_NAME marketplace:" \
      "${orphan_lines[@]}" \
      "  These stay enabled but can no longer resolve. Left in place rather than" \
      "  silently deleted. Remove them with:" \
      "    jq 'del(.plugins[\"<id>\"])' ~/.claude/plugins/installed_plugins.json" \
      "    jq 'del(.enabledPlugins[\"<id>\"])' ~/.claude/settings.json"
  fi
else
  warn "  WARNING: cannot register plugins — jq or installed_plugins.json missing"
fi

# 7. Rules
echo ""
echo "Installing rules..."
mkdir -p "$RULES_DIR"
# Remove any stale versions of current rules (including symlinks) before installing fresh
for rule in "${CLAUDE_RULES[@]}"; do
  rm -f "$RULES_DIR/$rule"
  cp "$PLUGIN_ROOT/plugins/super-fr/rules/$rule" "$RULES_DIR/$rule"
  echo "  Installed $RULES_DIR/$rule"
done

# 7a. Allowlist the fr-phase-executor subagent in the org agent-worktree hook.
# fr-goal dispatches each plan phase to this narrow, serial, already-isolated
# subagent (2026-07-22 fr-goal-subagent-execution spec §B.1). Idempotent; a
# no-op when the org hook is absent (fr-goal then falls back to inline).
# The script already exits 0 when the hook is simply absent, so a non-zero exit
# here is a REAL failure (anchor drift / unwritable hook) — surface it as a
# warning instead of the misleading "not managed here", which used to mask it
# and leave every fr-goal run mysteriously degraded to inline execution.
if ! bash "$PLUGIN_ROOT/scripts/ensure-phase-executor-allowlist.sh" \
     "$CLAUDE_DIR/hooks/agent-worktree-required.sh"; then
  warn "  WARNING: could not allowlist fr-phase-executor in the agent-worktree hook" \
    "  (see the error above) — fr-goal will fall back to INLINE phase execution."
fi
# The read-only fr-spec-reviewer too (2026-09-24 spec §E, gh#593): the hook
# decides by name, not by tools, and a worktree cut from `main` cannot see the
# feature branch's spec the reviewer is dispatched to read.
if ! bash "$PLUGIN_ROOT/scripts/ensure-phase-executor-allowlist.sh" \
     "$CLAUDE_DIR/hooks/agent-worktree-required.sh" super-fr:fr-spec-reviewer; then
  warn "  WARNING: could not allowlist fr-spec-reviewer in the agent-worktree hook" \
    "  (see the error above) — fr-goal's spec-review dispatch will be blocked."
fi

# 7b. OpenCode skill + command + agent delivery — moved to after step 10 (fr CLI install)
# because it now shells out to `fr models apply`.

# 8. Remove what earlier installs wrote for the VibeKanban runner (silent when none)
cleanup_vk_residue

# 9. PostToolUse plan-validation hook
ensure_plan_hook "$SETTINGS"

# 10. fr CLI
if command -v uv &>/dev/null; then
  echo ""
  echo "Installing fr CLI globally (workspace member fr + every runner adapter)..."
  # `uv tool install --force` removes the tool env in place; on macOS that
  # rmdir intermittently fails with "Directory not empty" (ENOTEMPTY), and a
  # freshly built env can fail a one-shot `fr --version` before it quiesces.
  # Both self-heal on a retry (the operator hit fail→fail→succeed). Retry
  # rather than turn a momentary hiccup into a hard install abort; on a stuck
  # tool dir, an explicit uninstall clears the ENOTEMPTY before the next try.
  # See docs/fr/debugging/2026-07-05-install-uv-tool-flaky.md.
  fr_install_retry_sleep="${FR_INSTALL_RETRY_SLEEP:-2}"
  # That in-place rebuild must not take the `fr` on PATH with it: every
  # session's hooks and commands call it (gh#938). uv's --force deletes the
  # entry point its receipt names before it rebuilds — whatever that path
  # points at by then — and relinks it only at the end. So uv's entry point
  # lives in a private bin dir, and the PATH entry is ours: a symlink this
  # script repoints by rename, onto a copy staged aside for the rebuild and
  # back onto uv's env after it. A call sees the old, the staged or the new fr,
  # never none. (A receipt written before this change still names the PATH
  # entry, so the first install after it loses fr once, for the rebuild.)
  # Only a PATH entry that is absent or a symlink is ours to manage.
  fr_path_dir="$(uv tool dir --bin 2>/dev/null || true)"
  fr_path_link="$fr_path_dir/fr"
  # `fr-herdr` gets a second PATH entry, managed exactly like fr's (same swap through
  # the staged rebuild), and only once an env that carries it exists.
  fr_herdr_link="$fr_path_dir/fr-herdr"
  relink_herdr() {  # $1 = a tool env's bin dir
    [ -n "$fr_manage_path" ] && [ -x "$1/fr-herdr" ] || return 0
    if [ -L "$fr_herdr_link" ] || [ ! -e "$fr_herdr_link" ]; then
      atomic_symlink "$1/fr-herdr" "$fr_herdr_link"
    fi
  }
  # The dependency set this release was tested with is the workspace's uv.lock, so
  # every `uv tool install` below is constrained to it (super-fr#1508): without that,
  # fr's lower-bound requirements resolve afresh on each install, and one release
  # could install a different set on a later day. The exported file stays behind as
  # the record of what was asked for. An uv whose `tool install` takes no
  # `--constraints`, or a lock that will not export, installs unconstrained and says so.
  FR_CONSTRAINTS=()
  fr_constraints="$HOME/.local/share/fr/install-constraints.txt"
  case "$fr_uv_install_help" in
    *--constraints*)
      mkdir -p "$(dirname "$fr_constraints")"
      if (cd "$PLUGIN_ROOT" && uv export --frozen --all-packages --no-dev --no-emit-workspace \
            --no-hashes --format requirements-txt -o "$fr_constraints.tmp") >/dev/null 2>&1 \
         && grep -q '==' "$fr_constraints.tmp"; then
        mv "$fr_constraints.tmp" "$fr_constraints"
        FR_CONSTRAINTS=(--constraints "$fr_constraints")
        echo "  fr's dependencies constrained to the release's uv.lock ($(grep -c '==' "$fr_constraints") pins, recorded in $fr_constraints)"
      fi
      rm -f "$fr_constraints.tmp"
      ;;
  esac
  if [ "${#FR_CONSTRAINTS[@]}" -eq 0 ]; then
    warn "  WARNING: fr's dependencies are not constrained to the release's uv.lock (uv could not export it, or its \`tool install\` takes no --constraints)"
  fi
  fr_uv_bin="$HOME/.local/share/fr/uv-bin"
  fr_stage_root="$HOME/.cache/fr/install-stage"
  fr_stage=""
  fr_manage_path=""
  if [ -n "$fr_path_dir" ] && { [ -L "$fr_path_link" ] || [ ! -e "$fr_path_link" ]; }; then
    fr_manage_path=1
    mkdir -p "$fr_uv_bin"
  fi
  if [ -n "$fr_manage_path" ] && [ -e "$fr_path_link" ]; then
    fr_stage="$fr_stage_root/$$.$(date +%s)"
    rm -rf "$fr_stage"
    mkdir -p "$fr_stage"
    if UV_TOOL_DIR="$fr_stage/tools" UV_TOOL_BIN_DIR="$fr_stage/bin" \
         uv tool install --force "${FR_RUNNER_WITH[@]}" ${FR_EXECUTABLES_FROM[@]+"${FR_EXECUTABLES_FROM[@]}"} \
         ${FR_CONSTRAINTS[@]+"${FR_CONSTRAINTS[@]}"} "$PLUGIN_ROOT/packages/fr" >/dev/null 2>&1 \
       && { "$fr_stage/tools/fr/bin/fr" --version >/dev/null 2>&1 \
            || { sleep "$fr_install_retry_sleep"; "$fr_stage/tools/fr/bin/fr" --version >/dev/null 2>&1; }; }; then
      atomic_symlink "$fr_stage/tools/fr/bin/fr" "$fr_path_link"
      relink_herdr "$fr_stage/tools/fr/bin"
      echo "  fr on PATH points at a staged copy while the tool env is rebuilt"
      # Let an fr that started on the old env just before the swap finish
      # loading it before that env is deleted.
      sleep "${FR_INSTALL_DRAIN_SECONDS:-2}"
    else
      warn "  WARNING: could not stage fr aside; rebuilding it in place"
      rm -rf "$fr_stage"
      fr_stage=""
    fi
  fi
  fr_install_bin="$fr_path_dir"
  [ -z "$fr_manage_path" ] || fr_install_bin="$fr_uv_bin"
  fr_installed=""
  for attempt in 1 2 3; do
    # Pipeline lives in the `if` condition so a `uv` failure (propagated by
    # `pipefail` through `sed`) is caught here instead of tripping `set -e`.
    if UV_TOOL_BIN_DIR="$fr_install_bin" uv tool install --force \
      "${FR_RUNNER_WITH[@]}" ${FR_EXECUTABLES_FROM[@]+"${FR_EXECUTABLES_FROM[@]}"} \
      ${FR_CONSTRAINTS[@]+"${FR_CONSTRAINTS[@]}"} "$PLUGIN_ROOT/packages/fr" 2>&1 | sed 's/^/  /'; then
      fr_installed=1
      break
    fi
    if [ "$attempt" -lt 3 ]; then
      echo "  uv tool install attempt $attempt failed; clearing tool env and retrying..." >&2
      uv tool uninstall fr >/dev/null 2>&1 || true
      rm -rf "$(uv tool dir 2>/dev/null)/fr" 2>/dev/null || true
      # An old receipt's uninstall takes the PATH entry with it; keep fr
      # runnable meanwhile.
      if [ -n "$fr_stage" ]; then
        atomic_symlink "$fr_stage/tools/fr/bin/fr" "$fr_path_link"
        relink_herdr "$fr_stage/tools/fr/bin"
      fi
      sleep "$fr_install_retry_sleep"
    fi
  done
  if [ -z "$fr_installed" ]; then
    echo "  ERROR: uv tool install failed after 3 attempts" >&2
    exit 1
  fi
  # Smoke check — a tool env without a working entry point must fail loud,
  # but give a just-installed env a couple of beats to quiesce first.
  fr_bin="$(uv tool dir 2>/dev/null)/fr/bin/fr"
  if [ -x "$fr_bin" ]; then
    fr_runs=""
    for _ in 1 2 3; do
      if "$fr_bin" --version >/dev/null 2>&1; then
        fr_runs=1
        break
      fi
      sleep "$fr_install_retry_sleep"
    done
    if [ -z "$fr_runs" ]; then
      echo "  ERROR: fr CLI installed but does not run" >&2
      exit 1
    fi
    # Back onto uv's own env. This install's stage is NOT removed now: an fr
    # started on it moments ago is still loading from it. It goes at the end of
    # the next install, as older stages go now — never one the PATH entry still
    # names (an install that failed above leaves fr on its stage).
    if [ -n "$fr_manage_path" ] && { [ -L "$fr_path_link" ] || [ ! -e "$fr_path_link" ]; }; then
      mkdir -p "$(dirname "$fr_path_link")"
      atomic_symlink "$fr_bin" "$fr_path_link"
      relink_herdr "$(dirname "$fr_bin")"
      for old_stage in "$fr_stage_root"/*/; do
        old_stage="${old_stage%/}"
        [ -d "$old_stage" ] && [ "$old_stage" != "$fr_stage" ] || continue
        case "$(readlink "$fr_path_link")" in "$old_stage"/*) continue ;; esac
        case "$(readlink "$fr_herdr_link" 2>/dev/null)" in "$old_stage"/*) continue ;; esac
        rm -rf "$old_stage"
      done
    fi
  else
    warn "  WARNING: fr entry point not found at $fr_bin (uv stub or unusual layout?)"
  fi
else
  echo ""
  warn "  WARNING: uv not found — install fr CLI manually:" \
    "    uv tool install $PLUGIN_ROOT/packages/fr"
fi

# 7b. OpenCode skill + command + agent delivery — opt-in only (OpenCode has no
# plugin/marketplace concept; it discovers plain SKILL.md files and
# commands/<name>.md files from its own global dirs, and agents from .opencode/agent/).
# Gate on an explicit opt-in or evidence the operator already uses OpenCode,
# so installs on machines without it stay untouched.
# Runs AFTER the fr CLI install above so `fr models apply` is on PATH.
if [ "${OPENCODE_SKILLS_INSTALL:-}" = "1" ] || [ -d "$HOME/.config/opencode" ]; then
  echo ""
  echo "Installing skills for OpenCode ($OPENCODE_SKILLS_DIR)..."
  mkdir -p "$OPENCODE_SKILLS_DIR"
  for skill_dir in "$PLUGIN_ROOT"/plugins/super-fr/skills/*/; do
    skill="$(basename "$skill_dir")"
    mkdir -p "$OPENCODE_SKILLS_DIR/$skill"
    cp "$skill_dir/SKILL.md" "$OPENCODE_SKILLS_DIR/$skill/SKILL.md"
    echo "  Installed $OPENCODE_SKILLS_DIR/$skill/SKILL.md"
  done
  echo ""
  echo "Installing OpenCode slash commands ($OPENCODE_COMMANDS_DIR)..."
  mkdir -p "$OPENCODE_COMMANDS_DIR"
  for skill_dir in "$PLUGIN_ROOT"/plugins/super-fr/skills/*/; do
    skill="$(basename "$skill_dir")"
    # Copies from the repo's own already-synced, CI-guarded .opencode/commands/
    # mirror (scripts/sync-opencode.py) rather than regenerating — install.sh
    # stays bash+jq only, no Python/yaml dependency added here.
    cp "$PLUGIN_ROOT/.opencode/commands/$skill.md" "$OPENCODE_COMMANDS_DIR/$skill.md"
    echo "  Installed $OPENCODE_COMMANDS_DIR/$skill.md"
  done
  echo ""
  echo "Installing OpenCode agents ($OPENCODE_AGENTS_DIR)..."
  mkdir -p "$OPENCODE_AGENTS_DIR"
  for agent in "${RETIRED_OPENCODE_AGENTS[@]}"; do
    if [ -f "$OPENCODE_AGENTS_DIR/$agent" ]; then
      rm -f "$OPENCODE_AGENTS_DIR/$agent"
      echo "  Removed retired $OPENCODE_AGENTS_DIR/$agent"
    fi
  done
  for agent_file in "$PLUGIN_ROOT"/.opencode/agent/*.md; do
    agent="$(basename "$agent_file")"
    cp "$agent_file" "$OPENCODE_AGENTS_DIR/$agent"
    echo "  Installed $OPENCODE_AGENTS_DIR/$agent"
  done
  # Resolve tier bindings into the files just copied — the single materialiser
  # `fr.opencode_agents.materialize_agents` also used by `fr models set`
  # (spec 2026-09-20-opencode-tier-binding-reaches-dispatch §3.A), reached
  # through the one shell-callable entry point install.sh (bash, no Python
  # import) can use. A failure never fails the install, but it is never
  # silent either (spec 2026-11-28-batch-silent-failures R1): an unbound tier
  # exits 0 (the file keeps no `model:` and inherits), so a non-zero exit is a
  # real refusal (the CLI-entry migration gate's exit 2, a hand-edited agent
  # file) and is recorded as a warning, repeated in the closing summary.
  if ! command -v fr &>/dev/null; then
    warn "WARNING: tier models not applied: fr is not on PATH"
  else
    apply_rc=0
    fr models apply --harness opencode 2>"$FR_INSTALL_STDERR" || apply_rc=$?
    if [ "$apply_rc" -ne 0 ]; then
      apply_lines=()
      while IFS= read -r l; do apply_lines+=("    $l"); done < <(head -n 12 "$FR_INSTALL_STDERR")
      apply_total="$(wc -l < "$FR_INSTALL_STDERR" | tr -d ' ')"
      if [ "$apply_total" -gt 12 ]; then
        apply_lines+=("    … $((apply_total - 12)) more lines")
      fi
      warn "WARNING: tier models not applied (fr models apply exit $apply_rc):" \
        ${apply_lines[@]+"${apply_lines[@]}"} \
        "  fix what fr names above, then run: fr models apply --harness opencode"
    elif [ -s "$FR_INSTALL_STDERR" ]; then
      # A notice fr prints on a successful run still reaches the operator.
      cat "$FR_INSTALL_STDERR" >&2
    fi
  fi
  # The plugin behind OpenCode's edit gate and idle adapter (gh#563). Without
  # this step `fr harness parity` credits both to OpenCode users who never
  # received them. A failure here fails the install: an OpenCode user
  # without the gate is exactly the silent state this step exists to end.
  # The delivery script refuses (an unparsable cli.json, a missing or malformed
  # rule name) before it writes a
  # byte, so a failure here leaves no partial plugin behind; the message
  # below names what to fix.
  echo ""
  echo "Installing fr-opencode-plugin ($OPENCODE_PLUGINS_DIR)..."
  if ! FR_OPENCODE_RULES="${CLAUDE_RULES[*]}" bash "$PLUGIN_ROOT/scripts/deliver-opencode-plugin.sh" install "$OPENCODE_PLUGINS_DIR"; then
    echo "ERROR: fr-opencode-plugin was NOT installed (nothing was written); see the message above," >&2
    echo "       fix what that message names (cli.json, a missing rule file, or a missing committed" >&2
    echo "       bundle) and re-run install.sh. The install needs no bun: it copies the committed build." >&2
    exit 1
  fi
  echo "  Installed $OPENCODE_PLUGINS_DIR/fr-opencode-plugin/ (server plugin + tui/ status line)"
  echo "  Listed it in $HOME/.config/opencode/cli.json's plugins (the status line)"
else
  echo ""
  echo "Skipping OpenCode skill/command/agent delivery (no ~/.config/opencode found; set"
  echo "OPENCODE_SKILLS_INSTALL=1 to force)."
fi

# 10a. omp delivery (spec 2026-12-15-omp-harness R19) — only when `omp` is on PATH.
# omp reads the super-fr plugin (skills, rules, agents and hooks/pre/fr-omp.js) from its own
# copy of the marketplace made above, at a path that never changes (spec
# 2027-01-omp-plugin-recovery R1-R4), so this builds that copy, registers it and installs or
# upgrades the plugin. Nothing here lists, inspects or messages a running omp session. No rules
# file is written into omp (omp-h3: the extension injects them). With herdr on PATH too, herdr's
# own omp integration is what lets fr read an omp pane. A failure here warns and never fails the
# Claude Code install.
if command -v omp >/dev/null 2>&1; then
  echo ""
  echo "Installing super-fr for omp ($MARKETPLACE_NAME)..."
  # omp exits 0 on a refused marketplace add or plugin install (omp-h38), so each step is
  # confirmed by listing again: an exact marketplace name, and the plugin id as a JSON value.
  omp_has_marketplace() {
    omp plugin marketplace list </dev/null 2>/dev/null | grep -Eq -- "(^|[[:space:]])$MARKETPLACE_NAME([[:space:]]|\$)"
  }
  omp_has_plugin() {
    omp plugin list --json </dev/null 2>/dev/null | grep -Eq -- "\"$OMP_PLUGIN_ID\""
  }
  # The version of each entry omp has installed for our plugin, one per line; nothing when it has
  # none or cannot say.
  omp_installed_versions() {
    omp plugin list --json </dev/null 2>/dev/null |
      jq -r --arg id "$OMP_PLUGIN_ID" \
        '.marketplace[]? | select(.id == $id) | .entries[]?.version // empty' 2>/dev/null || true
  }
  # The directory omp lists our marketplace at (`  <name>  <source>`), or nothing.
  omp_marketplace_source() {
    local listed name source
    listed="$(omp plugin marketplace list </dev/null 2>/dev/null)" || listed=""
    while read -r name source; do
      if [ "$name" = "$MARKETPLACE_NAME" ]; then
        printf '%s\n' "$source"
        return 0
      fi
    done <<<"$listed"
  }
  # Builds the copy from the marketplace clone, in a staging directory moved into place whole, so
  # omp never reads a half-written copy and the copy holds no file the new source lacks. The
  # install lock makes the two fixed names safe, and the next install or uninstall clears what an
  # interrupted one left. Only super-fr is in the catalog; super-fr-dispatch is Claude Code's.
  omp_build_copy() {
    local stage="$OMP_MARKETPLACE_DIR.new" old="$OMP_MARKETPLACE_DIR.old" plugin release
    plugin="$stage/plugins/super-fr"
    release="$(jq -r '.version' "$MARKETPLACE_DIR/plugins/super-fr/.claude-plugin/plugin.json")" || return 1
    rm -rf "$stage" "$old"
    mkdir -p "$plugin" "$stage/.claude-plugin" &&
      rsync -a "$MARKETPLACE_DIR/plugins/super-fr/" "$plugin/" &&
      jq '.plugins |= map(select(.name == "super-fr") | .version = "current")' \
        "$MARKETPLACE_DIR/.claude-plugin/marketplace.json" >"$stage/.claude-plugin/marketplace.json" &&
      jq '.version = "current"' "$MARKETPLACE_DIR/plugins/super-fr/.claude-plugin/plugin.json" \
        >"$plugin/.claude-plugin/plugin.json" &&
      printf '%s\n' "$release" >"$plugin/hooks/VERSION" || {
      rm -rf "$stage"
      return 1
    }
    if [ -e "$OMP_MARKETPLACE_DIR" ]; then mv "$OMP_MARKETPLACE_DIR" "$old" || return 1; fi
    mv "$stage" "$OMP_MARKETPLACE_DIR" || {
      if [ -e "$old" ]; then mv "$old" "$OMP_MARKETPLACE_DIR"; fi
      rm -rf "$stage"
      return 1
    }
    rm -rf "$old"
    echo "  Built omp's copy of super-fr $release in $OMP_MARKETPLACE_DIR (version current)"
  }
  # Registers the copy, given the directory our marketplace is registered at now (or nothing),
  # and installs or upgrades the plugin from it. omp refuses to add a marketplace over an existing
  # name, so one registered at another directory (the versioned install before the copy) is
  # removed and added again: the one-time move.
  omp_register_copy() {
    local source="$1"
    if [ -z "$source" ]; then
      omp plugin marketplace add "$OMP_MARKETPLACE_DIR" </dev/null || warn "  WARNING: omp could not add marketplace $OMP_MARKETPLACE_DIR"
    elif [ "$source" -ef "$OMP_MARKETPLACE_DIR" ]; then # one directory, however each is spelled
      omp plugin marketplace update "$MARKETPLACE_NAME" </dev/null || warn "  WARNING: omp could not update marketplace $MARKETPLACE_NAME"
    else
      # The source is not printed: omp lists a Git URL with the login it holds.
      echo "  Moving omp's $MARKETPLACE_NAME to $OMP_MARKETPLACE_DIR"
      omp plugin marketplace remove "$MARKETPLACE_NAME" </dev/null || warn "  WARNING: omp could not remove marketplace $MARKETPLACE_NAME from its old source"
      omp plugin marketplace add "$OMP_MARKETPLACE_DIR" </dev/null || warn "  WARNING: omp could not add marketplace $OMP_MARKETPLACE_DIR"
    fi
    omp_has_marketplace || warn "  WARNING: omp does not list marketplace $MARKETPLACE_NAME after the add/update"
    # Only from the copy: an upgrade from the old source would put one versioned directory in the
    # place of another, under open sessions. The next install tries the move again.
    # `omp plugin upgrade [TARGETS...]` takes plugin names; naming ours keeps other plugins alone.
    if [ ! "$(omp_marketplace_source)" -ef "$OMP_MARKETPLACE_DIR" ]; then
      warn "  WARNING: omp does not have $MARKETPLACE_NAME at $OMP_MARKETPLACE_DIR, so $OMP_PLUGIN_ID was not upgraded in omp; run this installer again"
    elif omp_has_plugin; then
      omp plugin upgrade "$OMP_PLUGIN_ID" </dev/null || warn "  WARNING: omp could not upgrade $OMP_PLUGIN_ID"
    else
      omp plugin install "$OMP_PLUGIN_ID" </dev/null || warn "  WARNING: omp could not install $OMP_PLUGIN_ID"
    fi
    omp_has_plugin || warn "  WARNING: omp does not list plugin $OMP_PLUGIN_ID after the install/upgrade"
  }
  # What an omp session that was open during the move does (R3): the move deleted the directory
  # it started with, so each dispatch of an fr agent fails with `Unknown agent` until it recovers.
  omp_recovery_message() {
    echo ""
    echo "  omp sessions that were open during this install started on the old plugin directory,"
    echo "  which omp has removed: dispatches of fr's agents fail there with Unknown agent. In each:"
    echo "    1. type /reload keep: the session loads fr's extension, agents, skills and rules from"
    echo "       the new directory and keeps its conversation. The old extension drops the session's"
    echo "       fr workspace binding on this one reload: afterwards have the session run"
    echo "       fr isolation up --branch <its branch>, which binds it again;"
    echo "    2. or, with no operator there, the agent reads skill://fr-goal and repeats the failed"
    echo "       dispatch (safe: nothing ran). Its subagents then run without fr's rules until the"
    echo "       session is reloaded with /reload keep."
    echo "  Later upgrades keep the directory, so open sessions need neither."
  }
  if omp_build_copy; then
    omp_before="$(omp_installed_versions)"
    omp_register_copy "$(omp_marketplace_source)"
    omp_after="$(omp_installed_versions)"
    # The message belongs to the one install that replaces a versioned directory with `current`,
    # which is when open sessions lose theirs. While any step of the move fails, omp still has the
    # versioned directory; the install that finishes the move prints it.
    if grep -qvx current <<<"${omp_before:-current}" && [ -n "$omp_after" ] &&
      ! grep -qvx current <<<"$omp_after"; then
      omp_recovery_message
    fi
  else
    warn "  WARNING: could not build omp's copy of the plugin in $OMP_MARKETPLACE_DIR; omp was left as it was"
  fi
  if command -v herdr >/dev/null 2>&1; then
    omp_herdr_was_absent=0
    if herdr integration status </dev/null 2>/dev/null | grep -q '^omp: not installed'; then
      omp_herdr_was_absent=1
    fi
    if herdr integration install omp </dev/null; then
      if [ "$omp_herdr_was_absent" = 1 ]; then
        mkdir -p "$(dirname "$OMP_HERDR_MARKER")"
        : >"$OMP_HERDR_MARKER"
      fi
    else
      warn "  WARNING: herdr could not install its omp integration (run: herdr integration install omp)"
    fi
  fi
else
  echo ""
  echo "Skipping omp delivery (omp not on PATH)."
fi

# 10b. Hermes Agent delivery — opt-in only (Hermes discovers skills from
# ~/.hermes/skills/ and loads its own config.yaml + SOUL.md). Gated like
# OpenCode. The invasive, reversible mutations (config.yaml hooks merge,
# shell-hooks allowlist, SOUL.md managed block, hook-tree copy) are delegated to
# the tested `fr hermes install` subcommand, so install.sh stays bash+jq only.
# Runs AFTER the fr CLI install above so `fr` is on PATH.
if [ "${HERMES_SKILLS_INSTALL:-}" = "1" ] || [ -d "$HERMES_HOME" ]; then
  echo ""
  echo "Installing skills for Hermes Agent ($HERMES_HOME/skills/fr)..."
  mkdir -p "$HERMES_HOME/skills/fr"
  for skill_dir in "$PLUGIN_ROOT"/.hermes/skills/fr/*/; do
    skill="$(basename "$skill_dir")"
    mkdir -p "$HERMES_HOME/skills/fr/$skill"
    cp "$skill_dir/SKILL.md" "$HERMES_HOME/skills/fr/$skill/SKILL.md"
    echo "  Installed $HERMES_HOME/skills/fr/$skill/SKILL.md"
  done
  if command -v fr &>/dev/null; then
    echo "Wiring Hermes hooks + rules (fr hermes install)..."
    if fr hermes install --source "$PLUGIN_ROOT" --home "$HERMES_HOME"; then
      echo "  Wired Hermes hooks + SOUL.md rules block"
    else
      warn "  WARNING: fr hermes install failed — hooks/rules not wired"
    fi
  else
    warn "  WARNING: fr not on PATH — skipping fr hermes install (hooks/rules not wired)"
  fi
else
  echo ""
  echo "Skipping Hermes Agent delivery (no ~/.hermes found; set"
  echo "HERMES_SKILLS_INSTALL=1 to force)."
fi

# 11. devcontainer CLI (fr-isolation dependency)
# `fr isolation up` shells out to `devcontainer` unconditionally; without it,
# the failure mode is a bare "command not found" deep inside isolation code,
# not a clear preflight message. Best-effort only (not a hard preflight
# requirement above): plenty of installs never touch fr isolation, and
# forcing an npm-global install on every operator would be too heavy-handed.
if command -v devcontainer &>/dev/null; then
  echo ""
  echo "  OK: devcontainer CLI already installed ($(devcontainer --version 2>/dev/null || echo present))"
elif command -v npm &>/dev/null; then
  # A pinned version, not whatever npm calls latest today (super-fr#1508). Move it
  # deliberately, after `fr isolation up` has run on the new one.
  fr_devcontainer_cli="@devcontainers/cli@${FR_DEVCONTAINER_CLI_VERSION:-0.87.0}"
  echo ""
  echo "Installing devcontainer CLI (npm -g $fr_devcontainer_cli, needed by fr isolation up)..."
  if npm install -g "$fr_devcontainer_cli" >/dev/null 2>&1; then
    echo "  Installed devcontainer CLI"
  else
    warn "  WARNING: npm install -g $fr_devcontainer_cli failed — install manually if you plan to use fr isolation"
  fi
else
  echo ""
  warn "  WARNING: devcontainer CLI not found and npm not available — 'fr isolation up' will fail until" \
    "  you install it manually: npm install -g @devcontainers/cli"
fi

echo ""
echo "Installation complete. Restart Claude Code to pick up plugin changes."
echo ""
echo "Verify with:"
echo "  cat ~/.claude/rules/fr-plan-override.md"
echo "  fr --version"
echo ""
# The closing block (spec 2026-11-28-batch-silent-failures R2): which fr this
# install left on PATH, then every warning again, so none scrolls away.
if ! command -v fr &>/dev/null; then
  echo "fr: not on PATH"
  warn "WARNING: fr is not on PATH after the install; open a new shell, or install it as the warnings above say"
else
  fr_version_rc=0
  fr_version_out="$(fr --version 2>"$FR_INSTALL_STDERR")" || fr_version_rc=$?
  if [ "$fr_version_rc" -eq 0 ]; then
    echo "fr version: $fr_version_out"
  else
    echo "fr version: unknown (fr --version failed, exit $fr_version_rc)"
    # Its own stderr is usually the reason (an identity or migration refusal): keep it.
    fr_version_lines=()
    while IFS= read -r l; do fr_version_lines+=("    $l"); done < <(head -n 12 "$FR_INSTALL_STDERR")
    warn "WARNING: fr --version failed (exit $fr_version_rc):" \
      ${fr_version_lines[@]+"${fr_version_lines[@]}"}
  fi
fi
if [ -s "$FR_INSTALL_WARNINGS" ]; then
  print_warnings
else
  echo "No warnings."
fi
