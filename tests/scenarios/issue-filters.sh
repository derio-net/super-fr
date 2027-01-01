#!/usr/bin/env bash
# Rows issue-filters-sides, -list, -not-done, -parked-debt-duplicates, -counts, -links and
# -offline (spec 2027-01-batch-issue-filters R1-R16), the files their page carries: the installed
# fr writes Issues and Overview from fixture state of two repositories with a parked issue with a
# note, one with only a detail and one with neither, an awaiting live issue that is also owed, an
# owed issue, a debt report, a judged and a possible duplicate, a closed and a closed parked
# issue, an unranked one, one an outside author wrote, hostile text, and two open pull requests.
# Checked here: every issue in exactly one row and the group of R2, the values each row carries,
# the reasons, the two sides, the kept ids, the debt links, the note for an old manifest, hostile
# text inert, nothing from the network and equal bytes from a second render. How the scripts
# behave is unit-tested under node and seen in the browser evidence.
# Facts are fixtures/cancelled-terminal-facts.json's first issue, copied. Nothing reaches a forge
# or a runner.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

state="$(mktemp -d)"
trap 'rm -rf "$state"' EXIT
scope=(--org example-org --dir "$state")

W=https://github.com/example-org/widgets
G=https://github.com/example-org/gears
jq --arg w "$W" --arg g "$G" '
  .issues[0] as $t
  | def one($repo; $url; $n; $title): $t | .repo = $repo | .number = $n | .title = $title
      | .url = "\($url)/issues/\($n)" | .created_at = "2026-09-\(10 + $n)T08:00:00Z";
    def w($n; $title): one("example-org/widgets"; $w; $n; $title);
  .scope = "example-org" | .kind = "org" | .repos = ["example-org/widgets", "example-org/gears"]
  | .issues = [
      w(1; "ranked <b>one</b>"),
      w(2; "parked with a note"), w(3; "parked with a detail"), w(4; "parked with nothing"),
      (w(5; "awaiting its walk") | .labels = ["fr:awaiting-live", "fr:owed"]),
      (w(6; "owed a walk") | .labels = ["fr:owed"]),
      (w(7; "Technical debt") | .author = "github-actions[bot]"
        | .body = "<!-- fr-technical-debt -->\n\n## Technical debt\n"),
      w(8; "a judged duplicate"),
      w(9; "deliver gate refuses the plan"), w(10; "deliver gate refuses the plan again"),
      (w(11; "closed and done") | .state = "closed"),
      (w(12; "closed and parked") | .state = "closed"),
      (w(13; "") | .author = "stranger" | .author_association = "NONE"),
      one("example-org/gears"; $g; 1; "gears ranked"),
      one("example-org/gears"; $g; 2; "gears unranked")]
  | .prs = [
      {repo: "example-org/widgets", number: 30, title: "pull <i>thirty</i>", state: "OPEN",
       is_draft: false, created_at: "2026-10-03T12:00:00Z", url: "\($w)/pull/30",
       head_ref: "fix/thirty", head_oid: "sha-30", author: "operator", cross_repo: false,
       files: [], checks: {pass: 1, fail: 0, pending: 0}, merge_state: "CLEAN"},
      {repo: "example-org/gears", number: 31, title: "pull thirty-one", state: "OPEN",
       is_draft: false, created_at: "2026-10-01T12:00:00Z", url: "\($g)/pull/31",
       head_ref: "fix/thirty-one", head_oid: "sha-31", author: "operator", cross_repo: false,
       files: [], checks: {pass: 0, fail: 1, pending: 0}, merge_state: "DIRTY",
       mergeable: "CONFLICTING"}]' \
  "$here/fixtures/cancelled-terminal-facts.json" > "$state/facts.json"
cat > "$state/judgements.yaml" <<'YAML'
schema: 14
ranked_at: 2026-10-11
tiers: [{n: 1, title: Now}, {n: 2, title: Later}]
issues:
  "widgets#1": {tier: 1, kind: defect, severity: high, cx: S, theme: core}
  "widgets#2": {tier: 2, kind: parked, note: "<img src=x onerror=alert(1)> waits on **the** release",
                detail: "not this one"}
  "widgets#3": {tier: 2, kind: parked, detail: "Blocked upstream"}
  "widgets#4": {tier: 2, kind: parked}
  "widgets#5": {tier: 1}
  "widgets#8": {tier: 1, duplicate_of: "widgets#1"}
  "widgets#11": {tier: 2}
  "widgets#12": {tier: 2, kind: parked, note: "closed now"}
  "gears#1": {tier: 2, theme: ui, kind: feature}
YAML

run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
issues="$(cat "$state/issues.html")"
main="$(sed -n '/<main>/,/<\/main>/p' "$state/issues.html")"
row() { grep -o "<details class=\"row\" data-key=\"$1\"[^>]*>.*" "$state/issues.html" | sed 's/<\/summary>.*//'; }

# issue-filters-list: every issue of the facts in exactly one row, in the group R2 gives it
while read -r key; do
  n="$(grep -o "<details class=\"row\" data-key=\"$key\"" <<< "$issues" | wc -l | tr -d ' ')"
  [ "$n" = 1 ] || fail "$key has $n rows, not one"
