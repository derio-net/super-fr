#!/usr/bin/env bash
# Row artifact-root-docs-fr (spec 2026-12-09-quiet-cutover R47, R48): the artifact root moves
# from the old root to the new one, and the candidate refuses to read the old one meanwhile.
# In a fresh repo whose plan sits below the old root: `fr validate artifacts` reports it stale and
# names `fr migrate artifacts --yes`; a gated command (`fr status`) refuses, naming the same verb,
# and reads nothing; the migration moves the plan below the new root, byte for byte, and
# `fr validate artifacts` then passes and `fr status` runs. The rehearsal checks no reverse
# move (the move is one-way, operator decision d-no-reverse-move). Nothing reaches a forge.
#
# Then the move (rows placement-move-rehearsed and cutover-live, R43, R43a, R44, R45), in a
# second fixture with a local bare origin: `fr placement move --to quiet` refuses while a change
# fragment is tracked below `.changes/` (an open PR is not read: a local origin names no forge,
# and the move says so); once it is gone the move puts every artifact below the new root on
# `fr`, creates `fr-config` as one orphan commit holding the switch and the configuration, and
# pushes a removal branch that deletes the two artifact trees and the carried `.fr/` files and
# nothing else. With the removal landed, `fr run adopt <plan slug>` in a new workspace re-homes
# the unstarted plan and its journal from the feature of its spec into its own feature in one
# commit on `fr`, every blob id kept.
#
# The fixture has the shape of this repo: live and archived plans, specs, journals, run cursors
# and usage files, two epics (one archived), two acceptance fragments (one amending the other's
# row, one row citing an evidence file), `.fr/` configuration with an executable
# candidate-install, docs/triage/, and an in-flight branch holding a plan change and its own
# fragment. Around the move, in section H's order: `fr placement migrate-branch` carries the
# in-flight branch while main still holds the artifacts and `fr push` passes; the removal lands,
# the branch merges main and `fr push` still passes; `fr acceptance status` and `fr debt` read
# the same from a fresh clone, and `fr acceptance check` and `fr validate artifacts` pass there
# (validate skipping a closed-out root that holds a broken phase file, and failing on it once
# the root is opened); `fr` holds the epic root (paths.EPIC_ROOT_DIR) and the README
# (paths.README_FILE) and every archived feature at live paths with `closeout: true`; `fr run
# adopt` leaves a cursor at `implement`; one fr-goal-light run (`walk_run`, the forge stubbed)
# lands by merge and is closed out by the close-out its pickup brief names (`walk_closeout`:
# `fr archive --branch`), and origin holds no `chore/archive-*`, `chore/closeout-*` or
# `chore/triage-state-*` branch (R45).
#
# Then the change fragment (row change-fragments-on-fr, R54, R55), in that workspace: the gate
# script fails a PR touching a release path with no fragment, naming `fr change add`; `fr change
# add` writes the fragment below the feature's root on `fr` and pushes it; the gate passes for
# that head branch; and a release computed from it (the repo's own release script, its forge
# read faked) takes the bump from `fr`, deletes nothing, changes version files only and records
# the `fr` commit it read in an `fr-commit:` trailer.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
. "$here/_ask_approve.sh"

# The gate is the subject: _common.sh's bypass goes for the commands asserted below.
unset FR_SKIP_MIGRATION

git init -q -b main . 2>/dev/null || fail "git init"
git config commit.gpgsign false
plan=2026-11-01-widget
old_plan="${OLD_ART}/plans/$plan"
mkdir -p "$old_plan"
cat > "$old_plan/_meta.yaml" <<YAML
schema_version: 2
plan: $plan
target_repo: example-org/widgets
created: '2026-11-01'
fr_version: '>=3.0.0,<100.0.0'
YAML
printf '# Widget plan\n' > "$old_plan/_prose.md"
git add -A && git commit -qm "chore: a repo still on the old root" || fail "fixture commit"
before="$(git hash-object "$old_plan/_prose.md")"

run_fr out validate artifacts
require_exit 1 "$out"
expect_grep 'below the old artifact root' "$out" "validate names the stale root"
expect_grep 'fr migrate artifacts --yes' "$out" "validate names the migration"

run_fr out status
require_exit 2 "$out"
expect_grep 'still below .*superpowers' "$out" "a gated command refuses, naming the old root"
expect_grep 'fr migrate artifacts --yes' "$out" "and names the migration"
[ -d "$old_plan" ] || fail "the refusal moved something"
[ ! -e "${ART}" ] || fail "the refusal wrote below the new root"

