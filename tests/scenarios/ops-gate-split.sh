#!/usr/bin/env bash
# Rows devops-gate-split and ops-post-owed (spec 2026-12-09-gates-and-queue R29c-R29g), on the
# installed candidate `fr`: the DevOps stage is two units, `--gate ops-pre` and `--gate
# ops-post[@<env>]`; a PR that `gate:ops-pre` holds is not admitted to the queue until its pass
# is settled, and a landed PR's open post-merge ops hold no later landing (no barrier); the
# post-merge unit keeps landing order, and `--before` needs `--why`. Credential free and forge
# free: the queue and the order are driven through the candidate's own engine.
#
# Then the walk (finding 94e8da04ce0a), through `fr ops gate` itself: a quiet repo, two
# clones with separate homes (so the second has no host state of the first), and a fake forge
# in a small driver that runs the candidate's python, as fr-ops-gate-stage.sh does. Clone A
# runs `--gate ops-pre`: the plan has no pre-merge op but the PR carries `gate:ops-pre`, so
# stage 2 passes it (review p3-r8), adding the label and its marker. The fake queue lands the
# PR after PR #4, which still holds `gate:ops-post`. Clone B runs `--gate ops-post`: refused
# while the pass label's last adder lacks write access; refused, naming PR #4, by the landing
# order; then `--before 4 --why` records the skip in the feature's
# `after-merge/gate-passes.yaml` on the `fr` branch and runs stages 3 to 6. No ops run (a
# quiet `fr ops apply` needs a protected fr-config, which a file:// origin cannot have).
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

work="$(mktemp -d)"
export HOME="$work/home" XDG_STATE_HOME="$work/xdg/state" XDG_CACHE_HOME="$work/xdg/cache"
export XDG_CONFIG_HOME="$work/xdg/config" XDG_DATA_HOME="$work/xdg/data"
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
        cursors={"b1": ("h1", CursorPosition(run="r", step="deliver", kind="deliver-done", pre_ops=False),
                        "read")},
        queue_released=released,
        # gates-and-queue R28, R30: a queue only off `repo`, built at once on its read base
        placements={"o/r": "quiet"}, scope_id="s-1", bases={"o/r": "m" * 40},
    )
    plan = drive_pass(snap)
    opened = [a.kind for q in plan.queues for a in q.actions if a.kind == "queue-build"]
    return opened, [a.detail for a in plan.actions if a.kind == "held"]


held = ("approved-fr", "gate:ops-pre")
opened, why = view(held)
assert opened == [] and any("gate:ops-pre" in w for w in why), why
opened, why = view((*held, "gate:ops-pre-passed"))
assert opened == [], "a pass label the driver has not settled admits nothing"
opened, why = view((*held, "gate:ops-pre-passed"), released=frozenset({"b1"}))
assert opened == ["queue-build"], why
opened, why = view(("approved-fr", "gate:ops-post@prod"))
assert opened == ["queue-build"], "ops-post holds no merge and no barrier"

from fr.triage.wave_queue import STATE_KINDS
assert "barrier" not in STATE_KINDS
PY

# --- landing order: the earlier PR's open ops-post holds the later one ------------------
"$py" - <<'PY' || fail "the post-merge unit does not keep landing order"
from fr.ops.order import OrderWindow, earlier_open


class Forge:
    def list_label_names(self, repo, prefix):
        return ["gate:ops-post@prod", "gate:ops-post@prod-passed", "gate:ops-pre"]

    def list_merged_prs_by_label(self, repo, label, limit, *, by_update=False):
        return [{"number": 10, "labels": [{"name": "gate:ops-post@prod"}]},
                {"number": 9, "labels": ["gate:ops-post@prod", "gate:ops-post@prod-passed"],
                 "mergedAt": "2026-12-01T00:00:00Z"}]


log = ["feat: c (#11)", "Merge pull request #10 from o/x", "fix: a (#9)"]
final = lambda: OrderWindow("2026-12-10T00:00:00Z")  # #9 merged before it: its pass stands
assert earlier_open("o/r", 11, "ops-post@prod", forge=Forge(), git=lambda: log, window=final) == [
    (10, ("ops-post@prod",))
]
assert earlier_open("o/r", 11, "ops-post@staging", forge=Forge(), git=lambda: log, window=final) == []

from fr.verification.gate_passes import OrderSkip, appended, parse

