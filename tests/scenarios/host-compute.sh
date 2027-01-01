#!/usr/bin/env bash
# One CPU budget per host (spec 2026-12-batch-compute-admission R1-R12; candidate scenario):
# the installed fr's `fr hosts run` with real processes against a scratch ledger, a budget of 9
# and a share of 5. A stand-in `pytest` starts as many workers as its `-n` says, a real `make`
# runs real jobs, a stub `docker` stands in for a container command, and a stub `sysctl` (macOS)
# or a stand-in `/proc/meminfo` (Linux) for the host's memory. HOME, XDG_CONFIG_HOME and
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
  local f one two
  for pid in "${bg[@]}"; do kill -KILL "$pid" 2>/dev/null || true; done
  for f in "$work"/state/run/* "$work"/state/*.split; do
    [ -e "$f" ] || continue
    case "$f" in
      *.split) read -r one two < "$f"; kill -KILL "$one" "$two" 2>/dev/null || true ;;
      *) kill -KILL "${f##*.}" 2>/dev/null || true ;;
    esac
  done
  rm -rf "$work"
}
trap cleanup EXIT
export HOME="$work/home" XDG_CONFIG_HOME="$work/config" FR_HOST_CACHE_DIR="$work/host"
export STATE="$work/state"
mkdir -p "$HOME" "$XDG_CONFIG_HOME/fr" "$STATE" "$work/bin" "$work/sysctl"
printf 'schema_version: 1\nbudget: 9\nper_command: 5\n' > "$XDG_CONFIG_HOME/fr/compute.yaml"
PY="$(candidate_python)"
HELPER="$here/fixtures/host-compute.py"
export SCENARIO_PY="$PY" SCENARIO_HELPER="$HELPER"
stub() { printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" %s "$@"\n' "$2" > "$1"; chmod +x "$1"; }
stub "$work/bin/pytest" stub-pytest
stub "$work/bin/docker" stub-docker
stub "$work/sysctl/sysctl" stub-sysctl
export PATH="$work/bin:$PATH"
# The host's own memory never makes a step wait: $STUB_MEMORY percent of it is free, 60 unless
# set (R7 below). macOS reads it through sysctl; Linux from /proc/meminfo, which every python
# started here is given this way.
if [ "$(uname -s)" = Darwin ]; then
  export PATH="$work/sysctl:$PATH"
else
  mkdir "$work/python"
  cat > "$work/python/sitecustomize.py" <<'PY'
import os
import pathlib

_read_text = pathlib.Path.read_text


def read_text(self, *args, **kwargs):
    if str(self) == "/proc/meminfo":
        free = os.environ.get("STUB_MEMORY", "60")
        return f"MemTotal: 100 kB\nMemAvailable: {free} kB\n"
    return _read_text(self, *args, **kwargs)


pathlib.Path.read_text = read_text
PY
  export PYTHONPATH="$work/python${PYTHONPATH:+:$PYTHONPATH}"
fi
helper() { "$PY" "$HELPER" "$@" || fail "helper $* exited $?"; }
FIXTURE_DIR="$(pwd)"
# start <dir> <stderr> <command...>: the command in the background from <dir>, its pid in PID.
# A simple command, never a subshell, so PID is the command's own and a signal reaches it.
start() {
  local dir="$1" err="$2"
  shift 2
  cd "$dir" || fail "no directory $dir"
  "$@" 2>"$err" >/dev/null & PID=$!
  bg+=("$PID")
  cd "$FIXTURE_DIR" || fail "no fixture directory"
}
release() { : > "$STATE/release-$1"; }
ends() { wait "$1"; local rc=$?; [ "$rc" -eq "$2" ] || fail "$3 (exit $rc)"; }  # ends <pid> <status> <what>
hold_id() { "$PY" -c 'import json, os, sys; h = [x for x in json.load(open(os.path.join(os.environ["FR_HOST_CACHE_DIR"], "compute.json")))["holds"] if x["command"] == sys.argv[1]]; print(h[-1]["id"])' "$1"; }
for r in a b; do
  git init -q "$work/repo-$r"
  git -C "$work/repo-$r" commit -q --allow-empty -m init
  git -C "$work/repo-$r" worktree add -q -b wt "$work/wt-$r"
done
printf 'all: j1 j2 j3 j4\nj%%:\n\t"$(SCENARIO_PY)" "$(SCENARIO_HELPER)" job make\n' > "$work/wt-a/Makefile"
printf 'nested:\n\tfr hosts run -- pytest -n 8\n' > "$work/repo-b/Makefile"
printf 'sibs: s1 s2 s3 s4\ns%%:\n\tfr hosts run -- "$(SCENARIO_PY)" "$(SCENARIO_HELPER)" job sib\n' \
  > "$work/wt-b/Makefile"

# -- without a session, then with one beside it (R1, R3) ------------------------------------
run_fr out hosts run -- true
require_exit 0 "$out"
expect_grep 'granted 1 of 9 CPUs' "$out" "a command is granted with no session reserved"
[ ! -e "$FR_HOST_CACHE_DIR/capacity.json" ] || fail "a CPU reservation wrote capacity.json"
expect_grep '^reserved$' "$(helper reserve-session s1)" "a session is reserved beside the CPUs"
cp "$FR_HOST_CACHE_DIR/capacity.json" "$STATE/capacity.before"

# -- 8 + 4 + make -j4 from two repos and two worktrees (R1, R4, R5) --------------------------
start "$work/repo-a" "$STATE/a.err" env TAG=a fr hosts run -- pytest -n 8; A=$PID
helper wait-live a 5
start "$work/repo-b" "$STATE/b.err" env TAG=b fr hosts run -- pytest -n 4; B=$PID
helper wait-live b 4
start "$work/wt-a" "$STATE/make.err" fr hosts run -- make -j4; M=$PID
helper wait-waiters 1
expect_grep '^granted=9 live=9$' "$(helper sample)" "8 + 4 hold 9 of 9, and 9 workers run"
expect_grep '^-n 5$' "$(cat "$STATE/a.argv")" "pytest -n 8 runs 5 workers"
expect_grep '^-n 4$' "$(cat "$STATE/b.argv")" "pytest -n 4 runs 4 workers"
expect_grep 'asked 8, least 3: granted 5 of 9 CPUs; lowered: -n 8 -> -n 5' "$(cat "$STATE/a.err")" \
  "the first is told what it asked, got and what was lowered"
expect_grep 'waiting: 0 of 9 CPUs are free, and it needs 2' "$(cat "$STATE/make.err")" \
  "make -j4 is told why it waits"
release a
ends "$A" 0 "pytest -n 8 did not end well"
helper wait-live make 4
expect_grep '^granted=8 live=8$' "$(helper sample)" "make -j4 runs 4 jobs in the CPUs pytest freed"
release b; release make
ends "$B" 0 "pytest -n 4 did not end well"; ends "$M" 0 "make did not end well"

# -- -n auto asks for every CPU of the host, so at most the share of 5 (R4) -------------------
auto="$("$PY" -c 'import os; print(min(5, os.cpu_count() or 1))')"
release auto
(cd "$work/wt-b" && TAG=auto fr hosts run -- pytest -n auto >/dev/null 2>"$STATE/auto.err") ||
  fail "pytest -n auto failed"
expect_grep "^-n $auto\$" "$(cat "$STATE/auto.argv")" "-n auto runs the grant"
expect_grep "lowered: -n auto -> -n $auto" "$(cat "$STATE/auto.err")" "-n auto is said to be the grant"

# -- several callers race for the last CPU (R1) ----------------------------------------------
fr hosts run --cpus 5 -- "$PY" "$HELPER" hold k1 2>/dev/null & K1=$!; bg+=("$K1")
fr hosts run --cpus 3 -- "$PY" "$HELPER" hold k2 2>/dev/null & K2=$!; bg+=("$K2")
helper wait-live k1 1; helper wait-live k2 1
said="$(helper race 4)"
expect_grep '^ended 75 75 75; running 1$' "$said" "one of four gets the last CPU, three are told no"
expect_grep '^granted=9 ' "$(helper sample)" "the budget is never passed"
release race
helper wait-none race
cmp -s "$STATE/capacity.before" "$FR_HOST_CACHE_DIR/capacity.json" ||
  fail "capacity.json changed while CPUs were held and waited for"

# -- the queue: order, a killed waiter back in its place, too much, a wait that runs out (R6) --
fr hosts run --cpus 1 -- "$PY" "$HELPER" hold k3 2>/dev/null & K3=$!; bg+=("$K3")
helper wait-live k3 1
start "$work/repo-a" /dev/null fr hosts run --cpus 2 -- "$PY" "$HELPER" hold w1; W1=$PID
helper wait-waiters 1
start "$work/repo-b" /dev/null fr hosts run --cpus 1 -- "$PY" "$HELPER" hold w2; W2=$PID
helper wait-waiters 2
first="$(helper waiters | head -n 1)"
kill -KILL "$W1"; wait "$W1" 2>/dev/null
start "$work/repo-a" /dev/null fr hosts run --cpus 2 -- "$PY" "$HELPER" hold w1; W1=$PID
helper wait-took-back $first
expect_grep '^reserved$' "$(helper reserve-session s2)" "a session is reserved while CPUs are waited for"
run_fr out hosts capacity
require_exit 0 "$out"
expect_grep '^CPUs: 9 of 9 granted, 0 free \(budget: `budget` in .*compute.yaml\)$' "$out" "the budget"
expect_grep '^one command gets at most 5 CPUs' "$out" "the share"
expect_grep 'apart from the session slots' "$out" "the count is apart from the slots"
expect_grep '^2 of [0-9]+ slots held' "$out" "the session slots are shown as before"
expect_grep '^  1\. cpu-[0-9a-f]{16}  python  .*/repo-a  asks 2 .*the CPU budget: 0 of 9 CPUs are free' \
  "$out" "the killed waiter is back first, waiting for the budget"
