#!/usr/bin/env bash
# Rows origins-separate-dates, origins-coverage and origins-refresh-path (spec
# 2026-12-batch-origins-freshness R1-R7): the installed fr renders Origins with and without a
# classification date, with issues the defect facts do not hold yet, and with the scope's
# facts.json missing, unreadable, for another scope and collected before the defect facts. The
# page dates its four sources apart, gives classified, unclassified and not collected yet as
# three figures (a dash, never 0, when there is no answer), lists the last two with "Show all",
# and gives the three refresh commands for its scope; `fr triage origins check` prints the
# classification date and the issues not collected yet, and exits 0 in every case.
# Fixture: the defect facts hold widgets#1-12, one of them classified; the forge facts hold
# those, #13 (filed the day before the window) and #14-25: #14 on the window's first day, #15
# with no creation date, #16 with its title withheld. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
state="$tmp/my state"
mkdir "$state"
dir="$(cd "$state" && pwd -P)"
scope=(--repo example-org/widgets --dir "$state")

jq -n '{schema: 2, scope: "example-org/widgets", since: "2026-09-01",
  collected_at: "2026-12-01T19:07:00Z",
  issues: [range(1; 13) as $n | {key: "widgets#\($n)", repo: "example-org/widgets", number: $n,
    title: "defect \($n)", url: "https://github.com/example-org/widgets/issues/\($n)",
    created_at: "2026-09-\(if $n < 10 then "0" else "" end)\($n)T10:00:00Z", state: "open"}]}' \
  > "$state/origins-facts.json"
jq '.collected_at = "2026-12-31T08:40:00Z"
    | .issues[0] as $t
    | .issues = [range(1; 26) as $n | $t | .number = $n | .title = "defect \($n)"
        | .url = "https://github.com/example-org/widgets/issues/\($n)"
        | .created_at = (if $n == 13 then "2026-08-31T23:59:59Z"
            elif $n == 14 then "2026-09-01T00:00:00Z" elif $n == 15 then null
            elif $n < 13 then "2026-09-0\($n % 9 + 1)T10:00:00Z"
            else "2026-12-\($n)T10:00:00Z" end)
        | if $n == 16 then .title = "" else . end]' \
  "$here/fixtures/cancelled-terminal-facts.json" > "$tmp/facts.json"
cp "$tmp/facts.json" "$state/facts.json"
classify() {
  { printf 'schema: 3\n'; [ -n "$1" ] && printf 'classified_at: %s\n' "$1"
    printf 'issues:\n  "widgets#1": {category: gap, source: hand, severity: low, reason: r}\n'
  } > "$state/origins.yaml"
}
render() { run_fr out triage origins render "${scope[@]}"; require_exit 0 "$out"; page="$(cat "$state/origins.html")"; }
counts() { grep -o '<div class="counts">.*</div>' "$state/origins.html" | grep -o '<b>[^<]*</b> [a-z0-9 -]*' | sed 's/<[^>]*>//g' | tr '\n' ',' ; }
# What a reader reads: the page's text without its styles and scripts, whose comments are not it.
calls_no_date_old() {
  local text; text="$(perl -0pe 's/<(script|style)\b.*?<\/\1>/ /gs; s/<[^>]*>/ /g' "$state/origins.html")"
  expect_grep 'Not collected yet' "$text" "the page's text is read"
  refuse_grep '\b([Ss]tale|[Oo]ld|[Oo]lder|[Oo]utdated)\b' "$text" "no text calls a date old"
}
later_keys() { grep -o '<h3>Not collected yet</h3>.*<h3>Unclassified</h3>' "$state/origins.html" | grep -o '<li data-key="[^"]*"' | sed 's/.*="//; s/"$//' | tr '\n' ' '; }

# origins-separate-dates: the four sources in order, each date its own.
classify 2026-12-01
render
expect_grep '<p class="sources"><span class="source">defect facts <time datetime="2026-12-01T19:07:00Z">2026-12-01 19:07 UTC</time><span class="age"></span></span> · <span class="source">classification <time datetime="2026-12-01">2026-12-01</time><span class="age"></span></span> · <span class="source">forge facts <time datetime="2026-12-31T08:40:00Z">2026-12-31 08:40 UTC</time><span class="age"></span></span> · <span class="source">rendered <time datetime=' \
  "$page" "the source line dates the defect facts, the classification, the forge facts and the render"

# origins-coverage: three figures that differ, the masthead's two counts, the window rule.
[ "$(counts)" = "12 issues filed since 2026-09-01,11 unclassified,12 not collected yet," ] || fail "the counts are '$(counts)'"
expect_grep 'classified <b data-coverage="classified">1</b> of 12 \(<span data-coverage="share">8%</span>\)' "$page" "1 of 12 classified"
expect_grep 'unclassified <b data-coverage="unclassified">11</b>' "$page" "11 unclassified"
expect_grep 'not collected yet <b data-coverage="not-collected">12</b>' "$page" "12 not collected yet"
refuse_grep 'data-key="widgets#13"' "$page" "an issue filed before the window is not listed"
expect_grep '<li data-key="widgets#14">.{0,200}filed 2026-09-01</span></li>' "$page" "an issue of the window's first day is listed"
expect_grep '<li data-key="widgets#15">.{0,200}filed —</span></li>' "$page" "an issue with no creation date is listed with a dash"
expect_grep '<li data-key="widgets#16"><a [^>]*>widgets#16</a> .{0,60}title withheld' "$page" "a withheld title says so"
expect_grep '<details id="coverage-later-all" class="show-all" data-remember><summary>Show all 12</summary>' "$page" "12 issues not collected yet: 10 and Show all"
expect_grep '<details id="coverage-unclassified-all" class="show-all" data-remember><summary>Show all 11</summary>' "$page" "11 unclassified: 10 and Show all"
expect_grep 'open and judged issues only, so there can be more' "$page" "the section says there can be more"
first="$(grep -o '<section id="[a-z-]*"' "$state/origins.html" | head -1)"
[ "$first" = '<section id="coverage"' ] || fail "the first section is $first"