run_fr out migrate artifacts --yes
require_exit 0 "$out"
[ -d "${ART}/plans/$plan" ] || fail "the plan is not below the new root"
[ ! -e "$old_plan" ] || fail "the plan is still below the old root"
[ "$(git hash-object "${ART}/plans/$plan/_prose.md")" = "$before" ] ||
  fail "the move changed the plan's bytes"

run_fr out validate artifacts
require_exit 0 "$out"
expect_grep 'structurally valid' "$out" "the moved tree validates"
run_fr out status
refuse_grep 'still below' "$out" "status no longer refuses the root"

# --- the move ---------------------------------------------------------------------------
export FR_SKIP_MIGRATION=1 FR_ISOLATION_TARGET=worktree
HOME="$(mktemp -d)" && export HOME     # the fr and feature worktrees live below it
mv_top="$(mktemp -d)"
# the epic root and the README's name, as fr names them (spec 2026-12-09-epics-off-repo)
EPIC_ROOT="$("$(candidate_python)" -P -c 'from fr.artifacts import paths; print(paths.EPIC_ROOT_DIR)')"
README="$("$(candidate_python)" -P -c 'from fr.artifacts import paths; print(paths.README_FILE)')"
[ -n "$EPIC_ROOT" ] && [ -n "$README" ] || fail "fr names no epic root or README"
origin="$mv_top/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git init -q -b main "$mv_top/widgets" || fail "git init the move fixture"
cd "$mv_top/widgets" || fail "cd the move fixture"
git config commit.gpgsign false
git remote add origin "$origin"
# a first commit, so that every feature's last commit has a parent, as in a real repository (the
# move records a `merged:` cache from that commit and its parent)
git commit -q --allow-empty -m "chore: start" || fail "first commit"
slug=2026-11-02-gadget
mkdir -p src "${ART}/specs" "${ART}/plans/$slug" "${ART}/journals/plans" "${ART}/journals/specs" \
  docs/acceptance/evidence docs/triage .changes .fr
