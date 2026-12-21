#!/usr/bin/env bash
# The shipped schema-2 fr-debugging shape, its planless operations through the run's pinned
# source, and the qualified lifecycle joins (spec 2026-12-batch-workflow-solo §D). Installed
# candidate only: fixture facts, no forge, no PR, no live walk.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'rm -rf "$root"' EXIT
export HOME="$root/home"
export FR_OPS_TRUST_DIR="$root/trust"
mkdir -p "$HOME"
lens_base "$root"
run_fr out run start fr-debugging --branch feat/walk --run-id fix
require_exit 0 "$out"
expect_grep 'workflow: fr-debugging@2' "$(cat "$ART/runs/fix.yaml")" 'the shipped default is schema 2'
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
run_fr out journal add --scope debug --slug fix --kind root-cause --id cause --title 'Flag off' --body 'Disabled'
require_exit 0 "$out"
run_fr out journal add --scope debug --slug fix --kind finding --id fix-1 --state fixed --title 'Enable it' --body 'On'
require_exit 0 "$out"
cat >> "$record" <<YAML
emitted: {debug: $ART/journals/debug/fix.md}
followup:
  schema_version: 1
  ops:
    - {id: enable, phase: pre-merge, summary: Enable the flag, check: proof}
    - {id: verify, phase: post-merge, summary: Verify it, check: 'true', needs: [enable]}
  tester:
    - {id: inspect, phase: post-merge, action: Open the page, expect: It loads}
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
git add -A && git_ci commit -qm 'test(lifecycle): reviewed fix' || fail 'commit the fix'
# pinned planless operations: no plan, the run names the source, nothing runs untrusted
run_fr out ops status --run fix
require_exit 2 "$out"
expect_grep 'fr ops trust --run fix' "$out" 'trust is asked of the run source'
run_fr out ops trust --run fix </dev/null
require_exit 2 "$out"
expect_grep 'terminal' "$out" 'an unattended process grants nothing'
declaration="$ART/runs/fix.followup.yml"
cp "$declaration" "$root/declaration"
sed -i.bak 's/Verify it/Verify it again/' "$declaration" && rm -f "$declaration.bak"
git add -A && git_ci commit -qm 'test(lifecycle): edit the declaration' || fail 'commit the edit'
run_fr out ops status --run fix
require_exit 2 "$out"
expect_grep 'followup' "$out" 'a changed declaration at the same head runs nothing'
cp "$root/declaration" "$declaration"
# the joins: two runs owing one instance, the release bound to the reviewed obligations
"$(candidate_python)" - <<'PY' || fail 'lifecycle joins'
from fr.verification.labels import Qualifier, gate_pass_comment
from fr.verification.lifecycle import (Owed, closeout_why, instance_owers, ops_dependency_why,
                                       owed_marker, read_lifecycle, release_marker, unbound_pre)

A, B, LAND = "a" * 64, "b" * 64, "c" * 40
def c(body): return {"author": "maintainer", "body": body}
def passed(gate, run, digest): return c(gate_pass_comment(gate, "walked", qualifier=Qualifier(run, LAND, digest)))
owed = [c(owed_marker(Owed("r1", A, True, ("ops-post", "tester@prod")))),
        c(owed_marker(Owed("r2", B, False, ("tester@prod",))))]
read = lambda *cs: read_lifecycle(list(cs), lambda x: x["author"] == "maintainer")
life = read(*owed, passed("tester@prod", "r1", A))
assert instance_owers(life, "tester@prod", LAND) == ("r2",), "one pass of two"
assert ops_dependency_why(life, LAND), "ops-post still owed"
life = read(*owed, passed("tester@prod", "r1", A), passed("tester@prod", "r2", B), passed("ops-post", "r1", A))
assert not closeout_why(life, LAND) and not ops_dependency_why(life, LAND), "complete join"
later = Owed("r1", B, True, ())
redelivered = [*owed, c(release_marker("1" * 40, "2" * 40, "r1", A)), c(owed_marker(later))]
stale = read_lifecycle(redelivered, lambda x: x["author"] == "maintainer", {"r1": later}.get)
assert unbound_pre(stale, "1" * 40, None) == ("r1",), "a same-head declaration change voids"
try:  # without the run's source, two digests for one run are unknown, never the later one
    read(*redelivered)
except ValueError:
    pass
else:
    raise AssertionError("two digests read without the run's source")
PY
echo 'ok: solo-lifecycle'
