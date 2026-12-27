# Shared by the review-* scenarios of spec 2026-12-batch-review-convergence (sourced after
# _common.sh and _lens_fixture.sh, never run alone): a review held by the installed fr, and the
# Claude Code session it reads. The session is laid out by _sessions.py from captured records,
# where Claude Code keeps it under the scenario's own HOME; nothing else is ever read.
#
# debug_review <world>: a fr-debugging run `fix` whose fix is committed, its review issued.
# lens_review <world>:  a run `r1` whose lens review (lens `tests`) is issued.
# phase_review <world>: a run `r1` whose phase 1 is implemented, its review issued.
# quiet_debug_review <world>: debug_review under the quiet placement.
# Each leaves RUN, STEP, ITEM (or ""), KEY, FID (the first finding's id) and NEXT (the second's).

SESSION=scenario-review-session

# session <verb> <args...>: append to the session (`_sessions.py`: dispatch, answer, resume, operator).
session() {
  "$(candidate_python)" "$here/_sessions.py" "$HOME" "$SESSION" "$@" || fail "session $1 $2"
}

use_session() {
  unset FR_HARNESS OPENCODE_SESSION_ID PI_SESSION_ID FR_TRANSCRIPT_ROOT FR_OPENCODE_DB FR_OMP_SESSIONS_DIR
  export CLAUDECODE=1 CLAUDE_CODE_SESSION_ID="$SESSION"
  mkdir -p "$HOME/.claude/projects/scenario"
  : >> "$HOME/.claude/projects/scenario/$SESSION.jsonl"
}

# fresh_world <dir>: an empty `git init` below <dir>, entered, for a scenario's next review.
fresh_world() {
  mkdir -p "$1/base" && cd "$1/base" && git init -q || fail "world $1"
}

_record_version() {
  RECORD_VERSION="$("$(candidate_python)" -c 'from fr.record.model import RECORD_SCHEMA_VERSION as v; print(v)')" \
    || fail "cannot read the candidate's record version"
}

debug_review() {
  lens_base "$1"
  cat > .fr/workflows/fr-debugging.yaml <<'YAML'
workflow: fr-debugging
schema: 2
unit: run
continuation: delivery
steps:
  - {id: debug, station: developer, kind: agent, skill: debug, emits: [debug, journal:debug, followup]}
  - {id: review, station: reviewer, kind: agent, skill: review, needs: [debug, followup], emits: [journal:debug], evidence: [review, reviewer, findings]}
  - {id: deliver, station: developer, kind: agent, skill: deliver, needs: [debug, followup], emits: [pr], evidence: [tests, docs, settle]}
YAML
  mkdir -p src && printf 'app = 1\n' > src/app.py
  git add .fr src && git_ci commit -qm 'fix(app): the retry' || fail 'commit the fix'
  use_session
  run_fr out run start fr-debugging --branch feat/walk --run-id fix
  require_exit 0 "$out"
  RUN=fix JOURNAL="$ART/journals/debug/fix.md"
  _debug_returned fix "$JOURNAL"
}

# quiet_debug_review <world>: the same, on the shipped shape, with fr's files on the `fr` branch.
quiet_debug_review() {
  git symbolic-ref HEAD refs/heads/main || fail "HEAD to main"
  git init -q --bare -b main "$1/origin.git" || fail "bare origin"
  git remote add origin "$1/origin.git"
  mkdir -p src && printf 'seed = 1\n' > src/seed.py
  git add -A && git_ci commit -qm base && git push -q origin main || fail "push"
  git fetch -q origin && git remote set-head origin main >/dev/null || fail "set-head"
  quiet_clone
  export FR_ISOLATION_TARGET=worktree
  run_fr out isolation up --branch feat/walk
  require_exit 0 "$out"
  cd "$HOME/.cache/fr/worktrees/base/feat__walk" || fail "no workspace: $out"
  printf 'app = 1\n' > src/app.py
  git add src && git_ci commit -qm 'fix(app): the retry' || fail 'commit the fix'
  use_session
  run_fr out run start fr-debugging --branch feat/walk
  require_exit 0 "$out"
  RUN="$(printf '%s\n' "$out" | sed -n 's/^started run \([^ ]*\) .*/\1/p')"
  JOURNAL="$("$(candidate_python)" -c '
import sys
from pathlib import Path
from fr.journal.model import journal_path
print(journal_path(Path("."), "debug", sys.argv[1]))' "$RUN--fix")" || fail "where the journal is"
  _debug_returned "$RUN--fix" "$JOURNAL"
}

