#!/usr/bin/env bash
# Row omp-harness-stamps (spec 2026-12-15-omp-harness R22): a run cursor whose attempt records the
# harness `omp` carries the run kind's version 13 and `fr validate artifacts` passes on it, and
# a version-12 cursor is `stale, migratable` (stamp only), never a validation error. The fixture
# is a fresh `git init` with two hand-written cursors; no forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

git init -q -b main . || fail "git init"
runs=${ART}/runs
mkdir -p "$runs"
cursor() { # <schema_version> <harness>
  printf 'schema_version: %s\nrun: r1\nworkflow: fr-goal@1\nbranch: b\nstarted: "2026-12-15T00:00:00Z"\ncursor: implement\nsteps:\n  implement:\n    state: running\n    units:\n      phase/1/implement-phase:\n        state: done\n        attempts:\n        - dispatched: "2026-12-15T00:01:00Z"\n          agent: a1\n          agent_type: fr-phase-executor\n          harness: %s\n          model: claude-opus-5\n          tier: hard\n          returned: "2026-12-15T00:30:00Z"\n          outcome: done\nfr_version: 9.2.8\n' "$1" "$2"
}

cursor 13 omp > "$runs/r1.yaml"
run_fr out validate artifacts --kind run
require_exit 0 "$out"

cursor 12 claude-code > "$runs/r1.yaml"
before="$(cksum < "$runs/r1.yaml")"
run_fr out validate artifacts --kind run
require_exit 1 "$out"
expect_grep 'stale: written for run artifact version 12' "$out" "the strict check names the old stamp"
run_fr out validate artifacts --kind run --allow-migratable
require_exit 0 "$out"
expect_grep 'stale, migratable' "$out" "a version-12 cursor moves by its stamp"
[ "$(cksum < "$runs/r1.yaml")" = "$before" ] || fail "the check wrote the checkout"

echo "ok: omp-stamps"
