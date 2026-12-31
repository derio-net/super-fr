#!/usr/bin/env bash
# Rows closeout-names-landed-head and pickup-delivered-is-complete (spec
# 2026-12-batch-quiet-closeout-handoff).
#
# The installed fr on a quiet repo with a local bare origin and a `gh` that refuses every call.
# A schema-2 run whose `deliver` takes its spec and plan is taken to done, `fr push` publishing
# three heads on the way. The last one is merged by a merge commit and the branch is deleted on
# the origin. A clone made after that, on `main`, reads the run as complete, with the close-out
# brief after it and no advice to repair, and moves no ref; an unfinished run still waits there.
# `fr closeout feature` then records the third head as the one that landed. That clone never
# asks the forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
scenario_require_fresh_repo

root="$(mktemp -d)" || fail "temporary sandbox"
trap 'rm -rf "$root"' EXIT
export HOME="$root/home" FR_ISOLATION_TARGET=worktree FR_SHIPPED_DEFAULTS_DIR="$root/defaults"
mkdir -p "$HOME" "$root/defaults/workflows"
cat > "$root/defaults/workflows/handoff.yaml" <<'YAML'
workflow: handoff
schema: 2
unit: run
steps:
  - {id: design, kind: agent, station: architect, skill: design, emits: [spec]}
  - {id: plan, kind: agent, station: architect, skill: plan, needs: [spec], emits: [plan]}
  - {id: deliver, kind: agent, station: developer, skill: deliver, needs: [spec, plan]}
YAML
walk_fake_forge
base="$(pwd)"
origin="$root/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
repo="$(basename "$base")"
month="$(date -u +%Y-%m)"
run_fr out settings init --quiet
require_exit 0 "$out"

# start <branch>: its workspace, with a run at `design`
start() {
  cd "$base" || fail "cd $base"
  run_fr out isolation up --branch "$1"
  require_exit 0 "$out"
  cd "$HOME/.cache/fr/worktrees/$repo/${1//\//__}" || fail "no workspace for $1: $out"
  run_fr out run start handoff --branch "$1"
  require_exit 0 "$out"
}
# push_head <n>: one more code commit, published with the run's state
push_head() {
  echo "$1" > code.txt && git add code.txt && git commit -qm "feat(a): step $1" || fail "commit $1"
  run_fr out push
  require_exit 0 "$out"
}
# return_step <step> [<emitted line>]: return the step the last brief issued, done, and stay there
return_step() {
  mkdir -p "$(dirname "$RECORD")"
  printf 'schema_version: 16\nrun: %s\nstep: %s\nticket: %s\noutcome: done\n' \
    "$a" "$1" "$(brief_ticket "$BRIEF")" > "$RECORD"
  [ -z "${2:-}" ] || printf 'emitted:\n  %s\n' "$2" >> "$RECORD"
  run_fr out run resolve "$a" --step "$1" --record "$RECORD" --no-advance
  require_exit 0 "$out"
}
# field <json line> <python expression over the unit `u`>
field() {
  printf '%s\n' "$1" | "$(candidate_python)" -c 'import json, sys
u = json.loads(next(l for l in sys.stdin if l.startswith("{")))["unit"]
print(eval(sys.argv[1]))' "$2" || fail "read $2 of: $1"
}

# --- a delivered run and an unfinished one, both published ---------------------------------
start feat/b
echo b > b.txt && git add b.txt && git commit -qm "feat(b): code" || fail "code of b"
run_fr out push
require_exit 0 "$out"

start feat/a
a="$month-a"
run_fr paths settings paths --shell
require_exit 0 "$paths"
eval "$paths"
cat > "$FR_SPEC_FILE" <<'MD'
---
fr_schema: 4
---
# A

## Design shape

none — a scenario fixture

## Requirements

| ID | Requirement |
|---|---|
| R1 | It is handed over. |

## Verification

strategy: none
MD
walk_brief "$a"
return_step design "spec: $FR_SPEC_FILE"
push_head 1
walk_brief "$a"
cat > "$root/phases.yaml" <<'YAML'
- number: 1
  title: Write it
  tag: agentic
  tier: mechanical
  skeleton: false
  depends_on: []
  files: [code.txt]
  estimate_lines: 1
  tasks:
    - {number: 1, title: write it, steps: [{id: P1.T1.S1, text: Write code.txt}]}
YAML
run_fr out plan create --slug a --target-repo derio-net/q --workflow handoff \
  --spec "$FR_SPEC_FILE" --phases-file "$root/phases.yaml" \
  --ticket "$(brief_ticket "$BRIEF")" --revision "$(brief_unit "$BRIEF" revision)"
require_exit 0 "$out"
return_step plan "plan: $FR_PLANS_DIR/a"
push_head 2
push_head 3
walk_brief "$a"
return_step deliver
run_fr out push
require_exit 0 "$out"
third="$(git rev-parse HEAD)"
feature="$(git --git-dir="$origin" show "fr:features/$month/a/feature.yaml")" || fail "no feature.yaml"
[ "$(printf '%s\n' "$feature" | grep -cE '^ *- [0-9a-f]{40}$')" = 3 ] \
  || fail "fr push did not record three heads: $feature"

cd "$base" || fail "cd $base"
git fetch -q origin && git merge -q --no-ff -m "Merge feat/a" origin/feat/a && git push -q origin main \
  && git push -q origin --delete feat/a || fail "merge feat/a and delete it"
landed="$(git rev-parse HEAD)"

# --- pickup-delivered-is-complete: from a clone that holds no workspace ---------------------
: > "$FAKE_GH_LOG"
clone="$root/fresh"
git clone -q "$origin" "$clone" && cd "$clone" || fail "fresh clone"
refs() { git for-each-ref; git --git-dir="$origin" for-each-ref; git status --porcelain; git worktree list; }
before="$(refs)"
run_fr out pickup --run "$a"
require_exit 0 "$out"
[ "$(field "$out" "u['action'], u['blockers'], u['wake'], u['publication']")" = "('complete', [], None, 'published')" ] \
  || fail "the delivered run is not complete: $out"
expect_grep "fr closeout feature --feature feat/a" "$out" "the close-out brief follows the unit"
refuse_grep '"wait"|repair|wrong product branch|not published|unowned' "$out" "advice to repair a delivered run"
run_fr status run status "$a" --json
require_exit 0 "$status"
[ "$(field "$status" u)" = "$(field "$out" u)" ] || fail "status and pickup differ: $status"
run_fr out pickup --run "$month-b" --json
require_exit 0 "$out"
[ "$(field "$out" "u['action'], u['wake']")" = "('wait', 'repair')" ] || fail "the unfinished run: $out"
expect_grep 'wrong product branch' "$out" "an unfinished run says whose checkout this is not"
[ "$(refs)" = "$before" ] || fail "a read changed something: $(diff <(echo "$before") <(refs))"

# --- closeout-names-landed-head -------------------------------------------------------------
run_fr out closeout feature --feature "$a"
require_exit 0 "$out"
expect_grep "closed out: $a" "$out" "the close-out"
record="$(git --git-dir="$origin" show "fr:features/$month/a/after-merge/merged.yaml")" || fail "no record on fr"
[ "$(printf '%s\n' "$record" | sed -n 1,4p)" = "- merged: $landed
  head: $third
  landed: true
  closeout: true" ] || fail "the record does not name the third head as landed: $record"
[ ! -s "$FAKE_GH_LOG" ] || fail "the clone asked the forge: $(cat "$FAKE_GH_LOG")"
echo "ok: quiet-closeout-handoff"