# _debug_returned <journal slug> <journal>: the run's debug step returned, its review issued.
_debug_returned() {
  STEP=review ITEM="" KEY=step/review FID=d-r1 NEXT=d-r2
  _record_version
  run_fr out run advance "$RUN"
  require_exit 0 "$out"
  local record ticket
  record="$(record_file debug)" || exit 1
  ticket="$(brief_ticket "$out")" || exit 1
  run_fr out journal add --scope debug --slug "$1" --kind root-cause --id cause --title 'No retry' --body 'Lost'
  require_exit 0 "$out"
  mkdir -p "$(dirname "$record")"
  cat > "$record" <<YAML
schema_version: $RECORD_VERSION
run: $RUN
step: debug
ticket: $ticket
outcome: done
emitted: {debug: $2}
followup: {schema_version: 1, none: Nothing to follow up}
YAML
  run_fr out run resolve "$RUN" --step debug --record "$record" --no-advance
  require_exit 0 "$out"
  run_fr out run advance "$RUN"
  require_exit 0 "$out"
}

# record_file <step> [<item>] and cursor_file: where fr keeps them, under any placement.
record_file() {
  "$(candidate_python)" -c '
import sys
from pathlib import Path
from fr.record.model import record_path
print(record_path(Path("."), sys.argv[1], sys.argv[2], sys.argv[3] or None))' "$RUN" "$1" "${2:-}" \
    || fail "where the record is"
}
cursor_file() {
  "$(candidate_python)" -c '
import sys
from pathlib import Path
from fr.run.model import run_path
print(run_path(Path("."), sys.argv[1]))' "$RUN" || fail "where the cursor is"
}

lens_review() {
  use_session
  lens_review_world "$1"
  RUN=r1 STEP=lens-review ITEM="" KEY=step/lens-review FID=l-tests-r1 NEXT=l-tests-r2
  JOURNAL="$ART/journals/plans/$LENS_PLAN.md"
  run_fr out journal add --scope plan --slug "$LENS_PLAN" --global --kind lens --lens tests --title "only the happy path"
  require_exit 0 "$out"
  run_fr out run advance r1
  require_exit 0 "$out"
}

phase_review() {
  use_session
  lens_review_repo "$1"
  cat > .fr/workflows/phase-rev.yaml <<'YAML'
workflow: phase-rev
schema: 1
unit: run
steps:
  - id: plan
    kind: agent
    emits: [plan]
  - id: implement
    kind: agent
    for_each: phase
    needs: [plan]
    emits: [journal:plan]
    steps:
      - {id: code, kind: agent, needs: [plan], emits: [journal:plan]}
      - {id: review-phase, kind: agent, needs: [journal:plan], emits: [journal:plan], evidence: [review, reviewer, findings]}
  - id: deliver
    kind: agent
    needs: [plan]
YAML
  git add .fr && git_ci commit -qm 'the phase shape' || fail 'commit the phase shape'
  RUN=r1 STEP=review-phase ITEM=phase/1 KEY=phase/1/review-phase FID=p1-r1 NEXT=p1-r2
  JOURNAL="$ART/journals/plans/$LENS_PLAN.md"
  _record_version
  run_fr out run start phase-rev --branch feat/walk --run-id r1
  require_exit 0 "$out"
  run_fr out run advance r1
  require_exit 0 "$out"
  run_fr out run resolve r1 --step plan --state done --emitted "plan=$LENS_PLAN_REL"
  require_exit 0 "$out"
  # The shipped review takes the plan journal as an input, so there is one.
  run_fr out journal add --scope plan --slug "$LENS_PLAN" --global --kind discovery --id seed --title 'the plan'
  require_exit 0 "$out"
  run_fr out run advance r1
  require_exit 0 "$out"
  run_fr out run resolve r1 --step code --item phase/1 --state done
  require_exit 0 "$out"
  run_fr out run advance r1
  require_exit 0 "$out"
}

