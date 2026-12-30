#!/usr/bin/env bash
# Rows queue-evidence-main-advances, queue-evidence-lapse and queue-evidence-standalone (spec
# 2026-12-batch-queue-delivery-evidence R1-R6, R9, R10): the installed build's `tests: ci`
# proof (`fr.run.ci_evidence.verify_ci`, what `deliver`, a reuse and a publication recovery
# ask) against a bare `origin` at ../derio-net/super-fr.git and a fake `gh`
# (fixtures/queue-delivery-evidence/bin/gh) serving captures derived for these commits.
#   batch branch, main advanced twice, merge ref rebuilt          -> proof of the tested base
#   an interrupted delivery recovered after a third advance        -> the recorded proof holds
#   each enforcement fact weakened, main advanced                  -> refused, naming the fact
#   the same advance on a branch that is not a batch branch        -> refused, no rule read
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
export PATH="$here/fixtures/queue-delivery-evidence/bin:$PATH" FR_FORGE_API=rest

top="$(mktemp -d)"
trap 'rm -rf "$top"' EXIT
export FAKE_GH_LOG="$top/gh.log" FAKE_RUN_CREATED=2026-12-01T10:00:05Z
py="$(candidate_python)"
TRIAGE=$'queue:\n  ci: push'

# world <dir> <branch> [<.fr/triage.yaml text>]: a bare origin with main and the branch's
# open PR 1088, GitHub's merge commit of the two written at 10:00 as refs/pull/1088/merge,
# and its gate run started after it. Leaves the shell in the clone.
world() {
  local dir="$1" branch="$2" triage="${3-$TRIAGE}" origin
  origin="$dir/derio-net/super-fr.git"
  mkdir -p "$dir/work" || fail "world dir"
  git init -q --bare -b main "$origin" && git -C "$origin" config uploadpack.allowAnySHA1InWant true \
    || fail "bare origin"
  cd "$dir/work" && git init -q -b main && git remote add origin ../derio-net/super-fr.git \
    || fail "clone"
  mkdir -p src .github/workflows .fr
  echo "x = 1" > src/x.py
  echo "on: pull_request" > .github/workflows/ci.yml
  echo "gate_checks: [ci-ok]" > .fr/ci.yaml
  [ -z "$triage" ] || printf '%s\n' "$triage" > .fr/triage.yaml
  git add -A && GIT_COMMITTER_DATE=2026-12-01T00:00:00Z git commit -qm seed && git push -q origin main \
    || fail "seed"
  git checkout -qb "$branch" && echo "y = 2" > src/y.py && git add -A \
    && GIT_COMMITTER_DATE=2026-12-01T01:00:00Z git commit -qm "feat: y" && git push -q origin "$branch" \
    || fail "branch"
  git fetch -q origin && git remote set-head origin main >/dev/null || fail "fetch"
  export FAKE_BRANCH="$branch" FAKE_HEAD FAKE_BASE FAKE_TESTED_MERGE FAKE_WEAKEN=""
  FAKE_HEAD="$(git rev-parse HEAD)" FAKE_BASE="$(git rev-parse origin/main)"
  FAKE_TESTED_MERGE="$(merge "$FAKE_BASE" 2026-12-01T10:00:00Z)"
  git -C "$origin" update-ref refs/pull/1088/merge "$FAKE_TESTED_MERGE" || fail "merge ref"
}

# merge <base> <date>: GitHub's merge commit of the PR head onto <base>, on the forge only.
merge() {
  GIT_COMMITTER_DATE="$2" git -C ../derio-net/super-fr.git commit-tree "$FAKE_HEAD^{tree}" \
    -p "$1" -p "$FAKE_HEAD" -m merge || fail "merge commit"
}

# advance [<n>]: other PRs land on origin's main; this clone does not fetch.
advance() {
  local tip i
  tip="$(git -C ../derio-net/super-fr.git rev-parse main)"
  for i in $(seq "${1:-1}"); do
    tip="$(GIT_COMMITTER_DATE="2026-12-0$((1 + i))T00:00:00Z" git -C ../derio-net/super-fr.git \
      commit-tree "$tip^{tree}" -p "$tip" -m "land $i")" || fail "advance"
  done
  git -C ../derio-net/super-fr.git update-ref refs/heads/main "$tip" || fail "advance main"
  printf '%s\n' "$tip"
}

