#!/usr/bin/env bash
# Rows late-ops-published, op-closes-with-its-row and op-proof-bound-to-build (spec
# 2026-12-batch-premerge-ops-coverage R10-R22), on the installed candidate `fr`.
#
# Part one, under quiet: a run delivered with its `prerelease` row left out by a reason. The
# agent then writes the op that walks it and runs `fr ops publish`: the PR gets `gate:ops-pre`
# and a new marker, and the queue holds it. `fr ops gate --gate ops-pre` asks for the proof; the
# printed `fr ops prove` closes the op and walks the row in one commit, and the unit passes. A
# corrected op, published, takes the pass off. A code commit on the PR asks for the proof
# again; a clean merge of the default branch into the PR does not.
#
# Part two, under repo: an op added by a commit on the PR moves its head. The ops workspace is
# cut again as printed, and the proof made before still counts, because the product code did
# not change.
#
# Credential free and forge free: the real `fr` commands run in this process over real clones,
# workspaces and commits (`fr isolation up`, git, the artifact branch), through a small driver
# in the candidate's python, as ops-gate-split.sh does. Only the forge (the PR, its labels,
# comments and checks, and the rules that protect `fr-config`) and the operator's terminal
# are fakes. `fr isolation exec ... -- fr ops ...` runs that `fr` in the ops workspace with
# the environment an ops container has (`FR_PROFILE` and container evidence), and the
# delivery's labels and marker are written by the candidate's own `sync_exit_labels`: no
# delivery runs here. The queue's hold is read by the candidate's own predicate.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
export HOME="$work/home" XDG_STATE_HOME="$work/xdg/state" XDG_CACHE_HOME="$work/xdg/cache"
export XDG_CONFIG_HOME="$work/xdg/config" XDG_DATA_HOME="$work/xdg/data"
export FR_ISOLATION_TARGET=worktree FR_OPS_GATE_DIR="$work/gate" FR_OPS_TRUST_DIR="$work/trust"
unset FR_HARNESS CLAUDE_CODE_SESSION_ID OPENCODE_SESSION_ID FR_OPENCODE_DB
mkdir -p "$HOME"
py="$(candidate_python)"
export RULES="$here/../fixtures/github_rest/rules/pull-request-approved-dismiss-stale.json"
PROFILES='profiles:
  ops: {purpose: operate, ops: true}
'

# config_put <name> <text>: `.fr/<name>` on origin/fr-config (plumbing, as quiet_config does).
config_put() {
  git fetch -q origin fr-config || fail "fetch fr-config"
  local blob dot root commit
  blob="$(printf '%s' "$2" | git hash-object -w --stdin)" || fail "the config blob"
  dot="$( { git ls-tree origin/fr-config:.fr | grep -v $'\t'"$1"'$';
            printf '100644 blob %s\t%s\n' "$blob" "$1"; } | git mktree)" || fail ".fr tree"
  root="$( { git ls-tree origin/fr-config | grep -v $'\t.fr$';
             printf '040000 tree %s\t.fr\n' "$dot"; } | git mktree)" || fail "the root tree"
  commit="$(git commit-tree "$root" -p origin/fr-config -m "config: $1")" || fail "commit"
  git push -q origin "$commit:refs/heads/fr-config" && git fetch -q origin fr-config \
    || fail "push $1 to fr-config"
}

# === part one: quiet ======================================================================
ORIGIN="$work/derio-net/fixture.git"
git init -q --bare -b main "$ORIGIN" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "file://localhost$ORIGIN"
echo seed > README.md
git add -A && git commit -qm seed && git push -q -u origin main || fail "seed main"
git remote set-head origin main >/dev/null || fail "origin/HEAD"
primary="$PWD"
repo="$(basename "$(git rev-parse --show-toplevel)")"
quiet_clone
config_put profiles.yaml "$PROFILES"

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

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A worker adopts its checkout. |

## Verification

strategy: candidate
- live: prerelease — only a real session shows it; the operator walks it from a pre-release

## Test Plan

Nothing to walk: the row is walked before the merge, through its op.
MD
cat > "$feature/acceptance.yaml" <<YAML
schema_version: 2
feature: $run
repo: derio-net/fixture
rows:
  - id: live
    capability: Workers
    acceptance: A worker adopts its checkout in a real session.
    origin:
    - spec:$run#R1
    status: walk-owed
    verify: prerelease
