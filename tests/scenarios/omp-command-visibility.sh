#!/usr/bin/env bash
# Rows omp-command-as-written, omp-pin-survives-without-prefix and omp-pin-keeps-fr-working
# (spec 2026-12-batch-omp-command-visibility, super-fr#2390): omp shows and approves the command
# the agent wrote, and the pin still reaches the shell.
#
# The real omp, in a throwaway HOME (never the operator's ~/.omp, and no approval setting but the
# walk's own rule `git status*: allow`), with this checkout's plugin installed through
# `omp plugin`, a mock model on 127.0.0.1, and an ACP client and a terminal (_omp_acp_walk.py).
# It checks:
#   1. `git status --short` runs with no card, as written;
#   2. another command raises a card whose title and input are the command as written;
#   3. a stand-in fr sees the pin and FR_HARNESS=omp, called directly, through a script, through
#      a nested shell, in a service, in a subagent and in a PTY call; the candidate's fr, reached with a pin naming another
#      fr, is refused;
#   4. after `unset FR_HARNESS_FR`, after a syntax error and with a project .env that names the
#      variable, the next command is as written and has the pin;
#   5. the operator's own PI_SHELL_PREFIX still runs, behind the pin;
#   6. in the terminal, with zsh, `!cd sub` moves the session and the next `!` command is pinned;
#   7. with an fr that gives no identity, the command is as written and has FR_HARNESS=omp;
#   8. a copied pin does not reach omp, and `reject x` reaches it as written;
#   9. while a pipeline is armed, a base-clone write by bash is blocked with fr's reason;
#  10. the candidate's fr reads the session file omp wrote in this walk, each command as written.
#
# Needs `omp`, `bun`, `python3` and `zsh` on PATH. Without one it prints why and exits 3 (not run),
# which tests/integration/test_scenarios.py reports as a skip, never a pass.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

repo="$(cd "$here/../.." && pwd)"
for tool in omp bun python3 zsh; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "not run: omp-command-visibility needs \`$tool\` on PATH (the real omp acp walk)"
    exit 3
  fi
done
cand="$(command -v fr)" # the candidate, first on PATH
py="$(candidate_python)"
walker="$here/_omp_acp_walk.py"

world="$(mktemp -d)"
world="$(cd "$world" && pwd -P)"
# omp's daemon for this HOME: its command line names no directory, so only its open files tell it
# apart from the operator's.
daemon_pids() {
  command -v lsof >/dev/null 2>&1 && lsof -t "$world/home/.omp/run/daemon/daemon.lock" "$world/home/.omp/run/daemon/daemon.db" 2>/dev/null
}
walk_pids() { pgrep -f "$world"; daemon_pids; }
cleanup() {
  for pid in $(walk_pids); do kill -9 "$pid" 2>/dev/null; done
  rm -rf "$world"
}
trap cleanup EXIT

# The walk sees only this world: none of the caller's omp, fr, XDG or venv state.
for name in $(compgen -e); do
  case "$name" in PI_* | OMP* | FR_* | XDG_* | VIRTUAL_ENV) unset "$name" ;; esac
done
real_home="$HOME"
export HOME="$world/home" FR_SENTINEL_DIR="$world/sentinels"
mkdir -p "$HOME" "$FR_SENTINEL_DIR" "$world/bin"
# omp's plugin install may reach bun's cache: the operator's, read-only, rather than a download.
export BUN_INSTALL_CACHE_DIR="${BUN_INSTALL_CACHE_DIR:-$real_home/.bun/install/cache}"

out="$(cd "$world" && omp plugin marketplace add "$repo" </dev/null 2>&1)" || fail "marketplace add: $out"
out="$(cd "$world" && omp plugin install super-fr@derio-net--super-fr </dev/null 2>&1)" || fail "plugin install: $out"
[ -n "$(find "$HOME/.omp/plugins" -path '*super-fr*/hooks/pre/fr-omp.js' | head -n 1)" ] ||
  fail "omp installed no hooks/pre/fr-omp.js"

# A stand-in for the harness's fr, first on PATH: its identity for the pin, and what it sees.
ID="9.9.9 /opt/fr-standin"
PIN="export FR_HARNESS_FR='$ID' FR_HARNESS=omp; "
cat >"$world/bin/fr" <<EOF
#!/bin/sh
if [ "\$1" = --identity ]; then
  [ -e "$world/no-identity" ] && exit 1
  echo "$ID"
  exit 0
