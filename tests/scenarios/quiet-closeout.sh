#!/usr/bin/env bash
# Rows post-merge-status-in-fold and gate-pass-walks-owed (spec
# 2026-12-03-metadata-off-product-branch R6, R7; plan 2026-12-07-readers-and-closeout
# phase 4), then closeout-no-pr and closeout-held-is-loud (R8, R9; phase 5).
#
# A quiet repo (origin/fr-config says placement: quiet) with a local bare origin. feat/a
# adds a row and merges into main by a merge commit, which freezes feat/a's files on
# `fr`. From feat/c, `fr acceptance set-status --feature <slug> --status walked` with a
# walk lands one amendment in feat/a's after-merge/ on origin's `fr`, leaves the files feat/a
# merged as they were, and writes nothing for feat/c. A second clone of origin, which never
# ran fr, reads the row as walked. The same change for feat/b, which has not merged, is
# refused and names feat/b. Nothing reaches a forge: the fake `gh` refuses every call.
#
# Then feat/d merges with a two-step Test Plan, one step recorded. `fr closeout feature`
# exits 1 naming the unrecorded step and the command that records it, and writes nothing;
# once the step is recorded it closes d out in exactly one new commit on origin's `fr`,
# with no other ref of origin changed (no chore/archive-* or chore/closeout-* branch), and
# a second run prints `already closed out` and changes nothing.
#
# Phase 8 (R8, R9): feat/e merges with step 2 unrecorded. The wave driver's own ports, as
# the candidate wires them (`command_ports()`), read when e's files on fr last changed with
# no write (a held close-out's retry is keyed on it, review p8-r5), and its
# pure pass plans one in-process `closeout-fr` action for e (no collected close-out, no
# session item); its in-process close-out is held, then, once the step is recorded (in e's
# after-merge/ directory, as an outcome recorded after the merge is: R8a), closes
# e out in exactly one commit on origin's `fr` with no other ref of origin moved. A full
# drive pass and a gate walker need a forge, which a scenario never reaches: their wiring
# is unit-tested with fakes (test_triage_collected_closeout_drive, test_ops_gate_quiet).
#
# Row pr-body-renders-spec (R17): with the candidate's own renderer, d's PR body holds the
# spec's requirements table whole, in a collapsed block, and its link names the file below
# d's feature directory at the very commit of `fr` that `fr push` pushed. The fixture's origin
# is a local path, which names no forge, so the host and repository the link is built on
# are fixed to a reserved example; everything below them is the real run.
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

month="$(date -u +%Y-%m)"
# merged_files <name>: what a feature had merged on origin's fr, without its after-merge/
merged_files() {
  git --git-dir="$origin" ls-tree -r fr "features/$month/$1/" | grep -v '/after-merge/'
}
walk=(--walk walk.log --harness claude-code --model m --strategy live)

enter feat/a
run_fr out acceptance init
require_exit 0 "$out"
run_fr out acceptance add --id q-row --capability c --acceptance "a walk after the merge counts" \
  --origin "spec:$month-a#R1" --status walk-owed --notes n \
  --repo derio-net/q
require_exit 0 "$out"
# the spec the row cites: a change after the merge to a row whose spec no merged feature holds never counts
run_fr out settings paths --shell
require_exit 0 "$out"
eval "$out"
printf -- '---\nfr_schema: 3\n---\n# A\n' > "$FR_SPEC_FILE" && git -C "$FR_FEATURE_DIR" add -- spec.md \
  && git -C "$FR_FEATURE_DIR" commit -qm "chore(fr): spec" -- spec.md || fail "spec of q-row"
run_fr out push
require_exit 0 "$out"
merge feat/a

enter feat/b
run_fr out acceptance add --id b-row --capability c --acceptance "b's own row" \
  --origin "spec:$month-b#R1" --status walk-owed --notes n \
  --repo derio-net/q
require_exit 0 "$out"
run_fr out push
require_exit 0 "$out"

