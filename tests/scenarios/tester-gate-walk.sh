#!/usr/bin/env bash
# Rows tgw-walker, tgw-handoffs and tgw-ops-gate-per-env: one run with two environments
# walked through BOTH walkers in the order the spec's four-gate example gives (spec
# 2026-11-29-tester-gate-walker R7-R22). `fr ops gate` carries devops@staging and hands off,
# `fr tester gate` walks tester@staging (a `since` probe, under a trust grant that fr's own
# function wrote), `fr ops gate` carries devops@prod, and `fr tester gate` walks tester@prod
# (a snapshot/compare probe whose changed probe set is asked again, a `stop`, and the rerun
# that resumes at the stopped step). Asserted: the order of the hand-offs, that the outcomes
# land on the evidence branch and never on main, that `fr gate pass` refuses tester@prod
# while devops@prod is held, and that `fr release status --from-json` holds on an env
# instance.
#
# Credential free and forge free, in the style of tests/scenarios/fr-ops-gate-stage.sh: a
# local bare origin reached by a `file://localhost/...` URL, the forge a fake inside a small
# in-process driver that also scripts the operator's terminal, every other fr (isolation up
# and exec in host-worktree mode, ops status and apply in the workspace) the real candidate.
# `fr ops trust` and the probe grant need a terminal, so each grant is written by fr's own
# grant function.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

work="$(mktemp -d)"
export HOME="$work/home" MARKS="$work/marks" FR_OPS_TRUST_DIR="$work/trust" FR_OPS_GATE_DIR="$work/gate"
export FR_TESTER_TRUST_DIR="$work/tester-trust" FR_TESTER_GATE_DIR="$work/tester-gate"
export FR_ISOLATION_TARGET=worktree FR_PROFILE=ops KUBERNETES_SERVICE_HOST=10.0.0.1
mkdir -p "$HOME" "$MARKS" "$FR_OPS_TRUST_DIR"
py="$(candidate_python)"
ORIGIN="$work/derio-net/fixture.git"

git init -q --bare "$ORIGIN" || fail "bare origin"
git init -q . && git symbolic-ref HEAD refs/heads/main || fail "git init"
git remote add origin "file://localhost$ORIGIN"
mkdir -p .devcontainer .fr docs/superpowers/specs
cat > .devcontainer/fr-profiles.yaml <<'YAML'
schema_version: 2
profiles:
  ops: {purpose: operate, secrets: [], ops: true}
default: ops
forge: {type: github}
tracking: {type: none}
YAML
printf 'env_passthrough: [MARKS]\n' > .fr/ops.yaml
printf 'queue: {ci: none}\n' > .fr/triage.yaml  # the wave merge queue serves this repo
matrix_fragment <<'YAML'
org: derio-net
repo: fixture
rows: []
YAML
run_fr out init validator-wrapper
require_exit 0 "$out"
git add -A && git commit -qm base && git push -q origin main || fail "seed main"
git remote set-head origin main || fail "origin/HEAD"

# --- the delivered feature: one run, one plan, two environments ------------------------
git switch -q -c feat/x
mkdir -p docs/superpowers/plans/p
cat > docs/superpowers/specs/2026-11-30-p-design.md <<'MD'
# Fixture

## Verification

strategy: none
environments: staging, prod
gate: developer

## Test Plan

- [devops@staging] the staging deploy is live
- [tester@staging] (probe: printed) print on staging
- [devops@prod] the production deploy is live
- [tester@prod] (probe: history) print on production
MD
cat > docs/superpowers/plans/p/_meta.yaml <<'YAML'
schema_version: 2
plan: p
spec: 2026-11-30-p-design.md
target_repo: derio-net/fixture
fr_version: '>=4.20.0'
created: '2026-11-30'
YAML
cat > docs/superpowers/plans/p/ops.yaml <<'YAML'
schema_version: 3
ops:
  - {id: pre-p, summary: before merge, phase: pre-merge, check: 'test -f "$MARKS/pre-p"', apply: 'touch "$MARKS/pre-p"'}
  - {id: post-staging, summary: deploy staging, phase: post-merge, env: staging, ready: 'true', check: 'test -f "$MARKS/post-staging"', apply: 'touch "$MARKS/post-staging"'}
  - {id: post-prod, summary: deploy prod, phase: post-merge, env: prod, ready: 'true', check: 'test -f "$MARKS/post-prod"', apply: 'touch "$MARKS/post-prod"'}
