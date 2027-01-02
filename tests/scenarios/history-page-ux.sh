#!/usr/bin/env bash
# Rows batches-unfinished-only, history-waves-table, history-board-replay and
# history-archive-section (spec 2026-11-30-history-page-ux): from one fixture state, the
# Batches page shows only the unfinished wave's merge queue report and time, the History page
# has one row for the finished wave with its wall time and CI cycles, the replay data puts each
# batch in the expected column on both sides of the dwell ledger's start, and a page under
# history/archive/ is linked and never spliced in.
# Facts are fixtures/cancelled-terminal-facts.json (repo example-org/widgets, issues 1-4); the
# judgements, the ledger and the snapshot are written here. Nothing reaches a forge or a runner.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

state="$(mktemp -d)"
trap 'rm -rf "$state"' EXIT
# The scope id the queue records name: sha256("<scope name>\0<host id>"), first 8 hex digits.
export FR_HOST_ID=0123456789abcdef
sid="s-$(printf 'example-org--widgets\0%s' "$FR_HOST_ID" | shasum -a 256 | cut -c1-8)"

cp "$here/fixtures/cancelled-terminal-facts.json" "$state/facts.json"
cat > "$state/judgements.yaml" <<YAML
schema: 14
tiers: [{n: 1, title: Now}]
issues:
  "widgets#1": {tier: 1}
  "widgets#2": {tier: 1}
  "widgets#3": {tier: 1}
  "widgets#4": {tier: 1}
batches:
  - id: first-wave
    title: A batch of the finished wave
    ids: ["widgets#1"]
    wave: 1
    events:
      - {kind: dispatch, at: "2026-10-01T10:00:00Z", runner: fake, handle: h1, branch: feat/batch-first-wave}
      - {kind: cancel, at: "2026-10-01T12:00:00Z", reason: dropped}
  - id: second-wave
    title: A batch of the live wave
    ids: ["widgets#2"]
    wave: 2
    events:
      - {kind: dispatch, at: "2026-10-05T10:00:00Z", runner: fake, handle: h2, branch: feat/batch-second-wave}
queues:
  - repo: example-org/widgets
    wave: 1
    scope: $sid
    base: main
    events:
      - {kind: queue_built, at: "2026-10-01T11:00:00Z", slot: 1, sha: aaa, entry: {batch: first-wave}, head: h1, patch_id: p1, base: main}
      - {kind: queue_built, at: "2026-10-01T11:30:00Z", slot: 1, sha: bbb, entry: {batch: first-wave}, head: h1, patch_id: p1, base: main}
      - {kind: queue_eject, at: "2026-10-01T11:45:00Z", entry: {batch: first-wave}, reason: operator}
  - repo: example-org/widgets
    wave: 2
    scope: $sid
    base: main
    events:
      - {kind: queue_built, at: "2026-10-05T11:00:00Z", slot: 1, sha: ccc, entry: {batch: second-wave}, head: h2, patch_id: p2, base: main}
      - {kind: queue_land, at: "2026-10-05T12:00:00Z", main: 0123456789abcdef0123, entries: [{batch: second-wave}]}
YAML
# The ledger starts on 2026-10-03: it saw the live batch proposed, then running from 10-05.
cat > "$state/dwell.json" <<'JSON'
{"schema": 1, "batches": {
  "second-wave": {
    "column": "running", "column_since": "2026-10-05T10:05:00Z", "column_first_seen": false,
    "wait": null, "wait_since": "2026-10-05T10:05:00Z", "wait_first_seen": false,
    "intervals": [{"column": "proposed", "wait": null, "start": "2026-10-03T00:00:00Z",
                   "end": "2026-10-05T10:05:00Z", "first_seen": true}],
    "truncated": false}}}
JSON
mkdir -p "$state/snapshots" "$state/history/archive"
cat > "$state/snapshots/20261004T090000000000Z.json" <<'JSON'
{"schema_version": 2, "batches": {"first-wave": "cancelled", "second-wave": "proposed"},
 "issues": {}, "prs": {}, "figures": {"open": 4}}
