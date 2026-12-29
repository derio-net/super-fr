#!/usr/bin/env bash
# Row visible-worker-live (spec 2026-12-batch-herdr-visible-workers, Verification): the live
# walk. Real hc, a real Herdr window and real omp workers, ALL disposable: the walk starts its
# own hc core (its own HC_SESSION and scratch XDG_* folders) and its own window (its own
# HERDR_APP_HOME), and ends both, and its scratch folders, on every exit. It never uses the
# operator's core, window or workers: before it creates anything it proves the core it reaches
# is new and empty (up for seconds, no terminal, live or finished) and, given the operator's
# core id in FRHV_OPERATOR_CORE, that it is another one. It never sends keys or pointer events
# to the display and never stops a process by name. With no herdr-app, hc or omp, or no
# display, it says the walk is owed and exits 3: it never passes without a window.
#
# fr runs as a hidden child of a terminal that has a pane, as a real driver does. The three
# batches are dispatched through the installed runner class (`load_runner("herdr-core")`, its
# dispatch and show_sessions, what `fr triage batch dispatch` calls); every driver pass is the
# installed `fr triage batch drive --once --yes` against the fake forge of
# merge-train-label-gate. The checks:
#   1. three batches started together: three named tabs, three addresses, one launch each;
#   2. a draft in one worker's input box and an unanswered omp form in another are unchanged
#      after every later step;
#   3. the shown space, tab and focused pane are the same before and after each step;
#   4. a new driver process: no new tab, no new terminal, the same addresses; a tab the
#      operator renamed or moved keeps its name and place;
#   5. a parked worker returns to a tab;
#   6. a worker whose shell is killed: its terminal is `finished` and its tab goes;
#   7. the window closed: the dispatch succeeds and says why with `hc attach`; the window
#      opened again, the next pass shows that worker.
# Usage: herdr-visible-live.sh (from a fresh `git init` directory, the candidate's fr first on
# PATH). Model: FRHV_MODEL (default anthropic/claude-haiku-4-5).
set -u
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

owed() {
  echo "OWED: the herdr-visible-live walk cannot run here: $1."
  echo "It needs hc, herdr-app and omp on PATH and a display; it starts a disposable hc core"
  echo "and Herdr window of its own and never touches the operator's. Nothing was started."
  exit 3
}
command -v herdr-app >/dev/null 2>&1 || owed "no herdr-app on PATH"
command -v hc >/dev/null 2>&1 || owed "no hc on PATH"
command -v omp >/dev/null 2>&1 || owed "no omp on PATH"
case "$(uname -s)" in
  Darwin) [ "$(launchctl managername 2>/dev/null)" = Aqua ] || owed "no display (no Aqua session)" ;;
  *) [ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ] || owed "no display" ;;
esac

. "$here/_common.sh"
. "$here/_visible_forge.sh"
scenario_require_fresh_repo
MODEL="${FRHV_MODEL:-anthropic/claude-haiku-4-5}"

# The disposable environment: short socket paths under /tmp, nothing inherited from a terminal.
root="$(mktemp -d /tmp/frhvl.XXXXXX)" || fail "scratch folder"
unset HC_TERMINAL_ID HC_TERMINAL_SOCKET HC_SCOPE HC_SOCKET HERDR_ENV HERDR_SOCKET_PATH
export HC_SESSION="frhvl$$" XDG_STATE_HOME="$root/s" XDG_CONFIG_HOME="$root/c" \
  XDG_RUNTIME_DIR="$root/r" XDG_DATA_HOME="$root/d" HERDR_APP_HOME="$root/a"
