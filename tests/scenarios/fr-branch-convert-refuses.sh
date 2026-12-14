#!/usr/bin/env bash
# Row fr-branch-convert-refuses (spec 2026-12-12-fr-branch-layout R18, R23): what is in the way of
# `fr placement convert --yes` is named and nothing moves: a file nobody committed in the shared
# `fr` worktree, a commit nobody pushed, and a hold of the merge queue. A branch that moves while
# the command runs is fetched, converted and checked again, and what came is in the result. A
# command killed while it pushes leaves the branch as it was, and the next run converts it.
# Everything is below one temporary directory; nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_fr_branch.sh"
scenario_require_fresh_repo
HOME="$FRB_TOP/home" && mkdir -p "$HOME" && export HOME
export FR_ISOLATION_TARGET=worktree
old_world
cd "$WORK" || fail "cd $WORK"

# The shared worktree as an older fr left it.
shared="$HOME/.cache/fr/worktrees/work/fr"
git worktree add -q -B fr "$shared" refs/remotes/origin/fr || fail "the shared worktree"
git config branch.fr.remote origin && git config branch.fr.merge refs/heads/fr

refused() {  # refused <pattern> <what>: exit 2, the reason named, the branch as it was
  local at; at="$(tip)"
  only_ours "$WORK"
  run_fr out placement convert --yes
  require_exit 2 "$out"
  expect_grep "$1" "$out" "$2"
  [ "$(tip)" = "$at" ] || fail "$2: the branch moved"
}

echo "half a thought" > "$shared/features/feat__open/docs/fr/plans/2026-12-11-open/notes.md"
refused 'notes\.md' "a file nobody committed"
git -C "$shared" add -A && git -C "$shared" commit -qm "chore(fr): a session's own" || fail "commit"
refused "a session's own" "a commit nobody pushed"
git -C "$shared" push -q origin fr || fail "push what the session had"
git fetch -q origin

hold="$(git commit-tree "main^{tree}" -p main -m "fr-hold: open scope work wave 1 opened 2026-12-01T00:00:00Z refreshed 2026-12-01T00:00:00Z")"
git push -q origin "$hold:refs/heads/fr-hold/queue" || fail "the queue's hold"
refused 'fr-hold/queue|queue' "a landing under way"
git push -q origin :refs/heads/fr-hold/queue && git fetch -q --prune origin || fail "clear the hold"

# Killed while it pushes: a hook holds the push open until this script has killed the command.
hooks="$(git rev-parse --path-format=absolute --git-common-dir)/hooks"
mkdir -p "$hooks"
cat > "$hooks/pre-push" <<HOOK
#!/bin/sh
touch "$FRB_TOP/pushing"
while [ ! -e "$FRB_TOP/killed" ]; do sleep 0.2; done
touch "$FRB_TOP/stopped"; exit 1
HOOK
chmod +x "$hooks/pre-push"
at="$(tip)"
only_ours "$WORK"
"$CANDIDATE" -P -m fr placement convert --yes > "$FRB_TOP/killed.txt" 2>&1 &
job=$!
for _ in $(seq 1 600); do
  [ -e "$FRB_TOP/pushing" ] && break
  kill -0 "$job" 2>/dev/null || break
  sleep 0.2
done
[ -e "$FRB_TOP/pushing" ] || { cat "$FRB_TOP/killed.txt" >&2; kill -9 "$job" 2>/dev/null; fail "it never pushed"; }
kill -9 "$job" && wait "$job" 2>/dev/null
touch "$FRB_TOP/killed"   # the git that it left behind ends too, before the hook is replaced
for _ in $(seq 1 100); do [ -e "$FRB_TOP/stopped" ] && break; sleep 0.2; done
[ -e "$FRB_TOP/stopped" ] || fail "the push that was left behind never ended"
rm -f "$hooks/pre-push"
[ "$(tip)" = "$at" ] || fail "a command that was killed moved the branch"

# The branch moves under the command: the hook pushes another session's work once, first.
late="features/feat__open/docs/fr/plans/2026-12-11-open/late.md"
git clone -q -b fr "$ORIGIN" "$FRB_TOP/elsewhere" || fail "another clone"
only_ours "$FRB_TOP/elsewhere"
cat > "$hooks/pre-push" <<HOOK
#!/bin/sh
[ -e "$FRB_TOP/moved" ] && exit 0
touch "$FRB_TOP/moved"
cd "$FRB_TOP/elsewhere" || exit 1
unset \$(git rev-parse --local-env-vars)
echo late > "$late" && git add -A && git commit -qm "came meanwhile" && git push -q origin fr
exit 0
HOOK
chmod +x "$hooks/pre-push"
only_ours "$WORK"
run_fr out placement convert --yes
require_exit 0 "$out"
[ -e "$FRB_TOP/moved" ] || fail "the branch did not move under the command: $out"
expect_grep 'is converted' "$out" "it starts again and converts"
[ "$(git -C "$ORIGIN" log -1 --format=%s "fr^1")" = "came meanwhile" ] \
  || fail "the conversion is not of the branch as it was pushed last"
expect_grep '2026-12/open/.*late\.md$' "$(on_fr)" "what came meanwhile is in the result"
refuse_grep '__[^/]*/' "$(on_fr)" "a directory of the old layout is left"
rm -f "$hooks/pre-push"
run_fr out placement convert --yes
require_exit 0 "$out"
expect_grep 'nothing to do' "$out" "run again"
echo "ok: fr-branch-convert-refuses"
