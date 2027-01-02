#!/usr/bin/env bash
# Row queue-ci-timeout-hold (spec 2026-12-batch-ci-reliability R10-R19), on the installed
# candidate `fr`.
#
# A disposable world (`_queue_timeouts.py`): a bare origin with real PR branches, the driver's
# clone, a triage state directory the queue's own writer appends to, and a fake forge whose
# runs answer the shapes of the captured queue runs 52734142137 and 52742169137. Each pass is
# a new process: a driver built afresh from the record. After every step the scenario checks
# which PRs `main` holds.
#   A. the pattern of the issue: three shards cut off, then one, then one again: two retries
#      on the same commit, recorded, then an infrastructure hold; nothing lands, nothing is
#      handed back, the state and one Need say so;
#   B. a real assertion failure: today's recovery (rebuilt fresh once, then handed back red),
#      no timeout recorded;
#   C. a timeout beside a failed shard: the same as B;
#   D. a manual cancel (only "The operation was canceled."): today's one cancelled-only
#      re-run, no timeout recorded, and it lands green;
#   E. two slots timing out together: only the front one is retried, then the one behind it,
#      and both land;
#   F. a newer run replaced the cut-off shard: only the newer one is judged, no timeout;
#   G. a new head on the held PR: its hold lifts and its count starts at zero; it lands;
#   H. a driver stopped between the record and the request, and down longer than the wait:
#      the next pass asks (no second record, no hold), and it lands;
#   I. `fr triage queue retry` previews and lifts a hold; the PR lands on a new green candidate;
#   J. a release-only train (`queue.release: train`, no PR ready) timing out is retried twice
#      and held once, with no release fault and no head to push; no release-only train forms
#      again on the same `main` until `fr triage queue retry`, after which it lands.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

HOME="$(mktemp -d)" && export HOME
export GIT_CONFIG_GLOBAL="$HOME/gitconfig"
git config --global init.defaultBranch main
git config --global user.name scenario && git config --global user.email s@example.com
W="$HOME/world" && mkdir -p "$W"
REPO=example-org/demo

q() { "$(candidate_python)" -P "$here/_queue_timeouts.py" "$W" "$@"; }
# passes <n> [<minutes>]: n driver passes, their lines in $out
passes() {
  local i
  out=""
  for i in $(seq "$1"); do out+="$(q pass "${2:-1}" 2>&1)"$'\n' || fail "pass: $out"; done
}
# main_holds <prs> <what>: `main` holds exactly these PRs after the last pass
main_holds() { expect_grep "^main: $1\$" "$(q main 2>&1)" "$2"; }

q init || fail "init"

# A. The pattern of the issue, up to the hold.
q pr 1 && q script 1 timeout3,timeout,timeout || fail "pr 1"
passes 1
main_holds none "A: built, nothing landed"
passes 1
expect_grep 'queue-timeout-retry .*attempt 1 .*test \(1\), test \(3\), test \(4\) exceeded the job time limit \(retry 1 of 2\): re-ran' "$out" "A: the first retry names the cut-off shards"
main_holds none "A: a timeout lands nothing"
passes 1
expect_grep 'queue-timeout-retry .*attempt 2 .*\(retry 2 of 2\): re-ran' "$out" "A: the second retry"
main_holds none "A: still nothing"
passes 1
expect_grep 'queue-timeout-hold .*hold b1: .*timed out \(test \(3\)\) in 3 attempts' "$out" "A: the third is held"
expect_grep 'queue-train-end .*b1 is set aside' "$out" "A: the train ends"
refuse_grep 'queue-eject|rebuilt fresh|queue-rerun' "$out" "A: no hand-back, no rebuild"
main_holds none "A: a hold lands nothing"
state="$(q state 2>&1)" || fail "state: $state"
expect_grep '^state b1: infrastructure hold: run [0-9]+ timed out \(test \(3\)\) in 3 attempts; also failed: ci-ok; next: read those jobs. logs and the logs of what also failed, then .*fr triage queue retry example-org/demo --yes' "$state" "A: the state names run, jobs, attempts, the gate it excused and next action"
expect_grep '^need: b1 \(PR #1\) is set aside.*hang' "$state" "A: one Need, saying a hang looks the same"
expect_grep '^timeout b1 attempt 3 held$' "$state" "A: the hold is recorded"
refuse_grep '^eject b1' "$state" "A: never ejected"

