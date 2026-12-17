#!/usr/bin/env bash
# Row queue-continuous (spec 2026-12-09-gates-and-queue R28, R30; plan gates-and-queue
# phase 4), on the installed candidate `fr`.
#
# Two clones of local bare origins: `plain` keeps fr's files on its product branch (placement
# `repo`, no switch), `quiet` was made quiet with `fr settings init --quiet` (origin/fr-config
# says placement: quiet). The fake `gh` of _placement_walk.sh refuses every forge call.
#   A. the placement each clone reads: `repo` and `quiet`; `plain` is refused, naming
#      `fr placement move --to quiet`, and `quiet` is served;
#   B. one pass of the driver's pure plan over both repos: `plain`'s batch is neither
#      dispatched nor queued and is one Need; `quiet`'s two ready PRs, of waves 1 and 2, are
#      built into one queue on the first pass, with no open, drain or hold action;
#   C. the verbs the queue replaced say what replaces them, and write nothing;
#   D. on the installed CLI, `batch dispatch`, `batch merge` and `queue add` each refuse the
#      repo-placement clone naming the placement, before any forge call, writing nothing;
#   E. (row queue-entry-states, R31, R32) a batch PR whose own head is red is no entry: the
#      queue line shows it `red at <sha>: <checks>` beside a `ready` one, and the pass hands
#      it back to its session.
#   F. (the same row, on the installed CLI) `fr triage queue add` on the quiet clone adds a PR
#      whose own head is red, and one the forge reads as conflicting, each with a note naming
#      its checks or `conflicts`; `fr triage queue list` then prints every PR the queue knows,
#      both added PRs included though nothing built them, each with one state, and writes
#      nothing. A fake `gh` serves the reads `queue add` makes.
#   G. (row queue-trains, R35b, R35d, R36a) on the installed candidate's pure planner: three
#      ready PRs at depth 2 close a train of the first two; once both slots are green they land
#      in one push and the train ends, the third built for nothing meanwhile; the next pass
#      closes the next train of the third on the landed tip; a foreign move of `main` under an
#      open train builds the same members again as a train on the new tip (the stale-tip
#      rebuild); and a gated PR of a later wave waits, `waiting: gates of wave 1`, naming the
#      merged PR it waits on, with nothing built for it.
#   H. (row release-in-train, R35a, R56) on the installed candidate's executor over a real bare
#      origin: a train of two PRs, the first of which changes the repo's release program, is
#      built with `queue.release: train`; each slot ends with its release commit, made by the
#      copy of the program at the tip of `main` (both say `v1`, though slot 1 holds `v2`), with
#      no forge token in its environment; the landing push moves `main` to the last slot's
#      release commit, whose one parent is that slot's merge; the next train runs `v2`.
#   I. (rows train-failures-recover and release-in-train, R51-R53) on the installed candidate's
#      pure planner: a red slot that carried a release is built once more without it; green
#      there, the slots before it land and the train ends with the release at fault; with no
#      PR ready the pass forms a train that holds only the release commit (as after the last
#      gate pass), and lands it alone once it is green. Then `scripts/release_check.py` tags a
#      bot release commit at the tip of a real bare origin's `main`, with no suite run, and
#      refuses one that changes a file beside the version.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"

HOME="$(mktemp -d)" && export HOME
export GIT_CONFIG_GLOBAL="$HOME/gitconfig"
git config --global init.defaultBranch main
git config --global user.name scenario && git config --global user.email s@example.com
walk_fake_forge

# clone <name>: a clone of a fresh bare origin, one seed commit on main
clone() {
  local origin="$HOME/$1.git" dir="$HOME/$1"
  git init -q --bare -b main "$origin" || fail "bare origin $1"
  git init -q -b main "$dir" && git -C "$dir" remote add origin "$origin" || fail "clone $1"
  echo seed > "$dir/README.md"
  git -C "$dir" add -A && git -C "$dir" commit -qm seed && git -C "$dir" push -q -u origin main \
    || fail "seed $1"
  git -C "$dir" remote set-head origin main >/dev/null
}
clone plain
clone quiet
( cd "$HOME/quiet" && fr settings init --quiet >/dev/null 2>&1 ) || fail "settings init --quiet"

# A. The placement each clone reads, and the one rule that refuses `repo`.
out="$("$(candidate_python)" -P - "$HOME/plain" "$HOME/quiet" <<'PY' 2>&1
import sys
from pathlib import Path

from fr.triage import placement_gate

for path in sys.argv[1:]:
    placement = placement_gate.read_placement(Path(path))
    why = placement_gate.refusal(Path(path).name, placement)
    print(f"{Path(path).name}: {placement}: {why or 'served'}")
PY
)" || fail "read the placements: $out"
expect_grep '^plain: repo: .*fr placement move --to quiet' "$out" "a repo-placement clone is refused"
expect_grep '^quiet: quiet: served$' "$out" "a quiet clone is served"