expect_grep '^  2\. cpu-[0-9a-f]{16}  python  .*/repo-b  asks 1 .*an earlier waiter: waits behind' "$out" \
  "the younger one waits behind it"
run_fr out hosts capacity --json
expect_grep '"compute": \{' "$out" "--json holds the CPUs under compute"
expect_grep '"cause": "earlier"' "$out" "--json names the cause"
expect_grep '"slots": \{' "$out" "--json keeps the session keys"
run_fr out hosts run --cpus 6 -- touch "$STATE/ran"
require_exit 2 "$out"
expect_grep 'refused: it needs at least 6 CPUs, above the most one command gets, 5 \(`per_command`' "$out" \
  "a request that never fits is refused at once, naming the key"
run_fr out hosts run --wait 0 -- touch "$STATE/ran"
require_exit 75 "$out"
[ ! -e "$STATE/ran" ] || fail "a refused or waited-out command ran"
release k3
ends "$K3" 0 "k3 did not end well"
run_fr out hosts capacity
expect_grep '2\. .*an earlier waiter' "$out" "one CPU free: the younger does not pass the older"
release k1
helper wait-live w1 1; helper wait-live w2 1
release w1; release w2; release k2
for p in "$W1" "$W2" "$K1" "$K2"; do wait "$p"; done

