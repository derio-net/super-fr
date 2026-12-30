#!/usr/bin/env bash
# Rows premerge-row-needs-op, premerge-row-left-out-with-reason, debug-premerge-row-needs-op
# and premerge-steps-not-prose (spec 2026-12-batch-premerge-ops-coverage R1-R9, R12, R23-R25).
#
# A planned run shaped like super-fr#2296 (its committed artifacts, copied and redacted): a
# spec whose `prerelease` row a person walks before the merge, that row's scenario a script
# that prints a heredoc of instructions, and a plan with no `ops.yaml`. Through the installed
# CLI: self-review's error and print-only warning, deliver's refusal before the render, the
# stub, wrong ids, the reason in self-review, and a debug run whose branch adds a client-live
# row (the checklist, the refused and the passing `debug` resolve). Once the plan changes, the
# deliver attempt already issued refuses the changed plan before any gate, so the deliver gates
# and the PR body for the reason and the spec section are driven in the candidate's own engine.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
scenario_require_fresh_repo
start="$PWD"
root="$(mktemp -d)"
trap 'rm -rf "$root"' EXIT
export HOME="$root/home" && mkdir -p "$HOME"
unset FR_HARNESS CLAUDE_CODE_SESSION_ID OPENCODE_SESSION_ID FR_OPENCODE_DB
world="$root/w" && mkdir -p "$world"

PLAN=2026-11-12-walk
PLAN_REL=${ART}/plans/$PLAN
FRAGMENT=docs/acceptance/features/$LENS_SLUG.yaml

lens_base "$world"
cat > .fr/workflows/premerge-walk.yaml <<'YAML'
workflow: premerge-walk
schema: 1
unit: run
steps:
  - id: design
    kind: agent
    emits: [spec]
  - id: plan
    kind: agent
    needs: [spec]
    emits: [plan]
  - id: deliver
    kind: agent
    needs: [plan]
    emits: [pr]
YAML
# The spec of #2296, cut to what this check reads: one row walked live before the merge.
cat > "$LENS_SPEC" <<'MD'
# Walk

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A worker adopts its checkout. |

## Verification

strategy: candidate
- cloud-live-walk: prerelease — only a real disposable session shows it; the operator starts it, before merge, from a pre-release of this branch.

## Test Plan

Nothing to walk: the supervised walk runs before the merge, on a pre-release.
MD
mkdir -p docs/acceptance/features tests/scenarios
cat > "$FRAGMENT" <<YAML
schema_version: 2
feature: $LENS_SLUG
repo: derio-net/walk
rows:
  - id: cloud-live-walk
    capability: Cloud workers
    acceptance: In a real disposable session, a worker gets a grant and delivers a draft PR.
    origin:
    - spec:$LENS_SLUG#R1
    status: walk-owed
    notes: The operator walks it before the merge, from a pre-release of this branch.
    verify: prerelease
    scenario: tests/scenarios/cloud-live.sh
    issues:
    - derio-net/walk#9
