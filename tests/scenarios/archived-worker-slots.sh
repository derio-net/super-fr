#!/usr/bin/env bash
# An archived close-out is final and holds no worker slot (super-fr#2383; candidate scenario):
# the INSTALLED `fr triage batch drive`, `fr triage drive status`, `fr triage operations` and
# `fr triage overview` against the fake REST forge of merge-train-label-gate, a stub hc
# (tests/scenarios/fixtures/herdr-core.py) and an old `herdr` runner whose every read fails, in
# scratch directories, with the world of tests/scenarios/fixtures/archived-worker-slots.py:
# two archived batches with repeated archive records and a closed, unmerged collected close-out,
# whose archive is on the placement branch, beside a working hc session. It walks:
#   1. a pass, a second one and a driver started again: no `adopt`, no new event, and no
#      `herdr` in the warnings, the counts or drive-limits.json; the new batch starts in the
#      slot the archived batches held, at a worker limit their old count filled; and a batch
#      whose close-out of that closed pull request is not yet archived is adopted once when its
#      archive is found, and stays owed while there is none;
#   2. the same counts in the pass line, `drive status`, Batches and Overview, where the
#      archived batches' unread runner is one line of information and no warning;
#   3. a session in flight on `herdr` that cannot be read keeps its slot and is a warning that
#      names it; the archived batches still give none.
# It never reads the operator's scope, hc core, herdr or Herdr window: HOME, the state
# directory, the FR_* caches and every stub live under one scratch directory, first on PATH.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_visible_forge.sh"
scenario_require_fresh_repo

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home" XDG_CONFIG_HOME="$world/home/.config"
export FR_HERDR_CACHE_DIR="$world/cache" FR_TRIAGE_LOCK_DIR="$world/cache/locks"
export HC_TERMINAL_ID=t1 HC_STUB_STATE="$world/hc.json" HC_STUB_LOG="$world/calls"
unset HERDR_ENV HERDR_SOCKET_PATH
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/herdr-core.py"
export SCENARIO_WORLD="$here/fixtures/archived-worker-slots.py"
mkdir -p "$HOME" "$world/bin"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$world/bin/hc"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" app "$@"\n' > "$world/bin/herdr-app"
# the old runner: no server answers, so every read fails; no real herdr ever starts
printf '#!/bin/sh\necho "herdr: no server is running" >&2\nexit 1\n' > "$world/bin/herdr"
chmod +x "$world/bin/hc" "$world/bin/herdr-app" "$world/bin/herdr"
export PATH="$world/bin:$PATH"
: > "$HC_STUB_LOG"
visible_forge "$world"
quiet_config 'merge_method: merge
'
helper() { "$SCENARIO_PY" "$SCENARIO_WORLD" "$@" || fail "fixture $*"; }
act() {  # act: one acting pass of a driver started now, into `out`
  run_fr out triage batch drive work new --once --yes --single-pass --keep-sessions \
    --max-inflight 5 --max-workers 2 --repo "$repo" --dir "$state" --checkout "$repo=$PWD"
  refuse_grep "Traceback" "$out" "a pass printed a traceback"
  case "$RC" in 0 | 3) ;; *) printf '%s\n' "$out" >&2; fail "a pass exited $RC" ;; esac
}
pages() {  # pages: write Batches and Overview with the installed commands
  run_fr page triage operations --repo "$repo" --dir "$state"
  [ "$RC" -eq 0 ] || { printf '%s\n' "$page" >&2; fail "fr triage operations exited $RC"; }
  run_fr page triage overview --repo "$repo" --dir "$state"
  [ "$RC" -eq 0 ] || { printf '%s\n' "$page" >&2; fail "fr triage overview exited $RC"; }
}
warnings() { grep -o '<li class="warn"><b>Warning:</b> [^<]*' "$state/$1" || true; }
informs() { grep -o '<li class="info">[^<]*' "$state/$1" || true; }
counts() { grep -oE 'workers [0-9]+ of [0-9]+' <<< "$1" | head -1; }

