#!/usr/bin/env bash
# Rows s1-old-paths-refused, s1-old-settings-copy-retired, s1-shell-readers-refuse and
# s1-config-argv-from-tip: S1's follow-ups (spec 2026-11-28-s1-followups, its candidate
# walk; plan 2026-11-28-s1-followups P4.T3.S1). Against the installed candidate, in scratch
# directories with a scratch HOME and local bare origins (no network), with the transition
# ENDED (`FR_OLD_PATHS=refuse`, which is what fr 9.2 does by itself):
#
# 1. a configuration file found only at its old path (models, profiles) makes its reader
#    exit 2 naming the new home and `fr migrate artifacts --yes`; a per-kind
#    FR_SHIPPED_<KIND>_DIR variable makes the command that resolves that kind exit 2 naming
#    FR_SHIPPED_DEFAULTS_DIR; the migration still moves the old paths (R1-R3, R6);
# 2. under quiet, a repo whose switch exists only at `fr:settings.yaml` is refused naming the
#    migration (never `fr settings sync`); the migration creates `fr-config` and leaves the
#    old copy byte for byte; `fr settings init --quiet` writes `fr-config` and no `fr`;
#    `fr settings sync` exits 2, retired (R4, R5);
# 3. the hook library of this checkout (the Claude Code and Hermes edit gate), run with
#    FR_OLD_PATHS=refuse, denies a base-clone edit that only `.fr-isolation-allow` allowed,
#    allows one `.fr/isolation-allow` names, and keeps a repo with only the old switch
#    gated; the library the candidate's `fr hermes install` DELIVERS, run with FR_OLD_PATHS
#    unset, reads its own VERSION: 9.1.0 still reads the old allowlist, 9.2.0, an unreadable
#    VERSION and none do not; `validate-plans.sh` ignores the old plan-config and says to
#    migrate (R7, R8, R9);
# 4. under quiet with the forge enforcing rules on `fr-config`, a walk runs the `.fr/`
#    program of its install and scenario argv from the fetched tip, never from the
#    checkout; and `fr run advance` refuses a `kind: cli` step naming a `.fr/` path before
#    it runs (R11, R12).
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
fixtures="$here/fixtures/config-homes/bin"
LIB="$here/../../plugins/super-fr/hooks/lib/fr-isolation-decision.sh"
[ -r "$LIB" ] || fail "no decision library at $LIB"

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
HOME="$world/home" && mkdir -p "$HOME" && export HOME
export FR_ISOLATION_TARGET=worktree FR_FORGE_API=rest FR_HOST_ID=0123456789abcdef
export PATH="$fixtures:$PATH" FAKE_GH_LOG="$world/gh.log" GIT_SSH_COMMAND="$fixtures/fake-ssh"
unset FR_SHIPPED_DEFAULTS_DIR FR_SHIPPED_WORKFLOWS_DIR FR_SHIPPED_VERIFICATIONS_DIR FR_SHIPPED_LENSES_DIR
export FR_OLD_PATHS=refuse   # the ended side, whatever this candidate's own release is
QUIET='schema: 1
placement: quiet
forge:
  labels: off
'
py="$(candidate_python)"
wheel="$("$py" -I -c 'import fr, os; print(os.path.dirname(fr.__file__))')"

run_fr paths settings paths --shell
require_exit 0 "$paths"
expect_grep '^FR_OLD_PATHS_ENDED=1$' "$paths" "FR_OLD_PATHS=refuse ends the transition"

# --- 1. old paths and per-kind variables refuse (R1-R3, R6) -----------------------------
mkdir -p docs/superpowers .devcontainer
printf 'opencode:\n  hard: m\n' > docs/superpowers/models.yaml
printf 'schema_version: 2\nprofiles:\n  dev:\n    purpose: dev\n    secrets: []\ndefault: dev\nforge:\n  type: github\nci:\n  type: github-actions\ntracking:\n  type: github\n' \
  > .devcontainer/fr-profiles.yaml
run_fr out models resolve --harness opencode --tier hard
require_exit 2 "$out"
expect_grep 'docs/superpowers/models\.yaml is an old configuration path, read only before fr 9\.2' "$out" \
  "an old models file is refused naming itself"
expect_grep '\.fr/models\.yaml' "$out" "the refusal names the new home"
expect_grep 'fr migrate artifacts --yes' "$out" "the refusal names the migration"
run_fr out services
require_exit 2 "$out"
expect_grep '\.devcontainer/fr-profiles\.yaml is an old configuration path' "$out" \
  "an old profiles file is refused naming itself"
expect_grep '\.fr/profiles\.yaml.*fr migrate artifacts --yes' "$out" "the refusal names the new profiles home"

