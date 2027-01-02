#!/usr/bin/env bash
# Rows handback-test-policy-brief and handback-test-policy-unread (spec
# 2026-12-batch-handback-test-policy R1-R7). The installed host driver (`fr triage batch drive
# --yes`) against the fake REST forge of merge-train-label-gate, with the protected rules of
# `fr-config` from queue-delivery-evidence's (fixtures/handback-test-policy/bin/gh), a fake
# herdr that records every `agent prompt` (its `batch-archive-followups` tab is idle), and a
# real bare remote, reached as `git@github.com:derio-net/super-fr.git` through a fake ssh, as
# fr reads the repository's name from `origin`. The batch PR conflicts with main for real and
# its head is red, so each pass that hands it back sends a conflict brief (the early conflict
# probe) and a red-CI brief. Each phase starts with a new dispatch and a new head, so the
# budgets of a dispatch and of a head are never what holds a hand-back. Phases, by what
# `.fr/ci.yaml` on the protected fr-config says:
#   A. `tests: ci` and a fast tier naming `{base}`: covering tests, then the tier with
#      `origin/main` in it; CI is the full-suite evidence, and no full suite runs locally;
#   B. `tests: ci` without a tier: covering tests only, and nothing broader;
#   C. no `tests`: today's text;
#   D. `tests: nope`: two passes of one driver send nothing, record nothing and give the
#      reason once per hand-back;
#   E. the valid file again: the next pass hands both back.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
export FR_HOST_ID=0123456789abcdef FR_FORGE_API=rest
export PATH="$here/fixtures/handback-test-policy/bin:$here/fixtures/merge-train-red-recovery/bin:$PATH"
repo=derio-net/super-fr
branch=feat/batch-archive-followups
tab=derio-net/super-fr/run/batch-archive-followups
PY="$(candidate_python)"

world="$(mktemp -d)"
driver=""
trap '[ -z "$driver" ] || kill "$driver" 2>/dev/null; rm -rf "$world"' EXIT
export HOME="$world/home" FAKE_GH_LOG="$world/gh.log" FAKE_FORGE="$world/forge.json"
export HERDR_FAKE_LOG="$world/herdr.log" HERDR_PROMPTS="$world/prompts"
export GIT_CONFIG_GLOBAL="$world/gitconfig"
export FR_HERDR_CACHE_DIR="$world/herdr-cache" FR_TRIAGE_LOCK_DIR="$world/locks"
export FAKE_SSH_ROOT="$world/github" GIT_SSH_COMMAND="$world/ssh" GIT_SSH_VARIANT=simple
mkdir -p "$HOME"
: > "$FAKE_GH_LOG" && : > "$HERDR_FAKE_LOG" && : > "$HERDR_PROMPTS"
printf '#!/bin/sh\nfor last; do :; done\ncd "$FAKE_SSH_ROOT" && eval "$last"\n' > "$world/ssh"
chmod +x "$world/ssh"
bare="$world/github/$repo.git"
mkdir -p "$(dirname "$bare")"
git init -q --bare -b main "$bare" || fail "bare remote"
git config --global init.defaultBranch main

# The remote: main (a CI workflow, the triage config, code.py), then the batch branch and main
# each changing the same line of code.py, so the branch conflicts with main.
seed="$world/seed"
git clone -q "$bare" "$seed" 2>/dev/null || fail "clone the bare remote"
config='merge_method: merge
'
mkdir -p "$seed/.github/workflows" "$seed/.fr"
printf 'on: push\njobs: {}\n' > "$seed/.github/workflows/ci.yml"
printf '%s' "$config" > "$seed/.fr/triage.yaml"
printf 'code\n' > "$seed/code.py"
git -C "$seed" add -A && git -C "$seed" commit -qm "seed" && git -C "$seed" push -q origin HEAD:main \
  || fail "seed main"
git -C "$seed" checkout -qb "$branch" && printf 'batch code\n' > "$seed/code.py" \
  && git -C "$seed" commit -qam "followups: the change" && git -C "$seed" push -q origin "$branch" \
  || fail "seed the batch branch"
h0="$(git -C "$seed" rev-parse HEAD)"
git -C "$seed" checkout -q main && printf 'main code\n' > "$seed/code.py" \
  && git -C "$seed" commit -qam "main moves" && git -C "$seed" push -q origin main || fail "move main"
