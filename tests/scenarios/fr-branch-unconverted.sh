#!/usr/bin/env bash
# Row fr-branch-unconverted-safe (spec 2026-12-12-fr-branch-layout R19, R20, R21): the candidate
# beside the last released fr that writes the old layout, on one made-up branch. Before the
# conversion both say the same rows, debt and gates, and the candidate writes nothing there: it
# refuses, naming `fr placement convert`. A session of the released fr that is open while the
# branch is converted then pushes its work, which puts an old directory beside the clean ones.
# The candidate answers nothing from such a branch: it names the directory and the command, and
# the command folds the work in: the words of that session are in the clean layout, the old
# directory is gone, and nothing that was there changed.
# Everything is below one temporary directory; nothing reaches a forge. The released fr comes
# from this checkout's own tag, and the scenario fails without it.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_fr_branch.sh"
scenario_require_fresh_repo
HOME="$FRB_TOP/home" && mkdir -p "$HOME" && export HOME
export FR_ISOLATION_TARGET=worktree
old_world
released_fr
older="$FRB_TOP/older/work"   # another machine, where fr was not updated
mkdir -p "$FRB_TOP/older" && git clone -q "$ORIGIN" "$older" || fail "another machine's clone"
git -C "$older" config user.name another && git -C "$older" config user.email another@example.invalid
released() { HOME="$FRB_TOP/released-home" FR_SKIP_IDENTITY=1 "$RELEASED" -P -m fr "$@"; }

# 1. The same answers, and no write.
says "$RELEASED" "$older" "$FRB_TOP/released.json"
says "$CANDIDATE" "$WORK" "$FRB_TOP/candidate.json"
same "$FRB_TOP/released.json" "$FRB_TOP/candidate.json" "the released fr and the candidate"
cd "$WORK" || fail "cd $WORK"
before="$(tip)"
run_fr out isolation up --branch feat/new   # a workspace is no write of the placement branch
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/work/feat__new" || fail "no workspace: $out"
run_fr out journal add --scope debug --slug new --kind discovery --title t --body b
[ "$RC" -ne 0 ] || fail "the candidate wrote to a branch in the old layout: $out"
expect_grep 'fr placement convert' "$out" "the refusal names the command"
[ "$(tip)" = "$before" ] || fail "a refused write moved the branch"

# 2. A session of the released fr, open while the branch is converted.
cd "$older" || fail "cd $older"
only_ours "$older"
said="$(released isolation up --branch feat/late 2>&1)" || fail "the released fr's workspace: $said"
cd "$FRB_TOP/released-home/.cache/fr/worktrees/work/feat__late" || fail "no workspace: $said"
said="$(released journal add --scope debug --slug 2026-12-09-late --kind discovery \
  --title late --body "what that session found" 2>&1)" || fail "the released fr's journal: $said"
echo code > late.txt && git add late.txt && git commit -qm "feat: late" || fail "its code"

cd "$WORK" || fail "cd $WORK"
only_ours "$WORK"
run_fr out placement convert --yes
require_exit 0 "$out"
converted="$(tip)"
refuse_grep '__[^/]*/' "$(on_fr)" "the conversion left an old directory"

# 3. It pushes, as an fr that knows nothing of the conversion does.
cd "$FRB_TOP/released-home/.cache/fr/worktrees/work/feat__late" || fail "its workspace"
only_ours .
said="$(released push 2>&1)" || fail "the released fr's push: $said"
[ "$(tip)" != "$converted" ] || fail "the released fr pushed nothing: $said"
expect_grep '^features/feat__late/' "$(on_fr)" "an old directory is beside the clean ones"

# 4. Named, not answered from; then folded in.
cd "$WORK" || fail "cd $WORK"
git fetch -q origin
run_fr out acceptance status
[ "$RC" -ne 0 ] || fail "the candidate answered from a branch in two layouts: $out"
expect_grep 'features/feat__late' "$out" "the directory is named"
expect_grep 'fr placement convert --yes' "$out" "and the command that folds it in"
only_ours "$WORK"
run_fr out placement convert --yes
require_exit 0 "$out"
refuse_grep '__[^/]*/' "$(on_fr)" "an old directory is still there"
git -C "$ORIGIN" show "fr:features/$(git -C "$ORIGIN" ls-tree -r --name-only fr \
  | sed -n 's|^features/\(.*/debug/late\.md\)$|\1|p')" | grep -q "what that session found" \
  || fail "the session's words are not in the clean layout: $(on_fr)"
lost="$(git -C "$ORIGIN" diff --name-status "$converted" fr | grep -v '^A' || true)"
[ -z "$lost" ] || fail "folding the work in changed what was there: $lost"
git clone -q "$ORIGIN" "$FRB_TOP/reader" || fail "a clone made afterwards"
says "$CANDIDATE" "$FRB_TOP/reader" "$FRB_TOP/after.json"
same "$FRB_TOP/released.json" "$FRB_TOP/after.json" "before it all and after"
echo "ok: fr-branch-unconverted"
