#!/usr/bin/env bash
# The installed herdr runner and `fr triage batch replace` on an omp batch, against a stub
# herdr replaying tests/fixtures/herdr/omp (spec 2026-12-15-omp-harness R17, R18).
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
work="$(mktemp -d)"
cache="$work/cache"
if [ -d /dev/shm ] && [ -w /dev/shm ]; then cache="$(mktemp -d /dev/shm/fr-omp-scenario.XXXXXX)"; fi
trap 'rm -rf "$work" "$cache"' EXIT
export FR_HERDR_CACHE_DIR="$cache" FR_TRIAGE_LOCK_DIR="$cache/locks"
export HERDR_SOCKET_PATH="$work/server.sock" HERDR_ENV=1 HERDR_PANE_ID=w0:p0 HERDR_WORKSPACE_ID=w2
export HERDR_OMP_STATE="$work/herdr.json" HERDR_OMP_LOG="$work/calls"
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/herdr-omp.py"
mkdir -p "$work/bin"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$work/bin/herdr"
chmod +x "$work/bin/herdr"
export PATH="$work/bin:$PATH"
"$SCENARIO_PY" "$SCENARIO_HELPER" scenario-run
echo 'ok: herdr-omp'