YAML
printf "fr_version: '>=6.0.0rc3,<99.0.0'\n" >> "$feature/plans/p/_meta.yaml"
cat > "$feature/plans/p/ops.yaml" <<'YAML'
schema_version: 4
rows_without_op:
  live: walked after the release, by hand
YAML
"$py" - "$feature" "$run" <<'PY' || fail "could not write the run cursor"
import sys
from pathlib import Path
from fr.run.model import RunState, StepRecord, dump_run_state
cursor = Path(sys.argv[1]) / "runs" / "x" / "run.yaml"
cursor.parent.mkdir(parents=True, exist_ok=True)
cursor.write_text(dump_run_state(RunState(
    run=sys.argv[2], workflow="fr-goal@2", branch="feat/x",
    started="2026-12-01T00:00:00+00:00", cursor="deliver",
    steps={
        "brainstorm": StepRecord(state="done", emitted={"spec": "spec.md"}),
        "plan": StepRecord(state="done", emitted={"plan": "plans/p"}),
        "deliver": StepRecord(state="done",
                              emitted={"pr": "https://github.com/derio-net/fixture/pull/5"}),
    })))
PY
git -C "$frwt" add -A && git -C "$frwt" commit -qm "chore(fr): x's spec, plan and run" \
  && git -C "$frwt" push -q origin fr || fail "push the feature's artifacts"
echo x > x.txt
git add -A && git commit -qm "feat: x" && git push -q -u origin feat/x || fail "push feat/x"
cd "$primary" || fail "cd $primary"

cat > "$work/drive.py" <<'PY'
"""The driver: the candidate's `fr` in this process, over the real clones, with a fake forge
and an operator who answers yes. `step(...)` runs one CLI call and prints what it said."""
import json, os, re, shlex, subprocess, sys
from pathlib import Path

from typer.testing import CliRunner

from fr.cli import app
from fr.commands import gate_cmd, ops_cmd, ops_gate_cmd
from fr.config import protection
from fr.triage import gitseam

OPS_ENV = {"FR_PROFILE": "ops", "KUBERNETES_SERVICE_HOST": "1"}
URL = "https://github.com/derio-net/fixture/pull/5"


class Forge:
    def __init__(self, head, branch="feat/x"):
        self.pr = {"state": "OPEN", "head_oid": head, "head_ref": branch, "base_ref": "main",
                   "labels": [], "comments": [], "events": []}
        self.calls = []

    def pr_view(self, repo, n):
        return {**self.pr, "draft": False, "mergeable": "MERGEABLE", "title": "t", "body": "b"}

    def default_branch(self, *, cwd, run=None):
        return "main"

    def pr_required_checks(self, repo, n):
        return [{"name": "ci", "bucket": "pass"}]

    pr_checks = pr_required_checks

    def viewer_login(self):
        return "operator"

    def read_file_at_ref(self, repo, path, ref):
        from fr.gh import GhError
        raise GhError("HTTP 404: Not Found")

    def read_file(self, repo, path):
        raise FileNotFoundError("HTTP 404: Not Found")

    def label_events(self, repo, n):
        return list(self.pr["events"])

    def repo_permission(self, repo, login):
        return "admin" if login == "operator" else "read"

    def edit_pr_labels(self, repo, n, *, add, remove):
        self.calls.append(("labels", sorted(add), sorted(remove)))
        on = set(self.pr["labels"])
        self.pr["labels"] = sorted((on | set(add)) - set(remove))
        self.pr["events"] += [{"event": "labeled", "label": x, "actor": "operator",
                               "created_at": "2026-12-16T10:00:00Z"} for x in sorted(set(add) - on)]

    def ensure_labels(self, repo, labels):  # writes each label's definition on the repo
        self.calls.append(("ensure_labels", [x.name for x in labels]))

    def list_issue_comments(self, repo, n):
        return [dict(c) for c in self.pr["comments"]]

    def edit_issue_comment(self, repo, comment_id, body):
        self.calls.append(("edit_comment", body.splitlines()[0]))
        for c in self.pr["comments"]:
            if c["id"] == comment_id:
                c["body"] = body

    def comment_pr(self, repo, n, body):
        self.calls.append(("comment", body.splitlines()[0]))
        self.pr["comments"].append({"association": "OWNER", "author": "operator",
                                    "id": len(self.pr["comments"]) + 1, "body": body})

    def list_issues(self, repo, state, limit, fields=None, labels=None):
        return []

    def list_label_names(self, repo, prefix):
        return [n for n in self.pr["labels"] if n.startswith(prefix)]

    def list_merged_prs_by_label(self, repo, label, limit, *, by_update=False):
        return []

    def branch_rules(self, repo, branch):  # fr-config: a pull request with an approval
        return json.loads(Path(os.environ["RULES"]).read_text())


