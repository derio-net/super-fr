#!/usr/bin/env bash
# Rows operator-answer-moved-store, operator-claim-unread-session and tests-log-shows-a-pass
# (spec 2026-12-batch-session-evidence R1, R3, R5), on the installed candidate. The sessions
# lie at the harness's own place under the scenario's HOME:
#
# 1. a test log counts only when it shows a pass: a collect-only log and a bare log are
#    refused by the `tests` evidence gate `deliver` applies, and a passing one is accepted;
# 2. a claim as the operator with a real answer in the Claude Code transcript is recorded;
#    with FR_TRANSCRIPT_ROOT, FR_OPENCODE_DB or FR_OMP_SESSIONS_DIR set the same claim is
#    refused by name and the journal is unchanged;
# 3. on Hermes, where fr cannot read the session, the same claim is refused, and a plain
#    decision is recorded with a note that fr could not verify it.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_ask_approve.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'rm -rf "$root"' EXIT
export HOME="$root/home"
mkdir -p "$HOME"
unset FR_HARNESS CLAUDECODE CLAUDE_PLUGIN_ROOT CLAUDE_CODE_SESSION_ID PI_SESSION_ID PI_SESSION_FILE \
  OPENCODE_SESSION_ID FR_OPENCODE_SESSION_ID FR_TRANSCRIPT_ROOT FR_OPENCODE_DB FR_OMP_SESSIONS_DIR \
  XDG_DATA_HOME

# --- 1. a test log shows a pass ---------------------------------------------------------
lens_base "$root"
cat > .fr/workflows/ship.yaml <<'YAML'
workflow: ship
schema: 2
unit: run
steps:
  - {id: ship, kind: agent, station: writer, skill: ship, evidence: [tests]}
YAML
git add .fr && git_ci commit -qm 'test(ship): add the shape' || fail 'commit the shape'
run_fr out run start ship --branch feat/walk --run-id ev
require_exit 0 "$out"
run_fr out run advance ev
require_exit 0 "$out"
ticket="$(printf '%s\n' "$out" | "$(candidate_python)" -c 'import json,sys
print(json.loads(next(line for line in sys.stdin if line.startswith("{")))["unit"]["ticket"])')" \
  || fail 'no ticket'
ship() { run_fr out run resolve ev --step ship --state done --ticket "$ticket" --evidence "tests=$1"; }

printf 'test_a.py::test_one\ntest_a.py::test_two\n\n2 tests collected in 0.00s\nexit=0\n' \
  > "$root/collected"
ship "$root/collected"
require_exit 2 "$out"
expect_grep 'no test passed' "$out" 'a collect-only log is refused even with exit=0'
printf 'ok  \texample.org/pkg\t0.012s\n' > "$root/bare"
ship "$root/bare"
require_exit 2 "$out"
expect_grep 'exit=0' "$out" 'a bare log is refused, naming the form that records the status'
printf '.. [100%%]\n2 passed in 0.01s\nexit=0\n' > "$root/passed"
ship "$root/passed"
require_exit 0 "$out"

# --- 2. an operator's answer, read only from the harness's own store ----------------------
claude() { CLAUDECODE=1 CLAUDE_CODE_SESSION_ID="$ASK_SESSION" "$@"; }
claim() {  # claim <finding>: let it stand as the operator
  run_fr out journal resolve --scope debug --slug ev --id "$1" --state out-of-scope \
    --note 'the operator said so' --answered-by operator
}
run_fr out journal add --scope debug --slug ev --kind finding --title 'a gap' --id f1 \
  --state open --review-scope in
require_exit 0 "$out"
journal="$(find "$ART" -name ev.md -path '*debug*' | head -1)"
[ -n "$journal" ] || fail 'no debug journal'
sleep 1
ask_transcript answer-after-f1  # an answered question, at the harness's own place

for var in FR_TRANSCRIPT_ROOT FR_OPENCODE_DB FR_OMP_SESSIONS_DIR; do
  cp "$journal" "$root/before"
  out="$(export "$var=$root/moved"; claude fr journal resolve --scope debug --slug ev --id f1 \
    --state out-of-scope --note 'the operator said so' --answered-by operator 2>&1)"; RC=$?
  require_exit 2 "$out"
  expect_grep "$var" "$out" "the refusal names $var"
  expect_grep "env -u $var fr" "$out" "and says how to unset it"
  cmp -s "$journal" "$root/before" || fail "a refused claim with $var changed the journal"
done

out="$(claude fr journal resolve --scope debug --slug ev --id f1 --state out-of-scope \
  --note 'the operator said so' --answered-by operator 2>&1)"; RC=$?
require_exit 0 "$out"
expect_grep 'answered_by=operator' "$(cat "$journal")" 'a claim with a real answer is recorded'

# --- 3. where fr cannot read the session ---------------------------------------------------
run_fr out journal add --scope debug --slug ev --kind finding --title 'another gap' --id f2 \
  --state open --review-scope in
require_exit 0 "$out"
cp "$journal" "$root/before"
FR_HARNESS=hermes claim f2
require_exit 2 "$out"
expect_grep "cannot read the operator's answer" "$out" 'Hermes refuses a claim that closes a finding'
expect_grep 'fix the finding' "$out" 'and names a way forward that needs no session'
cmp -s "$journal" "$root/before" || fail 'a refused claim on Hermes changed the journal'

FR_HARNESS=hermes run_fr out journal add --scope debug --slug ev --kind decision --id d1 \
  --title 'keep the plain store' --answered-by operator
require_exit 0 "$out"
expect_grep 'recorded unverified on hermes' "$out" 'a plain decision is recorded, said out loud'
expect_grep 'fr could not read the session to verify it' "$(cat "$journal")" \
  'and its entry says it is unverified'
echo 'ok: session-evidence'
