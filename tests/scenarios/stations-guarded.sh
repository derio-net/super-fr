#!/usr/bin/env bash
# Row stations-guarded-configuration (spec 2026-12-batch-station-bindings R3): `.fr/stations.yaml`
# selects access, so the installed `fr hosts check` reads it only from a protected
# configuration branch. A quiet product whose origin is spelled
# git@github.com:example-org/demo.git, served from a local bare repo by a fake ssh, and a fake
# gh replaying the captured rules replies (tests/scenarios/fixtures/config-homes/bin):
#
# - unprotected (the free-plan 403): the shipped stations, and one line saying the file was
#   ignored and why;
# - protected (the approved ruleset): the fetched tip's file, never the configuration
#   worktree's uncommitted copy, and what origin has now when this clone is behind;
# - unreadable: a refusal (exit 2), never "no file";
# - each with and without the `fr-config` worktree;
# - a stealth workspace whose configuration clone is gone: the tracking repo decides. The
#   branch is there: fr says it cannot tell what it holds, and refuses (exit 2) because it
#   cannot read the profile declarations. The branch is not there: the shipped stations,
#   silently.
#
# The repo's file makes `developer` require `browser`, which the herdr runner does not
# provide: a binding refused (exit 1) shows the file was read, one passing (exit 0) that the
# shipped station was used. The model is a Claude Code one, which has no probe: nothing runs.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
fixtures="$here/fixtures/config-homes/bin"

world="$(mktemp -d)"
trap 'cd / && rm -rf "$world"' EXIT
HOME="$world/home" && mkdir -p "$HOME" && export HOME
export XDG_CONFIG_HOME="$HOME/.config" FR_MODELS_CACHE_DIR="$world/models"
export FR_ISOLATION_TARGET=worktree FR_FORGE_API=rest FR_HOST_ID=0123456789abcdef
export PATH="$fixtures:$PATH" FAKE_GH_LOG="$world/gh.log" GIT_SSH_COMMAND="$fixtures/fake-ssh"
export FAKE_SSH_ROOT="$world/ssh"
mkdir -p "$XDG_CONFIG_HOME/fr"
cat > "$XDG_CONFIG_HOME/fr/hosts.yaml" <<'EOF'
schema_version: 1
spaces: [example-org/demo]
bindings:
  developer:
    - {runner: herdr, harness: claude-code, model: claude-x}
EOF
BROWSER='schema_version: 1
stations:
  developer: {requires: [git, browser]}
'

# --- quiet ------------------------------------------------------------------------------
qorigin="$FAKE_SSH_ROOT/example-org/demo.git"
mkdir -p "$FAKE_SSH_ROOT/example-org"
git init -q --bare -b main "$qorigin" || fail "bare quiet origin"
git remote add origin git@github.com:example-org/demo.git
echo seed > README.md
git add -A && git commit -qm seed && git branch -M main && git push -q -u origin main \
  || fail "seed the quiet product"
git remote set-head origin main >/dev/null
export FAKE_RULES=free-plan
run_fr out settings init --quiet
require_exit 0 "$out"
git fetch -q origin fr-config || fail "fetch fr-config: $out"

# put_config <text>: <text> as .fr/stations.yaml on origin's fr-config (plumbing, from here).
put_config() {
  local blob dot root commit
  git fetch -q origin fr-config || fail "fetch fr-config"
  blob="$(printf '%s' "$1" | git hash-object -w --stdin)" || fail "the stations blob"
  dot="$( { git ls-tree origin/fr-config:.fr | grep -v $'\tstations.yaml$';
            printf '100644 blob %s\tstations.yaml\n' "$blob"; } | git mktree)" || fail ".fr tree"
  root="$( { git ls-tree origin/fr-config | grep -v $'\t.fr$';
             printf '040000 tree %s\t.fr\n' "$dot"; } | git mktree)" || fail "the root tree"
  commit="$(git commit-tree "$root" -p origin/fr-config -m stations)" || fail "commit"
  git push -q origin "$commit:refs/heads/fr-config" || fail "push the stations to fr-config"
}
put_config "$BROWSER"
git fetch -q origin fr-config || fail "fetch fr-config"