class Prompt:
    def has_terminal(self):
        return True

    def confirm(self, text):
        return True

    def ask(self, text):
        return ""


def invoke(cwd, *args, env=None, terminal=False):
    here = os.getcwd()
    os.chdir(cwd)
    protection.forget()
    try:
        return CliRunner().invoke(app, list(args), env=env, input="y\n" if terminal else None)
    finally:
        os.chdir(here)


def in_process(args, cwd, *, terminal=False):
    """`run_this_fr`: the same command here; `isolation exec ... -- fr ...` in the workspace,
    with an ops container's environment."""
    args, env = list(args), None
    if args[:2] == ["isolation", "exec"]:
        from fr.isolation.types import load_state
        state = load_state(Path(args[args.index("--repo") + 1]), args[args.index("--branch") + 1])
        args, cwd, env = args[args.index("--") + 2:], Path(state.worktree), OPS_ENV
    done = invoke(cwd, *args, env=env, terminal=terminal)
    if done.exception is not None and not isinstance(done.exception, SystemExit):
        raise done.exception
    sys.stderr.write(done.stderr)
    return done.exit_code, done.stdout


def wire(forge, repo):
    ops_gate_cmd._interactive = lambda: True
    ops_gate_cmd._forge = lambda root: forge
    ops_gate_cmd._prompt = Prompt
    ops_cmd._interactive = lambda: True
    ops_cmd._prompt = Prompt
    ops_cmd._publish_forge = lambda root: forge
    gate_cmd.client_for_target = lambda *a: forge
    gitseam.run_this_fr = in_process
    protection._origin_slug = lambda root: repo
    protection._default_client = lambda space: forge
    import typer
    typer.confirm = lambda *a, **k: True


def step(name, cwd, *args):
    """One CLI call, its output printed under *name*; (exit code, output)."""
    done = invoke(cwd, *args)
    if done.exception is not None and not isinstance(done.exception, SystemExit):
        raise done.exception
    out = done.output
    print(f"--- {name} (exit {done.exit_code})\n{out}")
    return done.exit_code, out


def git(cwd, *args):
    return subprocess.run(["git", "-C", str(cwd), *args], check=True, capture_output=True,
                          text=True).stdout.strip()


def printed(out, pattern):
    """The one command *out* prints that matches *pattern*, as argv without its `fr`."""
    (found,) = set(re.findall(pattern, out))
    return shlex.split(found)[1:]


def held(forge):
    from fr.labels import pre_merge_held
    return sorted(pre_merge_held(forge.pr["labels"]))


def released(forge):
    """The head the latest ops-pre pass marker names."""
    from fr.verification.lifecycle import parse_release
    found = [r for c in forge.pr["comments"] if (r := parse_release(c["body"])) is not None]
    return found[-1].head


def marker(forge, run):
    from fr.verification.lifecycle import parse_owed
    (found,) = [o for c in forge.pr["comments"] if (o := parse_owed(c["body"])) and o.run == run]
    return found
PY

cat > "$work/quiet.py" <<'PY'
import os, re, sys
from pathlib import Path

sys.path.insert(0, os.environ["WORK"])
import yaml
from drive import Forge, git, held, in_process, marker, printed, released, step, wire

primary, ws, frwt, feature = (Path(a) for a in sys.argv[1:5])
run = sys.argv[5]
forge = Forge(git(ws, "rev-parse", "HEAD"))
wire(forge, "derio-net/fixture")
ops = feature / "plans/p/ops.yaml"
WALK = {"id": "walk-live", "summary": "Walk a real session on a pre-release", "phase": "pre-merge",
        "rows": ["live"], "check": "proof",
        "commands": ["fr verification prerelease --branch feat/x", "walk the row in a session"]}


def write_ops(*items):
    ops.write_text(yaml.safe_dump({"schema_version": 4, "ops": list(items)}, sort_keys=False))
    git(frwt, "add", "-A")
    git(frwt, "commit", "-qm", "chore(fr): the ops of x")
    git(frwt, "push", "-q", "origin", "fr")


def gate():
    return step("fr ops gate", primary, "ops", "gate", "--run", run, "--yes", "--gate", "ops-pre")


