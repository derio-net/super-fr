#!/usr/bin/env bash
# Row driver-reads-quiet-runs (spec 2026-12-03-metadata-off-product-branch R4; plan
# 2026-12-07-readers-and-closeout phase 2; row debt-status-all-features, R5, phase 3).
#
# A quiet repo (origin/fr says placement: quiet). feat/a is a merged feature: its run
# cursor, spec and gated acceptance row live on the fr branch, and the product's main holds
# none of them. `fr release status --from-json` (the reader the release gate and the wave
# driver's ledger share, `fr.triage.ledger.gated_rows_at`) reports the row owed for the
# merged PR's `gate:tester` label, read from `origin/fr`. With `refs/remotes/origin/fr`
# gone it reads the rows as unknown and says so, never as no row owed (R3). Nothing reaches
# a forge: the PR comes from a facts file.
#
# R5: the same merged feature owes an open `owed` journal entry and holds a complete plan,
# also only on the fr branch. From the base clone, which owns none of it, `fr debt
# --offline` lists the owed entry and `fr status` lists the plan with `fr archive --branch
# feat/a`, the command the placement's close-out takes.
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
mkdir -p "$froot/${ART}/specs" "$froot/${ART}/runs" "$froot/${ART}/plans"
src="$(cd "$here/../.." && pwd)"
cp -R "$src/tests/unit/fixtures/v2_plan_minimal" "$froot/${ART}/plans/$spec" \
  || fail "copy the plan"
template_root "$froot/${ART}/plans/$spec" || fail "template the plan"
sed -i.bak 's/^    at: null/    at: "2026-12-01T00:00:00+00:00"/' "$froot/${ART}/plans/$spec/01.yaml" \
  && rm -f "$froot/${ART}/plans/$spec/01.yaml.bak"
sed -i.bak "s/2026-05-09-fixture-minimal/$spec/" "$froot/${ART}/plans/$spec/_meta.yaml" \
  && rm -f "$froot/${ART}/plans/$spec/_meta.yaml.bak"
cat > "$froot/${ART}/specs/$spec-design.md" <<MD
# Spec

## Requirements

R1. x

## Verification

strategy: candidate
- r-live: live — needs the merged build
MD
cat > "$froot/${ART}/runs/r1.yaml" <<YAML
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
      spec: ${ART}/specs/$spec-design.md
YAML
run_fr out journal add --scope spec --slug "$spec" --kind owed --title "step 2 is owed" \
  --body "$(printf 'what: walk it\nwhy: needs the merged build\nhow: resolve it\nowed_key: spec:%s#step2' "$spec")"
require_exit 0 "$out"
git -C "$frwt" add -A && git -C "$frwt" commit -qm "chore(fr): run and spec" || fail "commit the run"
git -C "$frwt" push -q origin fr || fail "push the run"

# feat/a merges into main by a merge commit; main holds no run, spec or row
cd "$base" || fail "cd $base"
git fetch -q origin && git merge -q --no-ff -m "Merge feat/a" origin/feat/a \
  && git push -q origin main && git fetch -q origin || fail "merge feat/a"
git ls-tree -r --name-only origin/main | grep -q ''"${ART}"'/' && fail "main holds fr's artifacts"

cat > "$HOME/facts.json" <<JSON
{"repo": "derio-net/m", "last_final": null, "since": null,
 "prs": [{"number": 7, "title": "t", "url": "u", "mergedAt": "2026-11-30T09:00:00Z",
          "headRefName": "feat/a", "labels": ["gate:tester"]}]}
JSON
run_fr out release status --from-json "$HOME/facts.json" --json
require_exit 0 "$out"
expect_grep 'r-live' "$out" "the row the merged PR's gate holds is read from the fr branch"

# R5: debt and status, run from the base clone, list another feature's owed entry and plan
run_fr out debt --offline
require_exit 0 "$out"
expect_grep "spec:$spec#step2" "$out" "fr debt lists the owed journal entry of a merged feature"
run_fr out status
require_exit 0 "$out"
expect_grep 'fr archive --branch feat/a' "$out" "fr status lists the plan with the placement's archive command"

# R20: `fr spec show <slug>` names the spec's path and its link, though main holds no spec
run_fr out spec show "$spec"
require_exit 0 "$out"
expect_grep "features/feat__a/${ART}/specs/$spec-design\\.md" "$out" \
  "fr spec show prints the spec's path on the fr branch"
expect_grep '^url: ' "$out" "fr spec show prints a url line"
run_fr out spec show no-such-spec
require_exit 2 "$out"
expect_grep 'placement quiet' "$out" "an unknown slug names the placement"