printf -- '---\nfr_schema: 3\n---\n# Gadget\n' > "${ART}/specs/$slug-design.md"
printf '<!-- fr:journal-schema=5 -->\n# Journal: %s\n' "$slug" > "${ART}/journals/specs/$slug.md"
printf '<!-- fr:journal-schema=5 -->\n# Journal: %s\n' "$slug" > "${ART}/journals/plans/$slug.md"
cat > "${ART}/plans/$slug/_meta.yaml" <<YAML
schema_version: 2
plan: $slug
spec: $slug-design.md
target_repo: example-org/widgets
created: '2026-11-02'
YAML
cat > "${ART}/plans/$slug/01.yaml" <<'YAML'
schema_version: 2
phase:
  number: 1
  title: Gadget phase
  tag: agentic
  depends_on: []
  tracking_issue: null
  tier: standard
  skeleton: true
  files:
    - src/**
tasks:
  - number: 1
    title: Gadget task
    steps:
      - id: P1.T1.S1
        text: A step
state:
  steps:
    P1.T1.S1:
      state: " "
      ticked_at: null
      note: null
  completion:
    at: null
    note: null
    observed_prs: []
YAML
# A second spec, whose plan no run starts and no row speaks of: adopted after the move.
later=2026-11-03-later
mkdir -p "${ART}/plans/$later"
printf -- '---\nfr_schema: 3\n---\n# Later\n' > "${ART}/specs/$later-design.md"
printf '<!-- fr:journal-schema=5 -->\n# Journal: %s\n' "$later" > "${ART}/journals/plans/$later.md"
sed "s/$slug/$later/" "${ART}/plans/$slug/_meta.yaml" > "${ART}/plans/$later/_meta.yaml"
cp "${ART}/plans/$slug/01.yaml" "${ART}/plans/$later/01.yaml"
printf 'evidence\n' > docs/acceptance/evidence/e.txt
printf 'x = 1\n' > src/x.py
printf '# triage\n' > docs/triage/README.md
printf '# changes\n' > .changes/README.md
printf 'bump: patch\nsummary: unreleased\n' > .changes/feat-x.yaml
printf 'pages:\n  - docs/*.md\n' > .fr/docs.yaml
printf -- '---\ntitle: A\ncovers:\n  - src/*.py\nreviewed: 2026-11-11 first\n---\n# A\n' > docs/a.md
printf 'schema: 2\nplacement: repo\nforge:\n  report_comment: off\n' > .fr/settings.yaml
printf 'data/**\n' > .fr/isolation-allow
printf '# plan-config\n' > .fr/plan-config.yaml
printf '#!/bin/sh\nexit 0\n' > .fr/candidate-install
chmod +x .fr/candidate-install
# An archived feature (spec, plan, journals) and two epics, one of them archived beside the live one.
old=2026-10-01-oldie
mkdir -p "${ART}/implemented/specs" "${ART}/implemented/plans/$old" \
  "${ART}/implemented/journals/specs" "${ART}/implemented/journals/plans"
printf -- '---\nfr_schema: 3\n---\n# Oldie\n' > "${ART}/implemented/specs/$old-design.md"
printf '<!-- fr:journal-schema=5 -->\n# Journal: %s\n' "$old" > "${ART}/implemented/journals/specs/$old.md"
printf '<!-- fr:journal-schema=5 -->\n# Journal: %s\n' "$old" > "${ART}/implemented/journals/plans/$old.md"
printf 'schema_version: 2\nplan: %s\nspec: %s-design.md\ntarget_repo: example-org/widgets\ncreated: %s\n' \
  "$old" "$old" "'2026-10-01'" > "${ART}/implemented/plans/$old/_meta.yaml"
# A phase file of the archived plan that no reader of a live root would accept: frozen history
# below `implemented/` now, and in a closed-out feature root after the move, where `fr validate
# artifacts` must skip it (check 5a).
printf 'schema_version: [not a phase\n' > "${ART}/implemented/plans/$old/01.yaml"
# Run cursors and usage files, one live run (its branch names its feature root after the move)
# and one archived (its root is closed out, as every file in it came from an archived path).
mkdir -p "${ART}/runs" "${ART}/usage" "${ART}/implemented/runs" "${ART}/implemented/usage"
cursor_of() {   # <run id> <branch>
  printf 'schema_version: 12\nrun: %s\nworkflow: fr-goal@1\nbranch: %s\nstarted: %s\ncursor: brainstorm\nsteps:\n  brainstorm:\n    state: pending\ndriver: standalone\n' \
    "$1" "$2" "'2026-10-01T00:00:00+00:00'"
}
usage_of() { printf 'schema_version: 2\nrun: %s\ncaptures: []\n' "$1"; }
cursor_of r-live feat/live-run > "${ART}/runs/r-live.yaml"
usage_of r-live > "${ART}/usage/r-live.yaml"
cursor_of r-old feat/old-run > "${ART}/implemented/runs/r-old.yaml"
usage_of r-old > "${ART}/implemented/usage/r-old.yaml"
run_fr out epic create big-idea --title "Big idea"
require_exit 0 "$out"
run_fr out epic create old-idea --title "Old idea"
require_exit 0 "$out"
mkdir -p "${ART}/implemented/epics" "${ART}/implemented/journals/epics"
mv "${ART}/epics/old-idea.md" "${ART}/implemented/epics/old-idea.md" &&
  mv "${ART}/journals/epics/old-idea.md" "${ART}/implemented/journals/epics/old-idea.md" ||
  fail "archive the second epic"
run_fr out init validator-wrapper     # `isolation up` refuses a plans tree without it
require_exit 0 "$out"
echo seed > README.md
# the version surfaces the release script moves (scripts/version_surfaces.py), at 1.0.0
mkdir -p packages/widgets plugins/super-fr/.claude-plugin .claude-plugin packages/fr-opencode-plugin
printf '[project]\nname = "super-fr-workspace"\nversion = "1.0.0"\n' > pyproject.toml
printf '[project]\nname = "widgets"\nversion = "1.0.0"\n' > packages/widgets/pyproject.toml
printf '{\n  "name": "fr-opencode-plugin",\n  "version": "1.0.0"\n}\n' > packages/fr-opencode-plugin/package.json
printf '{\n    "name": "super-fr",\n    "version": "1.0.0"\n}\n' > plugins/super-fr/.claude-plugin/plugin.json
printf '{\n    "plugins": [\n        {\n            "name": "super-fr",\n            "version": "1.0.0"\n        }\n    ]\n}\n' > .claude-plugin/marketplace.json
printf 'version = 1\n\n[[package]]\nname = "widgets"\nversion = "1.0.0"\nsource = { editable = "packages/widgets" }\n\n[[package]]\nname = "super-fr-workspace"\nversion = "1.0.0"\nsource = { editable = "." }\n' > uv.lock
git add -A && git commit -qm "feat(x): a repo on the new root" || fail "move fixture commit"
git tag -a v1.0.0 -m v1.0.0
git push -q -u origin main v1.0.0 || fail "seed push"
git remote set-head origin main >/dev/null
base="$PWD"
repo="$(basename "$base")"
enter() {
  cd "$base" || fail "cd $base"
  run_fr out isolation up --branch "$1"
  require_exit 0 "$out"
  cd "$HOME/.cache/fr/worktrees/$repo/${1//\//__}" || fail "no workspace for $1: $out"
}
land() {   # merge <branch> on origin's main, as a pull request would
  ( cd "$base" && git fetch -q origin && git merge -q --no-ff -m "Merge $1" "origin/$1" &&
      git push -q origin main && git fetch -q origin ) || fail "merge $1"
}

# Two acceptance fragments, one amending the other's row, one row citing the evidence file.
enter feat/rows
run_fr out acceptance init
require_exit 0 "$out"
run_fr out acceptance add --id gadget-row --capability c --acceptance "the gadget holds" \
  --origin "spec:$slug#R1" --feature "$slug" --status manual --notes n --repo derio-net/widgets \
  --level "int=widgets:docs/acceptance/evidence/e.txt"
require_exit 0 "$out"
run_fr out acceptance add --id old-row --capability c --acceptance "the oldie holds" \
  --origin "spec:$old#R1" --feature "$old" --status not-implemented --notes n --repo derio-net/widgets
require_exit 0 "$out"
run_fr out push
require_exit 0 "$out"
land feat/rows
enter feat/amend
run_fr out acceptance amend --id old-row --op reword --acceptance "the oldie still holds" \
  --why "reworded by the gadget" --feature "$slug"
require_exit 0 "$out"
run_fr out push
require_exit 0 "$out"
land feat/amend

# An in-flight branch: it changes a plan file and holds its own change fragment.
enter feat/inflight
printf '\n# changed on the in-flight branch\n' >> "${ART}/plans/$slug/01.yaml"
printf 'bump: patch\nsummary: in flight\n' > .changes/feat-inflight.yaml
git add -A && git commit -qm "feat(gadget): in flight" || fail "in-flight commit"
git push -q origin feat/inflight || fail "push the in-flight branch"
inflight="$PWD"

# (1) what the move must not change, saved from the base clone's main
cd "$base" || fail "cd $base"
git pull -q --ff-only origin main || fail "pull main"
strip() { printf '%s\n' "$1" | grep -Ev '^(merged|unmerged|note):|^Technical debt .* generated '; }
run_fr acc_before acceptance status
require_exit 0 "$acc_before"
expect_grep 'manual: 1' "$acc_before" "the row is counted before the move"
expect_grep 'the oldie still holds' "$acc_before" "the amendment is folded before the move"
run_fr debt_before debt --offline
require_exit 0 "$debt_before"
main_tree="$(git ls-tree -r --full-tree main)"

run_fr out placement move --to quiet
require_exit 2 "$out"
expect_grep '\.changes/feat-x\.yaml' "$out" "an unreleased change fragment blocks the move"
expect_grep 'no forge URL' "$out" "a local origin's open PRs are not read, and the move says so"
git --git-dir="$origin" rev-parse -q --verify fr >/dev/null && fail "the refused move wrote fr"
git rm -q .changes/feat-x.yaml && git commit -qm "release: consume the fragment" \
  && git push -q origin main || fail "release the fragment"
main_tree="$(git ls-tree -r --full-tree main)"

run_fr out placement move --to quiet
require_exit 0 "$out"
on_fr="$(git --git-dir="$origin" ls-tree -r --full-tree fr)"
src="features/2026-11/gadget" oldie="features/2026-10/oldie"
for pair in "${ART}/plans/$slug/_meta.yaml:plans/gadget/_meta.yaml" \
  "${ART}/specs/$slug-design.md:spec.md" "${ART}/journals/plans/$slug.md:plans/gadget/journal.md"; do
  rel="${pair%%:*}"
  want="$(printf '%s\n' "$main_tree" | awk -v p="$rel" '$4 == p {print $3}')"
  got="$(printf '%s\n' "$on_fr" | awk -v p="$src/${pair#*:}" '$4 == p {print $3}')"
  [ -n "$want" ] && [ "$want" = "$got" ] || fail "$rel is not on fr at $src/${pair#*:} with its blob id"
done
refuse_grep '(moved|feat)__|	docs/' "$on_fr" "the move writes nothing of the old layout"
expect_grep "	$src/evidence/e\.txt" "$on_fr" "the evidence below docs/acceptance moved"
[ "$(git --git-dir="$origin" rev-list --count fr-config)" = 1 ] || fail "fr-config is not one commit"
[ "$(git --git-dir="$origin" rev-list --parents -1 fr-config | wc -w)" -eq 1 ] ||
  fail "fr-config is not an orphan"
config="$(git --git-dir="$origin" ls-tree -r --full-tree fr-config | awk '{print $1, $4}')"
for rel in .fr/settings.yaml .fr/docs.yaml .fr/plan-config.yaml .fr/candidate-install; do
  expect_grep " $rel\$" "$config" "fr-config holds $rel"
done
expect_grep '^100755 \.fr/candidate-install$' "$config" "candidate-install stays executable"
switch="$(git --git-dir="$origin" show fr-config:.fr/settings.yaml)"
printf '%s\n' "$switch" | grep -qx 'placement: quiet' ||
  fail "fr-config does not switch the repo to quiet"
printf '%s\n' "$switch" | grep -qx '  report_comment: off' ||
  fail "the switch lost the product's settings: $switch"
removal=chore/fr-placement-move-to-quiet
removed="$(git --git-dir="$origin" diff --name-only --no-renames main "$removal" | sort)"
want="$(printf '%s\n' "$main_tree" | awk '{print $4}' |
  grep -E "^(${ART}|docs/acceptance)/|^\.fr/(docs|plan-config|settings)\.yaml$|^\.fr/candidate-install$" | sort)"
[ "$removed" = "$want" ] || fail "the removal deletes other than what the move carried: $removed"
git --git-dir="$origin" cat-file -e "$removal:docs/triage/README.md" ||
  fail "the removal deleted docs/triage/"
git --git-dir="$origin" cat-file -e "$removal:.changes/README.md" ||
  fail "the removal deleted .changes/README.md"
git --git-dir="$origin" cat-file -e "$removal:.fr/isolation-allow" ||
  fail "the removal deleted .fr/isolation-allow, which the edit gate reads in the product"

# The live and the archived run carry their cursor and usage file, byte for byte, to the root
# of the branch each cursor names; the archived run's root is closed out.
# neither cursor names a spec or a plan: each run is a feature of the month it was merged in
now="$(date -u +%Y-%m)" live_run="features/$now/live-run" old_run="features/$now/old-run"
for pair in "runs/r-live.yaml:$live_run/runs/r-live/run.yaml" \
  "usage/r-live.yaml:$live_run/runs/r-live/usage.yaml" \
  "implemented/runs/r-old.yaml:$old_run/runs/r-old/run.yaml" \
  "implemented/usage/r-old.yaml:$old_run/runs/r-old/usage.yaml"; do
  rel="${ART}/${pair%%:*}" dst_rel="${pair#*:}"
  want="$(printf '%s\n' "$main_tree" | awk -v p="$rel" '$4 == p {print $3}')"
  got="$(printf '%s\n' "$on_fr" | awk -v p="$dst_rel" '$4 == p {print $3}')"
  [ -n "$want" ] && [ "$want" = "$got" ] || fail "$rel is not on fr at $dst_rel with its blob id: $on_fr"
done
git --git-dir="$origin" show "fr:$old_run/after-merge/merged.yaml" | grep -q 'closeout: true' ||
  fail "the archived run's root is not closed out"
git --git-dir="$origin" show "fr:$live_run/after-merge/merged.yaml" | grep -q 'closeout: true' &&
  fail "the live run's root is closed out"

# (5) the in-flight branch, while origin's main still holds the artifact tree (section H: each
# open branch migrates before the removal lands): its plan file and its fragment move to its
# feature root, and the branch then passes `fr push`'s drift check.
cd "$inflight" || fail "cd the in-flight workspace"
run_fr out run status
require_exit 2 "$out"
expect_grep 'fr placement migrate-branch' "$out" "the drift is named"
git --git-dir="$origin" cat-file -e "main:${ART}/plans/$slug/01.yaml" ||
  fail "main lost the artifact tree before the removal landed"
run_fr out placement migrate-branch
require_exit 0 "$out"
frfiles="$(git --git-dir="$origin" ls-tree -r --name-only fr)"
flight="$(printf '%s\n' "$frfiles" | sed -n 's#^\(features/[0-9-]*/inflight\)/feature\.yaml$#\1#p')"
[ -n "$flight" ] || fail "the in-flight branch has no feature of its own"
# a plan file of the merged feature `gadget`: that feature keeps it, and the branch's change is
# kept in the branch's own feature, as evidence that names its old path (review p7-r1)
kept="$flight/evidence/changed-elsewhere/${ART#docs/}/plans/$slug/01.yaml"
expect_grep "^${kept//./\\.}\$" "$frfiles" "the changed plan file is kept in the branch's feature"
expect_grep "$kept" "$out" "the kept file is named"
git --git-dir="$origin" show "fr:$kept" |
  grep -qx '# changed on the in-flight branch' || fail "the kept plan file lost the branch's change"