# verify [<recorded witness>]: the proof, as deliver (or a recovery of <witness>) asks it.
verify() {
  : > "$FAKE_GH_LOG"
  OUT="$("$py" - "${1:-}" <<'PY' 2>&1
import sys
from pathlib import Path

from fr.run import ci_evidence as ci

recovery = sys.argv[1] or None
try:
    print("proof", ci.verify_ci(Path.cwd(), expected_base="main", recovery=recovery))
except ci.CiPending as e:
    print("pending", e)
    sys.exit(75)
except ci.CiEvidenceRefused as e:
    print("refused", e)
    sys.exit(2)
PY
)"
  RC=$?
}

# --- queue-evidence-main-advances -------------------------------------------------------
world "$top/advances" feat/batch-2026-12-x
tested="$FAKE_TESTED_MERGE"
verify
require_exit 0 "$OUT"
expect_grep "proof ci:$FAKE_HEAD\+$FAKE_BASE;landing=queue;proof=$tested\." "$OUT" \
  "an unmoved main proves the tested merge under the queue rule"
tip="$(advance 2)"
git -C ../derio-net/super-fr.git update-ref refs/pull/1088/merge \
  "$(merge "$tip" 2026-12-04T00:00:00Z)" || fail "rebuilt merge ref"
verify
require_exit 0 "$OUT"
witness="$(printf '%s\n' "$OUT" | sed -n 's/^proof //p')"
expect_grep "^ci:$FAKE_HEAD\+$FAKE_BASE;landing=queue;proof=$tested\." "$witness" \
  "two advances and a rebuilt merge ref still prove the base CI tested"
refuse_grep "$tip" "$witness" "the witness never names the tip"
expect_grep "rules/branches/main" "$(cat "$FAKE_GH_LOG")" "the queue rule read the rules"
expect_grep "check-runs/[0-9]+/annotations" "$(cat "$FAKE_GH_LOG")" "the notice was read"
# An interrupted delivery: recovered after a third advance, the notice gone from the page and
# the merge ref rebuilt again: the recorded merge commit carries the proof.
tip="$(advance 1)"
git -C ../derio-net/super-fr.git update-ref refs/pull/1088/merge \
  "$(merge "$tip" 2026-12-05T00:00:00Z)" || fail "rebuilt merge ref 2"
FAKE_TESTED_MERGE="" verify "$witness"
require_exit 0 "$OUT"
expect_grep "^proof ci:$FAKE_HEAD\+$FAKE_BASE;landing=queue;proof=$tested\." "$OUT" \
  "the recovery rechecks the recorded proof and keeps it"

# --- queue-evidence-lapse ----------------------------------------------------------------
lapse() {  # lapse <id> <fact> [<triage>]: the same advance with one fact weakened
  world "$top/lapse-$1" feat/batch-2026-12-x "${3-$TRIAGE}"
  case "$1" in config-*) ;; *) FAKE_WEAKEN="$1" ;; esac
  advance 1 >/dev/null
  verify
  require_exit 2 "$OUT"
  expect_grep "changed" "$OUT" "$1: a moved base is refused under the current-base rule"
  why="$(printf '%s\n' "$OUT" | sed -n 's/.*queue-verified delivery does not apply: //p')"
  [ -n "$why" ] || fail "$1: the refusal does not say why the queue rule does not apply: $OUT"
  expect_grep "$2" "$why" "$1: the refusal names the fact"
}
lapse config-no-block 'no `queue:` block' "{}"
lapse config-ci-unset '`queue.ci` is unset' "queue: {land: push}"
lapse config-land-merge 'queue.land: merge' "queue: {ci: push, land: merge}"
lapse forge-merge-queue 'requires a forge merge queue'
lapse no-force-push-block 'no rule blocks force-pushes'
lapse gate-not-required 'requires the gate check ci-ok'
lapse not-strict 'without the strict policy'
lapse ruleset-disabled 'not active'
lapse bypass-actor 'bypass it'
lapse bypass-hidden 'bypass list is hidden'
lapse malformed-rules 'malformed'

# --- queue-evidence-standalone -----------------------------------------------------------
world "$top/standalone" feat/standalone
advance 2 >/dev/null
verify
require_exit 2 "$OUT"
expect_grep "changed" "$OUT" "an unmanaged branch keeps the current-base rule"
refuse_grep "queue" "$OUT" "an unmanaged branch is not told about the queue"
refuse_grep "rules/|rulesets/|annotations" "$(cat "$FAKE_GH_LOG")" \
  "an unmanaged branch reads no rule and no notice"

echo "ok: queue-delivery-evidence"
