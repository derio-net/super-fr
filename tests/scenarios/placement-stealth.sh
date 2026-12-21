#!/usr/bin/env bash
# Row placement-stealth: the stealth placement end to end (spec
# 2026-11-04-repo-feature-settings R2, R3, R5, R24). A target repo with a local bare origin
# and a separate local bare tracking repo: `fr settings init --stealth` pushes the target's
# settings file to the tracking branch; `fr isolation up --stealth` (host worktree)
# records stealth; a plan, a journal entry and a run cursor land in the tracking repo
# under local--origin/features/<month>/s/, the cursor resolves brainstorm with a spec below
# FR_SPECS_DIR (its brief naming a record template there), a code commit goes to the target
# with `fr push`.
# Then: the target's remote holds only the code commit (no fr path, no chore(fr)
# subject, no commit body naming fr even after a squash, no fr ref); a second HOME resumes the run from the tracking repo; the tracking
# repo removed mid-run makes the next resolve exit 2. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
. "$here/_ask_approve.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME           # the worktrees and the tracking clone
export FR_ISOLATION_TARGET=worktree
base="$(mktemp -d)"
origin="$base/origin.git"
track="$base/track.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
target="$(git rev-parse --show-toplevel)"
repo="$(basename "$target")"

git init -q --bare -b main "$track" || fail "bare tracking repo"
seed="$base/track-seed"
git init -q -b main "$seed" && echo tracking > "$seed/README.md" \
  && git -C "$seed" add -A && git -C "$seed" commit -qm seed \
  && git -C "$seed" push -q "$track" main || fail "seed the tracking repo"

run_fr out settings init --stealth "$track@main"
require_exit 0 "$out"
git --git-dir="$track" show main-config:local--origin/.fr/settings.yaml | grep -qx 'placement: stealth' \
  || fail "the configuration branch lacks local--origin/.fr/settings.yaml saying placement: stealth"
# squash-unpushed (review pr1431-r4): the squashed commit's BODY must name nothing of fr.
# The settings live on `main-config` (spec 2026-11-19-event-driven-a-la-carte R5). Before
# fr 9.2 the old copy on `main` is kept in step (R6: two that differ refuse), so the policy
# goes into both; from 9.2 init writes no old copy (s1-followups R4), and only main-config.
policy="$base/track-policy"
squash='git:\n  history: squash-unpushed\n'
git clone -q "$track" "$policy" || fail "clone the tracking repo"
if [ -f "$policy/local--origin/settings.yaml" ]; then
  printf "$squash" >> "$policy/local--origin/settings.yaml" \
    && git -C "$policy" commit -qam "squash policy" && git -C "$policy" push -q origin main \
    || fail "set git.history: squash-unpushed on the tracking branch's old copy"
fi
git -C "$policy" switch -q main-config \
  && printf "$squash" >> "$policy/local--origin/.fr/settings.yaml" \
  && git -C "$policy" commit -qam "squash policy" && git -C "$policy" push -q origin main-config \
  || fail "set git.history: squash-unpushed on the tracking branches"

run_fr out isolation up --branch feat/s --stealth "$track@main"
require_exit 0 "$out"
wt="$HOME/.cache/fr/worktrees/$repo/feat__s"
F="local--origin/features/$(date -u +%Y-%m)/s"   # the feature's directory on the tracking branch
[ -d "$wt" ] || fail "no feature worktree: $out"
grep -q '"placement": "stealth"' "$wt/.fr-isolation" || fail "the marker does not record stealth"
grep -q "\"ref\": \"$track@main\"" "$wt/.fr-isolation" || fail "the marker lacks the tracking ref"
cd "$wt" || fail "cd $wt"