refuse_grep "^$flight/plans/" "$frfiles" "the branch's feature takes no plan name of gadget"
expect_grep "^$flight/change\\.yaml\$" "$frfiles" "the fragment is in the branch's feature"
[ ! -e .changes/feat-inflight.yaml ] || fail "the fragment stayed on the branch"
run_fr out push
require_exit 0 "$out"
refuse_grep 'migrate-branch' "$out" "the push's drift check passes"

# (5b) the removal lands (through the queue, in the real cut-over); the in-flight branch takes
# it by merging main, and still passes the drift check.
cd "$base" || fail "cd $base"
git fetch -q origin && git merge -q --no-ff -m "Merge the removal" "origin/$removal" &&
  git push -q origin main || fail "land the removal"
cd "$inflight" || fail "cd the in-flight workspace"
git fetch -q origin && git merge -q --no-edit origin/main || fail "the in-flight branch cannot take main"
run_fr out run status
refuse_grep 'migrate-branch' "$out" "the merged branch shows no drift"
run_fr out push
require_exit 0 "$out"
refuse_grep 'migrate-branch' "$out" "the push's drift check passes after main merged"

# (3) the saved outputs equal the outputs after the move, from a fresh clone, and (4) the
# clone validates; the removal branch holds no artifact tree and no carried `.fr/` file.
fresh="$mv_top/fresh"
git clone -q "$origin" "$fresh" && cd "$fresh" || fail "fresh clone"
git config commit.gpgsign false
run_fr acc_after acceptance status
require_exit 0 "$acc_after"
[ "$(strip "$acc_before")" = "$(strip "$acc_after")" ] || fail "acceptance status changed:
--- before
$acc_before
--- after
$acc_after"
run_fr debt_after debt --offline
require_exit 0 "$debt_after"
[ "$(strip "$debt_before")" = "$(strip "$debt_after")" ] || fail "fr debt changed:
--- before
$debt_before
--- after
$debt_after"
# R43: the row citing the evidence file below docs/acceptance/ still resolves.
run_fr out acceptance check --no-fetch
require_exit 0 "$out"
expect_grep 'check: 2 rows OK' "$out" "both rows resolve"
refuse_grep 'not checked out locally|does not resolve' "$out" "the evidence ref is verified, in the own repo"
left="$(git ls-tree -r --name-only main | grep -E "^(${ART}|docs/acceptance)/|^\.fr/(docs|plan-config|settings)\.yaml$|^\.fr/candidate-install$" || true)"
[ -z "$left" ] || fail "main still holds what the move carried: $left"

