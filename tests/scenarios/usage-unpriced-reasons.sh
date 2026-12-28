#!/usr/bin/env bash
# Rows usage-missing-price-explained, usage-price-recoverable and usage-partial-price-withheld
# (spec 2026-12-batch-cloud-cost-diagnostics R1-R10, super-fr#2288): the installed candidate
# reads Claude Code sessions staged from the committed, redacted fixture transcript
# (tests/fixtures/usage/claude-code/), each copied under its own session id and edited:
#
# 1. a priced session: dollars and no notice;
# 2. a token-only session (no price record): tokens, the reason, the recovery, the budget
#    line, never `$0`;
# 3. a resumed session (work after its price): no dollars, then dollars from `--recompute`
#    once a new price record is written;
# 4. a session whose model the harness flagged as unpriced;
# 5. a transcript that is here while another host label recorded the session;
# 6. `fr usage report` in table and HTML, and the pull request's cost section, which names
#    no session;
# 7. the token-only run again with its transcript gone and an unrelated priced session named
#    as the current one: the same tokens and reason, "not on this host", and none of the
#    other session's dollars.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
fixture="$here/../fixtures/usage/claude-code"
source_id=145101c9-bdfc-4f5d-a8be-617eeced7485
[ -r "$fixture/$source_id.jsonl" ] || fail "no fixture transcript at $fixture"

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home" XDG_CONFIG_HOME="$world/home/.config" FR_USAGE_CACHE="$world/cache" \
  FR_TRANSCRIPT_ROOT="$world/projects" FR_OPENCODE_DB="$world/none.db" \
  FR_HERMES_DB="$world/none.db" FR_OMP_SESSIONS_DIR="$world/omp" FR_HOSTNAME=host-a \
  FR_HARNESS=claude-code
unset CLAUDE_CODE_SESSION_ID
mkdir -p "$HOME" "$FR_OMP_SESSIONS_DIR" "$FR_TRANSCRIPT_ROOT/-fixture"
py="$(candidate_python)"

priced=11111111-1111-4111-8111-111111111111
token=22222222-2222-4222-8222-222222222222
resumed=33333333-3333-4333-8333-333333333333
flagged=44444444-4444-4444-8444-444444444444
unrelated=55555555-5555-4555-8555-555555555555
elsewhere=66666666-6666-4666-8666-666666666666

