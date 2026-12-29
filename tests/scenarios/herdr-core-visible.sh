#!/usr/bin/env bash
# Rows visible-worker-tab, -unverified, -reconcile, -board and -crash (spec
# 2026-12-batch-herdr-visible-workers): the INSTALLED fr against a stub hc and a stub
# `herdr-app` that keep the measured behaviour in one state file (tests/scenarios/fixtures/
# herdr-core.py). fr runs as a hidden helper (t1) of the driver's own pane (t0).
#   1. Two batches are dispatched (the installed runner class) and shown: each `hc run`
#      carries the driver's space, no window call follows it, each tab is named, keep is off.
#   2. A real `fr triage batch drive --once --yes` pass against the fake forge of
#      merge-train-label-gate names the conflict session's tab and leaves a person's name.
#   3. The operator parks the batch's worker: the next pass (a new process) shows it again in a
#      tab fr names, with no new terminal.
#   4. Its shell dies: keep is off, so the terminal is finished and its tab gone.
#   5. No window: a dispatch succeeds without the label and says why with `hc attach`; a pass
#      says it too; the window back, the next pass shows that worker. A blocked worker in no
#      tab is noted hidden on the board, with `hc attach`.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_visible_forge.sh"
scenario_require_fresh_repo

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home"
export FR_HERDR_CACHE_DIR="$world/cache" FR_TRIAGE_LOCK_DIR="$world/cache/locks"
export HC_TERMINAL_ID=t1 HC_STUB_STATE="$world/hc.json" HC_STUB_LOG="$world/calls"
unset HERDR_ENV HERDR_SOCKET_PATH
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/herdr-core.py"
mkdir -p "$HOME" "$world/bin"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$world/bin/hc"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" app "$@"\n' > "$world/bin/herdr-app"
chmod +x "$world/bin/hc" "$world/bin/herdr-app"
export PATH="$world/bin:$PATH"
: > "$HC_STUB_LOG"
helper() { "$SCENARIO_PY" "$SCENARIO_HELPER" "$@" || { printf '%s\n' "${out:-}" >&2; fail "helper $*"; }; }
visible_forge "$world"

# 1. Two batches dispatched from the hidden helper, shown and named.
seen="$world/seen.json"
helper visible-start "$seen"
addr() { "$SCENARIO_PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$seen" "$1"; }
judgements() {  # judgements <extra events>: batch b1 on herdr-core, with its conflict session
  cat > "$state/judgements.yaml" <<EOF
schema: 9
tiers: [{n: 1, title: Now}]
issues:
  super-fr#1074: {tier: 1}
batches:
  - id: b1
    title: b1
    ids: ["super-fr#1074"]
    wave: 1
    events:
      - {kind: dispatch, at: 2026-10-07T05:00:00Z, runner: herdr-core, handle: $(addr b1), branch: feat/batch-b1}
      - {kind: conflict, at: 2026-10-07T06:00:00Z, head: sha-old, paths: [a.py], delivered: fresh, handle: $(addr conflict)}
$1
EOF
}
judgements ""

# 2. A driver pass: the conflict session's tab is named, the person's name stays.
drive
helper visible-after-pass "$seen" first
refuse_grep "not visible in a Herdr tab" "$out" "every worker of the pass is visible"

# 3. The operator parks b1's worker; a new driver process shows it again.
helper visible-park "$(addr b1)"
drive
helper visible-after-pass "$seen" parked

# 4. Its shell dies: keep is off, so it ends as a hidden worker does.
helper crash "$(addr b1)"
helper visible-after-pass "$seen" crashed

# 5. No window: a dispatch, a pass; then the window again.
helper visible-closed "$seen"
judgements "      - {kind: conflict, at: 2026-10-07T07:00:00Z, head: sha-older, paths: [a.py], delivered: fresh, handle: $(addr late)}"
drive
expect_grep "conflict-b1-2 is not visible in a Herdr tab: no Herdr window is open" "$out" \
  "a pass with no window says why"
expect_grep "hc attach $(addr late)" "$out" "and how to reach the worker"
helper visible-window open
drive
helper visible-after-pass "$seen" reopened
echo "ok: herdr-core-visible"
