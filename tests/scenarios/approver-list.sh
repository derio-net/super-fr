#!/usr/bin/env bash
# Rows approver-list-decides, approver-preapproval-label, approver-pages-agree (spec
# 2026-12/batch-only-operator-approves R1-R6). The host driver against merge-train-label-gate's
# fake REST forge and a real bare remote (that scenario says how the world is built), with two
# logins, both with write access: the operator, who is on the repo's `approvers:` list, and the
# login the sessions and fr itself use, which is not. The repo declares no `queue.ci`, so
# nothing lands: what is proved is which label counts.
#   1. the sessions' login labels the PR: nothing is recorded, and the board and `batch merge` say why;
#   2. a record planted under that label is ended, and the label stays;
#   3. the operator adds the label again: the approval is recorded, and counts on every pass;
#   4. `--preapproved` does nothing until the operator adds `preapproved-fr`, and its approval ends
#      with that label;
#   5. without the list, the sessions' label counts, as it does for any login with write access.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
export FR_HOST_ID=0123456789abcdef FR_FORGE_API=rest
export PATH="$here/fixtures/merge-train-label-gate/bin:$PATH"
repo=derio-net/super-fr

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home" FAKE_GH_LOG="$world/gh.log" FAKE_FORGE="$world/forge.json"
export GIT_CONFIG_GLOBAL="$world/gitconfig"
mkdir -p "$HOME"
: > "$FAKE_GH_LOG"
bare="$world/github/$repo.git"
origin="file://localhost$bare"
mkdir -p "$(dirname "$bare")"
git init -q --bare "$bare" || fail "bare remote"
git config --global init.defaultBranch main

# The remote: main (with a CI workflow, so the repo is not `ci none`, and the triage
# config) and the batch branch one commit ahead of it.
seed="$world/seed"
git clone -q "$origin" "$seed" 2>/dev/null || fail "clone the bare remote"
operator=YiannisDermitzakis session=clawdia-ai-assistant
without="merge_method: merge
pr_authors: [$operator, $session]
"
# The list spells the operator's login in another case: logins are compared without it.
config="${without}approvers: [yiannisdermitzakis]
"
mkdir -p "$seed/.github/workflows" "$seed/.fr"
printf 'on: push\njobs: {}\n' > "$seed/.github/workflows/ci.yml"
printf '%s' "$config" > "$seed/.fr/triage.yaml"
printf 'code\n' > "$seed/code.py"
git -C "$seed" add -A && git -C "$seed" commit -qm "seed" && git -C "$seed" push -q origin HEAD:main \
  || fail "seed main"
# The batch's run has delivered (its cursor at the head records `deliver` done): the
# driver asks for an approval only of a delivered PR (2026-11-24-batch-merge-readiness R2).
mkdir -p "$seed/${ART}/runs"
printf 'run: r1\nbranch: feat/batch-b1\ncursor: deliver\nsteps:\n  deliver: {state: done}\n' \
  > "$seed/${ART}/runs/r1.yaml"
git -C "$seed" checkout -qb feat/batch-b1 && printf 'a\n' > "$seed/a.txt" \
  && git -C "$seed" add -A && git -C "$seed" commit -qm "b1: the change" \
  && git -C "$seed" push -q origin feat/batch-b1 || fail "seed the batch branch"

# The driver's clone: this fixture.
git remote add origin "$origin" && git fetch -q origin \
  && git remote set-head origin main && git checkout -q -B main origin/main || fail "the clone"
# gates-and-queue R30: the batch engine serves only a repo off the `repo` placement, so this
# clone is made quiet (origin/fr-config says so); the forge reads `.fr/triage.yaml` on main.
quiet_clone "$config"
# Under quiet the run cursor is read from origin/fr (the feature's own folder), not the PR head.
fr_branch_put "features/feat__batch-b1/${ART}/runs/r1.yaml" \
  "$(printf 'run: r1\nbranch: feat/batch-b1\ncursor: deliver\nsteps:\n  deliver: {state: done}\n')"

state="$world/state"
mkdir -p "$state"
confirm_writer "$state" --repo "$repo"
cat > "$state/judgements.yaml" <<'EOF2'
schema: 9
tiers: [{n: 1, title: Now}]
issues:
  super-fr#1074: {tier: 1}
batches:
  - id: b1
    title: b1
    ids: ["super-fr#1074"]
    wave: 1
    events:
      - {kind: dispatch, at: 2026-10-07T05:00:00Z, runner: herdr, handle: h, branch: feat/batch-b1}
EOF2
python3 - "$FAKE_FORGE" "$bare" "$config" <<'EOF2'
import json, sys
json.dump({"bare": sys.argv[2], "config": sys.argv[3], "label_defined": False,
           "pr": {"branch": "feat/batch-b1", "draft": False, "labels": [], "merged": False},
           "issue_labels": [], "comments": [], "pending": [],
           "viewer": "clawdia-ai-assistant", "labels_made": []}, open(sys.argv[1], "w"))
EOF2

forge() {  # forge <python statement over `w`>: the operator acts on the forge
  python3 - "$FAKE_FORGE" "$1" <<'EOF2'
import json, sys
w = json.load(open(sys.argv[1])); exec(sys.argv[2]); json.dump(w, open(sys.argv[1], "w"))
EOF2
}
drive() { run_fr out triage batch drive --once --yes --keep-sessions --repo "$repo" --dir "$state" \
  --checkout "$repo=$PWD"; }
