#!/usr/bin/env bash
# Rows triage-preview-copy-isolated, triage-preview-copy-cannot-act and
# triage-confirmed-writer-publishes (derio-net/super-fr#2417): a whole copy of a scope's state
# directory, `.git`, `.state-ref`, `.state-writer` and `scope.yaml` included, renders and edits
# its own files and moves nothing else. With a base that matches the tip, with a live lease,
# and behind a moved tip, `fr triage overview --dir <copy>` and `fr triage batches --publish
# --dir <copy>` exit 0 with one notice each, and the live directory's files, the bare
# remote's refs and the publish marker stay byte for byte as they were. An acting command in
# the copy exits 2 naming `fr triage state writer`. The default directory still syncs,
# publishes and evicts its oldest of 30 snapshots on the branch; a custom directory publishes
# only after `fr triage state writer --yes`.
# Synthetic home, host id and scope; the state remote is a bare repo standing in for GitHub
# through git's own `url.<base>.insteadOf`; the one forge read (the privacy guard's
# `GET repos/derio-net/super-fr`) is fixtures/cloud-triage-state/bin/gh. The facts are
# fixtures/settle-facts.json.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
export FR_HOST_ID=0123456789abcdef FR_FORGE_API=rest
export PATH="$here/fixtures/cloud-triage-state/bin:$PATH"
repo=derio-net/super-fr
scope=derio-net--super-fr

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home" FAKE_GH_LOG="$world/gh.log"
# git's global config is this world's own file, so the insteadOf below reaches nothing else.
export GIT_CONFIG_GLOBAL="$world/gitconfig"
mkdir -p "$HOME"
git init -q --bare "$world/state.git" || fail "bare remote"
git config --global url."$world/state.git".insteadOf "https://github.com/$repo.git" \
  || fail "insteadOf"
marker="$world/published"
oldest=20200101T000000000000Z.json

refs() { git -C "$world/state.git" for-each-ref --format='%(refname) %(objectname)'; }
tip() { git -C "$world/state.git" for-each-ref --format='%(objectname)' refs/heads/fr-triage/; }
sums() {  # every file below $1 but the repository, by content
  (cd "$1" && find . -type f ! -path './.git/*' | LC_ALL=C sort | while read -r f; do
    printf '%s %s\n' "$(git hash-object "$f")" "$f"
  done)
}
seen() { [ -e "$marker" ] && git hash-object "$marker" || echo none; }
# once <out> <what>: the notice is printed exactly once
once() {
  local n
  n="$(grep -c 'nothing was fetched or pushed' <<< "$1")"
  [ "$n" = 1 ] || { printf '%s\n' "$1" >&2; fail "$2: $n notices, not one"; }
}

# The scope's default directory: its first use makes it a repository of its own (R17).
run_fr out triage batch list --repo "$repo"
require_exit 0 "$out"
live="$HOME/.cache/fr/triage/$scope"
cp "$here/fixtures/settle-facts.json" "$live/facts.json"
printf 'schema: 6\ntiers: [{n: 1, title: Now}]\nissues:\n  super-fr#101: {tier: 1}\n' \
  > "$live/judgements.yaml"
printf 'state_repo: %s\n' "$repo" > "$live/scope-durable.yaml"
printf 'publish: [sh, -c, "echo published >> %s"]\n' "$marker" > "$live/scope.yaml"
mkdir -p "$live/snapshots"
snap='{"schema_version": 2, "batches": {}, "issues": {}, "prs": {}, "figures": {}}'
for d in $(seq -w 1 30); do printf '%s\n' "$snap" > "$live/snapshots/202001${d}T000000000000Z.json"; done
run_fr out triage state push --repo "$repo"
require_exit 0 "$out"
[ -n "$(tip)" ] || fail "the default directory pushed no state"
[ -f "$live/.state-writer" ] || fail "the default directory did not confirm itself"

# The preview: a whole copy, whose inputs then change.
copy="$world/copy"
cp -R "$live" "$copy" || fail "copy"
printf 'schema: 6\ntiers: [{n: 1, title: Soon}]\nissues:\n  super-fr#101: {tier: 1}\n' \
  > "$copy/judgements.yaml"
base="$(cat "$copy/.state-ref")"

