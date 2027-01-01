#!/usr/bin/env bash
# Row board-agrees-with-the-driver (spec 2026-12-batch-triage-board-fixes R1-R5). The Batches
# page, Overview and `fr triage queue list` of the installed fr, over collected facts
# (fixtures/triage-board-truth: batch x's PR #20 labelled approved-fr, batch y's PR #21 red),
# with the live answers read from a fake REST forge (fixtures/triage-board-truth/bin/gh, its
# world in $FAKE_FORGE) and this clone's settings. Two reads:
#   1. the label's adder holds `triage`, #21 failed only on a cancelled job, and the clone says
#      `git.push: ask`: the label is not counted (and asked for), #21 is no Failing CI row,
#      the queue is held with the driver's reason and lists no `ready` entry;
#   2. the adder may write and the settings are `auto`: the same PR is approved.
# The forge is never written (the fake refuses any write).
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
export FR_FORGE_API=rest
export PATH="$here/fixtures/triage-board-truth/bin:$PATH"
repo=example-org/widgets

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export FAKE_GH_LOG="$world/gh.log" FAKE_FORGE="$world/forge.json"
: > "$FAKE_GH_LOG"

# This clone is the repo's (its origin names it), so the board reads its settings here, as
# the driver does: from the remote's default branch, as last fetched.
bare="$world/github/$repo.git"
mkdir -p "$(dirname "$bare")" && git init -q --bare -b main "$bare" || fail "the bare remote"
git remote add origin "file://localhost$bare" || fail "the origin"
settings() {  # settings <push mode>: landed on the remote's main and fetched
  # a CI workflow, so the repo is not `ci none` and #21's red checks count
  mkdir -p .github/workflows && printf 'on: push\njobs: {}\n' > .github/workflows/ci.yml
  git add .github
  mkdir -p .fr && printf 'git:\n  push: %s\n' "$1" > .fr/settings.yaml
  git add -A .fr && git commit -qm "settings: $1" && git push -q origin HEAD:main \
    && git fetch -q origin && git remote set-head origin main >/dev/null || fail "settings $1"
}
state="$world/state"
mkdir -p "$state"
cp "$here/fixtures/triage-board-truth/facts.json" "$here/fixtures/triage-board-truth/judgements.yaml" \
  "$state/" || fail "the state"
forge() { printf '{"adder": "carol", "permission": "%s"}\n' "$1" > "$FAKE_FORGE"; }
pages() {
  run_fr out triage operations --repo "$repo" --dir "$state"; require_exit 0 "$out"
  run_fr out triage overview --repo "$repo" --dir "$state"; require_exit 0 "$out"
  batches="$(tr '\n' ' ' < "$state/operations.html")"
  overview="$(tr '\n' ' ' < "$state/overview.html")"
}

# 1. A label from an account that may not approve, a cancelled-only red PR, settings on ask.
forge triage
settings ask
pages
expect_grep "label not counted" "$batches" "the card does not count the label"
expect_grep 'data-need="approve-pr" data-ref="x"' "$overview" "Needs you now asks for the label"
expect_grep "label does not count" "$overview" "the ask says why the label does not count"
refuse_grep 'data-need="failing-ci"' "$overview" "a cancelled-only red PR is no Failing CI row"
expect_grep "re-run CI" "$batches" "its card says CI is to be re-run"
expect_grep "held \(git.push: ask" "$batches" "the queue line says why it is held"
expect_grep "git.push: ask" "$batches" "with the driver's reason"
run_fr list triage queue list --repo "$repo" --dir "$state"
require_exit 0 "$list"
refuse_grep "^  [^ ]+  ready" "$list" "the queue list lists no ready entry"
expect_grep "git.push: ask" "$list" "the queue list says why"
refuse_grep "^-X|-f |-F " "$(cat "$FAKE_GH_LOG")" "the forge is never written"

# 2. An adder who may write, settings on auto: the same PR is approved.
forge write
settings auto
pages
refuse_grep "label not counted" "$batches" "a label from a writer counts"
refuse_grep 'data-need="approve-pr" data-ref="x"' "$overview" "an approved PR is not asked for"
refuse_grep "held \(git" "$batches" "auto settings hold nothing"
expect_grep "<dt>Approval</dt><dd>recorded" "$batches" "the card reads the approval as recorded"
echo "ok: triage-board-truth"