YAML
cat > docs/superpowers/plans/p/probes.yaml <<'YAML'
schema_version: 1
probes:
  - id: printed
    since: true
    run: 'test -n "$FR_STEP_SINCE" && echo printed after the step started'
  - id: history
    snapshot: echo labels 3
    compare: 'test "$(cat "$FR_SNAPSHOT")" = "labels 3" && echo history unchanged'
YAML
"$py" - <<'PY' || fail "could not write the run cursor"
from pathlib import Path
from fr.run.model import RunState, StepRecord, save_run_state
save_run_state(Path.cwd(), RunState(
    run="run-p", workflow="fr-goal@1", branch="feat/x",
    started="2026-11-30T00:00:00+00:00", cursor="deliver",
    steps={
        "brainstorm": StepRecord(state="done", emitted={"spec": "docs/superpowers/specs/2026-11-30-p-design.md"}),
        "plan": StepRecord(state="done", emitted={"plan": "docs/superpowers/plans/p"}),
        "deliver": StepRecord(state="done", emitted={"pr": "https://github.com/derio-net/fixture/pull/5"}),
    }))
PY
git add -A && git commit -qm feature && git push -q origin feat/x || fail "push the feature"
HEAD_SHA="$(git rev-parse HEAD)"

"$py" - <<'PY' || fail "could not write the trust grants"
from pathlib import Path
from fr.ops.load import load_ops, load_ops_config
from fr.ops.trust import fingerprint, grant_trust, head_tree, tree_digest
from fr.tester import trust as tester_trust
from fr.tester.probes_model import load_probes
root = Path.cwd()
plan = root / "docs/superpowers/plans/p"
tree = head_tree(root)
ops = load_ops(plan, root).ops
grant_trust(root, "p", fingerprint(ops, load_ops_config(root), root, code_tree=tree_digest(tree)), tree=tree)
# the probe grant covers the probes tester@staging names (`printed`) and nothing more
printed = [p for p in load_probes(plan).probes if p.id == "printed"]
fp = tester_trust.fingerprint(printed, root, code_tree=tree_digest(tree))
tester_trust.store_grant(root, "p", fp, tree)
PY
git reset -q --hard "$HEAD_SHA" && git clean -fdq   # the grant's audit line is not the PR's

# gate <walker> <answers…>: `fr ops gate` or `fr tester gate --run run-p --yes` against the
# fake forge, the operator answering each terminal question in turn (y = confirm; text = an
# answer). `pass <gate>` runs `fr gate pass --gate <gate>` over the same fake forge.
cat > "$work/drive.py" <<'PY'
import json, os, subprocess, sys
from pathlib import Path

from typer.testing import CliRunner

from fr.cli import app
from fr.commands import archive_cmd, gate_cmd, ops_gate_cmd, tester_cmd
from fr.triage import gitseam

work = Path(os.environ["WORK"])
walker, answers = sys.argv[1], list(sys.argv[2:])
MINE = 5
state_file = work / "forge.json"
prs = json.loads(state_file.read_text())


def save():
    state_file.write_text(json.dumps(prs))


