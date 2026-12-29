#!/usr/bin/env bash
# Rows epic-write-beside-pending and epic-read-published (spec
# 2026-12-batch-epic-write-isolation R1-R5, R8, R10, R11). Session A (feat/a) has work in the
# shared worktree of the placement branch that is not published: a commit, a staged file, a
# changed file and one nobody added. Session B (feat/b), under quiet and then under stealth,
# creates an epic, adds a journal entry, edits and saves the epic, and reads each back at once,
# while A's work stays as it was byte for byte. An unpublished change of ANOTHER epic stops
# nothing; one of the SAME epic refuses and names the file; a remote that declines the push
# leaves nothing; no message names a temporary path. Then A publishes with its own command,
# beside a file still uncommitted, and both are on the remote. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME
export FR_ISOLATION_TARGET=worktree

# fixture <dir>: a fresh repo at <dir> (cd into it) with a bare origin holding `main`.
fixture() {
  mkdir -p "$1" && cd "$1" || fail "cd $1"
  [ -d .git ] || git init -q || fail "init $1"
  origin="$(mktemp -d)/origin.git"
  git init -q --bare -b main "$origin" || fail "bare origin"
  git symbolic-ref HEAD refs/heads/main || fail "branch main"
  git remote add origin "$origin"
  echo seed > README.md
  git add -A && git commit -qm seed || fail "seed commit"
  git push -q -u origin main || fail "seed push"
  git remote set-head origin main >/dev/null
  repo="$(basename "$(git rev-parse --show-toplevel)")"
}

# on_remote <path>: <path>, below the placement's root, as the remote holds it ($bare, $ref).
on_remote() { git --git-dir="$bare" show "$ref:$pfx$1" 2>/dev/null; }

# work: everything of session A's that an epic write must leave alone.
work() {
  git -C "$shared" rev-parse HEAD
  git -C "$shared" rev-list "origin/$ref..HEAD"
  git -C "$shared" diff --cached --binary
  git -C "$shared" diff --binary
  git -C "$shared" status --porcelain --untracked-files=all
}

# same_work <what>: session A's work is as it was.
same_work() { [ "$(work)" = "$before" ] || fail "$1 changed session A's unpublished work"; }

# landed <what> <the remote's tip before>: one commit on that tip, and only epic files in it.
landed() {
  [ "$(git --git-dir="$bare" rev-parse "$ref^")" = "$2" ] || fail "$1 did not land one commit"
  git --git-dir="$bare" show --name-only --format= "$ref" | grep -qv "^${pfx}epics/" \
    && fail "$1 published a file that is no epic's"
  same_work "$1"
}
tip() { git --git-dir="$bare" rev-parse "$ref"; }

# no_temporary <text>: it names no path of the private checkout or of a reader's copy.
no_temporary() { refuse_grep 'fr-epic-write-|fr-artifacts-' "$1" "a message names a temporary path"; }

# a_works: session A's feature on the remote, then its work that is not published.
a_works() {
  run_fr out journal add --scope spec --slug a --kind discovery --input --title brief --body b
  require_exit 0 "$out"
  mine="$(fr settings paths --shell | sed -n 's/^FR_FEATURE_DIR=//p' | tr -d "'")"
  mine="$(cd "$mine" && pwd -P)" || fail "fr names no feature directory"
  shared="$(git -C "$mine" rev-parse --show-toplevel)" || fail "no shared worktree"
  mkdir -p "$mine/evidence"
  echo published > "$mine/evidence/changed.md"
  git -C "$shared" add -A && git -C "$shared" commit -qm "chore(fr): evidence" \
    && git -C "$shared" push -q origin "HEAD:$ref" || fail "publish session A's feature"
  if [ "$ref" = fr ]; then
    run_fr out journal add --scope spec --slug a --kind discovery --input --title later --body "not published"
    require_exit 0 "$out"
  else # a recorded step is pushed at once here: this is one whose push never ran
    echo "not published" > "$mine/evidence/step.md"
    git -C "$shared" add -A && git -C "$shared" commit -qm "chore(fr): a step" || fail "a step"
  fi
  echo staged > "$mine/evidence/staged.md" && git -C "$shared" add -A
  echo "changed, not committed" > "$mine/evidence/changed.md"
  echo new > "$mine/evidence/nobody-added.md"
  [ -n "$(git -C "$shared" rev-list "origin/$ref..HEAD")" ] || fail "nothing is unpublished"
  before="$(work)"
}