run_fr out plan create --slug s --target-repo derio-net/s
require_exit 0 "$out"
run_fr out journal add --scope plan --slug s --kind discovery --title t --body b --global
require_exit 0 "$out"
# This run pushes code before its delivery, which a schema-2 run under stealth never does
# (spec 2026-12-batch-workflow-solo R7): it starts on the frozen version-1 shape a recorded
# `@1` run keeps, whose pushes ask as before.
v1="$(mktemp -d)/v1"
v1_defaults "$v1"
FR_SHIPPED_DEFAULTS_DIR="$v1" run_fr out run start fr-goal --branch feat/s
require_exit 0 "$out"
# The cursor through brainstorm (7.0.0rc3 live walk): the brief carries a record template in
# the tracking clone, and the spec written at FR_SPEC_FILE resolves by its absolute path and
# is recorded by its place in the feature.
run_fr paths settings paths --shell
require_exit 0 "$paths"
eval "$paths"
sid="$FR_FEATURE" cursor="$FR_FEATURE_DIR/runs/s/run.yaml"
expect_grep "started run $sid " "$out" "the first run of a feature has the feature's id"
run_fr out run advance "$sid"
require_exit 0 "$out"
refuse_grep '"record": null' "$out" "the brainstorm brief carries a record template"
expect_grep "\"path\": \"/[^\"]*/\.cache/fr/worktrees/$repo/stealth--[^\"]*/$F/runs/s/records/brainstorm.yaml\"" \
  "$out" "the brief names the record in the tracking clone"
case "$FR_SPEC_FILE" in
  */$F/spec.md) ;;
  *) fail "FR_SPEC_FILE is not the stealth feature's: $FR_SPEC_FILE" ;;
esac
printf '# S\n\n## Design shape\n\nnone — a scenario fixture\n' > "$FR_SPEC_FILE"
run_fr out run resolve "$sid" --step brainstorm --state done --answered-by agent \
  --emitted "spec=$FR_SPEC_FILE"
require_exit 0 "$out"
grep -q 'spec: spec.md$' "$cursor" \
  || fail "the cursor does not record the spec by its place in the feature: $(cat "$cursor")"
# Repository configuration fr would scaffold is refused before it is written (R24, p4-r3).
for cmd in "init agents" "init validator-wrapper" "settings init"; do
  run_fr out $cmd
  require_exit 2 "$out"
done
echo code > code.txt
git add -A && git commit -qm "feat(s): a code change" || fail "code commit"
echo more > more.txt
git add -A && git commit -qm "fix(s): a follow-up" || fail "second code commit"
refuse_grep '.' "$(git status --porcelain)" "the target checkout is clean"
run_fr out push   # stealth asks before code reaches the target (alacarte R7, R9)
require_exit 2 "$out"
expect_grep 'git\.push: ask' "$(printf '%s' "$out" | tr '\n' ' ')" "the code push asks first"
fr_approved out push
require_exit 0 "$out"
expect_grep "^$F/runs/s/run.yaml$" "$(git --git-dir="$track" ls-tree -r --name-only main)" \
  "the run's cursor is in the tracking repo"
run_id="$sid"
run_fr out run advance "$run_id"   # a state write after the code push: it records that head

# The target's remote, after `git add -A` and `fr push`: only the code commit, no fr path,
# no chore(fr) subject, no fr ref.
refs="$(git --git-dir="$origin" for-each-ref --format='%(refname)' | sort | tr '\n' ' ')"
[ "$refs" = "refs/heads/feat/s refs/heads/main " ] || fail "origin holds other refs: $refs"
[ "$(git --git-dir="$origin" log --format=%s main..feat/s)" = "feat(s): a code change" ] \
  || fail "origin feat/s holds more than the code commit"
for ref in main feat/s; do
  fr_paths="$(git --git-dir="$origin" ls-tree -r --name-only "$ref" | grep -E '^(docs/(superpowers|acceptance)/|features/|\.fr/|\.fr-isolation|\.claude/agents/fr-|scripts/validate-plans\.sh|\.devcontainer/fr-profiles\.yaml)' || true)"
  [ -z "$fr_paths" ] || fail "origin $ref carries fr paths: $fr_paths"
  refuse_grep '^chore\(fr\)' "$(git --git-dir="$origin" log --format=%s "$ref")" "no chore(fr) commit on origin $ref"
  refuse_grep 'fr push|squash-unpushed|Squashed by|Fr-Commit|placement|stealth|super-fr|\(fr\)' \
    "$(git --git-dir="$origin" log --format=%B "$ref")" "no commit body on origin $ref names fr"
done
expect_grep 'fix\(s\): a follow-up' "$(git --git-dir="$origin" log --format=%B main..feat/s)" \
  "the squashed commit folds the follow-up's subject"
tracked="$(git --git-dir="$track" ls-tree -r --name-only main)"
expect_grep "^$F/plans/s/_meta.yaml$" \
  "$tracked" "the tracking repo holds the plan"
