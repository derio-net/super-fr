#!/usr/bin/env bash
# Row cloud-triage-privacy-guard: with a public state repo, `fr triage batch create` of a
# private repo's issue exits 2 naming the issue, its repo and the state repo, and
# judgements.yaml is byte-identical afterwards (spec 2026-10-07-cloud-triage R8). The
# scope is a group of a public and a private repo; fixtures/cloud-triage-privacy-facts.json
# is fr's own facts file (fictional example-org repos), whose visibility map answers the
# guard. The private state repo still needs a trusted host for the live admission read.
# Repeat the pair on a copy naming the local gh double's host; only private state admits
# the leaf. (Test Plan 7's lease-push half is phase 4's, with the lease.)
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
export PATH="$here/fixtures/epics:$PATH"
export FR_HOST_ID=0123456789abcdef
group=example-org/gadgets,example-org/widgets

state="$(mktemp -d)"
trap 'rm -rf "$state"' EXIT
export HOME="$state/home"
mkdir -p "$HOME"
cp "$here/fixtures/cloud-triage-privacy-facts.json" "$state/facts.json"
cat > "$state/judgements.yaml" <<'YAML'
schema: 6
tiers: [{n: 1, title: Now}]
issues:
  "gadgets#1": {tier: 1}
  "widgets#7": {tier: 1}
YAML
cp "$state/judgements.yaml" "$state/before"
create() {
  printf 'state_repo: example-org/%s\n' "$1" > "$state/scope-durable.yaml"
  run_fr out triage batch create b1 --title t --issue widgets#7 --repo "$group" --dir "$state"
}

denied() {
  create "$1"
  require_exit 2 "$out"
  flat="$(printf '%s' "$out" | tr -s '[:space:]' ' ')"
  expect_grep "$2" "$flat" "wrong refusal for state in $1"
  cmp "$state/before" "$state/judgements.yaml" || fail "a refusal changed judgements.yaml"
}

privacy="widgets#7 is an issue of example-org/widgets, which is not public, and this scope's state repo example-org/gadgets is public"
denied gadgets "$privacy"
denied widgets "example-org/widgets#7: GitHub host 'github[.]example' is not one gh is logged into"

# Keep the issue, visibility and membership identical. Only its scenario URL changes.
sed 's|https://github\.example/example-org/widgets/issues/7"|https://github.com/example-org/widgets/issues/7"|' \
  "$here/fixtures/cloud-triage-privacy-facts.json" > "$state/facts.json" || fail "fixture URL"
denied gadgets "$privacy"
create widgets
require_exit 0 "$out"
"$(candidate_python)" - "$state/judgements.yaml" <<'PY' || fail "b1 does not contain exactly widgets#7"
import sys
import yaml

with open(sys.argv[1]) as f:
    batches = yaml.safe_load(f)["batches"]
assert [(b["id"], b["ids"]) for b in batches] == [("b1", ["widgets#7"])]
PY
echo "ok: cloud-triage-privacy-guard"
