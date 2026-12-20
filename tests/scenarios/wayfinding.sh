#!/usr/bin/env bash
# wayfinding-decision-trail / epic-wayfinding-skill: installed discovery, fictional
# conversion and offline readiness. No fixture claims an interactive operator answer.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

run_fr out skills
require_exit 0 "$out"
verbs="$(printf '%s\n' "$out" | awk '$1 == "fr-wayfinding" { getline; print; exit }')"
expect_grep 'fr epic .*create.*check' "$verbs" 'the installed wayfinding entry gives chart commands'
expect_grep 'fr journal .*add' "$verbs" 'the same entry explains where to record decisions'

scratch="$(mktemp -d)" || fail 'make scratch directory'
trap 'rm -rf -- "$scratch"' EXIT
printf '%s\n' 'Fictional signal routing' > README.md
git add README.md && git commit -qm 'chore(s): seed' || fail 'seed commit'
git init -q --bare -b main "$scratch/origin.git" &&
  git remote add origin "$scratch/origin.git" && git push -q origin HEAD:main &&
  git remote set-head origin main && git switch -qc feat/chart-signals || fail 'local origin and chart branch'

slug=signal-routes
source_slug=2026-11-19-signal-notices
source_ref="spec:$source_slug#operator-decisions-r1"
run_fr out epic create "$slug" --title 'Signal routes'
require_exit 0 "$out"
chart="$ART/epics/$slug.md"
frozen="$ART/implemented/specs"
mkdir -p "$frozen" || fail 'create archive in fixture'
for child in 1 2; do
  printf -- '---\nfr_schema: 4\nepic: %s#S%s\n---\n# Frozen child %s\n\n## Implementation Plans\n' \
    "$slug" "$child" "$child" > "$frozen/2026-11-20-signal-$child-design.md"
done
git add "$frozen" && git commit -qm 'chore(s): freeze first two fictional children' || fail 'freeze specs'
frozen_commit="$(git rev-parse HEAD)" || fail 'locate frozen baseline'

brief='Chart the signal routes at example.invalid.
Keep the archive and replay boundaries; chart collection, routing and then receipts.'
run_fr out journal add --scope epic --slug "$slug" --kind discovery --input \
  --id epic-input --title 'Fictional redacted input' --body="$brief"
require_exit 0 "$out"
run_fr out journal render --scope epic --slug "$slug"
require_exit 0 "$out"
expect_grep 'input=true' "$out" 'the redacted brief was written as epic input'
expect_grep '^Chart the signal routes at example\.invalid\.$' "$out" 'the rendered input keeps the first line'
expect_grep '^Keep the archive and replay boundaries; chart collection, routing and then receipts\.$' "$out" \
  'the rendered input keeps the second line'

# Append via the CLI. The chart check, not the append, checks that the import resolves.
import_decision() {
  run_fr out journal add --scope epic --slug "$slug" --kind decision \
    --imported "$source_ref" "$@"
  require_exit 0 "$out"
}
import_decision --id imported-zero --title 'Carry D0 as D16' --body 'Source label D0 becomes D16.'
cat > "$chart" <<'MD'
---
fr_schema: 1
---
# Signal routes

## Brief
Deliver signal routing in independent slices. Source labels #1657 and #1659 are related work only.

