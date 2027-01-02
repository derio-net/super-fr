#!/usr/bin/env bash
# Rows triage-inspect-issue, triage-inspect-content, triage-inspect-keys,
# triage-inspect-phone, triage-filter-bar and triage-interactions-offline (spec
# 2026-12-batch-triage-interactions R1-R15, R20-R22), the files their pages carry: the
# installed fr writes the seven pages from one
# fixture state of two repositories of different names that share an issue number, with a
# withheld title, an unranked issue, a duplicate, a parked issue, an open pull request and a
# published Batches copy. Checked here: which keys are marked, one template per marked key (on
# Issues none: every issue has a row), the records' text, a batch's stage worded as
# the batch's, the link to Issues only where it can open, the kept anchors, the address script
# first on every page, nothing from the network, no template or marker in the published copy,
# the filter bar of Issues, Overview and Origins with the values each item carries and the
# values the bar offers, and equal bytes from a second render. How the scripts behave is
# unit-tested under node and seen in the browser evidence.
# Facts are fixtures/cancelled-terminal-facts.json (repo example-org/widgets, issues 1-4),
# here an org scope with example-org/gears#1 beside them and issues 5-8 and PR 30 added.
# Nothing reaches a forge or a runner.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

state="$(mktemp -d)"
trap 'rm -rf "$state"' EXIT
scope=(--org example-org --dir "$state")
confirm_writer "$state" --org example-org

jq '.scope = "example-org" | .kind = "org" | .repos = ["example-org/widgets", "example-org/gears"]
    | .issues[0].created_at = "2026-09-02T08:00:00Z"
    | .issues += [
        (.issues[0] | .repo = "example-org/gears" | .title = "gears one"
          | .url = "https://github.com/example-org/gears/issues/1"),
        (.issues[0] | .number = 5 | .title = "" | .url = "https://github.com/example-org/widgets/issues/5"),
        (.issues[0] | .number = 6 | .title = "an unranked one" | .body = "an unranked body"
          | .url = "https://github.com/example-org/widgets/issues/6"),
        (.issues[0] | .number = 7 | .title = "a duplicate" | .url = "https://github.com/example-org/widgets/issues/7"),
        (.issues[0] | .number = 8 | .title = "a parked one" | .url = "https://github.com/example-org/widgets/issues/8")]
    | .prs = [{repo: "example-org/widgets", number: 30, title: "pull 30", state: "OPEN",
      is_draft: false, created_at: "2026-10-03T12:00:00Z",
      url: "https://github.com/example-org/widgets/pull/30", head_ref: "fix/thirty",
      head_oid: "sha-30", author: "operator", cross_repo: false, files: [],
      checks: {pass: 1, fail: 0, pending: 0}, merge_state: "CLEAN"}]' \
  "$here/fixtures/cancelled-terminal-facts.json" > "$state/facts.json"
cat > "$state/judgements.yaml" <<'YAML'
schema: 14
ranked_at: 2026-10-11
tiers: [{n: 1, title: Now}, {n: 2, title: Later}]
issues:
  "widgets#1": {tier: 1, kind: defect, severity: high, cx: S, theme: core,
                detail: "see example-org/gears#1 and example-org/widgets#2"}
  "widgets#2": {tier: 1}
  "widgets#3": {tier: 1}
  "widgets#4": {tier: 1}
  "widgets#5": {tier: 1}
  "widgets#7": {tier: 2, duplicate_of: "widgets#2"}
  "widgets#8": {tier: 2, kind: parked}
  "gears#1": {tier: 1}
batches:
  - id: live-one
    title: A batch of the live wave
    ids: ["widgets#1"]
    wave: 2
    events:
      - {kind: dispatch, at: "2026-10-05T10:00:00Z", runner: fake, handle: h2, branch: feat/batch-live-one}
