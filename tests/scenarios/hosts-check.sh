#!/usr/bin/env bash
# Rows hosts-check-names-impossible-bindings, stations-repo-declares-access and
# profile-reach-form (spec 2026-12-batch-station-bindings R1, R2, R2a, R4-R10): the installed
# `fr hosts check` over a host file holding R6's refusals in first bindings and in fallbacks,
# with a stub `opencode` (_stub_opencode.sh) for the live, dead and unanswered models; then
# the same repo with a stations file that changes one station and adds one, with a malformed
# one, and with a well-formed and a malformed `reach:` (also through `fr validate artifacts`).
# Under `repo`: no forge, no network.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_stub_opencode.sh"
scenario_require_fresh_repo

stub_reset
stub_state prov/dead notfound
stub_state prov/err error
git remote add origin git@github.com:example-org/demo.git
mkdir -p .devcontainer/dev .devcontainer/admin .fr
printf '{}\n' > .devcontainer/dev/devcontainer.json
printf '{}\n' > .devcontainer/admin/devcontainer.json
profiles() {
  printf 'schema_version: 3\ndefault: dev\nprofiles:\n  dev:\n    purpose: dev\n    reach: [%s]\n  admin:\n    purpose: admin\n' \
    "$1" > .fr/profiles.yaml
}
profiles "'api.example.com:443', '[::1]:8080'"
# `fr validate artifacts` walks tracked files from the default ref: commit, and name it.
git add -A && git commit -qm seed && git branch -M main || fail "seed commit"
git update-ref refs/remotes/origin/main HEAD \
  && git symbolic-ref refs/remotes/origin/HEAD refs/remotes/origin/main || fail "origin/HEAD"
cat > "$XDG_CONFIG_HOME/fr/hosts.yaml" <<'EOF'
schema_version: 1
spaces: [example-org/demo]
profiles: [dev]
bindings:
  tester:
    - {runner: herdr, harness: opencode, model: prov/live}
  engine:
    - {runner: herdr, harness: opencode, model: prov/live}
  reviewer:
    - {runner: nope, harness: opencode, model: prov/live}
    - {runner: herdr, harness: hermes, model: prov/live}
  architect:
    - {runner: cncd, harness: opencode, model: prov/live}
    - {runner: herdr, harness: opencode, model: prov/live}
  developer:
    - {runner: herdr, harness: opencode, model: prov/dead}
    - {runner: herdr, harness: opencode, model: prov/live}
    - {runner: herdr, harness: opencode, model: prov/live, provides: [git]}
    - {runner: herdr, harness: opencode, model: prov/err}
EOF

# --- no repo file: the shipped five (R2), every refusal named (R6), unprobed is not ok (R7)
run_fr out hosts check
require_exit 1 "$out"
expect_grep 'tester #1: herdr / opencode / prov/live — refused' "$out" "a station the repo lacks is refused"
expect_grep 'station `tester` is not one this repo has' "$out" "the unknown station says what to change"
expect_grep 'engine #1: .* — refused' "$out" "an engine binding is refused"
expect_grep 'runs the `engine` station.s steps itself' "$out" "the engine refusal says why"
expect_grep 'reviewer #1: nope .* — refused' "$out" "a runner that is not installed is refused (first)"
expect_grep 'runner `nope` is not installed' "$out" "the missing runner is named"
expect_grep 'reviewer #2: herdr / hermes .* — refused' "$out" "a harness the runner cannot start is refused (fallback)"
expect_grep 'cannot start harness `hermes`' "$out" "the harness refusal is named"
expect_grep 'architect #1: cncd .* — refused' "$out" "a runner without SessionMessenger is refused (first)"
expect_grep 'no SessionMessenger' "$out" "the messenger refusal is named"
expect_grep 'architect #2: herdr / opencode / prov/live — ok \(model live\)' "$out" "a working fallback is ok"
expect_grep 'developer #1: .*prov/dead — refused' "$out" "a dead model is refused (first)"
expect_grep 'model `prov/dead` is no longer served' "$out" "the dead model is named"
expect_grep 'developer #2: .*prov/live — ok' "$out" "the live developer fallback is ok"
expect_grep 'developer #3: .* — refused' "$out" "a missing capability is refused (fallback)"
expect_grep 'requires scm, tests, which its `provides:` does not provide' "$out" "provides: replaces the runner's"
expect_grep 'developer #4: .*prov/err — unprobed \(model unprobed: ' "$out" "an unanswered model is unprobed"
refuse_grep 'developer #4: .* — ok' "$out" "an unprobed model is never ok"
expect_grep '^unstaffed here: product-owner \(' "$out" "the unstaffed station is said, engine never"
expect_grep 'space: example-org/demo is one this host serves' "$out" "the served space is said"
[ "$(grep -c '^prov/live$' "$STUB/calls.log")" = 1 ] || fail "prov/live was probed more than once: $(cat "$STUB/calls.log")"

run_fr json hosts check --json
require_exit 1 "$json"
expect_grep '"verdict": "unprobed"' "$json" "--json carries the unprobed verdict"
expect_grep '"served": true' "$json" "--json carries the served space"

# --- the repo's own file: one station changed whole, one added (R1, R2) --------------------
cat > .fr/stations.yaml <<'EOF'
schema_version: 1
stations:
  architect: {requires: [git, browser]}
  ops: {requires: [network], profile: admin}
EOF
run_fr out hosts check
require_exit 1 "$out"
expect_grep 'architect #2: .* — refused' "$out" "the changed station's needs apply"
expect_grep 'requires browser, which runner `herdr` does not provide' "$out" "the runner's capabilities are compared"
expect_grep '^unstaffed here: product-owner, ops \(' "$out" "the added station is the repo's"
expect_grep 'reviewer #2: herdr / hermes' "$out" "the stations the file does not name stay"

printf 'schema_version: 1\nstations:\n  ops: {limit: 0}\n' > .fr/stations.yaml
run_fr out hosts check
require_exit 2 "$out"
expect_grep '\.fr/stations\.yaml: `stations\.ops\.limit`' "$out" "a malformed stations file names the file and the field"
rm .fr/stations.yaml

# --- reach: (R8) ------------------------------------------------------------------------
run_fr out validate artifacts
require_exit 0 "$out"
profiles "'https://api.example.com:443'"
run_fr out validate artifacts
require_exit 1 "$out"
expect_grep "profile \`dev\`: \`reach:\` entry 'https://api.example.com:443'" "$out" "validate names the profile and the entry"
run_fr out hosts check
require_exit 1 "$out"
expect_grep 'developer #2: .* — refused' "$out" "a station on a profile with a malformed reach: is refused"
expect_grep "profile \`dev\`: \`reach:\` entry 'https://api.example.com:443'" "$out" "the check names the profile and the entry"

# --- no host file ---------------------------------------------------------------------------
rm "$XDG_CONFIG_HOME/fr/hosts.yaml"
run_fr out hosts check
require_exit 0 "$out"
expect_grep "no host file at $XDG_CONFIG_HOME/fr/hosts.yaml" "$out" "no host file names its path"

echo "ok: hosts-check"