done < <(jq -r '.issues[] | "\(.repo | split("/")[1])#\(.number)"' "$state/facts.json")
for pair in widgets#1:backlog-tier-1 widgets#2:parked widgets#3:parked widgets#4:parked \
    widgets#5:awaiting-live widgets#6:issue-debt widgets#7:issue-debt widgets#8:duplicates \
    widgets#9:backlog-tier-unranked widgets#10:backlog-tier-unranked widgets#11:backlog-tier-2 \
    widgets#12:backlog-tier-2 widgets#13:other-issues gears#1:backlog-tier-2 \
    gears#2:backlog-tier-unranked widgets#30:prs gears#31:prs; do
  expect_grep "<details class=\"row\" data-key=\"${pair%%:*}\"[^>]*data-list=\"${pair#*:}\"" "$issues" "${pair%%:*} is in ${pair#*:}"
done
# the kept ids, the new groups, and the grouping lists, hidden with scripts off
for id in backlog-by-tier backlog-tier-1 backlog-tier-2 backlog-tier-unranked parked awaiting-live \
    duplicates issue-debt other-issues prs; do
  expect_grep "<details id=\"$id\" class=\"fold\"" "$issues" "the fold $id is kept"
done
expect_grep '<details id="backlog-by-tier" class="fold" data-rev="[0-9a-f]+" open><summary><h2>Issues</h2> <span class="count" data-f-count="items">15</span>' "$issues" "the list is open, titled Issues, with its total"
expect_grep '<div data-group="tier" data-home>' "$issues" "the tier list is the default grouping"
for g in state stage theme severity size kind repo; do
  expect_grep "<div data-group=\"$g\" data-ids=\"group-$g-\" hidden>" "$issues" "the $g grouping waits hidden"
done
expect_grep '<div data-group="none" hidden>' "$issues" "the none grouping waits hidden"
prs="$(sed -n '/<div data-side="prs">/,$p' <<< "$main")"
for g in ci conflicts; do
  expect_grep "<div data-group=\"$g\" data-ids=\"group-$g-\" hidden>" "$prs" "the pull requests' $g grouping"
done
expect_grep '<div data-group="repo" data-ids="group-prs-repo-" hidden>' "$prs" "the pull requests' repo folds have ids of their own"
refuse_grep '<template data-record="' "$issues" "every issue has a row: no template"

# issue-filters-not-done and -parked-debt-duplicates: the values each row carries
expect_grep 'data-f-state="awaiting-live"[^>]*data-f-debt="owed"' "$(row widgets#5)" "awaiting live and owed"
expect_grep 'data-f-state="done"' "$(row widgets#11)" "a closed issue is done"
expect_grep 'data-f-state="not-done"' "$(row widgets#1)" "an open one is not"
expect_grep 'data-f-parked="reason"' "$(row widgets#2)" "a parked issue with a reason"
expect_grep 'data-f-parked="no-reason"' "$(row widgets#4)" "and one with none recorded"
expect_grep 'data-f-parked="no"' "$(row widgets#12)" "a closed parked issue is not parked"
expect_grep 'data-f-duplicates="judged"' "$(row widgets#8)" "a judged duplicate"
expect_grep 'data-f-duplicates="has"' "$(row widgets#1)" "its original"
expect_grep 'data-f-duplicates="possible"' "$(row widgets#9)" "a possible duplicate"
expect_grep 'data-f-debt="report"' "$(row widgets#7)" "a debt report"
expect_grep 'data-f-kind="feature"[^>]*data-f-repo="example-org/gears"' "$(row gears#1)" "a kind and a repo"
expect_grep 'data-f-tier="not-set"' "$(row widgets#13)" "an issue not admitted has no tier"
expect_grep 'data-f-ci="fail" data-f-conflicts="yes" data-f-repo="example-org/gears"' "$(row gears#31)" "a pull request's values"
expect_grep '<span class="fbar-start" data-f-state="not-done awaiting-live" hidden>' "$issues" "the issues' side starts with not done or awaiting live"
# the reasons, in the ranking's words, inert, no link
expect_grep "<span class=\"why\"><span class=\"by\">Ranking's note:</span> &lt;img src=x onerror=alert\(1\)&gt; waits on <strong>the</strong> release</span>" "$(row widgets#2)" "a note, escaped"
expect_grep "<span class=\"why\"><span class=\"by\">Ranking's detail:</span> Blocked upstream</span>" "$(row widgets#3)" "a detail"
expect_grep '<span class="why none">No reason recorded</span>' "$(row widgets#4)" "none recorded"
expect_grep 'data-search="[^"]*blocked upstream' "$(row widgets#3)" "the search finds the reason"
expect_grep '<span class="tag dupe-of">duplicate of widgets#1</span>' "$(row widgets#8)" "a duplicate names its original"
for key in widgets#2 widgets#3 widgets#8; do
  [ "$(row "$key" | grep -o '<a ' | wc -l | tr -d ' ')" = 1 ] || fail "$key's summary has a link besides its number"