push_head() {  # push_head <text>: a session commit on the batch branch; prints the new head
  git -C "$seed" checkout -q "$branch" && printf '%s\n' "$1" >> "$seed/notes.txt" \
    && git -C "$seed" add -A && git -C "$seed" commit -qm "session: $1" \
    && git -C "$seed" push -q origin "$branch" || fail "push $1"
  git -C "$bare" rev-parse "$branch"
}

# The driver's clone: this fixture, quiet (the batch engine serves no `repo` placement).
git remote add origin "git@github.com:$repo.git" && git fetch -q origin \
  && git remote set-head origin main && git checkout -q -B main origin/main || fail "the clone"
quiet_clone "$config"

state="$world/state"
mkdir -p "$state"
confirm_writer "$state" --repo "$repo"
cat > "$state/judgements.yaml" <<EOF2
schema: 9
tiers: [{n: 1, title: Now}]
issues:
  super-fr#1074: {tier: 1}
batches:
  - id: archive-followups
    title: archive-followups
    ids: ["super-fr#1074"]
    wave: 1
    launch: {runner: herdr, harness: claude, model: claude-opus-5-5}
    events:
      - {kind: dispatch, at: 2026-10-07T05:00:00Z, runner: herdr, handle: h, branch: $branch}
      - {kind: approval, at: 2026-10-07T05:10:00Z, pr: 1080, head: $h0}
EOF2
"$PY" - "$FAKE_FORGE" "$bare" "$config" <<'EOF2'
import json, sys
json.dump({"bare": sys.argv[2], "config": sys.argv[3], "label_defined": True,
           "pr": {"branch": "feat/batch-archive-followups", "draft": False,
                  "labels": ["approved-fr"], "merged": False, "conflicting": True},
           "issue_labels": [], "comments": [], "pending": [], "red": []},
          open(sys.argv[1], "w"))
EOF2

forge() {  # forge <python statement over `w`>: the world changes, as CI would
  "$PY" - "$FAKE_FORGE" "$1" <<'EOF2'
import json, sys
w = json.load(open(sys.argv[1])); exec(sys.argv[2]); json.dump(w, open(sys.argv[1], "w"))
EOF2
}
redispatch() {  # a new dispatch of the batch now, with its PR: a fresh hand-back budget
  "$PY" - "$state/judgements.yaml" "$FAKE_FORGE" <<'EOF2'
import json
import sys
from datetime import UTC, datetime
import yaml
path = sys.argv[1]
doc = yaml.safe_load(open(path))
# To the microsecond, as fr's own events are: one cut to the second would come before the
# hand-back fr recorded earlier in that second, and fr refuses events out of order.
at = datetime.now(UTC).isoformat()
doc["batches"][0]["events"].append({"kind": "dispatch", "at": at, "runner": "herdr",
                                    "handle": "h", "branch": "feat/batch-archive-followups"})
yaml.safe_dump(doc, open(path, "w"), sort_keys=False)
world = json.load(open(sys.argv[2]))
world["pr"]["created_at"] = at
json.dump(world, open(sys.argv[2], "w"))
EOF2
}
phase() {  # phase <ci.yaml text> <label>: the policy on fr-config, a new dispatch, a new red head
  branch_put fr-config .fr/ci.yaml "$1"
  redispatch || fail "redispatch"
  head="$(push_head "$2")"
  forge "w['red'] = ['$head']"
  : > "$HERDR_PROMPTS"
}
drive() { run_fr out triage batch drive --once --yes --keep-sessions --repo "$repo" --dir "$state" \
  --checkout "$repo=$PWD"
  [ "$RC" -eq 0 ] || [ "$RC" -eq 3 ] || fail "drive exited $RC (3 is a pass waiting on checks): $out"; }
prompt() {  # prompt <first words>: the prompt this phase sent that starts with them
  "$PY" - "$HERDR_PROMPTS" "$1" <<'EOF2'
import sys
text, first = open(sys.argv[1]).read(), sys.argv[2]
print("".join(p for p in text.split("--END--\n") if p.startswith(first)), end="")
EOF2
}
prompts() { grep -c -- '^--END--$' "$HERDR_PROMPTS" || true; }
events() { grep -c -- "kind: $1" "$state/judgements.yaml" || true; }
count() { grep -cF -- "$1" <<< "$2" || true; }
handed_both() {  # handed_both <phase>: one conflict brief and one red brief at this head
  [ "$(prompts)" = 2 ] || fail "$1: expected two prompts, got $(prompts): $out"
  conflict="$(prompt "Merge conflict on batch archive-followups")"
  red="$(prompt "Red CI on batch archive-followups")"
  expect_grep "at head $head" "$conflict" "$1: the conflict brief names the head"
  expect_grep "is red at $head" "$red" "$1: the red brief names the head"
}
gates=$'gate_checks: [test]\n'
tier='uv run pytest --fr-scope {base}  --fr-scope-budget 120
  -q'
