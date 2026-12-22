#!/usr/bin/env bash
# Row placement-move-clean-layout (spec 2026-12-12-fr-branch-layout R22, R23).
#
# A repo-placement product with three pieces of work: `gadget`, whose run names its own branch;
# `widget`, archived, whose run names `main` (#1994); and `later`, a spec with a plan that nobody
# started. `fr placement move --to quiet` is stopped between its push of `fr` and its switch (the
# origin refuses `fr-config`). What it left is refused by every other command, the migration gate
# included, and the same command goes on and ends (#1986). Then:
#   - `fr` is in the clean layout: no made-up directory, no path of the product, each run beside
#     its spec and plan, each file byte for byte what the product had;
#   - `fr acceptance status` and `fr debt` say what they said before;
#   - `later` is open: `fr run adopt` on a branch takes its plan;
#   - a stealth move in a second product writes the same layout to its tracking repository.
# Last, the first product as it was, moved to quiet and back to `repo`: the same files with the
# same bytes at the same paths. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
unset FR_SKIP_MIGRATION   # the gate is half the subject

HOME="$(mktemp -d)" && export HOME
export FR_ISOLATION_TARGET=worktree
top="$(cd "$(mktemp -d)" && pwd -P)"
acc=docs/acceptance/features

plan_of() {   # <slug> <step state> <file>...: a one-phase plan built for <slug>'s spec
  local at="$ART/plans/$1"
  mkdir -p "$at" "$ART/journals/plans"
  printf 'schema_version: 2\nplan: %s\nspec: %s-design.md\ntarget_repo: example-org/shop\ncreated: %s\nfr_version: ">=3.0.0,<100.0.0"\n' \
    "$1" "$1" "'${1:0:10}'" > "$at/_meta.yaml"
  printf '# %s\n' "$1" > "$at/_prose.md"
  cat > "$at/01.yaml" <<YAML
schema_version: 2
phase:
  number: 1
  title: Build it
  tag: agentic
  depends_on: []
  tracking_issue: null
  tier: standard
  skeleton: true
  files: [src/**]
tasks:
  - number: 1
    title: Build it
    steps:
      - {id: P1.T1.S1, text: Build it}
state:
  steps:
    P1.T1.S1: {state: "$2", ticked_at: null, note: null}
  completion: {at: $3, note: null, observed_prs: []}
YAML
  printf '<!-- fr:journal-schema=6 -->\n# Journal: %s\n' "$1" > "$ART/journals/plans/$1.md"
}
spec_of() {   # <slug> <row status>
  mkdir -p "$ART/specs" "$acc"
  printf -- '---\nfr_schema: 4\n---\n# %s\n' "$1" > "$ART/specs/$1-design.md"
  cat > "$acc/$1.yaml" <<YAML
schema_version: 2
feature: $1
repo: example-org/shop
rows:
  - id: ${1:11}-row
    capability: c
    acceptance: ${1:11} holds
    origin: ['spec:$1#R1']
    levels: {}
    status: $2
    notes: n
YAML
}
run_of() {    # <run id> <branch> <slug>: the cursor at the run kind's current version (14)
  mkdir -p "$ART/runs" "$ART/usage"
  cat > "$ART/runs/$1.yaml" <<YAML
schema_version: 14
run: $1
workflow: fr-goal@1
branch: $2
started: '${3:0:10}T00:00:00+00:00'
cursor: deliver
steps:
  brainstorm: {state: done, emitted: {spec: $ART/specs/$3-design.md}}
  plan: {state: done, emitted: {plan: $ART/plans/$3}}
  deliver: {state: pending}
driver: standalone
YAML
  printf 'schema_version: 2\nrun: %s\ncaptures: []\n' "$1" > "$ART/usage/$1.yaml"
}
land() {      # what is in the tree, as the merge of a pull request from <branch>
  git checkout -q -b "$1" && git add -A && git commit -qm "$1" && git checkout -q main \
    && git merge -q --no-ff -m "Merge $1" "$1" && git branch -q -D "$1" && git push -q origin main \
    || fail "land $1"
}
gadget=2026-10-02-gadget widget=2026-09-01-widget later=2026-11-03-later
product() {   # <directory> <bare origin>: the product, its three pieces of work merged
  local kind
  git init -q --bare -b main "$2" || fail "bare origin"
  [ -d "$1/.git" ] || git init -q -b main "$1" || fail "git init"
  cd "$1" || fail "cd $1"
  git symbolic-ref HEAD refs/heads/main && git remote add origin "$2" || fail "the remote"
  mkdir -p .fr && printf 'schema: 2\nplacement: repo\n' > .fr/settings.yaml
  echo seed > README.md
  git add -A && git commit -qm seed && git push -q -u origin main || fail "seed"
  git remote set-head origin main >/dev/null
  spec_of $widget manual && plan_of $widget x "'2026-09-02'" && run_of r-widget main $widget
  land feat/widget
  for kind in specs plans runs usage journals/plans; do
    mkdir -p "$ART/implemented/$kind"
    git mv "$ART/$kind"/* "$ART/implemented/$kind/" || fail "archive $kind"
  done
  land chore/archive-widget
  spec_of $gadget not-implemented && plan_of $gadget x "'2026-10-03'" && run_of r-gadget feat/gadget $gadget
  land feat/gadget
  spec_of $later not-implemented && plan_of $later ' ' null
  land docs/later
  git fetch -q origin
}
on() { git --git-dir="$1" ls-tree -r --name-only "$2"; }
is_clean() {  # <the names below the placement's root> <what>
  refuse_grep 'moved|__|(^|/)docs/|/implemented/' "$1" "$2: a name of the old layout"
  [ -z "$(printf '%s\n' "$1" | grep -vE '^(README\.md|epics/|features/|repo/)')" ] ||
    fail "$2: the top holds more than R1 names: $1"
  local at
  for at in "features/2026-10/gadget gadget r-gadget" "features/2026-09/widget widget r-widget"; do
    set -- "$1" "$2" $at
    for name in feature.yaml spec.md acceptance.yaml after-merge/merged.yaml \
      "plans/$4/_meta.yaml" "plans/$4/journal.md" "runs/$5/run.yaml" "runs/$5/usage.yaml"; do
      printf '%s\n' "$1" | grep -qxF "$3/$name" || fail "$2: no $3/$name in: $1"
    done
  done
}

base="$(pwd -P)" origin="$top/origin.git"
product "$base" "$origin"
strip() { printf '%s\n' "$1" | grep -Ev '^(merged|unmerged|note):|^Technical debt .* generated ' |
  sed 's|: fr archive .*||'; }   # the command that closes a feature out names its branch off `repo`
run_fr acc_before acceptance status
require_exit 0 "$acc_before"
run_fr debt_before debt --offline
require_exit 0 "$debt_before"

# --- stopped between the push of `fr` and the switch --------------------------------------
cat > "$origin/hooks/update" <<'SH'
#!/bin/sh
[ "$1" = refs/heads/fr-config ] && { echo "not now" >&2; exit 1; }
exit 0
SH
chmod +x "$origin/hooks/update"
run_fr out placement move --to quiet
require_exit 2 "$out"
state="$(git rev-parse --git-common-dir)/fr-placement-move.json"
[ -f "$state" ] || fail "the stopped move left no state file: $out"
tip="$(git --git-dir="$origin" rev-parse -q --verify refs/heads/fr)" || fail "fr was not pushed: $out"
git --git-dir="$origin" rev-parse -q --verify refs/heads/fr-config >/dev/null && fail "the switch is on"
rm "$origin/hooks/update"

for cmd in "acceptance check --no-fetch" "run status" "journal check --scope spec --slug x" \
  "placement migrate-branch" "placement convert" "placement move --to repo" \
  "placement move --to quiet --run r-gadget"; do
  run_fr out $cmd
  require_exit 2 "$out"
  expect_grep "origin/fr holds fr's artifacts" "$(printf '%s' "$out" | tr -s '\n ' ' ')" \
    "fr $cmd is refused, as the state is"
done
[ -f "$state" ] && [ "$(git --git-dir="$origin" rev-parse fr)" = "$tip" ] || fail "a refused command moved something"
mv "$state" "$top/state"
run_fr out placement move --to quiet
require_exit 2 "$out"
expect_grep "origin/fr holds fr's artifacts" "$(printf '%s' "$out" | tr -s '\n ' ' ')" \
  "with no state file the move is refused too"
mv "$top/state" "$state"

run_fr out placement move --to quiet
require_exit 0 "$out"
expect_grep 'resuming the move to quiet' "$out" "the same command goes on"
expect_grep 'moved to placement quiet' "$out" "and ends"
[ ! -f "$state" ] || fail "the state file is left behind"

# --- what it wrote --------------------------------------------------------------------------
is_clean "$(on "$origin" fr)" "quiet"
same() {      # <path in the product> <path on fr>
  [ "$(git rev-parse "main:$1")" = "$(git --git-dir="$origin" rev-parse "fr:$2")" ] ||
    fail "$2 is not byte for byte what $1 was"
}
same "$ART/specs/$gadget-design.md" features/2026-10/gadget/spec.md
same "$ART/plans/$gadget/01.yaml" features/2026-10/gadget/plans/gadget/01.yaml
same "$ART/runs/r-gadget.yaml" features/2026-10/gadget/runs/r-gadget/run.yaml
same "$ART/implemented/runs/r-widget.yaml" features/2026-09/widget/runs/r-widget/run.yaml
same "$ART/implemented/plans/$widget/01.yaml" features/2026-09/widget/plans/widget/01.yaml
shown() { git --git-dir="$origin" show "fr:$1"; }
expect_grep '^branch: feat/gadget$' "$(shown features/2026-10/gadget/feature.yaml)" "a run's branch is its feature's"
refuse_grep '^branch:' "$(shown features/2026-09/widget/feature.yaml)" "main is no feature's branch"
expect_grep 'closeout: true' "$(shown features/2026-09/widget/after-merge/merged.yaml)" "what was archived is closed out"
refuse_grep 'closeout: true' "$(shown features/2026-10/gadget/after-merge/merged.yaml)" "what was not is owed its close-out"
open="$(on "$origin" fr | grep '^features/2026-11/later/')"
refuse_grep 'after-merge/' "$open" "a spec nobody started is not merged"

removal=chore/fr-placement-move-to-quiet
git merge -q --no-ff -m "Merge the removal" "origin/$removal" 2>/dev/null ||
  { git fetch -q origin && git merge -q --no-ff -m "Merge the removal" "origin/$removal"; } || fail "the removal"
git push -q origin main || fail "land the removal"
run_fr acc_after acceptance status
require_exit 0 "$acc_after"
[ "$(strip "$acc_before")" = "$(strip "$acc_after")" ] || fail "acceptance status changed:
--- before
$acc_before
--- after
$acc_after"
run_fr debt_after debt --offline
require_exit 0 "$debt_after"
[ "$(strip "$debt_before")" = "$(strip "$debt_after")" ] || fail "fr debt changed:
--- before
$debt_before
--- after
$debt_after"
run_fr out validate artifacts
require_exit 0 "$out"

# --- the spec that nobody started -----------------------------------------------------------
run_fr out isolation up --branch feat/later
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/$(basename "$base")/feat__later" || fail "no workspace: $out"
run_fr out run adopt $later
require_exit 0 "$out"
listed="$(on "$origin" fr)"
[ "$(printf '%s\n' "$listed" | grep -c '/plans/later/_meta\.yaml$')" = 1 ] || fail "the plan is not in one place: $listed"
plan_at="$(printf '%s\n' "$listed" | sed -n 's|/plans/later/_meta\.yaml$||p')"
expect_grep '^branch: feat/later$' "$(shown "$plan_at/feature.yaml")" "its feature has the branch that took it"

# --- stealth: the same layout on a tracking repository -------------------------------------
track="$top/track.git"
git init -q --bare -b main "$track" && git init -q -b main "$top/seed" && cd "$top/seed" || fail "tracking"
echo tracking > README.md && git add -A && git commit -qm seed && git push -q "$track" main || fail "seed tracking"
product "$top/shop" "$top/shop.git"
run_fr out placement move --to stealth --tracking "$track@main"
require_exit 2 "$out"   # the copy is there; the removal from the product waits for the operator
expect_grep "re-run .fr placement move --to stealth --tracking $track@main. at a terminal" "$out" \
  "the removal asks, and the command that goes on is printed whole"
below="$(on "$track" main | sed -n 's|^local--shop/||p')"
is_clean "$below" "stealth"

# --- to quiet and back ----------------------------------------------------------------------
product "$top/round" "$top/round.git"
# an archived artifact is where a live one is on a placement branch, so it comes back live
artifacts() { git ls-tree -r main docs | sed 's#/implemented/#/#' | sort -k 4; }
had="$(artifacts)"
for to in quiet repo; do
  run_fr out placement move --to $to
  require_exit 0 "$out"
  git fetch -q origin
  git merge -q --no-ff -m "Merge the move to $to" "origin/chore/fr-placement-move-to-$to" &&
    git push -q origin main || fail "land the move to $to"
done
# the switch of a repository that has an `fr-config` changes by review: the pushed branch is merged
run_fr out placement move --to repo
change="$(git ls-remote "$top/round.git" 'refs/heads/fr-config-change/*' | cut -f 2)"
[ "$RC" -eq 2 ] && [ -n "$change" ] || fail "the switch was not proposed: $out"
git fetch -q origin "$change" && git push -q origin FETCH_HEAD:refs/heads/fr-config || fail "merge the switch"
run_fr out placement move --to repo
require_exit 0 "$out"
has="$(artifacts)"
[ -n "$had" ] || fail "nothing to compare"
[ "$had" = "$has" ] || fail "the way there and back changed a file: $(diff <(printf '%s\n' "$had") <(printf '%s\n' "$has"))"
echo "ok: placement-move-clean-layout"
