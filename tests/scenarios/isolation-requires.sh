#!/usr/bin/env bash
# Row worker-refuses-a-start-without-its-prerequisites (spec 2026-12-batch-prerequisite-ancestry
# R7, R8, R15). A fixture repo with a local bare origin, host-worktree mode, no container.
# `land` is a commit of the clone that origin's main lacks. Without a record, `fr isolation up`
# makes a new branch, reuses a local one and resumes a workspace as before; with origin
# unreachable it is refused by the placement read as before, and with `--no-fetch` and no local
# origin/main it still starts a new branch from local HEAD with today's warning. With a record,
# `fr isolation up` and `fr run start` refuse a new, reused or resumed checkout that lacks
# `land`, and the local-HEAD start, and change no branch, worktree or file. `--requires`
# records before it checks, and the record stays, so a later `up` without it is refused too.
# Once the start holds `land`, each goes on.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export FR_ISOLATION_TARGET=worktree
origin="$work/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git config commit.gpgsign false
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
main="$(git rev-parse HEAD)"
git checkout -q -b land && echo landed > landed.txt && git add -A && git commit -qm land ||
  fail "the landing commit"
land="$(git rev-parse HEAD)"
git checkout -q main || fail "back to main"
repo="$(basename "$(git rev-parse --show-toplevel)")"
trees="$HOME/.cache/fr/worktrees/$repo"
base="$(pwd -P)"

