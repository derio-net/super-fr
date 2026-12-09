#!/usr/bin/env bash
# Row artifact-root-docs-fr (spec 2026-12-09-quiet-cutover R47, R48): the artifact root moves
# from the old root to the new one, and the candidate refuses to read the old one meanwhile.
# In a fresh repo whose plan sits below the old root: `fr validate artifacts` reports it stale and
# names `fr migrate artifacts --yes`; a gated command (`fr status`) refuses, naming the same verb,
# and reads nothing; the migration moves the plan below the new root, byte for byte, and
# `fr validate artifacts` then passes and `fr status` runs. The rehearsal checks no reverse
# move (the move is one-way, operator decision d-no-reverse-move). Nothing reaches a forge.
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
echo "ok: cutover-rehearsal"