mkdir -p "$XDG_STATE_HOME" "$XDG_CONFIG_HOME" "$XDG_RUNTIME_DIR" "$XDG_DATA_HOME" "$HERDR_APP_HOME"
APP=""
OURS=""  # set once the core is proven ours: only then is it stopped
world=""  # set once the walk made it: an inherited `world` is never removed
n=0  # the hidden runs so far: the last one's output is evidence when the walk fails
cleanup() {
  local rc=$?
  if [ "$rc" -ne 0 ] && [ -d "$root" ]; then  # the evidence, before it is removed
    for log in "$root/app.log" "$root/run.$n"; do
      [ -s "$log" ] || continue
      echo "--- the end of $(basename "$log"):" >&2
      tail -n 30 "$log" | sed "s#$HOME#~#g" >&2
    done
  fi
  if [ -n "$OURS" ]; then
    for t in $(hc ls --json 2>/dev/null | jq -r '.terminals[].address' 2>/dev/null); do
      hc kill "$t" >/dev/null 2>&1
    done
  fi
  for pid in $APP; do kill "$pid" 2>/dev/null; done
  for pid in $APP; do wait "$pid" 2>/dev/null; done
  [ -n "$OURS" ] && hc server stop >/dev/null 2>&1
  rm -rf "$root" ${world:+"$world"}
}
trap cleanup EXIT

status="$(hc server status --json)" || fail "hc server status"
core="$(printf '%s' "$status" | jq -r '.core.id // empty')"
[ -n "$core" ] || fail "hc gave no core id; refusing"
if [ -n "${FRHV_OPERATOR_CORE:-}" ] && [ "$core" = "$FRHV_OPERATOR_CORE" ]; then
  fail "the core reached is the operator's ($core); refusing before creating anything"
fi
read -r live finished uptime < <(printf '%s' "$status" | jq -r '"\(.live) \(.finished) \(.uptime_ms)"')
[ "$live" = 0 ] && [ "$finished" = 0 ] && [ "$uptime" -lt 60000 ] \
  || fail "the core reached is not new and empty (live $live, finished $finished, up ${uptime}ms); refusing"
OURS=1
echo "core: a new, empty core of this walk's own"
echo "versions: $(hc --version), $(herdr-app --version), omp $(omp --version 2>&1 | tail -1), $(fr --version), model $MODEL"

app_up() {  # wait until the window answers `ls`
  for _ in $(seq 1 40); do herdr-app ls >/dev/null 2>&1 && return 0; sleep 0.5; done
  return 1
}
herdr-app >"$root/app.log" 2>&1 &
APP="$!"
app_up || fail "the walk's own Herdr window did not answer"
echo "window: the walk's own, open"

world="$(mktemp -d /tmp/frhvw.XXXXXX)"
visible_forge "$world"
fix="$PWD"

# The operator's terminal: a pane of the walk's window (a new space when the window has none).
P="$(herdr-app ls | jq -r '[.spaces[].tabs[].terminals[].terminal][0] // empty')"
if [ -z "$P" ]; then
  herdr-app do space.new --name walk --folder "$fix" >/dev/null || fail "a space for the walk"
  sleep 2
  P="$(herdr-app ls | jq -r '[.spaces[].tabs[].terminals[].terminal][0] // empty')"
fi
[ -n "$P" ] || fail "the window lists no terminal to drive from"
hc get "$P" --json | jq -e '.labels["herdr.space"]' >/dev/null || fail "the pane's terminal has no herdr.space"
echo "driver pane: $P"

