#!/usr/bin/env bash
# Rows omp-upgrade-keeps-agents, omp-fixed-path-move, omp-reload-keeps-workspace,
# omp-subagents-keep-rules and omp-stale-guard-notice (spec 2027-01-omp-plugin-recovery R1-R8):
# open omp sessions keep working across a super-fr upgrade.
#
# The real omp, in a throwaway HOME (never the operator's ~/.omp, ~/.claude or ~/.cache/fr), with
# none of the caller's PI_*, OMP*, FR_*, HC_* or XDG_* variables, a scripted model on 127.0.0.1
# (_omp_upgrade_walk.py) and interactive sessions in a private tmux server. The real
# scripts/install.sh runs from a copy of this checkout, whose release and agent and rule texts
# change before each install. It checks:
#   (d) sessions open on a versioned plugin directory when install.sh moves omp to the fixed path:
#       the install prints the recovery steps; a dispatch of fr-spec-reviewer fails with
#       Unknown agent, then runs after the printed skill read, and in another session after the
#       printed reload command, with the new agent text and fr's rules. Those sessions run the
#       extension of the last release before the fixed path (the tag v11.24.0), which drops the
#       binding on that reload: a session in the base clone is unbound by it, and bound again by
#       the printed `fr isolation up`;
#   (a) a session that started on the fixed path dispatches fr-spec-reviewer after the next
#       upgrade with no retry, and the child has the new agent text and fr's rules; that install
#       prints no recovery steps;
#   (b) that session's status line shows the stale-guard notice after the upgrade; after the
#       reload command it is gone, and the code then running is the new release's (its rules);
#   (c) with the real fr (the caller's, first on PATH: the candidate's install, or this
#       checkout's), the session is bound to its fr workspace once it starts, in fr's state and
#       its session index; it is still bound, by the same binding, after `/reload keep` and after
#       `/reload` (no detach was asked for), and unbound once the session ends;
#   (e) a subagent started while omp's plugin directory is missing gets every shipped rule;
#   and install.sh --uninstall removes the plugin, its marketplace and omp's copy.
#
# With OMP_UPGRADE_SHOTS=<dir>, the terminal at the notice, after `/reload keep` and once the
# notice is gone is saved there as ANSI text (notice-after-upgrade, reload-keep,
# notice-gone-after-reload).
#
# Needs `omp`, `python3`, `tmux`, `jq`, `rsync`, `git` and `fr` on PATH. Without one it prints why and
# exits 3 (not run), which tests/integration/test_scenarios.py reports as a skip, never a pass.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

repo="$(cd "$here/../.." && pwd)"
for tool in omp python3 tmux jq rsync git fr; do
  if ! command -v "$tool" >/dev/null 2>&1; then
    echo "not run: omp-upgrade-live needs \`$tool\` on PATH (the real omp, in a terminal)"
    exit 3
  fi
done
before=v11.24.0 # the last release whose extension detaches on a reload
git -C "$repo" cat-file -e "$before:plugins/super-fr/hooks/pre/fr-omp.js" 2>/dev/null || {
  echo "not run: omp-upgrade-live needs the tag $before in $repo (the old release's extension)"
  exit 3
}
shots="${OMP_UPGRADE_SHOTS:-}"
WAIT_S=180 # each wait: a session's start, a turn, a subagent, the end of a session

world="$(mktemp -d)"
world="$(cd "$world" && pwd -P)"
mkdir -p "$world/tools" "$world/bin" "$world/out" "$world/tmp"
for tool in omp python3 tmux jq rsync git; do ln -s "$(command -v "$tool")" "$world/tools/$tool"; done
# omp's daemon for this HOME: its command line names no directory, so only its open files tell it
# apart from the operator's.
daemon_pids() {
  command -v lsof >/dev/null 2>&1 && lsof -t "$world/home/.omp/run/daemon/daemon.lock" "$world/home/.omp/run/daemon/daemon.db" 2>/dev/null
}
cleanup() {
  [ -S "$world/tmux.sock" ] && tmux -S "$world/tmux.sock" kill-server 2>/dev/null
  for pid in $(pgrep -f "$world"; daemon_pids); do kill -9 "$pid" 2>/dev/null; done
  rm -rf "$world"
}
trap cleanup EXIT