enter feat/c
echo "walked live" > walk.log
frozen_a="$(merged_files a)"
run_fr out acceptance set-status --id q-row --status walked "${walk[@]}" \
  --notes "walked after the merge" --feature "$month-a"
require_exit 0 "$out"
after="features/$month/a/after-merge/acceptance.yaml"
git --git-dir="$origin" show "fr:$after" | grep -q 'status: walked' \
  || fail "origin fr lacks the amendment made after the merge at $after"
git --git-dir="$origin" show "fr:$after" | grep -q '^  - id:' \
  && fail "the after-merge/ fragment defines rows"
[ "$(merged_files a)" = "$frozen_a" ] || fail "the write changed the files feat/a merged"
git --git-dir="$origin" cat-file -e "fr:features/$month/c" 2>/dev/null \
  && fail "the write landed in the caller's own feature"

# a change for feat/b, whose fragment exists but which has not merged, is refused, naming it
run_fr out acceptance set-status --id q-row --status walked "${walk[@]}" \
  --notes "too early" --feature "$month-b"
require_exit 2 "$out"
expect_grep 'feat/b' "$(printf '%s' "$out" | tr '\n' ' ')" "the refusal names feat/b's branch"
git --git-dir="$origin" cat-file -e "fr:features/$month/b/after-merge" 2>/dev/null \
  && fail "an unmerged feature got an after-merge/ directory"

# a second clone, which never ran fr, reads the row as walked
second="$(mktemp -d)/second"
git clone -q "$origin" "$second" || fail "second clone"
cd "$second" || fail "cd $second"
git remote set-head origin main >/dev/null
run_fr out acceptance status
require_exit 0 "$out"
expect_grep 'walked: 1' "$out" "the second clone folds the amendment"
run_fr out validate artifacts
require_exit 0 "$out"

# --- R8, R9: the close-out is one push of fr, held loudly ------------------------------
cd "$base" || fail "cd $base"
frwt="$HOME/.cache/fr/worktrees/$repo/fr"
# outcome <spec-id>: the outcome of the spec's Test Plan step 1, recorded before the merge
outcome() {
  run_fr out journal add --scope spec --slug "$1" --kind discovery --id test-plan-step-1 \
    --title "Test Plan step 1: ran" --body "Evidence: it spun"
  require_exit 0 "$out"
}
# start: the branch's feature directory, as the first fr write of a branch makes it (asking for
# its paths creates nothing, gh#2056)
start() {
  "$(candidate_python)" -P -c 'from pathlib import Path
from fr.artifacts.layout import layout_for
layout_for(Path.cwd()).start()' || fail "start the feature of $(git branch --show-current)"
}
d="$month-d"
enter feat/d
dws="$(pwd)"
start
droot="$frwt/features/$month/d"
mkdir -p "$droot/runs/d"
cat > "$droot/spec.md" <<MD
# D

## Requirements

| ID | Requirement |
|---|---|
| R1 | It spins. |

## Test Plan

1. Run the widget and see it spin.
2. Read the log.
MD
cat > "$droot/runs/d/run.yaml" <<YAML
run: $d
workflow: fr-goal@1
branch: feat/d
started: '2026-12-08T09:00:00Z'
cursor: deliver
steps:
  brainstorm:
    state: done
    emitted:
      spec: spec.md
  deliver: {state: done}
YAML
outcome "$d"
git -C "$frwt" add -A -- "features/$month/d" && git -C "$frwt" commit -qm "chore(fr): d's run and spec" \
  || fail "commit d's run and spec"
run_fr out push
require_exit 0 "$out"
merge feat/d

cd "$dws" || fail "cd $dws"
pushed="$(git --git-dir="$origin" rev-parse fr)"
body="$("$(candidate_python)" -P - "$d" <<'PY'
import sys
from pathlib import Path

import fr._hosts as hosts
from fr.record.pr_body import render_pr_body
from fr.run.model import load_run_state

