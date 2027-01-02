#!/usr/bin/env bash
# Rows triage-operations-flow, -owner, -ci, -gates, -summaries, -everywhere, -safe,
# -inspect-batch, -links and -published (spec 2027-01-batch-wave-operations R1-R25): the installed
# fr writes Operations from the
# fixture state of fixtures/triage-operations.py (two repositories; wave 7 live with a question
# open, CI running while the queue entry waits, a red PR, an entry in a train, a gate before the
# merge, a batch with two issues a session works on, a session gone and one that cannot be read, a
# draft the queue holds and a batch after another; wave 6 with only gates left, a closed-out batch
# whose gate is open and a pass label not counted; wave 5 finished; a merged PR a gate holds that is
# no batch's; a log of repeated lines). Checked: each row's stage, party and time, the order and the
# counts, PR CI apart from queue CI, the gates, the folded sections, the forwarding page, both old
# commands, each batch's record with its four tabs and the links that open it, nothing loaded from
# the network, the same bytes from a second render, and a published copy, still called
# batches.html, that holds none of the session values of the fixture. How the scripts behave in a
# browser is unit-tested under node and seen in the browser evidence. A stub `gh` answers nothing,
# so no read reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
state="$work/state"
mkdir -p "$work/bin"
printf '#!/bin/sh\necho "gh: no forge in this scenario" >&2\nexit 1\n' > "$work/bin/gh"
chmod +x "$work/bin/gh"
export PATH="$work/bin:$PATH"
scope=(--org example-org --dir "$state")

"$(candidate_python)" "$here/fixtures/triage-operations.py" "$state" >/dev/null \
  || fail "the fixture state"
printf 'stale\n' > "$state/board.html"
printf 'an older fr wrote this\n' > "$state/batches.html"
# The command copies the board and notes the name it was handed.
cat > "$state/scope.yaml" <<EOF
publish: ["sh", "-c", 'cp "\$1" "\$2/published.html"; basename "\$1" > "\$2/published-name"', "sh", "{board}", "$state"]
EOF

# --- the new name, the forwarding page, the old commands (R1, R2) -----------------------------
run_fr out triage operations --publish "${scope[@]}"; require_exit 0 "$out"
refuse_grep "is now" "$out" "the new name says no other"
[ ! -e "$state/board.html" ] || fail "board.html is still there"
forward="$(cat "$state/batches.html")"
expect_grep 'location\.replace\("operations\.html" \+ location\.hash\)' "$forward" \
  "batches.html forwards with the part after #"
expect_grep '<a href="operations\.html">Operations</a>' "$forward" "and links plainly with scripts off"
page="$(tr '\n' ' ' < "$state/operations.html")"
refuse_grep 'href="batches\.html"' "$page" "no page links the forwarding page"
for old in batches board; do
  run_fr said triage "$old" "${scope[@]}"; require_exit 0 "$said"
  expect_grep "fr triage $old is now fr triage operations" "$said" "fr triage $old says the new name"
  expect_grep "operations\.html" "$said" "and writes Operations"
done
page="$(tr '\n' ' ' < "$state/operations.html")"

text() { sed -E 's/<[^>]+>/ /g; s/&lt;/</g; s/&gt;/>/g; s/&quot;/"/g; s/&amp;/\&/g; s/ +/ /g'; }
row() { printf '%s' "$page" | grep -o "<tr data-batch=\"$1\">.*" | sed 's#</tr>.*##'; }
fold() { printf '%s' "$page" | grep -o "<details id=\"$1\" class=\"fold\"[^>]*><summary>.*" \
  | sed 's#</summary>.*##'; }

# --- Flow, then the Kanban (R3-R5) -------------------------------------------------------------
flow_at="$(printf '%s' "$page" | grep -bo '<section class="view" id="flow"><h2>Flow</h2>' | cut -d: -f1)"
kanban_at="$(printf '%s' "$page" | grep -bo '<section class="view" id="kanban"><h2>Kanban</h2>' | cut -d: -f1)"
[ -n "$flow_at" ] && [ -n "$kanban_at" ] && [ "$flow_at" -lt "$kanban_at" ] \
  || fail "Flow and then the Kanban, each with its heading"