# b_writes: every epic verb from session B's workspace.
b_writes() {
  was="$(tip)"
  run_fr out epic create demo --title Demo
  require_exit 0 "$out"
  no_temporary "$out"
  expect_grep 'wrote epics/demo/epic.md and epics/demo/journal.md' "$out" "create names the files"
  landed "create" "$was"

  was="$(tip)"
  run_fr out journal add --scope epic --slug demo --kind discovery --id seen --title "seen at once" --body b
  require_exit 0 "$out"
  landed "journal add" "$was"
  run_fr out journal render --scope epic --slug demo
  expect_grep 'seen at once' "$out" "render shows an entry that the shared worktree does not hold"
  run_fr out epic check demo --offline
  require_exit 0 "$out"
  expect_grep 'demo ok' "$out" "check reads the published epic"

  # another epic, begun by hand in the shared worktree, stops nothing
  mkdir -p "$shared/${pfx}epics/other" && echo begun > "$shared/${pfx}epics/other/epic.md"
  before="$(work)" was="$(tip)"
  run_fr out epic edit demo
  require_exit 0 "$out"
  copy="$(printf '%s\n' "$out" | tail -1 | awk '{print $NF}')"
  printf '\nSubscriptions.\n' >> "$copy"
  run_fr out epic save demo
  require_exit 0 "$out"
  on_remote epics/demo/epic.md | grep -q Subscriptions || fail "the saved edit did not land"
  landed "save" "$was"
  rm -r "$shared/${pfx}epics/other"

  # the same epic does, and the file is named
  mkdir -p "$shared/${pfx}epics/demo" && echo begun > "$shared/${pfx}epics/demo/notes.md"
  before="$(work)" was="$(tip)"
  run_fr out journal add --scope epic --slug demo --kind discovery --title two --body b
  require_exit 2 "$out"
  expect_grep 'epic demo has an unpublished change' "$out" "the refusal names the epic"
  expect_grep 'epics/demo/notes.md' "$out" "the refusal names the file"
  no_temporary "$out"
  [ "$(tip)" = "$was" ] || fail "a refused write reached the remote"
  same_work "a refused write"
  rm -r "$shared/${pfx}epics/demo"
  before="$(work)"

  # a refusal of the write's own checks names the file as the branch does
  run_fr out journal resolve --scope epic --slug demo --id none --state fixed --note n
  require_exit 2 "$out"
  expect_grep 'epics/demo/journal.md' "$out" "the refusal names the journal"
  no_temporary "$out"

  # a remote that declines the push
  printf '#!/bin/sh\necho "declined by policy" >&2\nexit 1\n' > "$bare/hooks/pre-receive"
  chmod +x "$bare/hooks/pre-receive"
  run_fr out journal add --scope epic --slug demo --kind discovery --title three --body b
  require_exit 2 "$out"
  expect_grep 'declined by policy' "$out" "the refusal gives the remote's words"
  no_temporary "$out"
  rm "$bare/hooks/pre-receive"
  [ "$(tip)" = "$was" ] || fail "a declined write reached the remote"
  same_work "a declined write"
  git -C "$shared" worktree list | grep -q fr-epic-write- && fail "a private checkout was left"
  return 0
}

# both_landed <file> <text>: session A's work and session B's are on the remote.
both_landed() {
  on_remote "${mine#"$shared/$pfx"}/$1" | grep -q "$2" || fail "session A's work is not published"
  on_remote epics/demo/journal.md | grep -q 'seen at once' || fail "the epic's entry was lost"
}

# --- quiet: the fr branch of origin ----------------------------------------------------
fixture "$(pwd)"
run_fr out settings init --quiet
require_exit 0 "$out"
for branch in feat/a feat/b; do
  run_fr out isolation up --branch "$branch"
  require_exit 0 "$out"
done
trees="$HOME/.cache/fr/worktrees/$repo"
bare="$origin" ref=fr pfx=""
cd "$trees/feat__a" || fail "no worktree for feat/a"
a_works
cd "$trees/feat__b" || fail "no worktree for feat/b"
b_writes
cd "$trees/feat__a" || fail "no worktree for feat/a"
run_fr out push
require_exit 0 "$out"
both_landed spec-journal.md 'not published'
grep -q 'changed, not committed' "$mine/evidence/changed.md" || fail "the push took a file along"

# --- stealth: the tracking repo's main, below local--origin/ ---------------------------
fixture "$(mktemp -d)/target"
track="$(mktemp -d)/track.git"
git init -q --bare -b main "$track" || fail "bare tracking repo"
seed="$(mktemp -d)/track-seed"
git init -q -b main "$seed" && echo tracking > "$seed/README.md" \
  && git -C "$seed" add -A && git -C "$seed" commit -qm seed \
  && git -C "$seed" push -q "$track" main || fail "seed the tracking repo"
run_fr out settings init --stealth "$track@main"
require_exit 0 "$out"
for branch in feat/a feat/b; do
  run_fr out isolation up --branch "$branch" --stealth "$track@main"
  require_exit 0 "$out"
done
trees="$HOME/.cache/fr/worktrees/$repo"
bare="$track" ref=main pfx="local--origin/"
cd "$trees/feat__a" || fail "no stealth worktree for feat/a"
a_works
cd "$trees/feat__b" || fail "no stealth worktree for feat/b"
b_writes
# the files A left uncommitted are A's to commit; the step it records next publishes the rest
git -C "$shared" reset -q && git -C "$shared" checkout -q -- . && git -C "$shared" clean -fdq
cd "$trees/feat__a" || fail "no stealth worktree for feat/a"
run_fr out journal add --scope spec --slug a --kind discovery --input --title next --body b
require_exit 0 "$out"
both_landed evidence/step.md 'not published'
git --git-dir="$origin" for-each-ref --format='%(refname)' | grep -qv '^refs/heads/main$' \
  && fail "the stealth target's origin holds a ref other than main"
echo "ok: epics-pending"
