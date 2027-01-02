#!/usr/bin/env bash
# Rows roadmap-dependency-states, roadmap-downstream-impact and roadmap-stage-dependency-filter
# (spec 2027-01-batch-roadmap-lifecycle R9-R17): `fr triage overview` of the installed fr, run in a
# clone whose origin names the scope's repo and whose fetched default branch holds its charts. The
# charts link across each other: a satisfied, a blocking, an unknown and a suggested link; a
# satisfied one whose work still owes a gate; work that waits only through a link of unknown
# state; a Needs within a chart; targets in a chart that is not there and in one that cannot be
# read; a target in a closed chart delivered by an archived spec; a prerequisite in a chart
# nobody ranked or published, with a hostile title and reason; an indirect dependent; a cycle of
# two charts; two charts that share an overview and a wave and have no link; an issue a group and
# an epic share.
# Each card lists what it waits on, blocking and unknown first and satisfied ones behind a
# control, its suggestions apart, how much waits on it and of which initiatives, its overview and
# related work, each link with its evidence; the dependency filter knows each card's values. The
# unpublished chart is named on Roadmap only (the leak check of triage-roadmap.sh). A second
# render gives the same bytes but for its render time. Run again where no clone of the repo is,
# the published indexes stand in and say what they cannot tell. Facts:
# fixtures/dependency-facts.py. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
state="$world/state"
mkdir -p "$state"
scope=(--repo example-org/widgets --dir "$state")
SECRET="hidden-dep-5d1a"
SECRET_TITLE="Hidden prerequisite 3f7c"
HOSTILE='<img src=x onerror=alert(1)>'

# --- the clone: origin names example-org/widgets; `pushInsteadOf` sends its pushes to a bare repo
git symbolic-ref HEAD refs/heads/main || fail "HEAD to main"
git init -q --bare -b main "$world/origin.git" || fail "bare origin"
git remote add origin https://github.com/example-org/widgets.git
git config url."$world/origin.git".pushInsteadOf https://github.com/example-org/widgets.git

# chart <file> <title> <issue or -> <sub-feature rows> [relationship rows]: a chart as `fr epic
# create` writes it, with two decisions.
chart() {
  local head="fr_schema: 2" rows=""
  [ "$3" = "-" ] || head="$head
issue: '$3'"
  [ -z "${5:-}" ] || rows="## Relationships
| ID | Kind | From | To | Why | Decision |
|----|------|------|----|-----|----------|
$5
"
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
| D1 | Read the other contract. | d1 |
| D2 | Build on it. | d2 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
$4
## Open questions
| ID | Question | Blocks |
|----|----------|--------|

${rows}## Non-goals
None.
MD
}
chart "$ART/epics/ops.md" "Operations" - "| S1 | base | | | The base. |"
chart "$ART/epics/triage.md" "Triage" "#10" \
  "$(printf '| S1 | intake | #11 | | Intake. |\n| S2 | sort | #12 | S1 | Sorting. |')" \
  "| L1 | part-of | | epic:ops | The overview explains the split. | |
| L2 | needs | S2 | epic:observe#S2 | Reads its observation contract. | D1 |
| L3 | needs | S1 | epic:observe#S1 | Reuses its probe. | D2 |
| L4 | needs | S1 | epic:gone#S1 | Waits on a chart nobody wrote. | D1 |
| L5 | needs | S2 | epic:broken#S1 | Waits on a chart that cannot be read. | D1 |
| L6 | needs | S1 | epic:observe#S2 | Might share its contract. | |
| L7 | needs | S2 | epic:legacy#S1 | Builds on the old intake. | D2 |
| L8 | needs | S1 | epic:$SECRET#S1 | <script>alert(2)</script> | D1 |
| L9 | related | | #40 | Existing owner. | |"
chart "$ART/epics/observe.md" "Observability" "#20" \
  "$(printf '| S1 | probe | #21 | | Probe. |\n| S2 | contract | #22 | | Contract. |')" \
  "| L1 | part-of | | epic:ops | Observation is one part. | |
| L2 | needs | S2 | epic:audit#S1 | Records what it observes. | D1 |"
chart "$ART/epics/audit.md" "Audit trail" - \
  "$(printf '| S1 | record | #31 | | Record. |\n| S2 | report | #32 | | Report. |')" \
  "| L1 | part-of | | epic:ops | Audit is one part. | |
| L2 | needs | S2 | epic:probe#S1 | Reports what the probe finds. | D1 |"
chart "$ART/epics/probe.md" "Probe" - "| S1 | find | #70 | | Find. |"
chart "$ART/epics/loop-a.md" "Loop A" - "| S1 | one | #51 | | One. |" \
  "| L1 | needs | S1 | epic:loop-b#S1 | Needs the other. | D1 |"