# held <field>: `ticket`, `revision`, `from` (where its pending round starts) or `rounds` (the
# rounds the unit used) of the review, read from the cursor.
held() {
  "$(candidate_python)" - "$RUN" "$KEY" "$1" <<'PY' || fail "cannot read the held review"
import sys
from pathlib import Path

from fr.run import units
from fr.run.fix_check import rounds_used
from fr.run.model import load_run_state

run, key, field = sys.argv[1:]
state = load_run_state(Path("."), run)
ticket = units.last_attempt(state, key).ticket
print({"ticket": ticket.id, "revision": ticket.revision, "from": ticket.pending_round.results["from"] if ticket.pending_round else "",
       "rounds": rounds_used(state, state.cursor, key)}[field])
PY
}

at_review() { printf '%s\n' --step "$STEP" ${ITEM:+--item "$ITEM"}; }

# reviewed <agent> <row>...: a reviewer dispatched now returns the rows (`none` for none).
reviewed() {
  local agent="$1" lens="" rows; shift
  rows="$(printf '%s\n' "$@")"
  [ "$STEP" = lens-review ] && lens=$'```review-lens\nlens: tests\nexamined: src/app.py\n```\n\n'
  session dispatch "$agent" general-purpose
  session answer "$agent" "Reviewed.

$lens\`\`\`review-findings
$rows
\`\`\`"
}

# fix <text> [<path>]: commit a change of src/fix.py (or <path>); END is the commit.
fix() {
  local path="${2:-src/fix.py}"
  mkdir -p "$(dirname "$path")" && printf '%s\n' "$1" > "$path"
  git add -- "$path" && git_ci commit -qm "fix(app): $1" || fail "commit $1"
  END="$(git rev-parse HEAD)"
}

# fix_check <ids>: `fr run fix-check` for the held review; FROM is where the round starts.
fix_check() {
  # shellcheck disable=SC2046  # the step and item flags, by design
  run_fr out run fix-check "$RUN" $(at_review) --ticket "$(held ticket)" --revision "$(held revision)" --fixes "$1"
  local code="$RC"
  FROM="$(held from)" || exit 1
  RC="$code"
  [ "$RC" -ne 0 ] || BRIEF="$out"
}

# check_return <from> <to> <line> [<unrelated>] [<new finding row>]: what a checker returns.
check_return() {
  printf 'Checked.\n\n```fix-check\nfrom: %s\nto: %s\n%s\nunrelated: %s\n```\n\n```review-findings\n%s\n```\n' \
    "$1" "$2" "$3" "${4:-none}" "${5:-none}"
}

# brief_lines <fixed|open>: what the brief fr printed last asks a checker for: a line per finding,
# each file it lists given to the first one. It reads the brief alone.
brief_lines() {
  printf '%s\n' "$BRIEF" | awk -v state="$1" '
    { sub(/^  /, "") }
    /^Changed files:$/ { listing = 1; next }
    listing && /^- / { files = files (files == "" ? "" : ", ") substr($0, 3); next }
    { listing = 0 }
    / \| <files>$/ { split($0, part, " | "); sub(/ \|.*/, "", part[1])
                     print part[1] " | " state " | " (n++ ? "none" : files) }'
}

# obeyed <agent> <fixed|open> [<new finding row>]: a fresh checker that does what the brief says.
# It looks at the diff, and every file it sees there is one the brief lists or one of fr's own.
obeyed() {
  local from to path lines
  from="$(printf '%s\n' "$BRIEF" | sed -n 's/^  from: //p')" to="$(printf '%s\n' "$BRIEF" | sed -n 's/^  to: //p')"
  while IFS= read -r path; do
    printf '%s\n' "$BRIEF" | grep -qxF "  - $path" && continue
    case "$path" in "$ART"/* | docs/acceptance/*) ;; *) fail "the brief does not list $path: $BRIEF" ;; esac
  done < <(git diff --no-renames --name-only "$from" "$to")
  lines="$(brief_lines "$2")"
  [ -n "$lines" ] || fail "the brief asks for no line: $BRIEF"
  session dispatch "$1" general-purpose
  session answer "$1" "$(check_return "$from" "$to" "$lines" none "${3:-none}")"
}

# resolve_review <reviewer> [<id>:<state>[:<same as>]...]: the review's record, its findings
# tagged `in`, one that came back linked to the earlier finding it is.
resolve_review() {
  local reviewer="$1" place="" one fid state link resolves="" record; shift
  [ "$STEP" = lens-review ] && reviewer="tests=$reviewer" place=", global: true"
  [ "$STEP" = review-phase ] && place=", phase: 1"
  record="$(record_file "$STEP" "$ITEM")" || exit 1
  mkdir -p "$(dirname "$record")"
  {
    printf 'schema_version: %s\nrun: %s\nstep: %s\n' "$RECORD_VERSION" "$RUN" "$STEP"
    [ -n "$ITEM" ] && printf 'item: %s\n' "$ITEM"
    printf 'ticket: %s\noutcome: done\nevidence: {review: the-review, reviewer: "%s"}\n' "$(held ticket)" "$reviewer"
    printf 'journal:\n  - {kind: review, id: the-review, title: review, body: done%s}\n' "$place"
    for one in "$@"; do
      fid="${one%%:*}" state="${one#*:}" link=""
      case "$state" in *:*) link=", same_as: ${state#*:}" state="${state%%:*}" ;; esac
      printf '  - {kind: finding, id: %s, title: finding %s, review_scope: in%s%s}\n' "$fid" "$fid" "$place" "$link"
      [ "$state" = open ] || resolves="$resolves  - {id: $fid, state: $state, body: as checked}"$'\n'
    done
    [ -z "$resolves" ] || printf 'resolves:\n%s' "$resolves"
  } > "$record"
  # shellcheck disable=SC2046
  run_fr out run resolve "$RUN" $(at_review) --record "$record" --no-advance
}

# refused <pattern> <what> <command...>: the command exits 2, says <pattern>, and leaves the
# cursor byte for byte as it was.
refused() {
  local pattern="$1" what="$2" cursor before; shift 2
  cursor="$(cursor_file)" || exit 1
  before="$(git hash-object "$cursor")"
  "$@"
  require_exit 2 "$what: $out"
  expect_grep "$pattern" "$(printf '%s' "$out" | tr '\n' ' ')" "$what"
  [ "$(git hash-object "$cursor")" = "$before" ] || fail "$what: a refused command moved the cursor"
}

evidence() {
  "$(candidate_python)" -c '
import sys
from pathlib import Path
from fr.run import units
from fr.run.model import load_run_state
run, key = sys.argv[1:]
for record in load_run_state(Path("."), run).steps.values():
    for name, value in units.evidence_of(record, key).items():
        print(f"{name}={value}")' "$RUN" "$KEY" || fail "cannot read the evidence"
}

# request_id: the request a refusal in $out names.
request_id() {
  printf '%s\n' "$out" | sed -n 's/.*request \(review-rounds-[A-Za-z0-9-]*\).*/\1/p' | head -1
}
