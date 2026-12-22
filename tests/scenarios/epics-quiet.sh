#!/usr/bin/env bash
# Row epics-quiet-verbs (spec 2026-12-09-epics-off-repo R1-R6, R9). Under quiet (origin's fr
# branch), then under stealth (a tracking repo's main, below local--origin/), from a feature
# workspace: `fr epic create` lands the epic and its journal below the epic root `epics/` on
# the placement branch in one pushed commit, `fr journal add --scope epic` lands an entry
# there too, `fr epic check` and `status` read it, `fr epic edit` copies it outside every
# checkout and `fr epic save` lands the edit, `fr epic close` is refused while its
# sub-feature is undelivered and records it in epics/demo/closed.yaml once the sub-feature's
# feature holds a close-out, and `status` then says it is closed. The product's main
# never holds an epic. A published index refreshes after a saved edit (gh#2169), and an
# outside edit is still refused. Nothing reaches a forge.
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

# on_fr <path>: <path> as the placement branch holds it ($bare, $ref).
on_fr() { git --git-dir="$bare" show "$ref:$1" 2>/dev/null; }

# walk: every epic verb from the feature workspace (the cwd), each write checked on the
# placement branch $ref of $bare below the space root $pfx.
walk() {
# --- create: one pushed commit on the placement branch, below the epic root ------------------
run_fr out epic create demo --title "Demo"
require_exit 0 "$out"
on_fr "${pfx}epics/demo/epic.md" | grep -q '^fr_schema:' \
  || fail "the placement branch holds no epic below epics/: $out"
on_fr "${pfx}epics/demo/journal.md" | head -1 | grep -q 'fr:journal-schema=6' \
  || fail "the placement branch holds no stamped epic journal"
git --git-dir="$bare" log -1 --format=%s "$ref" | grep -q 'chore(epic): create demo' \
  || fail "the create commit is not the placement branch's tip"
run_fr out epic create demo
require_exit 2 "$out"
expect_grep 'already exists' "$out" "a second create of the slug is refused"

# --- a journal entry lands on the epic root too ---------------------------------------
run_fr out journal add --scope epic --slug demo --kind discovery --title "a finding" --body b
require_exit 0 "$out"
on_fr "${pfx}epics/demo/journal.md" | grep -q 'a finding' \
  || fail "the epic journal entry did not reach the placement branch: $out"

# --- the readers ----------------------------------------------------------------------
run_fr out epic check demo --offline
require_exit 0 "$out"
expect_grep 'demo ok' "$out" "a fresh epic passes its check"
run_fr out epic status demo --offline
require_exit 0 "$out"

# --- edit and save --------------------------------------------------------------------
run_fr out epic edit demo
require_exit 0 "$out"
copy="$(printf '%s\n' "$out" | tail -1 | awk '{print $NF}')"
[ -f "$copy" ] || fail "edit printed no copy: $out"
case "$copy" in "$HOME/.cache/fr/epic-edits/"*) ;; *) fail "the copy is not in the edits dir: $copy" ;; esac
# the edit adds one sub-feature, S1, below the Sub-features table's separator line
awk 'sub_ && /^\|[- |]+\|$/ { print; print "| S1 | first | | | The first part. |"; sub_=0; next }
     /^## Sub-features/ { sub_=1 } { print }' "$copy" > "$copy.new" && mv "$copy.new" "$copy"
grep -q '| S1 | first |' "$copy" || fail "the scenario's edit did not apply: $(cat "$copy")"
run_fr out epic save demo
require_exit 0 "$out"
on_fr "${pfx}epics/demo/epic.md" | grep -q '| S1 | first |' \
  || fail "the saved edit did not reach the placement branch: $out"
[ ! -e "$copy" ] || fail "save left the copy behind"

# --- close: refused while S1 is undelivered, recorded once its feature closed out ------
run_fr out epic close demo --offline --yes
require_exit 2 "$out"
expect_grep 'S1' "$out" "close names the undelivered sub-feature"
frwt="$(mktemp -d)/closer"
git clone -q -b "$ref" "$bare" "$frwt" || fail "clone the placement branch"
git -C "$frwt" config user.email t@example.com && git -C "$frwt" config user.name t
froot="$frwt/${pfx}features/2026-12/first"
mkdir -p "$froot/after-merge"
printf 'fr_schema: 1\nbranch: feat/x\n' > "$froot/feature.yaml"
printf -- '---\nfr_schema: 2\nepic: demo#S1\n---\n# First\n\n## Implementation Plans\n' \
  > "$froot/spec.md"
printf -- '- merged: %s\n  closeout: true\n' "$(printf 'a%.0s' $(seq 40))" > "$froot/after-merge/merged.yaml"
git -C "$frwt" add -A && git -C "$frwt" commit -qm "chore(fr): feat/x closed out" \
  && git -C "$frwt" push -q origin "$ref" || fail "close out feat/x on the placement branch"

run_fr out epic close demo --offline
require_exit 0 "$out"
expect_grep 'would record demo closed in epics/demo/closed.yaml' "$out" "close previews the record"
run_fr out epic close demo --offline --yes
require_exit 0 "$out"
on_fr "${pfx}epics/demo/closed.yaml" | grep -q 'epic: demo' || fail "origin/fr records no closed epic: $out"
run_fr out epic status demo --offline
expect_grep 'demo is closed' "$out" "status names the closed epic"

# --- the product branch never holds an epic -------------------------------------------
git --git-dir="$origin" ls-tree -r --name-only main | grep -q 'epics' \
  && fail "main holds an epic"
}

# --- quiet: the fr branch of origin ----------------------------------------------------
fixture "$(pwd)"
run_fr out settings init --quiet
require_exit 0 "$out"
run_fr out isolation up --branch feat/a
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/$repo/feat__a" || fail "no worktree for feat/a: $out"
bare="$origin" ref=fr pfx=""
walk

run_fr out epic create publication
require_exit 0 "$out"
product_head="$(git rev-parse HEAD)"
"$(candidate_python)" "$here/fixtures/epics/publish.py" quiet || fail "quiet publication"
on_fr "epics/publication/epic.md" | grep -q '^issue: example/payments#1' \
  || fail "quiet did not save the parent on fr"
[ "$(git rev-parse HEAD)" = "$product_head" ] || fail "quiet wrote to the product branch"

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
run_fr out isolation up --branch feat/s --stealth "$track@main"
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/$repo/feat__s" || fail "no worktree for feat/s: $out"
bare="$track" ref=main pfx="local--origin/"
walk
run_fr out epic publish demo --yes
require_exit 2 "$out"
expect_grep 'stealth' "$out" "stealth refuses publication"
refuse_grep "$track" "$out" "stealth leaked the tracking location"
git --git-dir="$origin" for-each-ref --format='%(refname)' | grep -qv '^refs/heads/main$' \
  && fail "the stealth target's origin holds a ref other than main"
echo "ok: epics-quiet"