board() {  # the board over the facts the last pass collected
  run_fr page triage overview --repo "$repo" --dir "$state"; require_exit 0 "$page"
  cat "$state/overview.html"
}
log() { cat "$FAKE_GH_LOG"; }
R="repos/$repo"


judged() { cat "$state/judgements.yaml"; }
records() { judged | grep -c "kind: approval"; }
label() {  # label <name> <login> <time>: <login> adds <name>, after removing it if it was on
  forge "p = w['pr']; p['labels'] = sorted({*p['labels'], '$1'}); p.setdefault('adders', {})['$1'] = '$2'; p.setdefault('added_at', {})['$1'] = '$3'"
}
unlabel() { forge "w['pr']['labels'] = [n for n in w['pr']['labels'] if n != '$1']"; }
head="$(git -C "$bare" rev-parse feat/batch-b1)"
forge 'w["pushes"] = [{"at": "2026-11-28T23:00:00Z", "before": "", "after": "'"$head"'"}]'

# 1. The sessions' own label approves nothing.
label approved-fr "$session" 2026-11-30T01:00:00Z
drive
expect_grep "created label preapproved-fr on $repo" "$out" "the label an approver needs is created"
expect_grep "approval of PR #1080 at ${head:0:12} not recorded: .*$session is not on this repo's" "$out" \
  "a session's label is not recorded, and the pass says why"
[ "$(records)" -eq 0 ] || fail "a session's label recorded an approval"
expect_grep "its label does not count: .*$session" "$(board)" "the board says why it does not count"
expect_grep "label not counted: .*$session" "$(cat "$state/batches.html")" "the card says so too"
run_fr out triage batch merge b1 --yes --repo "$repo" --dir "$state" --checkout "$PWD"
require_exit 2 "$out"
expect_grep "not approved: b1: .*b1: the approved-fr label: $session" "$(printf '%s' "$out" | tr '\n' ' ')" \
  "batch merge refuses it by name, with the reason"

# 2. A record planted under that label does not stand in for the operator.
"$(candidate_python)" - "$state/judgements.yaml" "$head" <<'EOF2' || fail "plant a record"
import sys, yaml
doc = yaml.safe_load(open(sys.argv[1]))
doc["batches"][0]["events"].append(
    {"kind": "approval", "at": "2026-11-30T02:00:00Z", "pr": 1080, "head": sys.argv[2]})
yaml.safe_dump(doc, open(sys.argv[1], "w"), sort_keys=False)
EOF2
refuse_grep "Approved, " "$(board >/dev/null; cat "$state/batches.html")" "no page shows the planted approval"
drive
expect_grep "approval of PR #1080 at ${head:0:12} ended: .*$session" "$out" "the planted record is ended"
expect_grep "voided_at: $head" "$(judged)" "the end is recorded"
refuse_grep "^-X DELETE .*labels/approved-fr" "$(log)" "the label stays on the PR"
refuse_grep "label removed" "$(board)" "the board does not call it a removed label"

# 3. The operator removes the label and adds it again: a first approval, checked on every pass.
label approved-fr "$operator" 2026-11-30T03:00:00Z
drive
expect_grep "approval of PR #1080 recorded at ${head:0:12}" "$out" "the operator's label is recorded"
drive
refuse_grep "ended|voided|not counted" "$out" "it counts on the next pass too"
refuse_grep "does not count" "$(board)" "the board counts it"

# 4. Preapproval needs the operator's own preapproved-fr.
unlabel approved-fr
drive
expect_grep "ended: label removed" "$out" "a removed label ends the approval"
run_fr out triage queue add --pr 1080 --preapproved --repo "$repo" --dir "$state" \
  --checkout "$repo=$PWD"
require_exit 0 "$out"
expect_grep "preapproved-fr label" "$(printf '%s' "$out" | tr '\n' ' ')" "the command says what it needs"
drive
expect_grep "not approved at ${head:0:12}: the PR carries no preapproved-fr label" "$out" "no label, no approval"
label preapproved-fr "$session" 2026-11-30T04:00:00Z
drive
expect_grep "not approved at ${head:0:12}: the preapproved-fr label: $session" "$out" \
  "a session cannot preapprove"
refuse_grep "labels\[\]=approved-fr" "$(log)" "fr has approved nothing"
label preapproved-fr "$operator" 2026-11-30T05:00:00Z
drive
expect_grep "preapproved $repo#1080 at ${head:0:12}" "$out" "the operator's label lets the driver approve"
expect_grep "labels\[\]=approved-fr" "$(log)" "the driver adds its own approved-fr"
refuse_grep "labels\[\]=preapproved-fr" "$(log)" "fr never adds preapproved-fr to a PR"
drive
refuse_grep "ended|not counted" "$out" "the driver's record counts while preapproved-fr does"
unlabel preapproved-fr
drive
expect_grep "ended: .*no preapproved-fr label" "$out" "the approval ends with the operator's label"

# 5. Without the list, a login with write access approves.
run_fr out triage queue remove --pr 1080 --repo "$repo" --dir "$state"
require_exit 0 "$out"
quiet_config "$without"
forge "w['config'] = '''$without'''"
label approved-fr "$session" 2026-11-30T06:00:00Z
drive
expect_grep "approval of PR #1080 recorded at ${head:0:12}" "$out" "without the list the label counts"
refuse_grep "does not count" "$(board)" "and the board counts it"
echo "ok: approver-list"