# (5a) the epic layout of spec 2026-12-09-epics-off-repo on `fr`: the epics and their journals
# in the epic root, archived ones at live paths, every archived feature closed out, the README
# at the top, and `fr validate artifacts` skipping the closed-out features.
frfiles="$(git --git-dir="$origin" ls-tree -r --name-only fr)"
for e in big-idea old-idea; do
  expect_grep "^$EPIC_ROOT/$e/epic\\.md\$" "$frfiles" "epic $e is in the epic root"
  expect_grep "^$EPIC_ROOT/$e/journal\\.md\$" "$frfiles" "epic $e's journal came with it"
done
refuse_grep '/implemented/' "$frfiles" "an implemented/ path reached fr"
expect_grep "^$README\$" "$frfiles" "the README is at the top of fr"
git --git-dir="$origin" show "fr:$oldie/after-merge/merged.yaml" | grep -q 'closeout: true' ||
  fail "the archived feature is not closed out"
git --git-dir="$origin" ls-tree -r --name-only fr | grep -q "^$oldie/after-merge/merged\.yaml$" ||
  fail "the archived feature has no merged.yaml"
git --git-dir="$origin" ls-tree -r --name-only fr | grep -q "^$oldie/spec\.md$" ||
  fail "the archived spec is not where a live one is"