# B. A real assertion failure keeps today's recovery.
q pr 2 && q script 2 fail || fail "pr 2"
passes 3
expect_grep 'b2 rebuilt fresh, same tree' "$out" "B: rebuilt once"
expect_grep 'queue-eject .*eject b2: .*failed twice' "$out" "B: then handed back red"
main_holds none "B: nothing landed"
refuse_grep '^timeout b2' "$(q state)" "B: no timeout recorded"

# C. A timeout beside a failed shard is a real failure.
q pr 3 && q script 3 mixed || fail "pr 3"
passes 3
expect_grep 'b3 rebuilt fresh' "$out" "C: rebuilt once"
expect_grep 'eject b3: .*failed twice' "$out" "C: then handed back red"
main_holds none "C: nothing landed"
refuse_grep '^timeout b3' "$(q state)" "C: no timeout recorded"

# D. A manual cancel: today's one cancelled-only re-run.
q pr 4 && q script 4 cancel,green || fail "pr 4"
passes 2
expect_grep 'queue-rerun .*its gate failed only on cancelled jobs: re-ran' "$out" "D: today's re-run"
refuse_grep 'queue-timeout' "$out" "D: no timeout retry"
passes 1
expect_grep 'queue-land .*land b4' "$out" "D: lands green"
main_holds 4 "D: main holds PR 4"
refuse_grep '^timeout b4' "$(q state)" "D: no timeout recorded"

# E. Two slots timing out together.
q pr 5 && q pr 6 && q script 5 timeout,green && q script 6 timeout,green || fail "prs 5, 6"
passes 2
expect_grep 'queue-timeout-retry .*\(retry 1 of 2\)' "$out" "E: one retry"
[ "$(grep -c 'queue-timeout-retry' <<< "$out")" -eq 1 ] || fail "E: only the front one is retried: $out"
st="$(q state)"
expect_grep '^timeout b5 attempt 1 retry$' "$st" "E: the front slot is retried"
refuse_grep '^timeout b6' "$st" "E: the one behind waits, nothing recorded"
main_holds 4 "E: nothing landed yet"
passes 1
expect_grep '^timeout b6 attempt 1 retry$' "$(q state)" "E: then the one behind"
passes 1
expect_grep 'queue-land .*land b5, b6' "$out" "E: both land"
main_holds "4 5 6" "E: main holds PRs 4, 5 and 6"

# F. A newer run replaced the cut-off shard.
q pr 7 && q script 7 replaced || fail "pr 7"
passes 3
expect_grep 'b7 rebuilt fresh' "$out" "F: judged by today's rules"
refuse_grep '^timeout b7' "$(q state)" "F: no timeout recorded"
main_holds "4 5 6" "F: nothing landed"

# G. A new head lifts its own hold; its count starts again.
q push 1 && q script 1 timeout,green || fail "push 1"
expect_grep '^state b1: ready$' "$(q state)" "G: the hold lifts at the new head"
passes 2
expect_grep 'queue-timeout-retry .*\(retry 1 of 2\)' "$out" "G: the new head's first retry"
main_holds "4 5 6" "G: not landed yet"
passes 1
expect_grep 'queue-land .*land b1' "$out" "G: lands"
main_holds "1 4 5 6" "G: main holds PR 1"

# H. A driver stopped between the record and the request, and down longer than the wait.
q pr 8 && q script 8 timeout,green || fail "pr 8"
passes 1
stopped="$(q pass 1 --stop-after-record 2>&1)"
[ $? -eq 3 ] && expect_grep 'stopped after the record' "$stopped" "H: stopped" || fail "H: $stopped"
st="$(q state)"
expect_grep '^timeout b8 attempt 1 retry$' "$st" "H: recorded"
refuse_grep '^rerun pr 8' "$st" "H: never asked"
main_holds "1 4 5 6" "H: nothing landed"
passes 1 45
expect_grep 'queue-timeout-retry .*asking for it now\): re-ran' "$out" "H: asked, not held"
refuse_grep 'queue-timeout-hold' "$out" "H: no hold for a re-run never asked for"
st="$(q state)"
[ "$(grep -c '^timeout b8 attempt 1 retry$' <<< "$st")" -eq 1 ] || fail "H: one record only: $st"
expect_grep '^timeout b8 attempt 1 asked$' "$st" "H: the request is recorded"
expect_grep '^rerun pr 8 attempt 1$' "$st" "H: asked once"
passes 1
expect_grep 'queue-land .*land b8' "$out" "H: lands"
main_holds "1 4 5 6 8" "H: main holds PR 8"