# check <rules> <exit> <what>: `fr hosts check` with the forge answering <rules>.
check() {
  out="$(FAKE_RULES="$1" fr hosts check 2>&1)"; RC=$?
  require_exit "$2" "$out"
}

for worktree in no yes; do
  if [ "$worktree" = yes ]; then
    wt="$HOME/.cache/fr/worktrees/$(basename "$PWD")/fr-config"
    mkdir -p "$(dirname "$wt")"
    git worktree add -q -B fr-config "$wt" origin/fr-config || fail "the fr-config worktree"
    # an uncommitted copy that would pass: it must never be read
    printf 'schema_version: 1\nstations:\n  developer: {requires: [git]}\n' > "$wt/.fr/stations.yaml"
  fi
  check free-plan 0
  expect_grep 'ignoring stations\.yaml in stations\.yaml on origin/fr-config: fr-config on example-org/demo is not protected' \
    "$out" "unprotected ($worktree worktree): the file is ignored, with the reason"
  [ "$(printf '%s\n' "$out" | grep -c 'ignoring stations\.yaml')" = 1 ] || fail "the ignored line is said more than once: $out"
  expect_grep 'developer #1: herdr / claude-code / claude-x — unprobed' "$out" \
    "unprotected ($worktree worktree): the shipped developer is staffed"
  check approved 1
  expect_grep 'requires browser' "$out" "protected ($worktree worktree): the tip's file is read"
  refuse_grep 'ignoring stations' "$out" "protected ($worktree worktree): nothing is ignored"
  check unreadable 2
  expect_grep 'fr will not read the repo.s stations.*could not be read' "$out" \
    "unreadable ($worktree worktree): a refusal, never no file"
done

# This clone behind origin: protected, what origin has now.
put_config 'schema_version: 1
stations:
  developer: {requires: [git, network]}
'
git update-ref refs/remotes/origin/fr-config "$(git rev-parse origin/fr-config~1)" || fail "fall behind"
check approved 1
expect_grep 'requires network' "$out" "protected: the tip origin has now is read, not the last fetched"

# --- stealth, before its configuration branch exists ----------------------------------------
cd "$world" || fail "cd $world"
track="$world/track.git" sorigin="$world/sorigin.git"
git init -q --bare -b main "$track" && git init -q --bare -b main "$sorigin" || fail "bare repos"
seed="$world/track-seed"
git init -q -b main "$seed" && echo tracking > "$seed/README.md" && git -C "$seed" add -A \
  && git -C "$seed" commit -qm seed && git -C "$seed" push -q "$track" main || fail "seed track"
product="$world/sproduct"
git init -q -b main "$product" && cd "$product" && git remote add origin "$sorigin" \
  && echo s > README.md && git add -A && git commit -qm seed && git push -q -u origin main \
  && git remote set-head origin main >/dev/null || fail "the stealth product"
run_fr out settings init --stealth "$track@main"
require_exit 0 "$out"
run_fr out isolation up --branch feat/s --stealth "$track@main"
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/sproduct/feat__s" || fail "no stealth workspace: $out"
clone="$(ls -d "$HOME"/.cache/fr/worktrees/sproduct/stealth--*-config 2>/dev/null | head -n 1)"
[ -n "$clone" ] || fail "no stealth configuration clone"
# A clone that is gone is not a branch that is not there: fr asks the tracking repo.
rm -rf "$clone"
git -C "$track" rev-parse -q --verify refs/heads/main-config >/dev/null || fail "main-config was not created"
run_fr out hosts check
require_exit 2 "$out"
expect_grep 'cannot tell whether origin/main-config holds stations\.yaml.*not protected' "$out" \
  "the clone is gone but the branch is there: fr says it cannot tell what is on it"
expect_grep 'will not read the profile declarations' "$out" \
  "the clone is gone but the branch is there: no profiles is never the answer"
git -C "$track" update-ref -d refs/heads/main-config || fail "delete main-config"
run_fr out hosts check
require_exit 0 "$out"
expect_grep 'developer #1: herdr / claude-code / claude-x — unprobed' "$out" \
  "no configuration branch yet: the shipped stations"
refuse_grep 'ignoring|will not' "$out" "no configuration branch yet: nothing is said"

echo "ok: stations-guarded"
