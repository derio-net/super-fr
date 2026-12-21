#!/usr/bin/env bash
# Row fr-branch-clean-layout: under quiet, what fr writes for a feature is where the spec
# 2026-12-12-fr-branch-layout says (R3, R5), and nothing else is at the top of the branch. In a
# fresh repo with a local bare origin: `fr settings init --quiet`; `fr isolation up`; then a
# whole run through the real CLI (`walk_run`: start, spec, journal, rows, plan, a resolve of
# every step, `fr push`), a change fragment, a debug journal, a merge commit on origin's
# default branch and the close-out. After the first write the feature's directory is already on
# origin; after `fr push` origin's `fr` holds exactly the files listed here; what is recorded
# after the merge is all in `after-merge/`, and the files that merged are byte for byte what
# they were at the merge. A second branch of the same name gets a directory of its own. Nothing
# reaches a forge: the run's PR is the walk's stateful fake forge's (`walk_github_forge`).
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
. "$here/_ask_approve.sh"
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

on_fr() { git --git-dir="$origin" ls-tree -r --name-only fr; }
month="$(date -u +%Y-%m)"

# The first write makes the feature's directory and pushes that commit at once.
run_fr out isolation up --branch feat/widget
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/$repo/feat__widget" || fail "no workspace"
run_fr out journal add --scope debug --slug widget-jams --kind discovery --title t --body b
require_exit 0 "$out"
F="features/$month/widget"
expect_grep "^$F/feature.yaml$" "$(on_fr)" "the first write put the feature's directory on origin"
refuse_grep "^$F/debug/" "$(on_fr)" "what follows waits for fr push"
grep -qx 'branch: feat/widget' <(git --git-dir="$origin" show "fr:$F/feature.yaml") \
  || fail "feature.yaml does not name its branch"

run_fr out change add --bump minor --summary "a widget"
require_exit 0 "$out"
walk_github_forge "$origin"
WALK_STATE="$origin fr "
walk_run fr-goal feat/widget widget 2
[ "$RUN" = "$month-widget" ] || fail "the run's id is $RUN"

top="$(git --git-dir="$origin" ls-tree --name-only fr)"
refuse_grep '^(docs|ledger|merged|settings)' "$top" "nothing of the old layout is at the top"
stray="$(printf '%s\n' "$top" | grep -vxE 'README\.md|features|epics|repo' || true)"
[ -z "$stray" ] || fail "the top level holds more than R1 names: $stray"
want="$(sort <<EOF
$F/acceptance.yaml
$F/change.yaml
$F/debug/widget-jams.md
$F/feature.yaml
$F/plans/widget/01.yaml
$F/plans/widget/02.yaml
$F/plans/widget/_meta.yaml
$F/plans/widget/_prose.md
$F/plans/widget/journal.md
$F/runs/widget/run.yaml
$F/runs/widget/shape.md
$F/runs/widget/usage.yaml
$F/spec-journal.md
$F/spec.md
EOF
)"
got="$(on_fr | grep '^features/' | grep -v '/records/' | sort)"
[ "$got" = "$want" ] || fail "the feature's files are not R3's: $(diff <(printf '%s\n' "$want") <(printf '%s\n' "$got"))"
fr_paths="$(git --git-dir="$origin" ls-tree -r --name-only feat/widget | grep -E '^docs/' || true)"
[ -z "$fr_paths" ] || fail "the product branch carries fr paths: $fr_paths"
expect_grep "$(git --git-dir="$origin" rev-parse feat/widget)" \
  "$(git --git-dir="$origin" show "fr:$F/feature.yaml")" "fr push recorded the head it pushed"

# After the merge: everything new is in after-merge/, and the rest stays as it merged.
frozen="$(git --git-dir="$origin" ls-tree -r fr "$F/" | grep -v "after-merge/")"
walk_closeout "$base" "$origin" feat/widget
now="$(git --git-dir="$origin" ls-tree -r fr "$F/" | grep -v "after-merge/")"
[ "$now" = "$frozen" ] || fail "the close-out changed what merged: $(diff <(printf '%s\n' "$frozen") <(printf '%s\n' "$now"))"
after="$(on_fr | grep "^$F/after-merge/")"
expect_grep "^$F/after-merge/merged.yaml$" "$after" "the close-out recorded the merge in after-merge/"
expect_grep "^$F/after-merge/spec-journal.md$" "$after" "a Test Plan outcome went to after-merge/"

# The same name again: another feature, another directory.
run_fr out isolation up --branch fix/widget
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/$repo/fix__widget" || fail "no second workspace"
run_fr out journal add --scope debug --slug again --kind discovery --title t --body b
require_exit 0 "$out"
expect_grep "^features/$month/widget-2/feature.yaml$" "$(on_fr)" "a taken name gets the next one"
run_fr out validate artifacts
require_exit 0 "$out"
echo "ok: fr-branch-clean-layout"
