#!/usr/bin/env bash
# The installed `fr triage batch replace` under a stub hc and a stub herdr (spec
# 2026-12-herdr-core-runner R7, R9-R11; candidate scenario): a Claude terminal is replaced on a
# new model in place with --discard-drafts, a killed one is recovered into a new terminal, and a
# classic herdr batch whose server answers server_not_running is recovered onto herdr-core.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
work="$(mktemp -d)"
cache="$work/cache"
if [ -d /dev/shm ] && [ -w /dev/shm ]; then cache="$(mktemp -d /dev/shm/fr-hc-scenario.XXXXXX)"; fi
trap 'rm -rf "$work" "$cache"' EXIT
export FR_HERDR_CACHE_DIR="$cache" FR_TRIAGE_LOCK_DIR="$cache/locks"
export HC_TERMINAL_ID=t0 HC_STUB_STATE="$work/hc.json" HC_STUB_LOG="$work/calls"
export HC_STUB_BIN="$work/stubs" CLAUDE_CONFIG_DIR="$work/claude" HERDR_STUB_LOG="$work/herdr-calls"
export HERDR_NOT_RUNNING="$here/../fixtures/herdr/server-not-running.json"
unset HERDR_ENV HERDR_SOCKET_PATH HERDR_WORKSPACE_ID HERDR_PANE_ID
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/herdr-core.py"
mkdir -p "$work/bin" "$work/stubs"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$work/bin/hc"
# The stub herdr-app: a window that is never open, so no test reaches the operator's own.
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" app "$@"\n' > "$work/bin/herdr-app"
chmod +x "$work/bin/herdr-app"
# herdr with no server: the captured envelope on stderr, exit 1; each call logs its socket.
printf '#!/bin/sh\nprintf "%%s|%%s\\n" "${HERDR_SOCKET_PATH:-default}" "$*" >> "$HERDR_STUB_LOG"\ncat "$HERDR_NOT_RUNNING" >&2\nexit 1\n' > "$work/bin/herdr"
printf '#!/bin/sh\nprintf "%%s\\0" "$(basename "$0")" "$@" > "$STUB_OUT"\n' > "$work/stubs/claude"
chmod +x "$work/bin/hc" "$work/bin/herdr" "$work/stubs/claude"
export PATH="$work/bin:$PATH"
"$SCENARIO_PY" "$SCENARIO_HELPER" recover-run
echo 'ok: herdr-core-recover'
