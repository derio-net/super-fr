#!/usr/bin/env bash
# Rows run-leftovers-phase and run-leftovers-lens-return (spec
# 2026-12-01-run-leftovers-phase R6–R10): a toy run on a shape with a phase group,
# journal-check, lens-review and deliver, driven through step records.
#
# Phase 1 leaves a run-authored out-of-scope note and a reviewer's `in` finding
# reclassified out of scope: the last review generates phase 2 (the `leftovers-phase`
# marker) and briefs it. Phase 2 fixes both; journal-check passes. lens-review returns
# a lens leftover: the run goes back to its phase step for phase 3 (`leftovers-lens`).
# Phase 3 fixes it; journal-check and lens-review run again. A second lens leftover
# completes lens-review, and deliver refuses, naming it.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
scenario_require_fresh_repo
start="$PWD"
root="$(mktemp -d)"
trap 'rm -rf "$root"' EXIT
export HOME="$root/home" && mkdir -p "$HOME"
# No harness: the reviewer returns are unobservable, so their checks are noted, not run.
unset FR_HARNESS CLAUDE_CODE_SESSION_ID OPENCODE_SESSION_ID FR_OPENCODE_DB
world="$root/w" && mkdir -p "$world"

PLAN=2026-12-01-walk
PLAN_REL=${ART}/plans/$PLAN
JOURNAL=${ART}/journals/plans/$PLAN.md

lens_base "$world"
mkdir -p .fr/workflows && cat > .fr/workflows/leftovers-walk.yaml <<'YAML'
workflow: leftovers-walk
schema: 1
unit: run
steps:
  - id: plan
    kind: agent
    emits: [plan]
  - id: implement
    kind: agent
    for_each: phase
    needs: [plan]
    emits: [journal:plan]
    steps:
      - id: implement-phase
        kind: agent
        needs: [plan]
        emits: [journal:plan, plan:ticks]
      - id: review-phase
        kind: agent
        needs: [plan, journal:plan]
        emits: [journal:plan]
        evidence: [review, reviewer, findings]
  - id: journal-check
    kind: cli
    needs: [plan, journal:plan]
    run: fr journal check --scope plan --plan-dir {{ artifacts.plan }} --require-reviews
  - id: lens-review
    kind: agent
    needs: [plan]
    emits: [journal:plan]
    evidence: [lenses, review, reviewer, findings]
  - id: deliver
    kind: agent
    needs: [plan]
    emits: [pr]
YAML
mkdir -p "$PLAN_REL" src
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
  estimate_lines: 1000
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
printf 'walk = 1\n' > src/walk.py
git add -A .fr docs src && git_ci commit -qm feature || fail "feature commit"
RECORD_VERSION="$("$(candidate_python)" -c 'from fr.record.model import RECORD_SCHEMA_VERSION as v; print(v)')" \
  || fail "cannot read the candidate's record version"

run_fr out run start leftovers-walk --branch feat/walk --run-id r1
require_exit 0 "$out"
run_fr out run advance r1
require_exit 0 "$out"
run_fr out run resolve r1 --step plan --state done --emitted "plan=$PLAN_REL"
require_exit 0 "$out"
run_fr out run advance r1
require_exit 0 "$out"
expect_grep '"item": "phase/1"' "$out" "phase 1 is briefed"

# where: the cursor and each named step's state, one line.
where() {
  "$(candidate_python)" -c '
import sys
from pathlib import Path
from fr.run.model import load_run_state
s = load_run_state(Path("."), "r1")
print(s.cursor, *(f"{k}={s.steps[k].state}" for k in sys.argv[1:]))' "$@" || fail "cannot read the cursor"
}

# resolve_record <step> <item|-> <yaml body>: write the step's record, commit it, resolve.
resolve_record() {
  local step="$1" item="$2" body="$3" name="$1" itemline=""
  if [ "$item" != "-" ]; then name="${step}__${item/\//-}"; itemline="item: $item"; fi
  local record="${ART}/runs/r1.records/$name.yaml"
  # The record names the ticket the last brief issued: a unit briefed again (the lens review
  # after the run returned) returns only with it (spec 2026-12-batch-workflow-solo §C).
  local ticket
  ticket="$(brief_ticket "$out")" && [ "$ticket" != None ] && itemline="${itemline:+$itemline
}ticket: $ticket"
  mkdir -p "$(dirname "$record")"
  printf 'schema_version: %s\nrun: r1\nstep: %s\n%s\noutcome: done\n%s\n' \
    "$RECORD_VERSION" "$step" "$itemline" "$body" > "$record"
  git add -A docs && git_ci commit -qm "record $name" || fail "record commit $name"
  local args=(run resolve r1 --step "$step" --record "$record")
  [ "$item" = "-" ] || args+=(--item "$item")
  run_fr out "${args[@]}"
}