YAML
cat > "$state/origins-facts.json" <<'JSON'
{"schema": 2, "scope": "example-org", "since": "2026-09-01",
 "collected_at": "2026-10-11T23:30:00Z",
 "issues": [
  {"key": "widgets#1", "repo": "example-org/widgets", "number": 1, "title": "member 1",
   "url": "https://github.com/example-org/widgets/issues/1",
   "created_at": "2026-09-02T08:00:00Z", "state": "open"},
  {"key": "widgets#99", "repo": "example-org/widgets", "number": 99, "title": "not collected",
   "url": "https://github.com/example-org/widgets/issues/99",
   "created_at": "2026-09-03T08:00:00Z", "state": "open"}
 ]}
JSON
printf 'schema: 2\nissues: {}\n' > "$state/origins.yaml"
printf 'publish: ["cp", "{board}", "%s/published.html"]\n' "$state" > "$state/scope.yaml"

run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
run_fr out triage batches --publish "${scope[@]}"; require_exit 0 "$out"
run_fr out triage origins render "${scope[@]}"; require_exit 0 "$out"
run_fr out triage architecture render "${scope[@]}"; require_exit 0 "$out"
run_fr out triage history render "${scope[@]}"; require_exit 0 "$out"
pages=(overview roadmap issues batches origins architecture history)

# The keys a page's body marks, in order of first use, each once; the templates after main.
marked() { sed -n '1,/<\/main>/p' "$1" | grep -o ' data-inspect="[^"]*"' | sed 's/.*="//; s/"$//' | awk '!seen[$0]++'; }
templates() { sed -n '/<\/main>/,$p' "$1" | grep -o '<template data-record="[^"]*">' | sed 's/.*="//; s/">$//'; }
record() { grep -o "<template data-record=\"$2\">.*" "$1" | sed 's/<\/template>.*//'; }

for p in "${pages[@]}"; do
  html="$(cat "$state/$p.html")"
  # the address script is the first script of every page, before the page's own
  first="$(grep -o '<script>.*' "$state/$p.html" | head -1)"
  [ "$first" = "<script>" ] && first="$(grep -A1 -m1 '<script>' "$state/$p.html" | tail -1)"
  [ "$first" = "var frDom = {" ] || fail "$p.html's first script is not the address script: $first"
  refuse_grep '<link|@import|<(script|img|iframe|source|video|audio|embed)[^>]* src=|url\((["'"'"']?)(https?:)?//' "$html" "$p.html loads nothing from the network"
  [ "$(sed -n '1,/<\/main>/p' "$state/$p.html" | grep -c '<template')" -eq 0 ] || fail "$p.html has a template inside main"
  [ "$(templates "$state/$p.html" | sort | uniq -d)" = "" ] || fail "$p.html has a key's template twice"
  refuse_grep '/pull/[0-9]+"[^>]* data-inspect=' "$html" "$p.html: a link to a pull request is never a marked key"
done

# triage-inspect-issue: Overview embeds one template per key its body marks, in order of first
# use; Issues one per issue of the facts that has no row (none: every issue has one, spec
# 2027-01-batch-issue-filters R2), its rows carrying their own records.
overview="$(cat "$state/overview.html")"
[ -n "$(marked "$state/overview.html")" ] || fail "Overview marks no key"
[ "$(templates "$state/overview.html")" = "$(marked "$state/overview.html")" ] \
  || fail "Overview's templates are not its marked keys in order: $(templates "$state/overview.html" | tr '\n' ' ')"