JSON
printf '<!DOCTYPE html><p>FROZEN ARCHIVE TEXT</p>\n' > "$state/history/archive/2026-10-02.html"

# --- Batches: only the unfinished wave's report and time (R1)
run_fr out triage operations --repo example-org/widgets --dir "$state"
require_exit 0 "$out"
batches="$(tr '\n' ' ' < "$state/operations.html")"
queue="$(printf '%s' "$batches" | grep -o '<section class="queue">.*' | sed 's#</section>.*##')"
expect_grep 'second-wave' "$queue" "the live wave's queue report is on Batches"
refuse_grep 'first-wave' "$queue" "the finished wave's queue report is not on Batches"
timesec="$(printf '%s' "$batches" | grep -o '<section class="wave-time">.*' | sed 's#</section>.*##')"
expect_grep 'wave 2' "$timesec" "the live wave's time is on Batches"
refuse_grep 'wave 1' "$timesec" "the finished wave's time is not on Batches"

# --- History: the waves table, the replay data and the archive (R2, R4, R10)
run_fr out triage history render --repo example-org/widgets --dir "$state"
require_exit 0 "$out"
history="$(tr '\n' ' ' < "$state/history.html")"
row="$(printf '%s' "$history" | grep -o '<tr class="wave-row" data-wave="1">.*' | sed 's#</tr>.*##')"
expect_grep 'data-wave="1"' "$row" "the finished wave has a row"
expect_grep '2026-10-01 10:00 UTC' "$row" "the row names its first dispatch"
expect_grep '2h 0m' "$row" "the row holds the wave's wall time"
expect_grep '<td>2</td>' "$row" "the row holds the CI cycles its queue report counted"
refuse_grep 'data-wave="2"' "$history" "the live wave has no row on History"
expect_grep 'cancelled' "$row" "the row says the wave was cancelled"

expect_grep 'href="history/archive/2026-10-02.html"' "$history" "the archive page is linked"
refuse_grep 'FROZEN ARCHIVE TEXT' "$history" "the archive page is not spliced into History"
refuse_grep 'Snapshot timeline' "$history" "the snapshot timeline section is gone"

python3 - "$state/history.html" <<'PY' || fail "the replay data is not as expected"
import json, re, sys
from datetime import datetime

html = open(sys.argv[1], encoding="utf-8").read()
raw = re.search(r'<script type="application/json" id="replay-data">(.*?)</script>', html, re.S).group(1)
assert not set("<>&") & set(raw), "the block holds a raw <, > or &"
data = json.loads(raw)


def ts(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def where(batch_id, moment):
    batch = next(b for b in data["batches"] if b["id"] == batch_id)
    at = ts(moment)
    hit = None
    for column, start, end, exact, pill in batch["spans"]:
        if ts(start) <= at <= ts(end):
            hit = (column, exact, pill)
    return hit


assert data["exact_from"] == "2026-10-03T00:00:00Z", data["exact_from"]
assert data["start"] == "2026-10-01T10:00:00Z", data["start"]
assert [c[0] for c in data["columns"]][:3] == ["proposed", "waiting", "running"]
# before the ledger's start: rebuilt from events (not exact)
assert where("first-wave", "2026-10-01T11:00:00Z") == ("running", False, ""), where("first-wave", "2026-10-01T11:00:00Z")
assert where("first-wave", "2026-10-02T00:00:00Z") == ("done", False, "cancelled")
assert where("second-wave", "2026-10-02T00:00:00Z") is None  # not on the board yet
# after it: read from the ledger (exact)
assert where("second-wave", "2026-10-04T00:00:00Z")[0] == "proposed"
assert where("second-wave", "2026-10-06T00:00:00Z") == ("running", True, "")
assert [s["at"] for s in data["snapshots"]] == ["2026-10-04T09:00:00Z"]
assert "Figure" in data["snapshots"][0]["panel"]
PY
echo "ok: history-page-ux"
