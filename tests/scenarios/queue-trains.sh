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
done = CursorPosition(run="r", step="deliver", kind="deliver-done")


def batch(bid: str, wave: int, n: int) -> Batch:
    return Batch.model_validate({"id": bid, "title": bid, "ids": [f"r#{n}"], "wave": wave,
        "events": [{"kind": "dispatch", "at": "2026-12-16T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": f"feat/batch-{bid}"}]})


batches = (batch("w1", 1, 1), batch("w2", 2, 2), batch("p", 1, 3))
repos = {"w1": "o/quiet", "w2": "o/quiet", "p": "o/plain"}
live = {b: LivePr(number=n, state="OPEN", draft=False, head=f"head-{b}", checks="green")
        for b, n in (("w1", 101), ("w2", 102))}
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
done = CursorPosition(run="r", step="deliver", kind="deliver-done")


def batch(bid: str, n: int) -> Batch:
    return Batch.model_validate({"id": bid, "title": bid, "ids": [f"r#{n}"], "wave": 1,
        "events": [{"kind": "dispatch", "at": "2026-12-16T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": f"feat/batch-{bid}"}]})


live = {"ok": LivePr(number=201, state="OPEN", draft=False, head="a" * 40, checks="green"),
        "red": LivePr(number=202, state="OPEN", draft=False, head="b" * 40, checks="failing",
                      failing=("lint", "test"))}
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

echo "ok: queue-trains"