alt="$world/defaults"
mkdir -p "$alt/workflows" "$alt/verifications" "$alt/lenses"
for pair in "WORKFLOWS workflows workflow check --all" "VERIFICATIONS verifications verification list" \
  "LENSES lenses lenses list"; do
  set -- $pair
  var="FR_SHIPPED_$1_DIR"; dir="$2"; shift 2
  out="$(env "$var=$alt/$dir" fr "$@" 2>&1)"; RC=$?
  require_exit 2 "$out"
  expect_grep "\\\$$var is no longer read" "$out" "$var is refused"
  expect_grep "FR_SHIPPED_DEFAULTS_DIR/$dir/" "$out" "$var's refusal names its replacement"
  refuse_grep "(set|use|export) \\\$?$var" "$out" "no refusal offers a per-kind variable"
done
out="$(FR_SHIPPED_DEFAULTS_DIR="$alt" fr lenses list 2>&1)"; RC=$?
require_exit 0 "$out"   # the one variable still points the resolver at another tree

run_fr out migrate artifacts --yes
require_exit 0 "$out"
[ -f .fr/models.yaml ] && [ -f .fr/profiles.yaml ] || fail "the migration did not move the old paths: $out"
[ ! -e docs/superpowers/models.yaml ] && [ ! -e .devcontainer/fr-profiles.yaml ] \
  || fail "the migration left the old paths behind"
run_fr out models resolve --harness opencode --tier hard
require_exit 0 "$out"
expect_grep '^m$' "$out" "the moved models file is read"

# --- 2. quiet: one settings file, the old copy retired (R4, R5) ---------------------------
export FAKE_SSH_ROOT="$world/ssh"
mkdir -p "$FAKE_SSH_ROOT/example-org"
qorigin="$FAKE_SSH_ROOT/example-org/demo.git"
git init -q --bare -b main "$qorigin" || fail "bare quiet origin"
q="$world/demo"
git init -q -b main "$q" || fail "quiet product"
cd "$q" || fail "cd $q"
git remote add origin git@github.com:example-org/demo.git
echo seed > README.md
git add -A && git commit -qm seed && git push -q -u origin main || fail "seed the quiet product"
git remote set-head origin main >/dev/null
git checkout -q --orphan fr && git rm -rfq . && printf '%s' "$QUIET" > settings.yaml \
  && git add -A && git commit -qm fr && git push -q origin fr && git checkout -q main \
  && git branch -qD fr || fail "the pre-S1 switch on fr"
git fetch -q origin || fail "fetch"
old_blob="$(git --git-dir="$qorigin" rev-parse fr:settings.yaml)"

run_fr out settings show
require_exit 2 "$out"
expect_grep 'fr migrate artifacts --yes' "$out" "an old-only switch is refused naming the migration"
refuse_grep 'settings sync' "$out" "no message names fr settings sync"

run_fr out migrate artifacts --yes
require_exit 0 "$out"
[ -n "$(git --git-dir="$qorigin" for-each-ref refs/heads/fr-config)" ] \
  || fail "the migration did not create fr-config from the old switch: $out"
[ "$(git --git-dir="$qorigin" rev-parse fr:settings.yaml)" = "$old_blob" ] \
  || fail "R4: the old copy was rewritten"
run_fr out settings show
require_exit 0 "$out"
expect_grep '^placement +quiet +quiet$' "$out" "fr-config now holds the switch"
refuse_grep 'settings sync|differ' "$out" "no refusal about the old copy"
run_fr out settings sync
require_exit 2 "$out"
expect_grep 'no longer keeps an old settings copy' "$out" "fr settings sync is retired"
run_fr out settings sync --yes --expect "$(git --git-dir="$qorigin" rev-parse fr-config)"
require_exit 2 "$out"

# A fresh quiet repo: init writes fr-config and never the old branch.
fresh_origin="$FAKE_SSH_ROOT/example-org/fresh.git"
git init -q --bare -b main "$fresh_origin" || fail "bare fresh origin"
f="$world/fresh"
git init -q -b main "$f" && cd "$f" || fail "fresh product"
git remote add origin git@github.com:example-org/fresh.git
echo seed > README.md
git add -A && git commit -qm seed && git push -q -u origin main || fail "seed the fresh product"
git remote set-head origin main >/dev/null
run_fr out settings init --quiet
require_exit 0 "$out"
[ -n "$(git --git-dir="$fresh_origin" for-each-ref refs/heads/fr-config)" ] || fail "init made no fr-config: $out"
[ -n "$(git --git-dir="$fresh_origin" for-each-ref refs/heads/fr)" ] \
  || fail "init made no fr branch: a quiet command creates its fr worktree from origin/fr"
