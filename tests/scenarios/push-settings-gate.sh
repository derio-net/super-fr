#!/usr/bin/env bash
# Row push-gate-placement-move (spec 2026-11-30-push-settings-gate R1-R3; plan
# 2026-11-30-push-settings-gate phase 1).
#
# A repo-placement repo whose default branch's `.fr/settings.yaml` sets `git.push: ask`.
# `fr placement move --to quiet` with no terminal refuses with exit 2, naming the setting
# and that the operator re-runs it at a terminal, pushes no removal branch and leaves the
# move resumable. The re-run, after the switch made the repo quiet (whose settings say
# `auto`), resumes and is refused the same way: the removal branch never reaches origin.
# The yes at a terminal and the `auto` completion are unit-tested
# (tests/unit/test_placement_move_push_gate.py). Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME
export FR_ISOLATION_TARGET=worktree
base="$(pwd)"
origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
mkdir -p .fr
printf 'schema: 3\ngit:\n  push: ask\n' > .fr/settings.yaml
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
repo="$(basename "$(git rev-parse --show-toplevel)")"

run_fr out status
require_exit 0 "$out"

# feat/old: an archived spec and an acceptance row, merged into main (fr artifacts to move)
run_fr out isolation up --branch feat/old
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/$repo/feat__old" || fail "no worktree for feat/old: $out"
mkdir -p docs/superpowers/implemented/specs
echo "# old" > docs/superpowers/implemented/specs/2026-11-13-old-design.md
git add -A && git commit -qm "docs(old): the spec" || fail "old spec"
run_fr out acceptance init
require_exit 0 "$out"
run_fr out acceptance add --id old-row --capability c --acceptance "the old feature holds" \
  --origin spec:2026-11-13-old#R1 --feature 2026-11-13-old --status manual --notes n --repo derio-net/m
require_exit 0 "$out"
git push -q origin HEAD:refs/heads/feat/old || fail "push feat/old"
cd "$base" || fail "cd base"
git fetch -q origin && git merge -q --no-ff -m "Merge feat/old" origin/feat/old \
  && git push -q origin main && git fetch -q origin || fail "merge feat/old"
removal=refs/heads/chore/fr-placement-move-to-quiet

# git.push: ask, no terminal (stdin from /dev/null, output captured): refused, exit 2
out="$(fr placement move --to quiet </dev/null 2>&1)"; RC=$?
require_exit 2 "$out"
expect_grep 'git\.push: ask' "$out" "the refusal names the setting"
expect_grep 'at a terminal' "$out" "the refusal says to re-run at a terminal"
git --git-dir="$origin" rev-parse -q --verify "$removal" >/dev/null \
  && fail "the removal branch reached origin under ask"
[ -f "$(git rev-parse --git-common-dir)/fr-placement-move.json" ] \
  || fail "the refused move left no state to resume: $out"

# The refusal came after the switch, so the repo is quiet now and quiet's own settings say
# auto. The re-run keeps the modes the move started with (review p1-r1): still no
# terminal, so it is refused again and the removal branch stays off origin.
out="$(fr placement move --to quiet </dev/null 2>&1)"; RC=$?
require_exit 2 "$out"
expect_grep 'resuming the move to quiet' "$out" "the re-run resumes the move"
expect_grep 'git\.push: ask' "$out" "the resumed move still asks"
git --git-dir="$origin" rev-parse -q --verify "$removal" >/dev/null \
  && fail "the resumed move pushed the removal branch without asking"
echo "ok: push-settings-gate"