expect_grep "^$F/runs/s/heads.json$" \
  "$tracked" "the tracking repo holds the product head beside the cursor"

# Whole runs under stealth (debug journal 2026-11-13-placement-plan-paths): a
# fr-goal-light run and a two-phase fr-goal run through every step, each closed out from
# the target's base clone; nothing of either reaches the target's remote but the code and
# the draft. Both on the shipped schema 2, delivered through the github-shaped origin and
# the stateful fake forge (review p5-r7): no product push before deliver, the first one on
# its consent, a ticketed draft on its own, and no label or comment on the target. The
# github.com origin is another target, so the tracking branches get a copy of its stealth
# settings under its own directory, as for the squash policy above (`settings init` would
# open a configuration PR on the tracking repo, which is no forge).
cd "$target" || fail "cd $target"
walk_github_forge "$origin"
gtid=github.com--derio-net--origin
git -C "$policy" fetch -q origin && git -C "$policy" switch -q main \
  && git -C "$policy" reset -q --hard origin/main || fail "refresh the tracking clone"
if [ -f "$policy/local--origin/settings.yaml" ]; then
  mkdir -p "$policy/$gtid" && cp "$policy/local--origin/settings.yaml" "$policy/$gtid/" \
    && git -C "$policy" add -A && git -C "$policy" commit -qm "github target" \
    && git -C "$policy" push -q origin main || fail "copy the old settings for the github target"
fi
git -C "$policy" switch -q main-config && git -C "$policy" reset -q --hard origin/main-config \
  && mkdir -p "$policy/$gtid/.fr" && cp "$policy/local--origin/.fr/settings.yaml" "$policy/$gtid/.fr/" \
  && git -C "$policy" add -A && git -C "$policy" commit -qm "github target" \
  && git -C "$policy" push -q origin main-config || fail "copy the settings for the github target"
WALK_STATE="$track main $gtid/"
for b in feat/sl feat/sf; do
  cd "$target" || fail "cd $target"
  run_fr out isolation up --branch "$b" --stealth "$track@main"
  require_exit 0 "$out"
  cd "$HOME/.cache/fr/worktrees/$repo/${b//\//__}" || fail "no workspace for $b"
  if [ "$b" = feat/sl ]; then
    run_fr out acceptance init   # this repo keeps acceptance rows from here on
    require_exit 0 "$out"
    walk_run fr-goal-light "$b" sl 1
    walk_closeout "$target" "$origin" "$b"
  else
    walk_run fr-goal "$b" sf 2
    walk_closeout "$target" "$origin" "$b"
  fi
done
for ref in main feat/sl feat/sf; do
  fr_paths="$(git --git-dir="$origin" ls-tree -r --name-only "$ref" 2>/dev/null | grep -E '^(docs/(superpowers|acceptance)/|features/)' || true)"
  [ -z "$fr_paths" ] || fail "origin $ref carries fr paths after the walks: $fr_paths"
done
cd "$wt" || fail "cd $wt"
walk_local_origin

# Another host: a fresh HOME and a fresh clone of the target resume from the tracking repo.
host_one="$HOME"
HOME="$(mktemp -d)" && export HOME
clone="$(mktemp -d)/origin"
git clone -q "$origin" "$clone" || fail "clone the target on host two"
cd "$clone" || fail "cd $clone"
run_fr out isolation up --stealth "$track@main" --resume "$run_id"
require_exit 0 "$out"
expect_grep 'agree' "$(printf '%s' "$out" | tr '\n' ' ')" "resume reconciles equal heads"
[ -f "$HOME/.cache/fr/worktrees/origin/feat__s/code.txt" ] || fail "host two has no workspace with the code"

# The tracking repo removed mid-run: the next resolve refuses, exit 2.
HOME="$host_one" && export HOME
cd "$wt" || fail "cd $wt"
mv "$track" "$track.gone" || fail "remove the tracking repo"
run_fr out run resolve "$run_id" --step spec-review --state failed --reason "tracking gone"
[ "$RC" -eq 2 ] || fail "resolve did not exit 2 without its tracking repo (exit $RC): $out"
expect_grep 'unreachable' "$(printf '%s' "$out" | tr '\n' ' ')" "the refusal names the unreachable tracking repo"
echo "ok: placement-stealth"