# origins-refresh-path: three commands, parsed as a shell parses them, are this scope's.
commands="$(grep -o '<code class="cmd">[^<]*</code>' "$state/origins.html" | sed 's/<[^>]*>//g; s/&#x27;/'"'"'/g; s/&quot;/"/g; s/&amp;/\&/g')"
[ "$(wc -l <<< "$commands" | tr -d ' ')" -eq 3 ] || fail "not three commands: $commands"
n=0
while IFS= read -r line; do
  eval "set -- $line"
  n=$((n + 1))
  case $n in
    1) want=(fr triage origins collect --repo example-org/widgets --dir "$dir" --since 2026-09-01) ;;
    2) want=(fr triage origins check --repo example-org/widgets --dir "$dir") ;;
    3) want=(fr triage origins render --repo example-org/widgets --dir "$dir") ;;
  esac
  [ "$*" = "${want[*]}" ] && [ "$#" -eq "${#want[@]}" ] || fail "command $n is '$line'"
  [ "$n" -eq 1 ] && continue
  run_fr ran "${@:2}" < /dev/null; require_exit 0 "$ran"
done <<< "$commands"
expect_grep 'Rendering only redraws this page from the files it reads: it neither collects nor classifies\.' "$page" "rendering alone does neither"
calls_no_date_old

# check: the classification date and the issues not collected yet, exit 0.
run_fr out triage origins check "${scope[@]}"; require_exit 0 "$out"
expect_grep 'classification 2026-12-01' "$out" "check prints the classification date"
expect_grep 'not collected yet \(12\)' "$out" "check counts the issues not collected yet"
expect_grep 'widgets#16  \(title withheld\)' "$out" "check lists them"

# origins-separate-dates: no classified_at is `never`.
classify ""
render
expect_grep '<span class="source">classification never</span>' "$page" "no classified_at says never"
run_fr out triage origins check "${scope[@]}"; require_exit 0 "$out"
expect_grep 'classification never' "$out" "check says never"

# origins-coverage: no answer is a dash with its reason, never 0, and the page still renders.
no_answer() {  # <source text> <reason> <what>
  render
  expect_grep "<span class=\"source\">forge facts $1</span>" "$page" "$3: the source line says $1"
  [ "$(counts)" = "12 issues filed since 2026-09-01,11 unclassified,— not collected yet," ] || fail "$3: the counts are '$(counts)'"
  expect_grep 'not collected yet <b data-coverage="not-collected">—</b>' "$page" "$3: the figure is a dash"
  expect_grep "— Not known: $2\." "$page" "$3: the section gives the reason"
  run_fr out triage origins check "${scope[@]}"; require_exit 0 "$out"
  expect_grep "not collected yet \(—\)" "$out" "$3: check counts a dash"
  expect_grep "not known: $2" "$out" "$3: check gives the reason"
}
rm "$state/facts.json"
no_answer never 'this scope has no forge facts \(facts.json\)' "missing facts.json"
[ -z "$(later_keys)" ] || fail "missing facts.json lists $(later_keys)"
printf '{not json' > "$state/facts.json"
no_answer unreadable 'the forge facts \(facts.json\) cannot be read' "unreadable facts.json"
jq '.scope = "example-org--gears"' "$tmp/facts.json" > "$state/facts.json"
no_answer 'for another scope' 'the forge facts \(facts.json\) are for another scope' "another scope's facts.json"
# Collected before the defect facts: a dash, and still the issues it holds.
jq '.collected_at = "2026-11-30T00:00:00Z"' "$tmp/facts.json" > "$state/facts.json"
render
[ "$(counts)" = "12 issues filed since 2026-09-01,11 unclassified,— not collected yet," ] || fail "earlier facts.json: the counts are '$(counts)'"
expect_grep '— Not known: the forge facts were collected before the defect facts, so newer issues cannot be known\.' "$page" "earlier facts.json: newer issues cannot be known"
[ "$(later_keys)" = "widgets#25 widgets#24 widgets#23 widgets#22 widgets#21 widgets#20 widgets#19 widgets#18 widgets#17 widgets#16 widgets#14 widgets#15 " ] \
  || fail "earlier facts.json lists: $(later_keys)"
calls_no_date_old
run_fr out triage origins check "${scope[@]}"; require_exit 0 "$out"
expect_grep 'not known: the forge facts were collected before the defect facts' "$out" "check: newer issues cannot be known"
expect_grep 'widgets#25  defect 25' "$out" "check still lists what facts.json holds"

echo "ok: triage-origins-freshness"
