#!/usr/bin/env bash
# Row run-found-anywhere (spec 2026-12-12-fr-branch-layout R11, R12, gh#2007). A quiet repo with a
# local bare origin and a delivered run whose plan has two ops, a proof recorded for one and the
# other attested. From the base clone, from another branch's workspace and from a detached
# checkout: its run, spec and plan are found by id and by the form with a slash. Then the plan's
# directory is renamed on the `fr` branch, as a conversion or a person would, with the old id in
# `feature.yaml`'s `formerly`: both ids find it, both ops still read DONE, nothing holds the
# devops gate again, and the rows read the same. A record made after the rename, by the
# old id, goes to the plan's new name.
#
# `fr ops` needs the operator's grant, an ops profile and a forge that protects `fr-config`:
# `ops.py` below gives those three to the candidate's own python, in this scenario's own trust
# directory.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
. "$here/_ask_approve.sh"
scenario_require_fresh_repo
base="$PWD"

HOME="$(mktemp -d)" && export HOME
work="$(mktemp -d)"
export FR_ISOLATION_TARGET=worktree FR_OPS_TRUST_DIR="$work/trust"
origin="$work/derio-net/widget.git"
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
trees="$HOME/.cache/fr/worktrees/$repo"

run_fr out isolation up --branch feat/widget
require_exit 0 "$out"
cd "$trees/feat__widget" || fail "no workspace"
walk_github_forge "$origin"
WALK_STATE="$origin fr "
walk_run fr-goal-light feat/widget widget 1
F="$trees/fr/features/${RUN:0:7}/widget"
[ -f "$F/runs/widget/run.yaml" ] || fail "the run is not in $F"
PLAN="$RUN--widget"

cat > "$work/ops.py" <<'PY'
"""ops.py grant <plan dir> <plan>        the operator's grant for the plan's ops
ops.py record <plan> <op> <result>       what `fr ops` records when a person closed the op
ops.py held <run>                        what must close before its devops gate passes
ops.py <fr arguments...>                 the candidate's own command, in an ops profile"""
import sys
from pathlib import Path

import fr.ops.load
import fr.ops.profile
from fr.ops import trust
from fr.ops.evidence import record_op
from fr.ops.load import load_ops, load_ops_config

fr.ops.profile.in_ops_profile = lambda *a, **k: True
fr.ops.load._tip_text = lambda *a, **k: None  # no forge to ask about `fr-config`: no `.fr/ops.yaml`
trust.repo_key = lambda _root: "widget"
here = Path.cwd()
what = sys.argv[1]
if what == "grant":
    plan_dir, plan = Path(sys.argv[2]), sys.argv[3]
    tree = dict(sorted({**trust.head_tree(here), **trust.artifact_tree(here, plan_dir)}.items()))
    digest = trust.tree_digest(tree)
    ops = load_ops(plan_dir, here).ops
    fp = trust.fingerprint(ops, load_ops_config(here), here, code_tree=digest)
    trust.grant_trust(here, plan, fp, tree=tree)
elif what == "record":
    record_op(here, sys.argv[2], op=sys.argv[3], result=sys.argv[4], phase="post-merge")
elif what == "held":
    from fr.ops.holds import gate_items
    from fr.run.cursors import find_run

    for item in gate_items(here, find_run(here, sys.argv[2]), "ops-post"):
        print("closed" if item.discharged else "open", item.line)
else:
    from fr.cli import app

    app(sys.argv[1:])
PY
py="$(candidate_python)"
ops() { out="$("$py" -P "$work/ops.py" "$@" 2>&1)"; RC=$?; }

# keep <message>: commit and push what changed in the feature's directory.
keep() {
  ( cd "$F" && git add -A . && git commit -qm "$1" -- . && git push -q origin HEAD:fr ) \
    || fail "$1"
}
cat > "$F/plans/widget/ops.yaml" <<'YAML'
schema_version: 1
ops:
  - {id: rehearse, summary: Rehearse it, phase: post-merge, check: proof, commands: [rehearse it]}
  - {id: click-ui, summary: Click the toggle, phase: post-merge, commands: [open the page]}
