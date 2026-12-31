#!/usr/bin/env bash
# Row ci-timings-handoff (spec 2026-12-batch-ci-reliability R1-R5): a green queue run seals
# its shards' timings, the landing on main stores them with no test run, and a later plan
# splits by them. A shard cut off by the time limit publishes nothing; an incomplete set, a
# file of another run, an older file and a corrupt one leave the stored timings as they
# were; with nothing stored the plan takes the committed `.test_durations` and says so.
#
# Every command a step runs is read from this repo's own ci.yml and run as the runner runs
# it (`bash -e`), in this fixture repo, which holds the scripts and a committed
# `.test_durations`. Only what an action does is played here: the cache (newest entry by
# prefix, a key never overwritten, and a fault the restore action swallows), the artifacts
# of each run, and `gh api` listing main's caches (a stub on PATH that answers from the
# played cache, or fails). Each `if` the scenario plays (the shard upload, seal, publish,
# store-timings, the listing, accept, save) is read from ci.yml and compared with the
# expression below before the step acts. The shard files are a real
# queue run's (tests/fixtures/shard_timings/README.md).
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

repo="$(cd "$here/../.." && pwd)"
ci="$repo/.github/workflows/ci.yml"
fixture="$repo/tests/fixtures/shard_timings"
real="$fixture/run-52889289214"
command -v python3 >/dev/null || fail "no python3: ci.yml's timing steps run the runner's own"
command -v uv >/dev/null || fail "no uv: split-check runs its check with uv"
# The repo's own environment (pyyaml, pytest-split), never synced from here.
py() { uv run --no-sync --project "$repo" python "$@"; }

world="$(cd "$(mktemp -d)" && pwd -P)"
trap 'rm -rf "$world"' EXIT
cache="$world/cache"
arts="$world/artifacts"
mkdir -p "$cache" "$arts" scripts "$world/bin"

# `gh api` for the listing step: main's caches under the prefix, from the played cache, in
# the shape the real API answers (tests/fixtures/shard_timings/caches_*.json); with
# GH_FAILS=1 the error body gh prints on a failed call, and exit 1.
cat > "$world/bin/gh" <<'GH'
#!/usr/bin/env bash
case "$*" in
  "api repos/example-org/widgets/actions/caches?key=suite-timings-v1-&ref=refs/heads/main&per_page=1") ;;
  "api repos/example-org/widgets/actions/caches?key=suite-timings-v1-"*"&ref=refs/heads/main&per_page=100")
    # the listing after a save: every entry whose key starts with the one asked for
    key="${2#*key=}"; key="${key%%&*}"
    found="$(find "$PLAYED_CACHE" -name "*-$key*" -type f | sed 's|.*/[0-9][0-9][0-9][0-9]-||')"
    printf '{"total_count":%s,"actions_caches":[%s]}\n' "$(grep -c . <<< "$found" || true)" \
      "$(grep . <<< "$found" | sed 's/.*/{"ref":"refs\/heads\/main","key":"&"}/' | paste -sd, -)"
    exit 0 ;;
  *) echo "stub gh: unexpected call: $*" >&2; exit 2 ;;
esac
if [ "${GH_FAILS:-}" = 1 ]; then
  echo '{"message":"Server Error","status":"500"}'; exit 1
fi
n="$(find "$PLAYED_CACHE" -name '*-suite-timings-v1-*' -type f | wc -l | tr -d ' ')"
newest="$(find "$PLAYED_CACHE" -name '*-suite-timings-v1-*' -type f | sort | tail -n 1)"
if [ "$n" = 0 ]; then echo '{"total_count":0,"actions_caches":[]}'; exit 0; fi
printf '{"total_count":%s,"actions_caches":[{"ref":"refs/heads/main","key":"%s"}]}\n' \
  "$n" "${newest##*/[0-9][0-9][0-9][0-9]-}"
GH
chmod +x "$world/bin/gh"

QUEUE=52889289214
SHA=622cdfeb03d474521e17b5d8b5a697dc5e789dba
QREF=refs/heads/fr-queue/s-f7ea4061/slot-1
OLDER=52843162631
OSHA=1111111111111111111111111111111111111111
LATER=52900000001
LSHA=2222222222222222222222222222222222222222

cp "$repo/scripts/shard_timings.py" "$repo/scripts/split_check.py" scripts/ || fail "copy scripts"
cp "$fixture/test_durations.json" .test_durations || fail "copy .test_durations"
git add -A && git commit -qm "the committed timings" || fail "commit .test_durations"
committed_head="$(git rev-parse HEAD)"