# Everything fr runs, runs in a hidden child of $P, as a real driver does.
cat > "$root/env.sh" <<EOF
export PATH='$PATH' HOME='$HOME' HC_SESSION='$HC_SESSION' XDG_STATE_HOME='$XDG_STATE_HOME'
export XDG_CONFIG_HOME='$XDG_CONFIG_HOME' XDG_RUNTIME_DIR='$XDG_RUNTIME_DIR'
export XDG_DATA_HOME='$XDG_DATA_HOME' HERDR_APP_HOME='$HERDR_APP_HOME'
export FR_HOST_ID='$FR_HOST_ID' FR_FORGE_API='$FR_FORGE_API' FAKE_GH_LOG='$FAKE_GH_LOG'
export FAKE_FORGE='$FAKE_FORGE' GIT_CONFIG_GLOBAL='$GIT_CONFIG_GLOBAL' COLUMNS=200 NO_COLOR=1
export FR_SKIP_MIGRATION=1 GIT_TERMINAL_PROMPT=0 FRHV_MODEL='$MODEL'
export FR_HERDR_CACHE_DIR='$root/cache' FR_TRIAGE_LOCK_DIR='$root/cache/locks' XDG_CACHE_HOME='$root/x'
EOF
hidden() {  # hidden <command...>: run it in a new hidden child of $P; its output in `out`
  n=$((n + 1))
  local log="$root/run.$n" rc="$root/rc.$n" t
  printf '#!/usr/bin/env bash\n. %q\ncd %q\n"$@" > %q 2>&1\necho $? > %q\n' \
    "$root/env.sh" "$fix" "$log" "$rc" > "$root/run.$n.sh"
  t="$(hc run --bg --parent "$P" --no-notify --cwd "$fix" --name "walk-drive-$n" --json \
    -- bash "$root/run.$n.sh" "$@" | jq -r .address)" || fail "start the hidden driver"
  for _ in $(seq 1 600); do [ -f "$rc" ] && break; sleep 0.5; done
  [ -f "$rc" ] || fail "the hidden driver $t did not end within 300 seconds"
  out="$(cat "$log")"; RC="$(cat "$rc")"
  hc rm "$t" >/dev/null 2>&1
}
walk_drive() {  # one real driver pass, hidden; only its documented exit codes pass (R6, R8)
  hidden fr triage batch drive --once --yes --keep-sessions --repo "$repo" --dir "$state" \
    --checkout "$repo=$fix"
  # The fake forge serves one issue, #1074: the claim refresh of the members of b2 to b4
  # (#1075-#1077) fails there, and the pass exits 1, "a forge write failed". That is the only
  # exit 1 accepted: any other failed line, or one without these, fails the walk.
  local failed
  failed="$(printf '%s\n' "$out" | grep -E ': failed: ' || true)"
  if [ "$RC" = 1 ] && [ -n "$failed" ] && ! printf '%s\n' "$failed" | grep -vqE \
    '^refresh super-fr#107[5-7] \(b[2-4]\): failed: fake gh: no capture for: gh api repos/derio-net/super-fr/issues/107[5-7]/comments'; then
    echo "pass: exit 1 only for the fake forge's missing #1075-#1077 (a fixture limit)"
    RC=0
  fi
  pass_ok
}
cat > "$root/dispatch.py" <<'EOF'
"""Dispatch batches through the installed herdr-core runner, then show them together."""
import os
import sys

from fr_dispatch.registry import load_runner
from fr_dispatch.testing import run_item

print(f"driver terminal: {os.environ.get('HC_TERMINAL_ID')}")
runner = load_runner("herdr-core")
items = []
for spec in sys.argv[1:]:
    run, issue, brief = spec.split(":", 2)
    items.append(run_item("derio-net/super-fr", f"batch-{run}", harness="omp",
                          model=os.environ["FRHV_MODEL"], brief=brief, branch=f"feat/batch-{run}",
                          checkout=os.getcwd(), tab=f"{run} #{issue}"))
for item in items:
    print(f"dispatched {item.id} {runner.dispatch(item)}")
for view in runner.show_sessions(items).values():
    print(f"view {view.item} visible={view.visible} handle={view.handle} tab={view.tab!r} "
          f"reason={view.reason!r} warnings={list(view.warnings)}")
EOF
PY="$(candidate_python)"

# Reads of the walk's own window and core.
focus() { herdr-app status | jq -c '[.space, .tab, .focused_pane]'; }
tab_of() { herdr-app ls | jq -c --arg t "$1" \
  '[.spaces[] as $s | $s.tabs | to_entries[] | select(any(.value.terminals[]; .terminal == $t))
    | {space: $s.id, name: .value.name, position: (.key + 1)}][0]'; }
addr_of() { hc ls --label "fr_item=derio-net/super-fr/run/batch-$1" --json | jq -r '.terminals[].address'; }
screen() { hc read "$1" --json | jq -r .text; }
tabs() { herdr-app ls | jq '[.spaces[].tabs[]] | length'; }
terms() { hc ls --json | jq '.terminals | length'; }
same_focus() {  # check 3
  [ "$(focus)" = "$FOCUS" ] || fail "the shown space, tab or focused pane changed: $FOCUS -> $(focus)"
}
unchanged() {  # check 2
  screen "$B1" | grep -q frdraft || fail "the draft in $B1 is gone"
  screen "$B2" | grep -q "Proceed with the walk" || fail "the unanswered form in $B2 is gone"
}

