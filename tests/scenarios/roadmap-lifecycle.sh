#!/usr/bin/env bash
# Rows roadmap-lifecycle-stages, roadmap-merged-not-verified and roadmap-counts-once (spec
# 2027-01-batch-roadmap-lifecycle R1-R8, R15, R16): `fr triage overview` of the installed fr,
# run in a clone whose origin names the scope's repo and whose fetched default branch holds a
# chart with a sub-feature nobody delivered. The facts (fixtures/lifecycle-facts.py) hold work at
# every stage: a held gate, a counted pass, a pass that does not count, labels not read, an issue
# awaiting its walk, a delivered draft, a draft whose run cursor was not read, a closed issue with
# no merged pull request, a nested epic, a shared issue, a parked initiative at Building, and an
# unknown workstream beside one under way, beside one planned and beside finished ones. Each card
# shows its main stage, its breakdown and its workstreams by stage; Lifecycle lists each
# initiative that is not completed once under its main stage and the completed ones apart; a
# held gate keeps its initiative out of Completed, and nothing reads Verified without a counted
# pass; a second render gives the same bytes but for its render time. How the page behaves in a
# browser is unit-tested under node and seen in the browser evidence. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
state="$world/state"
mkdir -p "$state"
scope=(--repo example-org/widgets --dir "$state")

# --- the clone: origin names example-org/widgets; its fetched main holds one chart -----------
git symbolic-ref HEAD refs/heads/main || fail "HEAD to main"
git init -q --bare -b main "$world/origin.git" || fail "bare origin"
git remote add origin https://github.com/example-org/widgets.git
git config url."$world/origin.git".pushInsteadOf https://github.com/example-org/widgets.git
mkdir -p "$ART/epics"
cat > "$ART/epics/explore.md" <<'MD'
---
fr_schema: 2
---
# Explore chart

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
| S1 | first | | | The first. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
None.
MD
git add -A && git commit -qm chart || fail "chart commit"
git push -q -u origin main || fail "chart push"
git remote set-head origin main >/dev/null

# --- the state: facts, and a ranking at schema 23 ---------------------------------------------
"$(candidate_python)" "$here/fixtures/lifecycle-facts.py" "$state/facts.json" \
  || fail "lifecycle facts"
{
  printf 'schema: 23\nranked_at: 2026-12-30\ntiers: [{n: 1, title: Now}]\nissues:\n'
  printf '  "widgets#1": {tier: 1, kind: parked, detail: waits on a vendor}\n'
  for n in 2 3 4 5 6 7 8 9 10 11 12 13 20 21 30; do printf '  "widgets#%s": {tier: 1}\n' "$n"; done
  cat <<'YAML'
features:
  - {rank: 1, title: Under way, ids: ["widgets#2", "widgets#14"]}
  - {rank: 2, title: Not started, ids: ["widgets#1", "widgets#15"]}
  - {rank: 3, title: Finished beside unknown, ids: ["widgets#8", "widgets#16"]}
  - {rank: 4, title: In review, ids: ["widgets#3", "widgets#4"]}
  - {rank: 5, title: Gate held, ids: ["widgets#7"]}
  - {rank: 6, title: Verified work, ids: ["widgets#8"]}
  - {rank: 7, title: Pass not counted, ids: ["widgets#9"]}
  - {rank: 8, title: Not recorded, ids: ["widgets#10", "widgets#11"]}
  - {rank: 9, title: Awaiting walk, ids: ["widgets#6", "widgets#13"]}
  - {rank: 10, title: Parked building, ids: ["widgets#5"], parked: waits for the release}
  - {rank: 11, title: Closed by hand, ids: ["widgets#12"]}
  - {rank: 12, title: Shared, ids: ["widgets#2", "widgets#1"]}
  - {rank: 13, title: Outer epic, epic: "widgets#30"}
  - {rank: 14, title: Explore chart, chart: "widgets:explore"}
YAML
} > "$state/judgements.yaml"

run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
roadmap="$(cat "$state/roadmap.html")"
flat="$(tr '\n' ' ' <<< "$roadmap")"
card() {  # card <anchor>: that card's markup
  grep -o "<article class=\"init\" id=\"$1\"[^§]*" <<< "$flat" | sed 's#</article>.*#</article>#'
}
group() {  # group <anchor> <stage>: that card's workstreams at <stage>
  card "$1" | grep -o "<div class=\"ws-group\" data-stage=\"$2\">[^§]*" | sed 's#</div>.*##'
}
lifecycle="$(grep -o '<section role="tabpanel" id="lifecycle"[^§]*' <<< "$flat" \
  | sed 's#</section>.*##')"
