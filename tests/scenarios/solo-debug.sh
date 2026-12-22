#!/usr/bin/env bash
# Real debug record, independent review and human preview. No PR or live walk.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'rm -rf "$root"' EXIT
export HOME="$root/home"
mkdir -p "$HOME"
lens_base "$root"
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
git add .fr && git_ci commit -qm 'test(debug): add shape' || fail 'commit fixture'
run_fr out run start fr-debugging --branch feat/walk --run-id fix
require_exit 0 "$out"
issue() {
  run_fr out run advance fix
  require_exit 0 "$out"
  ticket="$(printf '%s\n' "$out" | "$(candidate_python)" -c 'import json,sys
print(json.loads(next(line for line in sys.stdin if line.startswith("{")))["unit"]["ticket"])')" || fail 'ticket in brief'
  record="$ART/runs/fix.records/$1.yaml"
  mkdir -p "$(dirname "$record")"
  printf 'run: fix\nstep: %s\noutcome: done\nticket: %s\n' "$1" "$ticket" > "$record"
}
issue debug
run_fr out journal add --scope debug --slug fix --kind root-cause --id cause --title 'Missing retry' --body 'Connection died'
require_exit 0 "$out"
run_fr out journal add --scope debug --slug fix --kind finding --id fix-1 --state fixed --title 'Restore retry' --body 'Retry once'
require_exit 0 "$out"
cat >> "$record" <<YAML
emitted: {debug: $ART/journals/debug/fix.md}
YAML
run_fr out ops stub --run fix
require_exit 0 "$out"
expect_grep 'fix-1' "$out" 'fix in checklist'
run_fr out run resolve fix --step debug --record "$record" --no-advance
require_exit 2 "$out"
expect_grep 'followup' "$out" 'no implicit absence'
cat >> "$record" <<'YAML'
followup:
  schema_version: 1
  tester:
    - {id: reconnect, phase: pre-merge, action: Toggle connection, expect: Reconnected}
YAML
run_fr out run resolve fix --step debug --record "$record" --no-advance
require_exit 0 "$out"
issue review
cat >> "$record" <<'YAML'
journal:
  - {kind: review, id: d-review, title: Independent review, body: No findings}
evidence: {review: d-review, reviewer: independent}
YAML
run_fr out run resolve fix --step review --record "$record" --no-advance
require_exit 0 "$out"
run_fr out run advance fix
require_exit 0 "$out"
run_fr out tester gate --run fix --phase pre-merge
require_exit 0 "$out"
expect_grep 'Reconnected' "$out" 'preview before there is a PR'
run_fr out tester gate --run fix --phase pre-merge --yes </dev/null
require_exit 2 "$out"
expect_grep 'terminal' "$out" 'an unattended process cannot confirm'
echo 'ok: solo-debug'