YAML
# The walk's script prints its instructions and acts on nothing.
cat > tests/scenarios/cloud-live.sh <<'SH'
#!/usr/bin/env bash
set -euo pipefail
instructions() {
  cat <<'EOF'
1. Start a disposable session on the pre-release.
2. Ask for a grant and sign it.
3. Deliver a draft PR and resume the session.
EOF
}
instructions
exit 3
SH
chmod +x tests/scenarios/cloud-live.sh
mkdir -p "$PLAN_REL"
cat > "$PLAN_REL/_meta.yaml" <<YAML
schema_version: 2
plan: $PLAN
spec: $LENS_SPEC
target_repo: derio-net/walk
created: 2026-12-01
YAML
printf '# Walk\n' > "$PLAN_REL/_prose.md"
cat > "$PLAN_REL/01.yaml" <<'YAML'
schema_version: 2
phase:
  number: 1
  title: The walk
  tag: agentic
  depends_on: []
  tracking_issue: null
  tier: standard
  skeleton: true
  estimate_lines: 100
  files:
    - src/**
tasks:
  - number: 1
    title: Walk
    steps:
      - id: P1.T1.S1
        text: Walk it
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
git add -A .fr docs tests && git_ci commit -qm feature || fail "feature commit"

run_fr out run start premerge-walk --branch feat/walk --run-id r1
require_exit 0 "$out"
run_fr out run advance r1
require_exit 0 "$out"
run_fr out run resolve r1 --step design --state done --emitted "spec=$LENS_SPEC"
require_exit 0 "$out"
run_fr out run advance r1
require_exit 0 "$out"
run_fr out run resolve r1 --step plan --state done --emitted "plan=$PLAN_REL"
require_exit 0 "$out"

# --- the candidate reads the run: a prerelease row, and no ops gate ---------------
run_fr out verification exit --run r1
require_exit 0 "$out"
expect_grep '^kinds: .*prerelease' "$out" "the run's exit names the prerelease kind"
expect_grep '^gates: none$' "$out" "a pre-merge operator row adds no gate"
expect_grep '^gated: no$' "$out" "the run is not gated"

# --- self-review: the row has no op (R3), and its scenario only prints (R25) ----------
run_fr out plan self-review "$PLAN_REL"
[ "$RC" -ne 0 ] || fail "self-review passed a pre-merge row with no op: $out"
expect_grep 'pre-merge rows with no op' "$out" "self-review names the gap"
expect_grep '`cloud-live-walk` \(prerelease\)' "$out" "self-review names the row and its strategy"
expect_grep "fr ops stub --plan" "$out" "self-review names the stub"
expect_grep 'cloud-live.sh` only prints instructions' "$out" "self-review reports the print-only scenario"

# --- deliver refuses before the PR body is rendered (R3) --------------------------------
PR=https://github.com/derio-net/walk/pull/1
RENDER="${ART}/runs/r1.records/pr-body.md"
run_fr out run advance r1
require_exit 0 "$out"
run_fr out run resolve r1 --step deliver --state done --emitted "pr=$PR"
require_exit 2 "$out"
expect_grep 'pre-merge rows with no op' "$out" "deliver refuses the uncovered row"
expect_grep 'cloud-live-walk' "$out" "deliver names the row"
[ ! -e "$RENDER" ] || fail "deliver rendered the PR body before refusing"

# --- the stub proposes the walk op, and self-review refuses its TODO (R9) ---------------
run_fr out ops stub --plan "$PLAN_REL"
require_exit 0 "$out"
expect_grep 'walk-cloud-live-walk' "$out" "the stub is named after the row"
expect_grep 'fr verification prerelease --branch feat/walk' "$out" "the stub carries the walk's commands"
expect_grep 'nothing written' "$out" "the preview writes nothing"
[ ! -e "$PLAN_REL/ops.yaml" ] || fail "the preview wrote ops.yaml"
run_fr out ops stub --plan "$PLAN_REL" --yes
require_exit 0 "$out"
grep -q 'rows:' "$PLAN_REL/ops.yaml" && grep -q 'check: TODO' "$PLAN_REL/ops.yaml" \
  || fail "the stub did not write the walk op: $(cat "$PLAN_REL/ops.yaml")"
run_fr out plan self-review "$PLAN_REL"
expect_grep 'walk-cloud-live-walk.*check: TODO' "$out" "self-review refuses the stub's TODO"
refuse_grep 'pre-merge rows with no op' "$out" "the stub covers the row"

# --- wrong ids are refused (R6) ----------------------------------------------------------
cat > "$PLAN_REL/ops.yaml" <<'YAML'
schema_version: 4
ops:
  - {id: walk-ghost, summary: Walk a row that is not there, phase: pre-merge, check: proof, rows: [ghost]}
YAML
run_fr out plan self-review "$PLAN_REL"
[ "$RC" -ne 0 ] || fail "self-review passed an op naming an unknown row"
expect_grep '`ghost`' "$out" "self-review names the unknown row"

# --- a written reason leaves the row out (R5), and the PR body will say so ---------------
cat > "$PLAN_REL/ops.yaml" <<'YAML'
schema_version: 4
rows_without_op:
  cloud-live-walk: "only a disposable Cloud session can walk it; the operator walks it after release"
YAML
run_fr out plan self-review "$PLAN_REL"
refuse_grep 'pre-merge rows with no op|rows the ops' "$out" "the reason leaves the row out"
# The deliver attempt the advance above issued pinned the plan as it was, so `fr run resolve`
# now refuses the changed plan before any gate runs. From here the candidate's own deliver
# gates and PR body render are driven directly, on the same run and checkout.
engine() {  # <python statements, given root and state>; prints what they print
  "$(candidate_python)" -c "
from pathlib import Path
from fr.run.model import load_run_state
from fr.run.verdict import RunRefusal
from fr.run import deliver
from fr.record import pr_body
root = Path('.'); state = load_run_state(root, 'r1')
$1" 2>&1
}
out="$(engine 'deliver.deliver_coverage_gate(root, state); print("coverage: passed")
print(pr_body._pre_merge_owed(root, state))')" || fail "the engine: $out"
expect_grep '^coverage: passed$' "$out" "deliver passes a row left out with a reason"
expect_grep 'not walked before this merge: only a disposable Cloud session' "$out" \
  "the PR body shows the reason beside the row"
refuse_grep '\- \[ \]|candidate-install' "$out" "the PR body has no checkbox and no install line"

# --- a spec section that writes a person's pre-merge commands is refused (R24) ----------
cat >> "$LENS_SPEC" <<'MD'

## Design

### Before merging

```sh
gh api repos/derio-net/walk --jq .visibility
```
MD
git add -A docs && git_ci commit -qm "spec: a pre-merge section" || fail "spec commit"
out="$(engine 'try:
    deliver.deliver_prose_gate(root, state)
except RunRefusal as e:
    print(e)')"
expect_grep "a person's step before the merge is written as spec prose" "$out" \
  "deliver refuses the spec's pre-merge commands"
expect_grep 'gh api repos/derio-net/walk' "$out" "the refusal names the command"

# --- a debug run whose branch adds a client-live row (R7) --------------------------------
cd "$start" || fail "cd base"
git worktree add -q -b fix/walk "$world/fix" origin/main || fail "fix worktree"
cd "$world/fix" || fail "cd fix"
printf '{"toplevel": "%s", "branch": "fix/walk", "mode": "worktree", "created_at": "2026-12-01T00:00:00+00:00"}\n' \
  "$PWD" > .fr-isolation
mkdir -p .fr/workflows docs/acceptance/features
cat > .fr/workflows/fr-debugging.yaml <<'YAML'
workflow: fr-debugging
schema: 2
unit: run
continuation: delivery
steps:
  - {id: debug, station: developer, kind: agent, skill: debug, emits: [debug, journal:debug, followup]}
  - {id: review, station: reviewer, kind: agent, skill: review, needs: [debug, followup], emits: [journal:debug], evidence: [review, reviewer, findings]}
  - {id: deliver, station: developer, kind: agent, skill: deliver, needs: [debug, followup], emits: [pr], evidence: [tests, docs, settle]}
YAML
cat > docs/acceptance/features/2026-12-01-fix.yaml <<'YAML'
schema_version: 2
feature: 2026-12-01-fix
repo: derio-net/walk
rows:
  - id: client-walk
    capability: Cloud workers
    acceptance: The fix holds in a real client repo.
    origin:
    - spec:2026-12-01-fix#R1
    status: walk-owed
    verify: client-live
YAML
git add -A .fr docs && git_ci commit -qm "fix: a client-live row" || fail "fix commit"
run_fr out run start fr-debugging --branch fix/walk --run-id d1
require_exit 0 "$out"
run_fr out run advance d1
require_exit 0 "$out"
ticket="$(brief_ticket "$out")"
record="$ART/runs/d1.records/debug.yaml"
mkdir -p "$(dirname "$record")"
run_fr out journal add --scope debug --slug d1 --kind root-cause --id cause --title 'Missing retry' --body 'It died'
require_exit 0 "$out"
run_fr out journal add --scope debug --slug d1 --kind finding --id fix-1 --state fixed --title 'Retry' --body 'Once'
require_exit 0 "$out"
debug_record() {  # <extra followup lines>
  printf 'run: d1\nstep: debug\noutcome: done\nticket: %s\nemitted: {debug: %s/journals/debug/d1.md}\n' \
    "$ticket" "$ART" > "$record"
  cat >> "$record" <<YAML
followup:
  schema_version: 2
  tester:
    - {id: reconnect, phase: pre-merge, action: Toggle connection, expect: Reconnected}
$1
YAML
}
debug_record ""
run_fr out ops stub --run d1
require_exit 0 "$out"
expect_grep 'row client-walk \(client-live\)' "$out" "the debug checklist lists the uncovered row"
run_fr out run resolve d1 --step debug --record "$record" --no-advance
require_exit 2 "$out"
expect_grep '`client-walk` \(client-live\)' "$out" "the debug resolve names the row"
expect_grep 'fr ops stub --run d1' "$out" "the debug resolve names the stub"
[ ! -e "$ART/runs/d1.followup.yml" ] || fail "the refused debug resolve wrote the followup"
debug_record "  rows_without_op: {client-walk: no client repo before this merge}"
run_fr out run resolve d1 --step debug --record "$record" --no-advance
require_exit 0 "$out"

cd "$start" || true
echo "ok: ops-premerge-coverage"