# -- a command inside a granted one: a pytest inside make (R8) --------------------------------
start "$work/repo-b" "$STATE/outer.err" env TAG=inner fr hosts run -- make -j4 nested; O=$PID
helper wait-live inner 1
expect_grep '^-n 1$' "$(cat "$STATE/inner.argv")" "make's own 4 jobs fill the grant: pytest gets 1"
expect_grep '^granted=4 ' "$(helper sample)" "the inner command never adds to the host's total"
run_fr out hosts capacity
expect_grep "inside cpu-[0-9a-f]{16}" "$out" "the nested hold names its parent"
release inner
ends "$O" 0 "the outer make did not end well"

# -- four commands inside one make -j4 run side by side (R8) ---------------------------------
start "$work/wt-b" "$STATE/sibs.err" fr hosts run -- make -j4 sibs; SB=$PID
helper wait-live sib 4
expect_grep '^granted=4 ' "$(helper sample)" "make's four inner commands share its grant"
release sib
ends "$SB" 0 "the make of four inner commands did not end well"

# -- an outer and an inner command that both ended free their CPUs at once (R8, R9) ----------
run_fr out hosts run --cpus 5 -- sh -c 'fr hosts run --cpus 2 -- true'
require_exit 0 "$out"
run_fr out hosts run --cpus 5 --wait 0 -- true
require_exit 0 "$out"

# -- a container command that returns while a command inside it runs (R9, R10) ---------------
run_fr out hosts run --cpus 5 --container -- sh -c \
  'fr hosts run --cpus 5 -- "$SCENARIO_PY" "$SCENARIO_HELPER" hold boxin 2>/dev/null >&2 &
   "$SCENARIO_PY" "$SCENARIO_HELPER" wait-live boxin 1'