fi
echo "seen pin=\${FR_HARNESS_FR-unset} harness=\${FR_HARNESS-unset}"
EOF
chmod +x "$world/bin/fr"
export PATH="$world/bin:$PATH"
printf 'fr probe\n' >"$world/probe.sh"
printf '"%s" skills\n' "$cand" >"$world/cand.sh"

proj="$world/proj"
mkdir -p "$proj/$ART/plans"
: >"$proj/$ART/plans/.keep"
git -C "$proj" init -q -b main
git -C "$proj" add .
git -C "$proj" commit -qm init

walk() { # <project> <steps json> <name>: one omp acp session
  printf '%s\n' "$2" >"$world/$3.json"
  python3 "$walker" walk "$1" "$world/$3.json" "$world/$3.out" || fail "the $3 walk did not finish"
  run="$world/$3.out"
}
step() { python3 "$walker" get "$run" "$1" "$2"; }
expect_eq() { [ "$1" = "$2" ] || fail "$3: expected [$2], got [$1]"; }

seen="^seen pin=$ID harness=omp$"

walk "$proj" "[
 {\"command\": \"git status --short\"},
 {\"command\": \"fr probe\"},
 {\"command\": \"sh $world/probe.sh\"},
 {\"command\": \"bash -c 'fr probe'\"},
 {\"command\": \"$cand skills\"},
 {\"command\": \"sh $world/cand.sh\"},
 {\"command\": \"unset FR_HARNESS_FR FR_HARNESS\"},
 {\"command\": \"fr probe > $world/service.out; sleep 1\", \"name\": \"svc\"},
 {\"command\": \"unset FR_HARNESS_FR\"},
 {\"command\": \"fr probe\"},
 {\"command\": \"echo \\\"open\"},
 {\"command\": \"fr probe\"},
 {\"command\": \"${PIN}fr probe\"},
 {\"command\": \"reject x\"},
 {\"tool\": \"task\", \"context\": \"c\", \"tasks\": [{\"solutionSpace\": \"none\", \"task\": \"walk-child: fr probe > $world/child.out\"}]},
 {\"command\": \"for i in 1 2 3 4 5 6 7 8 9 10; do [ -s $world/child.out ] && break; sleep 1; done\"},
 {\"tool\": \"read\", \"path\": \"skill://fr-goal\"},
 {\"command\": \"echo hi > out.txt\"}
]" main
main="$run"

# 1. An allow rule matches the command as written: no card.
expect_eq "$(step 0 ran)" "git status --short" "1: git status reaches omp as written"
expect_eq "$(step 0 card)" "none" "1: git status raises no card"
expect_eq "$(step 0 status)" "completed" "1: git status runs"
# 2. The card shows the command as written.
expect_eq "$(step 1 card.title)" "fr probe" "2: the card's title is the command"
expect_eq "$(step 1 card.command)" "fr probe" "2: the card's input is the command"
expect_eq "$(step 1 ran)" "fr probe" "2: omp receives the command as written"
# 3. The pin reaches fr directly, through a script, a nested shell and a service.
for i in 1 2 3; do expect_grep "$seen" "$(step $i output)" "3: step $i's fr sees the pin"; done
for i in 4 5; do expect_grep "refusing" "$(step $i output)" "3: step $i's candidate fr is refused under a pin naming another fr"; done
for _ in $(seq 1 50); do [ -s "$world/service.out" ] && break; sleep 0.1; done
expect_grep "$seen" "$(cat "$world/service.out")" "3: a service's fr sees the pin"
expect_grep "$seen" "$(cat "$world/child.out" 2>/dev/null)" "3: a subagent's fr sees the pin"
grep -rhF "fr probe > $world/child.out" "$HOME/.omp/agent/sessions" --include='*.jsonl' | grep -F '"type":"toolCall"' | grep -F '"name":"bash"' >"$world/child.calls"
[ -s "$world/child.calls" ] || fail "3: no session file holds the subagent's bash call"
refuse_grep "export FR_HARNESS" "$(cat "$world/child.calls")" "3: a subagent's command reaches omp as written"
# 4. Whatever a command did to the shell, the next one is as written and has the pin.
for i in 9 11; do
  expect_eq "$(step $i ran)" "fr probe" "4: step $i is as written"
  expect_grep "$seen" "$(step $i output)" "4: step $i has the pin"
done
# 8. A copied pin is taken off; omp's own commands reach it as written.
expect_eq "$(step 12 ran)" "fr probe" "8: a copied pin does not reach omp"
expect_eq "$(step 13 ran)" "reject x" "8: reject reaches omp as written"
# 9. An armed pipeline still blocks a base-clone write, with fr's reason.
expect_grep "fr pipeline active" "$(step 17 output)" "9: the base-clone write is blocked with fr's reason"
[ ! -e "$proj/out.txt" ] || fail "9: the blocked write ran"

# 10. The candidate reads this walk's session file, each command as written.
sid="$(python3 "$walker" get "$main" session -)"
[ -n "$(find "$HOME/.omp/agent/sessions" -name "*_$sid.jsonl" | head -n 1)" ] || fail "10: omp wrote no session file for $sid"
read_back="$(FR_HARNESS=omp PI_SESSION_ID="$sid" "$py" -I -c '
from os import environ
from fr.run.telemetry import orchestrator_ran_since
seen = []
orchestrator_ran_since(environ, lambda command: seen.append(command) or False, "2000-01-01T00:00:00+00:00")
print("\n".join(seen))')" || fail "10: the candidate could not read the session file"
[ "$(grep -cx 'fr probe' <<<"$read_back")" -eq 4 ] || fail "10: the candidate reads every fr probe as written: $read_back"
refuse_grep "^export FR_HARNESS" "$read_back" "10: the candidate reads no command with the pin"

# --- 4 and 5: a project .env that names the variable, and the operator's own prefix -----------
dotenv="$world/dotenv"
mkdir -p "$dotenv"
git -C "$dotenv" init -q -b main
printf 'FR_HARNESS_FR=1.0.0 /dotenv/fr\n' >"$dotenv/.env"
PI_SHELL_PREFIX="export OWN=yes;" walk "$dotenv" '[{"command": "fr probe; echo own=$OWN"}]' dotenv
expect_eq "$(step 0 ran)" 'fr probe; echo own=$OWN' "5: with a prefix of the operator's own the command is as written"
expect_grep "$seen" "$(step 0 output)" "4: under a project .env the command has the pin"
expect_grep "^own=yes$" "$(step 0 output)" "5: the operator's own prefix ran"

# --- 6. the operator's `!` commands in the terminal -------------------------------------------
mkdir -p "$proj/sub"
printf '%s\n' "[
 {\"command\": \"env() { return 1; }\"},
 {\"command\": \"fr probe > $world/pty.out\", \"pty\": true}
]" >"$world/tui.json"
python3 "$walker" tui "$proj" "$world/tui.json" '!cd sub' "!{ pwd; fr probe; } > $world/user.out" 'walk' || fail "6: the terminal walk did not finish"
expect_eq "$(cat "$world/user.out" 2>/dev/null)" "$proj/sub
seen pin=$ID harness=omp" "6: !cd moved the session, and the next ! command is pinned"
# omp gives a PTY call no prefix, only a copy of the kept shell's environment. The function above
# breaks that copy, so the pin has to be in the command.
expect_grep "$seen" "$(cat "$world/pty.out" 2>/dev/null)" "3: a PTY call's fr sees the pin"

# --- 7. an fr that gives no identity ----------------------------------------------------------
touch "$world/no-identity"
walk "$proj" '[{"command": "fr probe"}]' no-identity
expect_eq "$(step 0 ran)" "fr probe" "7: with no identity the command is as written"
expect_grep "^seen pin=unset harness=omp$" "$(step 0 output)" "7: and the shell has FR_HARNESS=omp"

# Nothing this scenario started is still running, once its own omp daemon is told to end (a killed
# terminal session can hold it).
for pid in $(daemon_pids); do kill "$pid" 2>/dev/null; done
for _ in $(seq 1 50); do [ -z "$(walk_pids)" ] && break; sleep 0.1; done
[ -z "$(walk_pids)" ] || fail "a process of the walk is still running: $(ps -o pid,command -p "$(walk_pids | paste -sd, -)")"

echo "ok: omp-command-visibility"
