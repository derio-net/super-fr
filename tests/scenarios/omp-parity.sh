#!/usr/bin/env bash
# Row omp-harness-vocabulary (spec 2026-12-15-omp-harness R1-R3): the installed candidate's
# parity table lists an `omp` column, every surface carries an omp cell and none is
# `unsupported`, and `fr harness parity --check` passes. The fixture is a fresh `git init`, not a
# super-fr checkout, so `--check` declines (exit 0) and the table is the shipped matrix.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

run_fr rc_check harness parity --check
require_exit 0 "$rc_check"

run_fr table harness parity
require_exit 0 "$table"
expect_grep '(^|[ │])omp([ │]|$)' "$table" "the parity table lists an omp column"

run_fr omp_only harness parity --harness omp
require_exit 0 "$omp_only"
expect_grep 'fr-isolation-required' "$omp_only" "the omp column names the surfaces"
refuse_grep 'unsupported' "$omp_only" "no omp cell is unsupported"

run_fr json harness parity --format json
require_exit 0 "$json"
cells="$(printf '%s' "$json" | python3 -c '
import json, sys
m = json.load(sys.stdin)
print(len(m["surfaces"]), sum(1 for s in m["surfaces"] if "omp" in s["harnesses"]),
      sum(1 for s in m["surfaces"] if s["harnesses"].get("omp", {}).get("state") == "unsupported"))
')"
[ "$cells" != "" ] || fail "no JSON read"
set -- $cells
[ "$1" -gt 0 ] && [ "$1" = "$2" ] || fail "every surface carries an omp cell ($cells)"
[ "$3" = "0" ] || fail "an omp cell is unsupported ($cells)"

echo "ok: omp-parity"
