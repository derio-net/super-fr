#!/usr/bin/env bash
# The installed session watch against a stub hc replaying tests/fixtures/hc: two forms and a
# working peer, a restart, a failed read and a reconnect, an unread repo, CI and the queue, a
# replaced session, an answer and a second question, a wait seen again; then the notices to
# the orchestrator at 0, 5 and 15 minutes over restarts before and after each deadline, a draft
# and a form in its box, a kill between a saved intent and its send, two labelled
# orchestrators, a lost one, and the alert command; and no question text in any file or output
# (spec 2026-12-batch-operator-wait-alerts R1-R17; candidate scenario). The clock is the
# scenario's, set through the watch's own seam. Last, the installed `fr triage batch drive
# --yes` itself on the host's clock, against a stub forge: a full pass, then a quiet one, with
# a session that has waited for 16 minutes and the `alert` command of a real scope.yaml.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
work="$(mktemp -d)"
driver=""
trap '[ -z "$driver" ] || kill "$driver" 2>/dev/null; wait; rm -rf "$work"' EXIT
export FR_HERDR_CACHE_DIR="$work/cache" FR_TRIAGE_LOCK_DIR="$work/cache/locks"
export HC_TERMINAL_ID=t0 HC_STUB_STATE="$work/hc.json"
export SCENARIO_STATE="$work/state" SCENARIO_OUT="$work/out.log" SCENARIO_ALERTS="$work/alert.log"
export FR_HOST_ID=scenario-host   # the scope id a notice names; no host id is minted
unset HERDR_ENV HERDR_SOCKET_PATH
scenario_require_fresh_repo
mkdir -p "$work/bin" "$SCENARIO_STATE"
export SCENARIO_PY="$(candidate_python)" SCENARIO_HELPER="$here/fixtures/operator-waits.py"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_HELPER" "$@"\n' > "$work/bin/hc"
# The stub herdr-app: a window that is never open, so no test reaches the operator's own.
printf '#!/bin/sh\necho "herdr-app $*" >> "$HC_STUB_STATE.app"\necho "herdr-app: no Herdr window at stub" >&2\nexit 1\n' \
  > "$work/bin/herdr-app"
chmod +x "$work/bin/hc" "$work/bin/herdr-app"
export PATH="$work/bin:$PATH"
"$SCENARIO_PY" "$SCENARIO_HELPER" walk > "$work/walk.out"
cat "$work/walk.out"
"$SCENARIO_PY" -c 'import os, sys; sys.exit((os.stat(sys.argv[1]).st_mode & 0o777) != 0o600)' \
  "$SCENARIO_STATE/activity.json" \
  || fail "activity.json is not private"
rm -f "$HC_STUB_STATE.calls"
rc=0
"$SCENARIO_PY" "$SCENARIO_HELPER" notices > "$work/notices.out" 2>&1 || rc=$?
cat "$work/notices.out"
[ "$rc" = 137 ] || fail "the notices walk was to end killed between an intent and its send (exit $rc)"
"$SCENARIO_PY" "$SCENARIO_HELPER" after-kill > "$work/after-kill.out"
cat "$work/after-kill.out"
text="$("$SCENARIO_PY" -c 'import json,sys; print(json.load(open(sys.argv[1]))["status"]["msg"])' \
  "$here/../fixtures/hc/omp-blocked-question.json")"

