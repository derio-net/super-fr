# Shared by queue-delivery-evidence.sh (sourced after _common.sh, never run alone): worlds
# where a schema-2 run delivers PR 1080 of derio-net/super-fr with the installed `fr` against
# a bare `origin` and the fake `gh` of fixtures/queue-delivery-evidence.
#
# The clone's origin is `git@github.com:derio-net/super-fr.git`, as fr must read the
# repository's name from it; `$GIT_SSH_COMMAND` answers that host from the world's own bare
# repositories, so git reaches no network.
QUEUE_CONFIG=$'queue:\n  ci: push\nmerge_method: merge\n'
PR_URL=https://github.com/derio-net/super-fr/pull/1080
BOOK='workflow: book
schema: 2
unit: run
continuation: delivery
steps:
  - {id: plan, kind: agent, station: architect, skill: plan, emits: [plan]}
  - {id: deliver, kind: agent, station: developer, skill: deliver, needs: [plan], emits: [pr], evidence: [tests]}
'

# world <dir> <batch or other slug>: a quiet clone with an isolated workspace on `feat/<slug>`,
# its change pushed as PR 1080 and tested by CI merged onto main as it was ($FAKE_BASE); a run
# `$RID` of the workflow `book` with its plan emitted, in the file `$RUN_FILE`. fr names the
# run by the month it starts in, so both come from fr. Leaves the shell in the workspace.
world() {
  local dir="$1" slug="$2" paths plan
  BRANCH="feat/$slug" BARE="$dir/github/derio-net/super-fr.git" CLONE="$dir/work"
  export HOME="$dir/home" GIT_CONFIG_GLOBAL="$dir/gitconfig" FAKE_FORGE="$dir/forge.json"
  export FAKE_GH_LOG="$dir/gh.log"
  export FAKE_SSH_ROOT="$dir/github" GIT_SSH_COMMAND="$dir/ssh" GIT_SSH_VARIANT=simple
  export FAKE_WEAKEN="" FAKE_TESTED_MERGE="" FAKE_BASE=""
  mkdir -p "$HOME" "$(dirname "$BARE")" || fail "world dir"
  printf '#!/bin/sh\nfor last; do :; done\ncd "$FAKE_SSH_ROOT" && eval "$last"\n' > "$dir/ssh"
  chmod +x "$dir/ssh"
  git init -q --bare -b main "$BARE" \
    && git -C "$BARE" config uploadpack.allowAnySHA1InWant true || fail "bare origin"
  git init -q -b main "$CLONE" && cd "$CLONE" \
    && git remote add origin git@github.com:derio-net/super-fr.git || fail "clone"
  mkdir -p src .github/workflows
  echo "x = 1" > src/x.py
  echo "on: pull_request" > .github/workflows/ci.yml
  git add -A && GIT_COMMITTER_DATE=2026-12-01T00:00:00Z git commit -qm seed \
    && git push -q origin main && git fetch -q origin \
    && git remote set-head origin main >/dev/null || fail "seed"
  quiet_clone "$QUEUE_CONFIG"
  branch_put fr-config .fr/ci.yaml $'gate_checks: [ci-ok]\n'
  branch_put fr-config .fr/workflows/book.yaml "$BOOK"
  run_fr out isolation up --branch "$BRANCH"
  require_exit 0 "$out"
  cd "$HOME/.cache/fr/worktrees/work/feat__$slug" || fail "cd to the workspace"
  echo "y = 2" > src/y.py
  git add -A && GIT_COMMITTER_DATE=2026-12-01T01:00:00Z git commit -qm "feat: y" \
    && git push -q origin "$BRANCH" || fail "the change"
  HEAD_SHA="$(git rev-parse HEAD)" FAKE_BASE="$(git rev-parse origin/main)"
  open_pr
  FAKE_TESTED_MERGE="$(merge_onto "$FAKE_BASE" 2026-12-01T10:00:00Z)"
  git -C "$BARE" update-ref refs/pull/1080/merge "$FAKE_TESTED_MERGE" || fail "merge ref"

  run_fr out run start book --branch "$BRANCH"
  require_exit 0 "$out"
  RID="$(sed -n 's/^started run \([^ ]*\) .*/\1/p' <<< "$out")"
  [ -n "$RID" ] || fail "no run id in: $out"
  issue
  paths="$(fr settings paths --shell | tr -d "'")"
  plan="$(sed -n 's/^FR_PLANS_DIR=//p' <<< "$paths")/book"
  FR_TREE="$HOME/.cache/fr/worktrees/work/fr"
  PLAN="$RID--book" RUN_FILE="$(sed -n 's/^FR_RUNS_DIR=//p' <<< "$paths")/$slug/run.yaml"
  mkdir -p "$(dirname "$plan")" && cp -R "$here/../unit/fixtures/v2_plan_minimal" "$plan" \
    && template_root "$plan" || fail "copy the plan"
  # the plan's one phase is done: a delivered run is opened again only over a finished plan
  sed -i.bak "s/2026-05-09-fixture-minimal/$PLAN/;s/superpowers-for-vk/super-fr/" "$plan/_meta.yaml"
  sed -i.bak 's/state: " "/state: "x"/;s/ticked_at: null/ticked_at: "2026-12-01T00:00:00Z"/' \
    "$plan/01.yaml"
  rm -f "$plan"/*.bak
  run_fr out run resolve "$RID" --step plan --state done --ticket "$TICKET" \
    --emitted "plan=$ART/plans/$PLAN"
  require_exit 0 "$out"
}

# open_pr: the fake forge's world: PR 1080, green, labelled approved-fr by the operator.
open_pr() {
  python3 - "$FAKE_FORGE" "$BARE" "$QUEUE_CONFIG" "$BRANCH" "$HEAD_SHA" \
    "$here/../fixtures/github_rest/user.json" <<'PY' || fail "the forge's world"
import json, sys
path, bare, config, branch, head, user = sys.argv[1:]
json.dump({"bare": bare, "config": config, "label_defined": True, "labels_made": [],
           "viewer": json.load(open(user))["login"],
           "pr": {"branch": branch, "draft": False, "labels": ["approved-fr"], "merged": False},
           "pushes": [{"at": "2026-10-01T00:00:00Z", "before": "", "after": head}],
           "issue_labels": [], "comments": [], "pending": []}, open(path, "w"))
PY
}

# merge_onto <base> <date>: GitHub's merge commit of the PR head onto <base>, on the forge only.
merge_onto() {
  GIT_COMMITTER_DATE="$2" git -C "$BARE" commit-tree "$HEAD_SHA^{tree}" -p "$1" -p "$HEAD_SHA" \
    -m merge || fail "merge commit"
}

# advance_main <n>: other PRs land on origin's main, and GitHub rebuilds the PR's merge ref on
# it, later than the PR's CI ran; the workspace does not fetch. The new tip is $TIP.
advance_main() {
  local i
  TIP="$(git -C "$BARE" rev-parse main)"
  for i in $(seq "$1"); do
    TIP="$(GIT_COMMITTER_DATE="2026-12-0$((1 + i))T00:00:00Z" git -C "$BARE" \
      commit-tree "$TIP^{tree}" -p "$TIP" -m "land $i")" || fail "advance"
  done
  git -C "$BARE" update-ref refs/heads/main "$TIP" \
    && git -C "$BARE" update-ref refs/pull/1080/merge "$(merge_onto "$TIP" 2026-12-04T00:00:00Z)" \
    || fail "advance main"
}

# issue: brief the run's next unit; its ticket is $TICKET.
issue() {
  run_fr out run advance "$RID"
  require_exit 0 "$out"
  TICKET="$(brief_ticket "$out")"
}

# offer <tests value>: `fr run resolve` of `deliver` with that evidence.
offer() {
  : > "$FAKE_GH_LOG"
  run_fr out run resolve "$RID" --step deliver --state done --ticket "$TICKET" \
    --evidence "tests=$1" --emitted "pr=$PR_URL"
}

# describe_pr <tests value>: the first resolve renders the PR body and refuses the PR that lacks
# it; the agent puts the render ($BODY) on the PR.
describe_pr() {
  offer "$1"
  require_exit 2 "$out"
  expect_grep 'the PR body lacks required section' "$out" "deliver asks for fr's render"
  BODY="$(cat "$(dirname "$RUN_FILE")/records/pr-body.md")" || fail "no rendered body"
  python3 - "$FAKE_FORGE" "$BODY" <<'PY' || fail "edit the PR"
import json, sys
w = json.load(open(sys.argv[1])); w["pr"]["body"] = sys.argv[2]; json.dump(w, open(sys.argv[1], "w"))
PY
}

# interrupt / restore: origin refuses pushes to `fr` (the run's state), or takes them again.
interrupt() {
  printf '#!/bin/sh\nwhile read -r _ _ ref; do [ "$ref" = refs/heads/fr ] && exit 1; done\nexit 0\n' \
    > "$BARE/hooks/pre-receive" && chmod +x "$BARE/hooks/pre-receive" || fail "hook"
}
restore() { rm -f "$BARE/hooks/pre-receive"; }

# witness: `deliver`'s recorded `tests` evidence, "" for none.
witness() { sed -n 's/^ *tests: //p' "$RUN_FILE" | tail -n 1; }

# state_of: all a refused or pending call must leave as it was: the run and origin's `fr`.
state_of() { cksum < "$RUN_FILE"; git -C "$FR_TREE" rev-parse HEAD; git -C "$BARE" rev-parse fr; }

# FACTS: R1's facts, each to be weakened in turn: `fact_names` says what a refusal names,
# `fact_config` the `.fr/triage.yaml` that weakens a configuration fact. The fake `gh` weakens
# the others ($FAKE_WEAKEN).
FACTS=(config-no-block config-ci-unset config-land-merge forge-merge-queue
  no-force-push-block gate-not-required not-strict ruleset-disabled bypass-actor bypass-hidden
  malformed-rules)
fact_names() {
  case "$1" in
    config-no-block) echo 'no `queue:` block' ;;
    config-ci-unset) echo '`queue.ci` is unset' ;;
    config-land-merge) echo 'queue.land: merge' ;;
    forge-merge-queue) echo 'requires a forge merge queue' ;;
    no-force-push-block) echo 'no rule blocks force-pushes' ;;
    gate-not-required) echo 'requires the gate check ci-ok' ;;
    not-strict) echo 'without the strict policy' ;;
    ruleset-disabled) echo 'not active' ;;
    bypass-actor) echo 'bypass it' ;;
    bypass-hidden) echo 'bypass list is hidden' ;;
    malformed-rules) echo 'malformed' ;;
    *) fail "no such fact: $1" ;;
  esac
}
fact_config() {
  case "$1" in
    config-no-block) echo '{}' ;;
    config-ci-unset) echo 'queue: {land: push}' ;;
    config-land-merge) echo 'queue: {ci: push, land: merge}' ;;
  esac
}

# each_fact <function> <id>...: call it with each fact weakened, as <id> <what the refusal
# names>, then put the facts back.
each_fact() {
  local call="$1" id config changed=""
  shift
  for id in "$@"; do
    config="$(fact_config "$id")"
    if [ -n "$config" ]; then
      quiet_config "$config" && changed=1
    else
      [ -z "$changed" ] || { quiet_config "$QUEUE_CONFIG"; changed=""; }
      FAKE_WEAKEN="$id"
    fi
    "$call" "$id" "$(fact_names "$id")"
    FAKE_WEAKEN=""
  done
  [ -z "$changed" ] || quiet_config "$QUEUE_CONFIG"
}

# one_line <text>: the text with its wrapped lines joined.
one_line() { printf '%s' "$1" | tr -s '\n ' ' '; }

# driver_state <dir>: a triage state for the batch `b1` (issue 1074) on this branch.
driver_state() {
  STATE="$1"
  git init -q "$STATE" || fail "the state repository"
  confirm_writer "$STATE" --repo derio-net/super-fr
  git config --global url."$BARE".insteadOf "https://github.com/derio-net/super-fr.git"
  cat > "$STATE/judgements.yaml" <<YAML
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
      - {kind: dispatch, at: 2026-10-07T05:00:00Z, runner: herdr, handle: h, branch: $BRANCH}
YAML
}
drive() {
  run_fr out triage batch drive --once --yes --keep-sessions --repo derio-net/super-fr \
    --dir "$STATE" --checkout "derio-net/super-fr=$CLONE"
  [ "$RC" -eq 0 ] || [ "$RC" -eq 3 ] || fail "drive exited $RC (3 is a pass with work held): $out"
}