# R24: a forge's checkout (a detached head, an empty HOME, no fr worktree) answers from the
# fetched fr branch and makes no worktree. The CLI-entry migration gate is LIVE here
# (`_common.sh` skips it; a real runner does not, review p7-r1): `env -u` below.
ci="$(mktemp -d)/ci"
git clone -q "$origin" "$ci" || fail "clone for ci"
git -C "$ci" checkout -q --detach origin/main || fail "detach"
cihome="$(mktemp -d)"
ci_out="$(cd "$ci" && env -u FR_SKIP_MIGRATION HOME="$cihome" CI=true fr validate artifacts 2>&1)"; ci_rc=$?
[ "$ci_rc" -le 1 ] || fail "fr validate artifacts on a detached checkout exited $ci_rc: $ci_out"
refuse_grep 'detached HEAD' "$ci_out" "a detached checkout names no workspace branch"
expect_grep 'artifact' "$ci_out" "fr validate artifacts reads the fr branch's artifacts"
ci_out="$(cd "$ci" && env -u FR_SKIP_MIGRATION HOME="$cihome" CI=true fr acceptance check 2>&1)"; ci_rc=$?
refuse_grep 'detached HEAD' "$ci_out" "acceptance check answers on a detached checkout"
refuse_grep 'cannot tell whether the artifacts' "$ci_out" "the migration gate does not refuse a detached checkout"
[ ! -e "$cihome/.cache/fr/worktrees" ] || fail "CI made a worktree under its HOME"
[ "$(git -C "$ci" worktree list | wc -l | tr -d ' ')" = 1 ] || fail "CI left a linked worktree"

# R25: the repo's configuration is only on `origin/fr-config`; the detached checkout holds
# none of it. CI's readers (`fr docs check`, `scripts/ci_lane.py`) answer from that branch,
# as data, and never from the checkout's own `.fr/`.
cfg="$(mktemp -d)/cfg"
git clone -q "$origin" "$cfg" || fail "clone for the configuration"
git -C "$cfg" checkout -q fr-config || fail "settings init --quiet made no fr-config branch"
mkdir -p "$cfg/.fr"
grep -q 'placement: quiet' "$cfg/.fr/settings.yaml" || fail "fr-config does not say quiet"
printf 'request_label: ci:run\n' > "$cfg/.fr/ci.yaml"
printf 'pages:\n  - docs/*.md\n' > "$cfg/.fr/docs.yaml"
git -C "$cfg" add -A && git -C "$cfg" -c user.name=t -c user.email=t@example.com commit -qm "config" \
  && git -C "$cfg" push -q origin fr-config || fail "push fr-config"
git -C "$ci" fetch -q origin "+refs/heads/fr-config:refs/remotes/origin/fr-config" || fail "fetch fr-config"
[ ! -e "$ci/.fr/ci.yaml" ] || fail "the checkout holds its own configuration"
label="$(cd "$ci" && python3 -I -c "import sys; sys.path.insert(0, '$src/scripts'); import ci_lane; from pathlib import Path; print(ci_lane.request_label(Path('.')))" 2>&1)"
[ "$label" = "ci:run" ] || fail "ci_lane read the request label as: $label"
# a checkout's own copy never overrides the branch's
mkdir -p "$ci/.fr" && printf 'request_label: wrong\n' > "$ci/.fr/ci.yaml"
label="$(cd "$ci" && python3 -I -c "import sys; sys.path.insert(0, '$src/scripts'); import ci_lane; from pathlib import Path; print(ci_lane.request_label(Path('.')))" 2>&1)"
[ "$label" = "ci:run" ] || fail "the checkout's own ci.yaml decided the label: $label"
rm -rf "$ci/.fr"
# a page for the branch's docs.yaml to name: "nothing to check" also exits 0 (gh#2009)
mkdir -p "$ci/docs"
printf -- '---\ntitle: A\ncovers: [README.md]\nreviewed: 2026-12-12 written\n---\n\n# A\n' > "$ci/docs/a.md"
git -C "$ci" add -A && git -C "$ci" -c user.name=t -c user.email=t@example.com commit -qm "page" \
  || fail "commit the page"
ci_out="$(cd "$ci" && env -u FR_SKIP_MIGRATION HOME="$cihome" CI=true fr docs check 2>&1)"; ci_rc=$?
[ "$ci_rc" = 0 ] || fail "fr docs check on a detached checkout exited $ci_rc: $ci_out"
expect_grep '1 page.s. current' "$ci_out" "fr docs check reads .fr/docs.yaml from fr-config"
ci_out="$(cd "$ci" && env -u FR_SKIP_MIGRATION HOME="$cihome" CI=true fr acceptance check 2>&1)"; ci_rc=$?
refuse_grep 'detached HEAD' "$ci_out" "acceptance check answers with the configuration only on fr-config"
[ ! -e "$cihome/.cache/fr/worktrees" ] || fail "CI made a worktree reading the configuration"

# the fr branch not fetched: unknown, never no row owed
git update-ref -d refs/remotes/origin/fr || fail "drop the remote-tracking ref"
run_fr out release status --from-json "$HOME/facts.json" --json
expect_grep '"owed_rows": null' "$out" "an unreadable fr branch reads the rows as unknown"
refuse_grep 'r-live' "$out" "an unreadable fr branch names no row"

echo "ok: quiet-readers"