# B. One driver pass over both repos.
out="$("$(candidate_python)" -P - <<'PY' 2>&1
from datetime import UTC, datetime

from fr.triage.approval import First
from fr.triage.batch_drive import LivePr, Snapshot, drive_pass
from fr.triage.model import Batch, CursorPosition
from fr.triage.wave_queue import QueueConfig

now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
done = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)


def batch(bid: str, wave: int, n: int) -> Batch:
    return Batch.model_validate({"id": bid, "title": bid, "ids": [f"r#{n}"], "wave": wave,
        "events": [{"kind": "dispatch", "at": "2026-12-16T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": f"feat/batch-{bid}"}]})


batches = (batch("w1", 1, 1), batch("w2", 2, 2), batch("p", 1, 3))
repos = {"w1": "o/quiet", "w2": "o/quiet", "p": "o/plain"}
live = {b: LivePr(number=n, state="OPEN", draft=False, head=f"head-{b}", checks="green",
                 labels=()) for b, n in (("w1", 101), ("w2", 102))}
snap = Snapshot(
    batches=batches, stages={"w1": "pr-open", "w2": "pr-open", "p": "pending"}, queue=(),
    live=live, repos=repos, now=now, max_inflight=4,
    placements={"o/quiet": "quiet", "o/plain": "repo"}, scope_id="s-1",
    wave_queues={"o/quiet": QueueConfig(), "o/plain": QueueConfig()},
    bases={"o/quiet": "m0" * 20, "o/plain": "m1" * 20},
    approvals={b: First(pr.head) for b, pr in live.items()},
    cursors={b: (pr.head, done, "read") for b, pr in live.items()},
)
result = drive_pass(snap)
for q in result.queues:
    print("queue:", q.repo, "entries", ",".join(q.entries))
    for a in q.actions:
        print("queue action:", a.kind, ",".join(a.entries))
for a in result.actions:
    print("action:", a.kind, a.batch, a.detail)
PY
)" || fail "the pass: $out"
expect_grep '^queue: o/quiet entries (w1,w2|w2,w1)$' "$out" "both waves' PRs are one queue's entries"
expect_grep '^queue action: queue-train (w1,w2|w2,w1)$' "$out" "both close one train (R35b)"
expect_grep '^queue action: queue-build (w1,w2|w2,w1)$' "$out" "both are built on the first pass"
refuse_grep 'queue-open|queue-drain|queue-hold|queue-cleared' "$out" "no open, drain or hold"
refuse_grep '^queue: o/plain' "$out" "a repo-placement repo plans no queue"
refuse_grep '^action: dispatch p ' "$out" "a repo-placement repo's batch is not dispatched"
expect_grep '^action: blocked p .*fr placement move --to quiet' "$out" "and it is one Need"

# C. The verbs the queue replaced.
cd "$HOME/quiet" || fail "cd quiet"
before="$(git -C "$HOME/quiet" status --porcelain)"
run_fr out triage batch defer b1 --repo o/quiet
require_exit 2 "$out"
expect_grep 'fr triage batch cancel' "$out" "defer names what replaces it"
run_fr out triage batch requeue b1 --wave 3
require_exit 2 "$out"
expect_grep 'one queue' "$out" "requeue says there is one queue"
run_fr out triage batch queue-retry o/quiet --yes
require_exit 2 "$out"
expect_grep 'fr triage queue retry' "$out" "queue-retry names where it moved"
[ "$(git -C "$HOME/quiet" status --porcelain)" = "$before" ] || fail "a removed verb wrote"

# D. The installed CLI refuses the repo-placement clone, before the forge is asked anything.
# Its origin is a `file://localhost/.../o/plain.git` URL, so fr reads the clone as `o/plain`.
srv="$HOME/srv/o"
mkdir -p "$srv" && git clone -q --bare "$HOME/plain.git" "$srv/plain.git" || fail "serve o/plain"
git -C "$HOME/plain" remote set-url origin "file://localhost$srv/plain.git" \
  && git -C "$HOME/plain" fetch -q origin && git -C "$HOME/plain" remote set-head origin main \
  >/dev/null || fail "point plain at o/plain"
state="$HOME/state"
mkdir -p "$state"
"$(candidate_python)" -P - "$state" <<'PY' || fail "the triage state"
import json
import sys
from pathlib import Path

from fr.triage.model import Facts, Issue, PullRequest

state, repo = Path(sys.argv[1]), "o/plain"
pr = PullRequest(repo=repo, number=7, title="p2", state="OPEN", is_draft=False,
                 created_at="2026-12-16T10:00:00Z", url=f"https://github.com/{repo}/pull/7",
                 head_ref="feat/batch-p2", head_oid="a" * 40, author="operator",
                 cross_repo=False, labels=["approved-fr"])
issues = [Issue(repo=repo, number=n, title=f"issue {n}", state="open",
                url=f"https://github.com/{repo}/issues/{n}", author_association="OWNER",
                prs=[pr] if n == 2 else [])
          for n in (1, 2)]
