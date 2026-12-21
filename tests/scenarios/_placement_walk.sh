# Shared by placement-quiet.sh and placement-stealth.sh (sourced, never run on its own).
#
# A whole run, every step, under the workspace's placement, with real artifacts and the
# real CLI (debug journal 2026-11-13-placement-plan-paths: a live walk kept finding a
# path that assumed the repo layout one pipeline step at a time), on the SHIPPED schema-2
# shape (spec 2026-12-batch-workflow-solo §C, review p5-r7). Each step is resolved with the
# step record the shape's brief names, under the ticket it issued, as fr-goal does:
# brainstorm writes the spec at FR_SPEC_FILE and its rows; `fr plan create --spec
# $FR_SPEC_FILE` under the plan unit's ticket and revision; plan-review runs the real
# `fr plan self-review`; each phase's executor is claimed, ticks its plan and moves its row;
# journal-check and lens-review run; deliver opens with `fr push` (quiet: code and state in
# one atomic push; stealth: the first product push, on its consent), `fr pr create` under
# the deliver ticket, then resolves against the stateful fake forge of `walk_github_forge`:
# the PR check, its body, the gate labels and the obligations marker (none of the last two
# under stealth). Then the close-out the brief names: `fr push`, a merge commit on origin's
# default branch, `fr pickup --run` and `fr archive --branch` from the base clone,
# `fr isolation down`.

# walk_fake_forge: a `gh` first on PATH that serves $FAKE_PR_BODY for `pr view --json
# body` and refuses everything else, logging each call to $FAKE_GH_LOG. For a scenario
# that must reach no forge at all; `walk_run` needs `walk_github_forge`.
walk_fake_forge() {
  local bin
  bin="$(mktemp -d)"
  cat > "$bin/gh" <<'EOF'
#!/usr/bin/env bash
printf '%s\n' "$*" >> "${FAKE_GH_LOG:-/dev/null}"
if [ "$1 $2" = "pr view" ] && printf '%s\n' "$*" | grep -q -- '--json body'; then
  cat "$FAKE_PR_BODY"; exit 0
fi
echo "fake gh: no forge here ($*)" >&2; exit 1
EOF
  chmod +x "$bin/gh"
  export PATH="$bin:$PATH" FAKE_GH_LOG="$bin/gh.log" FAKE_PR_BODY="$bin/body.md"
  : > "$FAKE_PR_BODY"
}

# walk_github_forge <bare origin>: from a checkout of the scenario's repo (cwd), name its
# origin git@github.com:derio-net/<bare's name>.git, served from <bare origin> by the fake ssh
# (`url.<base>.insteadOf` cannot stand in: `git remote get-url` expands it, so fr would read
# the local path and name no forge repository), and put the stateful fake forge
# (fixtures/placement-walk/bin/gh, FR_FORGE_API=rest) first on PATH. Its world is a JSON file
# in the scenario's temp dir ($FAKE_FORGE); every call is logged to $FAKE_GH_LOG. Worktrees
# share the clone's config, so every workspace of the repo reads the new origin;
# `walk_local_origin` names the bare path again.
walk_github_forge() {
  local dir name
  dir="$(mktemp -d)"
  name="$(basename "$1" .git)"
  export WALK_ORIGIN_BARE="$1" FAKE_REPO="derio-net/$name" FAKE_LOGIN=operator \
    FAKE_FORGE="$dir/forge.json" FAKE_GH_LOG="$dir/gh.log" FR_FORGE_API=rest \
    GIT_SSH_COMMAND="$here/fixtures/placement-walk/bin/fake-ssh" \
    PATH="$here/fixtures/placement-walk/bin:$PATH"
  printf '{"prs": [], "comments": {}, "labels": []}\n' > "$FAKE_FORGE"
  : > "$FAKE_GH_LOG"
  git remote set-url origin "git@github.com:$FAKE_REPO.git" || fail "name origin on github.com"
  git fetch -q origin || fail "fetch the github-shaped origin"
}

walk_local_origin() {
  git remote set-url origin "$WALK_ORIGIN_BARE" || fail "name origin by its path again"
}