# I. The operator's retry, and the landing on a new green candidate.
q pr 9 && q script 9 timeout,timeout,timeout || fail "pr 9"
passes 4
expect_grep 'hold b9' "$out" "I: held"
main_holds "1 4 5 6 8" "I: nothing landed"
before="$(cat "$W/state/judgements.yaml")"
confirm_writer "$W/state" --repo "$REPO"
run_fr out triage queue retry "$REPO" --repo "$REPO" --dir "$W/state"
require_exit 0 "$out"
expect_grep "infrastructure hold on b9: infrastructure hold: run [0-9]+ timed out" "$out" "I: the preview lists the hold"
expect_grep "every timeout count of $REPO's queue starts again" "$out" "I: the preview says every count restarts"
expect_grep 'nothing written' "$out" "I: writes nothing without --yes"
[ "$(cat "$W/state/judgements.yaml")" = "$before" ] || fail "I: the preview wrote"
q script 9 green || fail "script 9"
run_fr out triage queue retry "$REPO" --repo "$REPO" --dir "$W/state" --yes
require_exit 0 "$out"
expect_grep 'retried 1 queue' "$out" "I: retried"
expect_grep '^state b9: ready$' "$(q state)" "I: the hold is lifted"
passes 1
expect_grep 'queue-build .*build b9' "$out" "I: a new candidate"
main_holds "1 4 5 6 8" "I: not landed before its own CI"
passes 1
expect_grep 'queue-land .*land b9' "$out" "I: lands on its own green CI"
main_holds "1 4 5 6 8 9" "I: main holds PR 9"
run_fr out triage queue retry "$REPO" --repo "$REPO" --dir "$W/state" --yes
require_exit 1 "$out"
expect_grep 'no halted merge queue and no infrastructure hold' "$out" "I: nothing left to retry"

# J. A release-only train times out, is retried twice, held once, and lands after a retry.
W="$HOME/release-world" && mkdir -p "$W"
q init --release && q script release timeout || fail "J: init"
passes 1
expect_grep 'queue-release-train .*built slot-1 release 1.0.1' "$out" "J: a release-only train"
passes 2
[ "$(grep -c 'queue-timeout-retry' <<< "$out")" -eq 2 ] || fail "J: two retries: $out"
main_holds none "J: nothing landed"
passes 1
expect_grep 'queue-timeout-hold .*hold release 1.0.1: .*in 3 attempts' "$out" "J: the third is held"
expect_grep 'queue-train-end .*release 1.0.1 is set aside' "$out" "J: the train ends"
expect_grep 'held: set aside until `fr triage queue retry` or a move of main' "$out" "J: no head to push"
refuse_grep 'release_fault|at fault|queue-release-block' "$out" "J: no release fault"
passes 3
refuse_grep 'queue-release-train|queue-timeout' "$out" "J: no release-only train on the same main"
main_holds none "J: nothing landed"
st="$(q state)"
[ "$(grep -c '^timeout release 1.0.1 attempt 3 held$' <<< "$st")" -eq 1 ] || fail "J: one hold: $st"
expect_grep "^need: $REPO's release 1.0.1 is set aside .*or once main moves" "$st" "J: one Need, no head"
refuse_grep 'new head' "$(grep '^need:' <<< "$st")" "J: a release has no head"
confirm_writer "$W/state" --repo "$REPO"
run_fr out triage queue retry "$REPO" --repo "$REPO" --dir "$W/state"
require_exit 0 "$out"
expect_grep "infrastructure hold on release 1.0.1" "$out" "J: the preview lists the release's hold"
q script release green || fail "J: script"
run_fr out triage queue retry "$REPO" --repo "$REPO" --dir "$W/state" --yes
require_exit 0 "$out"
passes 1
expect_grep 'queue-release-train .*built slot-1 release 1.0.1' "$out" "J: formed again after the retry"
main_holds none "J: not landed before its own CI"
passes 1
expect_grep 'queue-land .*land release 1.0.1' "$out" "J: lands on its own green CI"
main_holds release "J: main holds the release"

echo "ok: queue-ci-timeouts"