class Forge:
    def _pr(self, n):
        return prs[str(n)]

    def pr_view(self, repo, n):
        p = self._pr(n)
        return {**p, "draft": False, "mergeable": "MERGEABLE", "title": "t", "body": "b"}

    def default_branch(self, *, cwd, run=None):
        return "main"

    def pr_required_checks(self, repo, n):
        return [{"name": "ci", "bucket": "pass"}]

    def pr_checks(self, repo, n):
        return [{"name": "ci", "bucket": "pass"}]

    def pr_merge(self, repo, n, *, head_sha, method):
        raise AssertionError("the DevOps stage calls no pr_merge: the merge queue lands the PR")

    def _queue_lands(self, n):
        """What the wave merge queue does once the stage released the PR (R26)."""
        p = self._pr(n)
        subprocess.run(["git", "--git-dir", os.environ["ORIGIN"], "update-ref",
                        "refs/heads/main", p["head_oid"]], check=True)
        p["state"] = "MERGED"
        p.setdefault("events", []).append("merged")
        print(f"FAKE-QUEUE landed #{n}")

    def list_prs_by_head(self, repo, branch):
        found = prs.get("housekeeping", {}).get(branch)
        return [found] if found else []

    def open_pr_for_head(self, repo, branch):
        return prs.get("housekeeping", {}).get(branch)

    def pr_create(self, repo, *, head, base, title, body):
        prs.setdefault("housekeeping", {})[head] = {"number": 9, "url": "u"}
        save()
        print(f"FAKE-FORGE pr_create head={head} base={base}")
        return 9

    def viewer_login(self):  # `fr gate pass` closes the PR's fr-owned trackers (gate-backfill R12)
        return "fr-bot"

    def list_issues(self, repo, state, limit, fields=None, labels=None):
        return []  # this repo has no backfill trackers, so the pass closes nothing

    def pr_for_branch(self, branch, cwd=None, run=None):  # verify-merge's lookup
        p = self._pr(MINE)
        return {"state": p["state"], "url": "u", "mergedAt": "2026-10-22T12:00:00Z"}

    def edit_pr_labels(self, repo, n, *, add, remove):
        p = self._pr(n)
        p["labels"] = sorted((set(p["labels"]) | set(add)) - set(remove))
        if "fr-queue:release" in add:
            self._queue_lands(n)
        save()

    def list_issue_comments(self, repo, n):
        return list(self._pr(n).get("comments", []))

    def edit_issue_comment(self, repo, comment_id, body):
        for p in prs.values():
            for c in p.get("comments", []) if isinstance(p, dict) else []:
                if c["id"] == comment_id:
                    c["body"] = body
        save()

    def ensure_labels(self, repo, labels):
        pass

    def comment_pr(self, repo, n, body):
        print(f"FAKE-FORGE comment #{n}: {body}")
        p = self._pr(n)
        comments = p.setdefault("comments", [])
        comments.append({"association": "OWNER", "id": len(comments) + 1, "body": body})
        save()


class Prompt:
    def confirm(self, text):
        print(f"PROMPT {text.splitlines()[0]}")
        return (answers.pop(0) if answers else "y") == "y"

    def ask(self, text):
        print(f"ASK {text.splitlines()[0]}")
        return answers.pop(0) if answers else ""


def in_process(args, cwd, *, terminal=False):
    if args[:2] == ["isolation", "exec"]:  # the ops run as real processes in the workspace
        done = subprocess.run(["fr", *args], cwd=cwd, stdout=subprocess.PIPE, text=True)
        return done.returncode, done.stdout
    here = os.getcwd()
    os.chdir(cwd)
    try:
        result = CliRunner().invoke(app, list(args))
    finally:
        os.chdir(here)
    sys.stdout.write(result.output)
    if result.exception and not isinstance(result.exception, SystemExit):
        raise result.exception
    return result.exit_code, result.stdout


forge = Forge()
for module in (ops_gate_cmd, tester_cmd):
    module._forge = lambda url: forge
    module._prompt = lambda: Prompt()
    module._interactive = lambda: True
gate_cmd.client_for_url = lambda url: forge
archive_cmd._make_gh_client = lambda: forge
import fr.isolation.local as isolation_local  # noqa: E402

isolation_local.client_for = lambda cwd: forge
gitseam.run_this_fr = in_process
argv = {
    "ops": ["ops", "gate", "--run", "run-p", "--yes"],
    "tester": ["tester", "gate", "--run", "run-p", "--yes"],
    "pass": ["gate", "pass", "--repo", "derio-net/fixture", "--pr", "5", "--gate",
             answers.pop(0), "--run", "run-p", "--notes", "scenario", "--yes"],
}[walker]
result = CliRunner().invoke(app, argv)
print(result.output)
if result.exception and not isinstance(result.exception, SystemExit):
    raise result.exception
sys.exit(result.exit_code)
PY
cat > "$work/forge.json" <<JSON
{"5": {"state": "OPEN", "head_oid": "$HEAD_SHA", "head_ref": "feat/x", "base_ref": "main", "labels": ["gate:devops@staging", "gate:tester@staging", "gate:devops@prod", "gate:tester@prod"]}}
JSON
export WORK="$work" ORIGIN
# walk <walker> <answers…>: OUT is the walker's output, RC its exit code.
walk() { local __out; __out="$(unset CI; "$py" "$work/drive.py" "$@" 2>&1)"; RC=$?; OUT="$__out"; }

walk ops y y y "ran staged it"
echo "RC=$RC"; echo "$OUT"
exit 3