facts = Facts(viewer="operator", schema=3, scope="o--plain", kind="repo",
              collected_at="2026-12-16T12:00:00+00:00", repos=[repo], issues=issues, prs=[pr],
              config={})
(state / "facts.json").write_text(json.dumps(facts.to_json()), "utf-8")
(state / "judgements.yaml").write_text(
    "schema: 16\ntiers: [{n: 1, title: Now}]\n"
    "issues:\n  plain#1: {tier: 1}\n  plain#2: {tier: 1}\n"
    "batches:\n  - {id: p1, title: P1, ids: [plain#1], wave: 1, events: []}\n"
    "  - id: p2\n    title: P2\n    ids: [plain#2]\n    wave: 1\n    events:\n"
    "      - {kind: dispatch, at: 2026-12-16T09:00:00Z, runner: fake, handle: h,"
    " branch: feat/batch-p2}\n", "utf-8")
PY
cd "$HOME/plain" || fail "cd plain"
before="$(cat "$state/judgements.yaml")"
: > "$FAKE_GH_LOG"
for verb in "batch dispatch p1 --yes --checkout $HOME/plain" \
            "batch merge --yes --checkout $HOME/plain" \
            "queue add --pr 7 --checkout o/plain=$HOME/plain"; do
  # shellcheck disable=SC2086 # the verb's words
  run_fr out triage $verb --repo o/plain --dir "$state"
  [ "$RC" -eq 2 ] || fail "fr triage $verb was not refused: $out"
  expect_grep 'placement `repo`.*fr placement move --to quiet' "$out" "fr triage ${verb%% --*} names the placement"
done
[ ! -s "$FAKE_GH_LOG" ] || fail "a refused verb asked the forge: $(cat "$FAKE_GH_LOG")"
[ "$(cat "$state/judgements.yaml")" = "$before" ] || fail "a refused verb wrote state"

# E. A red PR is shown as `red at <sha>` and handed back.
out="$("$(candidate_python)" -P - <<'PY' 2>&1
from datetime import UTC, datetime

from fr.triage.approval import First
from fr.triage.batch import QueueEntry
from fr.triage.batch_drive import LivePr, Snapshot, drive_pass
from fr.triage.model import Batch, CursorPosition, PullRequest
from fr.triage.wave_queue import QueueConfig, queue_line

now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
done = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)


def batch(bid: str, n: int) -> Batch:
    return Batch.model_validate({"id": bid, "title": bid, "ids": [f"r#{n}"], "wave": 1,
        "events": [{"kind": "dispatch", "at": "2026-12-16T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": f"feat/batch-{bid}"}]})


live = {"ok": LivePr(number=201, state="OPEN", draft=False, head="a" * 40, checks="green",
                    labels=()),
        "red": LivePr(number=202, state="OPEN", draft=False, head="b" * 40, checks="failing",
                      failing=("lint", "test"), labels=())}
batches = (batch("ok", 1), batch("red", 2))
queue = tuple(QueueEntry(batch=b, pr=PullRequest(
    repo="o/quiet", number=live[b.id].number, title=b.id, state="OPEN", is_draft=False,
    url=f"https://github.com/o/quiet/pull/{live[b.id].number}", head_ref=f"feat/batch-{b.id}",
    head_oid=live[b.id].head)) for b in batches)
snap = Snapshot(
    batches=batches, stages={"ok": "pr-open", "red": "pr-open"}, queue=queue, live=live, repos={"ok": "o/quiet", "red": "o/quiet"}, now=now, max_inflight=4,
    placements={"o/quiet": "quiet"}, scope_id="s-1", wave_queues={"o/quiet": QueueConfig()},
    bases={"o/quiet": "m0" * 20},
    approvals={b: First(pr.head) for b, pr in live.items()},
    cursors={b: (pr.head, done, "read") for b, pr in live.items()},
)
result = drive_pass(snap)
for q in result.queues:
    print(queue_line(q))
for a in result.actions:
    print("action:", a.kind, a.batch, "red" if getattr(a, "red", False) else "-", a.detail)
PY
)" || fail "the red pass: $out"
expect_grep '^queue o/quiet: .*ok (ready|in train)' "$out" "the green PR is ready or in a train"
expect_grep "^queue o/quiet: .*red red at bbbbbbbbbbbb: lint, test" "$out" "the red PR is red at its head"
expect_grep '^action: warn red red ' "$out" "the red PR is handed back"

# F. `queue add` names a red or conflicting head; `queue list` prints every known PR.
git clone -q --bare "$HOME/quiet.git" "$srv/quiet.git" || fail "serve o/quiet"
git -C "$HOME/quiet" remote set-url origin "file://localhost$srv/quiet.git" \
  && git -C "$HOME/quiet" fetch -q origin && git -C "$HOME/quiet" remote set-head origin main \
  >/dev/null || fail "point quiet at o/quiet"
