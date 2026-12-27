#!/usr/bin/env bash
# Row review-unrelated-change-voids (spec 2026-12-batch-review-convergence R3, R4, R10): a
# change that belongs to no finding, a check of another commit, a journal claim with no
# checker's return and a checker that wrote the fix never let a review resolve, and no refusal
# moves the cursor.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT
export HOME="$root/home" && mkdir -p "$HOME"
debug_review "$root"
reviewed reviewer-1 "$FID | in | the retry is lost"
refused 'no code changed' 'nothing to check' fix_check "$FID"
fix one
printf 'dirty\n' > src/fix.py
refused 'uncommitted code' 'an uncommitted fix' fix_check "$FID"
git checkout -q -- src/fix.py
refused 'returned by no reviewer or checker' 'an id nobody returned' fix_check "$NEXT"
fix_check "$FID"
require_exit 0 "$out"

resolve() { resolve_review reviewer-1 "$FID:fixed"; }
refused 'has no answer yet' 'the record alone says it is fixed' resolve
session dispatch checker-1 general-purpose
answer() { session answer checker-1 "$(check_return "$@")"; }
answer "$FROM" "$FROM" "$FID | fixed | src/fix.py"
refused 'about another commit' 'a check of another commit' resolve
answer "$FROM" "$END" "$FID | open | src/fix.py"
refused 'last answer says open' 'the checker left it open' resolve

session dispatch executor-1 super-fr:fr-phase-executor
session answer executor-1 "$(check_return "$FROM" "$END" "$FID | fixed | src/fix.py")"
answer "$FROM" "$FROM" "$FID | fixed | src/fix.py"
refused 'never checks it' 'a phase executor is no checker' resolve

fix stray src/other.py
fix_check "$FID"
require_exit 0 "$out"
session dispatch checker-2 general-purpose
answer() { session answer checker-2 "$(check_return "$@")"; }
answer "$FROM" "$END" "$FID | fixed | src/fix.py"
refused 'abandon and reissue.*given to no finding: src/other.py' 'a file no finding names' resolve
answer "$FROM" "$END" "$FID | fixed | src/fix.py" src/other.py
refused 'calls changes unrelated: src/other.py' 'a change the checker calls unrelated' resolve
fix two
refused 'voids the review' 'a voided round is not replaced by the next' fix_check "$FID"
echo 'ok: review-fix-check-refused'