chart "$ART/epics/loop-b.md" "Loop B" - "| S1 | two | #52 | | Two. |" \
  "| L1 | needs | S1 | epic:loop-a#S1 | Needs the other too. | D1 |"
chart "$ART/epics/quiet.md" "Quiet chart" - "| S1 | alone | | | Alone. |"
chart "$ART/epics/$SECRET.md" "$SECRET_TITLE $HOSTILE" - "| S1 | only | | | Only. |"
chart "$ART/implemented/epics/legacy.md" "Legacy intake" - "| S1 | old | | | The old intake. |" \
  "| L1 | needs | S1 | epic:ops#S1 | Was to build on the base. | D1 |"
mkdir -p "$ART/implemented/specs"
printf -- '---\nfr_schema: 2\nepic: legacy#S1\n---\n# Old intake\n\n## Implementation Plans\n' \
  > "$ART/implemented/specs/2026-10-01-legacy-one-design.md"
printf -- '---\nnot: [valid\n' > "$ART/epics/broken.md"
git add -A && git commit -qm charts || fail "charts commit"
git push -q -u origin main || fail "charts push"
git remote set-head origin main >/dev/null

# --- the state: facts, and a ranking at schema 23 with two batches of one wave, one after the other
"$(candidate_python)" "$here/fixtures/dependency-facts.py" "$state/facts.json" \
  || fail "dependency facts"
cat > "$state/judgements.yaml" <<'YAML'
schema: 23
ranked_at: 2026-12-30
tiers: [{n: 1, title: Now}]
issues:
  "widgets#12": {tier: 1}
  "widgets#31": {tier: 1}
features:
  - {rank: 1, title: Triage, epic: "widgets#10"}
  - {rank: 2, title: Observability, chart: "widgets:observe"}
  - {rank: 3, title: Audit trail, chart: "widgets:audit"}
  - {rank: 4, title: Shared group, ids: ["widgets#12", "widgets#60"]}
  - {rank: 5, title: Loop A, chart: "widgets:loop-a"}
batches:
  - {id: sort, title: Sorting, ids: ["widgets#12"], wave: 1}
  - {id: record, title: Recording, ids: ["widgets#31"], wave: 1, after: [sort]}
YAML
printf 'publish: [cp, "{board}", "%s"]\n' "$world/published.html" > "$state/scope.yaml"

run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
roadmap="$(cat "$state/roadmap.html")"
flat="$(tr '\n' ' ' <<< "$roadmap")"
card() {  # card <anchor>: that card's markup
  grep -o "<article class=\"init\" id=\"$1\"[^§]*" <<< "$flat" | sed 's#</article>.*#</article>#'
}
part() {  # part <anchor> <heading>: that card's links under <heading>, up to the next one
  card "$1" | awk -v h="<h5>$2</h5>" '{ i = index($0, h); if (!i) exit
    s = substr($0, i); j = index(substr(s, 5), "<h5>"); print (j ? substr(s, 1, j + 3) : s) }'
}
row() {  # row <id>: one link row
  grep -o "<li id=\"$1\">[^§]*" <<< "$flat" | sed 's#</li>.*#</li>#'
}
triage="$(card initiative-widgets-triage)"
waits="$(part initiative-widgets-triage 'Waits on')"

# --- each state, and what it rests on (R9-R11, R13) ------------------------------------------
expect_grep '^<li id="link-triage-l2"><span class="pill link-blocking">blocking</span> <code>triage#S2</code>.*needs <code>observe#S2</code>' \
  "$(row link-triage-l2)" "a confirmed link whose target is open blocks"
expect_grep 'why: Reads its observation contract\. · confirmed by decision D1: Read the other contract\. · <span class="source">read from chart triage, branch <time' \
  "$(row link-triage-l2)" "its reason, the decision that confirmed it and where it was read"
expect_grep 'rests on: it is not delivered' "$(row link-triage-l2)" "and what its state rests on"
expect_grep '<span class="pill link-satisfied">satisfied</span>.*rests on: it is delivered · its work still owes verification: gate:tester is still owed \(#121\)' \
  "$(row link-triage-l3)" "a confirmed link whose target is closed is satisfied, and says what its work still owes"
expect_grep '<span class="pill link-unknown">unknown</span>.*no initiative.*rests on: there is no chart gone' \
  "$(row link-triage-l4)" "a target in a chart that is not there is unknown, with why"
expect_grep '<span class="pill link-unknown">unknown</span>.*rests on: chart broken cannot be read' \
  "$(row link-triage-l5)" "a target in a chart that cannot be read is unknown, never satisfied"
