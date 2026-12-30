#!/usr/bin/env bash
# Rows queue-evidence-main-advances, queue-evidence-lapse and queue-evidence-standalone (spec
# 2026-12-batch-queue-delivery-evidence R1-R7, R9, R10), on the installed candidate `fr`: a
# schema-2 run on a quiet clone delivers its PR with `fr run resolve`, and the host driver
# (`fr triage batch drive --once --yes`, `fr triage batch merge`) admits it. The worlds, their
# local origin and the fake `gh` are _queue_evidence.sh's; nothing reaches a forge.
#   A. main advances twice and the PR's merge ref is rebuilt before `deliver` resolves. With a
#      configuration or a forge fact of R1 weakened, `tests: ci` is refused under the current-base rule, naming the fact;
#      with the rulesets unreadable it is pending (75) and records nothing; proven, it passes,
#      and the PR body names the base CI tested and says the queue verifies the landing.
#   B. that delivery is interrupted at publication. `fr run advance` rechecks the recorded
#      witness: each weakened fact refuses it, an unreadable one is pending (75), and none
#      records or publishes anything; after a third advance, proven, it recovers.
#   C. the driver holds the delivered, approved batch while a fact has lapsed (`batch merge`
#      says the same) and while it cannot be read, then builds it on the present main and lands
#      it, with no further CI run on the PR's head.
#   D. a local full-suite log across an advance is bound to the target commit its tree holds
#      (R10) and recovers. Once the rule lapses, `deliver` is opened again and a new log on the
#      fetched base is accepted under the current-base rule, with nothing merged into the PR.
#   E. the same advance on a branch that is no batch branch is refused, and reads no rule.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_queue_evidence.sh"
export PATH="$here/fixtures/queue-delivery-evidence/bin:$PATH" FR_FORGE_API=rest
export FR_ISOLATION_TARGET=worktree FR_HOST_ID=0123456789abcdef

top="$(cd "$(mktemp -d)" && pwd -P)"
trap 'rm -rf "$top"' EXIT
# the current-base rule's two refusals of a moved base: before and after a fetch of it
MOVED='base origin/main changed|did not verify PR #1080 against base'
QUEUE_PROVES='the merge queue verifies the combination that lands'

batch_delivery() {  # A, B, C
  # --- A. queue-evidence-main-advances: `deliver` after two advances -----------------------
  world "$top/batch" batch-b1
  tested="$FAKE_TESTED_MERGE"
  advance_main 2
  issue
  before="$(state_of)"
  fresh_refused() {  # <id> <what the refusal names>
    offer ci
    require_exit 2 "$out"
    expect_grep "$MOVED" "$out" "$1: a moved base is refused under the current-base rule"
    expect_grep "queue-verified delivery does not apply: .*$2" "$(one_line "$out")" \
      "$1: the refusal names the fact"
  }
  each_fact fresh_refused config-no-block bypass-actor
  FAKE_WEAKEN=outage
  offer ci
  require_exit 75 "$out"
  expect_grep 'cannot tell now whether the merge queue is enforced' "$out" "a failed read is pending"
  FAKE_WEAKEN=""
  [ "$(state_of)" = "$before" ] || fail "a refused or pending return recorded something"

  describe_pr ci
  expect_grep "green on \`$HEAD_SHA\` merged with \`$FAKE_BASE\`, the base it tested" "$BODY" \
    "the PR body names the base CI tested"
  expect_grep "$QUEUE_PROVES" "$BODY" "the PR body says who proves the landing"
  refuse_grep "$TIP" "$BODY" "the PR body never names the tip"
  expect_grep 'check-runs/[0-9]+/annotations' "$(cat "$FAKE_GH_LOG")" "the notice was read"

  # --- B. interrupted at publication; queue-evidence-lapse on the recorded witness ----------
  interrupt
  offer ci
  require_exit 2 "$out"
  expect_grep 'publication pending' "$out" "the delivery is recorded and not published"
  recorded="$(witness)"
  expect_grep "^ci:$HEAD_SHA\+$FAKE_BASE;landing=queue;proof=$tested\." "$recorded" \
    "two advances and a rebuilt merge ref still prove the base CI tested"
  restore  # from here only the recheck can stop the publication
  before="$(state_of)"
  recheck_refused() {  # <id> <what the refusal names>
    run_fr out run advance "$RID"
    require_exit 2 "$out"
    expect_grep "relies on the merge queue, and .*$2" "$(one_line "$out")" \
      "$1: the recorded proof falls, naming the fact"
  }
  each_fact recheck_refused "${FACTS[@]}"
  FAKE_WEAKEN=outage
  run_fr out run advance "$RID"
  require_exit 75 "$out"
  expect_grep 'cannot tell now whether the merge queue is enforced' "$out" "a failed read decides nothing"
  FAKE_WEAKEN=""
  [ "$(state_of)" = "$before" ] || fail "a refused or pending recheck recorded or published something"

  advance_main 1
  FAKE_TESTED_MERGE=""  # the notice is gone too: the recorded merge commit carries the proof
  run_fr out run advance "$RID"
  require_exit 0 "$out"
  [ "$(witness)" = "$recorded" ] || fail "the recovery changed the witness: $(witness)"
  [ "$(git -C "$BARE" rev-parse fr)" = "$(git -C "$FR_TREE" rev-parse HEAD)" ] \
    || fail "the recovered delivery is not published"
  [ "$(git -C "$BARE" rev-parse "$BRANCH")" = "$HEAD_SHA" ] || fail "the PR's head moved"

  # --- C. the driver holds what relied on a lapsed or unread queue, and admits it proven ------
  driver_state "$top/state"
  main="$TIP"
  held='held b1: Approved, held: its evidence relies on the merge queue, and'
  FAKE_WEAKEN=bypass-actor
  drive
  expect_grep "$held .*bypass it; next: restore what the reason names" "$out" "a lapse holds the batch and says what to do"
  run_fr out triage batch merge b1 --yes --repo derio-net/super-fr --dir "$STATE" --checkout "$CLONE"
  require_exit 2 "$out"
  expect_grep 'not ready: b1: Approved, held: its evidence relies on the merge queue' "$out" \
    "batch merge refuses with the same reason"
  FAKE_WEAKEN=outage
  drive
  expect_grep "$held whether the forge enforces it is unknown .*HTTP 502" "$out" "an unread answer holds it"
  [ -z "$(git -C "$BARE" for-each-ref refs/heads/fr-queue)" ] || fail "a held batch was built"
  FAKE_WEAKEN=""
  drive
  expect_grep 'queue-build .*build b1 on '"${main:0:12}" "$out" "once proven, it is built on the present main"
  [ "$(git -C "$BARE" rev-parse main)" = "$main" ] || fail "main moved before the combination was tested"
  drive
  expect_grep 'queue-land .*land b1 at' "$out" "and lands"
  landed="$(git -C "$BARE" rev-parse main)"
  [ "$landed" = "$(git -C "$BARE" for-each-ref --format='%(objectname)' 'refs/heads/fr-queue/**' | head -n 1)" ] \
    || fail "main is not the tested combination"
  git -C "$BARE" merge-base --is-ancestor "$HEAD_SHA" "$landed" || fail "the PR's own head did not land"
}