## Vocabulary
A signal is an event; a receipt acknowledges its route.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D16 | Keep collection separate from routing (source D0). | imported-zero |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | archive | | | Store signals (source #1653). |
| S2 | replay | | S1 | Replay signals (source #1654). |
| S3 | collection | | S2 | Collect signals (source #1655). |
| S4 | routing | | S2 | Route signals (source #1656). |
| S5 | receipts | | S4 | Deliver receipts (source #1730). |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|
| Q1 | How long may a route stay open? | S4 |

## Non-goals
No redesign of the frozen archive or replay features. Neither the source parent #1652 nor #1658 is a dependency.
MD
run_fr out epic check "$slug" --offline
require_exit 1 "$out"
expect_grep 'decision-import-dangling:.*D16.*operator-decisions-r1' "$out" 'check refuses the missing source entry'

source_notes='Keep collection separate from routing (D0). A receipt is a separate deliverable (Split).'
legacy=$(for n in {1..15}; do printf 'D%s: Retain signal rule %s.\n' "$n" "$n"; done)
run_fr out journal add --scope spec --slug "$source_slug" --kind discovery --input \
  --id example-input --title 'Fictional source discovery' --body 'Document the recorded signal rules.'
require_exit 0 "$out"
run_fr out journal add --scope spec --slug "$source_slug" --kind decision \
  --id operator-decisions-r1 --title 'Recorded signal rules' --body="$source_notes
$legacy"
require_exit 0 "$out"
run_fr out journal render --scope spec --slug "$source_slug"
require_exit 0 "$out"
expect_grep 'operator-decisions-r1' "$out" 'the named source entry exists'
expect_grep 'Keep collection separate from routing \(D0\).*deliverable \(Split\)' "$out" 'inspect actual source text'
run_fr out epic check "$slug" --offline
require_exit 0 "$out"

journal="$ART/journals/epics/$slug.md"
cp "$journal" "$scratch/before-conflict" || fail 'save journal before refused append'
run_fr out journal add --scope epic --slug "$slug" --kind decision --id double-claim \
  --title 'Conflicting attribution is never evidence' --imported "$source_ref" --answered-by operator
require_exit 2 "$out"
expect_grep 'imported.*decided_by.*exclusive' "$out" 'import cannot claim an operator answer'
cmp -s "$journal" "$scratch/before-conflict" || fail 'a refused claim changed the journal'

# Preserve the old D1–D15 row IDs and their individual journal pointers. The
# fictional source contains the full old decision list in one entry.
for n in {1..15}; do
  import_decision --id "carried-$n" --title "Carry D$n unchanged" --body "D$n: Retain signal rule $n."
  printf '| D%s | Retain signal rule %s. | carried-%s |\n' "$n" "$n" "$n"
done > "$scratch/existing-decisions"
awk -v older="$scratch/existing-decisions" '
  /^\| D16 / {
    while ((getline row < older) > 0) print row
    close(older)
  }
  { print }
' "$chart" > "$scratch/baseline.md" || fail 'stage chart with existing decisions'
cp "$scratch/baseline.md" "$chart" || fail 'write chart with existing decisions'
run_fr out epic check "$slug" --offline
require_exit 0 "$out"

import_decision --id imported-split --title 'Carry Split as D17' --body 'Source label Split becomes D17.'
import_decision --id imported-zero-v2 --supersedes imported-zero \
  --title 'Clarify the scope of source D0' --body 'D0 maps to D16: collection never routes signals.'
awk '
  /^\| D16 / {
    print "| D16 | Collection never routes signals (source D0). | imported-zero-v2 |"
    print "| D17 | Deliver receipts separately (source Split). | imported-split |"
    next
  }
  { print }
' "$scratch/baseline.md" > "$chart" || fail 'map chart decisions'
awk '/^\| D([1-9]|1[0-5]) /' "$chart" > "$scratch/preserved"
cmp -s "$scratch/existing-decisions" "$scratch/preserved" || fail 'conversion changed existing decision IDs or rows'
run_fr out epic check "$slug" --offline
require_exit 0 "$out"
run_fr out journal render --scope epic --slug "$slug"
require_exit 0 "$out"
expect_grep 'id=imported-zero-v2 .*supersedes=imported-zero' "$out" 'the superseding entry keeps the original trail'
expect_grep 'id=imported-split .*imported=spec:.*#operator-decisions-r1' "$out" 'the Split import keeps its provenance'
run_fr out epic check "$slug" --offline --ready S4
require_exit 1 "$out"
expect_grep 'Q1 blocks S4:' "$out" 'an unanswered question blocks its child'
run_fr out epic check "$slug" --offline --ready S5
require_exit 1 "$out"
expect_grep 'S5 needs S4 \(routing\) is not delivered' "$out" 'receipts wait on routing, not the epic parent'
run_fr out epic check "$slug" --offline --ready S3
require_exit 0 "$out"
run_fr out epic check "$slug" --offline --ready S2
require_exit 0 "$out"
run_fr out epic status "$slug" --offline
require_exit 0 "$out"
expect_grep 'S1 +archive +no issue +2026-11-20-signal-1-design\.md \(archived\)' "$out" 'S1 is already delivered'
expect_grep 'S2 +replay +no issue +2026-11-20-signal-2-design\.md \(archived\)' "$out" \
  'S2 is already delivered even though the readiness check passed'
expect_grep 'S3 +collection +no issue +— +— +—$' "$out" 'the eligible S3 has no work to resume'
git diff --exit-code "$frozen_commit" -- "$frozen" || fail 'conversion changed a frozen spec'
echo 'ok: wayfinding decision trail (no operator proof)'
