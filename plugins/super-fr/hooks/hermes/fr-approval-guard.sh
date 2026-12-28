#!/bin/bash
# Hermes Agent pre_tool_call hook (terminal|execute_code), the sibling of fr-approval-guard.sh
# (spec 2026-12-batch-only-operator-approves R9): a command that merges a PR, marks one ready,
# adds `approved-fr`, `preapproved-fr` or a gate's pass label, or removes a gate's label through
# `gh` is refused when the payload's directory, or the target of a `cd` that leads any line of the
# command, lies in an fr workspace (a valid `.fr-isolation` marker). Hermes records no pipeline or
# binding per session, so where the command runs is what tells a session on a run. Run from
# outside any checkout, the command passes: that is how an orchestrator merges when the operator
# asks, since hermes/fr-isolation-guard.sh refuses `gh pr merge` in an fr base clone.
#
# A broken hook (no library, no JSON parser, a payload that is not JSON) refuses, as the other
# Hermes hooks do. Everything about the context it cannot read (no git) allows.

set -eu

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
LIB="$SCRIPT_DIR/../lib/fr-isolation-decision.sh"
APPROVAL_LIB="$SCRIPT_DIR/../lib/fr-approval-command.sh"

# Deny output must not itself need a JSON encoder: escape with sed (always on
# the base PATH) and keep every reason a single line.
json_escape() { printf '%s' "$1" | sed -e 's/\\/\\\\/g' -e 's/"/\\"/g' | tr -d '\n\r'; }
emit_block() { printf '{"decision":"block","reason":"%s"}\n' "$(json_escape "$1")"; }

if [ ! -r "$LIB" ] || [ ! -r "$APPROVAL_LIB" ]; then
  emit_block 'Approval guard unavailable: a shared library is missing, so a merge or an approval label cannot be detected. Refusing the call until the hook install is repaired.'
  exit 0
fi
# shellcheck source=../lib/fr-isolation-decision.sh
. "$LIB"
# shellcheck source=../lib/fr-approval-command.sh
. "$APPROVAL_LIB"
# Hermes refuses a Cloud worker's granted checkout (spec 2026-12-batch-cloud-worker-adoption
# R11): stated here, as every hook that judges a marker states it.
# shellcheck disable=SC2034  # read by the sourced library
FR_GRANTS_ACCEPTED=0

if ! fr_json_resolve; then
  emit_block 'Approval guard unavailable: no JSON parser (python3 or jq) could be resolved, so the tool payload cannot be read. Refusing the call until the dependency is restored.'
  exit 0
fi

input=$(cat)

tool_name=$(printf '%s' "$input" | fr_json_field tool_name) || tool_name='__HOOK_PARSE_ERROR__'
if [ "$tool_name" = "__HOOK_PARSE_ERROR__" ]; then
  emit_block 'Approval guard: the pre_tool_call payload is not valid JSON, so a merge or an approval label cannot be detected. Refusing the call.'
  exit 0
fi

case "$tool_name" in
  terminal | execute_code) ;;
  *) exit 0 ;;
esac

command=$(printf '%s' "$input" | fr_json_field tool_input.command) || command='__HOOK_PARSE_ERROR__'
cwd=$(printf '%s' "$input" | fr_json_field cwd) || cwd='__HOOK_PARSE_ERROR__'
if [ "$command" = "__HOOK_PARSE_ERROR__" ] || [ "$cwd" = "__HOOK_PARSE_ERROR__" ]; then
  emit_block 'Approval guard: the pre_tool_call payload is not valid JSON, so a merge or an approval label cannot be detected. Refusing the call.'
  exit 0
fi

matched=$(fr_approval_match "$command") || exit 0

fr_git_resolve || exit 0
# One workspace among the payload's directory and the target of each `cd` that leads a line is
# enough: which of them a `gh` runs in is not worked out.
cd_targets=$(printf '%s\n' "$command" | sed -nE 's/^[[:space:]]*cd[[:space:]]+("([^"]+)"|'\''([^'\'']+)'\''|([^[:space:];&|]+)).*/\2\3\4/p')
while IFS= read -r dir; do
  case "$dir" in
    '') continue ;;
    "~"*) dir="$HOME${dir#\~}" ;;
    \$HOME | \$HOME/*) dir="$HOME${dir#\$HOME}" ;;
    \$\{HOME\}*) dir="$HOME${dir#\$\{HOME\}}" ;;
    /*) ;;
    *) dir="${cwd:-.}/$dir" ;;
  esac
  fr_isolation_marker_valid "$dir" || continue
  emit_block "$(fr_approval_refusal "$matched" "the command runs in, or changes into, workspace $(_fr_toplevel_of "$dir")")"
  exit 0
done <<EOF
$cwd
$cd_targets
EOF
exit 0