# The real fr the sessions bind through: the caller's, as every scenario's (_common.sh).
real_fr="$(command -v fr)"
# The walk sees only this world. Names are kept, not dropped: install.sh writes to and deletes
# from whatever a caller's HERMES_HOME, CLAUDE_* or XDG_* names, and omp and fr read many more.
for name in $(compgen -e); do
  case "$name" in
    PATH | HOME | PWD | USER | LOGNAME | LANG | LC_* | TMPDIR | BUN_INSTALL_CACHE_DIR) ;;
    COLUMNS | NO_COLOR | CI | GIT_TERMINAL_PROMPT | GIT_AUTHOR_* | GIT_COMMITTER_*) ;;
    *) unset "$name" ;;
  esac
done
real_home="$HOME"
export HOME="$world/home" TMPDIR="$world/tmp" SHELL=/bin/bash TERM=xterm-256color
export FR_INSTALL_SKIP_PREFLIGHT=1 OMP_SKIP_SETUP=1
# omp's plugin install may reach bun's cache: the operator's, read-only, rather than a download.
export BUN_INSTALL_CACHE_DIR="${BUN_INSTALL_CACHE_DIR:-$real_home/.bun/install/cache}"
# Only the tools named above, stand-ins first: no npm, claude or herdr of the host's, and fr only
# through the wrapper below.
export PATH="$world/bin:$world/tools:/usr/bin:/bin"
mkdir -p "$HOME/.claude/plugins"
printf '{"version": 2, "plugins": {}}' >"$HOME/.claude/plugins/installed_plugins.json"
printf '{}' >"$HOME/.claude/settings.json"
printf '#!/bin/sh\nexit 0\n' >"$world/bin/uv"
printf '#!/bin/sh\necho 0.0.0-stand-in\n' >"$world/bin/devcontainer"
# No forge: `fr isolation status` asks gh for the workspace's pull request, and gets none.
printf '#!/bin/sh\nexit 1\n' >"$world/bin/gh"
# The real fr, which logs nothing itself: this wrapper writes each `fr isolation attach|detach`
# the extension asks for to fr-bind.log, then runs it.
cat >"$world/bin/fr" <<EOF
#!/bin/sh
case "\$1 \$2" in "isolation attach" | "isolation detach") echo "\$*" >>"$world/fr-bind.log" ;; esac
exec "$real_fr" "\$@"
EOF
chmod +x "$world/bin/uv" "$world/bin/devcontainer" "$world/bin/gh" "$world/bin/fr"

# An fr workspace for the sessions to start in, made by the real `fr isolation up` in host-worktree
# mode: a session that starts in one is bound to it.
base="$world/base"
mkdir -p "$base/$ART/plans"
: >"$base/$ART/plans/.keep"
git -C "$base" init -q -b main
out="$(cd "$base" && fr init validator-wrapper 2>&1)" || fail "fr init validator-wrapper: $out"
git -C "$base" add .
git -C "$base" commit -qm init
out="$(cd "$base" && FR_ISOLATION_TARGET=worktree fr isolation up --branch feat 2>&1)" || fail "fr isolation up: $out"
ws="$HOME/.cache/fr/worktrees/base/feat"
[ -f "$ws/.fr-isolation" ] || fail "fr isolation up made no workspace at $ws: $out"
# A session's binding, as the real fr keeps it: its `first_attached_at` when fr's state for the
# workspace lists it and its session index names the workspace, else nothing.
index() { printf '%s' "$HOME/.cache/fr/sessions/$1.json"; }
bound() { # <session id>
  local first
  first="$(fr isolation status --repo "$base" --format json 2>/dev/null |
    jq -r --arg s "$1" '.[] | select(.branch == "feat") | .sessions[] | select(.session_id == $s and .harness == "omp") | .first_attached_at')"
  [ -n "$first" ] && [ "$(jq -r .worktree "$(index "$1")" 2>/dev/null)" = "$ws" ] && printf '%s' "$first"
}
attached_at() { jq -r .attached_at "$(index "$1")" 2>/dev/null; }
listed() { # <session id>: the session as fr's state for the workspace lists it, or nothing
  fr isolation status --repo "$base" --format json | jq -c --arg s "$1" '.[].sessions[] | select(.session_id == $s)'
}
is_bound() { # <session id> <what>: fails with what fr holds when the session is not bound
  bound "$1" >/dev/null || {
    echo "fr's state: $(listed "$1"); its index: $(cat "$(index "$1")" 2>&1)" >&2
    fail "$2"
  }
}
ended() { # <session id> <what>: the session's binding is gone from fr's state and its index
  local end=$((SECONDS + WAIT_S))
  while [ -e "$(index "$1")" ] || [ -n "$(listed "$1")" ]; do
    [ $SECONDS -lt $end ] || {
      echo "fr's state: $(listed "$1"); its index: $(cat "$(index "$1")" 2>&1); fr-bind.log: $(cat "$world/fr-bind.log")" >&2
      fail "$2: the binding outlived the session"
    }
    sleep 1
  done
  expect_grep "detach --session $1" "$(cat "$world/fr-bind.log")" "$2: the end of the session asked fr to detach it"
}

