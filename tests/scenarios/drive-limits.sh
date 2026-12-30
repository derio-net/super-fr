#!/usr/bin/env bash
# The wave driver's two limits (spec 2026-12-batch-worker-capacity; candidate scenario): the
# INSTALLED `fr triage batch drive` against the fake REST forge of merge-train-label-gate and a
# stub hc and herdr-app (tests/scenarios/fixtures/herdr-core.py), in scratch directories, with
# the worlds of tests/scenarios/fixtures/drive-limits.py. It walks:
#   1. wave 40's mix: the new batch starts exactly once at --max-inflight 5 --max-workers 2,
#      and a dependent batch keeps waiting with no slot;
#   2. each limit full alone, each named with its option, number and who is in it;
#   3. a batch outside the selection, idle and then working;
#   4. a session that cannot be read keeps its slot;
#   5. a driver restarted directly after a dispatch counts it;
#   6. a runner that refuses the first batch while the next one starts, then takes it;
#   7. a red hand-back that takes the slot of a new batch;
#   8. a quiet pass after a worker went idle starts the held batch.
# It never reads the operator's scope, hc core or Herdr window: HOME, the state directory, the
# FR_* caches and every stub live under one scratch directory, first on PATH.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_visible_forge.sh"
scenario_require_fresh_repo

world="$(mktemp -d)"
driver=""
trap '[ -z "$driver" ] || kill "$driver" 2>/dev/null; wait; rm -rf "$world"' EXIT
export HOME="$world/home" XDG_CONFIG_HOME="$world/home/.config"
export FR_HERDR_CACHE_DIR="$world/cache" FR_TRIAGE_LOCK_DIR="$world/cache/locks"
export HC_TERMINAL_ID=t1 HC_STUB_STATE="$world/hc.json" HC_STUB_LOG="$world/calls"
unset HERDR_ENV HERDR_SOCKET_PATH
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/herdr-core.py"
export SCENARIO_WORLD="$here/fixtures/drive-limits.py"
mkdir -p "$HOME" "$world/bin"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$world/bin/hc"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" app "$@"\n' > "$world/bin/herdr-app"
chmod +x "$world/bin/hc" "$world/bin/herdr-app"
export PATH="$world/bin:$PATH"
: > "$HC_STUB_LOG"
visible_forge "$world"
# under quiet a dispatch reads the config on fr-config: the same text the forge serves
quiet_config 'merge_method: merge
'
helper() { "$SCENARIO_PY" "$SCENARIO_WORLD" "$@" || fail "fixture $*"; }
plan() {  # plan <args...>: one pass that only plans, into `out`
  run_fr out triage batch drive --once --repo "$repo" --dir "$state" --checkout "$repo=$PWD" "$@"
  [ "$RC" -eq 0 ] || { printf '%s\n' "$out" >&2; fail "a pass that only plans exited $RC"; }
}
act() {  # act <args...>: one acting pass, into `out`, its exit in RC
  run_fr out triage batch drive --once --yes --single-pass --keep-sessions --repo "$repo" \
    --dir "$state" --checkout "$repo=$PWD" "$@"
  refuse_grep "Traceback" "$out" "a pass printed a traceback"
}
selection=(b1 work done1 done2 new dep)  # `idle` is out of the drive

# 1. Wave 40: one working, one in the train, two delivered and done, one idle and left out.
helper world "$state" wave40
plan "${selection[@]}" --max-inflight 5 --max-workers 2
expect_grep "^dispatch new: wave 40" "$out" "the new batch starts"
refuse_grep "^dispatch dep" "$out" "a dependent batch keeps waiting"
refuse_grep "^held (new|dep)" "$out" "nothing the limits hold"
expect_grep "outstanding 5 of 5, workers 2 of 2" "$out" "the pass ends with both counts"
act "${selection[@]}" --max-inflight 5 --max-workers 2
[ "$RC" -eq 0 ] || { printf '%s\n' "$out" >&2; fail "the pass that starts it exited $RC"; }
expect_grep "^dispatch new: dispatched to herdr-core as $repo/run/batch-new" "$out" "it starts"
act "${selection[@]}" --max-inflight 5 --max-workers 2
refuse_grep "^dispatch new" "$out" "a second pass starts it again"
[ "$(grep -c '"run"' "$HC_STUB_LOG")" -eq 1 ] || fail "one terminal opened for the new batch"

# 2. Each limit full alone.
helper world "$state" wave40
plan "${selection[@]}" --max-inflight 4 --max-workers 2
expect_grep "^held new: the outstanding limit \(--max-inflight 4\) is full: b1 \(its PR is open\), done1 \(dispatched, no PR yet\), done2 \(dispatched, no PR yet\), work \(dispatched, no PR yet\); a slot frees when one of them lands or is cancelled$" \
  "$out" "the outstanding limit alone"
