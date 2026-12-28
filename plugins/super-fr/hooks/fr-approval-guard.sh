#!/bin/bash
# PreToolUse(Bash) hook (spec 2026-12-batch-only-operator-approves R9): a session that works on
# an fr run may not merge a PR, mark one ready, add `approved-fr`, `preapproved-fr` or a gate's
# pass label, or remove a gate's label through `gh`. Those are the operator's, or a session's
# outside the run: any other session runs them, so an orchestrator merges when the operator asks.
#
# A session works on a run while it is bound to an fr workspace that still exists, holds a live
# pipeline sentinel, or sits in a valid fr workspace (a worker resumed under a new id is bound only
# after its next `fr` command). A subagent carries its session's id, so it counts as that session. What the
# command runs is lib/fr-approval-command.sh's answer; fr's own commands, reading a PR, removing
# `approved-fr` and `gh pr ready --undo` are never refused.
#
# Fail-open on everything it cannot read (no jq, a bad payload, unreadable state): the guard is
# for a session fr knows is on a run. A guard against habit, not a boundary: a script file or
# another program can still call the forge.

set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=lib/fr-isolation-decision.sh
. "$SCRIPT_DIR/lib/fr-isolation-decision.sh"
# shellcheck source=lib/fr-approval-command.sh
. "$SCRIPT_DIR/lib/fr-approval-command.sh"
# A Cloud worker's checkout adopted with a worker grant is a workspace here, so a session in
# one works on a run (the library resets this on load; only an entry script chooses).
# shellcheck disable=SC2034  # read by the sourced library
FR_GRANTS_ACCEPTED=1

input=$(cat)

fr_jq_resolve || exit 0

tool_name=$(printf '%s' "$input" | fr_jq -r '.tool_name // empty' 2>/dev/null) || exit 0
[ "$tool_name" = "Bash" ] || exit 0

command=$(printf '%s' "$input" | fr_jq -r '.tool_input.command // empty' 2>/dev/null) || exit 0
matched=$(fr_approval_match "$command") || exit 0

session_id=$(printf '%s' "$input" | fr_jq -r '.session_id // empty' 2>/dev/null) || exit 0
cwd=$(printf '%s' "$input" | fr_jq -r '.cwd // empty' 2>/dev/null) || cwd=""
why=$(fr_approval_run_workspace "$session_id" "$cwd") || exit 0

fr_jq -n --arg reason "$(fr_approval_refusal "$matched" "$why")" \
  '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $reason}}'
exit 0
