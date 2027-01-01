#!/usr/bin/env bash
# Custom parallel work declares its CPUs (spec 2027-01-batch-custom-compute-budget R1, R2;
# candidate scenario): the installed fr's `fr hosts run` with a stand-in `sweep` that starts as
# many workers as its last argument says, against a scratch ledger, a budget of 9 and a share
# of 5. A stub `sysctl` stands in for free memory (macOS). HOME, XDG_CONFIG_HOME and
# FR_HOST_CACHE_DIR are scratch, and nothing of a reservation this scenario may run under is
# inherited. Every wait is on a condition with a bound, and every process it starts is ended
# before it exits.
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
  for f in "$work"/state/run/*; do
    [ -e "$f" ] && kill -KILL "${f##*.}" 2>/dev/null || true
  done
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

echo 'ok: host-overuse'