log_delivery() {  # D
  # --- D. a local full-suite log across an advance (R10), and the way out of a lapse ----------
  world "$top/log" batch-b1
  issue
  suite() { (echo "1 passed in 0.01s"; echo "exit=0") > "$top/$1.log"; }
  suite full
  advance_main 2
  describe_pr "$top/full.log"
  expect_grep "on \`$FAKE_BASE\`, the newest target commit it holds; $QUEUE_PROVES" "$BODY" \
    "the PR body names the base the log was bound to"
  interrupt
  offer "$top/full.log"
  require_exit 2 "$out"
  expect_grep 'publication pending' "$out" "the log's delivery is interrupted too"
  recorded="$(witness)"
  expect_grep "^full.log@[0-9a-f]+;base=$FAKE_BASE;landing=queue;tree=" "$recorded" \
    "the log is bound to the target commit its tree holds, not to the tip"
  restore
  advance_main 1
  run_fr out run advance "$RID"
  require_exit 0 "$out"
  [ "$(witness)" = "$recorded" ] || fail "the recovery changed the log's witness: $(witness)"

  FAKE_WEAKEN=bypass-actor
  run_fr out run adopt "$PLAN" --workflow book --supersede --pr "$PR_URL" --yes
  require_exit 0 "$out"
  issue
  offer ci
  require_exit 2 "$out"
  expect_grep "$MOVED" "$out" "a lapsed rule leaves the current-base rule"
  git fetch -q origin main && suite again || fail "a new suite run on the fetched base"
  offer "$top/again.log"
  require_exit 0 "$out"
  expect_grep "^again.log@[0-9a-f]+;base=$TIP;tree=" "$(witness)" "a new log proves the present base"
  [ "$(git -C "$BARE" rev-parse "$BRANCH")" = "$HEAD_SHA" ] || fail "the route merged into the PR"
}

standalone_delivery() {  # E
  # --- E. queue-evidence-standalone ----------------------------------------------------------
  world "$top/standalone" standalone
  issue
  advance_main 2
  offer ci
  require_exit 2 "$out"
  expect_grep "$MOVED" "$out" "an unmanaged branch keeps the current-base rule"
  refuse_grep "queue" "$out" "an unmanaged branch is not told about the queue"
  refuse_grep "rules/branches/main|rulesets/|annotations" "$(cat "$FAKE_GH_LOG")" \
    "an unmanaged branch reads no rule of its target and no notice"
}

# Each part has a world of its own, so they run side by side.
parts=(batch_delivery log_delivery standalone_delivery)
pids=()
for part in "${parts[@]}"; do
  ( "$part" ) > "$top/$part.out" 2>&1 &
  pids+=("$!")
done
failed=""
for i in "${!parts[@]}"; do
  wait "${pids[$i]}" || { failed=1; tail -n 40 "$top/${parts[$i]}.out" >&2; }
done
[ -z "$failed" ] || exit 1
echo "ok: queue-delivery-evidence"