# snapshot: the clone's branches, worktrees, HEAD and files, and each workspace's HEAD and files.
snapshot() {
  git for-each-ref --format='%(refname) %(objectname)' refs/heads
  git worktree list --porcelain
  git rev-parse HEAD
  git status --porcelain --untracked-files=all
  local wt
  for wt in "$trees"/*/; do
    [ -d "$wt" ] || continue
    git -C "$wt" rev-parse HEAD
    git -C "$wt" status --porcelain --untracked-files=all
  done
}

# refused <what> <pattern...>: the last command exited 2, said each pattern, and changed nothing.
refused() {
  local what="$1"; shift
  require_exit 2 "$what: $out"
  local flat p
  flat="$(printf '%s' "$out" | tr '\n' ' ')"
  for p in "$@"; do expect_grep "$p" "$flat" "$what"; done
  expect_grep 'No branch or worktree was made or switched, and no file in a checkout changed' "$flat" "$what says nothing changed"
  expect_grep "landings stays" "$flat" "$what says the record stays"
  expect_grep 'To recover: 1\. ' "$flat" "$what names the recovery"
  refuse_grep 'branch -D|isolation down' "$flat" "$what offers no delete"
  [ "$(snapshot)" = "$before" ] || fail "$what changed the clone: $(snapshot)"
}

# --- no record: today's behaviour ---------------------------------------------------------------
run_fr out isolation up --branch feat/plain
require_exit 0 "$out"
expect_grep "basing new branch feat/plain on origin/main \(fetched\) \(${main:0:12}\)" "$out" \
  "a new branch starts at origin/main"
run_fr out isolation up --branch feat/plain
require_exit 0 "resume: $out"
git branch feat/local main
run_fr out isolation up --branch feat/local
require_exit 0 "$out"
expect_grep "reusing local branch feat/local at ${main:0:12}" "$out" "a local branch is reused"

# --- a record refuses a new branch; --requires records, and the record stays ---------------------
before="$(snapshot)"
run_fr out isolation up --branch feat/new --requires "$land"
refused "up --requires on a new branch" "$land" 'origin/main' 'lacks a landing recorded'
git config --get-all branch.feat/new.fr-requires | grep -qx "$land" ||
  fail "--requires recorded nothing"
run_fr out isolation up --branch feat/new
refused "up without --requires after a refusal" "$land"
run_fr out isolation up --branch feat/bad --requires abc123
require_exit 2 "$out"
expect_grep 'not a full commit id' "$out" "a short id is refused"
[ -z "$(git config --get-all branch.feat/bad.fr-requires)" ] || fail "a refused value was recorded"
[ "$(snapshot)" = "$before" ] || fail "a refused value changed the clone"

# --- a reused local branch and a resumed workspace -----------------------------------------------
git branch feat/old main
git config --add branch.feat/old.fr-requires "$land batch-1"
before="$(snapshot)"
run_fr out isolation up --branch feat/old
refused "a reused local branch" "batch-1 $land" 'local branch feat/old' \
  "worktree add $trees/feat__old--merge feat/old"
git config --add branch.feat/plain.fr-requires "$land batch-1"
run_fr out isolation up --branch feat/plain
refused "a resumed workspace" "batch-1 $land" "its workspace $trees/feat__plain"

# --- fr run start: a recorded workspace and a new one ---------------------------------------------
run_fr out run start fr-goal --branch feat/plain --run-id r-plain
refused "run start in a recorded workspace" "batch-1 $land" "its workspace"
[ ! -e "$trees/feat__plain/${ART}/runs/r-plain.yaml" ] || fail "a refused run start wrote a run"
git config --add branch.feat/run.fr-requires "$land batch-1"
run_fr out run start fr-goal --branch feat/run --run-id r-run
refused "run start of a new branch" "batch-1 $land" 'origin/main'
[ ! -d "$trees/feat__run" ] || fail "a refused run start made a workspace"

# --- origin unreachable: `up` reads the placement first and is refused, as before; the way in it
# names, --no-fetch, with no local origin/main left, is today's local-HEAD start without a record
# and refused with one ------------------------------------------------------------------------------
git remote set-url origin "$work/gone.git"
before="$(snapshot)"
run_fr out isolation up --branch feat/offline
require_exit 2 "$out"
expect_grep 'origin is unreachable' "$out" "an unreachable origin is refused as before"
[ "$(snapshot)" = "$before" ] || fail "the unreachable origin's refusal changed the clone"
git update-ref -d refs/remotes/origin/main || fail "drop origin/main"
run_fr out isolation up --branch feat/offline-rec --no-fetch --requires "$main"
refused "the local-HEAD start" \
  'will not start feat/offline-rec from local HEAD: --no-fetch but no local origin/main tracking ref'
run_fr out isolation up --branch feat/offline --no-fetch
require_exit 0 "$out"
expect_grep \
  "WARNING: --no-fetch but no local origin/main tracking ref — basing feat/offline on local HEAD \(${main:0:12}\)" \
  "$out" "without a record the local-HEAD start is today's"
git update-ref refs/remotes/origin/main "$main" || fail "restore origin/main"
git remote set-url origin "$origin"

# --- recovery: once the start holds the landing, each goes on ------------------------------------
git push -q origin "$land:refs/heads/main" || fail "land on origin's main"
run_fr out isolation up --branch feat/new
require_exit 0 "a new branch once origin/main holds the landing: $out"
git -C "$trees/feat__new" merge-base --is-ancestor "$land" HEAD || fail "feat/new lacks the landing"
# A resumed workspace and a reused local branch follow the steps their refusal prints: origin's
# default branch merged in the workspace, and in a worktree at the path it names, then removed.
run_fr out isolation up --branch feat/plain
expect_grep "1\\. \`git -C $base fetch origin \\+refs/heads/main:refs/remotes/origin/main\`" \
  "$out" "the workspace's refusal fetches origin's default branch first"
expect_grep "\`git -C $trees/feat__plain merge --no-edit origin/main\`" "$out" "and merges there"
expect_grep "with \`--requires $land\` added" "$out" "and runs the same up again"
git -C "$base" fetch -q origin +refs/heads/main:refs/remotes/origin/main || fail "fetch"
git -C "$trees/feat__plain" merge -q --no-edit origin/main || fail "merge in the workspace"
run_fr out isolation up --branch feat/plain --requires "$land"
require_exit 0 "a resumed workspace that holds the landing: $out"
run_fr out run start fr-goal --branch feat/plain --run-id r-plain
require_exit 0 "run start once the workspace holds the landing: $out"
[ -f "$trees/feat__plain/${ART}/runs/r-plain.yaml" ] || fail "run start wrote no run: $out"
scratch="$trees/feat__old--merge"
run_fr out isolation up --branch feat/old
expect_grep "\`git -C $scratch merge --no-edit origin/main\`" "$out" "the local branch merges at a named path"
expect_grep "\`git -C $base worktree remove $scratch\`" "$out" "and removes that worktree"
git worktree add -q "$scratch" feat/old || fail "check feat/old out at $scratch"
git -C "$scratch" merge -q --no-edit origin/main || fail "merge in $scratch"
git worktree remove "$scratch" || fail "remove $scratch"
run_fr out isolation up --branch feat/old --requires "$land"
require_exit 0 "a reused local branch that holds the landing: $out"
git -C "$trees/feat__old" merge-base --is-ancestor "$land" HEAD || fail "feat/old lacks the landing"

echo "ok: isolation-requires"