def prove(out):
    """Run the `fr ops prove` the unit printed, as printed, with a note for its placeholder."""
    argv = printed(out, r"`(fr isolation exec [^`]* -- fr ops prove walk-live [^`]*)`")
    argv = [a if a != "<what proved it>" else "walked it on the pre-release" for a in argv]
    code, said = in_process(argv, primary, terminal=True)
    print(f"--- {' '.join(argv[-6:])} (exit {code})\n{said}")
    assert code == 0, said


def recut(out):
    """Cut the ops workspace again with the commands the refusal printed."""
    (down,) = set(re.findall(r"`fr (isolation down [^`]+)`", out))
    code, said = in_process([*down.split(), "--force"], primary)
    assert code == 0, said


def walks():
    (row,) = yaml.safe_load((feature / "acceptance.yaml").read_text())["rows"]
    return [w["evidence"] for w in row.get("walks") or [] if w["outcome"] == "pass"]


# delivery: labels and marker as the candidate's own label sync writes them; nothing owed
from fr.run.model import load_run_state
from fr.verification.labels import sync_exit_labels

sync_exit_labels(ws, load_run_state(ws, run), "https://github.com/derio-net/fixture/pull/5",
                 client=forge)
assert held(forge) == [] and not forge.pr["comments"], forge.pr

# R17: the op that walks the row, written after delivery, reaches the open PR
write_ops(WALK)
code, out = step("publish the new op", ws, "ops", "publish", "--run", run)
assert code == 0 and "labels added: gate:ops-pre" in out, out
first = marker(forge, run)
assert first.pre and f"obligations: digest none -> {first.digest}" in out, out
assert held(forge) == ["ops-pre"], forge.pr["labels"]  # the queue holds the PR
forge.calls.clear()
code, out = step("publish again", ws, "ops", "publish", "--run", run)
assert code == 0 and "nothing changed: nothing written" in out and not forge.calls, out

# R10, R11, R14: the unit asks for the proof; the printed command closes the op and walks
# the row in one commit, and the unit passes
code, out = gate()
assert code != 0 and "ops prove walk-live" in out, out
prove(out)
git(frwt, "pull", "-q", "--rebase", "origin", "fr")
assert walks() == ["ops: walk-live (op-walk-live-1)"], walks()
(sha,) = git(frwt, "log", "--format=%H", "-Sid=op-walk-live-1 ", "--", ".").split()
files = {Path(p).name for p in git(frwt, "show", "--name-only", "--format=", sha).split()}
assert files == {"journal.md", "acceptance.yaml"}, files
code, out = gate()
assert code == 0 and "gate:ops-pre-passed" in forge.pr["labels"], out
assert held(forge) == [], forge.pr["labels"]

# R19: with nothing changed the pass stays, and nothing is written
forge.calls.clear()
code, out = step("publish after the pass", ws, "ops", "publish", "--run", run)
assert code == 0 and "nothing changed: nothing written" in out and not forge.calls, out

# R19: a corrected op, published, takes the pass off; the hold is on
write_ops({**WALK, "summary": "Walk a real session on the pre-release of this head"})
code, out = step("publish the corrected op", ws, "ops", "publish", "--run", run)
assert code == 0 and "labels removed: gate:ops-pre-passed" in out, out
assert "its obligations changed" in out and marker(forge, run).digest != first.digest, out
assert held(forge) == ["ops-pre"], forge.pr["labels"]

# R21, R16: the unit takes the corrected op back to stage 1 and asks for the proof again,
# saying the op moved
code, out = gate()
assert code != 0 and "back to stage 1" in out and "the op moved, not the build" in out, out
prove(out)
code, out = gate()
assert code == 0 and "gate:ops-pre-passed" in forge.pr["labels"], out

# R15, R16: a code commit on the PR: the workspace is cut again, the proof asked for again
(ws / "x.txt").write_text("x, changed\n")
git(ws, "commit", "-qam", "feat: x changed")
git(ws, "push", "-q", "origin", "feat/x")
forge.pr["head_oid"] = git(ws, "rev-parse", "HEAD")
code, out = gate()
assert code != 0, out
recut(out)
code, out = gate()
assert code != 0 and "ops prove walk-live" in out, out
assert "the build moved, the op did not" in out, out
prove(out)
code, out = gate()  # one re-cut settles it: stage 2 judges the head stage 1 finished on
assert code == 0 and "ops prove" not in out and released(forge) == forge.pr["head_oid"], out