# stage <session> <edit>: the fixture transcript as <session>, edited:
#   as-is | no-price | work-after | flagged | new-price (appends a price record of $7.25)
stage() {
  "$py" -I - "$fixture/$source_id.jsonl" "$FR_TRANSCRIPT_ROOT/-fixture/$1.jsonl" "$2" <<'PY' \
    || fail "could not stage $1"
import json, sys
src, dst, edit = sys.argv[1:4]
rows = [json.loads(l) for l in open(dst if edit == "new-price" else src) if l.strip()]
states = [i for i, r in enumerate(rows) if r.get("type") == "cost-state"]
if edit == "no-price":
    rows = [r for r in rows if r.get("type") != "cost-state"]
elif edit == "work-after":
    rows.append({"type": "assistant", "message": {"id": "msg_after_resume",
                 "model": "claude-fable-5-1", "content": [],
                 "usage": {"input_tokens": 1, "output_tokens": 1}}})
elif edit == "flagged":
    rows[states[-1]]["hasUnknownModelCost"] = True
elif edit == "new-price":
    state = dict(rows[states[-1]])
    scale = 7.25 / state["totalCostUSD"]
    state["totalCostUSD"] = 7.25
    state["modelUsage"] = {m: dict(f, costUSD=f["costUSD"] * scale)
                           for m, f in state["modelUsage"].items()}
    rows.append(state)
open(dst, "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
}

# capture_run <run> <session>: a run cursor whose one attempt ran <session>, and the capture
# a closeout takes of it (`ambient=False`: the caller's own session is never evidence).
capture_run() {
  "$py" -I - "$1" "$2" <<'PY' || fail "could not capture $1"
import os, sys
from pathlib import Path
from fr.run.model import RunState, current_run_schema_version, save_run_state
from fr.usage.capture import capture
run, session = sys.argv[1:3]
now = "2026-12-28T10:00:00+00:00"
state = RunState.model_validate({
    "schema_version": current_run_schema_version(), "run": run, "workflow": "fr-goal@1",
    "branch": "scen", "started": "2026-12-28T09:00:00+00:00", "cursor": "implement",
    "steps": {"implement": {"state": "done", "at": now, "units": {"phase/1": {"attempts": [
        {"dispatched": now, "harness": "claude-code", "session": session, "returned": now,
         "outcome": "done"}]}}}},
})
save_run_state(Path.cwd(), state)
assert capture(Path.cwd(), state, "closeout", os.environ, ambient=False) is not None
PY
}

# cost <args>: `fr run cost`, its output as printed in $raw and with runs of blanks folded in $out.
cost() {
  run_fr raw run cost "$@"
  require_exit 0 "$raw"
  out="$(printf '%s\n' "$raw" | tr -s ' \n' ' ')"
}

git checkout -q -b scen && git commit -q --allow-empty -m seed

budget='A dollar budget cannot be checked against this record\.'
no_record='The transcript holds no price record\. fr cannot tell a session that was still open from one the harness never priced\.'
later='The transcript is on this host\. A later capture here can add the price once the harness has written a complete one\.'
gone='The transcript is not on this host\. Only the host that ran the session can price it, and only while it keeps the transcript\.'

# --- 1. a priced session ------------------------------------------------------------------
stage "$priced" as-is
capture_run run-priced "$priced"
cost run-priced
expect_grep '\$5\.55' "$out" "a priced session shows its dollars"
refuse_grep 'No price for|partial|dollar budget' "$out" "a fully priced run carries no notice"

# --- 2. a token-only session --------------------------------------------------------------
stage "$token" no-price
capture_run run-token "$token"
cost run-token
expect_grep "$token: no price\. $no_record" "$out" "the token-only session names its reason"
expect_grep "$later" "$out" "its transcript is here, under this host's label"
expect_grep 'No price for 1 of 1 session: 1 read with tokens but no dollars\. There is no total\.' \
  "$out" "the count of sessions without a price"
expect_grep "$budget" "$out" "the budget line"
refuse_grep '\$0' "$out" "an unknown amount is never zero"
tokens="$(printf '%s\n' "$raw" | grep -F 'claude-fable-5-1')"
expect_grep '[1-9][0-9,]* ' "$tokens" "the token-only session keeps its tokens"

# --- 3. a resumed session -----------------------------------------------------------------
stage "$resumed" work-after
capture_run run-resumed "$resumed"
cost run-resumed
expect_grep "$resumed: no price\. More work followed the last price record" "$out" \
  "work after the price withholds it"
refuse_grep '\$[0-9]' "$out" "a price that misses part of the session shows no dollars"
stage "$resumed" new-price
cost run-resumed --recompute
expect_grep '\$7\.25' "$out" "the next price record prices it"
refuse_grep 'No price for|dollar budget' "$out" "a priced reading carries no notice"

# --- 4. a model the harness could not price -----------------------------------------------
stage "$flagged" flagged
capture_run run-flagged "$flagged"
cost run-flagged
expect_grep "$flagged: no price\. The harness could not price a model this session used\." \
  "$out" "the flagged model is named as the reason"
refuse_grep '\$[0-9]' "$out" "a flagged price shows no dollars"

# --- 5. the transcript is here, another host label recorded it ----------------------------
stage "$elsewhere" no-price
FR_HOSTNAME=host-b capture_run run-elsewhere "$elsewhere"
cost run-elsewhere
expect_grep 'another host recorded the session\. .fr run cost run-elsewhere --recompute. here shows whatever price the harness has written by now\.' \
  "$out" "the other-host answer names --recompute"
refuse_grep 'stored|will take' "$out" "no promise about the stored record"

# --- 6. fr usage report and the pull request's cost section --------------------------------
run_fr out usage report --session "$elsewhere" --format table
require_exit 0 "$out"
expect_grep 'no price record' "$out" "the report names the reason"
refuse_grep '\$0' "$out" "the report never shows zero"
run_fr out usage report --session "$elsewhere" --session "$priced" --format html -o "$world/r.html"
require_exit 0 "$out"
page="$(cat "$world/r.html")"
expect_grep 'no price record' "$page" "the HTML report names the reason"
expect_grep '\$5\.55 \(partial\)' "$page" "the HTML report marks a partial total"

section="$("$py" -I - <<'PY'
from pathlib import Path
from fr.record.pr_body import cost_markdown
from fr.run.cost import effective_entries, live_readings, load_run_usage, summarize
usage = load_run_usage(Path.cwd(), "run-token")
entries, _, _ = effective_entries(usage)
print(cost_markdown(summarize(entries), [], [e for _h, e in live_readings(usage)]))
PY
)" || fail "could not render the cost section"
expect_grep '^- no price record: 1$' "$section" "the section counts per reason"
expect_grep "$budget" "$section" "the section's budget line"
expect_grep 'Only the host that ran a session can add its price later' "$section" \
  "the section says who can add the price"
refuse_grep "$token|fr run cost" "$section" "the section names no session and no command"

# --- 7. the token-only run, read without its transcript ------------------------------------
stage "$unrelated" as-is
rm "$FR_TRANSCRIPT_ROOT/-fixture/$token.jsonl"
export CLAUDE_CODE_SESSION_ID="$unrelated"
capture_run run-token "$token"
cost run-token
expect_grep "$token: no price\. $no_record" "$out" "the stored reason survives the transcript"
expect_grep "$gone" "$out" "only the original host can price it now"
[ "$(printf '%s\n' "$raw" | grep -F 'claude-fable-5-1')" = "$tokens" ] || fail "the same tokens: $raw"
refuse_grep '\$[0-9]' "$out" "none of the unrelated session's dollars"

echo "ok: usage-unpriced-reasons"
