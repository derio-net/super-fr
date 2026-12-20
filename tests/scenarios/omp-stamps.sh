#!/usr/bin/env bash
# Version 13 introduced omp. Both that cursor and its v12 predecessor must
# remain migratable, and the installed reader must accept the migrated attempt.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

git init -q -b main . || fail "git init"
scenario_require_fresh_repo
runs=${ART}/runs
mkdir -p "$runs"
cursor() { # <schema_version> <harness>
  printf 'schema_version: %s\nrun: r1\nworkflow: fr-goal@1\nbranch: b\nstarted: "2026-12-15T00:00:00Z"\ncursor: implement\nsteps:\n  implement:\n    state: running\n    units:\n      phase/1/implement-phase:\n        state: done\n        attempts:\n        - dispatched: "2026-12-15T00:01:00Z"\n          agent: a1\n          agent_type: fr-phase-executor\n          harness: %s\n          model: claude-opus-5\n          tier: hard\n          returned: "2026-12-15T00:30:00Z"\n          outcome: done\nfr_version: 9.2.8\n' "$1" "$2"
}

cursor 13 omp > "$runs/r1.yaml"
run_fr out validate artifacts --kind run --allow-migratable
require_exit 0 "$out"
expect_grep 'stale, migratable' "$out" "version 13 still admits the omp harness"
run_fr out migrate artifacts --yes --path "$runs/r1.yaml"
require_exit 0 "$out"
run_fr out validate artifacts --kind run
require_exit 0 "$out"
expect_grep 'harness: omp$' "$(cat "$runs/r1.yaml")" "migration kept the omp attempt"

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
