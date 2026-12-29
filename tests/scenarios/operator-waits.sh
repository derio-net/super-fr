#!/usr/bin/env bash
# The installed session watch against a stub hc replaying tests/fixtures/hc: two forms and a
# working peer, a restart, a failed read and a reconnect, an unread repo, CI and the queue, a
# replaced session, an answer and a second question, a wait seen again; then the notices to
# the orchestrator at 0, 5 and 15 minutes over restarts before and after each deadline, a draft
# and a form in its box, a kill between a saved intent and its send, two labelled
# orchestrators, a lost one, and the alert command; and no question text in any file or output
# (spec 2026-12-batch-operator-wait-alerts R1-R17; candidate scenario). The clock is the
# scenario's, set through the watch's own seam.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export FR_HERDR_CACHE_DIR="$work/cache" FR_TRIAGE_LOCK_DIR="$work/cache/locks"
export HC_TERMINAL_ID=t0 HC_STUB_STATE="$work/hc.json"
export SCENARIO_STATE="$work/state" SCENARIO_OUT="$work/out.log" SCENARIO_ALERTS="$work/alert.log"
export FR_HOST_ID=scenario-host   # the scope id a notice names; no host id is minted
unset HERDR_ENV HERDR_SOCKET_PATH
mkdir -p "$work/bin" "$SCENARIO_STATE"
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/operator-waits.py"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$work/bin/hc"
chmod +x "$work/bin/hc"
export PATH="$work/bin:$PATH"
"$SCENARIO_PY" "$SCENARIO_HELPER" walk > "$work/walk.out"
cat "$work/walk.out"
[ "$(stat -f %Lp "$SCENARIO_STATE/activity.json" 2>/dev/null || stat -c %a "$SCENARIO_STATE/activity.json")" = 600 ] \
  || fail "activity.json is not private"
rm -f "$HC_STUB_STATE.calls"
rc=0
"$SCENARIO_PY" "$SCENARIO_HELPER" notices > "$work/notices.out" 2>&1 || rc=$?
cat "$work/notices.out"
[ "$rc" = 137 ] || fail "the notices walk was to end killed between an intent and its send (exit $rc)"
"$SCENARIO_PY" "$SCENARIO_HELPER" after-kill > "$work/after-kill.out"
cat "$work/after-kill.out"
text="$("$SCENARIO_PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"]["msg"])' \
  "$here/../fixtures/hc/omp-blocked-question.json")"
if grep -rqF "$text" "$work/state" "$work/walk.out" "$work/out.log" "$work/notices.out" \
  "$work/after-kill.out" "$work/alert.log" "$HC_STUB_STATE" "$HC_STUB_STATE.calls"; then
  fail "the question's text left the session"
fi
echo 'ok: operator-waits'
