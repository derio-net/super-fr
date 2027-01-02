#!/usr/bin/env bash
# Custom parallel work declares its CPUs, and a command that stays above its grant is measured
# and told (spec 2027-01-batch-custom-compute-budget R1, R2, R5-R13; candidate scenario): the
# installed fr's `fr hosts run` with a stand-in `sweep` that starts as many workers as its last
# argument says, against a scratch ledger, a budget of 9 and a share of 5. Then, with the window
# shortened to 6 seconds, one busy job at a time whose 3 grandchildren keep a CPU busy each and
# report their own CPU time; idle jobs; a killed helper; a `--container` one; a stub `docker`;
# nested ones. A stub `sysctl` stands in for free memory (macOS). HOME, XDG_CONFIG_HOME and
# FR_HOST_CACHE_DIR are scratch, and nothing of a reservation this scenario may run under is
# inherited. Every wait is on a condition with a bound, every process it starts is ended before
# it exits, and no helper is left at the end.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
unset FR_COMPUTE_HOLD FR_COMPUTE_CPUS FR_COMPUTE_WAIT PYTEST_XDIST_AUTO_NUM_WORKERS \
  CARGO_BUILD_JOBS UV_CONCURRENT_BUILDS GOMAXPROCS MAKEFLAGS MFLAGS MAKELEVEL
