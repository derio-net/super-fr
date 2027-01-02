# Shared by tests/scenarios/<row>.sh (sourced, never run on its own).
#
# A scenario drives the INSTALLED `fr` (first on PATH) from its working
# directory, which `fr verification walk` and tests/integration/test_scenarios.py
# both make a fresh `git init` fixture. It asserts with grep on the CLI's output
# and exits non-zero on the first failed assertion. It never reaches a forge.
set -u
unset FR_HARNESS_FR   # the candidate is judged on its own, not on the operator's pin
# A git hook and `git rebase -x` export GIT_DIR (a hook GIT_INDEX_FILE too) naming the
# checkout they run in. Inherited, it points every git command below at THAT repository,
# not this fixture: a fixture's commit and `checkout -b` once moved a live run
# worktree's branch (gh#1468). Drop every variable git itself scopes a repository by.
# shellcheck disable=SC2046  # one word per variable name, by design
unset $(git rev-parse --local-env-vars)
export COLUMNS=200 NO_COLOR=1 FR_SKIP_MIGRATION=1 CI=true GIT_TERMINAL_PROMPT=0
export GIT_AUTHOR_NAME=scenario GIT_AUTHOR_EMAIL=scenario@example.invalid
export GIT_COMMITTER_NAME=scenario GIT_COMMITTER_EMAIL=scenario@example.invalid

fail() { echo "SCENARIO FAIL: $*" >&2; exit 1; }

# expect_grep <pattern> <text> <what>: <text> must match <pattern> (ERE). The text is a here
# string, not a pipe: `grep -q` stops at the first match, so under `pipefail` a page too long
# for the pipe ended its writer by SIGPIPE and read as no match.
expect_grep() {
  grep -Eq -- "$1" <<< "$2" || { printf '%s\n' "$2" >&2; fail "$3 (no match for: $1)"; }
}

# refuse_grep <pattern> <text> <what>: <text> must NOT match <pattern>.
refuse_grep() {
  if grep -Eq -- "$1" <<< "$2"; then printf '%s\n' "$2" >&2; fail "$3 (unexpected: $1)"; fi
}

# run_fr <var> <args...>: capture combined output into <var>, exit code in RC.
run_fr() {
  local __var="$1"; shift
  local __out
  __out="$(fr "$@" 2>&1)"; RC=$?
  printf -v "$__var" '%s' "$__out"
}

require_exit() { [ "$RC" -eq "$1" ] || fail "expected exit $1, got $RC: $2"; }

# confirm_writer <dir> <scope options...>: make <dir> its scope's confirmed triage state
# directory (derio-net/super-fr#2417), as an operator does once for a custom --dir that syncs,
# acts or publishes. <dir> must exist.
confirm_writer() {
  local __out
  __out="$(fr triage state writer "${@:2}" --dir "$1" --yes 2>&1)" \
    || fail "could not confirm $1 as the state directory: $__out"
}

command -v fr >/dev/null || fail "no fr on PATH"

# ART: the artifact root, repo-relative, as fr itself answers it (`fr settings paths`), never
# spelled in a scenario (spec 2026-12-09-quiet-cutover R47). The answer is the artifact dir
# below the root fr names (`FR_ARTIFACT_ROOT`), so it holds under every placement. Read once, at
# source time; a scenario sourced outside a repo gets the pinned fallback, so `set -u` never aborts.
# fr is asked only in a fresh repo (no commit, no remote): anywhere else
# `scenario_require_fresh_repo` refuses before the first fr call, and sourcing must not make one.
_fr_paths=""
if ! git rev-parse --verify -q HEAD >/dev/null 2>&1 && [ -z "$(git remote 2>/dev/null)" ]; then
  _fr_paths="$(fr settings paths --shell 2>/dev/null)"
fi
_fr_base="$(printf '%s\n' "$_fr_paths" | sed -n "s/^FR_ARTIFACT_ROOT=//p" | head -n 1 | tr -d "'")"
ART="$(printf '%s\n' "$_fr_paths" | sed -n "s/^FR_SUPERPOWERS_DIR=//p" | head -n 1 | tr -d "'")"
ART="${ART#"$_fr_base"/}"
if [ -z "$_fr_base" ] || [ -z "$ART" ] || [ "${ART#/}" != "$ART" ]; then
  ART="docs/fr"  # fr-paths-fallback: fr could not answer (no repo yet)
fi
unset _fr_paths _fr_base
# OLD_ART: the root before the rename (`fr.artifacts.paths.OLD_ARTIFACT_ROOT`, spec
# 2026-12-09-quiet-cutover R48). It never moves: the configuration kinds' old paths
# (`LEGACY_CONFIG`) and a repo not yet renamed live below it.
OLD_ART="docs/superpowers"  # fr-paths-fallback: the frozen old root, never derived

# template_root <dir>: fill the artifact-root token in the text files of a copied fixture tree
# (tests/fixture_loader.py does the same for the Python tests).
template_root() {
  find "$1" -type f -exec sed -i.bak "s|{{ARTIFACT_ROOT}}|${ART}|g" {} + &&
    find "$1" -type f -name '*.bak' -delete
}

