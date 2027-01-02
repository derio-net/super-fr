#!/usr/bin/env bash
# Rows triage-shell-one-frame, triage-shell-offline, triage-shell-source-dates,
# triage-folds-remembered and triage-overview (spec 2026-12-batch-triage-shell R1-R16): the seven
# commands of the installed fr write their pages from one fixture state, and every page has one
# top bar in one form, its source dates by their fixed names, the embedded fonts, nothing that
# loads from the network, and the fold attributes the remembering script keys on. Overview has
# its sections in order, Needs you now grouped by label with "Show all", a row of each kind of
# ref (a batch id, a PR, an issue key), the waves split with their counts; a manifest that does
# not name other-waves gets it after its entries, and the old command names say the new one and
# remove the old files. How the scripts behave in a browser (remembering, marks, ages, the kind
# filter) is unit-tested under node and seen in the browser evidence.
# Facts are fixtures/cancelled-terminal-facts.json (repo example-org/widgets, issues 1-4), here
# given issues 5-12 and one merged PR a tester gate holds (#30); the judgements and the origins
# facts are written here. Nothing reaches a forge or a runner.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

state="$(mktemp -d)"
trap 'rm -rf "$state"' EXIT
scope=(--repo example-org/widgets --dir "$state")

jq '.issues += [range(5; 13) as $n | .issues[0] | .number = $n | .title = "member \($n)"
      | .url = "https://github.com/example-org/widgets/issues/\($n)"]
    | .gated_prs = [{repo: "example-org/widgets", number: 30, title: "pull 30", state: "MERGED",
      is_draft: false, merged_at: "2026-10-04T12:00:00Z", created_at: "2026-10-03T12:00:00Z",
      url: "https://github.com/example-org/widgets/pull/30", head_ref: "fix/elsewhere",
      head_oid: "sha-30", author: "operator", cross_repo: false, files: [],
      checks: {pass: 1, fail: 0, pending: 0}, labels: ["gate:tester"]}]' \
  "$here/fixtures/cancelled-terminal-facts.json" > "$state/facts.json"
cat > "$state/judgements.yaml" <<'YAML'
schema: 14
ranked_at: 2026-10-11
tiers: [{n: 1, title: Now}]
issues:
  "widgets#1": {tier: 1}
  "widgets#2": {tier: 1}
  "widgets#3": {tier: 1}
  "widgets#4": {tier: 1}
  "widgets#5": {tier: 1}
  "widgets#6": {tier: 1}
  "widgets#7": {tier: 1}
  "widgets#8": {tier: 1}
  "widgets#9": {tier: 1}
  "widgets#10": {tier: 1}
  "widgets#11": {tier: 1}
  "widgets#12": {tier: 1}
batches:
  - id: live-one
    title: A batch of the live wave
    ids: ["widgets#2"]
    wave: 2
    events:
      - {kind: dispatch, at: "2026-10-05T10:00:00Z", runner: fake, handle: h2, branch: feat/batch-live-one}
  - id: z-gone
    title: A cancelled batch of a later wave
    ids: ["widgets#5"]
    wave: 3
    events:
      - {kind: cancel, at: "2026-10-06T10:00:00Z", reason: "no longer wanted"}
  - id: held
    title: A batch after a cancelled one
    ids: ["widgets#6"]
    wave: 3
    after: [z-gone]
YAML
cat > "$state/origins-facts.json" <<'JSON'
{"schema": 2, "scope": "example-org/widgets", "since": "2026-09-01",
 "collected_at": "2026-10-11T23:30:00Z",
 "issues": [
  {"key": "widgets#1", "repo": "example-org/widgets", "number": 1, "title": "member 1",
   "url": "https://github.com/example-org/widgets/issues/1",
   "created_at": "2026-09-02T08:00:00Z", "state": "open"}
 ]}
JSON
printf 'schema: 2\nissues: {}\n' > "$state/origins.yaml"

run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
refuse_grep "is now" "$out" "the new name says no other"
run_fr out triage operations "${scope[@]}"; require_exit 0 "$out"
run_fr out triage origins render "${scope[@]}"; require_exit 0 "$out"
run_fr out triage architecture render "${scope[@]}"; require_exit 0 "$out"
run_fr out triage history render "${scope[@]}"; require_exit 0 "$out"

pages=(overview roadmap issues operations origins architecture history)
bar() { grep -o '<div class="topbar">.*</nav></div></div>' "$state/$1.html" | sed 's/ aria-current="page"//'; }
sources() {
  grep -o '<p class="sources">.*</p>' "$state/$1.html" | grep -o '<span class="source">[a-z ]*' \
    | sed 's/<span class="source">//; s/ $//' | tr '\n' ',' | sed 's/,$//'
}
want_sources() {
  case "$1" in
    overview | issues) echo "forge facts,ranking,rendered" ;;
    roadmap) echo "forge facts,chart branch not read,ranking,rendered" ;;
    operations) echo "forge facts,rendered" ;;
    architecture) echo "forge facts,code measured never,definitions none,rendered" ;;
    origins) echo "defect facts,classification never,forge facts,rendered" ;;
    history) echo "forge facts,latest snapshot,rendered" ;;
  esac
}

