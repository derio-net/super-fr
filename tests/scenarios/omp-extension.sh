#!/usr/bin/env bash
# Row omp-extension (spec 2026-12-15-omp-harness R5-R10, §C, §D): the omp extension is
# delivered inside the super-fr plugin, and the file omp installs gates as the sources do.
#
# What this scenario proves, in a throwaway HOME (never the operator's ~/.omp):
#   * the real `omp plugin marketplace add` + `omp plugin install` take this checkout's
#     marketplace, `omp plugin list` names super-fr, and the installed
#     hooks/pre/fr-omp.js is byte-equal to the committed plugins/super-fr/hooks/pre/fr-omp.js
#   * driven with the captured events (tests/fixtures/omp/) through the extension's fake host
#     (packages/fr-omp-extension/test/drive.ts), the INSTALLED bundle blocks a base-clone write
#     and a base-clone shell write while the pipeline is armed, allows both in a workspace,
#     leaves an allowed bash command unchanged once session_start wrote the pin into omp's
#     shell environment (super-fr#2390), pins it with the FR_HARNESS_FR and FR_HARNESS=omp
#     prefix when no session_start did, and blocks an idle main session's stop
#
# Needs `omp` and `bun` on PATH. Without either it prints why and exits 3 (not run), which
# tests/integration/test_scenarios.py reports as a skip, never a pass.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

repo="$(cd "$here/../.." && pwd)"
for tool in omp bun; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "not run: omp-extension needs \`$tool\` on PATH (the omp install and the bundle drive)"
    exit 3
  fi
done
committed="$repo/plugins/super-fr/hooks/pre/fr-omp.js"
[ -f "$committed" ] || fail "no committed bundle at $committed"

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
real_home="$HOME"
export HOME="$world/home" FR_SENTINEL_DIR="$world/sentinels" FR_SESSIONS_DIR="$world/sessions"
mkdir -p "$HOME" "$world/bin"
# bun keeps its install cache under HOME; the drive installs nothing, so point it at the
# operator's cache read-only rather than downloading into the throwaway HOME.
export BUN_INSTALL_CACHE_DIR="${BUN_INSTALL_CACHE_DIR:-$real_home/.bun/install/cache}"

out="$(cd "$world" && omp plugin marketplace add "$repo" </dev/null 2>&1)" || fail "marketplace add: $out"
out="$(cd "$world" && omp plugin install super-fr@derio-net--super-fr </dev/null 2>&1)" || fail "plugin install: $out"
out="$(cd "$world" && omp plugin list </dev/null 2>&1)" || fail "plugin list: $out"
expect_grep 'super-fr@derio-net--super-fr' "$out" "omp lists the installed plugin"
installed="$(find "$HOME/.omp/plugins" -path '*super-fr*/hooks/pre/fr-omp.js' | head -n 1)"
[ -n "$installed" ] || fail "omp installed no hooks/pre/fr-omp.js"
cmp -s "$installed" "$committed" || fail "the installed bundle differs from the committed one"

# A stand-in fr: an identity for the pin, and an idle run for the stop guard.
cat >"$world/bin/fr" <<'EOF'
#!/bin/sh
case "$*" in
  "--identity") echo "9.9.9 /opt/fr pkg"; exit 0 ;;
  "run check --idle --format json")
    echo '{"idle": true, "position": "p1", "next_command": "fr run advance r1", "run": "r1", "detail": "advanceable"}'
    exit 3 ;;
esac
exit 1
EOF
chmod +x "$world/bin/fr"
export PATH="$world/bin:$PATH"

base="$world/base"
mkdir -p "$base/$ART/plans"
: >"$base/$ART/plans/.keep"
printf 'hello\n' >"$base/hello.txt"
git -C "$base" init -q -b main
git -C "$base" add .
git -C "$base" commit -qm init
ws="$HOME/.cache/fr/worktrees/base/feat"
mkdir -p "$(dirname "$ws")"
git -C "$base" worktree add -q -b feat "$ws"
printf '{"toplevel": "%s", "mode": "worktree", "branch": "feat"}' "$ws" >"$ws/.fr-isolation"
mkdir -p "$FR_SENTINEL_DIR"
printf '{"repo_root": "%s", "skill": "fr-goal", "started_at": "2026-12-15T00:00:00Z"}' "$base" \
  >"$FR_SENTINEL_DIR/s1.json"
export FR_CD_ALLOW_PREFIXES="$HOME/.cache/fr/worktrees"

fixtures="$repo/tests/fixtures/omp"
drive() { # [--session-start] <event> <fixture> <cwd>
  local start=""
  if [ "$1" = --session-start ]; then start="$1"; shift; fi
  (cd "$repo" && bun run packages/fr-omp-extension/test/drive.ts ${start:+"$start"} "$installed" "$1" "$2" "$3" s1 main 2>&1)
}
bashwrite="$world/bash-write.json"
printf '{"toolName": "bash", "toolCallId": "t", "input": {"command": "echo hi > out.txt"}}' >"$bashwrite"

out="$(drive tool_call "$fixtures/tool_call/write.json" "$base")"
expect_grep '"block":true' "$out" "a base-clone write is blocked"
expect_grep 'not inside an fr-isolation workspace' "$out" "with fr's reason"
out="$(drive tool_call "$fixtures/tool_call/write.json" "$ws")"
expect_grep '^null$' "$out" "a workspace write is allowed"

out="$(drive tool_call "$bashwrite" "$base")"
expect_grep '"block":true' "$out" "a base-clone shell write is blocked while armed"
expect_grep 'fr pipeline active' "$out" "with the shell gate's reason"
out="$(drive --session-start tool_call "$bashwrite" "$ws")"
expect_grep '^null$' "$out" "after session_start a workspace shell call runs as written, pinned through the environment"
out="$(drive tool_call "$bashwrite" "$ws")"
expect_grep "\"command\":\"export FR_HARNESS_FR='9.9.9 /opt/fr pkg' FR_HARNESS=omp; echo hi > out.txt\"" "$out" \
  "without a session_start it runs with the pin prefix"

# The idle guard asks only about the workspace a session is bound to (super-fr#2041): bind s1
# in the session index, in the shape fr writes it.
mkdir -p "$FR_SESSIONS_DIR"
printf '{"session_id": "s1", "harness": "omp", "repo_root": "%s", "branch": "feat", "worktree": "%s", "profile": "host"}' \
  "$base" "$ws" >"$FR_SESSIONS_DIR/s1.json"
out="$(drive session_stop "$fixtures/events/session_stop-main.json" "$base")"
expect_grep '"decision":"block"' "$out" "an idle main session's stop is blocked"
expect_grep 'fr run advance r1' "$out" "naming the next command"

echo "ok: omp-extension"