broken="$oldie/plans/oldie/01.yaml"
expect_grep "^$broken\$" "$frfiles" "the archived plan's broken phase file moved with it"
run_fr out validate artifacts
require_exit 0 "$out"
expect_grep 'structurally valid' "$out" "the fresh clone validates, the closed-out feature skipped"
refuse_grep 'no product checkout' "$out" "validate reads structure only and owes no product checkout (p8-r7)"
# The skip is what passes it: with the root's close-out taken away (in the clone's `fr` worktree
# only), the same validation reads the root and fails on the broken phase file.
fresh_fr="$HOME/.cache/fr/worktrees/fresh/fr"
merged_old="$oldie/after-merge/merged.yaml"
[ -f "$fresh_fr/$merged_old" ] || fail "the fresh clone reads fr from no worktree at $fresh_fr"
grep -v 'closeout: true' "$fresh_fr/$merged_old" > "$mv_top/merged.yaml" &&
  cp "$mv_top/merged.yaml" "$fresh_fr/$merged_old" || fail "open the closed-out root"
run_fr out validate artifacts
require_exit 1 "$out"
expect_grep "$oldie/plans/oldie/.*01\.yaml: not valid YAML" "$out" "an open root's broken phase file fails validation"
git -C "$fresh_fr" checkout -q -- "$merged_old" || fail "restore the close-out"
run_fr out validate artifacts
require_exit 0 "$out"
open="features/2026-11/later"
git --git-dir="$origin" show "fr:$open/feature.yaml" | grep -q '^branch:' &&
  fail "the feature of a spec nobody started names a branch"
