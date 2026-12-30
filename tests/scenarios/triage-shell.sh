#!/usr/bin/env bash
# Rows triage-shell-one-frame, triage-shell-offline, triage-shell-source-dates and
# triage-folds-remembered (spec 2026-12-batch-triage-shell R1-R9): the six commands of the
# installed fr write their pages from one fixture state, and every page has one top bar in one
# form, its source dates by their fixed names, the embedded fonts, nothing that loads from the
# network, and the fold attributes the remembering script keys on. How the scripts behave in a
# browser (remembering, marks, ages) is unit-tested under node and seen in the browser evidence.
# Facts are fixtures/cancelled-terminal-facts.json (repo example-org/widgets, issues 1-4); the
# judgements and the origins facts are written here. Nothing reaches a forge or a runner.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

state="$(mktemp -d)"
trap 'rm -rf "$state"' EXIT
scope=(--repo example-org/widgets --dir "$state")

cp "$here/fixtures/cancelled-terminal-facts.json" "$state/facts.json"
cat > "$state/judgements.yaml" <<'YAML'
schema: 14
ranked_at: 2026-10-11
tiers: [{n: 1, title: Now}]
issues:
  "widgets#1": {tier: 1}
  "widgets#2": {tier: 1}
  "widgets#3": {tier: 1}
  "widgets#4": {tier: 1}
batches:
  - id: live-one
    title: A batch of the live wave
    ids: ["widgets#2"]
    wave: 2
    events:
      - {kind: dispatch, at: "2026-10-05T10:00:00Z", runner: fake, handle: h2, branch: feat/batch-live-one}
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

run_fr out triage backlog "${scope[@]}"; require_exit 0 "$out"
run_fr out triage batches "${scope[@]}"; require_exit 0 "$out"
run_fr out triage origins render "${scope[@]}"; require_exit 0 "$out"
run_fr out triage architecture render "${scope[@]}"; require_exit 0 "$out"
run_fr out triage history render "${scope[@]}"; require_exit 0 "$out"

pages=(backlog issues batches origins architecture history)
bar() { grep -o '<div class="topbar">.*</nav></div></div>' "$state/$1.html" | sed 's/ aria-current="page"//'; }
sources() {
  grep -o '<p class="sources">.*</p>' "$state/$1.html" | grep -o '<span class="source">[a-z ]*' \
    | sed 's/<span class="source">//; s/ $//' | tr '\n' ',' | sed 's/,$//'
}
want_sources() {
  case "$1" in
    backlog | issues) echo "forge facts,ranking,rendered" ;;
    batches | architecture) echo "forge facts,rendered" ;;
    origins) echo "defect facts,rendered" ;;
    history) echo "forge facts,latest snapshot,rendered" ;;
  esac
}

# triage-shell-one-frame: one bar, the same on every page but for the current link, which
# heads the body before the masthead; the scope first, then the six links in registry order.
first="$(bar backlog)"
for p in "${pages[@]}"; do
  html="$(cat "$state/$p.html")"
  [ "$(grep -c '<div class="topbar">' "$state/$p.html")" -eq 1 ] || fail "$p.html has not one bar"
  [ "$(bar "$p")" = "$first" ] || fail "$p.html's bar differs from backlog.html's: $(bar "$p")"
  expect_grep "href=\"$p.html\" aria-current=\"page\"" "$html" "$p.html marks itself current"
  expect_grep "<body data-scope=\"example-org--widgets\" data-page=\"$p\"" "$html" "$p.html's body names its scope and page"
  [ "$(grep -o '<h1>' "$state/$p.html" | wc -l | tr -d ' ')" -eq 1 ] || fail "$p.html has not one h1"
  expect_grep '<footer class="foot">.*<p>Rendered by <code>fr triage [a-z ]+</code>\.</p></footer>' "$html" "$p.html names its command in the footer"
done
expect_grep '<span class="scope">example-org--widgets</span><nav class="pages" aria-label="Triage pages"><a href="backlog.html">Backlog</a><a href="issues.html">Issues</a><a href="batches.html">Batches</a><a href="origins.html">Origins</a><a href="architecture.html">Architecture</a><a href="history.html">History</a></nav>' \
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
expect_grep '<details id="backlog-by-tier" class="fold" data-rev="[0-9a-f]{12}">' "$issues" "an Issues fold carries its items' set"
expect_grep '<details id="debt" class="fold"><summary>' "$issues" "Debt is remembered but never marked"
expect_grep '<details id="issue-group-unclassified" class="fold" data-rev="[0-9a-f]{12}">' "$(cat "$state/origins.html")" "an origin group carries its items' set"
expect_grep '<details class="wave-time-block" id="wave-time-2" data-remember ' "$(cat "$state/batches.html")" "a Time per wave block is remembered by its wave"
for p in "${pages[@]}"; do
  expect_grep 'fr-triage:" \+ \(\(body && body.getAttribute\("data-scope"\)\)' "$(cat "$state/$p.html")" "$p.html carries the remembering script"
done

echo "ok: triage-shell"