# --- the installed drive: a full pass, then a quiet one -----------------------------------------
repo=derio-net/super-fr
drive_state="$work/drive"
bare="$work/github/$repo.git"
export HOME="$work/home" GIT_CONFIG_GLOBAL="$work/gitconfig" FR_FORGE_API=rest
export FAKE_GH_LOG="$work/gh.log" FAKE_FORGE="$work/forge.json"
export SCENARIO_GH="$here/fixtures/operator-waits-gh.py"
printf '#!/bin/sh\nexec "$SCENARIO_PY" "$SCENARIO_GH" "$@"\n' > "$work/bin/gh"
chmod +x "$work/bin/gh"
mkdir -p "$HOME" "$drive_state" "$(dirname "$bare")"
confirm_writer "$drive_state" --repo "$repo"
git init -q --bare -b main "$bare" || fail "the bare remote"
git remote add origin "file://localhost$bare"
config='merge_method: merge
'
mkdir -p .github/workflows .fr
printf 'on: push\njobs: {}\n' > .github/workflows/ci.yml
printf '%s' "$config" > .fr/triage.yaml
git checkout -q -B main && git add -A && git commit -qm seed && git push -q origin main &&
  git fetch -q origin && git remote set-head origin main || fail "seed main"
git push -q origin main:feat/batch-asks || fail "the batch branch"
quiet_clone "$config"   # the batch engine serves only a repo off the `repo` placement
[ ! -e "$HC_STUB_STATE.app" ] || fail "the session watch alone asked the Herdr window"
rm -f "$HC_STUB_STATE" "$HC_STUB_STATE.calls"
"$SCENARIO_PY" "$SCENARIO_HELPER" drive-world "$drive_state" "$bare" "$config"
drive=(fr triage batch drive --repo "$repo" --dir "$drive_state" --checkout "$repo=$PWD")
"${drive[@]}" > "$work/plan.out" 2>&1 || { cat "$work/plan.out"; fail "a pass that only plans"; }
grep -q "1 wait for your answer" "$work/plan.out" || fail "the plan shows the wait"
[ ! -e "$drive_state/activity.json" ] || fail "a pass that only plans wrote the record"
"${drive[@]}" --yes --interval 1 --keep-sessions > "$work/drive.out" 2>&1 &
driver=$!
for _ in $(seq 240); do
  grep -q "^quiet: " "$work/drive.out" && break
  kill -0 "$driver" 2>/dev/null || break
  sleep 1
done
kill "$driver" 2>/dev/null || true
wait "$driver" || true  # stopped by a signal, as Ctrl-C stops it
driver=""
cat "$work/drive.out"
out="$(cat "$work/drive.out")"
waits='in flight 1 \(1 wait for your answer, longest (1[6-9]|2[0-9])m\)'
expect_grep "^$waits, merged 0" "$out" "a full pass counts the waiting session"
expect_grep "^quiet: [0-9]+ probes unchanged; $waits" "$out" "a quiet pass shows the wait too"
expect_grep "^wait: asks .*question.* (1[6-9]|2[0-9])m; .*escalation notice delivered to t5" "$out" \
  "the wait is one line with its notice"
refuse_grep "warning: session watch" "$out" "the session watch had nothing to warn of"
expect_grep " stop interrupted: the driver stopped cleanly" "$(cat "$drive_state/drive.log")" \
  "the driver's own stop"
expect_grep "waits for your answer" "$(cat "$drive_state/batches.html")" "the card shows the wait"
expect_grep "session blocked: question; fr cannot tell whether a Herdr tab shows it" \
  "$(cat "$drive_state/batches.html")" "the card's hint says the worker may be hidden"
expect_grep "waits for your answer .*question.* (1[6-9]|2[0-9])m; .*fr cannot tell whether a Herdr tab shows it" \
  "$(cat "$drive_state/overview.html")" "one row has the wait's age and the hidden note"
expect_grep "^warning: .*batch-asks is not visible in a Herdr tab: no Herdr window is open" "$out" \
  "the drive's own show step ran"
"$SCENARIO_PY" "$SCENARIO_HELPER" drive-check "$drive_state"

if grep -rqF "$text" "$work/state" "$work/walk.out" "$work/out.log" "$work/notices.out" \
  "$work/after-kill.out" "$work/alert.log" "$HC_STUB_STATE" "$HC_STUB_STATE.calls" \
  "$drive_state" "$work/drive.out" "$FAKE_GH_LOG" "$FAKE_FORGE"; then
  fail "the question's text left the session"
fi
echo 'ok: operator-waits'