# scenario_require_fresh_repo: refuse unless the working directory is the toplevel of a
# freshly `git init`ed repo, with no commit and no remote: the fixture
# tests/integration/test_scenarios.py and `fr verification walk` hand a scenario (review
# p6-r5). A scenario that adds an origin, commits or pushes calls it FIRST, so one run
# from a real checkout refuses before it touches anything: one committed onto `main` and
# tried to push to the real remote. Run a scenario through
# `uv run pytest tests/integration/test_scenarios.py -k <name>`.
scenario_require_fresh_repo() {
  local top
  top="$(git rev-parse --show-toplevel 2>/dev/null)" ||
    fail "not a fresh fixture: $(pwd) is not a git repo (run scenarios through tests/integration/test_scenarios.py)"
  [ "$(cd "$top" && pwd -P)" = "$(pwd -P)" ] ||
    fail "not a fresh fixture: $(pwd) is not the toplevel of its repo ($top)"
  if git rev-parse --verify -q HEAD >/dev/null 2>&1; then
    fail "not a fresh fixture: $(pwd) has commits; this scenario commits and pushes, so it runs only in a freshly \`git init\`ed repo (tests/integration/test_scenarios.py)"
  fi
  [ -z "$(git remote 2>/dev/null)" ] ||
    fail "not a fresh fixture: $(pwd) has a remote ($(git remote | tr '\n' ' ')); this scenario adds its own origin and pushes to it"
}

# Long-prefix uv entrypoints may have a /bin/sh trampoline, not a Python shebang.
# Resolve the installed tool's symlink, then use its own sibling interpreter.
candidate_python() {
  local exe target i
  exe="$(command -v fr)"
  for i in 1 2 3 4 5 6 7 8; do
    [ -L "$exe" ] || break
    target="$(readlink "$exe")"
    case "$target" in /*) exe="$target" ;; *) exe="$(dirname "$exe")/$target" ;; esac
  done
  [ ! -L "$exe" ] || fail "candidate fr symlink loop"
  [ -x "$(dirname "$exe")/python" ] || fail "no candidate tool interpreter beside fr"
  printf '%s\n' "$(dirname "$exe")/python"
}

# brief_unit <advance output> [<key>]: a field (default `ticket`) of the unit a schema-2 `fr run
# advance` briefed: its return names the issued ticket, and a ticketed writer its `revision`
# too (spec 2026-12-batch-workflow-solo §C).
brief_unit() {
  printf '%s\n' "$1" | "$(candidate_python)" -c 'import json,sys
print(json.loads([line for line in sys.stdin if line.startswith("{")][-1])["unit"][sys.argv[1]])' \
    "${2:-ticket}" || fail "no unit ${2:-ticket} in the brief: $1"
}
brief_ticket() { brief_unit "$1" ticket; }

# matrix_fragment [<feature>]: stdin is a document in the RETIRED matrix shape
# (`schema_version`/`org`/`repo`, then `rows:` LAST); writes its rows, byte for
# byte, as the acceptance fragment docs/acceptance/features/<feature>.yaml
# (default `legacy`), carrying `repo: <org>/<repo>` (spec 2026-11-04 R16).
matrix_fragment() {
  local feature="${1:-legacy}"
  mkdir -p docs/acceptance/features
  awk -v feature="$feature" '
    /^schema_version:/ && !rows { next }
    /^org:/ && !rows { org = $2; next }
    /^repo:/ && !rows { repo = $2; next }
    /^rows:/ && !rows {
      print "schema_version: 2"; print "feature: " feature; print "repo: " org "/" repo
      print; rows = 1; next
    }
    rows { print }
  ' > "docs/acceptance/features/$feature.yaml"
}

# quiet_clone [<triage.yaml text>]: make the clone at $PWD quiet (`fr settings init --quiet`
# pushes origin/fr-config with the switch) and, given a text, put it as `.fr/triage.yaml` on
# fr-config too: under quiet the driver reads its configuration from that branch, and it
# refuses a pass whose collected config differs from it (gates-and-queue R30 leaves the batch
# engine only quiet and stealth repos). Plumbing only: no checkout of fr-config.
quiet_clone() {
  fr settings init --quiet >/dev/null 2>&1 || fail "the quiet switch"
  [ $# -eq 0 ] && return 0
  quiet_config "$1"
}

# quiet_config <triage.yaml text>: put it as `.fr/triage.yaml` on the quiet clone's fr-config.
quiet_config() {
  git fetch -q origin fr-config || fail "fetch fr-config"
  local blob dot root commit
  blob="$(printf '%s' "$1" | git hash-object -w --stdin)" || fail "the config blob"
  dot="$( { git ls-tree origin/fr-config:.fr | grep -v $'\ttriage.yaml$';
            printf '100644 blob %s\ttriage.yaml\n' "$blob"; } | git mktree)" || fail ".fr tree"
  root="$( { git ls-tree origin/fr-config | grep -v $'\t.fr$';
             printf '040000 tree %s\t.fr\n' "$dot"; } | git mktree)" || fail "the root tree"
  commit="$(git commit-tree "$root" -p origin/fr-config -m "triage config")" || fail "commit"
  git push -q origin "$commit:refs/heads/fr-config" && git fetch -q origin fr-config \
    || fail "push the config to fr-config"
}

# fr_branch_put <path> <text>: commit one file onto origin/fr (the quiet placement's artifact
# branch, made by quiet_clone) and push it; plumbing only, from the clone at $PWD.
fr_branch_put() { branch_put fr "$1" "$2"; }

# branch_put <branch> <path> <text>: the same onto any branch of origin.
branch_put() {
  git fetch -q origin "$1" || fail "fetch $1"
  local blob tree commit
  blob="$(printf '%s' "$3" | git hash-object -w --stdin)" || fail "the blob"
  tree="$(GIT_INDEX_FILE="$(mktemp -u)" sh -c 'git read-tree "origin/$2" &&
    git update-index --add --cacheinfo "100644,$0,$1" && git write-tree' "$blob" "$2" "$1")" \
    || fail "the tree"
  commit="$(git commit-tree "$tree" -p "origin/$1" -m "chore(fr): $2")" || fail "commit"
  git push -q origin "$commit:refs/heads/$1" && git fetch -q origin "$1" || fail "push $1"
}
