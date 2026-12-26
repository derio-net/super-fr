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
# These two deliveries predate the chart. Never retrofit an epic key to them.
frozen="$ART/implemented/specs"
mkdir -p "$frozen" || fail 'create archive in fixture'
for child in 1 2; do
  printf -- '---\nfr_schema: 4\n---\n# Frozen child %s\n\n## Implementation Plans\n' \
    "$child" > "$frozen/2026-11-20-signal-$child-design.md" || fail 'write frozen spec'
done
git add "$frozen" && git commit -qm 'chore(s): freeze first two fictional children' || fail 'freeze specs'
run_fr out epic create "$slug" --title 'Signal routes'
require_exit 0 "$out"
chart="$ART/epics/$slug.md"
# A separate issue-free pair exercises the local archived-spec rule.
printf -- '---\nfr_schema: 4\nepic: %s#S6\n---\n# Signal formats\n\n## Implementation Plans\n' \
  "$slug" > "$frozen/2026-12-01-formats-design.md" || fail 'write linked archive'
git add "$frozen/2026-12-01-formats-design.md" &&
  git commit -qm 'chore(s): archive linked formats spec' || fail 'freeze linked spec'
frozen_commit="$(git rev-parse HEAD)" || fail 'locate frozen baseline'

# A write may succeed on disk but fail to commit. Do not lose that warning in out.
journal_committed() {
  require_exit 0 "$out"
  refuse_grep 'fr: not committed' "$out" 'journal entry was not committed'
  expect_grep 'fr: committed ' "$out" 'missing journal commit receipt'
}

brief='Chart the signal routes at example.invalid.
Keep the archive and replay boundaries; chart collection, routing and then receipts.'
run_fr out journal add --scope epic --slug "$slug" --kind discovery --input \
  --id epic-input --title 'Fictional redacted input' --body="$brief"
journal_committed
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
  journal_committed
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
| S1 | archive | #1653 | | Store signals. |
| S2 | replay | #1654 | S1 | Replay signals. |
| S3 | collection | #1655 | S1, S2 | Collect signals. |
| S4 | routing | #1656 | S3 | Route signals. |
| S5 | receipts | #1730 | S4 | Deliver receipts. |
| S6 | formats | | | Define signal formats. |
| S7 | validation | | S6 | Validate the recorded formats. |
| S8 | exporting | | S7 | Export validated signals. |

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
journal_committed
run_fr out journal add --scope spec --slug "$source_slug" --kind decision \
  --id operator-decisions-r1 --title 'Recorded signal rules' --body="$source_notes
$legacy"
journal_committed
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
expect_grep 'S5 needs cannot read #1656: S4 \(routing\)' "$out" 'receipts wait on routing, not the epic parent'
run_fr out epic check "$slug" --offline --ready S8
require_exit 1 "$out"
expect_grep 'S8 needs S7 \(validation\) is not delivered' "$out" 'export waits for local validation'
run_fr out epic check "$slug" --offline --ready S2
require_exit 1 "$out"
expect_grep 'S2 needs cannot read #1653: S1 \(archive\)' "$out" 'unknown archive issue blocks replay'
run_fr out epic check "$slug" --offline --ready S3
require_exit 1 "$out"
expect_grep 'S3 needs cannot read #1653: S1 \(archive\)' "$out" 'unknown archive issue blocks collection'
expect_grep 'S3 needs cannot read #1654: S2 \(replay\)' "$out" 'unknown replay issue blocks collection'
run_fr out epic check "$slug" --offline --ready S7
require_exit 0 "$out"
run_fr out epic check "$slug" --offline --ready S6
require_exit 0 "$out"
run_fr out epic status "$slug" --offline
require_exit 0 "$out"
expect_grep 'S6 +formats +no issue +2026-12-01-formats-design\.md \(archived\)' "$out" \
  'S6 is already delivered even though the readiness check passed'