out = appended(None, OrderSkip(gate="ops-post@prod", before=10, why="hotfix first",
                               at="2026-12-16T00:00:00Z"))
found = parse(out)
assert found.schema_version == 2 and found.skips[0].before == 10 and not found.passes
PY

# === the walk: two clones under quiet, the CLI's own units ===============================
export FR_ISOLATION_TARGET=worktree FR_OPS_GATE_DIR="$work/gate-a"
ORIGIN="$work/derio-net/fixture.git"
git init -q --bare -b main "$ORIGIN" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "file://localhost$ORIGIN"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed"
echo earlier > earlier.txt
git add -A && git commit -qm "feat: an earlier feature (#4)" || fail "the earlier PR's landing"
git push -q -u origin main || fail "push main"
git remote set-head origin main >/dev/null || fail "origin/HEAD"
base="$PWD"
repo="$(basename "$(git rev-parse --show-toplevel)")"
run_fr out settings init --quiet
require_exit 0 "$out"

run_fr out isolation up --branch feat/x
require_exit 0 "$out"
wt="$HOME/.cache/fr/worktrees/$repo/feat__x"
frwt="$HOME/.cache/fr/worktrees/$repo/fr"
[ -d "$wt" ] && [ -d "$frwt" ] || fail "no feature or fr worktree: $out"
cd "$wt" || fail "cd $wt"
run_fr out plan create --slug p --target-repo derio-net/fixture
require_exit 0 "$out"
month="$(date -u +%Y-%m)" run="$(date -u +%Y-%m)-x"
feature="$frwt/features/$month/x"
cat > "$feature/spec.md" <<'MD'
# Fixture

## Verification

strategy: none
gate: developer

## Test Plan

- [ops-post] walk the stage
MD
"$py" - "$feature" "$run" <<PY || fail "could not write the run cursor"
import sys
from pathlib import Path
from fr.run.model import RunState, StepRecord, dump_run_state
cursor = Path(sys.argv[1]) / "runs" / "x" / "run.yaml"
cursor.parent.mkdir(parents=True, exist_ok=True)
cursor.write_text(dump_run_state(RunState(
    run=sys.argv[2], workflow="fr-goal@1", branch="feat/x",
    started="2026-12-01T00:00:00+00:00", cursor="deliver",
    steps={
        "brainstorm": StepRecord(state="done", emitted={"spec": "spec.md"}),
        "plan": StepRecord(state="done", emitted={"plan": "plans/p"}),
        "deliver": StepRecord(state="done", emitted={"pr": "https://github.com/derio-net/fixture/pull/5"}),
    })))
PY
git -C "$frwt" add -A && git -C "$frwt" commit -qm "chore(fr): x's spec, plan and run" \
  && git -C "$frwt" push -q origin fr || fail "push the feature's artifacts"
echo x > x.txt
git add -A && git commit -qm "feat: x (#5)" && git push -q -u origin feat/x || fail "push feat/x"
HEAD_SHA="$(git rev-parse HEAD)"
cd "$base" || fail "cd $base"

cat > "$work/drive.py" <<'PY'
import json, os, subprocess, sys
from pathlib import Path

from typer.testing import CliRunner

from fr.cli import app
from fr.commands import gate_cmd, ops_gate_cmd
from fr.gh import GhError
from fr.triage import gitseam

work = Path(os.environ["WORK"])
state_file = work / "forge.json"
st = json.loads(state_file.read_text())
answers = [a for a in os.environ.get("ANSWERS", "").split("|") if a]
ACTOR = os.environ.get("ACTOR", "operator")


def save():
    state_file.write_text(json.dumps(st))