# The source install.sh runs from: this checkout, whose release and texts `release` sets.
src="$world/src"
rsync -a --exclude=.git --exclude=.venv --exclude=node_modules --exclude=__pycache__ \
  --exclude=.pytest_cache --exclude='.coverage*' "$repo/" "$src/"
first="$(jq -r .version "$src/plugins/super-fr/.claude-plugin/plugin.json")"
core="${first%%[-+]*}"
second="${core%.*}.$((${core##*.} + 1))"
release() { # <version> <mark>: the release, and a mark in one agent's and one rule's text
  local manifest="$src/plugins/super-fr/.claude-plugin/plugin.json" file
  jq --arg v "$1" '.version = $v' "$manifest" >"$manifest.new" && mv "$manifest.new" "$manifest"
  for file in agents/fr-spec-reviewer.md:AGENTMARK rules/no-claude-p-batch.md:RULEMARK; do
    { cat "$repo/plugins/super-fr/${file%%:*}" && printf '\n%s-%s\n' "${file##*:}" "$2"; } \
      >"$src/plugins/super-fr/${file%%:*}"
  done
}
install() { # [args]: install.sh from the source copy; its output in $installed
  installed="$(bash "$src/scripts/install.sh" "$@" </dev/null 2>&1)" || {
    printf '%s\n' "$installed" >&2
    fail "install.sh $* failed"
  }
}
ompc() { (cd "$world" && omp plugin "$@" </dev/null 2>&1); }
plugin_dirs() { ls "$HOME/.omp/plugins/cache/plugins" 2>/dev/null; }

python3 "$here/_omp_upgrade_walk.py" model "$world/out" 2>"$world/model.err" &
waitfor() { # <path> <what>
  local end=$((SECONDS + WAIT_S))
  until [ -e "$1" ]; do
    [ $SECONDS -lt $end ] || fail "$2: nothing after ${WAIT_S}s"
    sleep 1
  done
}
waitfor "$world/out/port" "the scripted model's start"