# R15: a clean merge of the default branch keeps the diff, and so the proof
(primary / "other.txt").write_text("another feature\n")
git(primary, "add", "other.txt")
git(primary, "commit", "-qm", "feat: another feature")
git(primary, "push", "-q", "origin", "main")
git(ws, "fetch", "-q", "origin", "main")
git(ws, "merge", "-q", "--no-edit", "origin/main")
git(ws, "push", "-q", "origin", "feat/x")
merged = forge.pr["head_oid"] = git(ws, "rev-parse", "HEAD")
code, out = gate()
assert code != 0, out
recut(out)
code, out = gate()
assert code == 0 and "ops prove" not in out, out
assert released(forge) == merged, forge.pr["comments"]  # the pass names the merged head
print("quiet: ok")
PY
export WORK="$work"
out="$("$py" "$work/quiet.py" "$primary" "$wt" "$frwt" "$feature" "$run" 2>&1)" \
  || { printf '%s\n' "$out" >&2; fail "part one (quiet) failed"; }
expect_grep '^quiet: ok$' "$out" "part one ran to its end"
expect_grep 'labels added: gate:ops-pre' "$out" "fr ops publish names the hold it added"
expect_grep 'labels removed: gate:ops-pre-passed' "$out" "fr ops publish names the pass it took off"

# === part two: repo =======================================================================
# The ops are a file of the PR: changing one moves the PR head, and the run's cursor, spec,
# plan and row are on the feature branch.
ORIGIN2="$work/derio-net/walk.git"
git init -q --bare -b main "$ORIGIN2" || fail "bare origin of part two"
git clone -q "file://localhost$ORIGIN2" "$work/walk" 2>/dev/null || fail "clone of part two"
cd "$work/walk" || fail "cd part two"
mkdir -p .fr scripts
printf '%s' "$PROFILES" > .fr/profiles.yaml
printf 'exit 0\n' > scripts/validate-plans.sh && chmod +x scripts/validate-plans.sh
echo seed > README.md
git add -A && git commit -qm seed && git push -q -u origin main || fail "seed part two"
git remote set-head origin main >/dev/null || fail "origin/HEAD of part two"
primary2="$PWD"
run_fr out isolation up --branch feat/walk
require_exit 0 "$out"
wt2="$HOME/.cache/fr/worktrees/walk/feat__walk"
[ -d "$wt2" ] || fail "no feature workspace for part two: $out"
cd "$wt2" || fail "cd $wt2"
"$py" - "$wt2" <<'PY' || fail "could not write part two's spec, row, plan and run"
import sys
from pathlib import Path

import yaml
from fr.artifacts.paths import ARTIFACT_ROOT
from fr.plan_ops import PhaseSpec, create
from fr.run.model import RunState, StepRecord, save_run_state

root = Path(sys.argv[1])
spec = f"{ARTIFACT_ROOT}/specs/2026-12-01-walk-design.md"
plan = f"{ARTIFACT_ROOT}/plans/2026-12-01-walk"
(root / spec).parent.mkdir(parents=True, exist_ok=True)
(root / spec).write_text(
    "# Walk\n\n## Requirements\n\n| ID | Requirement |\n|----|-------------|\n"
    "| R1 | It walks. |\n\n## Verification\n\nstrategy: candidate\n"
    "- live: prerelease — only a real session shows it\n"
)
fragment = root / "docs/acceptance/features/2026-12-01-walk.yaml"
fragment.parent.mkdir(parents=True, exist_ok=True)
fragment.write_text(yaml.safe_dump({
    "schema_version": 2, "feature": "2026-12-01-walk", "repo": "derio-net/walk",
    "rows": [{"id": "live", "capability": "c", "acceptance": "it walks",
              "origin": ["spec:2026-12-01-walk#R1"], "status": "walk-owed",
              "verify": "prerelease"}]}, sort_keys=False))
create(repo_root=root, slug="2026-12-01-walk", spec=spec, target_repo="derio-net/walk",
       fr_version=">=6.0.0rc3,<99.0.0", prose="# walk\n",
       phases=[PhaseSpec(number=1, title="One", tag="agentic", tasks=(
           {"number": 1, "title": "t", "steps": [{"id": "P1.T1.S1", "text": "s"}]},))])
(root / plan / "ops.yaml").write_text(
    "schema_version: 4\nops:\n"
    "  - {id: walk-live, summary: Walk it, phase: pre-merge, check: proof, rows: [live]}\n"
)
save_run_state(root, RunState(
    run="r1", workflow="fr-goal@2", branch="feat/walk", started="2026-12-01T00:00:00+00:00",
    cursor="deliver",
    steps={"design": StepRecord(state="done", emitted={"spec": spec}),
           "plan": StepRecord(state="done", emitted={"plan": plan}),
           "deliver": StepRecord(state="done",
                                 emitted={"pr": "https://github.com/derio-net/walk/pull/5"})}))
