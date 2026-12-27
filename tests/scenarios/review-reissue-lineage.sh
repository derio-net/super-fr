#!/usr/bin/env bash
# Row review-reissue-keeps-findings (spec 2026-12-batch-review-convergence R14 to R16): a phase
# review with one open finding and one a fix check found fixed is abandoned and issued again.
# Both findings are kept, in the commit that moves the cursor; the new brief lists them and
# numbers after them; a reviewer that returns an earlier id, or leaves an earlier open finding
# unanswered, is refused; the finding that comes back under a new id that names the old one is
# fixed, checked, and counted once, linked.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT

export HOME="$root/home" && mkdir -p "$HOME"
fresh_world "$root/world"
phase_review "$root/world"
THIRD=p1-r3

# findings <python expression over `states`, `gone` and `ids`>: the review journal says so.
findings() {
  "$(candidate_python)" - "$JOURNAL" "$1" <<'PY' || fail "the journal: $1"
import sys
from pathlib import Path

from fr.journal.model import effective_finding_states, parse_journal, superseded

entries = parse_journal(Path(sys.argv[1]).read_text())
ids = [e.id for e in entries if e.kind == "finding" and e.resolves is None]
states, gone = effective_finding_states(entries), superseded(entries)
assert eval(sys.argv[2]), (ids, states, gone)
PY
}

# --- the review finds two, one is fixed and checked, and it is abandoned ----------------------
reviewed reviewer-1 "$FID | in | the token is logged" "$NEXT | in | the retry is lost"
fix 'the retry'
fix_check "$NEXT"
require_exit 0 "$out"
obeyed checker-1 fixed
sleep 1 # fr stamps an issue to the second
run_fr out run claim "$RUN" $(at_review) --ticket "$(held ticket)" --revision "$(held revision)" --abandoned
require_exit 0 "$out"
findings "states == {'$FID': 'open', '$NEXT': 'fixed'} and ids == ['$FID', '$NEXT']"
changed="$(git show --name-only --format= HEAD)"
expect_grep "$(basename "$JOURNAL")" "$changed" 'the findings are kept in the commit'
expect_grep "runs/$RUN.yaml" "$changed" '... that moves the cursor'

# --- issued again: the brief lists both and numbers after them ---------------------------------
run_fr out run advance "$RUN"
require_exit 0 "$out"
brief="$(printf '%s' "$out" | tr -s ' \n' '  ')"
expect_grep "- $FID \[open\] the token is logged" "$brief" 'the brief lists the open finding'
expect_grep "- $NEXT \[fixed\] the retry is lost" "$brief" 'and the fixed one'
expect_grep "from $THIRD" "$brief" 'the next free id'

# --- a reviewer that uses an earlier id, and answers nothing, is refused -----------------------
reviewed reviewer-2 "$FID | in | the token is logged"
refused 'never used twice' 'an id used twice' resolve_review reviewer-2
expect_grep "no reviewer answered it" "$out" 'an earlier open finding unanswered'
sleep 1
run_fr out run advance "$RUN" --redispatch
require_exit 0 "$out"
findings "ids == ['$FID', '$NEXT']" # holding twice adds nothing twice

# --- the finding comes back under a new id that names it ----------------------------------------
reviewed reviewer-3 "$THIRD | in | the token is still logged (same as $FID)"
fix 'the token'
fix_check "$THIRD"
require_exit 0 "$out"
obeyed checker-2 fixed
record="$(record_file "$STEP" "$ITEM")" || exit 1
cat > "$record" <<YAML
schema_version: $RECORD_VERSION
run: $RUN
step: $STEP
item: $ITEM
ticket: $(held ticket)
outcome: done
evidence: {review: the-review, reviewer: reviewer-3}
journal:
  - {kind: review, id: the-review, title: review, body: done, phase: 1}
  - {kind: finding, id: $THIRD, title: the token is still logged, review_scope: in, phase: 1, same_as: $FID}
resolves:
  - {id: $THIRD, state: fixed, body: as checked}
YAML
run_fr out run resolve "$RUN" $(at_review) --record "$record" --no-advance
require_exit 0 "$out"
findings "gone == {'$FID': '$THIRD'} and states['$FID'] == states['$THIRD'] == 'fixed' and len(ids) == len(set(ids))"
run_fr out journal check --scope plan --slug "$LENS_PLAN"
require_exit 0 "$out"
echo 'ok: review-reissue-lineage'
