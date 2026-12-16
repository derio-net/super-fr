#!/usr/bin/env bash
# Rows devops-gate-split and ops-post-owed (spec 2026-12-09-gates-and-queue R29c-R29g), on the
# installed candidate `fr`: the DevOps stage is two units, `--gate ops-pre` and `--gate
# ops-post[@<env>]`; a PR that `gate:ops-pre` holds is not admitted to the queue until its pass
# is settled, and a landed PR's open post-merge ops hold no later landing (no barrier); the
# post-merge unit keeps landing order, and `--before` needs `--why`. Credential free and forge
# free: the queue and the order are driven through the candidate's own engine.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

work="$(mktemp -d)"
export HOME="$work/home"
mkdir -p "$HOME"
py="$(candidate_python)"

# --- the two units on the command line ------------------------------------------------
run_fr out --version
require_exit 0 "$out"
run_fr out ops gate --help
require_exit 0 "$out"
expect_grep '--gate' "$out" "fr ops gate takes --gate"
expect_grep '--before' "$out" "fr ops gate takes --before"
expect_grep 'ops-pre' "$out" "--gate names the pre-merge unit"

run_fr out ops gate --run r --gate ops-post@prod --before 10
require_exit 2 "$out"
expect_grep 'needs --why' "$out" "--before without --why is refused"

# --- the queue: held until the pass is settled; no barrier after the merge ----------------
"$py" - <<'PY' || fail "the queue does not read the two gates as R29c and R29g say"
from datetime import UTC, datetime

from fr.triage.approval import Approved
from fr.triage.batch import QueueEntry
from fr.triage.batch_drive import LivePr, Snapshot, drive_pass
from fr.triage.model import Batch, CursorPosition, PullRequest
from fr.triage.wave_queue import QueueConfig


def view(labels, released=frozenset()):
    batch = Batch.model_validate({
        "id": "b1", "title": "b1", "ids": ["super-fr#1"], "wave": 1,
        "events": [{"kind": "dispatch", "at": "2026-11-20T09:00:00Z", "runner": "fake",
                    "handle": "h", "branch": "feat/batch-b1"}],
    })
    pr = PullRequest(repo="o/r", number=1001, title="t", state="OPEN", is_draft=False,
                     merged_at=None, created_at="2026-11-20T09:30:00+00:00", url="u",
                     head_ref="feat/batch-b1", head_oid="h1", labels=list(labels))
    snap = Snapshot(
        batches=(batch,), stages={"b1": "pr-open"}, queue=(QueueEntry(batch, pr),),
        live={"b1": LivePr(number=1001, state="OPEN", draft=False, head="h1", labels=labels)},
        repos={"b1": "o/r"}, now=datetime(2026, 11, 20, 12, tzinfo=UTC),
        approvals={"b1": Approved("h1")}, wave_queues={"o/r": QueueConfig()},
        cursors={"b1": ("h1", CursorPosition(run="r", step="deliver", kind="deliver-done"),
                        "read")},
        queue_released=released,
    )
    plan = drive_pass(snap)
    opened = [a.kind for q in plan.queues for a in q.actions if a.kind == "queue-open"]
    return opened, [a.detail for a in plan.actions if a.kind == "held"]


held = ("approved-fr", "gate:ops-pre")
opened, why = view(held)
assert opened == [] and any("gate:ops-pre" in w for w in why), why
opened, why = view((*held, "gate:ops-pre-passed"))
assert opened == [], "a pass label the driver has not settled admits nothing"
opened, why = view((*held, "gate:ops-pre-passed"), released=frozenset({"b1"}))
assert opened == ["queue-open"], why
opened, why = view(("approved-fr", "gate:ops-post@prod"))
assert opened == ["queue-open"], "ops-post holds no merge and no barrier"

from fr.triage.wave_queue import EntryState
assert "barrier" not in str(EntryState)
PY

# --- landing order: the earlier PR's open ops-post holds the later one ------------------
"$py" - <<'PY' || fail "the post-merge unit does not keep landing order"
from fr.ops.order import earlier_open


class Forge:
    def list_label_names(self, repo, prefix):
        return ["gate:ops-post@prod", "gate:ops-post@prod-passed", "gate:ops-pre"]

    def list_merged_prs_by_label(self, repo, label, limit):
        return [{"number": 10, "labels": [{"name": "gate:ops-post@prod"}]},
                {"number": 9, "labels": ["gate:ops-post@prod", "gate:ops-post@prod-passed"]}]


log = ["feat: c (#11)", "Merge pull request #10 from o/x", "fix: a (#9)"]
assert earlier_open("o/r", 11, "ops-post@prod", forge=Forge(), git=lambda: log) == [
    (10, ("ops-post@prod",))
]
assert earlier_open("o/r", 11, "ops-post@staging", forge=Forge(), git=lambda: log) == []

from fr.verification.gate_passes import OrderSkip, appended, parse

out = appended(None, OrderSkip(gate="ops-post@prod", before=10, why="hotfix first",
                               at="2026-12-16T00:00:00Z"))
found = parse(out)
assert found.schema_version == 2 and found.skips[0].before == 10 and not found.passes
PY

echo "ok: ops-gate-split"
