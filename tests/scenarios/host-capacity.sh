#!/usr/bin/env bash
# One capacity ledger per host (spec 2026-12-batch-host-capacity R1-R10; candidate scenario):
# the installed fr's ledger against a stub herdr and a stub docker. HOME, XDG_CONFIG_HOME and
# FR_HOST_CACHE_DIR are scratch, so the operator's ledger is never touched.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
# A short directory: a terminal server's socket path is limited to about 100 bytes.
work="$(mktemp -d /tmp/frcap.XXXXXX)"
servers=()
cleanup() {
  for pid in "${servers[@]}"; do kill "$pid" 2>/dev/null || true; done
  rm -rf "$work"
}
trap cleanup EXIT
export HOME="$work/home" XDG_CONFIG_HOME="$work/config" FR_HOST_CACHE_DIR="$work/host"
export STUB_DIR="$work/stub"
mkdir -p "$HOME" "$XDG_CONFIG_HOME/fr" "$STUB_DIR" "$work/bin"
PY="$(candidate_python)"
HELPER="$here/fixtures/host-capacity.py"
export SCENARIO_PY="$PY" SCENARIO_HELPER="$HELPER"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" stub-herdr "$@"\n' > "$work/bin/herdr"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" stub-docker "$@"\n' > "$work/bin/docker"
chmod +x "$work/bin/herdr" "$work/bin/docker"
export PATH="$work/bin:$PATH"
unset HC_TERMINAL_ID HC_TERMINAL_SOCKET
export HERDR_ENV=1 HERDR_WORKSPACE_ID=w2

serve() {  # serve <socket>: a terminal server that runs until killed; its pid in SERVED
  "$PY" "$HELPER" serve "$1" & SERVED=$!
  servers+=("$SERVED")
  for _ in $(seq 50); do [ -S "$1" ] && return 0; sleep 0.1; done
  fail "the terminal server at $1 did not start"
}
fixture() { "$PY" "$HELPER" "$@" || fail "fixture $* exited $?"; }
tabs() { printf '%s\n' "$1" > "$STUB_DIR/tabs"; }
SOCK_A="$work/a.sock"
SOCK_B="$work/b.sock"
serve "$SOCK_A"; SERVER_A=$SERVED
serve "$SOCK_B"; SERVER_B=$SERVED
export HERDR_SOCKET_PATH="$SOCK_A"
ITEM="derio-net/demo/run"

# -- limits: the slot number, a malformed one, the container runtime (R5-R8) ---------------
run_fr out hosts capacity --json
require_exit 0 "$out"
expect_grep "half of the host's" "$out" "without hosts.yaml the slots are half the CPUs"
printf 'schema_version: 1\nslots: two\n' > "$XDG_CONFIG_HOME/fr/hosts.yaml"
run_fr out hosts capacity
require_exit 2 "$out"
expect_grep 'hosts.yaml' "$out" "a malformed slots: names the file"
printf 'schema_version: 1\nslots: 2\nbindings: {}\n' > "$XDG_CONFIG_HOME/fr/hosts.yaml"
run_fr out hosts capacity
require_exit 0 "$out"
expect_grep '^0 of 2 slots held \(`slots:` in .*hosts.yaml\)' "$out" "slots: 2 is read"
expect_grep 'container runtime 2 CPUs, 1.9 GiB: 1 container session at a time' "$out" \
  "a 2-CPU, 2 GiB runtime takes one container session"
expect_grep 'counts only sessions that were reserved' "$out" "the command says what it counts"
said="$(fixture reserve box-1 container)"
expect_grep '^reserved' "$said" "the first container session is reserved"
said="$(fixture reserve box-2 container)"
expect_grep '^wait: the container runtime takes 1' "$said" "the second waits for the runtime"
printf 'fails\n' > "$STUB_DIR/docker"
run_fr out hosts capacity
expect_grep 'container runtime unreadable \(.*Cannot connect to the Docker daemon.*\); it limits nothing' \
  "$out" "a failing docker is named and limits nothing"
said="$(fixture reserve box-2 container)"
expect_grep '^reserved' "$said" "an unreadable runtime limits nothing"
printf 'ok\n' > "$STUB_DIR/docker"
fixture reset