T() { tmux -S "$world/tmux.sock" -f /dev/null "$@"; }
screen() { T capture-pane -p -J -t "$1" 2>/dev/null; }
shot() { # <session> <name>
  [ -n "$shots" ] || return 0
  mkdir -p "$shots"
  T capture-pane -p -e -t "$1" >"$shots/$2.ansi"
}
start() { # <session> <session id>: omp in the workspace, bound once its session_start ran
  T new-session -d -s "$1" -x 220 -y 50 -c "$ws" "omp --session-id $2"
  T set-option -g remain-on-exit on >/dev/null # a pane omp left stays readable
  waitfor "$(index "$2")" "session $1's start and bind"
  sleep 3
}
type_line() { # <session> <text>
  T send-keys -t "$1" -l "$2"
  sleep 1.5
  T send-keys -t "$1" Enter
}
turn() { # <session> <tag> <steps>: one prompt to the scripted model, until its last answer
  type_line "$1" "walk $2: $3"
  waitfor "$world/out/done-$2" "session $1's turn $2"
  sleep 2
}
reload() { # <session> <session id> <command>: done once the reloaded extension's session_start
  # attached the session again (fr rewrites the index's attached_at)
  local before end=$((SECONDS + WAIT_S))
  before="$(attached_at "$2")"
  type_line "$1" "$3"
  until [ "$(attached_at "$2")" != "$before" ]; do
    [ $SECONDS -lt $end ] || { screen "$1" >&2; fail "session $1: no reload after $3"; }
    sleep 1
  done
  sleep 3
}
rules_in() { # <file> <what>: every shipped rule's heading is in <file>
  local rule
  for rule in "$src"/plugins/super-fr/rules/*.md; do
    grep -qF -- "$(head -n 1 "$rule")" "$1" || fail "$2: no rule $(basename "$rule")"
  done
}
NOTICE="guards from $first: /reload keep when convenient"

# --- (d) the move from a versioned directory, under open sessions -----------------------------
# The omp install before the fixed path: the Claude Code marketplace clone, registered as is.
release "$first" ONE
old="$HOME/.claude/plugins/marketplaces/derio-net--super-fr"
mkdir -p "$old"
rsync -a "$src/" "$old/"
git -C "$repo" show "$before:plugins/super-fr/hooks/pre/fr-omp.js" >"$old/plugins/super-fr/hooks/pre/fr-omp.js"
out="$(ompc marketplace add "$old")" || fail "marketplace add: $out"
out="$(ompc install super-fr@derio-net--super-fr)" || fail "plugin install: $out"
expect_grep "___$first\$" "$(plugin_dirs)" "the versioned install has a versioned directory"
D1=01d10000-0000-7000-8000-0000000000d1
D2=01d20000-0000-7000-8000-0000000000d2
D3=01d30000-0000-7000-8000-0000000000d3
BIND="FR_ISOLATION_TARGET=worktree fr isolation up --branch feat"
start d1 "$D1"
start d2 "$D2"
# d3 sits in the base clone, as most omp sessions do, and is bound by its own `fr isolation up`.
T new-session -d -s d3 -x 220 -y 50 -c "$base" "omp --session-id $D3"
T set-option -g remain-on-exit on >/dev/null
sleep 8
turn d3 d3a "bash $BIND"
waitfor "$(index "$D3")" "session d3's bind"
is_bound "$D3" "the base-clone session is not bound by fr isolation up"
turn d1 d1a say
release "$first" TWO
install
expect_grep "Moving omp's derio-net--super-fr" "$installed" "the install moves omp to its copy"
expect_grep '/reload keep' "$installed" "the install names the reload command"
expect_grep 'skill://fr-goal' "$installed" "the install names the skill read"
expect_grep "without fr's rules until" "$installed" "the install says what the skill read lacks"
expect_grep 'fr isolation up --branch' "$installed" "the install says how the session binds again"
expect_grep '___current$' "$(plugin_dirs)" "the move leaves the fixed directory"
refuse_grep "___$first\$" "$(plugin_dirs)" "the move removed the versioned directory"
turn d1 d1b "task fr-spec-reviewer cd1b"
expect_grep 'Unknown agent' "$(cat "$world/out/result-d1b-1")" "the open session's dispatch fails"
[ ! -e "$world/out/child-cd1b.txt" ] || fail "a child ran for the failed dispatch"
turn d1 d1c "read skill://fr-goal ;; task fr-spec-reviewer cd1c"
waitfor "$world/out/child-cd1c.txt" "the dispatch after the skill read"
expect_grep 'AGENTMARK-TWO' "$(cat "$world/out/child-cd1c.txt")" "after the skill read the child has the new agent text"
reload d2 "$D2" '/reload keep'
turn d2 d2b "task fr-spec-reviewer cd2b"
waitfor "$world/out/child-cd2b.txt" "the dispatch after the reload command"
expect_grep 'AGENTMARK-TWO' "$(cat "$world/out/child-cd2b.txt")" "after the reload the child has the new agent text"
rules_in "$world/out/child-cd2b.txt" "after the reload the child"
type_line d3 '/reload keep'
ended "$D3" "the old extension's reload of session d3"
turn d3 d3b "bash $BIND"
waitfor "$(index "$D3")" "session d3's second bind"
is_bound "$D3" "the printed fr isolation up did not bind the session again"
d3_bound="$(bound "$D3")"
T clear-history -t d3
type_line d3 '/reload keep'
end=$((SECONDS + WAIT_S))
until [ "$(screen d3 | grep -c 'Reloaded')" -ge 2 ]; do # the first was the old extension's
  [ $SECONDS -lt $end ] || { screen d3 >&2; fail "session d3: no second reload"; }
  sleep 1
done
sleep 5 # an unbind would be started detached
[ "$(bound "$D3")" = "$d3_bound" ] || fail "the new extension's reload dropped the base-clone session's binding"
# One session ends at a time, and its unbind lands before anything else binds: fr keeps the
# workspace's bindings in one state file that it reads, changes and writes without a lock, so two
# unbinds at once can leave one of the sessions listed.
T kill-session -t d1
ended "$D1" "session d1"
T kill-session -t d2
ended "$D2" "session d2"
T kill-session -t d3
ended "$D3" "session d3"

# --- (a) (b) (c) an upgrade under a session on the fixed path ----------------------------------
A=01a10000-0000-7000-8000-0000000000a1
start a "$A"
is_bound "$A" "the session is not bound to its workspace once it started"
first_bound="$(bound "$A")"
turn a a1 say
refuse_grep 'guards from' "$(screen a)" "no notice before the upgrade"
release "$second" THREE
install
refuse_grep 'skill://fr-goal' "$installed" "a later install prints no recovery steps"
turn a a2 "task fr-spec-reviewer ca2"
refuse_grep 'Unknown agent' "$(cat "$world/out/result-a2-1")" "the dispatch after the upgrade"
waitfor "$world/out/child-ca2.txt" "the dispatch after the upgrade"
expect_grep 'AGENTMARK-THREE' "$(cat "$world/out/child-ca2.txt")" "the child has the new agent text"
rules_in "$world/out/child-ca2.txt" "the child after the upgrade"
expect_grep '___current$' "$(plugin_dirs)" "the upgrade keeps the fixed directory"
expect_grep "fr $second installed, $NOTICE" "$(screen a)" "the status line shows the notice"
shot a notice-after-upgrade
reload a "$A" '/reload keep'
shot a reload-keep
turn a a3 say
refuse_grep 'guards from' "$(screen a)" "the notice is gone after the reload"
shot a notice-gone-after-reload
expect_grep 'RULEMARK-THREE' "$(cat "$world/out/turn-a3.txt")" "the reloaded code serves the new release's rules"
refuse_grep 'RULEMARK-TWO' "$(cat "$world/out/turn-a3.txt")" "the reloaded code serves no older rule"
# The same binding, never dropped and made again: a detach between would start a new one.
is_bound "$A" "the binding is gone after /reload keep"
[ "$(bound "$A")" = "$first_bound" ] || fail "the binding is not the one made at the start after /reload keep"
reload a "$A" '/reload'
is_bound "$A" "the binding is gone after /reload"
[ "$(bound "$A")" = "$first_bound" ] || fail "the binding is not the one made at the start after /reload"
refuse_grep "detach --session $A" "$(cat "$world/fr-bind.log")" "a reload asked for no detach"

# --- (e) a subagent while omp's plugin directory is missing ----------------------------------
current="$HOME/.omp/plugins/cache/plugins/$(plugin_dirs | grep '___current$')"
mv "$current" "$current.away"
turn a a5 "task task ce"
waitfor "$world/out/child-ce.txt" "the subagent while the plugin directory is missing"
mv "$current.away" "$current"
rules_in "$world/out/child-ce.txt" "the subagent while the plugin directory is missing"

# The session ends: its binding goes.
T kill-session -t a
ended "$A" "session a"

# --- uninstall: the plugin, its marketplace and omp's copy -----------------------------------
install --uninstall
refuse_grep 'super-fr@derio-net--super-fr' "$(ompc list --json)" "uninstall removed the plugin"
refuse_grep 'derio-net--super-fr' "$(ompc marketplace list)" "uninstall removed the marketplace"
[ ! -e "$HOME/.cache/fr/omp/marketplace" ] || fail "uninstall left omp's copy"
echo "ok: omp-upgrade-live"
