#!/usr/bin/env bash
# The installed herdr-core runner against a stub hc replaying tests/fixtures/hc (spec
# 2026-12-herdr-core-runner R1-R6, R12; candidate scenario).
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
work="$(mktemp -d)"
cache="$work/cache"
if [ -d /dev/shm ] && [ -w /dev/shm ]; then cache="$(mktemp -d /dev/shm/fr-hc-scenario.XXXXXX)"; fi
trap 'rm -rf "$work" "$cache"' EXIT
export FR_HERDR_CACHE_DIR="$cache" FR_TRIAGE_LOCK_DIR="$cache/locks"
export HC_TERMINAL_ID=t0 HC_STUB_STATE="$work/hc.json" HC_STUB_LOG="$work/calls"
unset HERDR_ENV HERDR_SOCKET_PATH
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/herdr-core.py"
mkdir -p "$work/bin"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$work/bin/hc"
# The stub herdr-app: a window that is never open, so no test reaches the operator's own.
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" app "$@"\n' > "$work/bin/herdr-app"
chmod +x "$work/bin/herdr-app"
chmod +x "$work/bin/hc"
export PATH="$work/bin:$PATH"
"$SCENARIO_PY" "$SCENARIO_HELPER" dispatch-run
echo 'ok: herdr-core-dispatch'