require_exit 0 "$out"
helper wait-live boxin 1
run_fr out hosts run --cpus 5 --wait 0 -- true
require_exit 75 "$out"
expect_grep '4 of 9 CPUs are free' "$out" "the returned container command's CPUs stay held"
release boxin
helper wait-none boxin
run_fr out hosts run --cpus 5 --wait 0 -- true
require_exit 0 "$out"

# -- the ends: well, badly, SIGINT, SIGKILL with workers living on, a fresh fr (R9) -----------
run_fr out hosts run -- true
require_exit 0 "$out"
run_fr out hosts run -- sh -c 'exit 3'
require_exit 3 "$out"
set -m  # a background command of a shell without job control ignores SIGINT
fr hosts run -- "$PY" "$HELPER" hold int 2>/dev/null & I=$!; bg+=("$I")
set +m
helper wait-live int 1
kill -INT "$I"
ends "$I" 130 "SIGINT did not end the command"
start "$FIXTURE_DIR" /dev/null env STUB_SPLIT=1 TAG=split fr hosts run -- pytest -n 2; S=$PID
helper wait-live split 2; helper wait-live split-launcher 1
read -r keeper closed < "$STATE/split.split"
kill -KILL "$S"; wait "$S" 2>/dev/null
helper wait-none split-launcher
helper wait-live split 2  # both workers live on without their launcher
run_fr out hosts capacity  # a fresh fr reads the same state, as after a restart
expect_grep '^CPUs: 2 of 9 granted' "$out" "only the hold whose workers live on is left"
expect_grep 'pytest  .*running: a process holds its lock' "$out" "the worker that kept the lock holds it"
kill -TERM "$keeper"
helper wait-live split 1
run_fr out hosts capacity
expect_grep "running: a process carries its id \(processes $closed\)" "$out" \
  "a worker that closed its files still carries the id"
kill -TERM "$closed"
helper wait-none split
run_fr out hosts capacity
expect_grep '^CPUs: 0 of 9 granted' "$out" "nothing of it is left: its CPUs are free"

# -- a deleted lock file, and the release of what fr cannot judge (R9, R12) -----------------
fr hosts run -- "$PY" "$HELPER" hold del 2>/dev/null & D=$!; bg+=("$D")
helper wait-live del 1
del="$(hold_id python)"
rm "$FR_HOST_CACHE_DIR/compute/$del.lock"
run_fr out hosts release "$del" --yes
require_exit 1 "$out"
expect_grep 'still runs' "$out" "a running command is never released"
release del
ends "$D" 0 "the command whose lock file was deleted did not end well"
run_fr out hosts capacity
expect_grep "$del  .*unknown: its lock file .* is missing" "$out" "without its lock file fr cannot judge it"
expect_grep "release it: fr hosts release $del --yes" "$out" "and proposes the release"
run_fr out hosts release "$del"
expect_grep 'would release the 1 CPUs' "$out" "without --yes nothing changes"
run_fr out hosts release "$del" --yes
require_exit 0 "$out"
expect_grep 'released the 1 CPUs' "$out" "with --yes it is released"

# -- a container command ended by a signal (R10) ---------------------------------------------
fr hosts run --container -- docker run img 2>/dev/null & C=$!; bg+=("$C")
helper wait-live container 1
expect_grep '^granted=1 ' "$(helper sample)" "the container command holds its CPU"
kill -TERM "$C"
ends "$C" 143 "fr did not exit 128 + SIGTERM with its container command"
helper wait-none container
helper wait-holds 0

# -- little memory holds a new command back while another holds CPUs (R7) --------------------
fr hosts run -- "$PY" "$HELPER" hold mem 2>/dev/null & H=$!; bg+=("$H")
helper wait-live mem 1
out="$(STUB_MEMORY=5 fr hosts run --wait 0 -- true 2>&1)"; RC=$?
require_exit 75 "$out"
expect_grep '5% of memory is available, under 15%' "$out" "low memory holds a second command back"
release mem
ends "$H" 0 "the memory hold did not end well"
out="$(STUB_MEMORY=5 fr hosts run --wait 0 -- true 2>&1)"; RC=$?
require_exit 0 "$out"

echo 'ok: host-compute'
