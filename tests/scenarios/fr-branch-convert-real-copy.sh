#!/usr/bin/env bash
# Row fr-branch-convert-real-copy (spec 2026-12-12-fr-branch-layout R15, R16, R17): a copy of this
# repository's own `fr` branch, as it was at its newest commit in the old layout, converted by the
# candidate. The copy is made of the refs this checkout has (origin/fr, origin/fr-config and
# origin/main as of that commit's date, and the feature branches as they are) in a bare
# repository that has no remote at all, so the real branch is out of reach and the scenario works
# after the real conversion too. The released
# fr says the rows, the debt and the gates of the copy before, the candidate after, and they are
# the same; every file arrives with its bytes; the epic whose decisions were imported from other
# features' journals passes its check; and the one difference that is on purpose is the one the
# command names: a spec nobody ever worked on has not merged. Two specs of this repository are so.
# Without the refs or the released fr the scenario fails: it never passes by doing nothing.
# A run's ops gates are left out of the gate comparison (`_fr_branch_says.py`): the released fr
# derives them from `gate:devops` and the candidate from each op's phase (ops-pre, ops-post,
# spec 2026-12-09-gates-and-queue R29a), a rule change and not a conversion change; every other
# gate must still match, and the ops files themselves arrive byte for byte.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_fr_branch.sh"
scenario_require_fresh_repo
HOME="$FRB_TOP/home" && mkdir -p "$HOME" && export HOME
export FR_ISOLATION_TARGET=worktree

for ref in fr fr-config main; do
  git -C "$FRB_REPO" rev-parse -q --verify "refs/remotes/origin/$ref" >/dev/null \
    || fail "this checkout has no origin/$ref: git fetch origin $ref (the copy is made of it)"
done
# The newest commit whose features/ names an old-layout directory (a name with `__`) and no month
# directory, in a few git processes however long origin/fr has grown since (#2354).
found="$("$CANDIDATE" -P "$here/_fr_branch_says.py" newest-old "$FRB_REPO" refs/remotes/origin/fr)" \
  || fail "the search for the newest commit of origin/fr in the old layout"
[ -n "$found" ] || fail "origin/fr has no commit in the old layout (a shallow checkout? git fetch --unshallow)"
when="$(git -C "$FRB_REPO" show -s --format=%cI "$found")"
main="$(git -C "$FRB_REPO" rev-list -1 --first-parent --before="$when" refs/remotes/origin/main)"
[ -n "$main" ] || fail "origin/main has no commit as old as $when"

ORIGIN="$FRB_TOP/copy.git" WORK="$FRB_TOP/copy"
init_copy "$ORIGIN" || fail "the bare copy"
git -C "$ORIGIN" fetch -q --no-tags "$FRB_REPO" refs/remotes/origin/fr:refs/heads/all-of-fr \
  refs/remotes/origin/main:refs/heads/all-of-main refs/remotes/origin/fr-config:refs/heads/fr-config \
  || fail "copy the refs"
# The feature branches this checkout sees on its remote, as they are: whether a feature is still
# in flight is read from its branch on the remote (`fr.artifacts.inflight`), and without them
# `fr validate artifacts` takes a newer cursor of an open feature for one of a merged feature.
branches=()
while read -r ref; do
  case "${ref#refs/remotes/origin/}" in HEAD|fr|fr-config|main) continue ;; esac
  branches+=("$ref:refs/heads/${ref#refs/remotes/origin/}")
done < <(git -C "$FRB_REPO" for-each-ref --format='%(refname)' refs/remotes/origin/)
[ "${#branches[@]}" -eq 0 ] || git -C "$ORIGIN" fetch -q --no-tags "$FRB_REPO" "${branches[@]}" \
  || fail "copy the feature branches"
git -C "$ORIGIN" update-ref refs/heads/fr "$found"
git -C "$ORIGIN" update-ref refs/heads/main "$main"
git -C "$ORIGIN" update-ref -d refs/heads/all-of-fr
git -C "$ORIGIN" update-ref -d refs/heads/all-of-main
[ -z "$(git -C "$ORIGIN" remote)" ] || fail "the copy has a remote"
released_fr
# The released fr reads beside the conversion (#2354), from a bare origin of its own, copied
# before the conversion starts: the conversion pushes to $ORIGIN, and what the released fr
# says is of the branch as it was.
BEFORE_ORIGIN="$FRB_TOP/before.git"
git clone -q --mirror "$ORIGIN" "$BEFORE_ORIGIN" && git -C "$BEFORE_ORIGIN" config gc.auto 0 \
  && git -C "$BEFORE_ORIGIN" config maintenance.auto false || fail "the released fr's own origin"
git clone -q "$ORIGIN" "$WORK" && mkdir -p "$FRB_TOP/old" \
  && git clone -q "$BEFORE_ORIGIN" "$FRB_TOP/old/copy" || fail "clones of the copy"