git --git-dir="$fresh_origin" ls-tree --name-only fr | grep -qx settings.yaml \
  && fail "R4: init wrote the old copy on the fr branch"

# --- 3. the shell readers (R7, R8) ----------------------------------------------------------
# decide <dir> <file>: the library's edit decision in a clean shell (0 allow, 1 deny)
decide() {
  local dir="$1" file="$2"
  ( cd "$dir" && bash -c '. "$1"; fr_isolation_decide_edit "$2"' _ "$LIB" "$file" )
}
g="$world/gate"
git init -q -b main "$g" && cd "$g" || fail "gate repo"
mkdir -p docs/superpowers/plans data
echo x > data/f.txt && echo y > README.md
git add -A && git commit -qm x || fail "gate commit"
decide "$g" "$g/data/f.txt" && fail "an fr-enabled base clone allowed an edit with no allowlist"
printf 'data/**\n' > .fr-isolation-allow
decide "$g" "$g/data/f.txt" && fail "the old .fr-isolation-allow still allowed an edit"
mkdir -p .fr && printf 'data/**\n' > .fr/isolation-allow
decide "$g" "$g/data/f.txt" || fail ".fr/isolation-allow did not allow its own path"
# R8: only the old switch (no plans dir, no profile): the base clone stays gated.
o="$world/oldswitch"
git init -q -b main "$o" && cd "$o" || fail "old-switch repo"
git remote add origin "$qorigin"
echo x > f.txt && git add -A && git commit -qm x || fail "old-switch commit"
git fetch -q origin "+refs/heads/fr:refs/remotes/origin/fr" || fail "fetch the old switch"
decide "$o" "$o/f.txt" && fail "R8: a repo with only the old switch was left ungated"
# A DELIVERED copy of the library reads its own version source, with FR_OLD_PATHS unset:
# the candidate's `fr hermes install` puts the hook tree in a scratch Hermes home and writes
# its VERSION beside it (R7, R9). 9.1.0 is the open side (the old allowlist still allows);
# 9.2.0 and an unreadable VERSION are the ended side (the old allowlist allows nothing).
hh="$world/hermes"
run_fr out hermes install --source "$here/../.." --home "$hh"
require_exit 0 "$out"
dlib="$(find "$hh" -name fr-isolation-decision.sh -path '*/lib/*' | head -n 1)"
[ -n "$dlib" ] || fail "fr hermes install delivered no decision library under $hh: $out"
dver="$(dirname "$dlib")/../VERSION"
[ -f "$dver" ] || fail "fr hermes install wrote no VERSION beside the delivered library"
decide_delivered() { ( cd "$1" && env -u FR_OLD_PATHS bash -c '. "$1"; fr_isolation_decide_edit "$2"' _ "$dlib" "$2" ); }
d="$world/delivered"
git init -q -b main "$d" && cd "$d" || fail "delivered-gate repo"
mkdir -p docs/superpowers/plans data
echo x > data/f.txt && printf 'data/**\n' > .fr-isolation-allow
git add -A && git commit -qm x || fail "delivered-gate commit"
printf '9.1.0\n' > "$dver"
decide_delivered "$d" "$d/data/f.txt" || fail "a 9.1.0 delivered library did not read the old allowlist"
printf '9.2.0\n' > "$dver"
decide_delivered "$d" "$d/data/f.txt" && fail "a 9.2.0 delivered library still read the old allowlist"
printf 'not a version\n' > "$dver"
decide_delivered "$d" "$d/data/f.txt" && fail "a delivered library with an unreadable VERSION still read the old allowlist"
rm -f "$dver"
decide_delivered "$d" "$d/data/f.txt" && fail "a delivered library with no VERSION still read the old allowlist"
# validate-plans.sh ignores the old plan-config and says to migrate.
v="$world/plans"
git init -q -b main "$v" && cd "$v" || fail "plans repo"
mkdir -p docs/superpowers/plans
printf 'header:\n  required:\n    - Status\n    - Owner\n' > docs/superpowers/plan-config.yaml
printf '# X\n\n**Status:** Not Started\n' > docs/superpowers/plans/2026-01-01-x.md
vout="$(bash "$wheel/data/validate-plans.sh" docs/superpowers/plans/2026-01-01-x.md 2>&1)"; RC=$?
require_exit 0 "$vout"
expect_grep 'plan-config\.yaml is ignored: since fr 9\.2 .* fr migrate artifacts --yes' "$vout" \
  "validate-plans.sh says it ignores the old plan-config and names the migration"
refuse_grep 'missing \*\*Owner:\*\*' "$vout" "the old plan-config's rules did not apply"