expect_grep '<div class="views" id="views"[^>]* hidden>' "$page" "the view control waits for its script"
waves="$(printf '%s' "$page" | grep -o '<details id="flow-wave-[^"]*" class="fold"[^>]*>' | tr '\n' ' ')"
expect_grep '^<details id="flow-wave-7" class="fold" data-rev="[0-9a-f]+" open> <details id="flow-wave-6" class="fold" data-rev="[0-9a-f]+"> $' \
  "$waves" "the live wave first and open, the wave with only gates left after it and closed"
expect_grep '1 finished wave: <a href="history\.html">History</a>' "$page" "the finished wave is one line"
expect_grep '10 in flight, 1 waiting · 4 wait for you' "$(fold flow-wave-7 | text)" "wave 7 counts its batches"
expect_grep '3 merged · 3 wait for you' "$(fold flow-wave-6 | text)" "wave 6 counts its batches"

# --- rows: stage, party, time (R7, R8, R10-R12, R19) ---------------------------------------------
first="$(printf '%s' "$page" | grep -o '<tr data-batch="[^"]*">' | head -1)"
[ "$first" = '<tr data-batch="w7-question">' ] || fail "the longest wait for you comes first: $first"
r="$(row w7-question | text)"
expect_grep 'Build: implement-phase' "$r" "a question's row names the run's step"
expect_grep 'waits for your answer \(question\)' "$r" "the record's fact in its own words"
expect_grep ' you [0-9]+d [0-9]+h, last seen 2026-12-30 12:30 UTC $' "$r" \
  "you, since the wait started, with when its unread session was last seen"
r="$(row w7-unread | text)"
expect_grep 'step not read' "$r" "an unread step marks nothing passed"
expect_grep ' not known unknown $' "$r" "a session that could not be read is not known, its time unknown"
r="$(row w7-gone | text)"
expect_grep 'session gone' "$r" "a gone session is said"
expect_grep ' the driver unknown $' "$r" "the driver picks a gone session up"
r="$(row w7-two | text)"
[ "$(row w7-two | grep -o '<span class="pill">' | wc -l | tr -d ' ')" = 2 ] \
  || fail "a batch with two issues names both with their stage"
expect_grep ' the agent ' "$r" "a working session is the agent's"
r="$(row w7-red)"
expect_grep '<span class="sr">PR CI: failed</span>' "$r" "a red PR marks PR CI failed"
refuse_grep '<span class="sr">Queue: failed</span>' "$r" "and its own red head does not fail the queue"
refuse_grep 'the merge queue' "$(row w7-red | text)" "a red PR is never the merge queue's"
# Overview lists its failing CI under Needs you now, so its row waits for you (R10)
expect_grep ' you unknown $' "$(row w7-red | text)" "a batch Overview lists waits for you"

# --- PR CI apart from queue CI (R9) ----------------------------------------------------------------
r="$(row w7-ci)"
expect_grep '<li class="pr-ci">PR CI <a href="https://github\.com/example-org/widgets/pull/102/checks"[^>]*>#102</a>: 3 passed, 0 failed, 2 running</li>' \
  "$r" "PR CI names the PR, its counts and links its checks"
expect_grep '<li class="queue-ci">queue CI: waiting: CI running</li>' "$r" "queue CI is its own entry"
expect_grep 'CI, then you · reviewer' "$(printf '%s' "$r" | text)" "CI runs before the reviewer's turn"
r="$(row w7-train)"
expect_grep 'Queue: in train 999999999999 slot 1' "$(printf '%s' "$r" | text)" "an entry in a train is at Queue"
# no forge answers here, so whether its approved-fr label counts was not read: the reviewer's
expect_grep ' you · reviewer unknown $' "$(printf '%s' "$r" | text)" "an unread approval is the reviewer's"
# a draft the queue holds as waiting: not delivered, so not the queue's to merge (p2-r20); its
# session is gone, so the driver's
expect_grep ' the driver unknown $' "$(row w7-queued | text)" "an undelivered draft is not the queue's"
expect_grep 'other batches: w7-ci ≥0m $' "$(row w7-after | text)" "a batch after an unfinished one waits for it, by name"
expect_grep 'href="https://github\.com/example-org/widgets/commit/(c0ffee){6}c0ff/checks"' "$r" \
  "queue CI links the combination's checks"
expect_grep 'the results of a queue build are not on this page' "$r" "and says its results are elsewhere"

# --- gates (R13) -------------------------------------------------------------------------------------
expect_grep 'gate:ops-pre · you · devops (.* )?you · devops ' "$(row w7-pre | text)" \
  "a gate before the merge is named with who passes it"
r="$(row w6-closed | text)"
expect_grep 'gate:ops-post@prod · you · devops gate:tester@prod · you · tester' "$r" \
  "a closed-out batch whose gate is open stays a row, each environment apart"
expect_grep 'gate:tester · you · tester · its pass label was not counted' "$(row w6-uncounted | text)" \
  "a pass label not counted is never shown as passed"
loose="$(printf '%s' "$page" | grep -o '<details id="flow-gated".*' | sed 's#</details>.*##')"
expect_grep '<span class="count">1</span>' "$loose" "one merged PR a gate holds is no batch's"
expect_grep 'example-org/gadgets#300' "$loose" "it is #300"
refuse_grep '#20[0-9]' "$loose" "a batch's PR is never in it"

# --- the sections in one line each (R14, R15) ----------------------------------------------------------
q="$(fold queue)"
refuse_grep ' open>' "$q" "the queue starts closed"
expect_grep '1 in train' "$(printf '%s' "$q" | text)" "its line counts its entries by state"
a="$(fold activity | text)"
expect_grep 'Activity 33 lines: 4 whole, 3 folded' "$a" "the log folds its routine lines"
activity="$(printf '%s' "$page" | grep -o '<details id="activity".*' | sed 's#</details>.*##')"
expect_grep '<li class="folded">collect: 10 lines, ' "$activity" "a routine kind is one line with its number"
expect_grep 'refusal the driver refused: &lt;b&gt;a reason&lt;/b&gt;' "$activity" "a refusal is whole, escaped"
expect_grep 'fold-line">[0-9]+ waves?<' "$(fold wave-time)" "Time per wave is one closed line"

# --- safe: nothing from the network, nothing from the facts in a script (R24) ------------------------
refuse_grep '<(script|link|img|iframe)[^>]+(src|href)="https?:' "$page" "nothing loads from the network"
refuse_grep '<script>[^<]*a reason' "$page" "no log text reaches a script"

# --- the same inputs give the same bytes, the page's and the copy's (R24) -------------------------------
# The render time is an input too, and every stamp and age of the page comes from it, so the two
# renders are given one: whatever differs is then a difference of the render itself.
at="$(date -u +%Y-%m-%dT%H:%M:%S+00:00)"
render() {
  "$(candidate_python)" - "$state" "$at" "$1" <<'PY' || fail "the $1 render at $at"
import shutil
import sys
from datetime import datetime
from pathlib import Path

import fr.cli  # noqa: F401 - the command modules load in the CLI's order
from fr.commands.triage_kanban_cmd import write_board
from fr.triage.model import Scope

state, at, name = Path(sys.argv[1]), datetime.fromisoformat(sys.argv[2]), sys.argv[3]
scope = Scope(kind="org", target="example-org")
args = ["--org", "example-org", "--dir", str(state)]
written = write_board(scope, state, scope_args=args, now=at)
shutil.copy(written.path, state.parent / f"{name}.html")
(state.parent / f"{name}-copy.html").write_text(written.copy(), encoding="utf-8")
PY
}
render first
render second
for html in "" -copy; do
  cmp "$work/first$html.html" "$work/second$html.html" \
    || fail "a second render of the same state wrote other bytes"
done

# --- batches in the inspector (R4, R16-R19) ----------------------------------------------------------
template() { printf '%s' "$page" | grep -o "<template data-record=\"batch:$1\">.*" | sed 's#</template>.*##'; }
t="$(template w7-question)"
tabs="$(printf '%s' "$t" | grep -o '<section data-tab="[a-z]*" data-label="[A-Za-z]*">' | tr '\n' ' ')"
[ "$tabs" = '<section data-tab="summary" data-label="Summary"> <section data-tab="session" data-label="Session"> <section data-tab="ci" data-label="CI"> <section data-tab="timeline" data-label="Timeline"> ' ] \
  || fail "a batch's record has the four tabs: $tabs"
expect_grep '<dt>Read it at</dt><dd>tab “queue / w7-question”</dd>' "$t" "Session names the tab a person reads"
expect_grep '<dt>Reach it</dt><dd><code class="cmd">hc attach t1</code></dd>' "$t" "and the command that reaches it"
expect_grep 'Read from the forge facts of [^<]* and the activity record of ' "$t" "Summary names its sources"
refuse_grep 'Whose move' "$t" "the CI tab has no second answer to whom it waits for"
expect_grep '<dt>Next action</dt><dd>PR #103 CI failing at [0-9a-f]+: 1 failing check\(s\)</dd>' \
  "$(template w7-red)" "and its next action is what Overview lists"
expect_grep '<dt>Next action</dt><dd>waits for w7-ci \(it is pr-open\)</dd>' "$(template w7-after)" \
  "a batch after another says what it waits for"
expect_grep '<dt>Next action</dt><dd>nothing for you to do: the driver acts next</dd>' \
  "$(template w7-queued)" "beside the driver no next action asks the reader to act"
expect_grep '<dt>Status</dt><dd>not read</dd>.*No session read\.' "$(template w7-unread)" \
  "a session that could not be read says so"
expect_grep 'Not dispatched: no session yet\.' "$(template w7-after)" "a batch not started has no session"
expect_grep '<a class="name" href="#card-w7-question" data-inspect="batch:w7-question">' "$page" \
  "a batch's name in Flow opens it and links its card"
expect_grep '<a class="card-inspect" href="#card-w7-question" data-inspect="batch:w7-question" hidden>' \
  "$page" "its card has a link to it, shown by the page's script"
expect_grep 'Batch <a href="overview\.html#batch-w7-two" data-inspect="batch:w7-two">' "$page" \
  "the batch an issue's record names opens in the inspector too"
expect_grep 'id="card-w7-question"' "$page" "an old link to a card still has its card"

# --- the published copy holds nothing observed from a session (R20) ---------------------------------------
[ "$(cat "$state/published-name")" = "batches.html" ] || fail "the command is handed batches.html"
published="$(tr '\n' ' ' < "$state/published.html")"
expect_grep '<section class="view" id="flow"><h2>Flow</h2>' "$published" "the copy holds Flow"
expect_grep '<section class="view" id="kanban">' "$published" "and the Kanban"
for planted in 'queue / w7-question' 'hc attach t1' 'waits for your answer' 'session gone' \
  'a reason' 'id="activity"' 'id="wave-time"' 'class="pill status-' \
  'class="jump"' 'class="dwell"' 'data-inspect="' '<template' 'last seen'; do
  refuse_grep "$planted" "$published" "the copy holds no $planted"
done
summaries="$(printf '%s\n' "$published" | awk '{ gsub(/<details class="card/, "\n&"); print }' \
  | grep '^<details class="card' | sed 's#</summary>.*##')"