# walk_forge_merged <branch> <merge commit>: the forge says <branch>'s one open PR merged
# by <merge commit>, as GitHub does once a merge lands on its base.
walk_forge_merged() {
  "$(candidate_python)" - "$1" "$2" <<'PY' || fail "merge the PR of $1 on the fake forge"
import json, os, sys
from datetime import UTC, datetime
path = os.environ["FAKE_FORGE"]
world = json.load(open(path))
prs = [p for p in world["prs"] if p["head"] == sys.argv[1] and not p.get("merged_at")]
assert len(prs) == 1, prs
now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
prs[0].update(merged_at=now, merge_commit=sys.argv[2])
json.dump(world, open(path, "w"), indent=1)
PY
}

# walk_forge <python expression over `world`>: print what the fake forge's world holds.
walk_forge() {
  "$(candidate_python)" -c 'import json, os, sys
world = json.load(open(os.environ["FAKE_FORGE"]))
print(eval(sys.argv[1]))' "$1"
}

# walk_brief <run>: advance the run, require exit 0, and set BRIEF to the output and
# RECORD to the record path the brief names.
walk_brief() {
  run_fr BRIEF run advance "$1"
  require_exit 0 "$BRIEF"
  walk_record_of "$BRIEF"
}

walk_record_of() {
  RECORD="$(printf '%s\n' "$1" | sed -n 's/.*"record": {"in_progress": null, "path": "\([^"]*\)".*/\1/p' | tail -1)"
  [ -n "$RECORD" ] || fail "the brief names no record: $1"
}

# walk_expect <step>: the brief the last resolve advanced to is <step>'s (a resolve
# advances the cursor itself, running any `kind: cli` step on the way).
walk_expect() {
  expect_grep "\"step\": \"$1\"" "$BRIEF" "the next brief is $1's"
  walk_record_of "$BRIEF"
}

# walk_resolve <run> <step> [<item>]: resolve with the record on stdin, written where the
# brief named it. A record that names no ticket returns the one the last brief issued (spec
# 2026-12-batch-workflow-solo §C).
walk_resolve() {
  mkdir -p "$(dirname "$RECORD")"
  cat > "$RECORD"
  grep -q '^ticket:' "$RECORD" || printf 'ticket: %s\n' "$(brief_ticket "$BRIEF")" >> "$RECORD"
  local item=()
  [ -n "${3:-}" ] && item=(--item "$3")
  run_fr out run resolve "$1" --step "$2" "${item[@]}" --record "$RECORD"
  require_exit 0 "$out"
  BRIEF="$out"
}

# v1_defaults <dir>: make <dir> a FR_SHIPPED_DEFAULTS_DIR whose workflows are the candidate's
# frozen version-1 shapes, for a run started on the legacy engine a recorded `@1` run keeps.
v1_defaults() {
  mkdir -p "$1" && cp -R "$("$(candidate_python)" -c 'import fr.workflow, pathlib
print(pathlib.Path(fr.workflow.__file__).parent / "v1")')" "$1/workflows" \
    || fail "copy the frozen version-1 shapes"
}

# walk_run <shape> <branch> <slug> <phases>: from the feature workspace (cwd), a whole <shape>
# run with a <phases>-phase plan, through deliver, on the shipped schema-2 shape. <slug> names
# its rows and its code. Needs `walk_github_forge`. Sets RUN to the run's id, which is the
# feature's, CURSOR to its file and PR to its PR's url.
walk_run() {
  local shape="$1" branch="$2" slug="$3" phases="$4" n run ident repo_id rows splits plan
  [ -n "${FAKE_FORGE:-}" ] || fail "walk_run needs walk_github_forge first"
  WALK_TMP="$(mktemp -d)"   # scratch outside every checkout
  local tag="${slug//-/_}_"   # this run's own file names: a later branch holds the earlier's
  run_fr out run start "$shape" --branch "$branch"
  require_exit 0 "$out"
  run_fr paths settings paths --shell
  require_exit 0 "$paths"
  eval "$paths"
  run="$FR_FEATURE" RUN="$FR_FEATURE"
  expect_grep "started run $run " "$out" "the first run of a feature has the feature's id"
  {
    printf -- '---\nfr_schema: 4\n---\n# %s\n\n## Design shape\n\nnone — a scenario fixture\n\n## Requirements\n\n| ID | Requirement |\n|---|---|\n' "$slug"
    for n in $(seq 1 "$phases"); do printf '| R%s | Requirement %s holds. |\n' "$n" "$n"; done
    printf '\n## Test Plan\n\n- unit: every requirement has a test.\n\n## Verification\n\nstrategy: none\n'
    for n in $(seq 1 "$phases"); do printf -- '- %s-r%s: none — proven by its unit test\n' "$slug" "$n"; done
  } > "$FR_SPEC_FILE"

  # brainstorm: the spec, a decision, one row per requirement (logical origins, R18).
  walk_brief "$run"
  walk_expect brainstorm
  CURSOR="$(dirname "$(dirname "$RECORD")")/run.yaml"
  grep -q "^workflow: $shape@2\$" "$CURSOR" || fail "the walk's run is not on the shipped schema 2"
  rows="" splits=""
  local cite
  for n in $(seq 1 "$phases"); do
    # A row cites the spec by the feature's id; row 1 by its other spelling, with a slash,
    # which is stored as the id.
    cite="$run"; [ "$n" = 1 ] && cite="$(printf '%s' "$run" | sed 's/^\(....-..\)-/\1\//')"
    rows="$rows  - {id: $slug-r$n, capability: c$n, acceptance: requirement $n holds, origin: ['spec:$cite#R$n'], status: not-implemented}
"
    [ "$n" -gt 1 ] && splits="$splits  - {kind: decision, id: phase-split-$slug-p$n, title: 'ask: phase $n serves R$n'}
"
  done
  walk_resolve "$run" brainstorm <<EOF
schema_version: 14
run: $run
step: brainstorm
outcome: done
journal:
  - {kind: decision, id: d-scope, title: the scope is the requirements}
$splits
acceptance:
$rows
emitted:
  spec: $FR_SPEC_FILE
evidence:
  answered_by: agent
EOF
  grep -q 'spec: spec.md$' "$CURSOR" \
    || fail "the cursor does not name the spec by its place in the feature: $(cat "$CURSOR")"
  expect_grep "spec:$run#R1" "$(cat "$FR_FEATURE_DIR/acceptance.yaml")" "row 1's origin is stored as the id"
  ident="$(sed -n 's/^repo: //p' "$FR_FEATURE_DIR/acceptance.yaml")"
  repo_id="${ident#*/}"
  [ -n "$repo_id" ] || fail "the brainstorm fragment names no repo"

  if [ "$shape" = fr-goal ]; then
    walk_expect spec-review
    local before after product state_git state_ref state_prefix
    product="$(git rev-parse HEAD)"
    before="$(shasum -a 256 "$FR_SPEC_FILE" | cut -d' ' -f1)"
    printf '\n## Units\n\nMeasurements use seconds.\n' >> "$FR_SPEC_FILE"
    after="$(shasum -a 256 "$FR_SPEC_FILE" | cut -d' ' -f1)"
    walk_resolve "$run" spec-review <<EOF
schema_version: 14
run: $run
step: spec-review
outcome: done
journal:
  - {kind: review, id: spec-rev, title: independent spec review, body: See s1}
  - {kind: finding, id: s1, review_scope: in, title: Missing units}
resolves:
  - {id: s1, state: fixed, body: Named seconds}
edits:
  spec: {before: "$before", after: "$after"}
evidence:
  review: spec-rev
  reviewer: spec-reviewer-1
EOF
    [ "$(git rev-parse HEAD)" = "$product" ] || fail "spec correction changed product HEAD"
    read -r state_git state_ref state_prefix <<<"$WALK_STATE"
    git --git-dir="$state_git" show "$state_ref:${state_prefix}features/${run:0:7}/${run:8}/spec.md" \
      | cmp - "$FR_SPEC_FILE" || fail "the placement did not publish the corrected spec"
  fi

  # plan: `fr plan create --spec $FR_SPEC_FILE`, and the real self-review passes a plan whose
  # rows cite the spec logically.
  walk_expect plan
  {
    for n in $(seq 1 "$phases"); do
      cat <<EOF
- number: $n
  title: Requirement $n
  tag: agentic
  tier: mechanical
  skeleton: $([ "$n" = 1 ] && [ "$phases" -gt 1 ] && echo true || echo false)
  depends_on: [$([ "$n" -gt 1 ] && echo $((n - 1)))]
  acceptance: [$slug-r$n]
  files: [$slug-$n.txt, tests/test_$tag$n.py]
  estimate_lines: 3
  tasks:
    - number: 1
      title: build requirement $n
      steps:
        - {id: P$n.T1.S1, text: Write $slug-$n.txt and its test}
EOF
    done
  } > "$WALK_TMP/$run-phases.yaml"
  # The plan is the open plan unit's output, written under its ticket and revision.
  run_fr out plan create --slug "$slug" --target-repo "derio-net/$repo_id" \
    --spec "$FR_SPEC_FILE" --workflow "$shape" --phases-file "$WALK_TMP/$run-phases.yaml" \
    --ticket "$(brief_ticket "$BRIEF")" --revision "$(brief_unit "$BRIEF" revision)"
  require_exit 0 "$out"
  plan="$(ls -d "$FR_PLANS_DIR"/*/)" && plan="${plan%/}"
  [ -f "$plan/_meta.yaml" ] || fail "fr plan create left no one plan below $FR_PLANS_DIR: $out"
  refuse_grep 'features/|/' "$(sed -n 's/^spec: //p' "$plan/_meta.yaml")" "_meta.yaml names the spec by no path"
  run_fr out plan self-review "$plan"
  require_exit 0 "$out"
  refuse_grep 'serves no ask|no matrix row citing|unknown acceptance row' "$out" \
    "self-review reads the plan where it lives"
  walk_resolve "$run" plan <<EOF
schema_version: 14
run: $run
step: plan
outcome: done
journal:
  - {kind: decision, id: d-plan, title: one phase per requirement, global: true}
emitted:
  plan: $plan
EOF
  grep -q "plan: plans/${plan##*/}\$" "$CURSOR" \
    || fail "the cursor does not name the plan by its place in the feature"

  if [ "$shape" = fr-goal-light ]; then
    walk_expect spec-plan-review
    walk_resolve "$run" spec-plan-review <<EOF
schema_version: 14
run: $run
step: spec-plan-review
outcome: done
journal:
  - {kind: review, id: spec-plan-rev, title: independent spec and plan review, body: no findings}
evidence:
  review: spec-plan-rev
  reviewer: spec-reviewer-1
EOF
  fi

  # plan-review (cli: the real self-review) runs on the advance that briefs phase 1.
  for n in $(seq 1 "$phases"); do
    walk_expect implement-phase
    expect_grep "\"item\": \"phase/$n\"" "$BRIEF" "the brief is phase $n's"
    if [ "$n" = 1 ]; then expect_grep 'plan-review: done' "$BRIEF" "plan-review ran the self-review"; fi
    run_fr out pickup "$plan" --phase "$n"
    require_exit 0 "$out"
    expect_grep "P$n.T1.S1" "$out" "fr pickup names phase $n's step"
    echo "r$n" > "$slug-$n.txt" && mkdir -p tests && printf 'def test_%s():\n    assert True\n' "$n" > "tests/test_$tag$n.py"
    git add -A && git commit -qm "feat($slug): requirement $n" || fail "code commit $n"
    # The named executor ran as a child of this workspace: the driver claims it under the
    # unit's ticket and revision.
    run_fr out run claim "$run" --step implement-phase --item "phase/$n" \
      --agent "executor-$slug-$n" --agent-type fr-phase-executor \
      --ticket "$(brief_ticket "$BRIEF")" --revision "$(brief_unit "$BRIEF" revision)"
    require_exit 0 "$out"
    if [ "$FR_PLACEMENT" = stealth ]; then   # R7: no product push before delivery
      git --git-dir="$WALK_ORIGIN_BARE" rev-parse --verify -q "refs/heads/$branch" >/dev/null \
        && fail "stealth pushed $branch before its delivery"
    fi
    walk_resolve "$run" implement-phase "phase/$n" <<EOF
schema_version: 14
run: $run
step: implement-phase
item: phase/$n
outcome: done
ticks: [P$n.T1.S1]
journal:
  - {kind: discovery, id: disc-p$n, title: requirement $n was direct, phase: $n}
EOF
    if [ "$FR_PLACEMENT" = quiet ]; then
      # R7: the checked phase's resolve publishes its code and the state recording it
      # together (`git push --atomic`, both refs or neither): origin's branch is the phase's
      # head and origin's `fr` the resolve's own commit.
      [ "$(git --git-dir="$WALK_ORIGIN_BARE" rev-parse --verify -q "refs/heads/$branch")" = "$(git rev-parse HEAD)" ] \
        || fail "phase $n's resolve did not publish its code"
      expect_grep "^chore\(fr\): run $run — resolve implement-phase phase/$n done\$" \
        "$(git --git-dir="$WALK_ORIGIN_BARE" log -1 --format=%s fr)" \
        "phase $n's resolve published its state with its code"
    fi
    grep -q 'state: x' "$plan/0$n.yaml" || fail "phase $n's step is not ticked"
    run_fr out acceptance set-status --id "$slug-r$n" --status unwired --notes "its unit test landed" \
      --level "unit=$repo_id:tests/test_$tag$n.py#test_$n"
    require_exit 0 "$out"
    walk_expect review-phase
    walk_resolve "$run" review-phase "phase/$n" <<EOF
schema_version: 14
run: $run
step: review-phase
item: phase/$n
outcome: done
journal:
  - {kind: review, id: rev-p$n, title: phase $n review, body: no findings, phase: $n}
evidence:
  review: rev-p$n
  reviewer: reviewer-$n
EOF
  done

  # A caller's extra bookkeeping before the run's checks (an amendment, say).
  "${WALK_HOOK:-:}"

  # journal-check (cli) runs on the advance that briefs lens-review; the set is empty.
  walk_expect lens-review
  expect_grep 'journal-check: done' "$BRIEF" "journal-check ran"
  expect_grep 'no lens is in this feature' "$BRIEF" "the lens set is computed"
  walk_resolve "$run" lens-review <<EOF
schema_version: 14
run: $run
step: lens-review
outcome: done
EOF

  # deliver: each row is gated for a live walk (the rows are unwired); the branch is pushed
  # and its draft opened as the skill orders, then deliver checks the live PR.
  walk_expect deliver
  # the run's shape file, beside its cursor wherever the placement keeps it (show-me R9, R11)
  printf '%s\n' 'none — a scenario fixture' > "$(dirname "$CURSOR")/shape.md"
  git -C "$(dirname "$CURSOR")" add -- shape.md \
    && git -C "$(dirname "$CURSOR")" commit -qm "chore(fr): the run's shape" -- shape.md \
    || fail "commit the shape file"
  for n in $(seq 1 "$phases"); do
    run_fr out verification set --run "$run" --row "$slug-r$n" --gate tester --reason "a live walk"
    require_exit 0 "$out"
  done
  # The gate is written to the spec, an input of the open deliver: the deliver is issued
  # again over it, and returns with that ticket (spec 2026-12-batch-workflow-solo §C).
  run_fr BRIEF run advance "$run" --redispatch
  require_exit 0 "$BRIEF"
  walk_record_of "$BRIEF"
  local ticket revision
  ticket="$(brief_ticket "$BRIEF")" || fail "the reissued deliver names no ticket"
  revision="$(brief_unit "$BRIEF" revision)" || fail "the reissued deliver names no revision"
  run_fr out acceptance check
  require_exit 0 "$out"
  # An unobserved suite log ends with the suite's exit status (spec 2026-12-batch-workflow-solo
  # §C, p3-r7).
  printf '%s passed\nexit=0\n' "$phases" > "$WALK_TMP/$run-suite.log"
  : > "$FAKE_GH_LOG"
  local head
  head="$(git rev-parse HEAD)"
  # Publish (R7), first thing at deliver's open, as fr-goal orders it.
  if [ "$FR_PLACEMENT" = stealth ]; then
    # Nothing of the product reached the target before delivery; its first push asks.
    git --git-dir="$WALK_ORIGIN_BARE" rev-parse --verify -q "refs/heads/$branch" >/dev/null \
      && fail "stealth pushed $branch before its delivery"
    run_fr out push
    require_exit 2 "$out"
    expect_grep 'git\.push: ask' "$(printf '%s' "$out" | tr '\n' ' ')" "the first product push asks"
    git --git-dir="$WALK_ORIGIN_BARE" rev-parse --verify -q "refs/heads/$branch" >/dev/null \
      && fail "a push that asked moved $branch on the target"
    fr_approved out push
    require_exit 0 "$out"
  else
    run_fr out push
    require_exit 0 "$out"
    # Quiet: the checked phases already published the code with their state, so what is left
    # is state alone, which moves only `fr`.
    if [ "$FR_PLACEMENT" = quiet ]; then
      expect_grep '^pushed fr to origin$' "$out" "a state-only push moves only fr"
      [ "$(git --git-dir="$WALK_ORIGIN_BARE" rev-parse fr)" = "$(git -C "$FR_ARTIFACT_ROOT" rev-parse HEAD)" ] \
        || fail "origin's fr is not the state the push published"
    fi
  fi
  # The tree, not the commit: the stealth walk squashes unpushed commits (git.history).
  [ "$(git --git-dir="$WALK_ORIGIN_BARE" rev-parse "refs/heads/$branch^{tree}")" = "$(git rev-parse "$head^{tree}")" ] \
    || fail "the target does not hold the delivered code of $branch"
  # The draft, under the deliver ticket and revision (spec 2026-12-batch-workflow-solo §C,
  # p2-r5). Under stealth a plain summary (forge.pr_body: minimal), on its own consent.
  printf '%s\n' 'A plain summary of the change.' > "$WALK_TMP/$run-pr-body.md"
  local pr_args=(--title "Walk the change" --body-file "$WALK_TMP/$run-pr-body.md"
    --ticket "$ticket" --revision "$revision")
  if [ "$FR_PLACEMENT" = stealth ]; then
    run_fr out pr create "${pr_args[@]}"
    require_exit 2 "$out"
    expect_grep 'git\.pr: ask' "$(printf '%s' "$out" | tr '\n' ' ')" \
      "under stealth fr pr create asks first"
    [ "$(walk_forge "len([p for p in world['prs'] if p['head'] == '$branch'])")" = 0 ] \
      || fail "a draft that asked was opened"
    fr_approved out pr create "${pr_args[@]}"
  else
    run_fr out pr create "${pr_args[@]}"
  fi
  require_exit 0 "$out"
  PR="$(printf '%s\n' "$out" | sed -n 's/.*draft PR \(https:[^ ]*\) recorded on run.*/\1/p' | tail -1)"
  [ -n "$PR" ] || fail "fr pr create named no recorded draft: $out"
  [ "$(walk_forge "[p['draft'] for p in world['prs'] if p['head'] == '$branch']")" = "[True]" ] \
    || fail "the forge holds no one draft for $branch"
  local deliver_record
  deliver_record="$(cat <<EOF
schema_version: 14
run: $run
step: deliver
outcome: done
ticket: $ticket
emitted:
  pr: $PR
evidence:
  tests: $WALK_TMP/$run-suite.log
EOF
)"
  mkdir -p "$(dirname "$RECORD")" && printf '%s\n' "$deliver_record" > "$RECORD"
  run_fr out run resolve "$run" --step deliver --record "$RECORD"
  local body
  if [ "$FR_PLACEMENT" = stealth ]; then
    # R24: the live PR is plain (forge.pr_body: minimal), so there is nothing to check
    # it against; the full render is kept beside the cursor, in the tracking clone.
    require_exit 0 "$out"
    body="$(dirname "$CURSOR")/pr-body.md"
  else
    # The live draft holds the provisional body: deliver renders fr's and refuses until the
    # PR carries it, naming the forge command that puts it there.
    [ "$RC" -eq 2 ] || fail "deliver did not refuse a PR body missing its sections (exit $RC): $out"
    body="$(dirname "$RECORD")/pr-body.md"
  fi
  [ -f "$body" ] || fail "deliver rendered no PR body below the feature root: $out"
  expect_grep "serves? $phases of $phases requirements" "$(cat "$body")" \
    "proportionality reads the plan and spec at their own HEAD"
  refuse_grep 'is not in the subpath' "$(cat "$body")" "the PR body names no fr-worktree path"
  if [ "$FR_PLACEMENT" != stealth ]; then
    local edit
    edit="$(printf '%s' "$out" | tr '\n' ' ' | sed -n 's/.*`\(gh api -X PATCH [^`]*\)`.*/\1/p')"
    [ -n "$edit" ] || fail "deliver's refusal names no command to update the PR: $out"
    eval "$edit" >/dev/null || fail "the printed update did not run: $edit"
    printf '%s\n' "$deliver_record" > "$RECORD"
    run_fr out run resolve "$run" --step deliver --record "$RECORD"
    require_exit 0 "$out"
  fi
  expect_grep "fr pickup --run $run" "$out" "deliver names the close-out"
  # Deliver read the actual PR by its pushed head; what it left on the forge is the
  # lifecycle's: the gate label of every row it gated and the run's obligations marker, and
  # nothing at all under stealth (R7: no target labels, comments or issues).
  expect_grep "pulls\?head=derio-net(:|%3A)$(printf '%s' "$branch" | sed 's,/,(/|%2F),g')" \
    "$(cat "$FAKE_GH_LOG")" "deliver looked the PR up by its pushed head"
  local labels marker
  labels="$(walk_forge "sorted(l for p in world['prs'] if p['head'] == '$branch' for l in p['labels'])")"
  marker="$(walk_forge "[c['body'].split(chr(10))[0] for p in world['prs'] if p['head'] == '$branch' for c in world['comments'].get(str(p['number']), [])]")"
  if [ "$FR_PLACEMENT" = stealth ]; then
    [ "$labels" = "[]" ] || fail "stealth labelled the target's PR: $labels"
    [ "$marker" = "[]" ] || fail "stealth commented on the target's PR: $marker"
    refuse_grep ' -X (POST|PATCH|DELETE) .*/(labels|comments|issues)' "$(cat "$FAKE_GH_LOG")" \
      "stealth wrote no label, comment or issue on the target"
  else
    expect_grep "gate:tester" "$labels" "deliver labels the PR with the gate its rows owe"
    expect_grep "<!-- fr:obligations run=$run digest=[0-9a-f]* pre=no post=tester " "$marker" \
      "deliver publishes the run's obligations marker"
  fi
  local sha
  sha="$(printf '%s\n' "$out" | sed -n 's/^deliver done · next: none · \([0-9a-f]*\)$/\1/p')"
  [ -n "$sha" ] && git -C "$FR_ARTIFACT_ROOT" cat-file -e "$sha^{commit}" \
    && expect_grep "^$(git -C "$(dirname "$CURSOR")" ls-files --full-name run.yaml)\$" \
      "$(git -C "$FR_ARTIFACT_ROOT" show --name-only --format= "$sha")" "the deliver commit holds the cursor" \
    || fail "the deliver resolve does not name the commit holding the cursor: $out"
  fr_approved out push   # under stealth every code push asks (R9); elsewhere it does not
  require_exit 0 "$out"
}

# walk_closeout <base clone> <origin> <branch>: merge the branch of run $RUN on origin's default
# branch with a merge commit, then the close-out the brief names, from the base clone.
walk_closeout() {
  local base="$1" origin_dir="$2" branch="$3" run="$RUN" here
  here="$(pwd -P)"
  ( cd "$base" && git fetch -q origin && git merge -q --no-ff -m "Merge $branch" "origin/$branch" \
      && git push -q origin HEAD ) || fail "merge $branch on origin"
  walk_forge_merged "$branch" "$(git -C "$base" rev-parse HEAD)"   # ... and the forge says so
  # Under quiet the base clone reads the `fr` branch; under stealth only the workspace
  # names its tracking repo (R24), so its close-out runs there.
  [ "$FR_PLACEMENT" = stealth ] || cd "$base" || fail "cd $base"
  run_fr out pickup --run "$run"
  require_exit 0 "$out"
  expect_grep "Run this from $( [ "$FR_PLACEMENT" = stealth ] && echo "$here" || echo "$(cd "$base" && pwd -P)" )" \
    "$(printf '%s' "$out" | tr '\n' ' ')" "the brief names where to run the close-out"
  expect_grep "run the spec's Test Plan: .*spec\.md" "$out" "the brief reads the spec where it lives"
  expect_grep "fr archive --branch $branch" "$out" "the brief archives the branch"
  refuse_grep 'housekeeping|git add -A|isolation up --branch chore/' "$out" \
    "the brief brings up no housekeeping workspace or PR under this placement"
  run_fr out closeout outcome --run "$run" --step 1 --ran --evidence "the unit tests pass"
  require_exit 0 "$out"
  run_fr out archive --branch "$branch"
  require_exit 0 "$out"
  expect_grep "recorded: $branch merged at" "$out" "archive records the merge (R25)"
  # ...and pushed it: the remote state branch holds the feature's merged record.
  # WALK_STATE = "<bare git dir> <branch> <prefix>" (quiet: origin's `fr`; stealth: the
  # tracking repo's branch below the target's directory).
  local state_git state_ref state_prefix
  read -r state_git state_ref state_prefix <<<"$WALK_STATE"
  git --git-dir="$state_git" cat-file -e \
    "$state_ref:${state_prefix}features/${run:0:7}/${run:8}/after-merge/merged.yaml" \
    || fail "the remote $state_ref has no merged record for $branch"
  cd "$base" || fail "cd $base"
  run_fr out isolation down --branch "$branch"
  require_exit 0 "$out"
}