# step <job> <step>|--job <field>: one field of a ci.yml step or job (_ci_step.py).
step() { py "$here/_ci_step.py" "$ci" "$@" || fail "ci.yml: $*"; }
# expect_if <expression> <job> <step>|--job: ci.yml's `if` there is exactly <expression>.
expect_if() {
  local got; got="$(step "$2" "$3" if)"
  [ "$got" = "$1" ] || fail "ci.yml: the if of $2 $3 is: $got (the scenario plays: $1)"
}
# The `if`s played here, and the run store-timings reads (its job env), as ci.yml holds them.
PUBLISH_IF="github.event_name == 'push' && (github.ref == 'refs/heads/main' || startsWith(github.ref, 'refs/heads/fr-queue/'))"
STORE_IF="!cancelled() && (needs.classify.outputs.lane == 'landed' || (needs.classify.outputs.lane == 'full' && github.event_name == 'push' && github.ref == 'refs/heads/main' && needs.split-check.result == 'success'))"
ACCEPT_IF="steps.restore.outcome == 'success'"
LIST_IF="steps.restore.outputs.cache-matched-key == ''"
SAVE_IF="steps.accept.outputs.key != ''"
# shellcheck disable=SC2016  # expressions ci.yml holds, literally
TIMINGS_RUN_EXPR='${{ needs.classify.outputs.lane == '"'landed'"' && needs.classify.outputs.trusted_run || github.run_id }}'
# shellcheck disable=SC2016
RUN_ID_EXPR='${{ env.TIMINGS_RUN }}'
# run_step <job> <step>: the step's own command, the way the runner runs it.
run_step() { local cmd; cmd="$(step "$1" "$2" run)"; bash -e -c "$cmd"; }
# A fresh runner: a checkout with none of the files an earlier job left.
fresh_runner() {
  rm -rf shards collected sealed timings incoming plan shard-durations.json cache-listing.json \
    saved-listing.json
}

# The cache: an entry per key, in the order saved. Restore takes the newest whose key starts
# with the step's restore-keys and sets MATCHED to its key; a save never overwrites a key.
# With CACHE_FAULT=1 the restore fails as the pinned action swallows it: it logs the error,
# restores nothing, matches no key and ends in success. With SAVE_FAILS=1 the save does too:
# nothing is saved, and the step ends in success.
cache_restore() {
  local path prefix entry
  MATCHED=""
  path="$(step "$1" "$2" with.path)"
  prefix="$(step "$1" "$2" with.restore-keys)"
  [ "${CACHE_FAULT:-}" = 1 ] && return 0
  entry="$(find "$cache" -name "*-$prefix*" -type f | sort | tail -n 1)"
  if [ -n "$entry" ]; then
    mkdir -p "$(dirname "$path")" && cp "$entry" "$path"
    MATCHED="${entry##*/[0-9][0-9][0-9][0-9]-}"
  fi
}
cache_save() {
  local path key="$3" n
  path="$(step "$1" "$2" with.path)"
  # shellcheck disable=SC2016  # the expression ci.yml holds, literally
  [ "$(step "$1" "$2" with.key)" = '${{ steps.accept.outputs.key }}' ] || fail "$1 saves under another key"
  [ "${SAVE_FAILS:-}" = 1 ] && return 0
  find "$cache" -name "*-$key" | grep -q . && return 0
  n="$(find "$cache" -type f | wc -l | tr -d ' ')"
  cp "$path" "$cache/$(printf '%04d' "$n")-$key"
}
cache_entries() { find "$cache" -type f | sort; }
newest_stored() { cat "$(cache_entries | tail -n 1)"; }