expect_grep '<span class="pill link-satisfied">satisfied</span>.*legacy#S1.*rests on: it is delivered' \
  "$(row link-triage-l7)" "a target with no issue an archived spec delivered, in a closed chart, is satisfied"
expect_grep '<span class="pill link-blocking">blocking</span>.*href="#initiative-widgets-'"$SECRET"'"' \
  "$(row link-triage-l8)" "a prerequisite in a chart nobody ranked or published links to its card"
expect_grep 'declared in the chart.{1,6}s Needs column' "$(row link-triage-s2-s1)" "a Needs within the chart"
broken="$(card initiative-widgets-broken)"
expect_grep 'Its links were not read: chart broken cannot be read' "$broken" \
  "a chart that cannot be read says its links were not read"
refuse_grep 'waits on nothing that is recorded' "$broken" "and never that it waits on nothing"
shown="${waits%%<details id=\"initiative-widgets-triage-satisfied\"*}"
folded="${waits#*<details id=\"initiative-widgets-triage-satisfied\"}"
order="$(grep -o '<li id="link-[a-z0-9-]*"' <<< "$shown" | sed 's#.*id="##; s#"##' | tr '\n' ' ')"
[ "$order" = "link-triage-l2 link-triage-l8 link-triage-s2-s1 link-triage-l4 link-triage-l5 " ] \
  || fail "blocking, then unknown, the satisfied ones apart: $order"
expect_grep '^ class="show-all" data-remember><summary>Satisfied prerequisites: 2</summary>' "$folded" \
  "the satisfied ones stand behind a control"
suggested="$(part initiative-widgets-triage Suggested)"
expect_grep '<span class="pill link-proposed">suggested</span>.*may need.*a suggestion: no decision confirms it' \
  "$suggested" "a suggestion stands apart, marked as one"
refuse_grep 'link-triage-l6' "$waits" "and never as a prerequisite"
expect_grep '<code>chart ops</code>.*is part of|is part of.*href="#initiative-widgets-ops"' \
  "$(part initiative-widgets-triage Overview)" "the overview under its own name"
expect_grep 'is related to .*widgets#40' "$(part initiative-widgets-triage Related)" "related work too"
refuse_grep 'initiative-widgets-audit' "$triage" "a shared overview and wave make no link"
expect_grep '<li id="link-triage-l2-2">' "$(card initiative-shared-group)" \
  "a group that shares an issue with the epic lists its links, under an id of its own"
refuse_grep '<h5>(Overview|Related)</h5>' "$(card initiative-shared-group)" \
  "but not the overview or related work of the chart, which stand on the chart's own card"

# --- downstream impact (R12) ------------------------------------------------------------------
unread='not read: chart broken of example-org/widgets \(line 1: [^)]*\)'
expect_grep '<p class="impact">1 unfinished workstream of another initiative waits on its work, 1 directly, of <a href="#initiative-widgets-triage">Triage</a>, <a href="#initiative-shared-group">Shared group</a>\.</p>' \
  "$(card initiative-widgets-observe)" "what waits on observe, once, named with each initiative it is a workstream of"
expect_grep '<p class="impact">2 unfinished workstreams of other initiatives wait on its work, 1 directly, of <a href="#initiative-widgets-triage">Triage</a>, <a href="#initiative-widgets-observe">Observability</a>, <a href="#initiative-shared-group">Shared group</a>\.</p>' \
  "$(card initiative-widgets-audit)" "an indirect dependent counts too, and names its initiatives"
expect_grep '<details id="initiative-widgets-audit-waiting" class="show-all" data-remember><summary>Workstreams of other initiatives waiting: 2</summary>' \
  "$(card initiative-widgets-audit)" "the workstreams are listed on request"
expect_grep '<p class="impact">1 unfinished workstream of another initiative waits on its work, 1 directly, of <a href="#initiative-widgets-loop-b">Loop B</a>\.</p>' \
  "$(card initiative-widgets-loop-a)" "a cycle ends the count and never counts the start"
expect_grep "<p>Nothing waits on it, and it waits on nothing that is recorded in the charts that were read; $unread\\.</p>" \
  "$(card initiative-widgets-quiet)" "a card with no link says so, naming the chart that was not read"
expect_grep "<p class=\"impact\">No unfinished workstream of another initiative waits on its work in the charts that were read; 1 more may, through a link of unknown state; $unread\\.</p>" \
  "$(card initiative-widgets-probe)" "what waits only through a link of unknown state is counted apart"
expect_grep "<p class=\"impact\">No unfinished workstream of another initiative waits on its work in the charts that were read; $unread\\. 1 of its own workstreams waits on others of its own\\.</p>" \
  "$triage" "a card nothing of another initiative waits on says so, and counts its own apart"