# The shared sentence's one case for a local full-suite log, and what a CI brief never asks.
OLD_BASE="keeps reporting the old base"

# A. tests: ci with a fast tier: the covering tests, then the tier, base filled in.
phase "${gates}tests: ci
fast_tier: \"$tier\"
" "phase a"
drive
handed_both A
command='`uv run pytest --fr-scope origin/main --fr-scope-budget 120 -q`'
for brief in "$conflict" "$red"; do
  [ "$(count "$command" "$brief")" = 1 ] || fail "A: the tier is printed once, whole: $brief"
  refuse_grep "[Rr]un the test suite" "$brief" "A: a CI brief asks for no test suite"
  expect_grep "tests that cover" "${brief%%"$command"*}" "A: the covering tests come first"
  expect_grep "advisory" "$brief" "A: the checks are advisory"
  expect_grep "CI on the pushed head is the full-suite evidence" "$brief" "A: CI is the evidence"
  expect_grep "do not run the full suite locally" "$brief" "A: no local full suite"
  expect_grep "$OLD_BASE" "$brief" "A: save the one case the shared sentence names"
done

# B. tests: ci without a tier: the covering tests only, nothing broader.
phase "${gates}tests: ci
" "phase b"
drive
handed_both B
for brief in "$conflict" "$red"; do
  refuse_grep "[Rr]un the test suite|fr-scope" "$brief" "B: no suite, no tier"
  expect_grep "tests that cover" "$brief" "B: the covering tests are asked for"
  expect_grep "names no fast tier" "$brief" "B: the repo names none"
  expect_grep "nothing broader" "$brief" "B: nothing broader is run"
  expect_grep "CI on the pushed head is the full-suite evidence" "$brief" "B: CI is the evidence"
done

# C. No tests: ci: the briefs of today.
phase "$gates" "phase c"
drive
handed_both C
expect_grep "^5\. Run the test suite, and fix what the merge broke\.$" "$conflict" \
  "C: the conflict brief's step 5 is today's"
for brief in "$conflict" "$red"; do
  refuse_grep "tests that cover|advisory|fast tier" "$brief" "C: no policy words"
  expect_grep "give it a full-suite log" "$brief" "C: the shared sentence is today's"
done

# D. The policy cannot be read: two passes of one driver send nothing and record nothing,
# and give the reason once for each hand-back.
phase "${gates}tests: nope
" "phase d"
conflicts="$(events conflict)" reds="$(events red_handback)"
run="$world/loop.out"
fr triage batch drive --yes --interval 1 --keep-sessions --repo "$repo" --dir "$state" \
  --checkout "$repo=$PWD" > "$run" 2>&1 &
driver=$!
for _ in $(seq 240); do
  [ "$(grep -c '^in flight' "$run" || true)" -ge 2 ] && break
  kill -0 "$driver" 2>/dev/null || break
  sleep 1
done
kill "$driver" 2>/dev/null || true
wait "$driver" || true
driver=""
out="$(cat "$run")"
[ "$(grep -c '^in flight' "$run" || true)" -ge 2 ] || fail "D: the driver did not run two passes: $out"
[ "$(prompts)" = 0 ] || fail "D: an unread policy sent a brief: $(cat "$HERDR_PROMPTS")"
[ "$(events conflict)" = "$conflicts" ] && [ "$(events red_handback)" = "$reds" ] \
  || fail "D: an unread policy recorded a hand-back"
reason="declares tests: 'nope'"
[ "$(grep -F -- "$reason" "$run" | grep -c "conflicts with" || true)" = 1 ] \
  || fail "D: the conflict's reason is given once over two passes: $out"
[ "$(grep -F -- "$reason" "$run" | grep -c "CI failing" || true)" = 1 ] \
  || fail "D: the red reason is given once over two passes: $out"
refuse_grep "handed to the red recovery" "$out" "D: a held hand-back is no red recovery"

# E. Readable again: the next pass hands both back, with the budget the held passes left.
branch_put fr-config .fr/ci.yaml "${gates}tests: ci
"
drive
handed_both E
expect_grep "names no fast tier" "$conflict" "E: the brief follows the policy read again"

echo "ok: handback-test-policy"
