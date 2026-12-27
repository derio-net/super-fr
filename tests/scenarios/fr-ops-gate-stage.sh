#!/usr/bin/env bash
# Row fr-ops-gate-stage: `fr ops gate --run <id>` carries a delivered run through the
# DevOps stage's eight stages (spec 2026-10-22-fr-ops R15, §J): a resume after an
# interrupted stage 4, a refusal at stage 6 while a [ops-post] step is only owed, and its
# recovery (a later outcome recorded in the ops workspace supersedes the owed one).
#
# Credential free and forge free. The forge is a fake inside a small driver that runs the
# candidate's own python: it imports fr, swaps the forge factories, the operator's
# terminal and the interactivity check, and runs `fr ops gate` in process. Every other
# fr the stage starts is the real candidate: `fr isolation up/exec` in host-worktree mode
# (no docker), and `fr ops status/apply` inside that workspace as real processes. The ops
# profile is a fixture .fr/profiles.yaml (`ops: true`) plus FR_PROFILE and
# KUBERNETES_SERVICE_HOST as container evidence. `origin` is a local bare repo reached
# by a `file://localhost/...` URL, so fr can name its slug as on a real clone; the fake
# merge moves the bare repo's main.
# `fr ops trust` needs a terminal, so the grant is written by fr's own grant function.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"

work="$(mktemp -d)"
export HOME="$work/home" MARKS="$work/marks" FR_OPS_TRUST_DIR="$work/trust" FR_OPS_GATE_DIR="$work/gate"
export FR_ISOLATION_TARGET=worktree FR_PROFILE=ops KUBERNETES_SERVICE_HOST=10.0.0.1
mkdir -p "$HOME" "$MARKS" "$FR_OPS_TRUST_DIR"
py="$(candidate_python)"
ORIGIN="$work/derio-net/fixture.git"

git init -q --bare "$ORIGIN" || fail "bare origin"
git init -q . && git symbolic-ref HEAD refs/heads/main || fail "git init"
git remote add origin "file://localhost$ORIGIN"
mkdir -p .fr ${ART}/specs
cat > .fr/profiles.yaml <<'YAML'
schema_version: 3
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

# --- the delivered feature: two runs, each with its plan, ops and a [ops-post] step ----
git switch -q -c feat/x
for slug in p q; do
  mkdir -p "${ART}/plans/$slug"
  cat > "${ART}/specs/2026-10-22-$slug-design.md" <<'MD'
# Fixture

## Verification

strategy: none
gate: developer

## Test Plan

- [ops-post] walk the stage
- [tester] click the page
MD
  # A real v2 plan: the stage's last line reads the Definition of Done from it, and a
  # plan directory with no _meta.yaml is unreadable there (exit 2, ops-gate-truth R20).
  cat > "${ART}/plans/$slug/_meta.yaml" <<YAML
schema_version: 2
plan: $slug
spec: 2026-10-22-$slug-design.md
target_repo: derio-net/fixture
fr_version: '>=4.20.0'
created: '2026-10-22'
YAML
  cat > "${ART}/plans/$slug/ops.yaml" <<YAML
schema_version: 1
ops:
  - {id: pre-$slug, summary: before merge, phase: pre-merge, check: 'test -f "\$MARKS/pre-$slug"', apply: 'touch "\$MARKS/pre-$slug"'}
  - id: post-$slug
    summary: after merge
    phase: post-merge
    ready: 'true'
    check: 'test -f "\$MARKS/post-$slug"'
    apply: 'test -f "\$MARKS/allow-$slug" && touch "\$MARKS/post-$slug"'
YAML
done
"$py" - <<PY || fail "could not write the run cursors"
from pathlib import Path
from fr.run.model import RunState, StepRecord, save_run_state
for slug, pr in (("p", 5), ("q", 6)):
    save_run_state(Path.cwd(), RunState(
        run=f"run-{slug}", workflow="fr-goal@1", branch="feat/x",
        started="2026-10-22T00:00:00+00:00", cursor="deliver",
        steps={
            "brainstorm": StepRecord(state="done", emitted={"spec": f"${ART}/specs/2026-10-22-{slug}-design.md"}),
            "plan": StepRecord(state="done", emitted={"plan": f"${ART}/plans/{slug}"}),
            "deliver": StepRecord(state="done", emitted={"pr": f"https://github.com/derio-net/fixture/pull/{pr}"}),
        }))
PY
git add -A && git commit -qm feature && git push -q origin feat/x || fail "push the feature"
HEAD_SHA="$(git rev-parse HEAD)"

"$py" - <<PY || fail "could not write the trust grants"
from pathlib import Path
from fr.ops.load import load_ops, load_ops_config
from fr.ops.trust import fingerprint, grant_trust, head_tree, tree_digest
root = Path.cwd()
tree = head_tree(root)
for slug in ("p", "q"):
    ops = load_ops(root / "${ART}/plans" / slug, root).ops
    fp = fingerprint(ops, load_ops_config(root), root, code_tree=tree_digest(tree))
    grant_trust(root, slug, fp, tree=tree)
