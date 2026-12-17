#!/usr/bin/env bash
# Row fr-branch-one-feature-one-branch (spec 2026-12-12-fr-branch-layout R5, R6, R7). A spec
# that nobody started is on the `fr` branch of a quiet repo with a local bare origin. The first
# branch to adopt it owns its feature, which keeps its month and name; a second one is refused,
# naming the first and epics, and nothing reaches origin. `--take-over` gives the feature to the
# second branch until it has merged: then a third one is refused. What is recorded after the
# merge goes to `after-merge/`, and `fr validate artifacts` fails, naming the feature and the
# file, once anything else of it changed. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
base="$PWD"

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
repo="$(basename "$(git rev-parse --show-toplevel)")"
run_fr out settings init --quiet
require_exit 0 "$out"

F="features/2026-11/idea" ID="2026-11-idea"
trees="$HOME/.cache/fr/worktrees/$repo"
tip() { git --git-dir="$origin" rev-parse fr; }
claim() { git --git-dir="$origin" show "fr:$F/feature.yaml"; }

# edit_fr <message> <command...>: run a command in a clone of `fr`, as another host would, and
# push what it changed there.
edit_fr() {
  local message="$1" at; shift
  at="$(mktemp -d)/fr"
  git clone -q -b fr "$origin" "$at" || fail "clone fr"
  ( cd "$at" && "$@" && git add -A && git commit -qm "$message" && git push -q origin fr ) \
    || fail "$message"
}
idea() {
  mkdir -p "$F" && printf 'fr_schema: 1\n' > "$F/feature.yaml" \
    && printf -- '---\nfr_schema: 4\n---\n# An idea\n\n## Test Plan\n\n- unit: it works.\n' > "$F/spec.md"
}
edit_fr "docs: an idea" idea

# on <branch>: that branch's workspace.
on() {
  cd "$base" || fail "cd $base"
  run_fr out isolation up --branch "$1"
  require_exit 0 "$out"
  cd "$trees/${1//\//__}" || fail "no workspace for $1"
}

# The first branch owns it, and the directory keeps its month and name.
on feat/build
run_fr out run adopt "$ID"
require_exit 0 "$out"
expect_grep '^branch: feat/build$' "$(claim)" "the first branch to adopt the spec owns it"
dirs="$(git --git-dir="$origin" ls-tree -r --name-only fr features/ | cut -d/ -f1-3 | sort -u)"
[ "$dirs" = "$F" ] || fail "another directory was made: $dirs"

# A second one is refused by every command that would start on it.
on feat/other
before="$(tip)"
for argv in "run adopt $ID" "run start fr-goal --branch feat/other --run-id $ID" \
  "plan create --slug p --target-repo derio-net/widget --spec $ID"; do
  # shellcheck disable=SC2086  # the words of one command line
  run_fr out $argv
  require_exit 2 "$out"
  expect_grep 'feat/build' "$out" "the refusal of \`$argv\` names the first branch"
  expect_grep 'epic' "$out" "the refusal of \`$argv\` names epics"
done
[ "$(tip)" = "$before" ] || fail "a refusal wrote to origin's fr branch"

# The first is given up: the second takes the feature over, and what the first pushed is gone
# from its record.
run_fr out run adopt "$ID" --take-over
require_exit 0 "$out"
expect_grep '^branch: feat/other$' "$(claim)" "the take-over recorded the new branch"
echo code > code.txt
git add code.txt && git commit -qm "feat: the idea" || fail "code commit"
run_fr out push
require_exit 0 "$out"
expect_grep "$(git rev-parse HEAD)" "$(claim)" "fr push recorded the new branch's head"

# Once it has merged nobody takes it over.
( cd "$base" && git fetch -q origin && git merge -q --no-ff -m "Merge feat/other" origin/feat/other \
    && git push -q origin HEAD ) || fail "merge feat/other"
on feat/third
before="$(tip)"
run_fr out run adopt "$ID" --take-over
require_exit 2 "$out"
expect_grep 'has merged' "$out" "a merged feature is not taken over"
[ "$(tip)" = "$before" ] || fail "the refused take-over wrote to origin's fr branch"

# What is recorded after the merge is in after-merge/ and passes; any other change fails.
cd "$base" || fail "cd $base"
run_fr out closeout outcome --run "$ID--run-2" --step 1 --ran --evidence "it passes"
require_exit 0 "$out"
changed="$(git --git-dir="$origin" diff --name-only "$before" fr)"
[ "$changed" = "$F/after-merge/spec-journal.md" ] || fail "the outcome changed: $changed"
run_fr out validate artifacts
require_exit 0 "$out"

told() { echo "told differently" >> "$F/spec.md"; }
edit_fr "docs: the idea, told differently" told
git fetch -q origin
run_fr out validate artifacts
require_exit 1 "$out"
flat="$(printf '%s' "$out" | tr -s '\n ' ' ')"
expect_grep "$F" "$flat" "validate names the feature that changed after its merge"
expect_grep 'spec\.md' "$flat" "validate names the file"
refuse_grep 'spec-journal' "$flat" "what is in after-merge/ is no change"
echo "ok: fr-branch-one-feature-one-branch"