only_ours "$WORK" "$FRB_TOP/old/copy"
says "$RELEASED" "$FRB_TOP/old/copy" "$FRB_TOP/before.json" &
before_read=$!
beside "$before_read"

cd "$WORK" || fail "cd $WORK"
run_fr out placement convert --yes
wait "$before_read" || fail "the released fr's read of the branch before the conversion"
alone
[ "$(git -C "$BEFORE_ORIGIN" rev-parse refs/heads/fr)" = "$found" ] \
  || fail "the released fr's origin moved while it read: its fr is not the old tip $found"
require_exit 0 "$out"
printf '%s\n' "$out"
expect_grep 'is converted' "$out" "the conversion says it is done"
new="$(tip)"
[ "$(git -C "$ORIGIN" rev-parse "$new^1")" = "$found" ] || fail "the old tip is not its first parent"
[ "$(git -C "$ORIGIN" rev-list --count --first-parent "$found..$new")" = 1 ] || fail "more than one commit"
stray="$(git -C "$ORIGIN" ls-tree --name-only fr | grep -vxE 'README\.md|features|epics|repo' || true)"
[ -z "$stray" ] || fail "the top level holds more than R1 names: $stray"
refuse_grep '__[^/]*/' "$(on_fr)" "a directory of the old layout is left"
git -C "$ORIGIN" ls-tree -r "$found" \
  | grep -vE '/(OWNER|BASE|HEADS|FORK|merged\.yaml|\.gitkeep)$|	(README\.md|ledger/.*)$' \
  | awk '{ print $3 }' | sort -u > "$FRB_TOP/old.txt"
git -C "$ORIGIN" ls-tree -r "$new" | awk '{ print $3 }' | sort -u > "$FRB_TOP/new.txt"
# A journal that went on after its merge is two files now, so its bytes are in no one file: then
# each of its lines is in some journal.
git -C "$ORIGIN" ls-tree -r "$new" | grep 'journal[^/]*\.md$' | awk '{ print $3 }' \
  | while read -r sha; do git -C "$ORIGIN" cat-file blob "$sha"; done | LC_ALL=C sort -u \
  > "$FRB_TOP/said.txt"
while read -r sha; do
  lost="$(git -C "$ORIGIN" cat-file blob "$sha" | LC_ALL=C sort -u | LC_ALL=C comm -23 - "$FRB_TOP/said.txt")"
  [ -z "$lost" ] || fail "a file did not arrive ($sha): $(head -c 400 <<< "$lost")"
done < <(comm -23 "$FRB_TOP/old.txt" "$FRB_TOP/new.txt")

# What is different on purpose: only a spec nobody worked on, and of those only these two. One
# of them that a branch took up before the conversion has an owner, and is not named.
shared="$HOME/.cache/fr/worktrees/copy/fr"
named="$(sed -n 's/.*nobody started it.*: //p' <<< "$out" | sort -u)"
extra="$(grep -vxE '2026-12-(gates-and-queue|quiet-cleanup-and-default)' <<< "$named" | grep . || true)"
[ -z "$extra" ] || fail "said to be started by nobody: $extra"
for spec in gates-and-queue quiet-cleanup-and-default; do
  if grep -qx "2026-12-$spec" <<< "$named"; then
    git show "origin/fr:features/2026-12/$spec/feature.yaml" | grep -q '^branch:' \
      && fail "$spec was started by nobody and has a branch"
  else
    grep -rq "spec: 2026-12-.*$spec" "$shared/features" || fail "what became of the spec $spec?"
  fi
done

says "$CANDIDATE" "$WORK" "$FRB_TOP/after.json"
same "$FRB_TOP/before.json" "$FRB_TOP/after.json" "the released fr before, the candidate after"
# This copy has only a local bare origin. Check the converted files, not a live index.
run_fr out epic check metadata-off-product-branch --offline
# This feature's spec names the epic's sub-feature S6, which the operator adds to the epic only
# after the merge and the conversion (decision d-epic-s6-after, op epic-s6). Until the epic has
# S6, that one dangling link is the check's only allowed problem; once it has S6, none is.
if git -C "$ORIGIN" show fr:epics/metadata-off-product-branch/epic.md | grep -q '^| S6 |'; then
  require_exit 0 "$out"
else
  require_exit 1 "$out"
  others="$(printf '%s\n' "$out" | grep -v \
    'spec-link-dangling: 2026-12-fr-branch-layout names metadata-off-product-branch#S6, which is no sub-feature of this epic' \
    | grep -c . || true)"
  [ "$others" -eq 0 ] || fail "the epic check found more than the S6 link op epic-s6 adds: $out"
  expect_grep 'metadata-off-product-branch#S6' "$out" "the S6 link the epic waits for"
fi
run_fr out spec show 2026-12-09-quiet-cutover
require_exit 0 "$out"
expect_grep 'features/2026-12/quiet-cutover/spec\.md' "$out" "a spec by its old id"
run_fr out validate artifacts --allow-migratable
require_exit 0 "$out"
echo "ok: fr-branch-convert-real-copy"