# a repo that declares CI, so its checks count (a `ci none` repo is green on non-draft alone)
mkdir -p "$HOME/quiet/.github/workflows" && printf 'on: push\njobs: {}\n' \
  > "$HOME/quiet/.github/workflows/ci.yml" && git -C "$HOME/quiet" add -A \
  && git -C "$HOME/quiet" commit -qm ci && git -C "$HOME/quiet" push -q origin main \
  && git -C "$HOME/quiet" fetch -q origin || fail "declare CI on o/quiet"
fgh="$(mktemp -d)"
cat > "$fgh/gh" <<'GH'
#!/usr/bin/env bash
# serves `queue add`'s reads from $FGH_DATA: pr view, pr checks, api repos/<r>, api user
printf '%s\n' "$*" >> "$FGH_DATA/gh.log"
case "$1 $2" in
  "pr view") cat "$FGH_DATA/view-$3.json"; exit 0 ;;
  "pr checks")
    case " $* " in *" --required "*) echo '[]' ;; *) cat "$FGH_DATA/checks-$3.json" ;; esac
    exit 0 ;;
  "api repos/o/quiet") echo '{"default_branch": "main"}'; exit 0 ;;
  "api user") echo operator; exit 0 ;;
esac
echo "fake gh: not served ($*)" >&2; exit 1
GH
chmod +x "$fgh/gh"
export PATH="$fgh:$PATH" FGH_DATA="$fgh"
# view <n> <head> <mergeable> <mergeStateStatus>: the forge's answer to `pr view <n>`
view() {
  printf '{"state":"OPEN","isDraft":false,"headRefOid":"%s","headRefName":"fix/pr-%s",' "$2" "$1" \
    > "$fgh/view-$1.json"
  printf '"baseRefName":"main","mergeable":"%s","mergeStateStatus":"%s","title":"pr %s",' \
    "$3" "$4" "$1" >> "$fgh/view-$1.json"
  printf '"body":"","labels":[],"headRepository":{"name":"quiet"},' >> "$fgh/view-$1.json"
  printf '"headRepositoryOwner":{"login":"o"}}' >> "$fgh/view-$1.json"
}
view 9 cccccccccccccccccccccccccccccccccccccccc MERGEABLE CLEAN
echo '[{"name":"lint","bucket":"fail","state":"FAILURE"},{"name":"test","bucket":"pass","state":"SUCCESS"}]' \
  > "$fgh/checks-9.json"
view 10 dddddddddddddddddddddddddddddddddddddddd CONFLICTING DIRTY
echo '[{"name":"test","bucket":"pass","state":"SUCCESS"}]' > "$fgh/checks-10.json"
qstate="$HOME/qstate"
mkdir -p "$qstate"
"$(candidate_python)" -P - "$qstate" <<'PY' || fail "the quiet triage state"
import json
import sys
from pathlib import Path

from fr.triage.model import Facts, Issue, PullRequest

state, repo = Path(sys.argv[1]), "o/quiet"
prs = [PullRequest(repo=repo, number=n, title=f"pr {n}", state="OPEN", is_draft=False,
                   created_at="2026-12-16T10:00:00Z", url=f"https://github.com/{repo}/pull/{n}",
                   head_ref=f"fix/pr-{n}", head_oid=h * 40, author="operator", cross_repo=False)
       for n, h in ((9, "c"), (10, "d"))]
issue = Issue(repo=repo, number=1, title="issue 1", state="open",
              url=f"https://github.com/{repo}/issues/1", author_association="OWNER")
facts = Facts(viewer="operator", schema=3, scope="o--quiet", kind="repo",
              collected_at="2026-12-16T12:00:00+00:00", repos=[repo], issues=[issue], prs=prs,
              config={repo: {"queue": {"ci": "push"}}})
(state / "facts.json").write_text(json.dumps(facts.to_json()), "utf-8")
(state / "judgements.yaml").write_text(
    "schema: 16\ntiers: [{n: 1, title: Now}]\nissues:\n  quiet#1: {tier: 1}\n", "utf-8")