[ -n "$lifecycle" ] || fail "no Lifecycle view"
stage_of() {  # stage_of <anchor>: the stage group of Lifecycle that lists its row
  grep -oE '<div class="stage-group" data-stage="[a-z-]+"|<div class="lc-row" id="lc-[^"]+"' \
    <<< "$lifecycle" | awk -v row="<div class=\"lc-row\" id=\"lc-$1\"" '
      /stage-group/ { split($0, a, "\""); stage = a[4] }
      $0 == row { print stage; exit }'
}

# --- each stage, and what proves it (R1, R2) -------------------------------------------------
expect_grep 'widgets#1<' "$(group initiative-not-started planned)" "an open issue nobody started is Planned"
expect_grep 'widgets#2<' "$(group initiative-under-way building)" "a dispatched issue is Building"
review="$(group initiative-in-review in-review)"
expect_grep 'widgets#3<.*its draft.{1,6}s run has delivered' "$review" "a delivered draft is In review"
expect_grep 'widgets#4<' "$review" "a ready pull request is In review"
expect_grep 'widgets#5<.*whether its run delivered was not read' "$(group initiative-parked-building building)" \
  "a draft whose run cursor was not read is Building and says so"
walk="$(group initiative-awaiting-walk merged)"
expect_grep 'widgets#6<.*it awaits its live walk' "$walk" "fr:awaiting-live is Merged, awaiting its walk"
expect_grep 'widgets#13<.*its issue is still open' "$walk" "a merged pull request of an open issue is Merged"
expect_grep 'widgets#7<.*gate:tester is still owed \(#107\)' "$(group initiative-gate-held merged)" \
  "a held gate is Merged and names the gate"
expect_grep 'widgets#8<.*gate:tester passed' "$(group initiative-verified-work verified)" \
  "a counted pass is Verified"
expect_grep 'widgets#9<.*gate:tester is still owed \(#109\)' "$(group initiative-pass-not-counted merged)" \
  "a pass that does not count is the gate owed"
refuse_grep 'data-stage="verified"' "$(card initiative-pass-not-counted)" "a pass that does not count is never Verified"
recorded="$(group initiative-not-recorded merged)"
expect_grep 'widgets#10<.*whether a post-merge check was asked for is not recorded' "$recorded" \
  "labels not read are not recorded"
expect_grep 'widgets#11<.*no post-merge check was asked for' "$recorded" "no gate label asks for nothing"
expect_grep 'widgets#12<.*no merged pull request of it is on record' "$(group initiative-closed-by-hand closed)" \
  "closed work with no merged pull request reads Closed"
expect_grep '<code>S1</code> no issue yet' "$(group initiative-widgets-explore exploring)" \
  "a sub-feature nothing delivered is Exploring"
expect_grep 'widgets#14<.*not collected' "$(group initiative-under-way unknown)" "an issue not collected is Unknown, with why"

# --- main stages and breakdowns (R3, R4) -----------------------------------------------------
for pair in under-way:building not-started:planned finished-beside-unknown:unknown \
  in-review:in-review gate-held:merged pass-not-counted:merged awaiting-walk:merged \
  parked-building:building shared:building widgets-outer:building widgets-inner:building \
  widgets-explore:exploring verified-work:verified not-recorded:merged closed-by-hand:closed; do
  anchor="initiative-${pair%%:*}" stage="${pair##*:}"
  expect_grep "data-f-stage=\"$stage\"" "$(card "$anchor" | head -c 2000)" "$anchor is at $stage"
done
under="$(card initiative-under-way)"
expect_grep '<span class="pill stage-building">Building</span>' "$under" "the main stage beside progress"
expect_grep '1 building · 1 unknown; 1 unknown workstream could change it' "$under" \
  "an unknown workstream beside one under way leaves it at Building and says it could change it"
expect_grep '1 planned · 1 unknown; 1 unknown workstream could change it' "$(card initiative-not-started)" \
  "and beside one planned"
expect_grep '<span class="pill stage-unknown">Unknown</span>' "$(card initiative-finished-beside-unknown)" \
  "beside finished ones it is Unknown"
expect_grep '1 planned · 1 building' "$(card initiative-shared)" "a shared issue counts on each card"
expect_grep 'widgets#2<' "$(group initiative-shared building)" "the shared issue is a workstream of both"
expect_grep 'widgets#20</a> Inner epic · <a href="#initiative-widgets-inner">' "$(group initiative-widgets-outer building)" \
  "a nested epic takes its own card's main stage and links to it"

# --- a held gate keeps an initiative out of Completed; unrecorded does not (R8) ---------------
held="$(card initiative-gate-held)"
expect_grep 'data-f-progress="open"' "$held" "a held gate keeps it open"
expect_grep 'Not completed: the merged work of .*widgets#7.* \(#107\) still owes gate:tester' "$held" \
  "and the card names the gate and the work"