done

# issue-filters-offline: hostile and withheld text stays inert and withheld
refuse_grep '<img src=x|<b>one</b>|<i>thirty</i>' "$issues" "hostile text is never markup"
expect_grep 'ranked &lt;b&gt;one&lt;/b&gt;' "$issues" "it is text"
expect_grep '<span class="title"><span class="quiet">title withheld</span></span>' "$(row widgets#13)" "a withheld title stays withheld"
refuse_grep '<link|@import|<(script|img|iframe|source|video|audio|embed)[^>]* src=|url\((["'"'"']?)(https?:)?//' "$issues" "nothing from the network"

# issue-filters-sides: the switch before every section, a bar per side before its section
expect_grep '<div class="fsides" role="group" aria-label="Show" hidden><button type="button" data-show="issues" aria-pressed="true">Issues <span class="count" data-f-count="side"></span></button><button type="button" data-show="prs" aria-pressed="false">Pull requests ' "$issues" "the switch names both sides"
first="$(grep -o '<div class="fsides"\|<details id="[^"]*"\|<div class="fbar"' <<< "$main" | head -1)"
[ "$first" = '<div class="fsides"' ] || fail "the switch is not the first thing of the page's body: $first"
expect_grep '<div class="fbar" role="search" aria-label="Filter the issues" data-noun="issues" data-side="issues" data-store="" hidden>' "$issues" "the issues' bar"
expect_grep '<div class="fbar" role="search" aria-label="Filter the pull requests" data-noun="pull requests" data-side="prs" data-store="prs:" hidden>' "$issues" "the pull requests' bar"
expect_grep '</div><div data-side="issues"><details id="backlog-by-tier"' "$issues" "the issues' bar stands directly before the list"
expect_grep '</div><div data-side="prs"><details id="prs"' "$issues" "and the pull requests' before theirs"
expect_grep '<div data-side="issues"><details id="debt"' "$issues" "the other sections are on the issues' side"
expect_grep '<select class="fbar-group" aria-label="Group by"><option value="tier" data-name="Tier">Group: Tier</option>' "$issues" "the issues group by tier"
expect_grep '<option value="severity">most severe</option><option value="newest">newest</option>' "$issues" "their six sorts"
expect_grep '<select class="fbar-sort" aria-label="Sort"><option value="listed">as listed</option><option value="oldest">oldest</option><option value="number">number</option></select>' "$issues" "the pull requests' three"

# issue-filters-parked-debt-duplicates: each repo with owed issues or a report links them
debt="$(sed -n '/<details id="debt"/,$p' <<< "$main")"
expect_grep '<a href="#backlog-by-tier&amp;debt=owed,report&amp;repo=example-org%2Fwidgets&amp;group=none">Show the 3 owed issues and debt reports in the list</a>' "$debt" "widgets' debt link"
[ "$(grep -o 'class="debt-list"' <<< "$debt" | wc -l | tr -d ' ')" = 1 ] || fail "gears has no owed issue and no report, yet a link"

# issue-filters-counts: every count the script rewrites carries its kind; with scripts off, the
# total
expect_grep '<details id="parked" class="fold" data-rev="[0-9a-f]+"><summary>Parked <span class="count" data-f-count="items">3</span>' "$issues" "a group's count"
expect_grep '<h2>PRs</h2> <span class="count" data-f-count="items">2</span>' "$issues" "the pull requests' count"

# the same inputs give the same bytes (but for the render time the masthead states)
norender() { sed 's/<span class="source">rendered <time[^>]*>[^<]*<\/time>//' "$1"; }
cp "$state/issues.html" "$state/issues.first"
run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
cmp -s <(norender "$state/issues.first") <(norender "$state/issues.html") || fail "a second render of issues.html differs"

# issue-filters-links: a manifest of before that names parked and awaiting-live still renders
mkdir -p "$state/issues" "$state/overview"
printf 'sections: [prs, parked, awaiting-live, debt]\n' > "$state/issues/manifest.yaml"
printf 'sections: [needs, parked]\n' > "$state/overview/manifest.yaml"
run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
expect_grep 'Issues: manifest names `parked`, now a group of the issue list, `backlog`' "$out" "the command says where parked went"
issues="$(cat "$state/issues.html")"
expect_grep 'manifest names `awaiting-live`, now a group of the issue list, `backlog`' "$issues" "and so does the page"
[ "$(grep -o '<details id="backlog-by-tier"' <<< "$issues" | wc -l | tr -d ' ')" = 1 ] || fail "the list is not there once"
prs_at="$(grep -bo '<details id="prs"' <<< "$issues" | cut -d: -f1)"
list_at="$(grep -bo '<details id="backlog-by-tier"' <<< "$issues" | cut -d: -f1)"
[ "$prs_at" -lt "$list_at" ] || fail "the manifest's order is not kept: prs at $prs_at, the list at $list_at"
expect_grep 'manifest names `parked`, which is now on the Issues page; skipped' "$(cat "$state/overview.html")" "an Overview manifest still hears it is on Issues"

echo "ok: issue-filters"