PY
cd "$HOME/quiet" || fail "cd quiet"
run_fr out triage queue add --pr 9 --checkout "o/quiet=$HOME/quiet" --repo o/quiet --dir "$qstate"
[ "$RC" -eq 0 ] || fail "queue add #9: $out"
expect_grep 'added o/quiet#9 as operator' "$out" "queue add adds the red PR"
expect_grep 'note: o/quiet#9 is red at cccccccccccc: lint' "$out" "queue add names the red head and its check"
run_fr out triage queue add --pr 10 --checkout "o/quiet=$HOME/quiet" --repo o/quiet --dir "$qstate"
[ "$RC" -eq 0 ] || fail "queue add #10: $out"
expect_grep 'note: o/quiet#10 is conflicts: ' "$out" "queue add names the conflicting head"
before="$(cat "$qstate/judgements.yaml")"
: > "$fgh/gh.log"
run_fr out triage queue list --repo o/quiet --dir "$qstate"
[ "$RC" -eq 0 ] || fail "queue list: $out"
expect_grep '^queue o/quiet: ' "$out" "queue list names the queue"
states='(unapproved|ready|red at |conflicts: |gated: |waiting: |in train |landed |legacy)'
for n in 9 10; do
  expect_grep "^  operator#$n  $states" "$out" "queue list prints the added, unbuilt PR #$n with one state"
  [ "$(printf '%s\n' "$out" | grep -c "#$n ")" -le 1 ] || fail "PR #$n has two lines: $out"
done
[ ! -s "$fgh/gh.log" ] || fail "queue list asked the forge: $(cat "$fgh/gh.log")"
[ "$(cat "$qstate/judgements.yaml")" = "$before" ] || fail "queue list wrote state"

# G. Trains, the stale-tip rebuild and the waiting list, on the candidate's pure planner.
out="$("$(candidate_python)" -P - <<'PY' 2>&1
from datetime import UTC, datetime

from fr.triage.approval import First
from fr.triage.batch_drive_types import LivePr
from fr.triage.model import Batch, CursorPosition, QueueRecord
from fr.triage.wave_queue import (
    GatedMerged, QueueConfig, QueueSnapshot, SlotCheck, plan_queue, states,
)

now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
done = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
AT, M0, M9 = "2026-12-16T10:00:00Z", "m0" * 20, "m9" * 20
ids = {"a": 101, "b": 102, "c": 103, "g": 104}


def batch(bid: str, wave: int) -> Batch:
    n = ids[bid]
    return Batch.model_validate({"id": bid, "title": bid, "ids": [f"r#{n}"], "wave": wave,
        "events": [{"kind": "dispatch", "at": "2026-12-16T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": f"feat/batch-{bid}"},
                   {"kind": "approval", "at": f"2026-12-16T09:{n - 100:02d}:00Z", "pr": n,
                    "head": f"head-{bid}"}]})


def snap(*events, base=M0, slots=None, bids="abc", gated=(), waves=None):
    waves = waves or {}
    batches = tuple(batch(b, waves.get(b, 1)) for b in bids)
    labels = {"g": ("gate:tester",)}
    live = {b: LivePr(number=ids[b], state="OPEN", draft=False, head=f"head-{b}",
                      checks="green", labels=labels.get(b, ())) for b in bids}
    record = QueueRecord.model_validate({"repo": "o/quiet", "scope": "s-1", "base": M0,
                                         "events": list(events)})
    return QueueSnapshot(
        repo="o/quiet", scope="s-1", config=QueueConfig(depth=2), now=now, batches=batches,
        stages=dict.fromkeys(bids, "pr-open"), live=live, base=base, records=(record,),
        approvals={b: First(pr.head) for b, pr in live.items()},
        cursors={b: (pr.head, done, "read") for b, pr in live.items()},
        slots=slots or {}, gated_merged=gated)


def built(slot, sha, bid, parent):
    return {"kind": "queue_built", "at": AT, "slot": slot, "sha": sha, "entry": {"batch": bid},
            "head": f"head-{bid}", "patch_id": f"pid-{bid}", "base": M0, "parent": parent}


def show(name, plan):
    for a in plan.actions:
        print(f"{name}:", a.kind, ",".join(a.entries), a.base or "-", a.sha or "-")


opened = {"kind": "train_open", "at": AT, "base": M0,
          "members": [{"batch": "a"}, {"batch": "b"}]}
show("close", plan_queue(snap()))
green = {"s1": SlotCheck("green"), "s2": SlotCheck("green")}
land = snap(opened, built(1, "s1", "a", M0), built(2, "s2", "b", "s1"), slots=green)
show("land", plan_queue(land))
ended = [opened, built(1, "s1", "a", M0), built(2, "s2", "b", "s1"),
         {"kind": "queue_land", "at": AT, "main": "s2",
          "entries": [{"batch": "a"}, {"batch": "b"}]},
         {"kind": "train_end", "at": AT, "detail": "landed a, b"}]
show("next", plan_queue(snap(*ended, base="s2", bids="c")))
stale = snap(opened, built(1, "s1", "a", M0), built(2, "s2", "b", "s1"), base=M9,
             slots={"s1": SlotCheck("pending"), "s2": SlotCheck("pending")})
show("stale", plan_queue(stale))
wait = snap(bids="ag", waves={"g": 2}, gated=(GatedMerged(pr=90, wave=1, gates=("tester",)),))
show("wait", plan_queue(wait))
print("wait state:", states(wait)["g"])
PY
)" || fail "the train passes: $out"
expect_grep '^close: queue-train a,b m0m0' "$out" "three ready PRs close a train of the first two"
expect_grep '^close: queue-build a,b m0m0' "$out" "and its two slots are built"
refuse_grep '^close: [a-z-]+ ([a-z,]*,)?c(,| )' "$out" "the third PR is not built meanwhile"
expect_grep '^land: queue-land a,b - s2$' "$out" "a green train lands both PRs in one push"
expect_grep '^land: queue-train-end ' "$out" "and the train ends"
[ "$(printf '%s\n' "$out" | grep -c '^land: ')" -eq 2 ] || fail "a landing built more: $out"
expect_grep '^next: queue-train c s2 ' "$out" "the next pass closes the next train on the landed tip"
expect_grep '^stale: queue-train a,b m9m9' "$out" "a stale train is opened again on the new tip"
expect_grep '^stale: queue-rebuild a,b m9m9' "$out" "and rebuilt there"
expect_grep '^wait: queue-train a ' "$out" "an ungated PR of wave 1 is admitted"
refuse_grep '^wait: [a-z-]+ ([a-z,]*,)?g(,| )' "$out" "a gated PR of a later wave gets no build"
expect_grep '^wait state: waiting: gates of wave 1 \(#90\)$' "$out" "and waits naming the merged PR"

