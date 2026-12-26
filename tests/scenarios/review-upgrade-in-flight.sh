#!/usr/bin/env bash
# Row review-upgrade-keeps-runs (spec 2026-12-batch-review-convergence R18): a review held by
# an fr that wrote run version 14 is migrated by its stamp alone, and then resolves as before,
# or over a checked fix. A review dispatched before tickets existed is told there is nothing to
# check.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT

# Version 15 only added what a review without a fix check does not hold, so the cursor the
# older fr wrote for this very review differs in the stamp alone.
upgraded() {
  local cursor="$ART/runs/$RUN.yaml" now
  now="$(cat "$cursor")"
  sed -i.bak 's/^schema_version: 15$/schema_version: 14/' "$cursor" && rm -f "$cursor.bak"
  grep -q '^schema_version: 14$' "$cursor" || fail 'the older cursor'
  git_ci commit -qam 'test(run): held by the older fr' || fail 'commit the older cursor'
  out="$(env -u FR_SKIP_MIGRATION fr migrate artifacts --yes 2>&1)"; RC=$?
  require_exit 0 "$out"
  [ "$(cat "$cursor")" = "$now" ] || fail "the hop changed more than the stamp: $(git diff)"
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
  checked checker-1 "$FID | fixed | src/fix.py"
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