# Artifacts: one directory per run and name.
upload() { mkdir -p "$arts/$1/$2" && cp "$3" "$arts/$1/$2/"; }
download() { [ -d "$arts/$1/$2" ] && mkdir -p "$3" && cp "$arts/$1/$2"/* "$3/"; }

# shard <run> <n> <outcome> [<file>]: shard n of a run ends success or cancelled (cut off
# by the limit). It split by the plan's copy; on success pytest-split rewrote it with what it
# measured (the real file, or <file>). Its upload runs only when its `if` says so.
shard() {
  local cond
  rm -f shard-durations.json
  cp "$real/durations-shard-1/shard-durations.json" shard-durations.json  # the plan's copy
  [ "$3" = success ] && cp "${4:-$real/durations-shard-$2/shard-durations.json}" shard-durations.json
  # shellcheck disable=SC2016  # the artifact name ci.yml holds, literally
  cond="$(step test 'durations-shard-${{ matrix.shard }}' if)"
  case "$cond:$3" in
    "always():"*|"success():success") upload "$1" "durations-shard-$2" shard-durations.json ;;
    "success():"*) ;;
    *) fail "the shard upload's condition is $cond" ;;
  esac
}

# split_check <run> <sha> <ref>: the job after the shards of a push run. The check fails the
# job, so nothing after it runs; then the seal and the upload, on their `if` (PUBLISH_IF).
split_check() {
  fresh_runner
  mkdir -p shards collected
  for d in "$arts/$1"/durations-shard-*; do
    [ -d "$d" ] && download "$1" "$(basename "$d")" "shards/$(basename "$d")"
  done
  cp "$real/collected/collected.txt" collected/
  CHECK_OUT="$(run_step split-check 'Shards ran exactly what was collected' 2>&1)" || return 1
  expect_if "$PUBLISH_IF" split-check "Seal the shards' timings"
  expect_if "$PUBLISH_IF" split-check 'Publish them for the landing'
  case "$3" in refs/heads/main|refs/heads/fr-queue/*) ;; *) return 0 ;; esac  # PUBLISH_IF
  export GITHUB_RUN_ID="$1" GITHUB_RUN_ATTEMPT=1 GITHUB_SHA="$2" GITHUB_EVENT_NAME=push GITHUB_REF="$3"
  run_step split-check "Seal the shards' timings" || fail "the seal failed"
  upload "$1" suite-timings "$(step split-check 'Publish them for the landing' with.path)"
  unset GITHUB_RUN_ID GITHUB_RUN_ATTEMPT GITHUB_SHA GITHUB_EVENT_NAME GITHUB_REF
}

# queue_run <run> <sha>: ten shards that succeeded on the real files, then split-check.
queue_run() {
  local n
  for n in 1 2 3 4 5 6 7 8 9 10; do shard "$1" "$n" success; done
  split_check "$1" "$2" "$QREF"
}

# store_timings <run> <sha>: main's store job, each step continuing on error. <run> is what
# TIMINGS_RUN comes to: the trusted run on a landing, the run itself on a full push to main.
# Its restore here ends in success, a miss or a swallowed fault included, so accept runs
# (ACCEPT_IF); the listing runs when the restore matched no key (LIST_IF).
store_timings() {
  fresh_runner
  local out="$world/output"; : > "$out"
  local fetch="Download the measuring run's sealed timings"
  local judge="Accept them if they are valid, the measuring run's and newer"
  expect_if "$STORE_IF" store-timings --job
  [ "$(step store-timings --job env.TIMINGS_RUN)" = "$TIMINGS_RUN_EXPR" ] || fail "TIMINGS_RUN"
  [ "$(step store-timings "$fetch" with.run-id)" = "$RUN_ID_EXPR" ] || fail "the download's run"
  download "$1" suite-timings "$(step store-timings "$fetch" with.path)"
  cache_restore store-timings 'Restore the stored timings'
  local list="List main's stored timings when the restore matched nothing"
  expect_if "$LIST_IF" store-timings "$list"
  LISTED=no
  if [ -z "$MATCHED" ]; then
    LISTED=yes
    PATH="$world/bin:$PATH" PLAYED_CACHE="$cache" GH_TOKEN=scenario REPO=example-org/widgets \
      run_step store-timings "$list" >/dev/null 2>&1 || LISTED=failed  # continue-on-error
  fi
  expect_if "$ACCEPT_IF" store-timings "$judge"
  STORE_OUT="$(MATCHED_KEY="$MATCHED" TIMINGS_RUN="$1" GITHUB_SHA="$2" GITHUB_OUTPUT="$out" \
    run_step store-timings "$judge" 2>&1)" || fail "accept exited non-zero: $STORE_OUT"
  STORE_KEY="$(sed -n 's/^key=//p' "$out")"
  expect_if "$SAVE_IF" store-timings 'Store them for the next plans'
  if [ -n "$STORE_KEY" ]; then cache_save store-timings 'Store them for the next plans' "$STORE_KEY"; fi
  local said="Say whether they were stored"
  expect_if "$SAVE_IF" store-timings "$said"
  SAID_OUT=""
  if [ -n "$STORE_KEY" ]; then
    SAID_OUT="$(PATH="$world/bin:$PATH" PLAYED_CACHE="$cache" GH_TOKEN=scenario \
      REPO=example-org/widgets KEY="$STORE_KEY" run_step store-timings "$said" 2>&1)" \
      || fail "the stored step exited non-zero: $SAID_OUT"
  fi
}

# plan: a later run's plan job; PLAN_OUT is its log, plan/ its one artifact.
plan() {
  fresh_runner
  local summary="$world/summary"; : > "$summary"
  cache_restore plan actions/cache/restore
  PLAN_OUT="$(GITHUB_STEP_SUMMARY="$summary" run_step plan 'Choose the timing file for this run' 2>&1)" ||
    fail "choose failed: $PLAN_OUT"
  PLAN_SUMMARY="$(cat "$summary")"
}

# --- (1) a green queue run seals; the landing stores; a later plan uses the queue's figures --
queue_run "$QUEUE" "$SHA" || fail "the real shards did not pass the check: $CHECK_OUT"
expect_grep "split-check: 30 tests, 10 shards, complete" "$CHECK_OUT" "the check passed"
[ -f "$arts/$QUEUE/suite-timings/suite-timings.json" ] || fail "the queue run published no suite-timings"
py - "$arts/$QUEUE/suite-timings/suite-timings.json" "$real" "$QUEUE" "$SHA" <<'PY' || fail "the sealed file"
import json, sys
from pathlib import Path
doc = json.loads(Path(sys.argv[1]).read_text())
merged = {}
for f in sorted(Path(sys.argv[2]).glob("durations-shard-*/shard-durations.json")):
    merged.update(json.loads(f.read_text()))
assert doc["schema"] == 1 and doc["run"] == int(sys.argv[3]) and doc["attempt"] == 1, doc
assert doc["sha"] == sys.argv[4] and doc["event"] == "push", doc
assert doc["ref"].startswith("refs/heads/fr-queue/"), doc
assert doc["tests"] == 30 and doc["durations"] == merged, doc
PY

# The landing runs no test: store-timings is a download, a restore, accept and a save.
refuse_grep 'pytest' "$(step store-timings --runs)" "the landing runs a test"
store_timings "$QUEUE" "$SHA"
expect_grep "^::notice .*accepted run $QUEUE attempt 1, commit $SHA, 30 tests, to be stored as suite-timings-v1-$QUEUE-1; no stored timings" \
  "$STORE_OUT" "the landing stored the queue run's timings"
[ "$STORE_KEY" = "suite-timings-v1-$QUEUE-1" ] || fail "the cache key is $STORE_KEY"
[ "$LISTED" = yes ] || fail "nothing matched, yet main's caches were not listed: $LISTED"  # it listed none
[ "$(cache_entries | wc -l | tr -d ' ')" = 1 ] || fail "one cache entry: $(cache_entries)"
expect_grep "^::notice .*stored suite-timings-v1-$QUEUE-1 in main's caches" "$SAID_OUT" \
  "stored is said only once main's caches list the key"

plan
expect_grep "^::notice .*source stored timings .*run $QUEUE attempt 1, commit $SHA, age [0-9]+ min, 30 tests" \
  "$PLAN_OUT" "the plan names the queue run it splits by"
expect_grep "^Shard timings: source stored timings .*run $QUEUE" "$PLAN_SUMMARY" "the job summary"
[ "$(printf '%s\n' "$PLAN_SUMMARY" | wc -l | tr -d ' ')" = 1 ] || fail "one summary line: $PLAN_SUMMARY"
[ "$(find plan -type f | wc -l | tr -d ' ')" = 1 ] || fail "the plan uploads one file: $(find plan -type f)"
plan_file="$(step plan actions/upload-artifact with.path)"
# Every shard of the run splits by that one file: the queue's figures, not the committed
# ones, and pytest-split's least_duration on it gives groups that cover the collected tests
# once each, so shards 1 and 2 share none.
py - "$plan_file" "$real" .test_durations "$real/collected/collected.txt" <<'PY' || fail "the split"
import json, sys
from pathlib import Path
from pytest_split.algorithms import LeastDurationAlgorithm

class Item:
    def __init__(self, nodeid):
        self.nodeid = nodeid

plan = json.loads(Path(sys.argv[1]).read_text())
measured = {}
for f in sorted(Path(sys.argv[2]).glob("durations-shard-*/shard-durations.json")):
    measured.update(json.loads(f.read_text()))
committed = json.loads(Path(sys.argv[3]).read_text())
assert plan == measured, "the plan is not the queue's measurements"
slow = "tests/integration/test_scenarios.py::test_fr_branch_convert_real_copy"
assert plan[slow] == measured[slow] != committed[slow], (plan[slow], committed[slow])
ids = [l.strip() for l in Path(sys.argv[4]).read_text().splitlines() if "::" in l]
groups = LeastDurationAlgorithm()(10, [Item(i) for i in ids], plan)
names = [{i.nodeid for i in g.selected} for g in groups]
assert not names[0] & names[1], (names[0], names[1])
assert sorted(n for g in names for n in g) == sorted(ids)
again = LeastDurationAlgorithm()(10, [Item(i) for i in ids], json.loads(Path(sys.argv[1]).read_text()))
assert [{i.nodeid for i in g.selected} for g in again] == names, "the same file split another way"
PY
stored_before="$(newest_stored)"
entries_before="$(cache_entries)"
unchanged() {
  [ "$(cache_entries)" = "$entries_before" ] || fail "$1: the cache changed: $(cache_entries)"
  [ "$(newest_stored)" = "$stored_before" ] || fail "$1: the stored timings changed"
}

# --- (2) a shard cut off by the limit publishes nothing, so its run seals nothing ------------
for n in 1 2 4 5 6 7 8 9 10; do shard "$LATER" "$n" success; done
shard "$LATER" 3 cancelled
[ ! -d "$arts/$LATER/durations-shard-3" ] || fail "the cut-off shard uploaded its plan copy"
if split_check "$LATER" "$LSHA" "$QREF"; then fail "split-check passed without shard 3"; fi
expect_grep "missing \(collected, ran in no shard\)" "$CHECK_OUT" "the check names the missing tests"
[ ! -d "$arts/$LATER/suite-timings" ] || fail "a run with a cut-off shard published timings"
store_timings "$LATER" "$LSHA"
expect_grep "^::warning .*not stored: incoming no file" "$STORE_OUT" "the landing says why"
[ -z "$STORE_KEY" ] || fail "a key without timings: $STORE_KEY"
unchanged "a cut-off shard"

# --- (3) an incomplete set: a shard that ran less than it was given -------------------------
INC=52900000002
partial="$world/partial.json"
py - "$real/durations-shard-5/shard-durations.json" "$partial" <<'PY' || fail "cut a shard file"
import json, sys
d = json.load(open(sys.argv[1]))
d.pop(sorted(d)[0])
json.dump(d, open(sys.argv[2], "w"))
PY
for n in 1 2 3 4 6 7 8 9 10; do shard "$INC" "$n" success; done
shard "$INC" 5 success "$partial"
if split_check "$INC" "$LSHA" "$QREF"; then fail "split-check passed an incomplete set"; fi
[ ! -d "$arts/$INC/suite-timings" ] || fail "an incomplete set published timings"
store_timings "$INC" "$LSHA"
expect_grep "^::warning .*not stored" "$STORE_OUT" "an incomplete set is not stored"
unchanged "an incomplete set"

# --- (4) a file of another run: the landing trusts one run and finds another's file ----------
OTHER=52900000003
queue_run "$OTHER" "$LSHA" || fail "the other queue run"
mkdir -p "$arts/$LATER/suite-timings"
cp "$arts/$OTHER/suite-timings/suite-timings.json" "$arts/$LATER/suite-timings/"
store_timings "$LATER" "$LSHA"
expect_grep "^::warning .*not stored: incoming run $OTHER, expected $LATER" "$STORE_OUT" \
  "a file of another run"
unchanged "a file of another run"

# --- (5) an older file: measured before the stored timings -----------------------------------
# Run OLDER sealed a day before the stored timings were measured; it lands only now.
mkdir -p "$arts/$OLDER/suite-timings"
py - "$arts/$OTHER/suite-timings/suite-timings.json" "$OLDER" "$OSHA" \
  "$arts/$OLDER/suite-timings/suite-timings.json" <<'PY' || fail "an older file"
import json, sys
from datetime import datetime, timedelta
doc = json.load(open(sys.argv[1]))
doc["run"], doc["sha"] = int(sys.argv[2]), sys.argv[3]
doc["measured_at"] = (datetime.fromisoformat(doc["measured_at"]) - timedelta(days=1)).isoformat()
json.dump(doc, open(sys.argv[4], "w"))
PY
store_timings "$OLDER" "$OSHA"
expect_grep "^::warning .*not stored: incoming run $OLDER measured .* is not newer than the stored timings of run $QUEUE" \
  "$STORE_OUT" "an older file"
unchanged "an older file"

# --- (6) a corrupt file -----------------------------------------------------------------------
CORRUPT=52900000004
mkdir -p "$arts/$CORRUPT/suite-timings"
head -c 200 "$arts/$QUEUE/suite-timings/suite-timings.json" > "$arts/$CORRUPT/suite-timings/suite-timings.json"
store_timings "$CORRUPT" "$SHA"
expect_grep "^::warning .*not stored: incoming not JSON" "$STORE_OUT" "a corrupt file"
unchanged "a corrupt file"

# The plan after all of them still splits by the queue run's timings.
plan
expect_grep "^::notice .*source stored timings .*run $QUEUE attempt 1" "$PLAN_OUT" "the stored timings held"

# --- (7) a full run on main stores its own timings through the same store job --------------
MAINRUN=52900000005
for n in 1 2 3 4 5 6 7 8 9 10; do shard "$MAINRUN" "$n" success; done
split_check "$MAINRUN" "$LSHA" refs/heads/main || fail "the main run's check: $CHECK_OUT"
# A cache fault the restore swallowed looks like a miss; the listing shows main holds
# timings, so nothing is stored. A listing that fails stores nothing either.
CACHE_FAULT=1 store_timings "$MAINRUN" "$LSHA"
[ "$LISTED" = yes ] || fail "the listing did not run after a swallowed fault: $LISTED"
expect_grep "^::warning .*not stored: the restore matched nothing, yet main's cache lists 1 suite-timings-v1-\* entries" \
  "$STORE_OUT" "a swallowed cache fault stores nothing"
[ -z "$STORE_KEY" ] || fail "a key after a cache fault: $STORE_KEY"
unchanged "a swallowed cache fault"
CACHE_FAULT=1 GH_FAILS=1 store_timings "$MAINRUN" "$LSHA"
[ "$LISTED" = failed ] || fail "the listing call did not fail: $LISTED"
expect_grep "^::warning .*not stored: the restore matched nothing and main's caches could not be listed" \
  "$STORE_OUT" "a failed listing stores nothing"
unchanged "a failed listing"
# A save the pinned action swallowed: accepted, yet not stored, and the step after it says so.
SAVE_FAILS=1 store_timings "$MAINRUN" "$LSHA"
[ "$STORE_KEY" = "suite-timings-v1-$MAINRUN-1" ] || fail "accept gave no key: $STORE_OUT"
expect_grep "^::notice .*accepted run $MAINRUN attempt 1, .*to be stored as" "$STORE_OUT" \
  "accept says accepted, not stored"
expect_grep "^::warning .*not stored: suite-timings-v1-$MAINRUN-1 is not among main's caches after the save" \
  "$SAID_OUT" "a swallowed save failure is named"
unchanged "a swallowed save failure"
store_timings "$MAINRUN" "$LSHA"
[ "$LISTED" = no ] || fail "the listing ran after a restore that matched a key"
expect_grep "^::notice .*accepted run $MAINRUN attempt 1, .*replaced the stored timings of run $QUEUE" \
  "$STORE_OUT" "a full run on main replaces the stored timings"
[ "$STORE_KEY" = "suite-timings-v1-$MAINRUN-1" ] || fail "main's key is $STORE_KEY"
plan
expect_grep "^::notice .*source stored timings .*run $MAINRUN attempt 1, commit $LSHA" "$PLAN_OUT" \
  "the next plan takes main's own timings"

# --- (8) nothing stored: the plan takes the committed file and says so -----------------------
rm -rf "$cache" && mkdir -p "$cache"
plan
expect_grep "^::notice .*source \.test_durations \(stored timings: no file\), run none, commit $committed_head, age [0-9]+ min, 28 tests" \
  "$PLAN_OUT" "the fallback names itself"
expect_grep "^Shard timings: source \.test_durations" "$PLAN_SUMMARY" "the fallback's summary line"
py -c 'import json,sys; assert json.load(open(sys.argv[1])) == json.load(open(sys.argv[2]))' \
  .test_durations "$plan_file" || fail "the plan is not the committed file"

echo "ok: ci-timings-handoff"