expect_grep 'S7 +validation +no issue +— +— +—$' "$out" 'the eligible S7 has no work to resume'
git diff --exit-code "$frozen_commit" -- "$frozen" || fail 'conversion changed a frozen spec'

# Only the chart is ours to commit. A fresh reader must recover every journal entry.
git add "$chart" && git commit -qm 'chore(s): record the signal chart' -- "$chart" || fail 'commit chart'
# The clone's default branch is the chart branch, where fr never commits: use another.
git clone -q --no-local . "$scratch/review" && cd "$scratch/review" &&
  git switch -qc feat/review-signals || fail 'open clean chart checkout'
run_fr out epic check "$slug" --offline
require_exit 0 "$out"
"$(candidate_python)" -P - "$chart" "$journal" "$source_ref" <<'PY' || fail 'recover chart provenance'
from pathlib import Path
import sys
from fr.epic.model import parse_epic
from fr.journal.model import parse_journal

chart, journal, source = sys.argv[1:]
epic = parse_epic(Path(chart).read_text())
entries = {e.id: e for e in parse_journal(Path(journal).read_text())}
assert [(s.issue, list(s.needs)) for s in epic.sub_features[:5]] == [
    ("#1653", []), ("#1654", ["S1"]), ("#1655", ["S1", "S2"]), ("#1656", ["S3"]), ("#1730", ["S4"])
]
expected = {f"D{n}": (f"carried-{n}", f"D{n}: Retain signal rule {n}.") for n in range(1, 16)}
expected["D16"] = ("imported-zero-v2", "D0 maps to D16: collection never routes signals.")
expected["D17"] = ("imported-split", "Source label Split becomes D17.")
assert {d.id: (d.journal, entries[d.journal].body) for d in epic.decisions} == expected
assert all(entries[d.journal].imported == source for d in epic.decisions)
assert all(entries[d.journal].decided_by is None for d in epic.decisions)
assert entries["imported-zero-v2"].supersedes == "imported-zero"
assert entries["imported-zero"].imported == source
assert entries["imported-zero"].body == "Source label D0 becomes D16."
PY

# An answer fr cannot read is written as the operator's, but the chart must stay blocked.
FR_HARNESS=hermes run_fr out journal add --scope epic --slug "$slug" --kind decision \
  --id unread-answer --title 'Unread choice' --body 'Q1: a claim no transcript backs.' --answered-by operator
journal_committed
expect_grep 'unread-answer: .answered_by: operator. recorded unverified on hermes' "$out" \
  'an unreadable answer is announced'
expect_grep 'fr could not read the session to verify it' "$(cat "$journal")" \
  'the entry says it is unverified'
run_fr out epic check "$slug" --offline
require_exit 1 "$out"
expect_grep 'decision-orphan: decision entry .unread-answer. is named by no row' "$out" 'an unread answer blocks the chart'
run_fr out epic check "$slug" --offline --ready S7
require_exit 1 "$out"
refuse_grep 'S7 needs' "$out" 'only the unread answer blocks S7'

# Exercise a real exit-zero commit failure in the throwaway clone, not the chart above.
GIT_AUTHOR_NAME='' run_fr out journal add --scope epic --slug "$slug" --kind discovery \
  --id pending-note --title 'Uncommitted observation' --body 'Keep this entry for recovery.'
require_exit 0 "$out"
expect_grep 'fr: not committed' "$out" 'a failed commit must be reported even on success'
refuse_grep 'default branch' "$out" 'the commit must fail on the missing author, not on the branch'
if (journal_committed) >/dev/null 2>&1; then fail 'accepted an uncommitted journal entry'; fi
expect_grep 'id=pending-note ' "$(cat "$journal")" 'recover the existing append without repeating it'
git diff --quiet HEAD -- "$journal"
[ "$?" -eq 1 ] || fail 'the failed commit should leave the journal pending'
echo 'ok: wayfinding decision trail (no operator proof)'