before_meta="$(git --git-dir="$origin" rev-parse "fr:$open/plans/later/_meta.yaml")"
cd "$base" || fail "cd $base"
run_fr out isolation up --branch feat/adopt
require_exit 0 "$out"
wt="$HOME/.cache/fr/worktrees/widgets/feat__adopt"
[ -d "$wt" ] || fail "no workspace: $out"
cd "$wt" || fail "cd $wt"
run_fr out run adopt "$later"
require_exit 0 "$out"
dst="$open"   # one spec is one feature: the branch takes it, with its plan and its spec
on_fr="$(git --git-dir="$origin" ls-tree -r --name-only --full-tree fr)"
expect_grep "^$dst/plans/later/_meta\.yaml$" "$on_fr" "the plan is in the caller's feature"
expect_grep "^$dst/plans/later/journal\.md$" "$on_fr" "its journal came with it"
expect_grep "^$dst/spec\.md$" "$on_fr" "the spec is beside it"
[ "$(grep -c '/plans/later/_meta\.yaml$' <<< "$on_fr")" = 1 ] || fail "the plan is there twice: $on_fr"
git --git-dir="$origin" show "fr:$dst/feature.yaml" | grep -qx 'branch: feat/adopt' ||
  fail "the feature is not the adopting branch's"
[ "$(git --git-dir="$origin" rev-parse "fr:$dst/plans/later/_meta.yaml")" = "$before_meta" ] ||
  fail "the re-home changed the plan's blob"
# (6) the cursor adoption leaves stands at `implement` (R45: the later plans of this spec are
# adopted this way after the real cut-over)
cursor="$HOME/.cache/fr/worktrees/widgets/fr/$dst/runs/later/run.yaml"
[ -f "$cursor" ] || fail "adopt left no cursor in the caller's root: $(ls "$(dirname "$cursor")" 2>&1)"
expect_grep '^cursor: implement$' "$(cat "$cursor")" "the cursor stands at implement"

# --- the change fragment ---------------------------------------------------------------------
scripts="$here/../../scripts"
scen_py() { if command -v uv >/dev/null 2>&1; then uv run --no-project python "$@"; else python3 "$@"; fi; }
mkdir -p packages/widgets/src/widgets
echo 'print("w")' > packages/widgets/src/widgets/a.py
git add -A && git commit -qm "feat(widgets): code that needs a release" || fail "code commit"
# The script's `main(argv, repo)` takes the repository to judge; its default is the script's own.
# The one forge read (the PRs merged earlier from the head, p5-r2) is faked: none.
gate() {
  GITHUB_HEAD_REF=feat/adopt GITHUB_EVENT_PATH="${1:-}" scen_py -c '
import importlib.util, sys
from pathlib import Path
scripts = Path(sys.argv[1]); sys.path.insert(0, str(scripts))
spec = importlib.util.spec_from_file_location("gate", scripts / "check-change-fragment.py")
gate = importlib.util.module_from_spec(spec); sys.modules["gate"] = gate
spec.loader.exec_module(gate)
gate.merged_from_head = lambda repo, head: []
raise SystemExit(gate.main(["main"], repo=Path.cwd()))
' "$scripts" 2>&1
}
git fetch -q origin
out="$(gate)"; RC=$?
require_exit 1 "$out"
expect_grep 'fr change add' "$out" "the gate names the fix"
run_fr out change add --bump minor --summary "adds the widget"
require_exit 0 "$out"
frag="$(git --git-dir="$origin" ls-tree -r --name-only fr | grep -E "^$dst/change\.yaml$")"
[ -n "$frag" ] || fail "the fragment is not on fr: $out"
git --git-dir="$origin" show "fr:$frag" | grep -qx 'bump: minor' || fail "the fragment holds no bump"
[ ! -e .changes/feat-adopt.yaml ] || fail "a fragment was written below .changes/"
# The release scripts read a fragment on `fr` where the old layout had it until phase 8 of the
# plan 2026-12-12-fr-branch-layout (P8.T1) teaches them the clean one. CUTOVER_RELEASE=off leaves
# out what they must find there, and nothing else.
release_reads() { [ "${CUTOVER_RELEASE:-on}" != off ]; }
git fetch -q origin
if release_reads; then
  out="$(gate)"; RC=$?
  require_exit 0 "$out"
  expect_grep 'gate passed' "$out" "the gate passes for the head branch"
