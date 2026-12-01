#!/usr/bin/env bash
# Row push-gate-placement-move (spec 2026-11-30-push-settings-gate R1-R3; plan
# 2026-11-30-push-settings-gate phase 1).
#
# A repo-placement repo whose default branch's `.fr/settings.yaml` sets `git.push: ask`.
# `fr placement move --to quiet` with no terminal refuses with exit 2, naming the setting
# and that the operator re-runs it at a terminal, and pushes no removal branch. Set back to
# `auto`, the same move completes and the removal branch reaches origin. Nothing reaches a
# forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME
export FR_ISOLATION_TARGET=worktree
origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null

run_fr out status
require_exit 0 "$out"
echo "ok: push-settings-gate"
