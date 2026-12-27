#!/usr/bin/env bash
# The approval guard (spec 2026-12-batch-only-operator-approves R9): a session that works on an
# fr run is refused a `gh` command that merges a PR, marks one ready, adds an approval or a pass
# label, or removes a gate's label; a session that does not may run it. In a scratch HOME, with a
# real fr-enabled repo and an fr workspace of it (a linked worktree with its marker):
#
#   1. Claude Code: the plugin's fr-approval-guard.sh, fed the PreToolUse payload Claude Code
#      sends, denies a session bound to the workspace and one with a live pipeline sentinel, and
#      allows a session with neither, a read, and fr's own command;
#   2. Hermes: the candidate's `fr hermes install` delivers and registers the guard; fed the
#      pre_tool_call payload, it blocks the command inside the workspace (also after a leading
#      `cd`) and allows it outside any checkout;
#   3. OpenCode and omp: the bundle scripts/deliver-opencode-plugin.sh delivers
#      refuses a bound session's shell call and allows another's; the omp bundle the plugin
#      ships (plugins/super-fr/hooks/pre/fr-omp.js, the file omp installs) blocks a bound
#      session's bash call, allows another's, and leaves the operator's own `!` command alone.
#
# Part 3 needs `bun`. Without it the script exits 3 (not run) once parts 1 and 2 passed, which
# tests/integration/test_scenarios.py reports as a skip, never a pass; CI's bun job
# (`opencode-plugin-test`) sets FR_REQUIRE_BUN=1, where that is a failure.
#
# Nothing reaches a forge: no hook asks one, and no command is run.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
repo="$(cd "$here/../.." && pwd)"
hooks="$repo/plugins/super-fr/hooks"

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home" FR_SENTINEL_DIR="$world/sentinels"
unset FR_SESSIONS_DIR
mkdir -p "$HOME" "$FR_SENTINEL_DIR" "$HOME/.cache/fr/sessions"

base="$world/base"
mkdir -p "$base/$ART/plans"
: >"$base/$ART/plans/.keep"
git -C "$world" init -q -b main base || fail "base repo"
git -C "$base" add -A && git -C "$base" commit -qm init || fail "base commit"
ws="$HOME/.cache/fr/worktrees/base/feat"
mkdir -p "$(dirname "$ws")"
git -C "$base" worktree add -q -b feat "$ws" || fail "workspace"
ws="$(cd "$ws" && pwd -P)"
printf '{"toplevel": "%s", "mode": "worktree", "branch": "feat"}' "$ws" >"$ws/.fr-isolation"
outside="$world/outside"
mkdir -p "$outside"

bind() { printf '{"session_id": "%s", "worktree": "%s"}' "$1" "$ws" >"$HOME/.cache/fr/sessions/$1.json"; }
bind s-bound
printf '{"repo_root": "%s", "skill": "fr-goal"}' "$base" >"$FR_SENTINEL_DIR/s-armed.json"

# --- 1. Claude Code ---------------------------------------------------------------------
claude() { # <session> <command>
  printf '{"session_id": "%s", "cwd": "%s", "hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "%s"}}' \
    "$1" "$outside" "$2" | bash "$hooks/fr-approval-guard.sh" 2>&1
}
out="$(claude s-bound 'gh pr merge 5')"
expect_grep '"permissionDecision": *"deny"' "$out" "Claude Code: a bound session is refused a merge"
expect_grep "this session works on an fr run \\(bound to workspace $ws;" "$out" "the refusal names the workspace"
expect_grep 'the operator' "$out" "and whose step it is"
out="$(claude s-armed 'gh pr edit 5 --add-label approved-fr')"
expect_grep '"deny"' "$out" "Claude Code: a session with a live pipeline is refused an approval label"
out="$(claude s-free 'gh pr merge 5')"
[ -z "$out" ] || fail "Claude Code: a session on no run was refused: $out"
for allowed in 'gh pr view 5' 'fr triage batch merge b1' 'gh pr ready 5 --undo'; do
  out="$(claude s-bound "$allowed")"
  [ -z "$out" ] || fail "Claude Code: \`$allowed\` was refused in a session on a run: $out"
done

# --- 2. Hermes --------------------------------------------------------------------------
hh="$world/hermes"
run_fr out hermes install --source "$repo" --home "$hh"
require_exit 0 "$out"
guard="$(find "$hh" -path '*/hermes/fr-approval-guard.sh' | head -n 1)"
[ -n "$guard" ] || fail "fr hermes install delivered no hermes/fr-approval-guard.sh: $out"
grep -q "$guard" "$hh/config.yaml" || fail "the Hermes config does not register $guard"
hermes() { # <cwd> <command>
  printf '{"tool_name": "terminal", "tool_input": {"command": "%s"}, "cwd": "%s"}' "$2" "$1" | bash "$guard" 2>&1
}
out="$(hermes "$ws" 'gh pr ready 5')"
expect_grep '"decision":"block"' "$out" "Hermes: a command inside the workspace is refused"
expect_grep "workspace $ws" "$out" "the refusal names the workspace"
out="$(hermes "$outside" "cd $ws && gh pr merge 5")"
expect_grep '"block"' "$out" "Hermes: a leading cd into the workspace is refused"
out="$(hermes "$outside" 'gh pr merge 5')"
[ -z "$out" ] || fail "Hermes: a command outside any checkout was refused: $out"

# --- 3. OpenCode and omp -----------------------------------------------------------------
if ! command -v bun >/dev/null 2>&1; then
  echo "not run: approval-shell-guard needs \`bun\` on PATH for its OpenCode and omp part"
  exit 3
fi
plugins="$world/config/opencode/plugins"
mkdir -p "$(dirname "$plugins")"
out="$(bash "$repo/scripts/deliver-opencode-plugin.sh" install "$plugins" 2>&1)" || fail "OpenCode delivery: $out"
opencode() { (cd "$repo" && bun run tests/scenarios/_opencode_shell.ts "$plugins/fr-opencode-plugin/index.js" "$1" "$outside" "$2" 2>&1); }
out="$(opencode s-bound 'gh pr merge 5')"
expect_grep "^refused: fr-approval-guard: .*workspace $ws" "$out" "OpenCode: a bound session is refused"
out="$(opencode s-free 'gh pr merge 5')"
expect_grep '^allowed$' "$out" "OpenCode: a session on no run may merge"

bundle="$hooks/pre/fr-omp.js"
printf '{"toolName": "bash", "toolCallId": "t", "input": {"command": "gh pr merge 5"}}' >"$world/bash.json"
printf '{"command": "gh pr merge 5", "cwd": "%s"}' "$outside" >"$world/user_bash.json"
omp() { (cd "$repo" && bun run packages/fr-omp-extension/test/drive.ts "$bundle" "$1" "$2" "$outside" "$3" main 2>&1); }
out="$(omp tool_call "$world/bash.json" s-bound)"
expect_grep '"block":true' "$out" "omp: a bound session's bash call is blocked"
expect_grep 'fr-approval-guard' "$out" "by the approval guard"
out="$(omp tool_call "$world/bash.json" s-free)"
refuse_grep '"block"' "$out" "omp: a session on no run may merge"
out="$(omp user_bash "$world/user_bash.json" s-bound)"
expect_grep '^null$' "$out" "omp: the operator's own ! command is never refused"

echo "ok: approval-shell-guard"
