#!/usr/bin/env bash
# The live walk of spec 2026-12-batch-operator-wait-alerts (Verification), run before the merge
# against the installed candidate: real omp sessions in an hc core of the walk's own, the
# candidate's driver watch over them, and its six checks:
#   1. the orchestrator gets one message that names both waiting workers and not the peer;
#   2. after a restart of the watch no message comes twice and the ages go on, also after
#      `hc server restart`;
#   3. a draft in the orchestrator's box stays as it was, the notice is undelivered, and it
#      arrives once the box is empty;
#   4. the reminder and the escalation come at their times (the watch's clock is moved on
#      through its seam, `$SCENARIO_OFFSET`, so the 5 and 15 minutes pass in seconds);
#   5. both forms are still open and unanswered after all of this, and answering one ends its
#      reminders only;
#   6. a second question in the answered session gives a new notice.
# Its sessions run in a git repo with fr's omp extension active, so the orchestrator's screen has
# the extension's footer below omp's status line, as in a real checkout.
# It stops before it creates anything when the core it reaches is the operator's, touches no
# worker or form of a real batch, and stops its core and removes its folders on every exit.
# With no hc, omp or candidate fr it says the walk is owed and exits 3.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
owed() {
  echo "OWED: operator-waits-live: $1; the live walk is owed (a host with hc, omp and the candidate)"
  exit 3
}
command -v hc >/dev/null 2>&1 || owed "no hc on PATH"
command -v omp >/dev/null 2>&1 || owed "no omp on PATH"
command -v fr >/dev/null 2>&1 || owed "no candidate fr on PATH"
. "$here/_common.sh"
PY="$(candidate_python)"
HELPER="$here/fixtures/operator-waits.py"
MODEL="${OPERATOR_WAITS_MODEL:-anthropic/claude-haiku-5-5}"

field() {  # field <dotted.key>: one value of the JSON on stdin, "" when absent
  "$PY" -c 'import json, sys
d = json.load(sys.stdin)
for k in sys.argv[1].split("."):
    d = d.get(k) if isinstance(d, dict) else None
print("" if d is None else d)' "$1"
}

# --- an hc core of the walk's own, never the operator's ---------------------------------------
op="$(hc server status --json 2>/dev/null)"
op_id="$(printf '%s' "$op" | field core.id 2>/dev/null)"
op_pid="$(printf '%s' "$op" | field pid 2>/dev/null)"
[ -n "$op_id" ] && [ -n "$op_pid" ] ||
  fail "REFUSED: the operator's hc core cannot be identified, so the walk's own cannot be told apart from it; nothing was created"
work="$(mktemp -d /tmp/owa-live.XXXXXX)"
mine=0  # 1 only once the core is known to be the walk's own and empty: never clean up another
watcher=""
cleanup() {
  if [ -n "$watcher" ]; then kill "$watcher" 2>/dev/null; wait "$watcher" 2>/dev/null; fi
  if [ "$mine" = 1 ]; then
    for t in $(hc ls --json 2>/dev/null | "$PY" -c 'import json, sys
print(" ".join(t["address"] for t in json.load(sys.stdin).get("terminals", [])))'); do
      hc kill "$t" >/dev/null 2>&1
    done
    hc server stop --json >/dev/null 2>&1
    # omp keeps a session folder per working directory: remove the walk's own, no other
    sessions="$HOME/.omp/agent/sessions/--$(cd "$work/w" && pwd -P | sed 's|^/||; s|/|-|g')--"
    case "$sessions" in */--*owa-live.*-w--) rm -rf "$sessions" ;; esac
  fi
  rm -rf "$work"
}
trap cleanup EXIT
mkdir -p "$work/config" "$work/state-xdg" "$work/data" "$work/run" "$work/w" "$work/state"
chmod 700 "$work/run"
export HC_SESSION="owa-live-$$" XDG_CONFIG_HOME="$work/config" XDG_STATE_HOME="$work/state-xdg"
export XDG_RUNTIME_DIR="$work/run" XDG_DATA_HOME="$work/data"
unset HC_TERMINAL_ID HC_TERMINAL_SOCKET HC_SOCKET HERDR_ENV FR_HARNESS OMPCODE PI_SESSION_FILE PI_SESSION_ID
export FR_HOST_ID=operator-waits-live FR_HERDR_CACHE_DIR="$work/cache" FR_TRIAGE_LOCK_DIR="$work/cache/locks"
export SCENARIO_STATE="$work/state" SCENARIO_OUT="$work/said.log" SCENARIO_OFFSET="$work/offset"
unset SCENARIO_ALERTS
status="$(hc server status --json 2>/dev/null)"
my_id="$(printf '%s' "$status" | field core.id)"
my_pid="$(printf '%s' "$status" | field pid)"
[ -n "$my_id" ] || fail "the walk's own hc core did not start"
if [ "$my_id" = "$op_id" ] || [ "$my_pid" = "$op_pid" ]; then
  fail "REFUSED: the hc core reached is the operator's ($my_id); nothing was created"
