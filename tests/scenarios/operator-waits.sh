#!/usr/bin/env bash
# The installed session watch against a stub hc replaying tests/fixtures/hc: two forms and a
# working peer, a restart, a failed read and a reconnect, an unread repo, CI and the queue, a
# replaced session, an answer and a second question, a wait seen again, and no question text
# in any file or output (spec 2026-12-batch-operator-wait-alerts R1-R7, R17; candidate
# scenario). The clock is the scenario's, set through the watch's own seam.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export FR_HERDR_CACHE_DIR="$work/cache" FR_TRIAGE_LOCK_DIR="$work/cache/locks"
export HC_TERMINAL_ID=t0 HC_STUB_STATE="$work/hc.json"
export SCENARIO_STATE="$work/state" SCENARIO_OUT="$work/out.log"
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
text="$("$SCENARIO_PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"]["msg"])' \
  "$here/../fixtures/hc/omp-blocked-question.json")"
if grep -rqF "$text" "$work/state" "$work/walk.out" "$work/out.log"; then
  fail "the question's text left the session"
fi
echo 'ok: operator-waits'
