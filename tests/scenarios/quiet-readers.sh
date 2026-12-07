#!/usr/bin/env bash
# Row driver-reads-quiet-runs (spec 2026-12-03-metadata-off-product-branch R4; plan
# 2026-12-07-readers-and-closeout phase 2).
#
# A quiet repo (origin/fr says placement: quiet). feat/a is a merged feature: its run
# cursor, spec and gated acceptance row live on the fr branch, and the product's main holds
# none of them. `fr release status --from-json` (the reader the release gate and the wave
# driver's ledger share, `fr.triage.ledger.gated_rows_at`) reports the row owed for the
# merged PR's `gate:tester` label, read from `origin/fr`. With `refs/remotes/origin/fr`
# gone it reads the rows as unknown and says so, never as no row owed (R3). Nothing reaches
# a forge: the PR comes from a facts file.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
scenario_require_fresh_repo

HOME="$(mktemp -d)" && export HOME
export FR_ISOLATION_TARGET=worktree
base="$(pwd)"
origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
repo="$(basename "$(git rev-parse --show-toplevel)")"
frwt="$HOME/.cache/fr/worktrees/$repo/fr"

run_fr out settings init --quiet
require_exit 0 "$out"

# feat/a: a workspace with one code commit, then its run, spec and row on the fr branch
run_fr out isolation up --branch feat/a
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/$repo/feat__a" || fail "no worktree for feat/a: $out"
echo a > code-a.txt
git add -A && git commit -qm "feat(x): code on feat/a" || fail "code commit"
spec=2026-12-07-a
run_fr out acceptance init
require_exit 0 "$out"
run_fr out acceptance add --id r-live --capability c --acceptance "the live row holds" \
  --origin "spec:$spec#R1" --status walk-owed --notes n --repo derio-net/m
require_exit 0 "$out"
run_fr out push
require_exit 0 "$out"
froot="$frwt/features/feat__a"
mkdir -p "$froot/docs/superpowers/specs" "$froot/docs/superpowers/runs"
cat > "$froot/docs/superpowers/specs/$spec.md" <<MD
# Spec

## Requirements

R1. x

## Verification

strategy: candidate
- r-live: live — needs the merged build
MD
cat > "$froot/docs/superpowers/runs/r1.yaml" <<YAML
schema_version: 1
run: r1
workflow: fr-goal@1
branch: feat/a
started: '2026-10-01T00:00:00Z'
cursor: deliver
steps:
  brainstorm:
    state: done
    emitted:
      spec: docs/superpowers/specs/$spec.md
YAML
git -C "$frwt" add -A && git -C "$frwt" commit -qm "chore(fr): run and spec" || fail "commit the run"
git -C "$frwt" push -q origin fr || fail "push the run"

# feat/a merges into main by a merge commit; main holds no run, spec or row
cd "$base" || fail "cd $base"
git fetch -q origin && git merge -q --no-ff -m "Merge feat/a" origin/feat/a \
  && git push -q origin main && git fetch -q origin || fail "merge feat/a"
git ls-tree -r --name-only origin/main | grep -q 'docs/superpowers/' && fail "main holds fr's artifacts"

cat > "$HOME/facts.json" <<JSON
{"repo": "derio-net/m", "last_final": null, "since": null,
 "prs": [{"number": 7, "title": "t", "url": "u", "mergedAt": "2026-11-30T09:00:00Z",
          "headRefName": "feat/a", "labels": ["gate:tester"]}]}
JSON
run_fr out release status --from-json "$HOME/facts.json" --json
require_exit 0 "$out"
expect_grep 'r-live' "$out" "the row the merged PR's gate holds is read from the fr branch"

# the fr branch not fetched: unknown, never no row owed
git update-ref -d refs/remotes/origin/fr || fail "drop the remote-tracking ref"
run_fr out release status --from-json "$HOME/facts.json" --json
expect_grep '"owed_rows": null' "$out" "an unreadable fr branch reads the rows as unknown"
refuse_grep 'r-live' "$out" "an unreadable fr branch names no row"

echo "ok: quiet-readers"
