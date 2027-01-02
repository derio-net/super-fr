#!/usr/bin/env bash
# Rows triage-roadmap-one-card, -rank, -assessment-age, -parked, -completed-unknown,
# -filter-links and triage-ranking-names-chart (spec 2027-01-batch-roadmap-priority R1-R20):
# `fr triage overview` of the installed fr, run in a clone whose origin names the scope's repo
# and whose fetched default branch holds its charts (the `repo` placement): one with no issue,
# one published, one nobody ranked or published, one closed (archived) and one that cannot be
# parsed. The ranking ties two entries, ranks the chart with no issue, parks one entry by
# reason and one through its issue, names one epic twice (by issue and by chart) and shares an
# issue between a group and that epic; the facts hold a child list not read in full and miss an
# issue a group names. Roadmap shows each initiative once, in its section, with its words;
# Issues' old address of the ranked features links to it and Next up links to its cards, a
# parked one left out; the chart nobody ranked or published is named on Roadmap only (no other
# page, snapshot, state-branch or export file, nor the published Batches copy); a second render
# gives the same bytes but for its render time; and a ranking stamped below 23 that uses a new
# key is refused. How the page behaves in a browser is unit-tested under node and seen in the
# browser evidence. Facts: fixtures/roadmap-facts.py. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
state="$world/state"
mkdir -p "$state"
scope=(--repo example-org/widgets --dir "$state")
SECRET="hidden-chart-9c4e"
SECRET_TITLE="Unranked secret 71b2"

# --- the clone: origin names example-org/widgets; `pushInsteadOf` sends its pushes to a bare repo
git symbolic-ref HEAD refs/heads/main || fail "HEAD to main"
git init -q --bare -b main "$world/origin.git" || fail "bare origin"
git remote add origin https://github.com/example-org/widgets.git
git config url."$world/origin.git".pushInsteadOf https://github.com/example-org/widgets.git

# chart <file> <title> <issue or -> <sub-feature rows>: a chart as `fr epic create` writes it.
chart() {
  local head="fr_schema: 2"
  [ "$3" = "-" ] || head="$head
issue: '$3'"
  mkdir -p "$(dirname "$1")"
  cat > "$1" <<MD
---
$head
---
# $2

## Brief
Why it exists.

## Vocabulary
Words.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
$4
## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
None.
MD
}
chart "$ART/epics/draft.md" "Draft chart" - "| S1 | first | | | The first. |"
chart "$ART/epics/published.md" "Published chart" "#10" \
  "$(printf '| S1 | one | #11 | | One. |\n| S2 | two | #12 | | Two. |')"
chart "$ART/epics/$SECRET.md" "$SECRET_TITLE" - "| S1 | only | | | Only. |"
chart "$ART/implemented/epics/shipped-chart.md" "Shipped chart" - "| S1 | only | #21 | | Only. |"
mkdir -p "$ART/epics" && printf -- '---\nnot: [valid\n' > "$ART/epics/broken.md"
git add -A && git commit -qm charts || fail "charts commit"
git push -q -u origin main || fail "charts push"
git remote set-head origin main >/dev/null

# --- the state: facts, and a ranking at schema 23 ---------------------------------------------
"$(candidate_python)" "$here/fixtures/roadmap-facts.py" "$state/facts.json" \
  || fail "roadmap facts"
cat > "$state/judgements.yaml" <<'YAML'
schema: 23
ranked_at: 2026-12-30
tiers: [{n: 1, title: Now}]
issues:
  "widgets#1": {tier: 1}
  "widgets#2": {tier: 1}
  "widgets#3": {tier: 1}
  "widgets#4": {tier: 1, kind: parked, detail: blocked upstream}
  "widgets#5": {tier: 1}
  "widgets#10": {tier: 1, kind: parked, detail: tracking only}
  "widgets#11": {tier: 1}
  "widgets#12": {tier: 1}
  "widgets#21": {tier: 1}
  "widgets#61": {tier: 1}