fi
listed="$(hc ls --json 2>/dev/null)" ||
  fail "REFUSED: the walk's hc core could not list its terminals; nothing was created"
[ "$(printf '%s' "$listed" | field terminals)" = "[]" ] ||
  fail "REFUSED: the walk's hc core already holds terminals; nothing was created"
mine=1
echo "core: the walk's own (not the operator's); model $MODEL"

# --- the sessions: an orchestrator, two workers that ask, a working peer ----------------------
sid="$("$PY" -c 'from fr.triage.model import Scope; from fr.triage.scope_config import scope_id
print(scope_id(Scope(kind="repo", target="example/alpha")))')"
state() { hc get "$1" --json | field "${2:-status.state}"; }
waitfor() {  # waitfor <terminal> <state> <seconds>
  for _ in $(seq "$3"); do [ "$(state "$1")" = "$2" ] && return 0; sleep 1; done
  fail "terminal $1 did not reach $2 in $3s (it is $(state "$1"))"
}
git init -q -b main "$work/w" &&
  git -C "$work/w" -c user.email=walk@example.invalid -c user.name=walk commit -q --allow-empty -m walk ||
  fail "the walk's git repo"
t_asks="" t_allow="" t_peer=""
hc run --bg --name orch --cwd "$work/w" --outlive-parent --no-notify \
  --label "fr_orchestrator=$sid" /bin/zsh -l >/dev/null || fail "hc run orch"
while read -r bid item name; do
  hc run --bg --name "$name" --cwd "$work/w" --outlive-parent --no-notify \
    --label "fr_item=$item" --label "where=live-walk / batch-$bid" /bin/zsh -l >/dev/null ||
    fail "hc run $bid"
  printf -v "t_$bid" %s "$name"
done < <("$PY" "$HELPER" names)
sleep 2
# omp's composer predicts the next prompt into its box, and plain text cannot tell that from a
# draft, so fr types nothing while one shows (R12). The walk's orchestrator runs with them off.
printf 'composer:\n  predictions: false\n' > "$work/orchestrator.yml"
hc send orch "omp --model $MODEL --config $work/orchestrator.yml" >/dev/null 2>&1 ||
  fail "launch omp in orch"
for t in "$t_asks" "$t_allow" "$t_peer"; do
  hc send "$t" "omp --model $MODEL" >/dev/null 2>&1 || fail "launch omp in $t"
done
for t in orch "$t_asks" "$t_allow" "$t_peer"; do waitfor "$t" idle 120; done
orch="$(state orch address)"
hc send orch "You are a test orchestrator in a disposable walk. Each message that starts with \
'fr driver' is a notice: reply to it with the single word noted. Never use a tool. Reply now with \
the single word ready." --if idle >/dev/null || fail "brief the orchestrator"
waitfor orch "done" 90
sleep 1
hc read orch --json | field text | grep -qx "main · no fr-isolation" ||
  owed "the orchestrator's omp does not show the line 'main · no fr-isolation' (super-fr's omp plugin is not active, or its footer changed)"
"$PY" -c 'import sys; from fr_herdr import hc_session
sys.exit(hc_session.input_empty("omp", hc_session.read_text(sys.argv[1])) is not True)' "$orch" ||
  fail "fr does not see the empty box above its own footer"
echo "footer: ok, the box above fr's own footer reads as empty"
hc send "$t_peer" "Run the shell command: sleep 900 ; then reply with the word done." \
  --if idle >/dev/null || fail "start the peer"
hc send "$t_asks" "Use your ask tool now to ask me one question: pick a codeword, zebra or \
walrus. Do nothing else." --if idle >/dev/null || fail "ask in asks"
hc send "$t_allow" "Use your ask tool now to ask me one question: pick a colour, teal or amber. \
Do nothing else." --if idle >/dev/null || fail "ask in allow"
waitfor "$t_asks" blocked 90
waitfor "$t_allow" blocked 90
waitfor "$t_peer" working 60
for bid in asks allow; do
  t="t_$bid"
  [ "$(state "${!t}" status.kind)" = question ] || fail "$bid's block is no question"
  state "${!t}" status.msg > "$work/text-$bid"  # the question's text, for the no-text check
  state "${!t}" status_ms > "$work/ms-$bid"
