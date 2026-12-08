#!/usr/bin/env bash
# Rows post-merge-status-in-fold and gate-pass-walks-owed (spec
# 2026-12-03-metadata-off-product-branch R6, R7; plan 2026-12-07-readers-and-closeout
# phase 4).
#
# A quiet repo (origin/fr-config says placement: quiet) with a local bare origin. feat/a
# adds a row and merges into main by a merge commit, which freezes features/feat__a/ on
# `fr`. From feat/c, `fr acceptance set-status --feature <slug> --status walked` with a
# walk lands one amendment in `ledger/feat__a/` on origin's `fr`, leaves feat/a's own root
# as it was, and writes nothing below feat/c's root. A second clone of origin, which never
# ran fr, reads the row as walked. The same change for feat/b, which has not merged, is
# refused and names feat/b. Nothing reaches a forge: the fake `gh` refuses every call.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME
export FR_ISOLATION_TARGET=worktree
walk_fake_forge
base="$(pwd)"
origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
repo="$(basename "$(git rev-parse --show-toplevel)")"

run_fr out settings init --quiet
require_exit 0 "$out"

# enter <branch>: an isolation workspace for <branch>, with one code commit
enter() {
  cd "$base" || fail "cd $base"
  run_fr out isolation up --branch "$1"
  require_exit 0 "$out"
  cd "$HOME/.cache/fr/worktrees/$repo/${1//\//__}" || fail "no worktree for $1: $out"
  echo "$1" > "code-${1//\//-}.txt"
  git add -A && git commit -qm "feat(x): code on $1" || fail "code commit on $1"
}

# merge <branch>: merge it into main by a merge commit, in the base clone, and push
merge() {
  ( cd "$base" && git fetch -q origin && git merge -q --no-ff -m "Merge $1" "origin/$1" \
      && git push -q origin main && git fetch -q origin ) || fail "merge $1"
}

walk=(--walk walk.log --harness claude-code --model m --strategy live)

enter feat/a
run_fr out acceptance init
require_exit 0 "$out"
run_fr out acceptance add --id q-row --capability c --acceptance "a walk after the merge counts" \
  --origin spec:2026-12-08-a#R1 --feature 2026-12-08-a --status walk-owed --notes n \
  --repo derio-net/q
require_exit 0 "$out"
run_fr out push
require_exit 0 "$out"
merge feat/a

enter feat/b
run_fr out acceptance add --id b-row --capability c --acceptance "b's own row" \
  --origin spec:2026-12-08-b#R1 --feature 2026-12-08-b --status walk-owed --notes n \
  --repo derio-net/q
require_exit 0 "$out"
run_fr out push
require_exit 0 "$out"

enter feat/c
echo "walked live" > walk.log
frozen_a="$(git --git-dir="$origin" rev-parse fr:features/feat__a)"
run_fr out acceptance set-status --id q-row --status walked "${walk[@]}" \
  --notes "walked after the merge" --feature 2026-12-08-a
require_exit 0 "$out"
ledger="ledger/feat__a/docs/acceptance/features/2026-12-08-a.yaml"
git --git-dir="$origin" show "fr:$ledger" | grep -q 'status: walked' \
  || fail "origin fr lacks the ledger amendment at $ledger"
git --git-dir="$origin" show "fr:$ledger" | grep -q '^  - id:' \
  && fail "the ledger fragment defines rows"
[ "$(git --git-dir="$origin" rev-parse fr:features/feat__a)" = "$frozen_a" ] \
  || fail "the ledger write changed feat/a's frozen root"
git --git-dir="$origin" cat-file -e fr:features/feat__c/docs/acceptance 2>/dev/null \
  && fail "the ledger write landed in the caller's own root"

# a change for feat/b, whose fragment exists but which has not merged, is refused, naming it
run_fr out acceptance set-status --id q-row --status walked "${walk[@]}" \
  --notes "too early" --feature 2026-12-08-b
require_exit 2 "$out"
expect_grep 'feat/b' "$(printf '%s' "$out" | tr '\n' ' ')" "the refusal names feat/b's branch"
git --git-dir="$origin" cat-file -e fr:ledger/feat__b 2>/dev/null \
  && fail "an unmerged feature got a ledger root"

# a second clone, which never ran fr, reads the row as walked
second="$(mktemp -d)/second"
git clone -q "$origin" "$second" || fail "second clone"
cd "$second" || fail "cd $second"
git remote set-head origin main >/dev/null
run_fr out acceptance status
require_exit 0 "$out"
expect_grep 'walked: 1' "$out" "the second clone folds the ledger amendment"
run_fr out validate artifacts
require_exit 0 "$out"
echo "ok: quiet-closeout"
