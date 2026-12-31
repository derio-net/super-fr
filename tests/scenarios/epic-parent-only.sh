#!/usr/bin/env bash
# Publishing a tracking parent before the split (spec 2026-12-batch-epic-relationships R12-R15).
# Under `repo`, a chart with no sub-feature: `fr epic status` says it awaits design. Then, on a
# recording issue store, never a real forge: the parent-only preview writes nothing, a decline
# is recorded in the epic journal with no forge write, the parent is created with an empty
# index, `--parent-only` is refused once a child exists, and the ordinary publication keeps
# the one parent and adds the child.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

echo seed > README.md
git add -A && git commit -qm "chore(s): seed" || fail "seed commit"
git switch -qc feat/x || fail "branch"

run_fr out epic create roadmap --title Roadmap
require_exit 0 "$out"
git add -A && git commit -qm "chore(s): the chart" || fail "chart commit"
run_fr out epic check roadmap --offline
require_exit 0 "$out"
run_fr out epic status roadmap --offline
require_exit 0 "$out"
expect_grep '^no sub-features yet: awaiting design$' "$out" "a chart with no child awaits design"

origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" && git remote add origin "$origin" \
  && git push -q origin HEAD:main && git remote set-head origin main \
  || fail "local default branch"
"$(candidate_python)" "$here/fixtures/epics/parent_only.py" "${ART}/epics/roadmap.md" \
  || fail "the parent before the split"
expect_grep 'parent-unpublished · discovery' "$(cat "${ART}/journals/epics/roadmap.md")" \
  "the decline is in the epic journal for a later session to read"
echo "ok: epic-parent-only"