fi

# A fork's PR with the same head name does not pass on that fragment (p5-r1); a maintainer files
# the fork's own under `<owner>:<branch>`.
event="$mv_top/fork-event.json"
cat > "$event" <<'JSON'
{"pull_request": {"head": {"ref": "feat/adopt", "user": {"login": "alice"},
  "repo": {"full_name": "alice/widgets"}}, "base": {"ref": "main", "repo": {"full_name": "org/widgets"}}}}
JSON
out="$(gate "$event")"; RC=$?
require_exit 1 "$out"
expect_grep 'branch alice:feat/adopt' "$out" "the gate names the fork's own key"
run_fr out change add --bump patch --summary "from a fork" --branch alice:feat/adopt
require_exit 0 "$out"
git --git-dir="$origin" ls-tree -r --name-only fr |
  grep -qE '^features/[0-9-]+/alice-adopt/change\.yaml$' ||
  fail "the fork's fragment is not filed under its owner: $out"
git fetch -q origin
if release_reads; then
out="$(gate "$event")"; RC=$?
require_exit 0 "$out"

# The release: a scratch clone of origin, the release script's forge read faked.
rel="$mv_top/release"
git clone -q "$origin" "$rel" || fail "clone for the release"
cat > "$mv_top/release_probe.py" <<'PY'
import importlib.util, json, subprocess, sys
from pathlib import Path
scripts = Path(sys.argv[1]); repo = Path(sys.argv[2])
sys.path.insert(0, str(scripts))
spec = importlib.util.spec_from_file_location("release_script", scripts / "release.py")
release = importlib.util.module_from_spec(spec); sys.modules["release_script"] = release
spec.loader.exec_module(release)
import version_surfaces as vs
from datetime import UTC, datetime, timedelta
merged = (datetime.now(UTC) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
pr = {"title": "t", "url": "u", "mergedAt": merged, "labels": []}
prs = [{**pr, "number": 1, "headRefName": "feat/adopt", "isCrossRepository": False},
       {**pr, "number": 2, "headRefName": "feat/adopt", "isCrossRepository": True,
        "headRepositoryOwner": {"login": "alice"}}]
cmds = release.Commands()
cmds.protection = lambda repo: None  # the forge's answer: fr-config is protected
cmds.gh_read = lambda args: subprocess.CompletedProcess(args, 0, json.dumps(prs), "")
cmds.decide = lambda repo, facts: []
cmds.hold_decide = lambda repo, facts: {"held": None, "warnings": []}
cmds.bump = lambda repo, new: vs.write_version(repo, new)
cmds.lock_check = lambda repo: None
cmds.migrate = lambda repo: None
staged = release.prepare(repo, None, cmds)
assert staged is not None and staged.version == "1.1.0", staged
PY
(cd "$rel" && git config commit.gpgsign false && scen_py "$mv_top/release_probe.py" "$scripts" "$rel") ||
  fail "the release did not compute from the fragment on fr"
changed="$(git -C "$rel" show --name-status --format= HEAD)"
refuse_grep '^[^M]' "$changed" "the release commit deleted or added a file"
expect_grep '^M	pyproject\.toml$' "$changed" "the release commit moved the version"
refuse_grep '(\.changes|features/|docs/)' "$changed" "the release commit touched a fragment or an artifact"
fr_tip="$(git --git-dir="$origin" rev-parse fr)"
expect_grep "^fr-commit: $fr_tip$" "$(git -C "$rel" log -1 --format=%B HEAD)" "the release records the fr commit it read"
expect_grep 'adds the widget' "$(git -C "$rel" log -1 --format=%B HEAD)" "the notes are the fragment's"
expect_grep 'from a fork' "$(git -C "$rel" log -1 --format=%B HEAD)" "the fork's PR counts through its own key"
fi
# (7) one run goes out, lands by merge and is closed out, the forge stubbed (the fake `gh` serves
# the PR body back and refuses every other call), and the remote shows no housekeeping branch.
cd "$base" || fail "cd $base"
walk_fake_forge
WALK_STATE="$origin fr "
enter feat/batch
WALK_HOOK=: walk_run fr-goal-light feat/batch batch 1
walk_closeout "$base" "$origin" feat/batch
refuse_grep 'refs/heads/chore/(archive|closeout|triage-state)-' "$(git ls-remote "$origin")" \
  "the run's close-out opened a housekeeping branch"
echo "ok: cutover-rehearsal"
