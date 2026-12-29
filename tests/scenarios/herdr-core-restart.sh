#!/usr/bin/env bash
# The installed `fr-herdr restart-idle` under a stub hc (spec 2026-12-herdr-core-runner R7,
# R8, R13; candidate scenario): without --discard-drafts nothing is restarted and it says
# why; with it a Claude terminal is resumed at the same address, the relaunch typed with
# `hc keys` and run through a real shell.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
work="$(mktemp -d)"
cache="$work/cache"
if [ -d /dev/shm ] && [ -w /dev/shm ]; then cache="$(mktemp -d /dev/shm/fr-hc-scenario.XXXXXX)"; fi
trap 'rm -rf "$work" "$cache"' EXIT
export FR_HERDR_CACHE_DIR="$cache" FR_TRIAGE_LOCK_DIR="$cache/locks"
export HC_TERMINAL_ID=t0 HC_STUB_STATE="$work/hc.json" HC_STUB_LOG="$work/calls"
export HC_STUB_BIN="$work/stubs" CLAUDE_CONFIG_DIR="$work/claude"
unset HERDR_ENV HERDR_SOCKET_PATH
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/herdr-core.py"
mkdir -p "$work/bin" "$work/stubs"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$work/bin/hc"
# The stub herdr-app: a window that is never open, so no test reaches the operator's own.
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" app "$@"\n' > "$work/bin/herdr-app"
chmod +x "$work/bin/herdr-app"
printf '#!/bin/sh\nprintf "%%s\\0" "$(basename "$0")" "$@" > "$STUB_OUT"\n' > "$work/stubs/claude"
chmod +x "$work/bin/hc" "$work/stubs/claude"
export PATH="$work/bin:$PATH"
"$SCENARIO_PY" "$SCENARIO_HELPER" restart-run
echo 'ok: herdr-core-restart'
