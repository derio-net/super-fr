#!/usr/bin/env bash
# Row review-fix-check-resolves (spec 2026-12-batch-review-convergence R1, R2, R5, R9): a
# review whose finding was fixed resolves after an independent check of that fix alone, in the
# phase review, the lens review and the debugging review, with its first reviewer kept. In the
# debugging review the checker raises a finding of its own, which takes a second round. Each
# checker answers as the brief tells it to, from the brief's own text, under the `repo` and the
# quiet placement.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT

walk() {
  local kind="$1" first
  export HOME="$root/$kind/home" && mkdir -p "$HOME"
  fresh_world "$root/$kind"
  "$kind" "$root/$kind"
  first="$(held ticket)"
  reviewed reviewer-1 "$FID | in | the retry is lost"
  fix one
  refused 'fr run fix-check' "$kind: changed code names the fix check" resolve_review reviewer-1 "$FID:fixed"
  fix_check "$FID"
  require_exit 0 "$out"
  expect_grep 'fix check round 1 of 3' "$out" "$kind: the round"
  expect_grep 'A fix check counts a fresh agent' "$out" "$kind: who counts, before the dispatch"
  expect_grep '^  ```fix-check' "$out" "$kind: the checker's block"
  [ "$kind" = lens_review ] && expect_grep 'Lens tests:' "$out" 'the text of the lens'
  [ "$(held ticket)" = "$first" ] || fail "$kind: the fix check issued another ticket"
}

for kind in phase_review lens_review; do
  walk "$kind"
  obeyed checker-1 fixed
  resolve_review reviewer-1 "$FID:fixed"
  require_exit 0 "$out"
  expect_grep 'reviewer=.*reviewer-1' "$(evidence)" "$kind: the first reviewer is kept"
  expect_grep "fix_checks=1:checker-1:${FROM:0:12}\.\.${END:0:12}" "$(evidence)" "$kind: the witness"
done

for kind in quiet_debug_review debug_review; do
  walk "$kind"
  obeyed checker-1 fixed "$NEXT | in | and the timeout is wrong"
  refused "$NEXT" "$kind: a new finding left open" resolve_review reviewer-1 "$FID:fixed" "$NEXT:open"
  refused "$NEXT recorded fixed, but no fix check" "$kind: a new finding is fixed by no record" \
    resolve_review reviewer-1 "$FID:fixed" "$NEXT:fixed"
  fix two
  fix_check "$NEXT"
  require_exit 0 "$out"
  expect_grep 'round 2 of 3' "$out" "$kind: the second round"
  obeyed checker-2 fixed
  resolve_review reviewer-1 "$FID:fixed" "$NEXT:fixed"
  require_exit 0 "$out"
  expect_grep 'fix_checks=1:checker-1:.*;2:checker-2:' "$(evidence)" "$kind: both rounds"
done
run_fr out run advance fix
require_exit 0 "$out"
expect_grep '"step": "deliver"' "$out" 'deliver follows, over the checked commit'
echo 'ok: review-fix-check'