work="$(mktemp -d /tmp/frcpu.XXXXXX)"
bg=()
cleanup() {
  local f
  for pid in "${bg[@]}"; do kill -KILL "$pid" 2>/dev/null || true; done
  for f in "$work"/state/run/* "$work"/state/cpu/*; do
    [ -e "$f" ] && kill -KILL "${f##*.}" 2>/dev/null || true
  done
  [ -e "$work/state/left.pid" ] && kill -KILL "$(cat "$work/state/left.pid")" 2>/dev/null
  [ -e "$work/state/docker.pid" ] && kill -KILL "$(cat "$work/state/docker.pid")" 2>/dev/null
  [ -n "${PY:-}" ] && "$PY" "$HELPER" kill-helpers 2>/dev/null
  rm -rf "$work"
}
trap cleanup EXIT
export HOME="$work/home" XDG_CONFIG_HOME="$work/config" FR_HOST_CACHE_DIR="$work/host"
export STATE="$work/state"
mkdir -p "$HOME" "$XDG_CONFIG_HOME/fr" "$STATE" "$work/bin" "$work/sysctl"
printf 'schema_version: 1\nbudget: 9\nper_command: 5\n' > "$XDG_CONFIG_HOME/fr/compute.yaml"
PY="$(candidate_python)"
HELPER="$here/fixtures/host-overuse.py"
export SCENARIO_PY="$PY" SCENARIO_HELPER="$HELPER"
stub() { printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" %s "$@"\n' "$2" > "$1"; chmod +x "$1"; }
stub "$work/bin/sweep" sweep
stub "$work/sysctl/sysctl" stub-sysctl
export PATH="$work/bin:$PATH"
[ "$(uname -s)" = Darwin ] && export PATH="$work/sysctl:$PATH"
helper() { "$PY" "$HELPER" "$@" || fail "helper $* exited $?"; }
# start <stderr> <command...>: the command in the background, its pid in PID
start() {
  local err="$1"
  shift
  "$@" 2>"$err" >/dev/null & PID=$!
  bg+=("$PID")
}
release() { : > "$STATE/release-$1"; }
ends() { wait "$1"; local rc=$?; [ "$rc" -eq "$2" ] || fail "$3 (exit $rc)"; }  # ends <pid> <status> <what>
told() { grep -Ec 'reserved for sweep|CPUs asked' "$1"; }  # the lines of R1 and R2 in a stderr

# -- two elastic sweeps side by side: 5 and 4 workers (R1, R2) ------------------------------
start "$STATE/a.err" env TAG=a fr hosts run --cpus 1-6 -- sweep pages '{cpus}'; A=$PID
helper wait-live a 5
start "$STATE/b.err" env TAG=b fr hosts run --cpus 1-6 -- sweep pages '{cpus}'; B=$PID
helper wait-live b 4
expect_grep '^pages 5$' "$(cat "$STATE/a.argv")" "the first sweep is given 5"
expect_grep '^pages 4$' "$(cat "$STATE/b.argv")" "the second sweep is given the 4 left"
expect_grep 'asked 6, least 1: granted 5 of 9 CPUs; lowered: \{cpus\} -> 5' "$(cat "$STATE/a.err")" \
  "the first is told what it asked and got"
expect_grep '^granted=9 live=9$' "$(helper sample)" "two sweeps hold 9 of 9, and 9 workers run"
[ "$(told "$STATE/a.err")" -eq 0 ] && [ "$(told "$STATE/b.err")" -eq 0 ] ||
  fail "a declared sweep was told to declare"

# -- a fixed one waits, one above the share is refused (R3) ---------------------------------
start "$STATE/c.err" env TAG=c fr hosts run --cpus 4 -- sweep pages 4; C=$PID
helper wait-waiters 1
expect_grep 'waiting: 0 of 9 CPUs are free, and it needs 4' "$(cat "$STATE/c.err")" \
  "the fixed sweep is told why it waits"
run_fr out hosts run --cpus 6 -- env TAG=refused sweep pages 6
require_exit 2 "$out"
expect_grep 'refused: it needs at least 6 CPUs, above the most one command gets, 5' "$out" \
  "a fixed sweep above the share is refused at once"
[ ! -e "$STATE/refused.argv" ] || fail "the refused sweep ran"
release a
ends "$A" 0 "the first sweep did not end well"
helper wait-live c 4
expect_grep '^pages 4$' "$(cat "$STATE/c.argv")" "the fixed sweep runs its 4 once they are free"
release b; release c
ends "$B" 0 "the second sweep did not end well"; ends "$C" 0 "the fixed sweep did not end well"
[ "$(told "$STATE/c.err")" -eq 0 ] || fail "a fixed sweep was told to declare"

# -- an undeclared sweep starts its own 6 on a grant of 1 and is told once (R1) -------------
start "$STATE/d.err" env TAG=d fr hosts run -- sweep pages 6; D=$PID
helper wait-live d 6
expect_grep '^granted=1 live=6$' "$(helper sample)" "the undeclared sweep holds 1 and runs 6"
expect_grep 'asked 1, least 1: granted 1 of 9 CPUs$' "$(cat "$STATE/d.err")" "it is granted 1"
expect_grep '^fr hosts run: 1 CPU is reserved for sweep\. If it works in parallel, stop it and declare that: `fr hosts run --cpus MIN-MAX -- …`, with `\{cpus\}` where it takes its worker count$' \
  "$(cat "$STATE/d.err")" "the undeclared sweep is told how to declare"
[ "$(told "$STATE/d.err")" -eq 1 ] || fail "the undeclared sweep was not told exactly once"
release d
ends "$D" 0 "the undeclared sweep did not end well"

# -- a range granted in part with nothing on the line that follows it (R2) ------------------
release e
run_fr out hosts run --cpus 1-6 -- env TAG=e sweep pages 1
require_exit 0 "$out"
expect_grep 'sweep was granted 5 of the 6 CPUs asked, and nothing on its command line follows the grant' \
  "$out" "a range granted in part without {cpus} is told that nothing follows the grant"

# -- a serial one runs on 1 CPU (R3) -------------------------------------------------------
release serial
run_fr out hosts run -- env TAG=serial sweep 1
require_exit 0 "$out"
expect_grep 'granted 1 of 9 CPUs' "$out" "the serial script runs on 1 CPU"

# -- one nested in a grant gets a share of it (R1) ------------------------------------------
start "$STATE/n.err" env TAG=n fr hosts run --cpus 4 -- fr hosts run --cpus 1-6 -- sweep pages '{cpus}'
N=$PID
helper wait-live n 4
expect_grep '^pages 4$' "$(cat "$STATE/n.argv")" "the inner sweep gets the outer grant"
expect_grep '^granted=4 live=4$' "$(helper sample)" "the inner sweep never adds to the host's total"
run_fr out hosts capacity
expect_grep 'cpu-[0-9a-f]{16}  sweep  .*asked 6, granted 4' "$out" "the inner sweep holds the outer grant"
expect_grep '^ +inside cpu-[0-9a-f]{16}$' "$out" "the inner sweep names its outer hold"
[ "$(told "$STATE/n.err")" -eq 0 ] || fail "a nested declared sweep was told to declare"
release n
ends "$N" 0 "the nested sweep did not end well"
run_fr out hosts capacity  # frees what is left of the ended sweeps
expect_grep '^CPUs: 0 of 9 granted, 9 free' "$out" "every sweep that ended freed its CPUs"

# -- one started without fr hosts run runs and is in no holder's line -----------------------
TAG=bare sweep pages 3 >/dev/null 2>&1 & X=$!; bg+=("$X")
helper wait-live bare 3
run_fr out hosts capacity
require_exit 0 "$out"
expect_grep '^CPUs: 0 of 9 granted, 9 free' "$out" "a sweep without fr hosts run is not counted"
refuse_grep 'sweep' "$out" "a sweep without fr hosts run is in no holder's line"
release bare
ends "$X" 0 "the bare sweep did not end well"

# -- what a command really uses, with a window of 6 seconds (R5-R13) ------------------------
export FR_COMPUTE_OVERUSE_SECONDS=6
stub "$work/bin/busy-job" busy-job
stub "$work/bin/idle-job" idle-job
# its program is named docker, as the real one's is; a renamed `sleep` refuses that name on
# Ubuntu 26.04, where all core tools are one program
ln -s "$("$PY" -c 'import os, sys; print(os.path.realpath(sys.executable))')" "$work/bin/docker"
holds_in() { grep -Eo 'cpu-[0-9a-f]{16}' "$1" | awk '!seen[$0]++'; }  # in the order told
hold_in() { holds_in "$1" | sed -n "${2:-1}p"; }
use_of() { "$PY" "$HELPER" use "$1" || fail "no use of $1"; }
use_in() { "$PY" "$HELPER" use-in "$1" <<< "$2" || fail "no use of $1"; }  # in a --json

# one busy job granted 1: its 3 grandchildren keep 3 CPUs busy; a secret argument, a directory
mkdir -p "$work/private-dir-7f3a"
(cd "$work/private-dir-7f3a" && exec env TAG=busy fr hosts run -- busy-job SECRET-TOKEN-5e1) \
  2>"$STATE/busy.err" >/dev/null &
BUSY=$!
bg+=("$BUSY")
helper wait-text "$STATE/busy.err" 'is over its grant' 60
BH="$(hold_in "$STATE/busy.err")"
read -r state used _ <<< "$(use_of "$BH")"
[ "$state" = over ] || fail "the busy job is $state, not over"
real="$(helper rate busy)"
"$PY" -c 'import sys; x, r = map(float, sys.argv[1:]); sys.exit(not (r > 1.5 and 0.5 * r <= x <= 1.2 * r + 0.3))' \
  "$used" "$real" || fail "the use shown, $used CPUs, does not follow what the workers report: $real"
run_fr out hosts capacity
require_exit 0 "$out"
expect_grep "^ +over its grant for [0-9]+s: uses at least [0-9.]+ CPUs of 1 granted \(last [0-9]+s\); start it again with \`--cpus 1-5\` and \`\{cpus\}\` where it takes its worker count, or make it run fewer workers$" \
  "$out" "capacity shows the overuse, since when and what to do"
expect_grep "^fr hosts run: $BH: busy-job is over its grant for [0-9]+s: uses at least [0-9.]+ CPUs of 1 granted \(last [0-9]+s\); start it again with \`--cpus 1-5\`" \
  "$(cat "$STATE/busy.err")" "the warning names the hold, the program, the CPUs and what to do"
: > "$STATE/idle-busy"
helper wait-text "$STATE/busy.err" 'is back within its grant' 60
[ "$(grep -c 'is over its grant' "$STATE/busy.err")" -eq 1 ] || fail "not one warning"
[ "$(grep -c 'is back within its grant' "$STATE/busy.err")" -eq 1 ] || fail "not one line at its end"
refuse_grep 'SECRET-TOKEN|private-dir' "$(cat "$STATE/busy.err")" \
  "a line on stderr holds an argument or the directory"
release busy
ends "$BUSY" 0 "the busy job did not end well"

# many idle children while a process that reserved nothing is busy; a stub docker beside them
"$PY" "$HELPER" spin spin & SPIN=$!
bg+=("$SPIN")
start "$STATE/idle.err" env TAG=idle fr hosts run -- idle-job 40; IDLE=$PID
start "$STATE/dock.err" fr hosts run -- sh -c "docker -I -S -c 'import time; time.sleep(60)' & echo \$! > '$STATE/docker.pid'; wait"
DOCK=$PID
helper wait-text "$STATE/idle.err" 'granted 1 of' 30
helper wait-text "$STATE/dock.err" 'granted 1 of' 30
IH="$(hold_in "$STATE/idle.err")"
DH="$(hold_in "$STATE/dock.err")"
helper wait-use "$IH" within
helper wait-use "$DH" unknown "docker runs in it"
refuse_grep 'is over its grant' "$(cat "$STATE/idle.err")" "idle processes were taken for use"
run_fr out hosts capacity
expect_grep "^ +uses at least [0-9.]+ CPUs of 1 granted \(last [0-9]+s\)$" "$out" \
  "capacity shows the use of one that is not over"
release idle
release spin
kill -TERM "$(cat "$STATE/docker.pid")"
ends "$IDLE" 0 "the idle job did not end well"
ends "$DOCK" 0 "the docker job did not end well"
wait "$SPIN"

# a killed helper is unknown at once; a --container one is unknown
start "$STATE/k.err" env TAG=k fr hosts run -- sweep pages 1; K=$PID
start "$STATE/box.err" env TAG=box fr hosts run --container -- sweep pages 1; BOX=$PID
helper wait-live k 1
helper wait-live box 1
KH="$(hold_in "$STATE/k.err")"
kill -KILL "$(helper helper-of "$K")"  # fr became the command, so its pid is still K
read -r state _ _ reason <<< "$(use_of "$KH")"
[ "$state" = unknown ] && [[ "$reason" == *"is gone"* ]] || fail "a killed helper reads $state $reason"
run_fr out hosts capacity
expect_grep "^ +use unknown: the helper that measured it is gone$" "$out" "a killed helper is told"
expect_grep "^ +use unknown: it was started with --container, and fr does not measure it$" \
  "$out" "a --container one is unknown"

# one nested in a measured one names it; one in a program that reserved for itself is measured
start "$STATE/nest.err" env TAG=nest fr hosts run --cpus 2 -- fr hosts run -- sweep pages 1
NEST=$PID
start "$STATE/own.err" env TAG=own "$PY" "$HELPER" own-reserve fr hosts run -- sweep pages 1
OWN=$PID
helper wait-live nest 1
helper wait-live own 1
NO="$(hold_in "$STATE/nest.err" 1)"
NI="$(hold_in "$STATE/nest.err" 2)"
OI="$(hold_in "$STATE/own.err")"
OO="$(helper parent "$OI")"
run_fr out hosts capacity
expect_grep "^ +use: measured in $NO, the reservation around it$" "$out" "the nested one names the outer one"
json="$(fr hosts capacity --json)" || fail "fr hosts capacity --json exited $?"
read -r _ _ inside _ <<< "$(use_in "$NI" "$json")"
[ "$inside" = "$NO" ] || fail "--json does not name $NO as measuring the nested one: $inside"
read -r state _ _ <<< "$(use_in "$OI" "$json")"
[ "$state" = measuring ] || [ "$state" = within ] || fail "the one inside a program's own reservation is $state"
read -r state _ _ reason <<< "$(use_in "$OO" "$json")"
[ "$state" = unknown ] && [ "$reason" = "nothing measures it" ] || fail "the program's own is $state $reason"
release k; release box; release nest; release own
ends "$K" 0 "the sweep of the killed helper did not end well"
ends "$BOX" 0 "the --container sweep did not end well"
ends "$NEST" 0 "the nested sweep did not end well"
ends "$OWN" 0 "the sweep inside a program's own reservation did not end well"

# a piped command ends with it, while what it left behind lives on with its streams closed
(fr hosts run -- sh -c "sleep 60 </dev/null >/dev/null 2>&1 & echo \$! > '$STATE/left.pid'; echo piped" \
  2>&1 | cat > "$STATE/piped.out"; echo done > "$STATE/piped.done") &
bg+=("$!")
helper wait-text "$STATE/piped.done" '^done$' 20
expect_grep '^piped$' "$(cat "$STATE/piped.out")" "the piped command ran"
kill -0 "$(cat "$STATE/left.pid")" || fail "what the piped command left behind is gone"
kill -KILL "$(cat "$STATE/left.pid")"

# what a command left behind is measured on, and nothing more is written to its stderr
run_left() { TAG=left fr hosts run -- sh -c 'busy-job </dev/null >/dev/null 2>&1 &' 2>"$STATE/left.err"; }
run_left || fail "the command that leaves a busy job behind exited $?"
helper wait-use "$(hold_in "$STATE/left.err")" over
refuse_grep 'is over its grant' "$(cat "$STATE/left.err")" "a line came after the command had ended"
release left

helper wait-no-helper
echo 'ok: host-overuse'
