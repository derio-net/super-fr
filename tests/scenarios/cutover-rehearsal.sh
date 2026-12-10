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
# the unstarted plan and its journal from `moved/<spec slug>` into its own feature root in one
# commit on `fr`, every blob id kept.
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
origin="$mv_top/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git init -q -b main "$mv_top/widgets" || fail "git init the move fixture"
cd "$mv_top/widgets" || fail "cd the move fixture"
git config commit.gpgsign false
git remote add origin "$origin"
slug=2026-11-02-gadget
mkdir -p "${ART}/specs" "${ART}/plans/$slug" "${ART}/journals/plans" "${ART}/journals/specs" \
  docs/acceptance/evidence docs/triage .changes .fr
printf -- '---\nfr_schema: 3\n---\n# Gadget\n' > "${ART}/specs/$slug-design.md"
printf '# Journal: %s\n' "$slug" > "${ART}/journals/specs/$slug.md"
printf '# Journal: %s\n' "$slug" > "${ART}/journals/plans/$slug.md"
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
printf 'evidence\n' > docs/acceptance/evidence/e.txt
printf '# triage\n' > docs/triage/README.md
printf '# changes\n' > .changes/README.md
printf 'bump: patch\nsummary: unreleased\n' > .changes/feat-x.yaml
printf '# docs\n' > .fr/docs.yaml
printf 'schema: 2\nplacement: repo\nforge:\n  pr_body: minimal\n' > .fr/settings.yaml
printf 'data/**\n' > .fr/isolation-allow
printf '# plan-config\n' > .fr/plan-config.yaml
printf '#!/bin/sh\nexit 0\n' > .fr/candidate-install
chmod +x .fr/candidate-install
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
src="features/moved__$slug"
for rel in "${ART}/plans/$slug/_meta.yaml" "${ART}/specs/$slug-design.md" \
  "${ART}/journals/plans/$slug.md"; do
  want="$(printf '%s\n' "$main_tree" | awk -v p="$rel" '$4 == p {print $3}')"
  got="$(printf '%s\n' "$on_fr" | awk -v p="$src/$rel" '$4 == p {print $3}')"
  [ -n "$want" ] && [ "$want" = "$got" ] || fail "$rel is not on fr below $src with its blob id"
done
expect_grep "docs/acceptance/evidence/e\.txt" "$on_fr" "the evidence below docs/acceptance moved"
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
printf '%s\n' "$switch" | grep -qx '  pr_body: minimal' ||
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

git fetch -q origin && git merge -q --no-ff -m "Merge the removal" "origin/$removal" &&
  git push -q origin main || fail "land the removal"
before_meta="$(git --git-dir="$origin" rev-parse "fr:$src/${ART}/plans/$slug/_meta.yaml")"
run_fr out isolation up --branch feat/adopt
require_exit 0 "$out"
wt="$HOME/.cache/fr/worktrees/widgets/feat__adopt"
[ -d "$wt" ] || fail "no workspace: $out"
cd "$wt" || fail "cd $wt"
run_fr out run adopt "$slug"
require_exit 0 "$out"
dst="features/feat__adopt"
on_fr="$(git --git-dir="$origin" ls-tree -r --name-only --full-tree fr)"
expect_grep "^$dst/${ART}/plans/$slug/_meta\.yaml$" "$on_fr" "the plan is in the caller's root"
expect_grep "^$dst/${ART}/journals/plans/$slug\.md$" "$on_fr" "its journal came with it"
refuse_grep "^$src/${ART}/plans/" "$on_fr" "the plan left moved/<spec slug>"
expect_grep "^$src/${ART}/specs/$slug-design\.md$" "$on_fr" "the spec stayed"
[ "$(git --git-dir="$origin" rev-parse "fr:$dst/${ART}/plans/$slug/_meta.yaml")" = "$before_meta" ] ||
  fail "the re-home changed the plan's blob"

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
frag="$(git --git-dir="$origin" ls-tree -r --name-only fr | grep -E '^features/feat__adopt/.*/changes/feat__adopt\.yaml$')"
[ -n "$frag" ] || fail "the fragment is not on fr: $out"
git --git-dir="$origin" show "fr:$frag" | grep -qx 'bump: minor' || fail "the fragment holds no bump"
[ ! -e .changes/feat-adopt.yaml ] || fail "a fragment was written below .changes/"
git fetch -q origin
out="$(gate)"; RC=$?
require_exit 0 "$out"
expect_grep 'gate passed' "$out" "the gate passes for the head branch"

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
  grep -qE '^features/alice\.\.feat__adopt/.*/changes/alice\.\.feat__adopt\.yaml$' ||
  fail "the fork's fragment is not filed under its owner: $out"
git fetch -q origin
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
echo "ok: cutover-rehearsal"
