#!/usr/bin/env bash
# Row epics-quiet-verbs (spec 2026-12-09-epics-off-repo R1-R6, R9). A quiet repo (origin/fr
# says placement: quiet) with a feature workspace: `fr epic create` lands the epic and its
# journal below the epic root `epics/` on origin/fr in one pushed commit, `fr journal add
# --scope epic` lands an entry there too, `fr epic check` and `status` read it, `fr epic
# edit` copies it outside every checkout and `fr epic save` lands the edit, and `fr epic
# close` records it in epics/closed.yaml, after which `status` says it is closed. The
# product's main never holds an epic. Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME
export FR_ISOLATION_TARGET=worktree
origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
repo="$(basename "$(git rev-parse --show-toplevel)")"

run_fr out settings init --quiet
require_exit 0 "$out"
run_fr out isolation up --branch feat/a
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/$repo/feat__a" || fail "no worktree for feat/a: $out"

on_fr() { git --git-dir="$origin" show "fr:$1" 2>/dev/null; }

# --- create: one pushed commit on the fr branch, below the epic root ------------------
run_fr out epic create demo --title "Demo"
require_exit 0 "$out"
on_fr epics/docs/superpowers/epics/demo.md | grep -q '^fr_schema:' \
  || fail "origin/fr holds no epic below epics/: $out"
on_fr epics/docs/superpowers/journals/epics/demo.md | head -1 | grep -q 'fr:journal-schema=5' \
  || fail "origin/fr holds no stamped epic journal"
git --git-dir="$origin" log -1 --format=%s fr | grep -q 'chore(epic): create demo' \
  || fail "the create commit is not the fr branch's tip"
run_fr out epic create demo
require_exit 2 "$out"
expect_grep 'already exists' "$out" "a second create of the slug is refused"

# --- a journal entry lands on the epic root too ---------------------------------------
run_fr out journal add --scope epic --slug demo --kind discovery --title "a finding" --body b
require_exit 0 "$out"
on_fr epics/docs/superpowers/journals/epics/demo.md | grep -q 'a finding' \
  || fail "the epic journal entry did not reach origin/fr: $out"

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
on_fr epics/docs/superpowers/epics/demo.md | grep -q '| S1 | first |' \
  || fail "the saved edit did not reach origin/fr: $out"
[ ! -e "$copy" ] || fail "save left the copy behind"

# --- close: refused while S1 is undelivered, recorded once its feature closed out ------
run_fr out epic close demo --offline --yes
require_exit 2 "$out"
expect_grep 'S1' "$out" "close names the undelivered sub-feature"
frwt="$HOME/.cache/fr/worktrees/$repo/fr"
git -C "$frwt" pull -q --ff-only origin fr || fail "bring the fr worktree to its tip"
froot="$frwt/features/feat__x"
mkdir -p "$froot/docs/superpowers/specs"
printf -- '---\nfr_schema: 2\nepic: demo#S1\n---\n# First\n\n## Implementation Plans\n' \
  > "$froot/docs/superpowers/specs/2026-12-01-first-design.md"
printf -- '- merged: %s\n  closeout: true\n' "$(printf 'a%.0s' $(seq 40))" > "$froot/merged.yaml"
git -C "$frwt" add -A && git -C "$frwt" commit -qm "chore(fr): feat/x closed out" \
  && git -C "$frwt" push -q origin fr || fail "close out feat/x on the fr branch"

run_fr out epic close demo --offline
require_exit 0 "$out"
expect_grep 'would record demo closed in epics/closed.yaml' "$out" "close previews the record"
run_fr out epic close demo --offline --yes
require_exit 0 "$out"
on_fr epics/closed.yaml | grep -q 'epic: demo' || fail "origin/fr records no closed epic: $out"
run_fr out epic status demo --offline
expect_grep 'demo is closed' "$out" "status names the closed epic"

# --- the product branch never holds an epic -------------------------------------------
git --git-dir="$origin" ls-tree -r --name-only main | grep -q 'epics' \
  && fail "main holds an epic"
echo "ok: epics-quiet"
