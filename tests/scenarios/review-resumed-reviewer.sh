#!/usr/bin/env bash
# Row review-who-counts-before-dispatch (spec 2026-12-batch-review-convergence R11 to R13):
# each brief says who counts. A resumed first reviewer with a new answer checks a fix; one
# with an old answer, one that worked in between and one that answered about another commit do
# not; a whole review takes no resumed agent. The four refusals differ.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT
export HOME="$root/home" && mkdir -p "$HOME"
long_ago=2026-01-01T00:00:00.000Z

debug_review "$root"
expect_grep 'a whole review needs a fresh reviewer' "$out" 'the review brief says who counts'
expect_grep 'resumed after it opened' "$out" 'and who may check a fix'
session dispatch old-1 general-purpose --at "$long_ago"
session answer old-1 'An earlier review.' --at "$long_ago"
refused 'never dispatched that agent' 'an agent nobody dispatched' resolve_review nobody-1
refused 'gave no new answer since' 'an agent from before the review' resolve_review old-1
session resume old-1 'review this too'
session answer old-1 $'Reviewed.\n\n```review-findings\nnone\n```'
refused 'a whole review needs a fresh reviewer' 'a resumed agent as the reviewer' resolve_review old-1

reviewed reviewer-2 none
reviewed reviewer-1 "$FID | in | the retry is lost"
session resume reviewer-2 'fix it yourself'
session answer reviewer-2 $'Fixed it.\n\n```review-findings\nnone\n```'
fix one
fix_check "$FID"
require_exit 0 "$out"
expect_grep 'reviewer or earlier checker of this review resumed after it opened' "$out" 'the fix-check brief'
resolve() { resolve_review reviewer-1 "$FID:fixed"; }
good="$(check_return "$FROM" "$END" "$FID | fixed | src/fix.py")"

session resume reviewer-2 'now check it'
session answer reviewer-2 "$good"
refused 'did something between its last answer' 'the reviewer that wrote the fix' resolve
session resume old-1 'check the fix'
session answer old-1 "$good"
refused 'only a first reviewer or an earlier checker' 'an agent of another review' resolve
session resume reviewer-1 'check the fix'
session answer reviewer-1 "$(check_return "$FROM" "$FROM" "$FID | fixed | src/fix.py")"
refused 'answered, but about another commit' 'an answer about another commit' resolve
session resume reviewer-1 'the round is about the new commit'
session answer reviewer-1 "$good"
resolve
require_exit 0 "$out"
expect_grep 'fix_checks=1:reviewer-1:' "$(evidence)" 'the resumed reviewer checked'
echo 'ok: review-resumed-reviewer'
