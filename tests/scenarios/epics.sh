#!/usr/bin/env bash
# Rows epic-artifact-kind, epic-decisions-journal, epic-spec-link, epic-issue-index and
# epic-close-invariant, offline halves (spec 2026-11-29-epics-architect R1, R6, R9, R10, R19,
# R26). A fixture repo: `fr epic create` writes an empty epic, two operator decisions back
# its rows, `fr epic check` passes offline, a broken decision link is refused naming the
# row, a spec carrying `epic: demo#S2` is refused as not ready while S1 is undelivered and
# passes once S1's spec is archived, `fr validate artifacts` accepts the tree, and `fr epic
# close` refuses while S2 is undelivered. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

echo seed > README.md
git add -A && git commit -qm "chore(s): seed" || fail "seed commit"
git switch -qc feat/x || fail "branch"

# --- create ---------------------------------------------------------------------------
run_fr out epic create demo --title "Demo"
require_exit 0 "$out"
[ -f ${ART}/epics/demo.md ] || fail "create wrote no epic file"
head -1 ${ART}/journals/epics/demo.md | grep -q 'fr:journal-schema=6' \
  || fail "the journal was not stamped at schema 6 (the journal kind's current version)"
run_fr out epic create demo
require_exit 2 "$out"
expect_grep 'already exists' "$out" "a second create of the slug is refused"
run_fr out epic create 2026-11-30-demo
require_exit 2 "$out"

# --- two operator decisions back two rows ---------------------------------------------
cat > ${ART}/epics/demo.md <<'MD'
---
fr_schema: 1
---
# Demo

## Brief
One brief paragraph.

## Vocabulary
Words.

## Decisions
| ID | Decision | Journal |
|----|----------|---------|
| D1 | Use X. | d1 |
| D2 | Use Y. | d2 |

## Sub-features
| ID | Slug | Issue | Needs | Builds |
|----|------|-------|-------|--------|
| S1 | first | | | The first part. |
| S2 | second | | S1 | The second part. |

## Open questions
| ID | Question | Blocks |
|----|----------|--------|

## Non-goals
None.
MD
# The entries are written by hand: `--answered-by operator` is verified against a harness
# transcript this fixture does not have.
for id in d1 d2; do
  printf '\n<!-- fr:journal kind=decision scope=epic id=%s created=2026-11-30T10:00:00+00:00 decided_by=operator -->\n### %s · decision · Operator answer %s\n' \
    "$id" "$id" "$id" >> ${ART}/journals/epics/demo.md
done
run_fr out epic check demo --offline
require_exit 0 "$out"
expect_grep 'demo ok' "$out" "a clean epic passes"

# --- a broken decision link is refused, naming the row --------------------------------
sed -i.bak 's/| D2 | Use Y. | d2 |/| D2 | Use Y. | gone |/' ${ART}/epics/demo.md
rm -f ${ART}/epics/demo.md.bak
run_fr out epic check demo --offline
require_exit 1 "$out"
expect_grep 'decision-entry-missing.*D2' "$out" "the refusal names the row"
sed -i.bak 's/| D2 | Use Y. | gone |/| D2 | Use Y. | d2 |/' ${ART}/epics/demo.md
rm -f ${ART}/epics/demo.md.bak
run_fr out epic check demo --offline
require_exit 0 "$out"

# --- the spec link and the ready check ------------------------------------------------
mkdir -p ${ART}/specs ${ART}/implemented/specs
printf -- '---\nfr_schema: 2\nepic: demo#S2\n---\n# Second\n\n## Implementation Plans\n' \
  > ${ART}/specs/2026-11-30-second-design.md
run_fr out epic check demo --ready S2 --offline
require_exit 1 "$out"
expect_grep 'S2 needs S1 \(first\) is not delivered' "$out" "S2 is refused while S1 is undelivered"
printf -- '---\nfr_schema: 2\nepic: demo#S1\n---\n# First\n\n## Implementation Plans\n' \
  > ${ART}/implemented/specs/2026-10-01-first-design.md
run_fr out epic check demo --ready S2 --offline
require_exit 0 "$out"
run_fr out epic status demo --offline
require_exit 0 "$out"
expect_grep 'S1 +first +no issue +2026-10-01-first-design.md \(archived\)' "$out" \
  "status names the archived spec of S1"

# --- a spec whose key names no epic is refused, once, under no epic ---------------------
printf -- '---\nfr_schema: 2\nepic: nosuch#S1\n---\n# Stray\n\n## Implementation Plans\n' \
  > ${ART}/specs/2026-11-30-stray-design.md
run_fr out epic check --offline
require_exit 1 "$out"
expect_grep 'specs: spec-link-unresolved: 2026-11-30-stray-design.md names epic nosuch' "$out" \
  "check refuses a spec key that names no epic"
rm ${ART}/specs/2026-11-30-stray-design.md
run_fr out epic check --offline
require_exit 0 "$out"

# --- the tree is a valid one ----------------------------------------------------------
# The fixtures above carry literal stamps. A kind's version moves with fr, so bring the
# tree to this fr's versions first: the check below is of structure, never of a stamp.
run_fr out migrate artifacts --yes
if [ "$RC" -ne 0 ]; then printf '%s\n' "$out" >&2; fail "fr migrate artifacts refused the epic tree"; fi
run_fr out validate artifacts
if [ "$RC" -ne 0 ]; then printf '%s\n' "$out" >&2; fail "fr validate artifacts refused the epic tree"; fi

# --- close refuses while S2 is undelivered --------------------------------------------
git add -A && git commit -qm "chore(s): the epic" || fail "epic commit"
run_fr out epic close demo --offline --yes
require_exit 2 "$out"
expect_grep 'S2 \(second\) is not delivered' "$out" "close names the undelivered sub-feature"
[ -f ${ART}/epics/demo.md ] || fail "a refused close moved the epic"

# --- publish through the installed app with a recording issue store --------------------
origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" && git remote add origin "$origin" \
  && git push -q origin HEAD:main && git remote set-head origin main \
  || fail "local default branch"
"$(candidate_python)" "$here/fixtures/epics/publish.py" || fail "epic publication or close safety"
"$(candidate_python)" "$here/fixtures/epics/triage.py" "$PWD/epic-triage" \
  || fail "offline epic triage and reopened-parent history windows"
echo "ok: epics"