PY
git reset -q --hard "$HEAD_SHA" && git clean -fdq   # the grant's audit line is not the PR's

# gate <run> <answers…>: `fr ops gate --run <run> --yes` against the fake forge, the
# operator answering each terminal question in turn (y = confirm; text = a step's outcome).
cat > "$work/drive.py" <<'PY'
import json, os, subprocess, sys
from pathlib import Path

from typer.testing import CliRunner

from fr.cli import app
from fr.commands import archive_cmd, gate_cmd, ops_gate_cmd
from fr.triage import gitseam

work = Path(os.environ["WORK"])
run_id, answers = sys.argv[1], list(sys.argv[2:])
MINE = {"run-p": 5, "run-q": 6}[run_id]
state_file = work / "forge.json"
prs = json.loads(state_file.read_text())


def save():
    state_file.write_text(json.dumps(prs))


class Forge:
    def _pr(self, n):
        return prs[str(n)]

    # The landing order's reads (R29d): every PR of this fake forge is a candidate.
    def _numbered(self):
        return {k: p for k, p in prs.items() if k.isdigit()}

    def list_label_names(self, repo, prefix):
        return sorted({n for p in self._numbered().values() for n in p["labels"]
                       if n.startswith(prefix)})

    def list_merged_prs_by_label(self, repo, label, limit, *, by_update=False):
        return [{"number": int(k), "labels": list(p["labels"])}
                for k, p in self._numbered().items()
                if p["state"] == "MERGED" and label in p["labels"]]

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
        """What the wave merge queue does once the stage passed ops-pre on the PR (R26, R29c)."""
        p = self._pr(n)
        # A merge commit that names the PR, as a landing does: the landing order (R29d)
        # reads each PR's place from the default branch's first-parent log.
        git = ["git", "--git-dir", os.environ["ORIGIN"]]
        main = subprocess.run([*git, "rev-parse", "refs/heads/main"], check=True,
                              capture_output=True, text=True).stdout.strip()
        who = {"GIT_AUTHOR_NAME": "queue", "GIT_AUTHOR_EMAIL": "queue@example.invalid",
               "GIT_COMMITTER_NAME": "queue", "GIT_COMMITTER_EMAIL": "queue@example.invalid"}
        merge = subprocess.run(
            [*git, "commit-tree", f"{p['head_oid']}^{{tree}}", "-p", main, "-p", p["head_oid"],
             "-m", f"Merge pull request #{n} from o/{p['head_ref']}"],
            check=True, capture_output=True, text=True, env={**os.environ, **who}).stdout.strip()
        subprocess.run([*git, "update-ref", "refs/heads/main", merge], check=True)
        p["state"] = "MERGED"
        p.setdefault("events", []).append("merged")  # counted: a PR lands once
        print(f"FAKE-QUEUE landed #{n}")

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
        p.setdefault("label_events", []).extend(
            {"event": "labeled", "label": name, "actor": "fr-bot",
             "created_at": "2026-12-16T10:00:00Z"} for name in add)
        if "gate:ops-pre-passed" in add:  # the pass that lets the queue land it (R29c)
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

    # An ops-pre pass counts once its label was added by a writer (p3-r4): the events of
    # each label this fake adds, by fr-bot, which holds admin here.
    def read_file(self, repo, path):  # no .fr/settings.yaml: the defaults
        raise RuntimeError("HTTP 404: Not Found")

    def label_events(self, repo, n):
        return list(self._pr(n).get("label_events", []))

    def repo_permission(self, repo, login):
        return "admin" if login == "fr-bot" else "read"

    def ensure_labels(self, repo, labels):
        pass

    def comment_pr(self, repo, n, body):
        print(f"FAKE-FORGE comment #{n}: {body}")
        p = self._pr(n)
        comments = p.setdefault("comments", [])
        comments.append({"association": "OWNER", "author": "fr-bot", "id": len(comments) + 1,
                         "body": body, "created_at": "2026-12-16T10:00:00Z"})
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
ops_gate_cmd._interactive = lambda: True
ops_gate_cmd._forge = lambda url: forge
ops_gate_cmd._prompt = lambda: Prompt()
gate_cmd.client_for_target = lambda *a: forge
archive_cmd._make_gh_client = lambda: forge
import fr.isolation.local as isolation_local  # noqa: E402

isolation_local.client_for = lambda cwd: forge
gitseam.run_this_fr = in_process
result = CliRunner().invoke(app, ["ops", "gate", "--run", run_id, "--yes"])
print(result.output)
if result.exception and not isinstance(result.exception, SystemExit):
    raise result.exception
sys.exit(result.exit_code)
PY
cat > "$work/forge.json" <<JSON
{"5": {"state": "OPEN", "head_oid": "$HEAD_SHA", "head_ref": "feat/x", "base_ref": "main", "labels": ["gate:ops-post", "gate:tester"]},
 "6": {"state": "OPEN", "head_oid": "$HEAD_SHA", "head_ref": "feat/x", "base_ref": "main", "labels": ["gate:ops-post", "gate:tester"]}}