hosts.origin_hostname = lambda _root: "git.example"
hosts.origin_slug = lambda _root: "derio-net/q"
print(render_pr_body(Path.cwd(), load_run_state(Path.cwd(), sys.argv[1])))
PY
)" || fail "render d's PR body"
expect_grep '^## Requirements$' "$body" "the rendered PR body has a Requirements section"
expect_grep '^<details>$' "$body" "the requirements are collapsed"
printf '%s\n' "$body" | grep -qxF '| R1 | It spins. |' || fail "the spec's requirements table is not whole"
expect_grep "https://git.example/derio-net/q/blob/$pushed/features/$month/d/spec.md" \
  "$body" "the link names the spec in the feature's directory at the pushed fr commit"
expect_grep '^## Test Plan$' "$body" "the rendered PR body has a Test Plan section"

cd "$base" || fail "cd $base"
run_fr out closeout feature --feature "$d"
require_exit 1 "$out"
flat="$(printf '%s' "$out" | tr '\n' ' ')"
expect_grep 'Test Plan step 2' "$flat" "the held close-out names the step with no outcome"
expect_grep "fr closeout outcome --run $d --step 2 --ran" "$flat" "and the command that records it"
refuse_grep 'closed out' "$flat" "a held close-out never says closed out"
git --git-dir="$origin" cat-file -e "fr:features/$month/d/after-merge/merged.yaml" 2>/dev/null \
  && fail "a held close-out wrote the merged record"

cd "$dws" || fail "cd $dws"
run_fr out journal add --scope spec --slug "$d" --kind discovery --id test-plan-step-2 \
  --title "Test Plan step 2: ran" --body "Evidence: the log is clean"
require_exit 0 "$out"
git -C "$frwt" push -q origin fr || fail "push d's outcome"

cd "$base" || fail "cd $base"
git fetch -q origin || fail "fetch"
fr_before="$(git --git-dir="$origin" rev-parse fr)"
refs_before="$(git --git-dir="$origin" for-each-ref --format='%(refname) %(objectname)' | grep -v '^refs/heads/fr ')"
run_fr out closeout feature --feature "$d"
require_exit 0 "$out"
expect_grep "closed out: $d" "$out" "the close-out says it closed d out"
fr_after="$(git --git-dir="$origin" rev-parse fr)"
[ "$(git --git-dir="$origin" rev-list --count "$fr_before..$fr_after")" = 1 ] \
  || fail "the close-out is not exactly one commit on origin's fr"
refs_after="$(git --git-dir="$origin" for-each-ref --format='%(refname) %(objectname)' | grep -v '^refs/heads/fr ')"
[ "$refs_after" = "$refs_before" ] || fail "the close-out moved another ref of origin: $refs_after"
git --git-dir="$origin" for-each-ref --format='%(refname)' | grep -q 'chore/\(archive\|closeout\)-' \
  && fail "the close-out opened a housekeeping branch"
git --git-dir="$origin" cat-file -e "fr:features/$month/d/after-merge/merged.yaml" || fail "no merged record on fr"

run_fr out closeout feature --feature "$d"
require_exit 0 "$out"
expect_grep 'already closed out' "$out" "a second close-out says so"
[ "$(git --git-dir="$origin" rev-parse fr)" = "$fr_after" ] || fail "a second close-out wrote"
# --- phase 8 (R8, R9): the driver's in-process close-out, through its own ports ----------
e="$month-e"
enter feat/e
ews="$(pwd)"
start
eroot="$frwt/features/$month/e"
mkdir -p "$eroot/runs/e"
sed "s/^# D$/# E/" "$droot/spec.md" > "$eroot/spec.md"
sed -e "s/^run: $d$/run: $e/" -e "s#feat/d#feat/e#" "$droot/runs/d/run.yaml" > "$eroot/runs/e/run.yaml"
outcome "$e"
git -C "$frwt" add -A -- "features/$month/e" && git -C "$frwt" commit -qm "chore(fr): e's run and spec" \
  || fail "commit e's run and spec"
run_fr out push
require_exit 0 "$out"
merge feat/e