helper world "$state"
# Their archive is on the placement branch, as each feature's close-out record.
for b in a1 a2 late; do
  fr_branch_put "features/2026-11/batch-$b/feature.yaml" "fr_schema: 1
branch: feat/batch-$b
"
  fr_branch_put "features/2026-11/batch-$b/after-merge/merged.yaml" "- merged: $(printf 'a%.0s' $(seq 40))
  closeout: true
"
done
events() { helper events "$state" "$1"; }
before_a1="$(events a1)" before_a2="$(events a2)" before_owed="$(events owed)"

# 1. A pass, a second one, and a driver started again.
for n in 1 2 3; do
  act
  refuse_grep "^adopt (a1|a2|owed)" "$out" "pass $n adopts an archived or an owed batch"
  if [ "$n" -eq 1 ]; then
    expect_grep "^adopt late: archived on the default branch already" "$out" \
      "a close-out not yet archived is adopted when its archive is found"
  else
    refuse_grep "^adopt late" "$out" "pass $n adopts it a second time"
  fi
  [ "$(events late | grep -c '^closeout')" -eq 2 ] || fail "pass $n: $(events late)"
  [ "$(events owed)" = "$before_owed" ] || fail "pass $n settles a close-out that is still owed"
  [ "$(events a1)" = "$before_a1" ] && [ "$(events a2)" = "$before_a2" ] \
    || fail "pass $n appended an event to an archived batch"
  refuse_grep "runner .herdr." "$out" "pass $n reads or warns of the archived batches' runner"
  refuse_grep '"a1"|"a2"|`herdr`' "$(cat "$state/drive-limits.json")" \
    "pass $n counts an archived batch"
  if [ "$n" -eq 1 ]; then
    expect_grep "^dispatch new: dispatched to herdr-core as $repo/run/batch-new" "$out" \
      "the new batch starts in the slot the archived batches held"
  else
    refuse_grep "^dispatch new" "$out" "pass $n starts the new batch again"
  fi
done

# 2. The same counts everywhere, and no warning for the archived batches.
pass_counts="$(counts "$out")"
[ -n "$pass_counts" ] || { printf '%s\n' "$out" >&2; fail "the pass line gives no counts"; }
run_fr status triage drive status --repo "$repo" --dir "$state"
[ "$(counts "$status")" = "$pass_counts" ] || fail "drive status: $status (pass: $pass_counts)"
pages
for p in operations.html overview.html; do
  [ "$(counts "$(informs "$p")")" = "$pass_counts" ] || fail "$p counts other than the pass"
  # as a note names them: a routine warning prints the scratch path, whose random name may hold "a2"
  refuse_grep '(a1|a2) \(wave|`herdr`' "$(warnings "$p")" "$p warns of the archived batches"
  expect_grep 'Runner `herdr` could not be read, only for 2 batches out of flight for over 24 hours.*No action is needed' \
    "$(informs "$p")" "$p says the old runner needs no action"
  expect_grep 'Batches: a1 \(wave 20\), a2 \(wave 28\)\.' "$(cat "$state/$p")" \
    "$p names the archived batches in the details"
done

# 3. A session in flight on herdr that cannot be read keeps its slot and is a warning.
helper live "$state"
act
expect_grep "^warning: runner .herdr. could not be read" "$out" "the driver says the cause"
expect_grep '"live": "state unknown: ' "$(cat "$state/drive-limits.json")" \
  "the unread session in flight keeps its worker slot"
refuse_grep '"a1"|"a2"' "$(cat "$state/drive-limits.json")" "the archived batches hold none"
pages
for p in operations.html overview.html; do
  expect_grep "live \(wave 40\)" "$(warnings "$p")" "$p warns of the session in flight"
  refuse_grep '(a1|a2) \(wave' "$(warnings "$p")" "$p warns of the archived batches"
  expect_grep 'Runner `herdr` also could not be read for 2 batches out of flight' "$(informs "$p")" \
    "$p keeps the archived batches as information"
  [ "$(grep -o 'no server is running' "$state/$p" | wc -l)" -eq 1 ] || fail "$p repeats the error"
done
echo "ok: archived-worker-slots"