# --- phase 1: a run-authored note and a reclassified `in` ----------------------
resolve_record implement-phase phase/1 'ticks: [P1.T1.S1]
journal:
  - {kind: lens, lens: tests, title: the walk needs tests}
  - {kind: finding, id: note-1, phase: 1, title: empty list unhandled, body: handle it}
resolves:
  - {id: note-1, state: out-of-scope, body: later}'
require_exit 0 "$out"
resolve_record review-phase phase/1 'journal:
  - {kind: review, id: r-p1, phase: 1, title: phase 1 review, body: one finding}
  - {kind: finding, id: p1-r1, phase: 1, review_scope: in, title: the error is swallowed, body: raise it}
resolves:
  - {id: p1-r1, state: out-of-scope, body: not this change}
evidence: {review: r-p1, reviewer: reviewer-1}'
require_exit 0 "$out"
[ -f "$PLAN_REL/02.yaml" ] || fail "the last review did not generate phase 2"
grep -q 'id=leftovers-phase' "$JOURNAL" || fail "no leftovers-phase marker"
expect_grep "leftovers: generated phase 2" "$out" "the resolve says it generated phase 2"
expect_grep '"item": "phase/2"' "$out" "phase 2 is briefed"
expect_grep 'plan/2026-12-01-walk/note-1' "$(cat "$PLAN_REL/02.yaml")" "phase 2 carries note-1"
expect_grep 'plan/2026-12-01-walk/p1-r1' "$(cat "$PLAN_REL/02.yaml")" "phase 2 carries p1-r1"

# --- phase 2: fix both; journal-check passes -------------------------------------
resolve_record implement-phase phase/2 'ticks: [P2.T1.S1, P2.T1.S2, P2.T1.S3, P2.T2.S1, P2.T2.S2, P2.T2.S3]
resolves:
  - {id: note-1, state: fixed, body: handled with a test}
  - {id: p1-r1, state: fixed, body: raised with a test}'
require_exit 0 "$out"
resolve_record review-phase phase/2 'journal:
  - {kind: review, id: r-p2, phase: 2, title: phase 2 review, body: none}
evidence: {review: r-p2, reviewer: reviewer-2}'
require_exit 0 "$out"
expect_grep '^lens-review implement=done journal-check=done lens-review=running$' \
  "$(where implement journal-check lens-review)" "journal-check passed and lens-review is briefed"

# --- lens-review with a lens leftover: the run returns ----------------------------
resolve_record lens-review - 'journal:
  - {kind: review, id: lr-1, global: true, title: lens review, body: tests}
  - {kind: finding, id: l-tests-r1, global: true, review_scope: in, title: no test for the error, body: add one}
resolves:
  - {id: l-tests-r1, state: out-of-scope, body: later}
evidence: {review: lr-1, reviewer: tests=lens-1}'
require_exit 0 "$out"
[ -f "$PLAN_REL/03.yaml" ] || fail "the lens review did not generate phase 3"
grep -q 'id=leftovers-lens' "$JOURNAL" || fail "no leftovers-lens marker"
expect_grep '^implement implement=running journal-check=pending lens-review=pending$' \
  "$(where implement journal-check lens-review)" "the run returned to its phase step"
expect_grep '"item": "phase/3"' "$out" "phase 3 is briefed"

# --- phase 3 fixes it; the checks run again ---------------------------------------
resolve_record implement-phase phase/3 'ticks: [P3.T1.S1, P3.T1.S2, P3.T1.S3]
resolves:
  - {id: l-tests-r1, state: fixed, body: a test covers it}'
require_exit 0 "$out"
resolve_record review-phase phase/3 'journal:
  - {kind: review, id: r-p3, phase: 3, title: phase 3 review, body: none}
evidence: {review: r-p3, reviewer: reviewer-3}'
require_exit 0 "$out"
expect_grep '^lens-review implement=done journal-check=done lens-review=running$' \
  "$(where implement journal-check lens-review)" "journal-check and lens-review run again"

# --- a second lens leftover: lens-review completes, deliver refuses ----------------
resolve_record lens-review - 'journal:
  - {kind: review, id: lr-2, global: true, title: second lens review, body: tests}
  - {kind: finding, id: l-tests-r2, global: true, review_scope: in, title: a second gap, body: still}
resolves:
  - {id: l-tests-r2, state: out-of-scope, body: later}
evidence: {review: lr-2, reviewer: tests=lens-2}'
require_exit 0 "$out"
[ ! -f "$PLAN_REL/04.yaml" ] || fail "a second lens review generated another phase"
expect_grep '^deliver lens-review=done$' "$(where lens-review)" "lens-review completed"
run_fr out run resolve r1 --step deliver --state done --emitted pr=https://github.com/derio-net/walk/pull/1
require_exit 2 "$out"
expect_grep 'l-tests-r2' "$out" "deliver names the leftover"
cd "$start" || true
echo "ok: run-leftovers"
