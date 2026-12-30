#!/usr/bin/env bash
# Rows dependent-starts-from-landed-prerequisites and waived-prerequisite-is-explicit (spec
# 2026-12-batch-prerequisite-ancestry R1-R6, R9-R11, R13). The driver's pass with --yes, over
# throwaway repositories, a fake forge and a stub runner that enters isolation itself
# (fixtures/prerequisite-landings.py, run by the candidate's own interpreter, the installed `fr`
# on PATH for the worker's `fr isolation up`):
#   - a chain, and a fan-in whose two prerequisites land in either order, while an unrelated
#     batch starts meanwhile;
#   - a squash merge, whose PR head is not on the default branch;
#   - an outstanding ops-post gate, then a later unrelated move of the default branch;
#   - a failed fetch with a stale local HEAD, and a stale branch and workspace, each held, then
#     started after the printed recovery is followed;
#   - an obsolete prerequisite, blocked, then waived with `fr triage batch waive`;
#   - a driver stopped before the proof, after the record, after the branch and after the
#     launch: one launch each;
#   - a remote runner: held while origin's default branch lacks the landing, then launched with
#     `--requires` in its brief.
# Each worker's start is checked to hold every landing.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export HOME="$work/home" GIT_CONFIG_GLOBAL="$work/gitconfig" GIT_CONFIG_NOSYSTEM=1
export FR_ISOLATION_TARGET=worktree SCENARIO_WORK="$work/worlds"
for who in AUTHOR COMMITTER; do export "GIT_${who}_NAME=t" "GIT_${who}_EMAIL=t@t"; done
mkdir -p "$HOME" "$SCENARIO_WORK"
: > "$GIT_CONFIG_GLOBAL"
git config --global init.defaultBranch main
git config --global commit.gpgsign false

"$(candidate_python)" "$here/fixtures/prerequisite-landings.py" || fail "prerequisite landings"
echo 'ok: prerequisite-landings'