# H. A train makes the release, by the program at the tip of `main`.
rel="$HOME/release-train" && mkdir -p "$rel"
out="$(GH_TOKEN=scenario-secret "$(candidate_python)" -P - "$rel" <<'PY' 2>&1
import subprocess
import sys
from pathlib import Path

from fr.triage.gitseam import Checkout
from fr.triage.model import QueueEntryRef
from fr.triage.queue_exec import EntryInput, ReleaseRun, build, land_push, landings_of
from fr.triage.queue_release import ReleaseInputs

root = Path(sys.argv[1])
PROGRAM = """\
import argparse, json, os, pathlib, subprocess
p = argparse.ArgumentParser(); p.add_argument("--tree"); p.add_argument("--facts")
a = p.parse_args()
prs = [pr["number"] for pr in json.loads(pathlib.Path(a.facts).read_text())["prs"]]
tree = pathlib.Path(a.tree)
token = "token" if os.environ.get("GH_TOKEN") else "no-token"
(tree / "release.txt").write_text("MARK %s %s\\n" % (token, prs))
git = ["git", "-c", "user.name=bot", "-c", "user.email=bot@example.invalid"]
subprocess.run([*git, "add", "-A"], cwd=tree, check=True)
subprocess.run([*git, "commit", "-qm", "release: v1.0.%d" % len(prs)], cwd=tree, check=True)
sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=tree, capture_output=True, text=True,
                     check=True).stdout.strip()
print(json.dumps({"schema": 1, "release": "rc", "version": "1.0.%d" % len(prs), "commit": sha,
                  "message": "release: v1.0.%d" % len(prs)}))
"""


def git(cwd, *args):
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()


origin, seed, clone = root / "origin.git", root / "seed", root / "clone"
git(root, "init", "-q", "--bare", "-b", "main", str(origin))
git(root, "clone", "-q", str(origin), str(seed))
git(seed, "checkout", "-qb", "main")
(seed / "scripts").mkdir()
(seed / "scripts" / "rel.py").write_text(PROGRAM.replace("MARK", "v1"))
git(seed, "add", "-A")
git(seed, "commit", "-qm", "seed")
git(seed, "push", "-q", "origin", "main")
for n, files in ((1, {"scripts/rel.py": PROGRAM.replace("MARK", "v2")}), (2, {"c.txt": "c\n"})):
    git(seed, "checkout", "-qB", f"feat/pr-{n}", "origin/main")
    for rel, text in files.items():
        (seed / rel).write_text(text)
    git(seed, "add", "-A")
    git(seed, "commit", "-qm", f"pr {n}")
    git(seed, "push", "-qf", "origin", f"feat/pr-{n}")
git(root, "clone", "-q", str(origin), str(clone))
checkout = Checkout(clone)


def entry(n):
    head = git(origin, "rev-parse", f"refs/heads/feat/pr-{n}")
    return EntryInput(key=f"b{n}", ref=QueueEntryRef(batch=f"b{n}"), pr=n, title=f"pr {n}",
                      head=head, head_ref=f"feat/pr-{n}")


def inputs(entries):
    return ReleaseInputs(tags={}, last_final=None, since=None, merged=[], earlier={}, fr_sha=None,
                         slot_prs={e.pr: {"number": e.pr, "labels": []} for e in entries})


run = ReleaseRun(program=(sys.executable, "scripts/rel.py"), inputs=inputs)
base = git(origin, "rev-parse", "refs/heads/main")
one, two = build(checkout, base, [entry(1), entry(2)], "merge", None, scope="s-1",
                 slots=(1, 2), scratch=root / "scratch", release=run)
for b in (one, two):
    print(f"slot {b.slot}:", git(origin, "show", f"{b.release.sha}:release.txt"),
          "| pushed", git(origin, "rev-parse", f"refs/heads/fr-queue/s-1/slot-{b.slot}")
          == b.release.sha)