# --- 4. quiet, enforced: `.fr/` programs run from the fetched tip (R11, R12) ---------------
# `demo` (part 2) has an `fr-config` of one commit. Put the repo's own install, scenario
# helper and strategy on it, as a reviewed change would have.
cd "$q" || fail "cd $q"
edit="$world/qedit"
git clone -q -b fr-config "$qorigin" "$edit" || fail "clone fr-config"
mkdir -p "$edit/.fr/verifications"
cat > "$edit/.fr/candidate-install" <<'INSTALL'
#!/bin/sh
mkdir -p "$1/bin"
printf '#!/bin/sh\necho fake\n' > "$1/bin/fakefr"
chmod +x "$1/bin/fakefr"
echo fakefr
INSTALL
chmod +x "$edit/.fr/candidate-install"
printf '#!/bin/sh\necho "$0" >> "%s"\n' "$world/scen.log" > "$edit/.fr/scen.sh"
cat > "$edit/.fr/verifications/mine.yaml" <<'STRATEGY'
verification: mine
schema: 1
description: the repo's own strategy, with a scenario helper under .fr/
when: pre-merge
driver: agent
install: .fr/candidate-install {prefix} {worktree}
scenario: sh {repo}/.fr/scen.sh {scenario}
source: worktree
STRATEGY
mkdir -p "$edit/.fr/workflows"
cat > "$edit/.fr/workflows/cli-fr.yaml" <<SHAPE
workflow: cli-fr
schema: 1
unit: run
steps:
  - id: touch
    kind: cli
    run: sh .fr/x.sh; touch $world/cli-ran
SHAPE
git -C "$edit" add -A && git -C "$edit" commit -qm "strategy, install and scenario helper" \
  && git -C "$edit" push -q origin fr-config || fail "push the reviewed configuration"
git fetch -q origin || fail "fetch"
export FAKE_RULES=approved
run_fr out isolation up --branch feat/w
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/demo/feat__w" || fail "no workspace: $out"
run_fr out run start fr-goal --branch feat/w --run-id w
require_exit 0 "$out"
run_fr out run advance w
require_exit 0 "$out"
load_paths() { local p; p="$(fr settings paths --shell 2>/dev/null)" || fail "fr settings paths --shell failed"; eval "$p"; }
load_paths
mkdir -p "$FR_SPECS_DIR"
printf '# W\n\n## Design shape\n\nnone — a scenario fixture\n\n## Verification\n\nstrategy: mine\n' \
  > "$FR_SPECS_DIR/2026-11-28-w-design.md"
run_fr out run resolve w --step brainstorm --state done --answered-by agent \
  --emitted spec=docs/superpowers/specs/2026-11-28-w-design.md
require_exit 0 "$out"
mkdir -p tests/scenarios && printf '#!/bin/sh\n' > tests/scenarios/w.sh && chmod +x tests/scenarios/w.sh
run_fr out acceptance init
require_exit 0 "$out"
run_fr out acceptance add --id w-row --capability w --acceptance "w works" \
  --origin spec:2026-11-28-w-design#R1 --status walk-owed --verify mine --scenario tests/scenarios/w.sh \
  --notes "scenario fixture" --repo example-org/demo
require_exit 0 "$out"
git add -A && git commit -qm "the row and its scenario" || fail "commit the row"
out="$(fr verification walk --run w --model scenario 2>&1)"; RC=$?
require_exit 0 "$out"
expect_grep '^row:w-row: ok' "$out" "the row's scenario ran"
expect_grep 'running \.fr/ as origin/fr-config has it at [0-9a-f]+' "$out" "the walk runs the fetched tip"
[ -s "$world/scen.log" ] || fail "the scenario helper under .fr/ never ran"
ran="$(cat "$world/scen.log")"
expect_grep 'fr-config-tip-' "$ran" "the .fr/ scenario helper ran from the exported tip"
refuse_grep "$q|worktrees/demo/" "$ran" "the .fr/ scenario helper never ran from a checkout"

# R12: a `kind: cli` step naming a `.fr/` path is refused before it runs.
cd "$q" || fail "cd $q"
run_fr out isolation up --branch feat/c
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/demo/feat__c" || fail "no workspace: $out"
run_fr out run start cli-fr --branch feat/c --run-id c
require_exit 0 "$out"
run_fr out run advance c
require_exit 2 "$out"
expect_grep 'touch: the command holds `\.fr/x\.sh` \(a `\.fr/` path\)' "$out" "the refusal names the step and the .fr/ segment as written"
expect_grep 'cannot be pointed at the reviewed tip of the configuration branch' "$out" \
  "the refusal is the cli-step one (cli_step_refusal)"
[ ! -e "$world/cli-ran" ] || fail "the cli step ran"

echo "ok: s1-followups"