features:
  - {rank: 1, title: Alpha group, ids: ["widgets#1"], why: "the **most** value", start: "`/fr-goal alpha`", assessed_at: 2026-12-28}
  - {rank: 1, title: Beta group, ids: ["widgets#2"]}
  - {rank: 2, title: Draft chart, chart: "widgets:draft", why: before its issue}
  - {rank: 3, title: Later group, ids: ["widgets#3"], parked: waits for Q3}
  - {rank: 4, title: Parked group, ids: ["widgets#4"]}
  - {rank: 5, title: Published epic, epic: "widgets#10", why: first reason}
  - {rank: 6, title: Published again, chart: "widgets:published", why: second reason}
  - {rank: 7, title: Sharing group, ids: ["widgets#11", "widgets#5"]}
  - {rank: 8, title: Partial epic, epic: "widgets#30"}
  - {rank: 9, title: Missing issue, ids: ["widgets#99"]}
YAML
printf 'publish: [cp, "{board}", "%s"]\n' "$world/published.html" > "$state/scope.yaml"

run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
expect_grep "roadmap.html" "$out" "the command names the Roadmap page it wrote"
roadmap="$(cat "$state/roadmap.html")"
card() {  # card <anchor>: that card's markup
  printf '%s' "$roadmap" | tr '\n' ' ' | grep -o "<article class=\"init\" id=\"$1\"[^§]*" \
    | sed 's#</article>.*#</article>#'
}
section() {  # section <id>: that section of the Priority view, up to the next one
  printf '%s' "$roadmap" | awk -v id="$1" '
    index($0, "<details id=\"" id "\" class=\"fold\"") == 1 { on = 1 }
    on && index($0, "<details id=\"") == 1 && index($0, "<details id=\"" id "\"") != 1 { exit }
    on && /^(<footer|<\/section>)/ { exit }
    on { print }'
}

# --- sections, ranks and ties (R6, R13) ------------------------------------------------------
expect_grep '<details id="ranked" class="fold" data-rev="[0-9a-f]+" data-f-open open>' "$roadmap" "Ranked starts open"
expect_grep '<details id="unranked" class="fold" data-rev="[0-9a-f]+" data-f-open open>' "$roadmap" "Unranked starts open"
expect_grep '<details id="completed" class="fold" data-rev="[0-9a-f]+" data-f-open><summary><h2>Completed</h2> <span class="count">1</span>' \
  "$roadmap" "Completed starts closed and counts its one initiative"
ranked="$(section ranked)"; unranked="$(section unranked)"; completed="$(section completed)"
expect_grep 'Rank 1<span class="tie"> · 2 tied: equally important, listed by title</span>' \
  "$ranked" "two entries of rank 1 tie"
refuse_grep 'Rank 2<span class="tie">' "$ranked" "a rank held once is no tie"
expect_grep 'Rank is importance: not readiness, and not the order of work' "$ranked" "what a rank is"
alpha_at="$(grep -bo 'id="initiative-alpha-group"' <<< "$ranked" | cut -d: -f1)"
beta_at="$(grep -bo 'id="initiative-beta-group"' <<< "$ranked" | cut -d: -f1)"
[ "$alpha_at" -lt "$beta_at" ] || fail "a tie is listed by title"
expect_grep 'id="initiative-widgets-shipped-chart"' "$completed" "a closed chart with its issue closed is completed"
expect_grep '\(recorded closed\)' "$(card initiative-widgets-shipped-chart)" "the card says it is recorded closed"
for unknown in initiative-widgets-partial initiative-missing-issue; do
  expect_grep "id=\"$unknown\"" "$ranked" "an initiative of unknown progress stays in the open section"
done
expect_grep 'the child list of widgets#30 was not read in full' "$(card initiative-widgets-partial)" \
  "an unread child list is unknown, with why"
expect_grep 'widgets#99: not collected' "$(card initiative-missing-issue)" "a missing issue is unknown"

