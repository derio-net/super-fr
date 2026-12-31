#!/usr/bin/env bash
# Relationships across charts (spec 2026-12-batch-epic-relationships R4-R11). Three charts and an
# overview under `repo`: from a child's issue `fr epic child` names `fr epic links`, which shows
# the overview, the other part and the reasons; a child held by a binding prerequisite beside a
# free child whose target is delivered in a closed chart; an unreadable target, a cycle and a
# broken reference are refused by `fr epic check`. Then, on a recording issue store, never a
# real forge: a part of the unpublished overview is published without naming it, the overview
# is published, and the part's index is behind until it is refreshed.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

echo seed > README.md
git add -A && git commit -qm "chore(s): seed" || fail "seed commit"
git switch -qc feat/x || fail "branch"
git remote add origin https://example.invalid/example-org/widgets.git || fail "origin"

# chart <slug> <title> <S1 issue> <S2 issue> <relationship rows>: a chart at schema 2, with two
# operator decisions in its journal. S2 Needs S1 inside the chart.
chart() {
  local slug="$1" title="$2" s1="$3" s2="$4" rows="$5" table=""
  if [ -n "$rows" ]; then
    table="## Relationships
| ID | Kind | From | To | Why | Decision |
|----|------|------|----|-----|----------|
$rows
"
  fi
  mkdir -p "${ART}/epics" "${ART}/journals/epics"
  cat > "${ART}/epics/$slug.md" <<MD
---
fr_schema: 2
---
# $title

## Brief
$title, in one paragraph.

## Vocabulary
Words.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Read the other contract. | d1 |
| D2 | Keep one queue. | d2 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | $slug-one | $s1 | | The first part. |
| S2 | $slug-two | $s2 | S1 | The second part. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

$table## Non-goals
None.
MD
  local journal="${ART}/journals/epics/$slug.md"
  printf '<!-- fr:journal-schema=7 -->\n# Journal: %s\n' "$slug" > "$journal"
  for id in d1 d2; do
    printf '\n<!-- fr:journal kind=decision scope=epic id=%s created=2026-12-30T10:00:00+00:00 decided_by=operator -->\n### %s · decision · Operator answer\n' \
      "$id" "$id" >> "$journal"
  done
}

chart ops "Operations" "" "" ""
chart observe "Observability" "#21" "#22" \
  "| L1 | part-of | | epic:ops | Observation is one part. | |"
chart triage "Triage" "#11" "#12" \
  "| L1 | part-of | | epic:ops | The overview explains the split. | |
| L2 | needs | S2 | epic:observe#S2 | Reads its observation contract. | D1 |
| L3 | needs | S1 | epic:legacy#S1 | Builds on the old intake. | D2 |"
chart legacy "Legacy intake" "" "" ""
mkdir -p "${ART}/implemented/epics" "${ART}/implemented/specs"
mv "${ART}/epics/legacy.md" "${ART}/implemented/epics/legacy.md" || fail "close legacy"
printf -- '---\nfr_schema: 2\nepic: legacy#S1\n---\n# Old intake\n\n## Implementation Plans\n' \
  > "${ART}/implemented/specs/2026-10-01-legacy-one-design.md"

git add -A && git commit -qm "chore(s): the charts" || fail "charts commit"
run_fr out epic check --offline
require_exit 0 "$out"
expect_grep 'observe, ops, triage ok' "$out" "every live chart passes"

# --- from a child's issue to its chart's relationships ---------------------------------------
run_fr out epic child 12 --no-fetch
require_exit 0 "$out"
expect_grep '^epic: triage#S2$' "$out" "#12 is triage#S2"
expect_grep '^relationships: fr epic links triage$' "$out" "child names the links command"
run_fr out epic child 21 --no-fetch
expect_grep '^relationships: fr epic links observe$' "$out" "a chart another names gets the hint"