preview() {  # <case>: render and publish from the copy; nothing outside it moves
  local before_live before_refs before_marker
  before_live="$(sums "$live")" before_refs="$(refs)" before_marker="$(seen)"
  run_fr out triage overview --repo "$repo" --dir "$copy"
  require_exit 0 "$out"
  once "$out" "overview in the copy ($1)"
  expect_grep "fr triage state writer --repo $repo --dir $copy --yes" "$out" \
    "the notice names the command ($1)"
  run_fr out triage batches --publish --repo "$repo" --dir "$copy"
  require_exit 0 "$out"
  expect_grep 'could not publish the board' "$out" "the withheld publish warns ($1)"
  [ "$(sums "$live")" = "$before_live" ] || fail "the live directory changed ($1)"
  [ "$(refs)" = "$before_refs" ] || fail "the remote's refs moved ($1)"
  [ "$(seen)" = "$before_marker" ] || fail "the copy published ($1)"
  [ "$(cat "$copy/.state-ref")" = "$base" ] || fail "the copy's base changed ($1)"
  [ -f "$live/snapshots/$oldest" ] || fail "the live oldest snapshot went ($1)"
}

preview matching-tip
[ ! -e "$copy/snapshots/$oldest" ] || fail "the copy kept 31 snapshots"
now="$(date -u +%Y-%m-%dT%H:%M:%S+00:00)"
later="$(date -u -d '+1 hour' +%Y-%m-%dT%H:%M:%S+00:00 2>/dev/null \
  || date -u -v+1H +%Y-%m-%dT%H:%M:%S+00:00)"
printf 'holder: s-00000000 host:other\nstarted: %s\nexpires: %s\n' "$now" "$later" \
  > "$copy/lease.yaml"
preview live-lease
printf 'schema: 2\n' > "$live/origins.yaml"
run_fr out triage state push --repo "$repo"
require_exit 0 "$out"
[ "$(cat "$live/.state-ref")" != "$base" ] || fail "the tip did not move"
preview moved-tip

# An act in the copy exits 2 before it writes anything.
before="$(git hash-object "$copy/judgements.yaml")"
run_fr out triage batch create b9 --title t --issue super-fr#101 --yes --repo "$repo" --dir "$copy"
require_exit 2 "$out"
expect_grep 'fr triage state writer' "$out" "the refusal names the writer command"
[ "$(git hash-object "$copy/judgements.yaml")" = "$before" ] || fail "the refused act wrote"
[ "$(seen)" = none ] || fail "something published from the copy"

# The default directory still publishes, syncs and evicts its oldest snapshot on the branch.
run_fr out triage batches --publish --repo "$repo"
require_exit 0 "$out"
[ "$(wc -l < "$marker" | tr -d ' ')" = 1 ] || fail "the default directory did not publish"
pushed="$(tip)"
run_fr out triage overview --repo "$repo"
require_exit 0 "$out"
refuse_grep 'nothing was fetched or pushed' "$out" "the default directory printed the notice"
[ "$(tip)" != "$pushed" ] || fail "the default directory did not push the new snapshot"
names="$(git -C "$world/state.git" ls-tree --name-only "$(tip):snapshots")"
[ "$(wc -l <<< "$names" | tr -d ' ')" = 30 ] || fail "the branch does not keep 30 snapshots"
refuse_grep "$oldest" "$names" "the oldest snapshot is still on the branch"

# A custom directory publishes only once it is confirmed.
custom="$world/custom"
git init -q "$custom" || fail "custom"
run_fr out triage state fetch --repo "$repo" --dir "$custom" --state-repo "$repo"
require_exit 0 "$out"
[ ! -e "$custom/.state-writer" ] || fail "an explicit fetch confirmed the directory"
cp "$live/facts.json" "$live/scope.yaml" "$custom/"
run_fr out triage batches --publish --repo "$repo" --dir "$custom"
require_exit 0 "$out"
[ "$(wc -l < "$marker" | tr -d ' ')" = 1 ] || fail "an unconfirmed custom directory published"
run_fr out triage state writer --repo "$repo" --dir "$custom"
require_exit 1 "$out"
run_fr out triage state writer --repo "$repo" --dir "$custom" --yes
require_exit 0 "$out"
run_fr out triage batches --publish --repo "$repo" --dir "$custom"
require_exit 0 "$out"
[ "$(wc -l < "$marker" | tr -d ' ')" = 2 ] || fail "the confirmed custom directory did not publish"
echo "ok: triage-preview-copy"