YAML
keep "chore(fr): the ops"
ops record "$PLAN" rehearse proof
require_exit 0 "$out"
ops record "$PLAN" click-ui attested
require_exit 0 "$out"
keep "chore(fr): the ops are closed"
ops grant "$F/plans/widget" "$PLAN"
require_exit 0 "$out"

# --- found from everywhere -------------------------------------------------------------
cd "$base" || fail "cd $base"
git fetch -q origin && git merge -q --no-ff -m "Merge feat/widget" origin/feat/widget \
  && git push -q origin HEAD || fail "merge feat/widget"   # a grant holds for the code it saw
walk_forge_merged feat/widget "$(git rev-parse HEAD)"
run_fr out closeout outcome --run "$RUN" --step 1 --ran --evidence "the unit test passes"
require_exit 0 "$out"
run_fr out isolation up --branch feat/other   # which reaps the merged workspace
require_exit 0 "$out"
git worktree add -q --detach "$work/detached" main || fail "a detached checkout"
for at in "$base" "$trees/feat__other" "$work/detached"; do
  cd "$at" || fail "cd $at"
  for id in "$RUN" "${RUN:0:7}/widget"; do
    run_fr out run status "$id"
    require_exit 0 "$out"
    expect_grep 'feat/widget' "$out" "fr run status $id from $at"
    run_fr out spec show "$id" --path
    require_exit 0 "$out"
    expect_grep "features/${RUN:0:7}/widget/spec.md" "$out" "fr spec show $id from $at"
  done
  run_fr out pickup "$PLAN" --phase 1
  require_exit 0 "$out"
  expect_grep 'P1\.T1\.S1' "$out" "fr pickup $PLAN from $at"
  ops ops status --plan "$PLAN"
  expect_grep 'DONE.*rehearse|rehearse.*DONE' "$out" "fr ops status from $at"
done

# --- a rename reopens nothing ----------------------------------------------------------
rows() { fr acceptance status 2>&1; }
cd "$base" || fail "cd $base"
git fetch -q origin
ops held "$RUN"
require_exit 0 "$out"
held="$(printf '%s\n' "$out" | cut -d' ' -f1 | sort | uniq -c)" read_as="$(rows)"
expect_grep '^closed .*rehearse' "$out" "the proof closes the op"
refuse_grep '^open' "$out" "nothing holds the devops gate"
( cd "$F" && git mv plans/widget plans/better \
    && printf 'formerly:\n  plans: {better: %s}\n' "$PLAN" >> feature.yaml ) || fail "the rename"
keep "chore(fr): the plan has another name"
git fetch -q origin
for at in "$base" "$trees/feat__other" "$work/detached"; do
  cd "$at" || fail "cd $at"
  for id in "$PLAN" "$RUN--better"; do
    run_fr out pickup "$id" --phase 1
    require_exit 0 "$out"
    ops ops status --plan "$id"
    expect_grep 'DONE \(proof\)' "$out" "the proof holds for $id from $at"
    expect_grep 'DONE \(attested\)' "$out" "the attested op stays closed for $id from $at"
    refuse_grep 'OPEN|ESCALATE' "$out" "the rename reopened an op of $id from $at"
  done
done
cd "$base" || fail "cd $base"
ops held "$RUN"
require_exit 0 "$out"
refuse_grep '^open' "$out" "the rename holds the devops gate again"
[ "$(printf '%s\n' "$out" | cut -d' ' -f1 | sort | uniq -c)" = "$held" ] \
  || fail "the gate is made of other items now: $out"
[ "$(rows)" = "$read_as" ] || fail "the rows read otherwise: $(diff <(echo "$read_as") <(rows))"
run_fr out run status "$RUN"
require_exit 0 "$out"

run_fr out isolation up --branch feat/widget
require_exit 0 "$out"
cd "$trees/feat__widget" || fail "no workspace"
ops record "$PLAN" rehearse proof
require_exit 0 "$out"
[ ! -e "$F/plans/widget" ] || fail "a record by the old id made the old directory again"
expect_grep 'id=op-rehearse-2 ' "$(cat "$F/after-merge/plan-journal-better.md")" \
  "a record by the old id, made after the merge, is under the plan's new name"
echo "ok: run-found-anywhere"