run_fr out epic links triage --offline
require_exit 0 "$out"
expect_grep '^triage: Triage \(.*/epics/triage.md, no issue\)$' "$out" "the chart heads its links"
expect_grep '^overview:$' "$out" "the overview group"
expect_grep '^  triage#L1: triage part-of ops — The overview explains the split\.$' "$out" "the overview row"
expect_grep '^other charts of ops:$' "$out" "the siblings group"
expect_grep '^    observe: Observability ' "$out" "the sibling chart"
expect_grep 'triage#L2: triage#S2 \(#12\) needs observe#S2 \(#22\) \[unknown\] — Reads its observation contract\. \(decision D1: Read the other contract\.\)' \
  "$out" "the binding prerequisite, its reason, its decision and its state"
expect_grep 'triage#L3: triage#S1 \(#11\) needs legacy#S1 \[satisfied\]' "$out" \
  "a target delivered in a closed chart is satisfied"
refuse_grep '^parts:$' "$out" "an empty group is left out"

run_fr out epic links observe --offline
expect_grep '^dependents:$' "$out" "observe sees who needs it"
run_fr out epic links --json --offline
require_exit 0 "$out"
expect_grep '"schema": 1' "$out" "the JSON contract is versioned"
expect_grep '"id": "triage#S2>S1"' "$out" "same-chart Needs are links too"
git status --porcelain | grep -q . && fail "fr epic links wrote something"

# --- the held child and the free one --------------------------------------------------------
run_fr out epic check triage --ready S2 --offline
require_exit 1 "$out"
expect_grep 'not-ready: L2: S2 needs observe#S2 \(Reads its observation contract\.\): cannot read #22' \
  "$out" "S2 is held by its prerequisite in another chart"
run_fr out epic check triage --ready S1 --offline
require_exit 0 "$out"

# --- an unreadable target, a cycle and a broken reference ------------------------------------
printf 'no front matter\n' > "${ART}/epics/broken.md"
sed -i.bak 's/| L3 | needs | S1 | epic:legacy#S1 |/| L3 | needs | S1 | epic:broken#S1 |/' "${ART}/epics/triage.md"
rm -f "${ART}/epics/triage.md.bak"
run_fr out epic check triage --offline
require_exit 1 "$out"
expect_grep 'relationship-target-unreadable: line [0-9]+: L3 names chart broken' "$out" \
  "a row to an unreadable chart is refused"
run_fr out epic links triage --offline
expect_grep 'cannot read epic broken .*a relationship from it may be missing' "$out" \
  "links warns of a chart it cannot read"
rm "${ART}/epics/broken.md"
sed -i.bak 's/epic:broken#S1/epic:nosuch#S1/' "${ART}/epics/triage.md"
rm -f "${ART}/epics/triage.md.bak"
run_fr out epic check triage --offline
require_exit 1 "$out"
expect_grep 'relationship-target-missing: line [0-9]+: L3 names chart nosuch' "$out" \
  "a row to a chart that is not there is refused"
sed -i.bak 's/epic:nosuch#S1/epic:legacy#S1/' "${ART}/epics/triage.md"
rm -f "${ART}/epics/triage.md.bak"

chart observe "Observability" "#21" "#22" \
  "| L1 | part-of | | epic:ops | Observation is one part. | |
| L2 | needs | S1 | epic:triage#S2 | Waits for triage. | D1 |"
run_fr out epic check --offline
require_exit 1 "$out"
expect_grep 'observe: relationship-cycle: .*observe#S1 -> triage#S2 -> observe#S2 -> observe#S1' "$out" \
  "a cycle fails the chart it passes through"
expect_grep 'triage: relationship-cycle: ' "$out" "and every other chart on it"
sed -i.bak 's/| Waits for triage. | D1 |/| Waits for triage. | |/' "${ART}/epics/observe.md"
rm -f "${ART}/epics/observe.md.bak"
run_fr out epic check --offline
require_exit 0 "$out"

# --- the forge half: publish a part, then its overview -----------------------------------
git add -A && git commit -qm "chore(s): observe only suggests" || fail "observe commit"
origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" && git remote set-url origin "$origin" \
  && git push -q origin HEAD:main && git remote set-head origin main \
  || fail "local default branch"
"$(candidate_python)" "$here/fixtures/epics/links.py" || fail "the published index and its refresh"
echo "ok: epic-links"
