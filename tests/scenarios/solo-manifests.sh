#!/usr/bin/env bash
# Installed workflow resolution and a deliberate pause between two commands.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail "temporary sandbox"
trap 'rm -rf "$root"' EXIT
export HOME="$root/home"
mkdir -p "$HOME"
lens_base "$root"
run_fr out workflow check --all
require_exit 0 "$out"
for workflow in fr-goal fr-goal-light fr-debugging; do
  expect_grep "^$workflow: ok" "$out" "installed $workflow"
done
"$(candidate_python)" - <<'PY' || fail "missing packaged schema-1 reader"
from pathlib import Path
from fr.workflow.resolve import recorded_workflow
for name in ("fr-goal", "fr-goal-light", "fr-debugging"):
    old = recorded_workflow(f"{name}@1", Path.cwd())
    assert old.schema_version == 1 and old.steps[-1].id == "deliver"
PY
shape=.fr/workflows/solo-walk.yaml
# Each step commits the code it changed: an executed unit ends at its own commit, and fr
# refuses to return one over uncommitted product changes (spec 2026-12-batch-workflow-solo R6).
cat > "$shape" <<'YAML'
workflow: solo-walk
schema: 2
unit: run
coordinator: {station: editor, reason: Keep the terminology consistent}
steps:
  - id: edit
    kind: cli
    station: engine
    run: 'echo first >> work && git add work && git -c user.name=s -c user.email=s@example.org commit -qm "chore(walk): first"'
  - id: publish
    kind: cli
    station: engine
    run: 'echo second >> work && git add work && git -c user.name=s -c user.email=s@example.org commit -qm "chore(walk): second"'
YAML
git add "$shape" && git_ci commit -qm "chore(walk): the workflow" || fail "scenario shape"
run_fr out run start solo-walk --branch feat/walk --run-id chapters --stop-after edit
require_exit 0 "$out"
for invocation in 1 2; do
  run_fr out run advance chapters
  require_exit 0 "$out"
  expect_grep 'paused' "$out" "chain stopped"
  [ "$(cat work)" = first ] || fail "ran past the stop or repeated work"
done
run_fr out pickup --run chapters
require_exit 0 "$out"
expect_grep 'editor.*terminology' "$out" "handoff"
run_fr out run advance chapters --continue
require_exit 0 "$out"
[ "$(cat work)" = $'first\nsecond' ] || fail "did not resume exactly once"
sed -i.bak 's/station: engine/station: editor/g' "$shape"
run_fr out workflow check solo-walk
require_exit 1 "$out"
expect_grep 'engine' "$out" "CLI role must be mechanical"
echo 'ok: solo-manifests'