issues="$(cat "$state/issues.html")"
rows="$(grep -o '<details class="row" data-key="[^"]*"' "$state/issues.html" | sed 's/.*="//; s/"$//')"
facts_keys="$(jq -r '.issues[] | "\(.repo | split("/")[1])#\(.number)"' "$state/facts.json")"
want="$(grep -vxF -f <(printf '%s\n' "$rows") <<< "$facts_keys" || true)"
[ "$(templates "$state/issues.html")" = "$want" ] \
  || fail "Issues' templates are '$(templates "$state/issues.html" | tr '\n' ' ')', not the issues with no row '$(tr '\n' ' ' <<< "$want")'"
expect_grep '<a class="num" href="https://github.com/example-org/widgets/issues/1" rel="noopener noreferrer" data-inspect="widgets#1">widgets#1</a>' "$issues" "a row's number is a marked link to the forge"
expect_grep '<details class="row" data-key="widgets#30"[^>]* data-inspect="widgets#30" data-item="widgets#30"' "$issues" "an open pull request's row carries its own marker"
expect_grep '<dt>Merge state</dt><dd><span class="badge merge">CLEAN</span></dd>' "$issues" "the pull request's record shows what its row shows"

# two repositories, one number: each reference keeps its own repository
r1="$(record "$state/overview.html" 'widgets#1')"
expect_grep 'href="https://github.com/example-org/gears/issues/1" rel="noopener noreferrer" data-inspect="gears#1">example-org/gears#1</a>' "$r1" "gears#1 links and marks gears"
expect_grep 'href="https://github.com/example-org/widgets/issues/2" rel="noopener noreferrer" data-inspect="widgets#2">example-org/widgets#2</a>' "$r1" "widgets#2 links and marks widgets"
[ -n "$(record "$state/overview.html" 'gears#1')" ] || fail "gears#1, marked on Overview, has no template"

# triage-inspect-content: the ranking's values, the batch's stage as the batch's, the sources
expect_grep '<dt>Stage</dt><dd>backlog</dd><dt>Tier</dt><dd>1</dd><dt>Kind</dt><dd>defect</dd><dt>Severity</dt><dd>high</dd><dt>Size</dt><dd>S</dd><dt>Theme</dt><dd>core</dd>' "$r1" "a ranked issue shows the ranking's values"
expect_grep '<li>Batch <a href="overview.html#batch-live-one">live-one</a> · wave 2 · the batch is dispatched</li>' "$r1" "a batch's stage is the batch's"
expect_grep 'Read from the forge facts of 2026-10-12 00:00 UTC and the ranking of 2026-10-11\.' "$r1" "the record names its sources and their times"
expect_grep '<a href="issues.html#inspect=widgets%231">Open on the Issues page</a>' "$r1" "a record links the same issue on Issues"
refuse_grep 'Open on the Issues page' "$issues" "Issues links nowhere but itself"
expect_grep '<h2 class="record-title"><span class="quiet">title withheld</span></h2>' "$(record "$state/overview.html" 'widgets#5')" "a withheld title stays withheld"
withheld="$(grep -o '<details class="row" data-key="widgets#5".*' "$state/issues.html" | sed 's/<\/details>.*//')"
expect_grep '<span class="title"><span class="quiet">title withheld</span></span>' "$withheld" "and its row's title, which the inspector's heading is cloned from"
# A row holds its record without the heading its summary shows and the source line the page
# holds once, after main, for the inspector to build back.
refuse_grep 'record-head|record-src' "$(sed -n '/<main/,/<\/main>/p' "$state/issues.html")" "a row holds no heading and no source line"
expect_grep '<div class="detail record" data-src="forge facts\+ranking">' "$issues" "a ranked row's record names its source line"
expect_grep '<template data-record-src="forge facts\+ranking"><p class="record-src">Read from the forge facts of 2026-10-12 00:00 UTC and the ranking of 2026-10-11\.</p></template>' "$issues" "which the page holds once"
expect_grep '<template data-record-src="forge facts"><p class="record-src">Read from the forge facts of 2026-10-12 00:00 UTC\.</p></template>' "$issues" "as it holds the facts' alone"
unranked="$(grep -o '<details class="row" data-key="widgets#6".*' "$state/issues.html" | sed 's/<\/details>.*//')"
expect_grep '<div class="body">an unranked body</div>' "$unranked" "an unranked issue shows its excerpt"
refuse_grep '<dt>Tier</dt>|ranking of' "$unranked" "an unranked issue holds nothing the ranking does not"
original="$(grep -o '<details class="row" data-key="widgets#2".*' "$state/issues.html" | sed 's/<\/details>.*//')"
expect_grep '<ul class="dupes"><li><a href="https://github.com/example-org/widgets/issues/7" rel="noopener noreferrer" data-inspect="widgets#7">widgets#7</a> a duplicate' "$original" "an original lists its duplicate"
parked="$(grep -o '<details class="row" data-key="widgets#8".*' "$state/issues.html" | sed 's/<\/summary>.*//')"
expect_grep 'data-list="parked"' "$parked" "a parked issue is a row of the Parked group"
expect_grep 'data-inspect="widgets#8">widgets#8</a><span class="title">a parked one' "$parked" "a parked issue is a marked key"
origins="$(cat "$state/origins.html")"
expect_grep '<td><a href="https://github.com/example-org/widgets/issues/1" rel="noopener noreferrer" data-inspect="widgets#1">widgets#1</a></td>' "$origins" "an Origins row's key is marked"
expect_grep 'Read from the defect facts of 2026-10-11 23:30 UTC\.' "$(record "$state/origins.html" 'widgets#1')" "an Origins record names the defect facts"
expect_grep 'issues.html#inspect=widgets%231' "$(record "$state/origins.html" 'widgets#1')" "Origins links an issue the forge facts hold to Issues"
refuse_grep 'Open on the Issues page' "$(record "$state/origins.html" 'widgets#99')" "and not one they lack"
expect_grep 'data-inspect="widgets#1"' "$(cat "$state/batches.html")" "a Batches member is a marked key"

# existing anchors are kept: a batch card, a wave block, the links to them
expect_grep '<details class="batch" data-batch="live-one" id="batch-live-one"' "$overview" "the batch card keeps its anchor"
expect_grep 'id="wave-panel-2"' "$overview" "the wave block keeps its anchor"
expect_grep 'href="overview.html#batch-live-one"' "$overview" "links to the card are kept"

# triage-filter-bar: one bar on Overview and Origins, one per side on Issues (spec
# 2027-01-batch-issue-filters R1), hidden until its script shows it, before the first section it
# acts on and outside every fold; none on the other pages.
for p in issues overview origins; do
  want=1; [ "$p" = issues ] && want=2
  [ "$(grep -o '<div class="fbar"' "$state/$p.html" | wc -l | tr -d ' ')" = "$want" ] || fail "$p.html has not $want filter bars"
  expect_grep '<div class="fbar" role="search" aria-label="Filter the [a-z ]+" data-noun="[a-z ]+"( data-side="[a-z]+" data-store="[a-z:]*")? hidden>' "$(cat "$state/$p.html")" "$p.html's bar is hidden until its script runs"
done
for p in batches architecture history; do
  refuse_grep 'class="fbar"' "$(cat "$state/$p.html")" "$p.html has no filter bar"
done
before_bar() { sed -n '/<div class="fbar"/q;p' "$1" | tr -d '\n'; }
expect_grep '<details id="possible-duplicates"' "$(before_bar "$state/issues.html")" "Issues' bar comes after the duplicates"
refuse_grep 'id="backlog-by-tier"' "$(before_bar "$state/issues.html")" "and before the backlog"
refuse_grep 'id="waves"' "$(before_bar "$state/overview.html")" "Overview's bar comes before Active waves"
refuse_grep 'id="issue-table"' "$(before_bar "$state/origins.html")" "Origins' bar comes before Every issue"
opened="$(before_bar "$state/issues.html" | grep -o '<details' | wc -l | tr -d ' ')"
closed="$(before_bar "$state/issues.html" | grep -o '</details>' | wc -l | tr -d ' ')"
[ "$opened" = "$closed" ] || fail "Issues' bar is inside a fold ($opened open, $closed closed)"
# the values each item carries
expect_grep 'data-key="widgets#1"[^>]* data-item="widgets#1" data-search="[^"]*" data-f-state="not-done" data-f-stage="backlog" data-f-tier="1" data-f-size="S" data-f-severity="high" data-f-theme="core" data-f-kind="defect" data-f-parked="no" data-f-duplicates="[a-z ]+" data-f-debt="none" data-f-verified="no" data-f-repo="example-org/widgets"' "$issues" "a ranked row carries its values"
expect_grep 'data-key="widgets#6"[^>]* data-f-tier="unranked" data-f-size="not-set" data-f-severity="not-set" data-f-theme="not-set" data-f-kind="not-set" [^>]*data-f-verified="no"' "$issues" "an unranked row carries not set"
expect_grep 'data-item="widgets#30" data-search="example-org/widgets 30 pull 30" data-f-ci="pass" data-f-conflicts="no" data-f-repo="example-org/widgets">' "$issues" "a pull request row carries its CI, conflicts and repo, and no issue value"
expect_grep '<details class="batch" data-batch="live-one" id="batch-live-one" data-item="live-one" data-search="[^"]*" data-f-kind="defect" data-f-stage="dispatched">' "$overview" "a batch card carries its kinds and stage"
expect_grep '<tr data-batch="live-one" data-item="live-one" data-search="[^"]*" data-f-kind="defect" data-f-stage="dispatched">' "$overview" "and so does its wave row"
expect_grep 'id="origin-widgets#1" data-item="widgets#1" data-search="[^"]*" data-f-state="open" data-f-category="unclassified">' "$origins" "an Origins row carries its state and category"
# the values the bar offers are the ones the page holds, with their names
expect_grep '<li data-dim="tier" data-name="Tier"><ul><li data-value="unranked" data-held>unranked</li><li data-value="1" data-held>Tier 1 · Now</li><li data-value="2" data-held>Tier 2 · Later</li>' "$issues" "Issues' tiers, each named"
expect_grep '<li data-view data-f-stage="pr-ready pr-draft in-progress">In flight</li>' "$issues" "Issues' built-in views"
expect_grep '<option value="priority">priority</option><option value="cheap">cheapest first</option><option value="oldest">oldest</option><option value="number">number</option>' "$issues" "Issues keeps its four sort orders, the first of its six"
expect_grep '<li data-dim="kind" data-name="Issue kind"><ul><li data-value="defect" data-held>defect</li><li data-value="feature">feature</li>' "$overview" "Overview's kinds"
expect_grep '<li data-dim="state" data-name="State"><ul><li data-value="open" data-held>open</li><li data-value="closed">closed</li></ul></li>' "$origins" "Origins' states"
expect_grep '<p class="tier-desc kind-counts">Open issues by kind: ' "$overview" "the open issues of each kind stay readable"
refuse_grep 'closing-order|stage-filter|data-state-filter|data-filter=' "$overview$issues$origins" "the four older filters are gone"

# triage-interactions-offline: the published Batches copy carries no inspector content
[ -f "$state/published.html" ] || fail "the publish command wrote no copy"
published="$(cat "$state/published.html")"
refuse_grep '<template|data-inspect=' "$published" "the published copy has no template and no marker"
expect_grep '<a href="https://github.com/example-org/widgets/issues/1" rel="noopener noreferrer">member 1</a>' "$published" "its keys stay links to the forge"

# the same inputs give the same bytes (but for the render time the masthead states)
norender() { sed 's/<span class="source">rendered <time[^>]*>[^<]*<\/time>//' "$1"; }
for p in issues origins; do cp "$state/$p.html" "$state/$p.first"; done
run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
run_fr out triage origins render "${scope[@]}"; require_exit 0 "$out"
for p in issues origins; do
  cmp -s <(norender "$state/$p.first") <(norender "$state/$p.html") || fail "a second render of $p.html differs"
done

echo "ok: triage-interactions"