# -- one count: several processes race for the last slot (R1, R2, R4) ----------------------
expect_grep '^reserved' "$(fixture reserve keeper)" "one slot of two is taken"
said="$(fixture race 4)"
[ "$(printf '%s\n' "$said" | grep -c ' reserved$')" -eq 1 ] || fail "not exactly one winner: $said"
[ "$(printf '%s\n' "$said" | grep -c ' wait$')" -eq 3 ] || fail "not three waiters: $said"
winner="$(printf '%s\n' "$said" | sed -n 's/ reserved$//p')"
order="$(fixture waiters)"
oldest="$(printf '%s\n' "$order" | head -n 1)"
youngest="$(printf '%s\n' "$order" | tail -n 1)"
fixture release "$winner"
said="$(fixture reserve "$youngest")"
expect_grep "^wait: waits behind herdr $ITEM/$oldest" "$said" "the younger waits behind the oldest"
expect_grep '^reserved' "$(fixture reserve "$oldest")" "the oldest waiter gets the next slot"
fixture reset

# -- a slot lasts until its own server says the session is gone (R3) -----------------------
tabs '{"lasting": "idle"}'
fixture reserve lasting launch >/dev/null
run_fr out hosts capacity
expect_grep "herdr  $ITEM/lasting  present \(idle\)" "$out" "the listed session is present"
printf 'fails\n' > "$STUB_DIR/herdr"
run_fr out hosts capacity
expect_grep "lasting  silent for .*server_not_running" "$out" "a failing herdr is a silence"
expect_grep '^1 of 2 slots held' "$out" "the slot survives a failing herdr"
refuse_grep 'fr hosts release' "$out" "a fresh silence proposes no release"
printf 'ok\n' > "$STUB_DIR/herdr"
tabs '{}'
HERDR_SOCKET_PATH="$SOCK_B" run_fr out hosts capacity
expect_grep "lasting  cannot be asked here: asked from .*b.sock, but the slot was reserved from .*a.sock" \
  "$out" "another server's empty list ends nothing"
expect_grep '^1 of 2 slots held' "$out" "the slot survives another server's empty list"
run_fr out hosts capacity
expect_grep '^0 of 2 slots held' "$out" "its own server no longer lists it: the slot ends"
expect_grep "Freed now" "$out" "the freed slot is reported"
said="$(fixture reserve retry launch)"
expect_grep '^reserved' "$said" "a launch is reserved"
said="$(fixture reserve retry)"
expect_grep '^reserved' "$said" "a retry after a failed launch is reserved again"
fixture reset

# -- the command: holders, waiters, a gone server, release (R9, R10) -----------------------
printf 'schema_version: 1\nslots: 2\n' > "$XDG_CONFIG_HOME/fr/hosts.yaml"
tabs '{"here": "working"}'
fixture reserve here launch >/dev/null
HERDR_SOCKET_PATH="$SOCK_B" fixture reserve there launch >/dev/null
expect_grep '^wait' "$(fixture reserve queued)" "a third session waits"
run_fr out hosts capacity
require_exit 0 "$out"
expect_grep "herdr  $ITEM/here  present \(working\)" "$out" "a present holder"
expect_grep "herdr  $ITEM/there  cannot be asked here: .*b.sock" "$out" "a holder of another server"
expect_grep "^  1\. herdr $ITEM/queued" "$out" "the waiter in order"
refuse_grep 'fr hosts release' "$out" "a server that runs elsewhere proposes nothing"
run_fr out hosts release "$ITEM/there" --yes
require_exit 1 "$out"
expect_grep 'b.sock' "$out" "release says where to ask"
run_fr out hosts capacity --json
expect_grep '"held": 2' "$out" "--json counts the holders"
expect_grep '"state": "elsewhere"' "$out" "--json carries the state"
kill "$SERVER_B"; wait "$SERVER_B" 2>/dev/null || true
run_fr out hosts capacity
expect_grep "there  server gone: the terminal server it was reserved from \(.*b.sock\) no longer runs" \
  "$out" "a gone server is named"
expect_grep "release it: fr hosts release $ITEM/there --yes" "$out" "and its release proposed at once"
run_fr out hosts release "$ITEM/there"
require_exit 0 "$out"
expect_grep 'would release the slot' "$out" "without --yes nothing changes"
run_fr out hosts capacity
expect_grep '^2 of 2 slots held' "$out" "still held"
run_fr out hosts release "$ITEM/there" --yes
require_exit 0 "$out"
expect_grep 'released the slot' "$out" "with --yes it is released"
run_fr out hosts release "$ITEM/here" --yes
require_exit 1 "$out"
expect_grep 'present' "$out" "a present session is refused"
expect_grep '^reserved' "$(fixture reserve queued)" "the freed slot goes to the waiter"
kill "$SERVER_A"

echo 'ok: host-capacity'
