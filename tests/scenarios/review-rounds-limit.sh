#!/usr/bin/env bash
# Row review-rounds-end-with-the-operator (spec 2026-12-batch-review-convergence R6 to R8):
# after three rounds fr asks the operator once. `Mark follow-ups` resolves the review with the
# finding recorded as his decision and shown in the PR body; `One more round` allows exactly
# one, by a whole new review here, and what is open after it is marked without a second
# question. Abandoning the review does not pass the limit; an answer to another request, and a
# session fr cannot read, mark nothing.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT

three_rounds() {
  local n
  export HOME="$root/$1/home" && mkdir -p "$HOME"
  fresh_world "$root/$1"
  debug_review "$root/$1"
  reviewed reviewer-1 "$FID | in | the retry is lost"
  for n in 1 2 3; do
    fix "$n"
    fix_check "$FID"
    require_exit 0 "$out"
    expect_grep "round $n of 3" "$out" "round $n"
    obeyed "checker-$n" open
  done
}
still_open() { resolve_review "${REVIEWER:-reviewer-1}" "${ROW:-$FID:open}"; }
advance() { run_fr out run advance "$RUN" "$@"; }
known_defect() {
  "$(candidate_python)" - "$JOURNAL" "$RUN" "${1:-$FID}" <<'PY' || fail 'the marked finding'
import sys
from pathlib import Path

from fr.journal.model import known_open_defects, parse_journal
from fr.record.pr_body import render_pr_body, unaccounted
from fr.run.model import load_run_state

journal, run, fid = sys.argv[1:]
assert known_open_defects(parse_journal(Path(journal).read_text())) == [fid]
state = load_run_state(Path("."), run)
assert not [x for x in unaccounted(Path("."), state, None) if x.kind == "finding"]
body = render_pr_body(Path("."), state)
assert f"`{fid}`" in body.split("## Known open defects")[1].split("## Findings")[0], body
PY
}

# --- the operator marks ------------------------------------------------------------
three_rounds mark
refused "took its 3 rounds.*$FID" 'the question at the resolve' still_open
rid="$(request_id)"
[ -n "$rid" ] || fail "no request id: $out"
expect_grep "^  Mark follow-ups $rid\$" "$out" 'the first option'
expect_grep "^  One more round $rid\$" "$out" 'the second option'
refused 'request review-rounds' 'nobody answered yet' still_open
session operator 'Request review-rounds-other: what now?' 'Mark follow-ups review-rounds-other'
refused 'request review-rounds' 'another request was answered' still_open
session operator "Request $rid: what now?" "Mark follow-ups $rid"
(
  unset CLAUDECODE CLAUDE_CODE_SESSION_ID
  export FR_HARNESS=hermes
  still_open
  [ "$RC" -eq 2 ] || fail "a session fr cannot read marked a finding: $out"
) || exit 1
still_open
require_exit 0 "$out"
expect_grep "^## .*$rid|$rid" "$(cat "$JOURNAL")" 'the decision is in the review journal'
known_defect
run_fr out journal check --scope debug --slug fix
require_exit 0 "$out"

# --- one more round, by a whole new review --------------------------------------------
three_rounds more
fix 4
refused "took its 3 rounds.*$FID" 'a fourth fix check' fix_check "$FID"
rid="$(request_id)"
refused "request $rid" 'a new review over changed code' advance --redispatch
run_fr out run claim "$RUN" --step "$STEP" --ticket "$(held ticket)" --revision "$(held revision)" --abandoned
require_exit 0 "$out"
refused "request $rid" 'abandoning does not pass the limit' advance
session operator "Request $rid: what now?" "One more round $rid"
advance
require_exit 0 "$out"
[ "$(held rounds)" = 4 ] || fail "the extra round is counted: $(held rounds)"
advance --redispatch
require_exit 0 "$out"
[ "$(held rounds)" = 4 ] || fail 'a reviewer lost over unchanged code costs a round'
REVIEWER=reviewer-2
# An id is never used twice (R14): the finding comes back under the next one, linked.
reviewed "$REVIEWER" "$NEXT | in | the retry is still lost (same as $FID)"
ROW="$NEXT:open:$FID"
fix 5
refused 'one more round the operator allowed is used' 'exactly one' fix_check "$NEXT"
git_ci revert --no-edit HEAD >/dev/null || fail 'undo the fifth'
still_open
require_exit 0 "$out"
known_defect "$NEXT"
echo 'ok: review-rounds-limit'