# --- one card per initiative (R2-R5, R14) ----------------------------------------------------
[ "$(grep -o '<article class="init"' <<< "$roadmap" | wc -l | tr -d ' ')" = 15 ] \
  || fail "one card per initiative: $(grep -o 'id="initiative-[^"]*"' <<< "$roadmap" | tr '\n' ' ')"
[ "$(grep -c 'id="initiative-widgets-published"' <<< "$roadmap")" = 1 ] \
  || fail "the epic its issue and its chart name is one card"
published="$(card initiative-widgets-published)"
expect_grep 'The ranking names it more than once\.' "$published" "ranked twice"
expect_grep 'Rank 5</b> · Published epic.*first reason.*Rank 6</b> · Published again.*second reason' \
  "$published" "every entry, best first"
expect_grep 'Shares .*widgets#11.* with <a href="#initiative-sharing-group">Sharing group</a>' \
  "$published" "the epic names the group it shares an issue with"
expect_grep 'with <a href="#initiative-widgets-published">Published epic</a>' \
  "$(card initiative-sharing-group)" "and the group names the epic"
expect_grep 'Part of <a href="#initiative-widgets-published">Published epic</a>' \
  "$(card initiative-widgets-child-epic)" "an epic the forge lists as a child says which"
draft="$(card initiative-widgets-draft)"
expect_grep 'id="initiative-widgets-draft"' "$ranked" "a chart with no issue can be ranked"
expect_grep '<span class="counts">1 sub-feature with no issue yet</span>' "$draft" "its sub-feature"
expect_grep 'chart <code>draft</code>' "$draft" "the card names its chart"
expect_grep "id=\"initiative-widgets-$SECRET\"" "$unranked" "a chart nobody ranked is unranked"
expect_grep 'Nobody has ranked it yet\.' "$(card "initiative-widgets-$SECRET")" "and says so"

# --- reason, dates, parking, counts (R7-R11) -------------------------------------------------
alpha="$(card initiative-alpha-group)"
expect_grep '<b>Why</b> the <strong>most</strong> value' "$alpha" "the reason for its rank"
expect_grep '<b>Start</b> <code>/fr-goal alpha</code>' "$alpha" "how to start it"
expect_grep 'Assessed <time datetime="2026-12-28">2026-12-28</time><span class="age"></span>' "$alpha" \
  "its own assessment date, aged by the browser"
expect_grep 'Issue states collected <time datetime="2027-01-01T10:00:00Z">' "$alpha" \
  "the evidence on a line of its own"
beta="$(card initiative-beta-group)"
expect_grep 'No reason recorded\.' "$beta" "an entry with no reason says so"
expect_grep 'No assessment date of its own; the ranking is dated <time datetime="2026-12-30">' "$beta" \
  "an entry with no date names the ranking's"
expect_grep 'chart branch <time datetime="' "$draft" "a chart's card names the chart branch's commit"
expect_grep '<b>Parked</b> by its ranking: waits for Q3' "$(card initiative-later-group)" "parked by reason"
parked="$(card initiative-parked-group)"
expect_grep 'every open issue is judged parked' "$parked" "parked through its issues"
expect_grep 'blocked upstream' "$parked" "with the issue's recorded detail"
expect_grep 'data-f-parking="parked"' "$parked" "a parked card stays, marked"
expect_grep '<span class="counts">1 closed, 2 open</span>' "$published" "counts in closed and open"
expect_grep 'data-f-parking="not-parked"' "$published" "an epic's own parked issue never parks it"
expect_grep 'is judged parked, which never parks the initiative' "$published" "and the card says so"
expect_grep 'Not completed: its epic issue .*widgets#60.* is still open' \
  "$(card initiative-widgets-wrapped)" "an epic with every child closed but itself open"
expect_grep '<span class="pill prog-awaiting-design">awaiting design</span>' "$(card initiative-widgets-empty)" \
  "an open epic with nothing yet awaits design"
# spec 2027-01-batch-roadmap-lifecycle R1, R2: closed work with no merged pull request reads
# Closed, and nothing here has the recorded pass that alone reads Verified.
shipped="$(card initiative-widgets-shipped-chart)"
expect_grep '<div class="ws-group" data-stage="closed"><h5>Closed <span class="count">1</span></h5><ul><li>.*widgets#21.*no merged pull request of it is on record' \
  "$shipped" "closed work with no merged pull request reads Closed"
main="$(sed -n '/<main>/,/<\/main>/p' "$state/roadmap.html")"
refuse_grep '(^|[^a-z])done([^a-z]|$)' "$(sed -e 's/<[^>]*>/ /g' <<< "$main")" "closed, never done"
refuse_grep 'stage-verified|data-stage="verified"' "$main" "nothing reads Verified as a stage"

# --- the masthead and the notes (R9, R18) ----------------------------------------------------
expect_grep '<b>15</b> initiatives' "$roadmap" "the masthead counts initiatives once"
expect_grep 'forge facts <time[^§]*chart branch <time[^§]*ranking <time[^§]*rendered <time' \
  "$(tr '\n' ' ' <<< "$roadmap" | grep -o '<p class="sources">.*</p>' | head -c 4000)" "the source dates"
expect_grep '1 chart of example-org/widgets cannot be read\.' "$roadmap" "an unparsable chart is a page note"
expect_grep 'broken: ' "$roadmap" "naming the chart"

# --- links from Issues and Overview (R17, R10) -----------------------------------------------
issues="$(cat "$state/issues.html")"
expect_grep '<p id="ranked-features" class="quiet">The ranked features are on the <a href="roadmap.html">Roadmap</a> page\.</p>' \
  "$issues" "the old address lands on a line that links to Roadmap"
refuse_grep 'data-feature=|Ranked features' "$issues" "Issues no longer holds the ranked features"
next_up="$(tr '\n' ' ' < "$state/overview.html" | grep -o '<details id="next-up".*' | sed 's#</details>.*##')"
expect_grep 'href="roadmap.html#initiative-alpha-group"' "$next_up" "Next up links a ranked row to its card"
refuse_grep 'Later group|Parked group' "$next_up" "a parked initiative is not next"
for p in overview issues roadmap; do
  expect_grep '<nav class="pages" aria-label="Triage pages"><a href="overview.html"[^>]*>Overview</a><a href="roadmap.html"' \
    "$(cat "$state/$p.html")" "$p links Roadmap second"
done

# --- the chart nobody ranked or published is named on Roadmap only (R4) ----------------------
run_fr out triage batches "${scope[@]}" --publish; require_exit 0 "$out"
[ -s "$world/published.html" ] || fail "the publish command got no copy: $out"
expect_grep "$SECRET" "$roadmap" "Roadmap names it"
leaks="$(grep -rlF -e "$SECRET" -e "$SECRET_TITLE" "$state" "$world/published.html" | grep -v '/roadmap.html$')"
[ -z "$leaks" ] || fail "the unpublished chart is named in $leaks"
ls "$state"/snapshots/*.json >/dev/null 2>&1 || fail "the command stored a snapshot to check"
carried="$("$(candidate_python)" -c 'from fr.triage.state_ref import REF_FILES, OBSERVED_FILES
from fr.triage.state_sync import DURABLE_FILES
print("\n".join(sorted({*REF_FILES, *OBSERVED_FILES, *DURABLE_FILES})))')" || fail "the carried files"
while read -r f; do
  [ -e "$state/$f" ] || continue
  ! grep -rqF -e "$SECRET" -e "$SECRET_TITLE" "$state/$f" || fail "$f would carry the chart"
done <<< "$carried"

# --- same inputs, same bytes (but for the render time) ---------------------------------------
stamp='s#rendered <time datetime="[^"]*">[^<]*</time>#rendered#'
first="$(sed -e "$stamp" "$state/roadmap.html")"
run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
[ "$first" = "$(sed -e "$stamp" "$state/roadmap.html")" ] || fail "a second render gives other bytes"

# --- a ranking stamped below 23 that uses a new key is refused (R19) -------------------------
low="$world/low" && mkdir -p "$low" && cp "$state/facts.json" "$low/"
sed 's/^schema: 23$/schema: 22/' "$state/judgements.yaml" > "$low/judgements.yaml"
run_fr out triage overview --repo example-org/widgets --dir "$low"; require_exit 2 "$out"
expect_grep 'need judgements schema 23' "$out" "the refusal names the stamp it needs"
[ ! -e "$low/roadmap.html" ] || fail "a refused ranking wrote a page"
echo "ok: triage-roadmap"
