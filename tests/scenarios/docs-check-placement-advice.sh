#!/usr/bin/env bash
# Row docs-check-placement-advice (spec 2026-12-docs-placement-accuracy R5, R8, R9). In a quiet
# repo whose `.fr/docs.yaml` is on fr-config, `fr docs check` fails a page that names a path
# below the artifact root in an unqualified paragraph: exit 1, naming the page and line, the
# path, the placement and both fixes, on the default branch (structure only) and on a feature
# branch (against a base). Qualifying the paragraph passes. The same page passes in a repo on
# the `repo` placement, where that layout is the truth. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME
plans="$ART/plans/x.yaml"

# page <line 8>: docs/a.md, whose eighth line is <line 8>.
page() {
  printf -- '---\ncovers:\n  - src/*.py\nreviewed: 2026-12-20 first\n---\n# A\n\n%s\n' "$1" \
    > docs/a.md
}

# fixture <dir>: a repo at <dir> (cd into it) on main with a bare origin, the unqualified page
# and the file it covers, pushed.
fixture() {
  mkdir -p "$1" && cd "$1" || fail "cd $1"
  [ -d .git ] || git init -q || fail "init $1"
  origin="$(mktemp -d)/origin.git"
  git init -q --bare -b main "$origin" || fail "bare origin"
  git symbolic-ref HEAD refs/heads/main || fail "branch main"
  git remote add origin "$origin"
  mkdir -p docs src
  page "Plans live in $plans."
  printf 'x = 1\n' > src/x.py
  git add -A && git commit -qm base || fail "base commit"
  git push -q -u origin main || fail "push main"
  git remote set-head origin main >/dev/null || fail "set-head"
}

# --- quiet: the page list on fr-config ----------------------------------------------------
fixture "$(pwd)"
run_fr out settings init --quiet
require_exit 0 "$out"
git fetch -q origin fr-config || fail "fetch fr-config"
blob="$(printf 'pages:\n  - docs/*.md\n' | git hash-object -w --stdin)" || fail "the docs.yaml blob"
dot="$( { git ls-tree origin/fr-config:.fr; printf '100644 blob %s\tdocs.yaml\n' "$blob"; } \
  | git mktree)" || fail "the .fr tree"
root="$( { git ls-tree origin/fr-config | grep -v $'\t.fr$'; printf '040000 tree %s\t.fr\n' "$dot"; } \
  | git mktree)" || fail "the root tree"
commit="$(git commit-tree "$root" -p origin/fr-config -m "docs config")" || fail "commit"
git push -q origin "$commit:refs/heads/fr-config" && git fetch -q origin fr-config \
  || fail "push the docs config to fr-config"
[ ! -e .fr/docs.yaml ] || fail "the product holds the docs config"

# on the default branch: structure only
run_fr out docs check
require_exit 1 "$out"
expect_grep "^placement: docs/a\.md:8: names $plans, which exists only under the repo placement" \
  "$out" "the finding names the page, the line and the path"
expect_grep 'this repo is quiet' "$out" "the finding names the placement"
expect_grep 'say which placement it belongs to in this paragraph or a heading above it' \
  "$out" "the first fix is printed"
expect_grep 'name where it lives under quiet \(`fr settings paths` prints it\)' \
  "$out" "the second fix is printed"

# on a feature branch: against the base
git checkout -q -b feature || fail "feature branch"
printf 'x = 2\n' > src/x.py
page "Plans live in $plans, and more."
git add -A && git commit -qm "change" || fail "commit"
run_fr out docs check
require_exit 1 "$out"
expect_grep "^placement: docs/a\.md:8: names $plans" "$out" "the finding holds against a base"
refuse_grep '^stale' "$out" "the changed page is not stale"

# qualified: the paragraph says which placement the path belongs to
page "Under the repo placement, plans live in $plans."
git add -A && git commit -qm "qualify" || fail "commit"
run_fr out docs check
require_exit 0 "$out"
expect_grep 'page\(s\) current' "$out" "a qualified page passes"

# --- repo: the same unqualified page is the truth there -----------------------------------
fixture "$(mktemp -d)/repo"
mkdir -p .fr && printf 'pages:\n  - docs/*.md\n' > .fr/docs.yaml
git add -A && git commit -qm "docs config" && git push -q origin main || fail "config on main"
run_fr out docs check
require_exit 0 "$out"
refuse_grep 'placement' "$out" "no placement finding under repo"
echo "ok: docs-check-placement-advice"
