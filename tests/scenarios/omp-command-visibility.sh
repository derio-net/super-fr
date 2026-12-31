#!/usr/bin/env bash
# Rows omp-command-as-written, omp-pin-survives-without-prefix and omp-pin-keeps-fr-working
# (spec 2026-12-batch-omp-command-visibility, super-fr#2390): omp shows and approves the command
# the agent wrote, and the pin still reaches the shell.
#
# The real `omp acp`, in a throwaway HOME (never the operator's ~/.omp, and no approval setting
# but the walk's own rule `git status*: allow`), with this checkout's plugin installed through
# `omp plugin`, a mock model on 127.0.0.1 and an ACP client (omp_acp_walk.py). It checks:
#   1. `git status --short` runs with no card, as written;
#   2. another command raises a card whose title and input are the command as written;
#   3. a stand-in fr sees the pin and FR_HARNESS=omp, called directly, through a script and
#      through a nested shell; the candidate's fr, reached with a pin naming another fr, is
#      refused in the same three ways;
#   4. `unset FR_HARNESS_FR` is shown as written, the next call carries the prefix, the one
#      after is unchanged and has the pin; a denied restoring call keeps the prefix on the next
#      one; a denied naming call leaves the next one unchanged;
#      a naming call that ran into its time limit, or one with omp's shell visualization off,
#      costs one restoring call, and a service that names a variable costs none;
#   5. with a project .env that names FR_HARNESS_FR, each command carries the prefix; so does a
#      call into a link whose real directory lies below an .envrc that names it;
#   6. after the fr moved, the extension's own child gets no FR_HARNESS_FR and is not refused;
#   7. with an fr that gives no identity, the session starts, the shell has FR_HARNESS=omp, and
#      the command is unchanged;
#   8. a copied prefix does not reach omp, and `reject x` reaches it as written;
#   9. while a pipeline is armed, a base-clone write by bash is blocked with fr's reason;
#  10. the candidate's fr reads this walk's session file, with a plain and a prefixed command,
#      and gives both without the prefix.
#
# Needs `omp`, `bun` and `python3` on PATH. Without one it prints why and exits 3 (not run),
# which tests/integration/test_scenarios.py reports as a skip, never a pass.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

repo="$(cd "$here/../.." && pwd)"
for tool in omp bun python3; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "not run: omp-command-visibility needs \`$tool\` on PATH (the real omp acp walk)"
    exit 3
  fi
done
cand="$(command -v fr)" # the candidate, first on PATH
py="$(candidate_python)"
walker="$here/omp_acp_walk.py"