# 1. Three batches started together.
FOCUS="$(focus)"
hidden "$PY" "$root/dispatch.py" \
  "b1:1074:Reply with the single word OK and nothing else." \
  "b2:1075:Call your ask tool once with the question 'Proceed with the walk?' and the options yes and no, then wait for the answer. Do nothing else." \
  "b3:1076:Reply with the single word OK and nothing else."
echo "$out"
[ "$RC" = 0 ] || fail "the dispatch failed"
expect_grep "driver terminal: t" "$out" "fr runs in an hc terminal"
B1="$(addr_of b1)"; B2="$(addr_of b2)"; B3="$(addr_of b3)"
for b in b1 b2 b3; do
  [ "$(addr_of $b | wc -l | tr -d ' ')" = 1 ] || fail "$b has not exactly one terminal (one launch each)"
done
[ "$(printf '%s\n' "$B1" "$B2" "$B3" | sort -u | wc -l | tr -d ' ')" = 3 ] || fail "three addresses"
same_focus
for pair in "$B1:b1 #1074" "$B2:b2 #1075" "$B3:b3 #1076"; do
  t="${pair%%:*}"; want="${pair#*:}"
  [ "$(tab_of "$t" | jq -r .name)" = "$want" ] || fail "$t's tab is not named $want: $(tab_of "$t")"
  [ "$(hc get "$t" --json | jq .keep)" = false ] || fail "$t keeps hc's keep on"
done
echo "check 1: three named tabs ($(tab_of "$B1"), $(tab_of "$B2"), $(tab_of "$B3")), three addresses, one launch each"

# The draft and the form (check 2): b1's turn ends; its box gets a draft; b2 asks.
for _ in $(seq 1 120); do
  s1="$(hc get "$B1" --json | jq -r '.status.state // empty')"
  [ "$s1" = done ] || [ "$s1" = idle ] && break; sleep 1
done
hc keys "$B1" -- f r d r a f t >/dev/null || fail "type the draft"
for _ in $(seq 1 120); do screen "$B2" | grep -q "Proceed with the walk" && break; sleep 1; done
sleep 1
unchanged
echo "check 2 baseline: a draft in $B1's box, an unanswered form in $B2 ($(hc get "$B2" --json | jq -c .status))"
FOCUS="$(focus)"

# 4. The operator renames b2's tab and moves b3's; a new driver process changes nothing.
herdr-app do tab.rename --id "$(herdr-app ls | jq -r --arg t "$B2" '.spaces[].tabs[] | select(any(.terminals[]; .terminal == $t)) | .id')" --name mine >/dev/null
herdr-app do tab.move --id "$(herdr-app ls | jq -r --arg t "$B3" '.spaces[].tabs[] | select(any(.terminals[]; .terminal == $t)) | .id')" --index 1 >/dev/null
sleep 1
FOCUS="$(focus)"
before_tabs="$(tabs)"; before_terms="$(terms)"; moved="$(tab_of "$B3")"
cat > "$state/judgements.yaml" <<EOF
schema: 9
tiers: [{n: 1, title: Now}]
issues:
  super-fr#1074: {tier: 1}
  super-fr#1075: {tier: 1}
  super-fr#1076: {tier: 1}
  super-fr#1077: {tier: 1}
batches:
  - {id: b1, title: b1, ids: ["super-fr#1074"], wave: 1, events: [{kind: dispatch, at: $(date -u +%FT%TZ), runner: herdr-core, handle: $B1, branch: feat/batch-b1}]}
  - {id: b2, title: b2, ids: ["super-fr#1075"], wave: 1, events: [{kind: dispatch, at: $(date -u +%FT%TZ), runner: herdr-core, handle: $B2, branch: feat/batch-b2}]}
  - {id: b3, title: b3, ids: ["super-fr#1076"], wave: 1, events: [{kind: dispatch, at: $(date -u +%FT%TZ), runner: herdr-core, handle: $B3, branch: feat/batch-b3}]}