[ "$(printf '%s\n' "$summaries" | grep -c 'id="card-')" -ge 10 ] || fail "each card's summary"
refuse_grep 'class="pill wait-' "$summaries" "a batch's card names no party a session could tell"
expect_grep 'data-gated-pr="example-org/gadgets#300"' "$published" \
  "a merged PR a gate holds keeps its lane and its person"
expect_grep '<td class="party" data-label="waits for">not shown</td>' "$published" \
  "a party only a session could tell is not shown"
expect_grep 'gate:ops-post@prod · you · devops' "$published" "the gates stay"
expect_grep 'PR CI <a href="https://github\.com/example-org/widgets/pull/102/checks"' "$published" \
  "PR CI and the forge's links stay"
expect_grep 'Queue: in train 999999999999 slot 1' "$published" "the queue's state stays"
# A PR whose run is at a step, a blocked, a gone and an unread session: no status, no party and
# no command that a session could tell, and no link to a page that is not published.
for said in 'batch focus' 'the session' 'session running' 'Whose move' '>Command</dt>' \
  'held by the' 'href="history\.html"'; do
  refuse_grep "$said" "$published" "the copy says no $said"
done
expect_grep 'Not ready: not delivered: run r7 is at implement-phase' "$published" \
  "a PR at a step keeps its verdict from git"
seen="$(perl -0pe 's/<(script|style)\b.*?<\/\1>/ /gs; s/<[^>]+>/ /g; s/\s+/ /g' \
  "$state/published.html" | sed -e 's/its session is gone//g' -e 's/its session cannot be read//g')"
refuse_grep '\b([Ss]ession|[Ff]ocus|hc|[Tt]ab|[Ww]orker)s?\b' "$seen" \
  "the copy's text holds no session word but the issue titles that name one"

echo "ok: triage-operations"