plan "${selection[@]}" --max-inflight 5 --max-workers 1
expect_grep "^held new: the worker limit \(--max-workers 1\) is full: work \(working\); a slot frees when one of them goes idle, finishes or is gone$" \
  "$out" "the worker limit alone"

# 3. A batch outside the selection: idle, it holds nothing; working, a worker slot only.
plan "${selection[@]}" --max-inflight 5 --max-workers 2
expect_grep "^dispatch new" "$out" "an idle worker outside the drive holds no slot"
helper phase idle working
plan "${selection[@]}" --max-inflight 5 --max-workers 2
expect_grep "^held new: the worker limit \(--max-workers 2\) is full: idle \(working\), work \(working\)" \
  "$out" "a working worker outside the drive holds a worker slot"
refuse_grep "outstanding limit" "$out" "and no outstanding slot"

# 4. A session that cannot be read is never a free slot.
helper world "$state" wave40
helper unreadable
plan "${selection[@]}" --max-inflight 5 --max-workers 4
expect_grep "^held new: the worker limit \(--max-workers 4\) is full: b1 \(state unknown: runner .herdr-core. could not be read" \
  "$out" "an unread worker keeps its slot"
expect_grep "^warning: runner .herdr-core. could not be read" "$out" "the cause is said"

# 5. A driver started a minute after a dispatch: the runner lists nothing yet.
helper world "$state" restart
plan work new --max-workers 1
expect_grep "^held new: the worker limit \(--max-workers 1\) is full: work \(just started\)" "$out" \
  "a restarted driver counts the dispatch it did not see start"

# 6. The runner refuses the first batch; the next one starts in its slot; then it takes it.
helper world "$state" refused
act p1 p2 --max-inflight 1
[ "$RC" -eq 1 ] || { printf '%s\n' "$out" >&2; fail "a refused start exits 1, got $RC"; }
expect_grep "^dispatch p1: not started: runner .herdr-core. failed to dispatch .*; it holds no slot and is tried again on a later pass$" \
  "$out" "the refused one holds no slot"
expect_grep "^dispatch p2: dispatched to herdr-core as $repo/run/batch-p2" "$out" \
  "the next one starts in the same pass"
refuse_grep "the (outstanding|worker) limit" "$out" "a refusal is never a full limit"
helper launch "$state" p1 claude
act p1 p2 --max-inflight 2
[ "$RC" -eq 0 ] || { printf '%s\n' "$out" >&2; fail "the retry exited $RC"; }
expect_grep "^dispatch p1: dispatched to herdr-core as $repo/run/batch-p1" "$out" "then it takes it"

# 7. A red hand-back takes the slot the plan gave the new batch.
helper world "$state" red
helper red "$(git rev-parse origin/feat/batch-b1)"
act b1 new --max-workers 1
expect_grep "^held new: the worker limit \(--max-workers 1\) is full: b1 \(just handed work\)" \
  "$out" "the hand-back's worker holds the slot"
refuse_grep "^dispatch new: dispatched" "$out" "and the new batch waits"

# 8. A looping driver: the worker limit holds the new batch; the worker goes idle; the next
# pass, quiet on the forge, starts it.
helper world "$state" wave40
rm -f "$state"/pacing*.json "$state/drive-limits.json"  # its first pass is a full one
export PATH="$world/gh:$PATH"
mkdir -p "$world/gh"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "%s" "$@"\n' "$here/fixtures/operator-waits-gh.py" \
  > "$world/gh/gh"
chmod +x "$world/gh/gh"
fr triage batch drive "${selection[@]}" --yes --interval 1 --keep-sessions --max-inflight 5 --max-workers 1 \
  --repo "$repo" --dir "$state" --checkout "$repo=$PWD" > "$world/loop.out" 2>&1 &
driver=$!
for _ in $(seq 120); do
  grep -q "^held new: the worker limit" "$world/loop.out" && break
  kill -0 "$driver" 2>/dev/null || break
  sleep 1
done
grep -q "^held new: the worker limit" "$world/loop.out" || { cat "$world/loop.out"; fail "the loop holds new"; }
helper phase work idle
for _ in $(seq 120); do
  grep -q "^dispatch new: dispatched" "$world/loop.out" && break
  kill -0 "$driver" 2>/dev/null || break
  sleep 1
done
kill "$driver" 2>/dev/null || true
wait "$driver" || true
driver=""
loop="$(cat "$world/loop.out")"
expect_grep "^dispatch new: dispatched to herdr-core" "$loop" "a freed worker slot wakes the next pass"
echo "ok: drive-limits"