held = git(origin, "show", f"{one.release.sha}:scripts/rel.py")
print("slot 1 holds:", "v2" if '"v2 %s' in held else "v1")
landed = land_push(checkout, default="main", base=base, landings=landings_of([one, two]),
                   method="merge", release=two.release.sha)
main = git(origin, "rev-parse", "refs/heads/main")
print("landed:", landed.outcome, main == two.release.sha,
      git(origin, "rev-list", "--parents", "-1", main).split()[1:] == [two.sha])
git(seed, "fetch", "-q", "origin")
git(seed, "checkout", "-qB", "feat/pr-3", "origin/main")
(seed / "d.txt").write_text("d\n")
git(seed, "add", "-A")
git(seed, "commit", "-qm", "pr 3")
git(seed, "push", "-qf", "origin", "feat/pr-3")
git(clone, "fetch", "-q", "origin")
(three,) = build(checkout, main, [entry(3)], "merge", None, scope="s-1", slots=(1,),
                 scratch=root / "scratch", release=run)
print("next train:", git(origin, "show", f"{three.release.sha}:release.txt"))
PY
)" || fail "the train's release: $out"
expect_grep '^slot 1: v1 no-token \[1\] \| pushed True$' "$out" "slot 1 ends with main's program's release, no token"
expect_grep '^slot 2: v1 no-token \[1, 2\] \| pushed True$' "$out" "slot 2's release covers both PRs"
expect_grep '^slot 1 holds: v2$' "$out" "though slot 1 holds the changed program"
expect_grep '^landed: landed True True$' "$out" "main moves to the last slot's release commit"
expect_grep '^next train: v2 no-token ' "$out" "the next train runs the program that landed"

# I. A red release told from a red PR, a release-only train, and the workflow's check.
out="$("$(candidate_python)" -P - <<'PY' 2>&1
from datetime import UTC, datetime

from fr.triage.approval import First
from fr.triage.batch_drive_types import LivePr
from fr.triage.model import Batch, CursorPosition, QueueRecord
from fr.triage.wave_queue import QueueConfig, QueueSnapshot, SlotCheck, plan_queue

now = datetime(2026, 12, 16, 12, 0, tzinfo=UTC)
done = CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False)
AT, LATER, M0 = "2026-12-16T10:00:00Z", "2026-12-16T10:30:00Z", "m0" * 20
TRAIN = QueueConfig(depth=2, release="train", release_program=("python3", "rel.py"))
REL = {"sha": "r2", "kind": "final", "version": "9.6.0"}


def batch(bid, n):
    return Batch.model_validate({"id": bid, "title": bid, "ids": [f"r#{n}"], "wave": 1,
        "events": [{"kind": "dispatch", "at": "2026-12-16T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": f"feat/batch-{bid}"},
                   {"kind": "approval", "at": f"2026-12-16T09:0{n - 100}:00Z", "pr": n,
                    "head": f"head-{bid}"}]})


def snap(*events, slots=None, ready=True):
    batches = (batch("a", 101), batch("b", 102))
    live = {b.id: LivePr(number=101 + i, state="OPEN", draft=False, head=f"head-{b.id}",
                         checks="green", labels=()) for i, b in enumerate(batches)} if ready else {}
    record = QueueRecord.model_validate({"repo": "o/quiet", "scope": "s-1", "base": M0,
                                         "events": list(events)})
    stage = "pr-open" if ready else "merged"
    return QueueSnapshot(
        repo="o/quiet", scope="s-1", config=TRAIN, now=now, batches=batches,
        stages={"a": stage, "b": stage}, live=live, base=M0, records=(record,),
        approvals={b: First(pr.head) for b, pr in live.items()},
        cursors={b: (pr.head, done, "read") for b, pr in live.items()}, slots=slots or {})


def built(slot, sha, bid, parent=M0, at=AT, **extra):
    return {"kind": "queue_built", "at": at, "slot": slot, "sha": sha, "entry": {"batch": bid},
            "head": f"head-{bid}", "patch_id": f"pid-{bid}", "base": M0, "parent": parent,
            **extra}


def show(name, plan):
    for a in plan.actions:
        print(f"{name}:", a.kind, ",".join(a.entries) or "-", a.sha or "-",
              f"no_release={a.no_release}", f"fault={a.release_fault or '-'}")


opened = {"kind": "train_open", "at": AT, "base": M0,
          "members": [{"batch": "a"}, {"batch": "b"}]}
train = (opened, built(1, "s1", "a", release={**REL, "sha": "r1"}),
         built(2, "s2", "b", parent="s1", release=REL))
show("red", plan_queue(snap(*train, slots={"s1": SlotCheck("green"),
                                           "s2": SlotCheck("red", ("test",))})))
retest = built(2, "s2b", "b", parent="s1", at=LATER, retest_of=REL, retest_checks=["test"])
show("retest", plan_queue(snap(*train, retest, slots={"s1": SlotCheck("green"),
                                                      "s2b": SlotCheck("green")})))