done
echo "sessions: orchestrator $orch, asks ${t_asks}, allow ${t_allow}, peer ${t_peer} (working)"

# --- the candidate's driver watch -------------------------------------------------------------
echo 0 > "$SCENARIO_OFFSET"
start_watch() { "$PY" "$HELPER" live-watch >> "$work/watch.out" 2>&1 & watcher=$!; }
kill_watch() { kill -9 "$watcher" 2>/dev/null; wait "$watcher" 2>/dev/null; watcher=""; }
said_for() {  # said_for <ERE> <seconds>: a line of the watch's output matches
  for _ in $(seq "$2"); do grep -Eq -- "$1" "$SCENARIO_OUT" 2>/dev/null && return 0; sleep 1; done
  cat "$SCENARIO_OUT" >&2 2>/dev/null
  fail "the watch said nothing matching: $1"
}
notices() { hc read orch --lines 5000 --json | field text | grep -c "fr driver (scope $sid)"; }
last_notice() {
  hc read orch --lines 5000 --json | field text | "$PY" -c 'import sys
text = sys.stdin.read()
at = text.rfind("fr driver (scope")
end = text.find("Tell the operator now", at)
print(text[at:end] if at >= 0 else "")'
}
at() {  # at <bid> <seconds>: the watch's clock at that wait's start plus seconds
  "$PY" -c 'import sys, datetime as d
start = d.datetime.fromtimestamp(int(open(sys.argv[1]).read()) / 1000, d.UTC)
print((start + d.timedelta(seconds=float(sys.argv[2])) - d.datetime.now(d.UTC)).total_seconds())' \
    "$work/ms-$1" "$2" > "$SCENARIO_OFFSET"
}
starts() {
  "$PY" -c 'import json, sys
r = json.load(open(sys.argv[1]))
print(sorted((b, w["start"]) for b, e in r["batches"].items() for w in e["waits"] if not w.get("ended")))' \
    "$SCENARIO_STATE/activity.json"
}
box() {  # what fr sees of the orchestrator's input box: True, False (a draft) or None
  "$PY" -c 'import sys; from fr_herdr import hc_session
print(hc_session.input_empty("omp", hc_session.read_text(sys.argv[1])))' "$orch"
}

start_watch
said_for "delivered to $orch" 60
sleep 6
[ "$(notices)" = 1 ] || fail "check 1: $(notices) messages, not one"
first="$(last_notice)"
printf '%s\n' "$first" | grep -q -- "- asks (" || fail "check 1: the message does not name asks"
printf '%s\n' "$first" | grep -q -- "- allow (" || fail "check 1: the message does not name allow"
printf '%s\n' "$first" | grep -q -- "- peer (" && fail "check 1: the message names the working peer"
echo "check 1: ok, one message names both waiting workers and not the peer"

# 2. a restart, then hc's own restart: nothing twice, the ages go on
before="$(starts)"
lines="$(wc -l < "$SCENARIO_OUT")"
kill_watch
start_watch
sleep 8
[ "$(notices)" = 1 ] || fail "check 2: a message came again after the restart"
hc server restart --json >/dev/null || fail "hc server restart"
sleep 5
for bid in asks allow; do
  t="t_$bid"
  [ "$(state "${!t}")" = blocked ] && [ "$(state "${!t}" status_ms)" = "$(cat "$work/ms-$bid")" ] ||
    fail "check 2: $bid's form changed over hc's restart"
done
kill_watch
start_watch
sleep 8
[ "$(notices)" = 1 ] || fail "check 2: a message came again after hc's restart"
[ "$(starts)" = "$before" ] || fail "check 2: the waits' starts moved: $(starts) vs $before"
[ "$(wc -l < "$SCENARIO_OUT")" = "$lines" ] || fail "check 2: the restarts said something again"
echo "check 2: ok, two restarts of the watch and one of hc: no message twice, the waits' starts kept"