JSON
export WORK="$work" ORIGIN
gate() { local __out; __out="$(unset CI; "$py" "$work/drive.py" "$@" 2>&1)"; RC=$?; OUT="$__out"; }

# --- the refusal outside a terminal (CI is set by _common.sh): acting needs one ---------
run_fr out ops gate --run run-p --yes
require_exit 2 "$out"
expect_grep 'terminal' "$out" "a non-interactive context is refused"
# a preview needs no terminal, but reads the forge: this real process has none it can reach
run_fr out ops gate --run run-p
require_exit 2 "$out"
expect_grep 'cannot read PR #5' "$out" "a forge the preview cannot read is a named refusal"

# --- run-p: stages 1-3, then stage 4 stops (the post-merge apply fails) --------------
gate run-p y y y
require_exit 1 "$OUT"
expect_grep 'stage 1 \(pre-merge ops\): done' "$OUT" "stage 1 completes"
expect_grep 'PROMPT PASS ops-pre for PR #5' "$OUT" "the ops-pre pass asks its own confirmation (R29c)"
expect_grep 'FAKE-QUEUE landed #5' "$OUT" "the queue lands the passed PR, not the stage"
expect_grep 'stage 3 \(verify-merge, rebase, ready\): done' "$OUT" "stage 3 verifies and rebases"
expect_grep 'stage 4 \(post-merge ops\) failed' "$OUT" "stage 4 stops, naming the stage"
[ -f "$MARKS/pre-p" ] || fail "the pre-merge op was not applied"
# the fake queue lands a merge commit whose second parent is the PR's head
[ "$(git --git-dir "$ORIGIN" rev-parse 'main^2')" = "$HEAD_SHA" ] || fail "main is not the merged head"
[ "$(git rev-parse feat/x)" = "$HEAD_SHA" ] || fail "evidence reached the PR head"

# --- resume: stage 4 onward, no second merge -----------------------------------------
touch "$MARKS/allow-p"
gate run-p y "ran walked it"
require_exit 0 "$OUT"
refuse_grep 'stage [123] \(' "$OUT" "a resume re-ran a recorded stage"
refuse_grep 'PROMPT PASS ops-pre' "$OUT" "a resume asked to pass ops-pre again"
expect_grep 'stage 4 \(post-merge ops\): done' "$OUT" "stage 4 resumes"
expect_grep 'ASK Test Plan step 1 \(ops-post\)' "$OUT" "stage 5 asks for the devops step"
expect_grep 'stage 6 \(gate pass\): done' "$OUT" "stage 6 passes the gate"
expect_grep 'Tester gate owns: step 2' "$OUT" "the pass comment lists the tester step"
expect_grep 'gate:tester stays' "$OUT" "stage 7 keeps gate:tester"
refuse_grep 'FAKE-FORGE pr_create' "$OUT" "stage 8 opened the housekeeping PR while gate:tester is held"
expect_grep 'next: fr tester gate --run run-p' "$OUT" "the stage hands the held tester instance off"
grep -q '"gate:ops-post-passed"' "$work/forge.json" || fail "gate:ops-post was not passed"
grep -q '"gate:tester"' "$work/forge.json" || fail "gate:tester was dropped"
[ "$(grep -o merged "$work/forge.json" | wc -l | tr -d ' ')" = 1 ] || fail "the PR merged more than once"
git --git-dir "$ORIGIN" rev-parse -q --verify refs/heads/chore/ops-p >/dev/null || fail "the ops branch was not pushed"
gate run-p
require_exit 0 "$OUT"
refuse_grep 'stage [1-7] \(' "$OUT" "a rerun re-ran a recorded stage"
refuse_grep 'FAKE-FORGE pr_create' "$OUT" "a rerun archived while gate:tester is held"
expect_grep 'next: fr tester gate --run run-p' "$OUT" "a rerun hands the held tester instance off again"

# --- run-q: an owed devops step is refused at stage 6 --------------------------------
touch "$MARKS/allow-q"
# PR #6 lands through stage 2 like #5: its plan has a pre-merge op, so a merge by hand
# without the ops-pre pass is refused at stage 3 (R29c) and never reaches stage 6.
gate run-q y y y "owed later"
require_exit 1 "$OUT"
expect_grep 'stage 6 \(gate pass\) failed' "$OUT" "an owed devops step stops stage 6"
expect_grep 'owed' "$OUT" "the refusal names the owed step"
expect_grep 'fr closeout outcome --run run-q --step 1 --ran .*--supersede' "$OUT" "the refusal names the recovery command, flag included"

# --- the owed step recovers: record it in the ops workspace, re-run --------------------
(unset CI; fr isolation exec --branch chore/ops-q -- fr closeout outcome --run run-q --step 1 --ran --evidence "walked it later" --supersede) >/dev/null 2>&1 \
  || fail "could not record the owed step's outcome"
gate run-q
require_exit 0 "$OUT"
expect_grep 'stage 6 \(gate pass\): done' "$OUT" "a recorded outcome supersedes the owed one"
expect_grep 'DevOps stage is complete' "$OUT" "the recovered run completes"

echo "ok: fr-ops-gate-stage"
