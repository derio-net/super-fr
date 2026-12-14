#!/usr/bin/env bash
# Rows fr-branch-convert and fr-branch-old-ids-resolve (spec 2026-12-12-fr-branch-layout R9, R10,
# R14-R18, R23): `fr placement convert` on a made-up branch in the old layout that has one of each
# thing deciding a row, a debt line or a gate: directories `fr placement move` made, ledgers, a
# file changed after its merge, an open feature, an epic, and one old name that two features had.
# Without --yes no ref moves anywhere. With it the branch gets one merge commit on top of the old
# tip by a plain push; every file arrives with its bytes; the rows, the debt and the gates of each
# run are the same when read from a clone made afterwards; and every old id and path still finds
# its file, the one two features had being refused with both names. A second run does nothing.
# Everything is below one temporary directory; nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_fr_branch.sh"
scenario_require_fresh_repo
HOME="$FRB_TOP/home" && mkdir -p "$HOME" && export HOME
export FR_ISOLATION_TARGET=worktree
old_world

# One old name that two features had, and references in the forms that older texts use.
elsewhere "features/feat__p/OWNER" "feat/p
"
elsewhere "features/feat__p/docs/fr/specs/2026-12-08-twice-design.md" "# P
"
elsewhere "features/feat__q/OWNER" "feat/q
"
elsewhere "features/feat__q/docs/fr/specs/2026-12-08-twice-design.md" "# Q
"
git -C "$WORK" fetch -q origin
cd "$WORK" || fail "cd $WORK"
says "$CANDIDATE" "$WORK" "$FRB_TOP/before.json"
old="$(tip)"
blobs() { git -C "$ORIGIN" ls-tree -r "$1"; }
blobs "$old" > "$FRB_TOP/old.txt"

# Without --yes: what it would do, and no ref anywhere is another one.
before="$(refs)"
run_fr out placement convert
require_exit 0 "$out"
expect_grep 'nothing was written' "$out" "the dry run says so"
expect_grep '7 rows' "$out" "the dry run says what it compared"
[ "$(refs)" = "$before" ] || fail "a ref moved without --yes"

only_ours "$WORK"
run_fr out placement convert --yes
require_exit 0 "$out"
expect_grep 'is converted' "$out" "the conversion says it is done"
new="$(tip)"
parents="$(git -C "$ORIGIN" show -s --format=%P "$new")"
[ "${parents%% *}" = "$old" ] || fail "the old tip is not the first parent of the new one: $parents"
[ "$(wc -w <<< "$parents" | tr -d ' ')" = 2 ] || fail "not one merge commit: $parents"
[ "$(git -C "$ORIGIN" rev-list --count --first-parent "$old..$new")" = 1 ] || fail "more than one commit"
stray="$(git -C "$ORIGIN" ls-tree --name-only fr | grep -vxE 'README\.md|features|epics|repo' || true)"
[ -z "$stray" ] || fail "the top level holds more than R1 names: $stray"
refuse_grep '__[^/]*/' "$(on_fr)" "a directory of the old layout is left"

# Every file arrives with its bytes. fr's own bookkeeping has another form now, and a journal
# that went on after its merge is two files.
blobs "$new" > "$FRB_TOP/new.txt"
while read -r _ _ blob path; do
  case "$path" in
    README.md | */OWNER | */BASE | */HEADS | */FORK | */merged.yaml | ledger/*) continue ;;
  esac
  grep -q " $blob" "$FRB_TOP/new.txt" || fail "$path did not arrive as it was"
done < "$FRB_TOP/old.txt"

# The same rows, debt and gates, read by a clone that has only the converted branch.
git clone -q "$ORIGIN" "$FRB_TOP/reader" || fail "a clone made afterwards"
says "$CANDIDATE" "$FRB_TOP/reader" "$FRB_TOP/after.json"
same "$FRB_TOP/before.json" "$FRB_TOP/after.json" "before and after"

# Old names find their files: a spec by its id, a run, and a plan by the path older texts give.
for name in 2026-12-01-a 2026-12-a 2026-12/a; do
  run_fr out spec show "$name"
  require_exit 0 "$out"
  expect_grep 'features/2026-12/a/spec\.md' "$out" "fr spec show $name"
done
run_fr out run status r-a
require_exit 0 "$out"
expect_grep 'feat/a' "$out" "a run by its old id"
run_fr out pickup docs/fr/plans/2026-12-01-a --phase 1
require_exit 0 "$out"
run_fr out journal render --scope plan --slug 2026-12-01-a
require_exit 0 "$out"
expect_grep 'one' "$out" "a plan's journal by its old id"
run_fr out spec show 2026-12-08-twice
[ "$RC" -ne 0 ] || fail "an id two features had was answered: $out"
expect_grep '2026-12-p' "$out" "the refusal names the one"
expect_grep '2026-12-q' "$out" "the refusal names the other"

run_fr out placement convert --yes
require_exit 0 "$out"
expect_grep 'nothing to do' "$out" "a second run"
[ "$(tip)" = "$new" ] || fail "a second run moved the branch"
echo "ok: fr-branch-convert"
