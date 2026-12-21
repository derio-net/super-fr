#!/usr/bin/env bash
# Row placement-quiet: the quiet placement end to end (spec
# 2026-11-04-repo-feature-settings R2, R3, R23). In a fresh repo with a local bare
# origin: `fr settings init --quiet` pushes the orphan `fr-config` and `fr` branches; `fr isolation up`
# (host worktree) records quiet; a plan, a journal entry and a run cursor land on `fr` under
# features/<month>/q/, the cursor resolves brainstorm with the spec at FR_SPEC_FILE (its brief
# naming a record template there), a code commit stays on feat/q, and `fr push` pushes both. Then:
# feat/q carries no fr path and no chore(fr) subject, every `fr` commit after the root
# touches one feature path; acceptance rows land on `fr`, `fr archive --all` refuses (R25: --branch), and a
# `git add -A` code commit plus `fr push` puts no fr path or chore(fr) subject on origin's
# main or feat/q; deleting `fr-config` and `fr` on origin makes `fr run start` (its fetch) refuse, naming
# both placements. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
. "$here/_ask_approve.sh"
scenario_require_fresh_repo
base="$PWD"

HOME="$(mktemp -d)" && export HOME           # the fr and feature worktrees live below it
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
expect_grep 'predates' "$out" "init --quiet states the known limitation"
git --git-dir="$origin" show fr-config:.fr/settings.yaml | grep -qx 'placement: quiet' \
  || fail "origin/fr-config:.fr/settings.yaml does not say placement: quiet"
git --git-dir="$origin" rev-parse --verify -q refs/heads/fr >/dev/null \
  || fail "init --quiet pushed no fr branch"

run_fr out isolation up --branch feat/q
require_exit 0 "$out"
wt="$HOME/.cache/fr/worktrees/$repo/feat__q"
F="features/$(date -u +%Y-%m)/q"   # the feature's directory on `fr`
frwt="$HOME/.cache/fr/worktrees/$repo/fr"
[ -d "$wt" ] && [ -d "$frwt" ] || fail "no feature or fr worktree: $out"
grep -q '"placement": "quiet"' "$wt/.fr-isolation" || fail "the marker does not record quiet"
cd "$wt" || fail "cd $wt"

run_fr out plan create --slug q --target-repo derio-net/q
require_exit 0 "$out"
run_fr out journal add --scope plan --slug q --kind discovery --title t --body b --global
require_exit 0 "$out"
run_fr out run start fr-goal --branch feat/q
require_exit 0 "$out"
cursor="$(ls "$frwt/$F"/runs/*/run.yaml 2>/dev/null | head -1)"
[ -n "$cursor" ] || fail "no run cursor below the feature path: $out"
run_fr paths settings paths --shell
require_exit 0 "$paths"
eval "$paths"
run_id="$FR_FEATURE"
expect_grep "started run $run_id " "$out" "the first run of a feature has the feature's id"

# The cursor through brainstorm (7.0.0rc3 live walk): the brief carries a record template
# whose path is in the fr worktree, and the spec written at FR_SPEC_FILE resolves by that path
# and is recorded by its place in the feature.
run_fr out run advance "$run_id"
require_exit 0 "$out"
ticket="$(brief_ticket "$out")" || fail "the brainstorm brief names no ticket"
refuse_grep '"record": null' "$out" "the brainstorm brief carries a record template"
expect_grep "\"path\": \"/[^\"]*/\.cache/fr/worktrees/$repo/fr/$F/runs/q/records/brainstorm.yaml\"" \
  "$out" "the brief names the record below the feature path"
case "$FR_SPEC_FILE" in
  */.cache/fr/worktrees/$repo/fr/$F/spec.md) ;;
  *) fail "FR_SPEC_FILE is not the quiet feature's: $FR_SPEC_FILE" ;;
esac
printf '# Q\n\n## Design shape\n\nnone — a scenario fixture\n' > "$FR_SPEC_FILE"
run_fr out run resolve "$run_id" --step brainstorm --state done --answered-by agent \
  --ticket "$ticket" --emitted "spec=$FR_SPEC_FILE"
require_exit 0 "$out"
grep -q 'spec: spec.md$' "$cursor" \
  || fail "the cursor does not record the spec by its place in the feature: $(cat "$cursor")"
echo code > code.txt
git add code.txt && git commit -qm "feat(q): a code change" || fail "code commit"
refuse_grep '.' "$(git status --porcelain)" "the product checkout is clean"

run_fr out push
require_exit 0 "$out"

fr_paths="$(git --git-dir="$origin" ls-tree -r --name-only feat/q | grep -E '^docs/(superpowers|acceptance)/' || true)"
[ -z "$fr_paths" ] || fail "origin feat/q carries fr paths: $fr_paths"
git --git-dir="$origin" log --format=%s feat/q | grep -q '^feat(q): a code change$' \
  || fail "origin feat/q lacks the code commit"