expect_grep 'data-f-progress="completed"' "$(card initiative-not-recorded)" "unrecorded verification does not hold it"
expect_grep 'Whether a post-merge check was asked for is not recorded for 1 of its workstreams' \
  "$(card initiative-not-recorded)" "and the card says how many that concerns"

# --- parking keeps the stage (R7) ------------------------------------------------------------
parked="$(card initiative-parked-building)"
expect_grep '<span class="pill stage-building">Building</span> ?<span class="pill parked">parked</span>' \
  "$parked" "a parked initiative keeps its stage, marked parked beside it"
expect_grep 'data-f-parking="parked"' "$parked" "and stays on the page"
expect_grep 'widgets#1<.*<span class="tag">parked</span>' "$(group initiative-not-started planned)" \
  "a parked issue keeps its stage, marked parked"
expect_grep 'data-f-parking="not-parked"' "$(card initiative-not-started)" \
  "and an unknown workstream beside it leaves the initiative unparked"

# --- Lifecycle, and counts of initiatives (R5, R6) -------------------------------------------
cards="$(grep -o '<article class="init" id="[^"]*"' <<< "$roadmap" | wc -l | tr -d ' ')"
rows="$(grep -o '<div class="lc-row" id="lc-[^"]*"' <<< "$lifecycle" | wc -l | tr -d ' ')"
[ "$cards" = 15 ] && [ "$rows" = 15 ] || fail "each initiative once in each view: $cards cards, $rows rows"
[ "$(grep -o '<div class="lc-row" id="lc-[^"]*"' <<< "$lifecycle" | sort | uniq -d)" = "" ] \
  || fail "an initiative listed twice in Lifecycle"
expect_grep '<b>15</b> initiatives' "$roadmap" "the masthead counts initiatives once"
expect_grep '<b>3</b> completed' "$roadmap" "and the completed ones"
order="$(grep -o '<div class="stage-group" data-stage="[a-z-]*"' <<< "$lifecycle" | sed 's#.*="##; s#"##' | tr '\n' ' ')"
[ "$order" = "exploring planned building in-review merged unknown " ] || fail "stages in order: $order"
for pair in under-way:building shared:building widgets-outer:building not-started:planned \
  gate-held:merged finished-beside-unknown:unknown widgets-explore:exploring; do
  [ "$(stage_of "initiative-${pair%%:*}")" = "${pair##*:}" ] || fail "${pair%%:*} under ${pair##*:} in Lifecycle"
done
completed="$(grep -o '<details id="lc-completed" class="fold"[^§]*' <<< "$lifecycle")"
expect_grep '^<details id="lc-completed" class="fold" data-rev="[0-9a-f]+" data-f-open><summary><h3>Completed</h3> <span class="count">3</span>' \
  "$completed" "the completed ones stand in a closed section of their own"
for done_ in verified-work not-recorded closed-by-hand; do
  expect_grep "id=\"lc-initiative-$done_\"" "$completed" "$done_ is completed"
done
expect_grep '<a href="#initiative-under-way" aria-label="card of Under way">card</a>' "$lifecycle" \
  "a row links to its card, named for a screen reader"
expect_grep '<button type="button" class="lc-expand" hidden>' "$lifecycle" \
  "the control that expands all is hidden until its script shows it"
expect_grep 'role="tablist" aria-label="Roadmap views" hidden><button type="button" role="tab" id="tab-priority" aria-controls="priority" aria-selected="true"' \
  "$roadmap" "Priority is the default view, the tab row shown by its script"
card_attrs="$(card initiative-under-way | grep -o '^<article[^>]*>' | sed 's#^<article class="init" id="[^"]*" ##; s#>$##')"
row_attrs="$(grep -o '<div class="lc-row" id="lc-initiative-under-way"[^>]*>' <<< "$lifecycle" | sed 's#^<div class="lc-row" id="[^"]*" ##; s#>$##')"
[ -n "$card_attrs" ] && [ "$card_attrs" = "$row_attrs" ] || fail "the row and the card carry other attributes: $card_attrs / $row_attrs"

# --- same inputs, same bytes (but for the render time) ---------------------------------------
stamp='s#rendered <time datetime="[^"]*">[^<]*</time>#rendered#'
first="$(sed -e "$stamp" "$state/roadmap.html")"
run_fr out triage overview "${scope[@]}"; require_exit 0 "$out"
[ "$first" = "$(sed -e "$stamp" "$state/roadmap.html")" ] || fail "a second render gives other bytes"
echo "ok: roadmap-lifecycle"
