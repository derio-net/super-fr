#!/usr/bin/env bash
# A pass label needs fr's comment (spec 2026-12/batch-only-operator-approves R7, R8). The host
# driver, `fr release status` and `fr gate pass` against merge-train-label-gate's fake REST forge
# and a real bare remote (that scenario says how the world is built). Batch b1's PR #1080 merged
# holding `gate:tester`; a session swapped that label for `gate:tester-passed` by hand, with its
# own login, which has write access.
#   1. `fr release status` lists the PR as waiting on tester, and the driver does not close the
#      batch out: the gate still holds;
#   2. `fr gate pass` on it passes nothing and says how to redo it;
#   3. those steps, followed, pass the gate: the release no longer waits, and the batch's gate
#      is released;
#   4. with `forge.comments: off` the label alone passes, as before.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
export FR_HOST_ID=0123456789abcdef FR_FORGE_API=rest
export PATH="$here/fixtures/merge-train-label-gate/bin:$PATH"
repo=derio-net/super-fr

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home" FAKE_GH_LOG="$world/gh.log" FAKE_FORGE="$world/forge.json"
export GIT_CONFIG_GLOBAL="$world/gitconfig"
mkdir -p "$HOME" "$world/elsewhere"
: > "$FAKE_GH_LOG"
bare="$world/github/$repo.git"
origin="file://localhost$bare"
mkdir -p "$(dirname "$bare")"
git init -q --bare "$bare" || fail "bare remote"
git config --global init.defaultBranch main

# The remote: main, with the last final tag before the PR merged (the fake dates the merge
# 2026-10-11), and the batch branch one commit ahead of it.
seed="$world/seed"
git clone -q "$origin" "$seed" 2>/dev/null || fail "clone the bare remote"
session=clawdia-ai-assistant
config="merge_method: merge
pr_authors: [YiannisDermitzakis, $session]
"
mkdir -p "$seed/.github/workflows" "$seed/.fr"
printf 'on: push\njobs: {}\n' > "$seed/.github/workflows/ci.yml"
printf '%s' "$config" > "$seed/.fr/triage.yaml"
printf 'code\n' > "$seed/code.py"
git -C "$seed" add -A || fail "stage the seed"
GIT_COMMITTER_DATE=2026-10-01T00:00:00Z GIT_AUTHOR_DATE=2026-10-01T00:00:00Z \
  git -C "$seed" commit -qm "seed" || fail "seed"
git -C "$seed" tag v1.0.0 && git -C "$seed" push -q origin HEAD:main v1.0.0 || fail "seed main"
git -C "$seed" checkout -qb feat/batch-b1 && printf 'a\n' > "$seed/a.txt" \
  && git -C "$seed" add -A && git -C "$seed" commit -qm "b1: the change" \
  && git -C "$seed" push -q origin feat/batch-b1 || fail "seed the batch branch"

git remote add origin "$origin" && git fetch -q --tags origin \
  && git remote set-head origin main && git checkout -q -B main origin/main || fail "the clone"
quiet_clone "$config"

state="$world/state"
mkdir -p "$state"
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
python3 - "$FAKE_FORGE" "$bare" "$config" "$session" <<'EOF2'
import json, sys
json.dump({"bare": sys.argv[2], "config": sys.argv[3], "label_defined": True,
           "pr": {"branch": "feat/batch-b1", "draft": False, "labels": ["gate:tester-passed"],
                  "adders": {"gate:tester-passed": sys.argv[4]}, "merged": True, "comments": []},
           "issue_labels": [], "comments": [], "pending": [], "merged_listed": True,
           "viewer": sys.argv[4], "labels_made": ["gate:tester", "gate:tester-passed"]},
          open(sys.argv[1], "w"))
EOF2

forge() {  # forge <python statement over `w`>: someone acts on the forge by hand
  python3 - "$FAKE_FORGE" "$1" <<'EOF2'
import json, sys
w = json.load(open(sys.argv[1])); exec(sys.argv[2]); json.dump(w, open(sys.argv[1], "w"))
EOF2
}
status() { run_fr out release status --repo "$repo" --json; require_exit 0 "$out"; }
drive() { run_fr out triage batch drive --once --yes --keep-sessions --repo "$repo" --dir "$state" \
  --checkout "$repo=$PWD"; }
counted() {  # the labels and the counted passes of #1080 in the facts the last pass collected
  python3 - "$state/facts.json" <<'EOF2'
import json, sys
facts = json.load(open(sys.argv[1]))
prs = [p for i in facts["issues"] for p in i["prs"]] + facts["prs"] + facts["batch_prs"]
print(next(json.dumps([p["labels"], p["passes_counted"]]) for p in prs if p["number"] == 1080))
EOF2
}

# 1. A hand-swapped pass label passes nothing.
status
expect_grep '"number": 1080' "$out" "the release waits on the PR"
expect_grep '"tester"' "$out" "it waits on the tester gate"
drive
refuse_grep "kind: closeout" "$(cat "$state/judgements.yaml")" "the driver does not close the batch out"
expect_grep '^\[\["gate:tester-passed"\], \[\]\]$' "$(counted)" \
  "the driver read the pass label and counted it for nothing"

# 2. `fr gate pass` says how to redo it.
cd "$world/elsewhere" || fail "leave the checkout"
run_fr out gate pass --repo "$repo" --pr 1080 --gate tester --notes "walked live" --yes
require_exit 2 "$out"
said="$(printf '%s' "$out" | tr '\n' ' ' | tr -s ' ')"
expect_grep "gate:tester-passed on #1080 does not count, so tester still holds" "$said" "the pass is refused"
expect_grep "remove gate:tester-passed from the PR, put gate:tester back, and pass the gate again" \
  "$said" "the refusal names the steps"
refuse_grep "fr:gate-pass" "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["pr"]["comments"])' "$FAKE_FORGE")" \
  "nothing was written"

# 3. The steps, followed, pass it.
forge "w['pr']['labels'] = ['gate:tester']; w['pr']['adders'] = {'gate:tester': 'YiannisDermitzakis'}"
run_fr out gate pass --repo "$repo" --pr 1080 --gate tester --notes "walked live" --yes
require_exit 0 "$out"
expect_grep "gate:tester -> gate:tester-passed" "$out" "the gate passes"
cd - >/dev/null || fail "back to the checkout"
status
refuse_grep '"number": 1080' "$out" "the release no longer waits"
drive
expect_grep '^\[\["gate:tester-passed"\], \["gate:tester-passed"\]\]$' "$(counted)" \
  "the driver counts the pass"

# 4. With forge.comments off, the label alone passes.
forge "w['pr']['labels'] = ['gate:tester-passed']; w['pr']['comments'] = []; w['settings'] = 'forge:\n  comments: \"off\"\n'"
status
refuse_grep '"number": 1080' "$out" "under comments off the label alone counts"
forge "w.pop('settings')"
status
expect_grep '"number": 1080' "$out" "with comments on again, the same label waits"
echo "ok: gate-pass-comment"
