#!/usr/bin/env bash
# Row docs-accuracy-lens-shipped (spec 2026-12-docs-placement-accuracy R10, R11): the installed
# fr lists the shipped docs-accuracy lens. In a repo on the `repo` placement whose
# `.fr/lenses.yaml` replaces docs-accuracy and requires it by a path rule, `fr lenses reset
# docs-accuracy` previews (saying comments are not kept) and writes nothing; with `--yes` it
# drops the definition and keeps the rule, and the shipped text applies again. Refusals: an id
# fr does not ship, and a shipped id the repo does not define. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

git_ci() { git -c user.name=scenario -c user.email=scenario@example.org "$@"; }
git symbolic-ref HEAD refs/heads/main || fail "HEAD to main"
printf 'x\n' > README.md
git add -A && git_ci commit -qm base || fail "base commit"

run_fr out lenses list
require_exit 0 "$out"
expect_grep '^docs-accuracy .*Docs accuracy .*\[shipped\]' "$out" "docs-accuracy is a shipped lens"
run_fr out lenses show docs-accuracy
require_exit 0 "$out"
expect_grep 'in full' "$out" "the shipped brief asks for every touched page read in full"

mkdir -p .fr
cat > .fr/lenses.yaml <<'Y'
# the house text, from before fr shipped it
lenses:
  docs-accuracy:
    title: Docs accuracy (house)
    brief: |
      House docs text.
require:
  - paths: ["docs/*.md"]
    lenses: [docs-accuracy]
Y
git add -A && git_ci commit -qm cfg || fail "config commit"
before="$(cat .fr/lenses.yaml)"

run_fr out lenses list
require_exit 0 "$out"
expect_grep '^docs-accuracy .*\[repo \(replaces shipped\)\]' "$out" "the repo replaces the shipped lens"

run_fr out lenses reset docs-accuracy
require_exit 0 "$out"
expect_grep 'would write \.fr/lenses\.yaml' "$out" "the preview names the file"
expect_grep 'comments in it are not kept' "$out" "the preview says comments go"
expect_grep 'docs/\*\.md' "$out" "the preview keeps the rule"
refuse_grep 'House docs text' "$out" "the preview drops the definition"
[ "$(cat .fr/lenses.yaml)" = "$before" ] || fail "the preview wrote the file"
[ -z "$(git status --porcelain)" ] || fail "the preview changed the tree: $(git status --porcelain)"

run_fr out lenses reset nope --yes
require_exit 2 "$out"
expect_grep 'does not ship' "$out" "an id fr does not ship is refused"
run_fr out lenses reset security --yes
require_exit 2 "$out"
expect_grep 'does not define' "$out" "a shipped id the repo does not define is refused"
[ "$(cat .fr/lenses.yaml)" = "$before" ] || fail "a refusal wrote the file"

run_fr out lenses reset docs-accuracy --yes
require_exit 0 "$out"
expect_grep 'wrote \.fr/lenses\.yaml' "$out" "the file is rewritten in the checkout"
refuse_grep 'House docs text' "$(cat .fr/lenses.yaml)" "the definition is gone"
expect_grep 'docs-accuracy' "$(cat .fr/lenses.yaml)" "the rule still requires the lens"
expect_grep 'docs/\*\.md' "$(cat .fr/lenses.yaml)" "the rule's paths stay"

run_fr out lenses list
require_exit 0 "$out"
expect_grep '^docs-accuracy .*Docs accuracy .*\[shipped\]' "$out" "the shipped lens applies again"
run_fr out lenses show docs-accuracy
require_exit 0 "$out"
expect_grep 'in full' "$out" "show prints the shipped text"
run_fr out lenses check
require_exit 0 "$out"
echo "ok: lenses-reset-shipped"