class Forge:
    def _pr(self, n):
        return st["prs"][str(n)]

    def pr_view(self, repo, n):
        p = self._pr(n)
        return {**p, "draft": False, "mergeable": "MERGEABLE", "title": "t", "body": "b"}

    def default_branch(self, *, cwd, run=None):
        return "main"

    def pr_required_checks(self, repo, n):
        return [{"name": "ci", "bucket": "pass"}]

    def pr_checks(self, repo, n):
        return [{"name": "ci", "bucket": "pass"}]

    def pr_for_branch(self, branch, cwd=None, run=None):
        p = self._pr(5)
        return {"state": p["state"], "url": "u", "mergedAt": "2026-12-16T12:00:00Z"}

    def viewer_login(self):
        return ACTOR

    def read_file_at_ref(self, repo, path, ref):  # no .fr/triage.yaml: no pr_authors
        raise GhError("HTTP 404: Not Found")

    def read_file(self, repo, path):  # no .fr/settings.yaml: the defaults
        raise RuntimeError("HTTP 404: Not Found")

    def label_events(self, repo, n):
        return list(self._pr(n).get("events", []))

    def repo_permission(self, repo, login):
        return st["perms"].get(login, "read")

    def edit_pr_labels(self, repo, n, *, add, remove):
        p = self._pr(n)
        p["labels"] = sorted((set(p["labels"]) | set(add)) - set(remove))
        for name in add:
            p.setdefault("events", []).append({"event": "labeled", "label": name,
                                               "actor": ACTOR, "created_at": "2026-12-16T10:00:00Z"})
        save()

    def ensure_labels(self, repo, labels):
        pass

    def list_issue_comments(self, repo, n):
        return list(self._pr(n).get("comments", []))

    def edit_issue_comment(self, repo, comment_id, body):
        for c in self._pr(5).get("comments", []):
            if c["id"] == comment_id:
                c["body"] = body
        save()

    def comment_pr(self, repo, n, body):
        print(f"FAKE-FORGE comment #{n}: {body.splitlines()[0]}")
        comments = self._pr(n).setdefault("comments", [])
        comments.append({"association": "OWNER", "author": ACTOR, "id": len(comments) + 1,
                         "body": body, "created_at": "2026-12-16T10:00:00Z"})
        save()

    def list_issues(self, repo, state, limit, fields=None, labels=None):
        return []

    def list_label_names(self, repo, prefix):
        return sorted({n for p in st["prs"].values() for n in p["labels"] if n.startswith(prefix)})

    def list_merged_prs_by_label(self, repo, label, limit, *, by_update=False):
        return [{"number": int(k), "labels": list(p["labels"])}
                for k, p in st["prs"].items() if p["state"] == "MERGED" and label in p["labels"]]


class Prompt:
    def confirm(self, text):
        print(f"PROMPT {text.splitlines()[0]}")
        return (answers.pop(0) if answers else "y") == "y"

    def ask(self, text):
        print(f"ASK {text.splitlines()[0]}")
        return answers.pop(0) if answers else ""


def in_process(args, cwd, *, terminal=False):
    if args[:2] == ["isolation", "exec"]:
        done = subprocess.run(["fr", *args], cwd=cwd, stdout=subprocess.PIPE, text=True)
        return done.returncode, done.stdout
    here = os.getcwd()
    os.chdir(cwd)
    try:  # `fr ops trust` is the operator's own grant at the terminal: answered yes
        result = CliRunner().invoke(app, list(args), input="y\n" if terminal else None)
    finally:
        os.chdir(here)
    sys.stdout.write(result.output)
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    return result.exit_code, result.stdout


forge = Forge()
ops_gate_cmd._interactive = lambda: True
ops_gate_cmd._forge = lambda url: forge
gate_cmd.client_for_target = lambda *a: forge  # stage 6's `fr gate pass`
ops_gate_cmd._prompt = lambda: Prompt()
ops_gate_cmd._profile = lambda root, named: "ops"
ops_gate_cmd._ops_profiles = lambda root: {"ops": {"purpose": "operate", "ops": True}}
from fr.commands import ops_cmd  # noqa: E402

ops_cmd._interactive = lambda: True
import fr.isolation.local as isolation_local  # noqa: E402

isolation_local.client_for = lambda cwd: forge
gitseam.run_this_fr = in_process
result = CliRunner().invoke(app, ["ops", "gate", *sys.argv[1:]])
print(result.output)
if result.exception and not isinstance(result.exception, SystemExit):
    raise result.exception
sys.exit(result.exit_code)
PY
cat > "$work/forge.json" <<JSON
{"perms": {"operator": "admin", "drive-by": "read"},
 "prs": {"4": {"state": "MERGED", "head_oid": "$(git rev-parse HEAD)", "head_ref": "feat/earlier",
               "base_ref": "main", "labels": ["gate:ops-post"]},
         "5": {"state": "OPEN", "head_oid": "$HEAD_SHA", "head_ref": "feat/x", "base_ref": "main",
               "labels": ["gate:ops-pre", "gate:ops-post"]}}}
JSON
export WORK="$work" ORIGIN
gate() { local __out; __out="$(unset CI; ANSWERS="${ANSWERS:-}" "$py" "$work/drive.py" "$@" 2>&1)"; RC=$?; OUT="$__out"; }