idle = plan_queue(snap(ready=False))
show("idle", idle)
only = {"kind": "release_train", "at": AT, "base": M0, "slot": 1, "release": REL}
show("only", plan_queue(snap(only, ready=False, slots={"r2": SlotCheck("green")})))
PY
)" || fail "the release faults: $out"
expect_grep '^red: queue-build b - no_release=True ' "$out" "a red slot with a release is built again without it"
expect_grep '^retest: queue-land a s1 ' "$out" "green without it: the slots before it land"
expect_grep '^retest: queue-train-end - - no_release=False fault=9.6.0$' "$out" "and the train ends with the release at fault"
refuse_grep '^retest: queue-eject' "$out" "the PR is not handed back"
expect_grep '^idle: queue-release-train - ' "$out" "with no PR ready a release-only train forms"
expect_grep '^only: queue-land - r2 ' "$out" "a green release-only train lands its release commit alone"

chk="$HOME/release-check" && mkdir -p "$chk"
out="$("$(candidate_python)" -P - "$chk" "$here/../../scripts" <<'PY' 2>&1
import os
import shutil
import subprocess
import sys
from pathlib import Path

root, scripts = Path(sys.argv[1]), Path(sys.argv[2]).resolve()
sys.path.insert(0, str(scripts))
import release  # noqa: E402
import release_check  # noqa: E402
import version_surfaces as vs  # noqa: E402
from release_program import BOT_EMAIL, BOT_NAME  # noqa: E402

BOT = ["-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}"]


def git(cwd, *args, bot=False):
    env = dict(os.environ)
    if bot:  # _common.sh names every commit's author; a release commit is the bot's
        for who in ("AUTHOR", "COMMITTER"):
            env[f"GIT_{who}_NAME"], env[f"GIT_{who}_EMAIL"] = BOT_NAME, BOT_EMAIL
    return subprocess.run(["git", *(BOT if bot else []), *args], cwd=cwd, check=True,
                          capture_output=True, text=True, env=env).stdout.strip()


origin, repo = root / "origin.git", root / "clone"
git(root, "init", "-q", "--bare", "-b", "main", str(origin))
git(root, "init", "-q", "-b", "main", str(repo))
git(repo, "remote", "add", "origin", str(origin))
for f in {s.file for s in vs.version_surfaces(scripts.parent)}:
    (repo / f).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(scripts.parent / f, repo / f)
vs.write_version(repo, "4.0.0")
git(repo, "add", "-A")
git(repo, "commit", "-qm", "base")
git(repo, "tag", "-a", "v4.0.0", "-m", "v4.0.0")
git(repo, "checkout", "-q", "--orphan", "fr")
git(repo, "rm", "-rq", "--cached", ".")
git(repo, "commit", "-q", "--allow-empty", "-m", "fr")
git(repo, "push", "-q", "origin", "fr")
git(repo, "checkout", "-q", "-f", "main")
git(repo, "push", "-q", "origin", "main", "--tags")
git(repo, "fetch", "-q", "origin")
(repo / ".changes").mkdir(exist_ok=True)  # a PR: an installable change and its fragment
(repo / ".changes/fix-a.yaml").write_text("bump: patch\nsummary: a fix\n")
(repo / "plugins/super-fr/x.txt").write_text("x\n")
git(repo, "add", "-A")
git(repo, "commit", "-qm", "fix the thing")


def release_commit(version, extra=None):
    vs.write_version(repo, version)
    if extra:
        (repo / extra).write_text("x\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--cleanup=verbatim", "-m",
        f"release: v{version}\n\n- a fix\n\nfr-commit: none\nlast-final: v4.0.0\n"
        "waited: #5 tester",
        bot=True)


calls = []


def gh(args):
    calls.append(args[:2])
    if args[:2] == ["release", "view"]:
        return subprocess.CompletedProcess(args, 1, "", "release not found")
    return subprocess.CompletedProcess(args, 0, "[]", "")


def no_suite(*a, **k):
    raise AssertionError("the check ran a suite")


cmds = release.Commands(gh=gh, test=no_suite, shard=no_suite, collect=no_suite)
release_commit("4.0.1-rc.1")
print("tagged:", release_check.check(repo, cmds),
      git(origin, "rev-parse", "v4.0.1-rc.1^{commit}") == git(repo, "rev-parse", "HEAD"),
      ["release", "create"] in calls)
release_commit("4.0.1-rc.2", extra="evil.txt")
calls.clear()
print("refused:", release_check.check(repo, cmds), "v4.0.1-rc.2" in git(repo, "tag"),
      ["issue", "create"] in calls)
PY
)" || fail "the release check: $out"
expect_grep '^tagged: 0 True True$' "$out" "the check tags a release tip with no suite run"
expect_grep '^refused: 1 False True$' "$out" "a tip that changes more is refused in one issue"

echo "ok: queue-trains"