expect_grep '<p class="impact">2 unfinished workstreams of other initiatives wait on its work, 1 directly, of <a href="#initiative-widgets-triage">Triage</a>, <a href="#initiative-shared-group">Shared group</a>\.</p>' \
  "$(card initiative-widgets-"$SECRET")" "the unpublished prerequisite's card says what waits on it, through a Needs too"
expect_grep '<p class="impact">No unfinished workstream of another initiative waits on its work; 1 more may, through a link of unknown state\.</p>' \
  "$broken" "the card of a chart that cannot be read counts what waits on it through a link to it"
legacy="$(card initiative-widgets-legacy)"
expect_grep '<h5>Of finished work</h5>.*<li id="link-legacy-l1"><span class="tag">its work is finished</span>.*rests on: it is not delivered' \
  "$legacy" "a link of finished work stands apart with its evidence, never as blocking"
refuse_grep 'data-f-dependency=|link-blocking' "$legacy" "and sets no filter value"
refuse_grep 'link-legacy-l1' "$(card initiative-widgets-ops)" "nor waits on its prerequisite"

# --- the dependency filter (R15) --------------------------------------------------------------
expect_grep 'data-f-dependency="waiting unknown-prerequisite suggested"' "$triage" "triage's values"
expect_grep 'data-f-dependency="waiting waited-on suggested"' "$(card initiative-widgets-observe)" "observe's"
expect_grep '<li data-dim="dependency" data-name="Dependency"><ul><li data-value="waiting" data-held>waiting on a prerequisite' \
  "$roadmap" "the bar filters by dependency"
row_attrs="$(grep -o '<div class="lc-row" id="lc-initiative-widgets-triage"[^>]*>' <<< "$roadmap" | sed 's#^<div class="lc-row" id="[^"]*" ##')"
card_attrs="$(grep -o '<article class="init" id="initiative-widgets-triage"[^>]*>' <<< "$roadmap" | sed 's#^<article class="init" id="[^"]*" ##')"
[ -n "$row_attrs" ] && [ "$row_attrs" = "$card_attrs" ] || fail "the Lifecycle row filters as its card"

# --- text stays text; every id once -----------------------------------------------------------
refuse_grep '<img src=x|<script>alert' "$roadmap" "a hostile title or reason is never markup"
expect_grep '&lt;script&gt;alert\(2\)&lt;/script&gt;' "$(row link-triage-l8)" "the reason reads as text"
dups="$(grep -o ' id="[^"]*"' <<< "$roadmap" | sort | uniq -d)"
[ -z "$dups" ] || fail "ids twice on the page: $dups"

# --- the chart nobody ranked or published is named on Roadmap only (R17) ---------------------
run_fr out triage batches "${scope[@]}" --publish; require_exit 0 "$out"
[ -s "$world/published.html" ] || fail "the publish command got no copy: $out"
expect_grep "$SECRET" "$triage" "Roadmap names it as the far end of a link"
leaks="$(grep -rlF -e "$SECRET" -e "$SECRET_TITLE" "$state" "$world/published.html" | grep -v '/roadmap.html$')"
[ -z "$leaks" ] || fail "the unpublished chart is named in $leaks"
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

# --- no clone here: the published indexes stand in (R13) -------------------------------------
bare="$world/bare" && mkdir -p "$bare/elsewhere" && cp "$state/facts.json" "$state/judgements.yaml" "$bare/"
cd "$bare/elsewhere" || fail "cd"
run_fr out triage overview --repo example-org/widgets --dir "$bare"; require_exit 0 "$out"
cd - >/dev/null || fail "cd back"
flat="$(tr '\n' ' ' < "$bare/roadmap.html")"
triage="$(card initiative-widgets-triage)"
expect_grep 'Its links are read from the published index on widgets#10, as its chart was not read: links from charts that are not published may be missing\.' \
  "$triage" "the card says where its links come from and what may be missing"
expect_grep '<span class="pill link-blocking">blocking</span> <code>triage#S2</code>.*needs <code>S2 of widgets#20</code>.*a prerequisite in the published index on widgets#10, which gives no reason.*rests on: it is not delivered' \
  "$(row link-widgets-10-l2)" "a disclosed prerequisite is judged by its issue"
expect_grep '<span class="pill link-unknown">unknown</span>.*a chart the index does not disclose.*rests on: the published index does not disclose its target, a chart with no issue' \
  "$(row link-widgets-10-l8)" "an undisclosed one is unknown and says why"
expect_grep '<span class="pill link-proposed">suggested</span>.*a suggestion in the published index on widgets#10' \
  "$(row link-widgets-10-l6)" "a suggestion in the index is one"
refuse_grep "$SECRET" "$(cat "$bare/roadmap.html")" "an index never names a chart with no issue"
echo "ok: roadmap-dependencies"