world="$(mktemp -d)"
world="$(cd "$world" && pwd -P)"
cleanup() {
  pkill -9 -f "$world" 2>/dev/null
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

# A stand-in for the harness's fr, first on PATH: its identity for the pin, and fr's refusal of
# a pin that names another fr. `moved` changes its identity, `no-identity` takes it away.
ID="9.9.9 /opt/fr-standin"
PREFIX="export FR_HARNESS_FR='$ID' FR_HARNESS=omp; "
cat >"$world/bin/fr" <<EOF
#!/bin/sh
id='$ID'
[ -e "$world/moved" ] && id='9.9.10 /moved/fr-standin'
if [ "\$1" = --identity ]; then
  [ -e "$world/no-identity" ] && exit 1
  echo "\$id"
  exit 0
fi
if [ -n "\${FR_HARNESS_FR:-}" ] && [ "\$FR_HARNESS_FR" != "\$id" ]; then
  echo "refused \$* pin=\$FR_HARNESS_FR" >>"$world/fr.log"
  echo "fr-standin: refusing, the pin names another fr" >&2
  exit 2
fi
echo "ran \$* pin=\${FR_HARNESS_FR-unset} harness=\${FR_HARNESS-unset}" >>"$world/fr.log"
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

# --- the main walk: points 1-4, 6, 8, 9 ------------------------------------------------------
walk "$proj" "[
 {\"command\": \"git status --short\"},
 {\"command\": \"fr probe\"},
 {\"command\": \"sh $world/probe.sh\"},
 {\"command\": \"bash -c 'fr probe'\"},
 {\"command\": \"$cand skills\"},
 {\"command\": \"sh $world/cand.sh\"},
 {\"command\": \"bash -c '$cand skills'\"},
 {\"command\": \"unset FR_HARNESS_FR\"},
 {\"command\": \"fr probe\"},
 {\"command\": \"fr probe\"},
 {\"command\": \"unset FR_HARNESS_FR\"},
 {\"command\": \"fr probe\", \"deny\": true},
 {\"command\": \"fr probe\"},
 {\"command\": \"fr probe\"},
 {\"command\": \"export FR_HARNESS=elsewhere\", \"deny\": true},
 {\"command\": \"fr probe\"},
 {\"command\": \"${PREFIX}fr probe\"},
 {\"command\": \"reject x\"},
 {\"command\": \"touch $world/moved\"},
 {\"command\": \"fr isolation up --branch feat-x\"},
 {\"command\": \"rm $world/moved\"},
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
# 3. The pin reaches fr directly, through a script and through a nested shell, unprefixed.
for i in 1 2 3; do
  expect_grep "^seen pin=$ID harness=omp$" "$(step $i output)" "3: step $i's fr sees the pin"
done
expect_eq "$(step 2 ran)" "sh $world/probe.sh" "3: the script call reaches omp as written"
expect_eq "$(step 3 ran)" "bash -c 'fr probe'" "3: the nested shell reaches omp as written"
for i in 4 5 6; do
  expect_grep "refusing" "$(step $i output)" "3: step $i's candidate fr is refused under a pin naming another fr"
  refuse_grep "export FR_HARNESS" "$(step $i ran)" "3: step $i reaches omp as written"
done
# 4. A naming command re-pins the next calls until one has run to its end.
expect_eq "$(step 7 ran)" "unset FR_HARNESS_FR" "4: the naming command is shown as written"
expect_eq "$(step 8 ran)" "${PREFIX}fr probe" "4: the next call carries the prefix"
expect_grep "^seen pin=$ID harness=omp$" "$(step 8 output)" "4: the prefixed call has the pin"
expect_eq "$(step 9 ran)" "fr probe" "4: the call after it is unchanged"
expect_grep "^seen pin=$ID harness=omp$" "$(step 9 output)" "4: and has the pin"
expect_eq "$(step 10 ran)" "unset FR_HARNESS_FR" "4: a second naming command is shown as written"
expect_eq "$(step 11 card)" "shown" "4: the restoring call raises a card"
expect_eq "$(step 11 status)" "failed" "4: the restoring call is denied"
expect_eq "$(step 12 ran)" "${PREFIX}fr probe" "4: after a denied restoring call the prefix stays"
expect_eq "$(step 13 ran)" "fr probe" "4: and goes once a restoring call ran"
expect_eq "$(step 14 card.command)" "export FR_HARNESS=elsewhere" "4: the denied naming call is shown as written"
expect_eq "$(step 15 ran)" "fr probe" "4: a denied naming call leaves the next call unchanged"
expect_grep "^seen pin=$ID harness=omp$" "$(step 15 output)" "4: with the pin intact"
# 8. A copied prefix is taken off; omp's own commands reach it as written.
expect_eq "$(step 16 ran)" "fr probe" "8: a copied prefix does not reach omp"
expect_eq "$(step 17 ran)" "reject x" "8: reject reaches omp as written"
# 6. After the fr moved, the shell's fr is refused, but the extension's own child is not.
expect_grep "refusing" "$(step 19 output)" "6: the shell's fr, pinned to the old identity, is refused"
for _ in $(seq 1 50); do grep -q '^ran isolation attach' "$world/fr.log" 2>/dev/null && break; sleep 0.1; done
expect_grep "^ran isolation attach .*--branch feat-x --harness omp pin=unset harness=omp$" "$(cat "$world/fr.log")" \
  "6: the extension's bind starts fr without FR_HARNESS_FR"
refuse_grep "^refused isolation attach" "$(cat "$world/fr.log")" "6: and fr does not refuse it"
# 9. An armed pipeline still blocks a base-clone write, with fr's reason.
expect_grep "fr pipeline active" "$(step 22 output)" "9: the base-clone write is blocked with fr's reason"
[ ! -e "$proj/out.txt" ] || fail "9: the blocked write ran"

# 10. The candidate reads this walk's session file: prefixed and plain commands, both unprefixed.
sid="$(python3 "$walker" get "$main" session -)"
file="$(find "$HOME/.omp/agent/sessions" -name "*_$sid.jsonl" | head -n 1)"
[ -n "$file" ] || fail "10: omp wrote no session file for $sid"
grep -Fq "\"${PREFIX}fr probe\"" "$file" || fail "10: the session file holds no prefixed command"
read_back="$(FR_HARNESS=omp PI_SESSION_ID="$sid" "$py" -I -c '
from os import environ
from fr.run.telemetry import orchestrator_ran_since
seen = []
orchestrator_ran_since(environ, lambda command: seen.append(command) or False, "2000-01-01T00:00:00+00:00")
print("\n".join(seen))')" || fail "10: the candidate could not read the session file"
[ "$(grep -cx 'fr probe' <<<"$read_back")" -ge 4 ] || fail "10: the candidate reads every fr probe as written: $read_back"
refuse_grep "^export FR_HARNESS" "$read_back" "10: the candidate reads no command with the prefix"

# --- 5. a project .env that names the pin ----------------------------------------------------
dotenv="$world/dotenv"
mkdir -p "$dotenv"
git -C "$dotenv" init -q -b main
printf 'FR_HARNESS_FR=1.0.0 /dotenv/fr\n' >"$dotenv/.env"
walk "$dotenv" '[{"command": "fr probe"}, {"command": "fr probe"}]' dotenv
for i in 0 1; do
  expect_eq "$(step $i ran)" "${PREFIX}fr probe" "5: under a project .env step $i carries the prefix"
  expect_grep "^seen pin=$ID harness=omp$" "$(step $i output)" "5: and has the pin"
done

ln -s "$world/envrc/sub" "$proj/link"
mkdir -p "$world/envrc/sub"
printf 'export FR_HARNESS_FR=other\n' >"$world/envrc/.envrc"
walk "$proj" '[{"command": "cd link && fr probe"}, {"command": "fr probe"}]' link
expect_eq "$(step 0 ran)" "${PREFIX}cd link && fr probe" "5: a call below an .envrc behind a link carries the prefix"
expect_eq "$(step 1 ran)" "fr probe" "5: a call outside it does not"

# --- 4. the other ways a naming call ends -----------------------------------------------------
walk "$proj" '[
 {"command": "unset FR_HARNESS_FR; sleep 9", "timeout": 3},
 {"command": "sleep 4"},
 {"command": "fr probe"},
 {"command": "fr probe"},
 {"command": "echo $FR_HARNESS_FR", "name": "svc"},
 {"command": "fr probe"}
]' ends
expect_eq "$(step 1 ran)" "${PREFIX}sleep 4" "4: beside a naming call in the background the prefix stays"
expect_eq "$(step 2 ran)" "${PREFIX}fr probe" "4: after its time limit one call restores the pin"
expect_eq "$(step 3 ran)" "fr probe" "4: and the next is unchanged"
expect_grep "^seen pin=$ID harness=omp$" "$(step 3 output)" "4: with the pin"
expect_eq "$(step 5 ran)" "fr probe" "4: a service that names a variable costs no prefix"
WALK_OMP_CONFIG=$'display:\n  shellVisualization: false\n' walk "$proj" '[
 {"command": "unset FR_HARNESS_FR"},
 {"command": "fr probe"},
 {"command": "fr probe"}
]' plain-shell
expect_eq "$(step 1 ran)" "${PREFIX}fr probe" "4: without shell visualization the next call restores the pin"
expect_eq "$(step 2 ran)" "fr probe" "4: and the one after is unchanged"
expect_grep "^seen pin=$ID harness=omp$" "$(step 2 output)" "4: with the pin"

# --- 7. an fr that gives no identity ---------------------------------------------------------
touch "$world/no-identity"
walk "$proj" '[{"command": "fr probe"}]' no-identity
expect_eq "$(step 0 ran)" "fr probe" "7: with no identity the command is unchanged"
expect_grep "^seen pin=unset harness=omp$" "$(step 0 output)" "7: and the shell has FR_HARNESS=omp"

# Nothing this scenario started is still running.
if command -v pgrep >/dev/null 2>&1; then
  for _ in $(seq 1 30); do pgrep -f "$world" >/dev/null || break; sleep 0.1; done
  ! pgrep -f "$world" >/dev/null || fail "a process of the walk is still running: $(pgrep -fl "$world")"
fi

echo "ok: omp-command-visibility"
