#!/usr/bin/env bash
# Rows docs-stamps-merge-clean and docs-stamp-must-be-new (spec
# 2026-12-batch-reviewed-note-conflicts R2, R4, R5, R7): a page with no `reviewed:` line;
# two branches that each change a covered file and add a stamp file of their own pass,
# merge without a conflict in either order, and the merged tree passes. A branch with no
# stamp fails; one that only renames or copies an old stamp fails; one that deletes an old
# stamp and adds a new one fails with `mixed-stamps` when it is judged alone (`--base`);
# one that only deletes an old stamp passes. One that edits the page passes, and one with a
# malformed stamp file fails, naming the file. Fresh `git init` fixture, bare local origin.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_docs_fixture.sh"

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
DOCS_PAGE="$(printf '%s' "$PAGE_BODY" | grep -v '^reviewed:')
"
docs_world "$world"

run_fr out docs check
require_exit 0 "$out"

# stamp <name> <note>: write .docs-reviews/<name>.yaml saying docs/a.md is still true.
stamp() {
  mkdir -p .docs-reviews
  printf 'reviewed: 2026-12-24\npages:\n  docs/a.md: %s\n' "$2" > ".docs-reviews/$1.yaml"
}

# branch <name>: a branch from origin/main.
branch() { git checkout -q -B "$1" origin/main || fail "branch $1"; }

branch one
printf 'x = 2\n' > src/x.py
stamp one "still true after x became 2"
git add -A && git_ci commit -qm one || fail "commit one"
run_fr out docs check --base origin/main
require_exit 0 "$out"

branch two
printf 'y = 1\n' > src/y.py
stamp two "still true after y was added"
git add -A && git_ci commit -qm two || fail "commit two"
run_fr out docs check --base origin/main
require_exit 0 "$out"

for order in "one two" "two one"; do
  set -- $order
  git checkout -q -B "merged-$1" "$1" || fail "branch merged-$1"
  git_ci merge -q --no-edit "$2" || fail "$2 into $1 conflicts"
  run_fr out docs check
  require_exit 0 "$out"
  run_fr out docs check --base origin/main
  require_exit 0 "$out"
done

branch nostamp
printf 'x = 3\n' > src/x.py
git add -A && git_ci commit -qm nostamp || fail "commit nostamp"
run_fr out docs check --base origin/main
require_exit 1 "$out"
expect_grep 'stale: docs/a\.md' "$out" "a covered change with no stamp is stale"
expect_grep '\.docs-reviews/<branch-slug>\.yaml' "$out" "the stamp fix names the file"

branch edited
printf 'x = 3\n' > src/x.py
printf '\nMore.\n' >> docs/a.md
git add -A && git_ci commit -qm edited || fail "commit edited"
run_fr out docs check --base origin/main
require_exit 0 "$out"

branch malformed
printf 'x = 3\n' > src/x.py
stamp malformed "still true after #12 changed x"
git add -A && git_ci commit -qm malformed || fail "commit malformed"
run_fr out docs check --base origin/main
require_exit 1 "$out"
expect_grep 'bad-stamp: \.docs-reviews/malformed\.yaml' "$out" "the malformed file is named"
expect_grep 'double quotes' "$out" "the fix for a cut note is named"

# An old stamp on main, merged by an earlier pull request.
git checkout -q main || fail "main"
stamp old "an earlier note"
git add -A && git_ci commit -qm "old stamp" || fail "commit old"
git push -q origin main || fail "push"
git fetch -q origin

branch renamed
printf 'x = 4\n' > src/x.py
git mv .docs-reviews/old.yaml .docs-reviews/renamed.yaml || fail "git mv"
git add -A && git_ci commit -qm renamed || fail "commit renamed"
run_fr out docs check --base origin/main
require_exit 1 "$out"
expect_grep 'stale: docs/a\.md' "$out" "a renamed old stamp does not count"
expect_grep 'mixed-stamps' "$out" "a rename deletes one stamp file and adds another"

branch copied
printf 'x = 4\n' > src/x.py
cp .docs-reviews/old.yaml .docs-reviews/copied.yaml
git add -A && git_ci commit -qm copied || fail "commit copied"
run_fr out docs check --base origin/main
require_exit 1 "$out"
expect_grep 'stale: docs/a\.md' "$out" "a copied old stamp does not count"
expect_grep '\.docs-reviews/old\.yaml' "$out" "the file that already holds the stamp is named"

branch mixed
printf 'x = 4\n' > src/x.py
git rm -q .docs-reviews/old.yaml
stamp mixed "still true after x became 4"
git add -A && git_ci commit -qm mixed || fail "commit mixed"
run_fr out docs check --base origin/main
require_exit 1 "$out"
expect_grep 'mixed-stamps' "$out" "deleting an old stamp and adding one is refused"
expect_grep 'pull request of their own' "$out" "the fix is named"
run_fr out docs check
require_exit 0 "$out"

branch cleanup
git rm -q .docs-reviews/old.yaml
git_ci commit -qm cleanup || fail "commit cleanup"
run_fr out docs check --base origin/main
require_exit 0 "$out"
echo "ok: docs-review-stamps"
