#!/usr/bin/env bash
# Row review-one-procedure-everywhere (spec 2026-12-batch-review-convergence R17): the fr-goal
# and fr-debugging skills this repo ships say what fr's refusals and briefs print. The command
# a refusal names after a fix is the command the skill gives, the number of rounds the brief
# counts to is the skill's limit, the question at the limit offers the skill's two answers, and
# the brief's who-counts names the agents the skill names. No skill or mirror still says that
# fixes are not reviewed again.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
repo="$(cd "$here/../.." && pwd)"
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT

goal="$(cat "$repo/plugins/super-fr/skills/fr-goal/SKILL.md")" || fail 'the fr-goal skill'
debug="$(cat "$repo/plugins/super-fr/skills/fr-debugging/SKILL.md")" || fail 'the fr-debugging skill'
for skill in "$repo"/plugins/super-fr/skills/fr-{goal,debugging}/SKILL.md \
  "$repo"/.opencode/skills/fr-{goal,debugging}/SKILL.md "$repo"/.hermes/skills/fr/fr-{goal,debugging}/SKILL.md; do
  [ -f "$skill" ] || fail "no $skill"
  ! grep -qi 'fixes are not re-reviewed' "$skill" || fail "$skill still says fixes are not re-reviewed"
done

# as_skill: the command a refusal printed, its values in the skill's placeholders.
as_skill() {
  printf '%s\n' "$out" | grep -o 'fr run fix-check [^`]*--fixes [^ `]*' | head -1 \
    | sed -E "s/fix-check $RUN /fix-check <run-id> /; s/--item phase\/[0-9]+/--item phase\/<n>/; s/--ticket [^ ]+/--ticket <t>/; s/--revision [^ ]+/--revision <r>/; s/--fixes [^ ]+$/--fixes <ids>/"
}

# same_procedure <skill text> <what>: the command a changed fix is sent to, the rounds the brief
# counts to and who counts, as the skill says them.
same_procedure() {
  local command rounds
  reviewed reviewer-1 "$FID | in | the retry is lost"
  fix one
  refused 'fr run fix-check' "$2: a fix fr has not checked" resolve_review reviewer-1 "$FID:fixed"
  command="$(as_skill)"
  [ -n "$command" ] || fail "$2: the refusal names no command: $out"
  printf '%s' "$1" | grep -qF -- "$command" || fail "$2: the skill does not give $command"
  fix_check "$FID"
  require_exit 0 "$out"
  rounds="$(printf '%s\n' "$out" | sed -n 's/.*fix check round 1 of \([0-9]*\).*/\1/p' | head -1)"
  [ -n "$rounds" ] || fail "$2: the brief counts no rounds: $out"
  expect_grep "at most $rounds rounds" "$1" "$2: the skill's limit is the brief's"
  expect_grep 'A fix check counts a fresh agent' "$out" "$2: the brief says who counts"
  expect_grep 'fresh agents' "$1" "$2: the skill says a fresh agent counts"
  expect_grep 'sent to write the fix' "$out" "$2: the brief never counts the fix's writer"
  expect_grep 'never the (writer of the fix|agent that wrote the fix)' "$1" "$2: ... nor does the skill"
}

# --- fr-goal: the phase review -------------------------------------------------------------
export HOME="$root/goal/home" && mkdir -p "$HOME"
fresh_world "$root/goal"
phase_review "$root/goal"
same_procedure "$goal" fr-goal

# --- fr-debugging: the debugging review, to the question at its limit --------------------------
export HOME="$root/debug/home" && mkdir -p "$HOME"
fresh_world "$root/debug"
debug_review "$root/debug"
same_procedure "$debug" fr-debugging
obeyed checker-1 open
for n in 2 3; do
  fix "$n"
  fix_check "$FID"
  require_exit 0 "$out"
  obeyed "checker-$n" open
done
refused 'took its 3 rounds' 'the question at the limit' resolve_review reviewer-1 "$FID:open"
rid="$(request_id)"
[ -n "$rid" ] || fail "no request id: $out"
for answer in 'Mark follow-ups' 'One more round'; do
  expect_grep "^  $answer $rid\$" "$out" "the refusal offers $answer"
  for skill in "$goal" "$debug"; do
    expect_grep "\`$answer <id>\`" "$skill" "a skill offers $answer"
  done
done
echo 'ok: review-one-procedure'