# triage-shell-one-frame: one bar, the same on every page but for the current link, which
# heads the body before the masthead; the scope first, then the seven links in registry order.
first="$(bar overview)"
for p in "${pages[@]}"; do
  html="$(cat "$state/$p.html")"
  [ "$(grep -c '<div class="topbar">' "$state/$p.html")" -eq 1 ] || fail "$p.html has not one bar"
  [ "$(bar "$p")" = "$first" ] || fail "$p.html's bar differs from overview.html's: $(bar "$p")"
  expect_grep "href=\"$p.html\" aria-current=\"page\"" "$html" "$p.html marks itself current"
  expect_grep "<body data-scope=\"example-org--widgets\" data-page=\"$p\"" "$html" "$p.html's body names its scope and page"
  [ "$(grep -o '<h1>' "$state/$p.html" | wc -l | tr -d ' ')" -eq 1 ] || fail "$p.html has not one h1"
  expect_grep '<footer class="foot">.*<p>Rendered by <code>fr triage [a-z ]+</code>\.</p></footer>' "$html" "$p.html names its command in the footer"
done
expect_grep '<span class="scope">example-org--widgets</span><nav class="pages" aria-label="Triage pages"><a href="overview.html">Overview</a><a href="roadmap.html">Roadmap</a><a href="issues.html">Issues</a><a href="operations.html">Operations</a><a href="origins.html">Origins</a><a href="architecture.html">Architecture</a><a href="history.html">History</a></nav>' \
  "$first" "the bar holds the scope, then every page in registry order"

# triage-shell-source-dates: the names in order, each readable time exact and in UTC.
for p in "${pages[@]}"; do
  [ "$(sources "$p")" = "$(want_sources "$p")" ] || fail "$p.html's sources are '$(sources "$p")'"
  expect_grep '<span class="source">rendered <time datetime="[0-9-]{10}T[0-9:]{8}Z">[0-9-]{10} [0-9:]{5} UTC</time><span class="age"></span></span>' \
    "$(cat "$state/$p.html")" "$p.html's render time is exact, in UTC, with an age to fill"
done
expect_grep '<span class="source">ranking <time datetime="2026-10-11">2026-10-11</time>' "$(cat "$state/issues.html")" "the ranking is a date"
expect_grep '<span class="source">defect facts <time datetime="2026-10-11T23:30:00Z">2026-10-11 23:30 UTC</time>' "$(cat "$state/origins.html")" "Origins dates its own facts"

# triage-shell-offline: the fonts are in the page, and nothing loads from anywhere.
for p in "${pages[@]}"; do
  html="$(cat "$state/$p.html")"
  [ "$(grep -o '@font-face' "$state/$p.html" | wc -l | tr -d ' ')" -eq 5 ] || fail "$p.html has not five font faces"
  [ "$(grep -o 'url(data:font/woff2;base64,' "$state/$p.html" | wc -l | tr -d ' ')" -eq 5 ] || fail "$p.html's fonts are not embedded"
  refuse_grep '<link|@import|<(script|img|iframe|source|video|audio|embed)[^>]* src=|url\((["'"'"']?)(https?:)?//' "$html" "$p.html loads nothing from the network"
  magic="$(grep -o 'url(data:font/woff2;base64,[A-Za-z0-9+/=]*' "$state/$p.html" | head -1 \
    | sed 's/^url(data:font\/woff2;base64,//' | base64 -d 2>/dev/null | head -c 4)"
  [ "$magic" = "wOF2" ] || fail "$p.html's first font is not a WOFF2 file"
done

# triage-folds-remembered: the folds that hold items carry their set, the Time per wave blocks
# are remembered by their wave, and the script that keeps them is on every page.
issues="$(cat "$state/issues.html")"
expect_grep '<details id="backlog-by-tier" class="fold" data-rev="[0-9a-f]{12}" open>' "$issues" "an Issues fold carries its items' set"
expect_grep '<details id="debt" class="fold"><summary>' "$issues" "Debt is remembered but never marked"
expect_grep '<details id="issue-group-unclassified" class="fold" data-rev="[0-9a-f]{12}">' "$(cat "$state/origins.html")" "an origin group carries its items' set"
expect_grep '<details class="wave-time-block" id="wave-time-2" data-remember ' "$(cat "$state/operations.html")" "a Time per wave block is remembered by its wave"
for p in "${pages[@]}"; do
  expect_grep 'fr-triage:" \+ \(\(body && body.getAttribute\("data-scope"\)\)' "$(cat "$state/$p.html")" "$p.html carries the remembering script"