# 3 and 4. the reminder at its time, held by a draft until the box is empty
waitfor orch "done" 90
latest=asks
[ "$(cat "$work/ms-allow")" -gt "$(cat "$work/ms-asks")" ] && latest=allow
earliest=allow
[ "$latest" = allow ] && earliest=asks
at "$earliest" 290
sleep 6
[ "$(notices)" = 1 ] || fail "check 4: a reminder came before 5 minutes"
hc keys orch m y space d r a f t >/dev/null || fail "type the draft"
sleep 1
[ "$(box)" = False ] || fail "check 3: fr does not see the draft"
at "$latest" 310
said_for "reminder notice undelivered: the input box of terminal $orch holds text" 30
sleep 4
[ "$(notices)" = 1 ] || fail "check 3: a notice was typed over the draft"
[ "$(box)" = False ] && hc read orch --json | field text | grep -q "my draft" ||
  fail "check 3: the draft did not stay as it was"
hc keys orch ctrl+u >/dev/null || fail "clear the draft"
said_for "reminder notice delivered to $orch" 30
sleep 4
[ "$(notices)" = 2 ] || fail "check 3: the reminder did not arrive once the box was empty"
second="$(last_notice)"
printf '%s\n' "$second" | grep -q -- "- asks (" && printf '%s\n' "$second" | grep -q -- "- allow (" ||
  fail "check 4: the reminder does not name both"
printf '%s\n' "$second" | grep -q "escalation at 15m" || fail "check 4: no reminder's words"
echo "check 3: ok, the draft stayed, the notice was undelivered, then it arrived once the box was empty"

# 5. both forms still open; answering one ends its reminders only
for bid in asks allow; do
  t="t_$bid"
  [ "$(state "${!t}")" = blocked ] && [ "$(state "${!t}" status.kind)" = question ] &&
    [ "$(state "${!t}" status_ms)" = "$(cat "$work/ms-$bid")" ] ||
    fail "check 5: $bid's form is no longer the one that opened"
done
for _ in 1 2 3; do
  [ "$(state "$t_asks")" = blocked ] || break
  hc keys "$t_asks" enter >/dev/null
  sleep 3
done
said_for "wait ended: asks" 30
waitfor orch "done" 90
at allow 890
sleep 6
[ "$(notices)" = 2 ] || fail "check 4: an escalation came before 15 minutes"
at allow 910
said_for "escalation notice delivered to $orch" 30
sleep 4
[ "$(notices)" = 3 ] || fail "check 4: the escalation did not come at 15 minutes"
third="$(last_notice)"
printf '%s\n' "$third" | grep -q -- "- allow (" || fail "check 5: the escalation does not name allow"
printf '%s\n' "$third" | grep -q -- "- asks (" && fail "check 5: the answered wait got a notice"
[ "$(state "$t_allow")" = blocked ] || fail "check 5: allow's form is no longer open"
echo "check 4: ok, nothing before 5 and 15 minutes, the reminder and the escalation after"
echo "check 5: ok, both forms open and unanswered until one was answered; its reminders ended, the other's went on"

# 6. a second question in the answered session
echo 0 > "$SCENARIO_OFFSET"
waitfor "$t_asks" "done" 90
waitfor orch "done" 90
hc send "$t_asks" "Use your ask tool again now to ask me one more question: pick a number, 3 or \
7. Do nothing else." >/dev/null || fail "ask again in asks"
waitfor "$t_asks" blocked 90
state "$t_asks" status.msg > "$work/text-again"
said_for "wait: asks .*new notice delivered to $orch" 30
sleep 4
[ "$(notices)" = 4 ] || fail "check 6: the second question gave no new notice"
last_notice | grep -q -- "- asks (.*reminder at 5m" || fail "check 6: the new notice is not a first one"
echo "check 6: ok, the second question gave a new notice at the first level"

# --- no question text left a session ----------------------------------------------------------
kill "$watcher" 2>/dev/null
wait "$watcher" 2>/dev/null
watcher=""
hc read orch --lines 5000 --json | field text > "$work/orchestrator.txt"
for f in "$work"/text-*; do
  text="$(cat "$f")"
  [ -n "$text" ] || fail "no question's text was captured from ${f##*/text-}: the check would prove nothing"
  if grep -rqF -- "$text" "$SCENARIO_STATE" "$SCENARIO_OUT" "$work/watch.out" "$work/orchestrator.txt"; then
    fail "a question's text left its session"
  fi
done
echo "no text: ok, no question's text in the record, the watch's output or the orchestrator's screen"
echo "--- what the watch said"
cat "$SCENARIO_OUT"
echo 'ok: operator-waits-live'