# --- clone A: the pre-merge unit passes the held ops-pre with nothing to run (p3-r8) --------
ANSWERS="y|y|y" gate --run "$run" --yes --gate ops-pre
require_exit 0 "$OUT"
expect_grep 'gate:ops-pre is on the PR: the pass has nothing to run' "$OUT" \
  "a held ops-pre with no pre-merge op is passed"
expect_grep 'ops-pre passed; the merge queue lands PR #5' "$OUT" "the pre-merge unit says what is next"
refuse_grep 'stage 3 \(' "$OUT" "the pre-merge unit ran a post-merge stage"
grep -q '"gate:ops-pre-passed"' "$work/forge.json" || fail "no pass label: $OUT"
grep -q 'fr:gate-pass ops-pre head=' "$work/forge.json" || fail "no pass marker: $OUT"

# --- the fake queue lands PR #5 after PR #4 ----------------------------------------------
git --git-dir "$ORIGIN" update-ref refs/heads/main "$HEAD_SHA" || fail "land #5"
"$py" - "$work/forge.json" <<'PY' || fail "mark #5 merged"
import json, sys
d = json.load(open(sys.argv[1])); d["prs"]["5"]["state"] = "MERGED"
json.dump(d, open(sys.argv[1], "w"))
PY

# --- clone B: a second clone and home, so no host state of clone A -------------------------
export HOME="$work/home-b" FR_OPS_GATE_DIR="$work/gate-b"
mkdir -p "$HOME"
git clone -q "file://localhost$ORIGIN" "$work/b" || fail "clone B"
cd "$work/b" || fail "cd clone B"
git remote set-head origin main >/dev/null || fail "clone B's origin/HEAD"

# the pass label's last adder lacks write access: the pass does not count
"$py" - "$work/forge.json" <<'PY' || fail "re-add the pass label as drive-by"
import json, sys
d = json.load(open(sys.argv[1]))
d["prs"]["5"]["events"].append({"event": "labeled", "label": "gate:ops-pre-passed",
                               "actor": "drive-by", "created_at": "2026-12-16T11:00:00Z"})
json.dump(d, open(sys.argv[1], "w"))
PY
gate --run "$run" --yes --gate ops-post
require_exit 2 "$OUT"
expect_grep "ops-pre pass does not count" "$OUT" "a pass label from a read-only account is refused"
expect_grep "drive-by" "$OUT" "the refusal names the adder"
"$py" - "$work/forge.json" <<'PY' || fail "the operator adds the pass label again"
import json, sys
d = json.load(open(sys.argv[1]))
d["prs"]["5"]["events"].append({"event": "labeled", "label": "gate:ops-pre-passed",
                               "actor": "operator", "created_at": "2026-12-16T11:30:00Z"})
json.dump(d, open(sys.argv[1], "w"))
PY

# the landing order: PR #4 landed first and still holds gate:ops-post
gate --run "$run" --yes --gate ops-post
require_exit 2 "$OUT"
expect_grep 'waits for the post-merge ops of PRs that landed earlier: PR #4' "$OUT" \
  "the landing order refuses, naming the earlier PR"
expect_grep -- '--before 4 --why' "$OUT" "the refusal names the skip"

# go ahead of PR #4, recorded on the fr branch, then stages 4 to 6
ANSWERS="ran walked it|y|y" gate --run "$run" --yes --gate ops-post --before 4 --why "hotfix first"
require_exit 0 "$OUT"
expect_grep 'recorded: ops-post goes ahead of PR #4 \(hotfix first\)' "$OUT" "the skip is recorded"
expect_grep 'stage 6 \(gate pass\): done' "$OUT" "the post-merge unit passes ops-post"
git fetch -q origin fr || fail "fetch fr"
skips="$(git show "origin/fr:features/$month/x/after-merge/gate-passes.yaml" 2>&1)" \
  || fail "no after-merge gate-passes.yaml on fr: $skips"
expect_grep 'kind: order-skip' "$skips" "the skip is on the fr branch"
expect_grep 'before: 4' "$skips" "the skip names PR #4"
expect_grep 'hotfix first' "$skips" "the skip keeps its reason"
grep -q '"gate:ops-post-passed"' "$work/forge.json" || fail "gate:ops-post was not passed"

echo "ok: ops-gate-split"