cd "$base" || fail "cd $base"
git fetch -q origin || fail "fetch"
drive() {
  "$(candidate_python)" -P - "$1" <<'PY'
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fr.commands.triage_batch_cmd import command_ports
from fr.triage.batch_drive import Snapshot, drive_pass
from fr.triage.model import Batch

ports, root, step = command_ports(), Path.cwd(), sys.argv[1]
if step == "inputs":
    print("inputs changed:", ports.close_out_inputs_changed(root, feature="feat/e") is not None)
elif step == "plan":
    now = datetime.now(UTC)
    batch = Batch.model_validate({"id": "e", "title": "e", "ids": ["q#1"], "events": [
        {"kind": "dispatch", "at": (now - timedelta(hours=2)).isoformat(), "runner": "fake",
         "handle": "h", "branch": "feat/e"}]})
    snap = Snapshot(batches=(batch,), stages={"e": "merged"}, queue=(), live={},
                    repos={"e": "derio-net/q"}, now=now, max_inflight=1,
                    merged_at={"e": now - timedelta(hours=1)},
                    placements={"derio-net/q": "quiet"})
    for a in drive_pass(snap).actions:
        print("action:", a.kind, a.batch, a.key, a.items)
else:
    result = ports.close_out_here(root, feature="feat/e")
    print("state:", result.state, "; ".join(h.reason for h in result.holds))
PY
}
fr_before="$(git --git-dir="$origin" rev-parse fr)"
out="$(drive inputs)" || fail "the driver's inputs port: $out"
expect_grep '^inputs changed: True' "$out" "the driver reads when e's files on fr last changed"
[ "$(git --git-dir="$origin" rev-parse fr)" = "$fr_before" ] || fail "reading the inputs wrote"
out="$(drive plan)" || fail "the driver's pass: $out"
expect_grep '^action: closeout-fr e feat/e ' "$out" "the pass plans one in-process close-out of e"
refuse_grep '^action: closeout ' "$out" "the pass plans no collected close-out under quiet"
out="$(drive closeout)" || fail "the driver's close-out port: $out"
expect_grep '^state: held .*Test Plan step 2' "$out" "the driver's close-out of e is held"
[ "$(git --git-dir="$origin" rev-parse fr)" = "$fr_before" ] || fail "a held close-out wrote"

# R8a (review p8-r3): e has merged, so the outcome recorded for it now goes to its
# after-merge/ on origin's fr, pushed by the verb itself; what e merged stays as it was
cd "$ews" || fail "cd $ews"
frozen_e="$(merged_files e)"
run_fr out closeout outcome --run "$e" --step 2 --ran --evidence "the log is clean"
require_exit 0 "$out"
git --git-dir="$origin" show "fr:features/$month/e/after-merge/spec-journal.md" \
  | grep -q 'test-plan-step-2' || fail "e's outcome is not in its after-merge/ directory on origin's fr"
[ "$(merged_files e)" = "$frozen_e" ] \
  || fail "recording e's outcome after the merge changed what e merged"
cd "$base" || fail "cd $base"
git fetch -q origin || fail "fetch"
fr_before="$(git --git-dir="$origin" rev-parse fr)"
refs_before="$(git --git-dir="$origin" for-each-ref --format='%(refname) %(objectname)' | grep -v '^refs/heads/fr ')"
out="$(drive closeout)" || fail "the driver's close-out port: $out"
expect_grep '^state: closed' "$out" "the driver closes e out in process"
[ "$(git --git-dir="$origin" rev-list --count "$fr_before..$(git --git-dir="$origin" rev-parse fr)")" = 1 ] \
  || fail "the driver's close-out is not exactly one commit on origin's fr"
refs_after="$(git --git-dir="$origin" for-each-ref --format='%(refname) %(objectname)' | grep -v '^refs/heads/fr ')"
[ "$refs_after" = "$refs_before" ] || fail "the driver's close-out moved another ref of origin"
git --git-dir="$origin" for-each-ref --format='%(refname)' | grep -q 'chore/\(archive\|closeout\)-' \
  && fail "the driver's close-out made a housekeeping branch"
echo "ok: quiet-closeout"
