#!/usr/bin/env bash
# Row review-upgrade-keeps-runs (spec 2026-12-batch-review-convergence R18): a review held by
# an fr that wrote run version 14 and journal version 6, whose journal its ticket pins, is
# migrated by the stamps alone, and then resolves as before, or over a checked fix. A review dispatched before tickets existed is told there is nothing to
# check.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT

# What the older fr had on disk for this very review: a journal at 6, its bytes pinned by the
# ticket, and a cursor at 14 whose ticket does not say how far the journal went.
upgraded() {
  local cursor="$ART/runs/$RUN.yaml" was
  sed -i.bak '1s/journal-schema=8/journal-schema=6/' "$JOURNAL" && rm -f "$JOURNAL.bak"
  "$(candidate_python)" - "$RUN" "$KEY" "$JOURNAL" <<'PY' || fail 'the older cursor'
import hashlib
import sys
from pathlib import Path

from fr.run import units
from fr.run.model import load_run_state, run_path, save_run_state
from fr.run.tickets import sealed

run, key, journal = sys.argv[1:]
state = load_run_state(Path("."), run)
attempt = units.last_attempt(state, key)
assert hashlib.sha256(Path(journal).read_bytes()).hexdigest() in attempt.ticket.inputs.values()
older = attempt.ticket.model_copy(update={"journaled": None})
save_run_state(Path("."), sealed(state, key, attempt, older))
cursor = run_path(Path("."), run)
text = cursor.read_text()
assert "schema_version: 15\n" in text and "journaled" not in text
cursor.write_text(text.replace("schema_version: 15\n", "schema_version: 14\n", 1))
PY
  was="$(cat "$cursor" "$JOURNAL")"
  git_ci commit -qam 'test(run): held by the older fr' || fail 'commit the older files'
  out="$(env -u FR_SKIP_MIGRATION fr migrate artifacts --yes 2>&1)"; RC=$?
  require_exit 0 "$out"
  grep -q '^schema_version: 15$' "$cursor" || fail 'the cursor was not migrated'
  head -1 "$JOURNAL" | grep -q 'journal-schema=8' || fail 'the journal was not migrated'
  [ "$(cat "$cursor" "$JOURNAL" | sed 's/^schema_version: 15$/schema_version: 14/; s/journal-schema=8/journal-schema=6/')" = "$was" ] \
    || fail "the hops changed more than the stamps: $(git diff)"
  git diff --quiet || git_ci commit -qam 'test(run): migrated' || fail 'commit the migration'
}

for kind in phase_review debug_review; do
  export HOME="$root/$kind/home" && mkdir -p "$HOME"
  fresh_world "$root/$kind"
  "$kind" "$root/$kind"
  upgraded
  if [ "$kind" = phase_review ]; then  # a run that never opens a fix check, as before
    reviewed reviewer-1 none
    resolve_review reviewer-1
    require_exit 0 "$out"
    refuse_grep 'fix_checks' "$(evidence)" 'no round, no witness'
    continue
  fi
  reviewed reviewer-1 "$FID | in | the retry is lost"
  fix one
  fix_check "$FID"
  require_exit 0 "$out"
  obeyed checker-1 fixed
  resolve_review reviewer-1 "$FID:fixed"
  require_exit 0 "$out"
done

export HOME="$root/bare/home" && mkdir -p "$HOME"
fresh_world "$root/bare"
phase_review "$root/bare"
ticket="$(held ticket)" revision="$(held revision)"
"$(candidate_python)" - <<'PY' || fail 'a review without a ticket'
from pathlib import Path

from fr.run import units
from fr.run.model import load_run_state, save_run_state
from fr.run.tickets import replace

state = load_run_state(Path("."), "r1")
attempt = units.last_attempt(state, "phase/1/review-phase")
save_run_state(Path("."), replace(state, "phase/1/review-phase", attempt.model_copy(update={"ticket": None})))
PY
fix one
bare() { run_fr out run fix-check r1 --step review-phase --item phase/1 --ticket "$ticket" --revision "$revision" --fixes p1-r1; }
refused 'dispatched before tickets existed.*nothing to check' 'an older dispatch' bare
echo 'ok: review-upgrade-in-flight'
