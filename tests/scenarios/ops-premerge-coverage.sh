#!/usr/bin/env bash
# Rows premerge-row-needs-op, premerge-row-left-out-with-reason, debug-premerge-row-needs-op
# and premerge-steps-not-prose (spec 2026-12-batch-premerge-ops-coverage R1-R9, R12, R23-R25).
#
# A planned run shaped like super-fr#2296 (its committed artifacts, copied and redacted): a
# spec whose `prerelease` row a person walks before the merge, that row's scenario a script
# that prints a heredoc of instructions, and a plan with no `ops.yaml`.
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

cd "$start" || true
echo "ok: ops-premerge-coverage"