done

# triage-overview: the sections in order, three open and three closed, each with its set.
overview="$(cat "$state/overview.html")"
folds="$(grep -o '<details id="[a-z-]*" class="fold" data-rev="[0-9a-f]*"[ a-z]*><summary><h2>[A-Za-z ]*</h2>' "$state/overview.html" \
  | sed -E 's/<details id="([a-z-]+)" class="fold" data-rev="[0-9a-f]+"( open)?><summary><h2>([A-Za-z ]+)<\/h2>/\1\2 \3/' | tr '\n' ',')"
[ "$folds" = "needs-you-now open Needs you now,waves open Active waves,next-up open Next up,other-waves Other unfinished waves,since-last-report Since last report,batches All batches," ] \
  || fail "Overview's sections are: $folds"
expect_grep '<footer class="foot">.*<p>Rendered by <code>fr triage overview</code>\.</p></footer>' "$overview" "the footer names fr triage overview"
# Needs you now: one group per label, each with its count, its first five rows and the rest behind
# Show all; a row whose ref is a batch id, one whose ref is a PR, one whose ref is an issue key.
unplaced="$(grep -oE '<div class="need-group" data-label="Unplaced issue"><h3>Unplaced issue <span class="count">[0-9]+' "$state/overview.html" | grep -oE '[0-9]+$')"
[ "${unplaced:-0}" -gt 5 ] || fail "the unplaced issues are not one group of more than five: '$unplaced'"
expect_grep "<details id=\"needs-all-unplaced-issue\" class=\"show-all\" data-remember><summary>Show all $unplaced</summary>" "$overview" "the rows past five are behind Show all"
[ "$(grep -o '<details id="needs-all-[a-z-]*"' "$state/overview.html" | wc -l | tr -d ' ')" -eq 1 ] || fail "a group of five or fewer has a Show all"
expect_grep 'data-need="blocked-batch" data-ref="held"' "$overview" "a need names its batch by id"
expect_grep 'data-need="needs-tester" data-ref="example-org/widgets#30"' "$overview" "a need names its PR"
expect_grep 'data-need="unplaced" data-ref="widgets#12"' "$overview" "a need names its issue"
# the waves: wave 2 has a dispatched batch, wave 3 none; each counts its stages and its needs
expect_grep '<details id="waves" class="fold" data-rev="[0-9a-f]+" open><summary><h2>Active waves</h2> <span class="count" data-f-count="waves">1</span></summary><div class="decide waves"><p class="tier-desc kind-counts">Open issues by kind: ' "$overview" "Active waves holds one wave under the open issues of each kind"
expect_grep '<div class="wave" id="wave-panel-2" data-wave="2"><h3>Wave 2 <span class="count" data-f-count="items">1</span></h3><p class="wave-sum">1 in flight</p>' "$overview" "the active wave counts its batches"
expect_grep '<div class="wave" id="wave-panel-3" data-wave="3"><h3>Wave 3 <span class="count" data-f-count="items">2</span></h3><p class="wave-sum">1 waiting, 1 ended without merging .+ 2 need you</p>' "$overview" "the other wave counts its batches and the two that need you: the held one, and the cancelled one whose issue is unplaced again"
other="$(grep -o '<details id="other-waves".*' "$state/overview.html")"
expect_grep 'id="wave-panel-3"' "$other" "the wave with no dispatched batch is an other unfinished wave"
refuse_grep 'id="wave-panel-2"' "$other" "the active wave is not among the others"

# R10: the old names say the new one, do the same, and remove the old files.
for old in backlog render; do
  printf 'stale\n' > "$state/backlog.html"; printf 'stale\n' > "$state/triage.html"
  run_fr out triage "$old" "${scope[@]}"; require_exit 0 "$out"
  expect_grep "fr triage $old is now fr triage overview" "$out" "fr triage $old says the new name"
  [ ! -e "$state/backlog.html" ] && [ ! -e "$state/triage.html" ] || fail "fr triage $old left an old file"
  [ -f "$state/overview.html" ] || fail "fr triage $old wrote no overview.html"
done

# R11: a manifest that names the five sections an older Overview had gets other-waves after them.
mkdir "$state/overview"
printf 'sections: [since, needs, next-up, waves, batches]\n' > "$state/overview/manifest.yaml"
run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
expect_grep "Overview: the manifest does not name other-waves; they are shown after the entries it lists" "$out" "the command says other-waves was added"
order="$(grep -o '<details id="[a-z-]*" class="fold" data-rev' "$state/overview.html" | sed -E 's/<details id="([a-z-]+)".*/\1/' | tr '\n' ',')"
[ "$order" = "since-last-report,needs-you-now,next-up,waves,batches,other-waves," ] || fail "with the old manifest the order is $order"

echo "ok: triage-shell"