EOF
walk_drive
echo "$out" | tail -5
same_focus; unchanged
[ "$(tabs)" = "$before_tabs" ] || fail "a driver pass opened or closed a tab"
[ "$(terms)" = "$before_terms" ] || fail "a driver pass started or ended a terminal"
[ "$(addr_of b1) $(addr_of b2) $(addr_of b3)" = "$B1 $B2 $B3" ] || fail "the addresses changed"
[ "$(tab_of "$B2" | jq -r .name)" = mine ] || fail "the operator's tab name was changed"
[ "$(tab_of "$B3")" = "$moved" ] || fail "the moved tab did not keep its place: $moved -> $(tab_of "$B3")"
echo "check 4: a new driver process: $before_tabs tabs, $before_terms terminals, the same addresses; 'mine' and the moved tab ($moved) stay"
echo "checks 2 and 3: unchanged after the pass"

# 5. The operator parks b1's worker; the next pass shows it again.
herdr-app do terminal.park --terminal "$B1" >/dev/null || fail "park"
sleep 2
[ "$(tab_of "$B1")" = null ] || fail "the park left $B1 in a tab"
FOCUS="$(focus)"
walk_drive
[ "$(tab_of "$B1" | jq -r .name)" = "b1 #1074" ] || fail "the parked worker is not back in a named tab: $(tab_of "$B1")"
same_focus; unchanged
echo "check 5: the parked worker $B1 is back in $(tab_of "$B1"); checks 2 and 3 hold"

# 6. b3's shell is killed: keep is off, so the terminal ends and its tab goes.
FOCUS="$(focus)"
shell="$(hc get "$B3" --json | jq -r .pid)"; front="$(hc get "$B3" --json | jq -r '.foreground.pid // empty')"
kill -9 "$shell" || fail "kill $B3's shell"
for _ in $(seq 1 20); do [ "$(hc get "$B3" --json 2>/dev/null | jq -r .state)" = finished ] && break; sleep 0.5; done
[ -n "$front" ] && [ "$front" != "$shell" ] && kill "$front" 2>/dev/null
[ "$(hc get "$B3" --json | jq -r .state)" = finished ] || fail "$B3 is not finished: $(hc get "$B3" --json | jq -c '[.state, .keep]')"
sleep 1
[ "$(tab_of "$B3")" = null ] || fail "the finished worker's tab stayed"
unchanged
echo "check 6: $B3 is finished and its tab is gone"

# 7. The window closed: a dispatch says why; the window again: the next pass shows it.
herdr-app do window.close >/dev/null || fail "close the window"
sleep 1
hidden "$PY" "$root/dispatch.py" "b4:1077:Reply with the single word OK and nothing else."
echo "$out"
[ "$RC" = 0 ] || fail "a dispatch with no window failed"
B4="$(addr_of b4)"
expect_grep "visible=False.*hc attach $B4" "$out" "the dispatch says why and how to reach the worker"
hc get "$B4" --json | jq -e '.labels["herdr.space"] == null' >/dev/null || fail "a label was written with no window"
# The window again: the walk's own app is quit by its pid and started anew, as a person
# reopening Herdr does; its terminals live on in hc meanwhile.
for pid in $APP; do kill "$pid" 2>/dev/null; wait "$pid" 2>/dev/null; done
herdr-app >>"$root/app.log" 2>&1 &
APP="$!"
app_up || fail "the window did not come back"
sleep 2
FOCUS="$(focus)"
printf '  - {id: b4, title: b4, ids: ["super-fr#1077"], wave: 1, events: [{kind: dispatch, at: %s, runner: herdr-core, handle: %s, branch: feat/batch-b4}]}\n' \
  "$(date -u +%FT%TZ)" "$B4" >> "$state/judgements.yaml"
walk_drive
[ "$(tab_of "$B4" | jq -r .name)" = "b4 #1077" ] || fail "the next pass did not show $B4: $(tab_of "$B4")"
same_focus; unchanged
echo "check 7: with no window the dispatch said why with \`hc attach $B4\`; the window back, the next pass showed it in $(tab_of "$B4")"
echo "ok: herdr-visible-live"