PY
echo walk > app.txt
git add -A && git commit -qm "feat: walk" && git push -q -u origin feat/walk || fail "push feat/walk"
cd "$primary2" || fail "cd $primary2"

cat > "$work/repo.py" <<'PY'
import os, re, sys
from pathlib import Path

sys.path.insert(0, os.environ["WORK"])
from drive import Forge, git, held, in_process, printed, released, step, wire

primary, ws = Path(sys.argv[1]), Path(sys.argv[2])
forge = Forge(git(ws, "rev-parse", "HEAD"), "feat/walk")
wire(forge, "derio-net/walk")
ops = next(ws.glob("**/plans/2026-12-01-walk/ops.yaml"))


def gate():
    return step("fr ops gate", ws, "ops", "gate", "--run", "r1", "--yes", "--gate", "ops-pre")


def prove(out):
    argv = printed(out, r"`(fr isolation exec [^`]* -- fr ops prove walk-live [^`]*)`")
    argv = [a if a != "<what proved it>" else "walked it" for a in argv]
    code, said = in_process(argv, primary, terminal=True)
    assert code == 0, said


def recut(out):
    (down,) = set(re.findall(r"`fr (isolation down [^`]+)`", out))
    code, said = in_process([*down.split(), "--force"], primary)
    assert code == 0, said


def push(message, files):
    for rel, text in files.items():
        (ws / rel).write_text(text)
    if files:
        git(ws, "add", "-A")
        git(ws, "commit", "-qm", message)
    git(ws, "push", "-q", "origin", "feat/walk")
    forge.pr["head_oid"] = git(ws, "rev-parse", "HEAD")
    return forge.pr["head_oid"]


def passes_after_one_recut():
    code, out = gate()
    assert code != 0 and "isolation down" in out, out
    recut(out)
    return gate()


from fr.run.model import load_run_state
from fr.verification.labels import sync_exit_labels

sync_exit_labels(ws, load_run_state(ws, "r1"), "https://github.com/derio-net/walk/pull/5",
                 client=forge)
assert held(forge) == ["ops-pre"], forge.pr["labels"]
code, out = gate()
assert code != 0 and "ops prove walk-live" in out, out
prove(out)
code, out = gate()
assert code == 0 and released(forge) == forge.pr["head_oid"], out

# R19: the evidence of the pass is on the ops branch alone, and publish reads it there
forge.calls.clear()
code, out = step("publish after the pass", ws, "ops", "publish", "--run", "r1")
assert code == 0 and "nothing changed: nothing written" in out and not forge.calls, out

# an op added by a commit on the PR: the head moves, `fr ops publish` takes the pass off,
# one re-cut, and the proof made before still counts: only fr's own files changed
rel = ops.relative_to(ws).as_posix()
head = push("chore(ops): one more op", {rel: ops.read_text()
            + "  - {id: plain, summary: Turn it on, phase: pre-merge, check: 'true'}\n"})
code, out = step("publish the added op", ws, "ops", "publish", "--run", "r1")
assert code == 0 and "labels removed: gate:ops-pre-passed" in out, out
code, out = passes_after_one_recut()
assert code == 0 and "ops prove" not in out and released(forge) == head, out

# a merge of the default branch that leaves the diff the same keeps the proof
(primary / "other.txt").write_text("another feature\n")
git(primary, "add", "other.txt")
git(primary, "commit", "-qm", "feat: another feature")
git(primary, "push", "-q", "origin", "main")
git(ws, "fetch", "-q", "origin", "main")
git(ws, "merge", "-q", "--no-edit", "origin/main")
head = push("merge main", {})
code, out = passes_after_one_recut()
assert code == 0 and "ops prove" not in out and released(forge) == head, out

# a change to the product code asks for the proof again
head = push("feat: walk changed", {"app.txt": "walk, changed\n"})
code, out = gate()
assert code != 0, out
recut(out)
code, out = gate()
assert code != 0 and "the build moved, the op did not" in out, out
prove(out)
code, out = gate()
assert code == 0 and released(forge) == head, out
print("repo: ok")
PY
out="$("$py" "$work/repo.py" "$primary2" "$wt2" 2>&1)" \
  || { printf '%s\n' "$out" >&2; fail "part two (repo) failed"; }
expect_grep '^repo: ok$' "$out" "part two ran to its end"

echo "ok: ops-premerge-publish"
