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
#   C. the verbs the queue replaced say what replaces them, and write nothing.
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
echo "ok: queue-trains"