refuse_grep '^chore\(fr\)' "$(git --git-dir="$origin" log --format=%s main..feat/q)" \
  "no chore(fr) commit on feat/q"
expect_grep "^$F/plans/q/_meta.yaml$" \
  "$(git --git-dir="$origin" ls-tree -r --name-only fr)" "origin fr holds the plan"
root="$(git --git-dir="$origin" rev-list --max-parents=0 fr)"
for c in $(git --git-dir="$origin" rev-list fr ^"$root"); do
  names="$(git --git-dir="$origin" show --name-only --format= "$c")"
  [ -n "$names" ] || fail "fr commit $c touches nothing"
  stray="$(printf '%s\n' "$names" | grep -v "^$F/" || true)"
  [ -z "$stray" ] || fail "fr commit $c touches more than one feature path: $stray"
done

# Writers that phase 2 left on the product root (review p3-r1): acceptance rows land on
# `fr`, and a plain `git add -A` code commit plus `fr push` carries no fr file anywhere.
run_fr out acceptance init
require_exit 0 "$out"
run_fr out acceptance add --id q-row --capability c --acceptance "a thing" \
  --feature legacy --status not-implemented --notes n --repo derio-net/q
require_exit 0 "$out"
run_fr out acceptance set-status --id q-row --status unwired --notes m
require_exit 0 "$out"
run_fr out archive --all
[ "$RC" -eq 2 ] || fail "fr archive --all did not refuse under quiet: $out"
refuse_grep '.' "$(git status --porcelain)" "the product checkout is still clean"
echo more > more.txt
git add -A && git commit -qm "feat(q): more code" || fail "git add -A code commit"
run_fr out push
require_exit 0 "$out"
for ref in main feat/q; do
  fr_paths="$(git --git-dir="$origin" ls-tree -r --name-only "$ref" | grep -E '^docs/(superpowers|acceptance)/' || true)"
  [ -z "$fr_paths" ] || fail "origin $ref carries fr paths: $fr_paths"
  refuse_grep '^chore\(fr\)' "$(git --git-dir="$origin" log --format=%s "$ref")" \
    "no chore(fr) commit on origin $ref"
done
expect_grep "^$F/acceptance.yaml$" \
  "$(git --git-dir="$origin" ls-tree -r --name-only fr)" "origin fr holds the acceptance row"

# Whole runs under quiet (debug journal 2026-11-13-placement-plan-paths): a fr-goal-light
# run and a two-phase fr-goal run through every step, each closed out from the base clone.
# The second amends the first's merged row. Both on the shipped schema 2, delivered through
# the github-shaped origin and the stateful fake forge (review p5-r7): code and state in one
# atomic push, a ticketed draft, deliver's PR check, its gate label and obligations marker.
walk_github_forge "$origin"
WALK_STATE="$origin fr "
for b in feat/ql feat/qf; do
  cd "$base" || fail "cd $base"
  run_fr out isolation up --branch "$b"
  require_exit 0 "$out"
  cd "$HOME/.cache/fr/worktrees/$repo/${b//\//__}" || fail "no workspace for $b"
  if [ "$b" = feat/ql ]; then
    WALK_HOOK=: walk_run fr-goal-light "$b" ql 1
    walk_closeout "$base" "$origin" "$b"
  else
    amend_light() {
      run_fr out acceptance amend --id ql-r1 --op add-level \
        --level "unit=$repo_id:tests/test_qf_2.py#test_2" --why "requirement 2 also proves it" \
        --feature "$FR_FEATURE"
      require_exit 0 "$out"
    }
    WALK_HOOK=amend_light walk_run fr-goal "$b" qf 2
    walk_closeout "$base" "$origin" "$b"
  fi
done
cd "$wt" || fail "cd $wt"
walk_local_origin

# The switch deleted on origin's side only (review p3-r11): the local tracking refs still
# say quiet, so only `run start`'s own fetch can notice, and it refuses, naming both. The
# switch lives on `fr-config` (spec 2026-11-19-event-driven-a-la-carte R5) with the old
# `fr:settings.yaml` as its fallback (R13), so both branches go.
git --git-dir="$origin" branch -D fr-config >/dev/null || fail "delete fr-config on origin"
git --git-dir="$origin" branch -D fr >/dev/null || fail "delete fr on origin"
run_fr out run start fr-goal --branch feat/q --run-id r-gone
[ "$RC" -ne 0 ] || fail "run start did not refuse after origin's fr was deleted: $out"
flat="$(printf '%s' "$out" | tr '\n' ' ')"
expect_grep 'placement: quiet' "$flat" "the refusal names quiet"
expect_grep 'placement: repo' "$flat" "the refusal names repo"
run_fr out run status "$run_id"
[ "$RC" -ne 0 ] || fail "run status did not refuse after the fetch dropped origin/fr: $out"
echo "ok: placement-quiet"
