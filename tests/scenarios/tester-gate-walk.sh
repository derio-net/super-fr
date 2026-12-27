#!/usr/bin/env bash
# Rows tgw-walker, tgw-handoffs and tgw-ops-gate-per-env: one run with two environments
# walked through BOTH walkers in the order the spec's four-gate example gives (spec
# 2026-11-29-tester-gate-walker R7-R22). `fr ops gate` carries ops-post@staging and hands off,
# `fr tester gate` walks tester@staging (a `since` probe, under a trust grant that fr's own
# function wrote), `fr ops gate` carries ops-post@prod, and `fr tester gate` walks tester@prod
# (a snapshot/compare probe whose changed probe set is asked again, a `stop`, and the rerun
# that resumes at the stopped step). Asserted: the order of the hand-offs, that the outcomes
# land on the evidence branch and never on main, that `fr gate pass` refuses tester@prod
# while ops-post@prod is held, and that `fr release status --from-json` holds on an env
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

# --- the delivered feature: one run, one plan, two environments ------------------------
git switch -q -c feat/x
mkdir -p ${ART}/plans/p
cat > ${ART}/specs/2026-11-30-p-design.md <<'MD'
# Fixture

## Verification

strategy: none
environments: staging, prod
gate: developer

## Test Plan

- [ops-post@staging] the staging deploy is live
- [tester@staging] (probe: printed) print on staging
- [ops-post@prod] the production deploy is live
- [tester@prod] (probe: history) print on production
MD
cat > ${ART}/plans/p/_meta.yaml <<'YAML'
schema_version: 2
plan: p
spec: 2026-11-30-p-design.md
target_repo: derio-net/fixture
fr_version: '>=4.20.0'
created: '2026-11-30'
YAML
cat > ${ART}/plans/p/ops.yaml <<'YAML'
schema_version: 3
ops:
  - {id: post-staging, summary: deploy staging, phase: post-merge, env: staging, ready: 'true', check: 'test -f "$MARKS/post-staging"', apply: 'touch "$MARKS/post-staging"'}
  - {id: post-prod, summary: deploy prod, phase: post-merge, env: prod, ready: 'true', check: 'test -f "$MARKS/post-prod"', apply: 'touch "$MARKS/post-prod"'}
YAML
cat > ${ART}/plans/p/probes.yaml <<'YAML'
schema_version: 1
probes:
  - id: printed
    since: true
    run: 'test -n "$FR_STEP_SINCE" && echo printed after the step started'
  - id: history
    snapshot: echo labels 3
    compare: 'test "$(cat "$FR_SNAPSHOT")" = "labels 3" && echo history unchanged'
YAML
"$py" - <<PY || fail "could not write the run cursor"
from pathlib import Path
from fr.run.model import RunState, StepRecord, save_run_state
save_run_state(Path.cwd(), RunState(
    run="run-p", workflow="fr-goal@1", branch="feat/x",
    started="2026-11-30T00:00:00+00:00", cursor="deliver",
    steps={
        "brainstorm": StepRecord(state="done", emitted={"spec": "${ART}/specs/2026-11-30-p-design.md"}),
        "plan": StepRecord(state="done", emitted={"plan": "${ART}/plans/p"}),
        "deliver": StepRecord(state="done", emitted={"pr": "https://github.com/derio-net/fixture/pull/5"}),
    }))
PY
git add -A && git commit -qm feature && git push -q origin feat/x || fail "push the feature"
HEAD_SHA="$(git rev-parse HEAD)"

"$py" - <<PY || fail "could not write the trust grants"
from pathlib import Path
from fr.ops.load import load_ops, load_ops_config
from fr.ops.trust import fingerprint, grant_trust, head_tree, tree_digest
from fr.tester import trust as tester_trust
from fr.tester.probes_model import load_probes
root = Path.cwd()
plan = root / "${ART}/plans/p"
tree = head_tree(root)
ops = load_ops(plan, root).ops
grant_trust(root, "p", fingerprint(ops, load_ops_config(root), root, code_tree=tree_digest(tree)), tree=tree)
# the probe grant covers the probes tester@staging names (\`printed\`) and nothing more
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
from fr.gh import GhError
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

    def read_file(self, repo, path):  # the repo has no .fr/settings.yaml: the defaults
        raise RuntimeError("404 not found")

    def read_file_at_ref(self, repo, path, ref):  # nor a .fr/triage.yaml: no pr_authors
        raise GhError("HTTP 404: Not Found")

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
        given = answers.pop(0) if answers else "y"
        print(f"PROMPT {text.splitlines()[0]} -> {given}")
        return given == "y"

    def ask(self, text):
        given = answers.pop(0) if answers else ""
        print(f"ASK {text.splitlines()[0]} -> {given}")
        return given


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
gate_cmd.client_for_target = lambda *a: forge
archive_cmd._make_gh_client = lambda: forge
import fr.isolation.local as isolation_local  # noqa: E402

isolation_local.client_for = lambda cwd: forge
gitseam.run_this_fr = in_process
argv = ["gate", "pass", "--repo", "derio-net/fixture", "--pr", "5", "--gate", answers.pop(0),
        "--run", "run-p", "--notes", "scenario", "--yes"] if walker == "pass" else [
    walker, "gate", "--run", "run-p", "--yes"]
result = CliRunner().invoke(app, argv)
print(result.output)
if result.exception and not isinstance(result.exception, SystemExit):
    raise result.exception
sys.exit(result.exit_code)
PY
cat > "$work/forge.json" <<JSON
{"5": {"state": "OPEN", "head_oid": "$HEAD_SHA", "head_ref": "feat/x", "base_ref": "main", "labels": ["gate:ops-post@staging", "gate:tester@staging", "gate:ops-post@prod", "gate:tester@prod"]}}
JSON
export WORK="$work" ORIGIN
# walk <walker> <answers…>: OUT is the walker's output, RC its exit code.
walk() { local __out; __out="$(unset CI; "$py" "$work/drive.py" "$@" 2>&1)"; RC=$?; OUT="$__out"; }

forge_labels() { "$py" -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))["5"]["labels"]))' "$work/forge.json"; }

# --- 1. fr ops gate: ops-post@staging, then the hand-off to the tester walker ------------
walk ops y y "ran staged it"
require_exit 0 "$OUT"
expect_grep 'stage 4 \(post-merge ops, ops-post@staging\)' "$OUT" "stages 4-6 run for ops-post@staging"
expect_grep 'gate:ops-post@staging -> gate:ops-post@staging-passed' "$OUT" "ops-post@staging passes"
refuse_grep 'ops-post@prod\) …' "$OUT" "the stage went on to ops-post@prod before the tester instance"
expect_grep 'next: fr tester gate --run run-p' "$OUT" "the stage hands tester@staging to the tester walker"
refuse_grep 'FAKE-FORGE pr_create' "$OUT" "housekeeping PR opened with instances held"
[ -f "$MARKS/post-staging" ] && [ ! -f "$MARKS/post-prod" ] || fail "the ops applied are not ops-post@staging's alone"

# --- 3. the release gate holds on an env instance ---------------------------------------
cat > "$work/facts.json" <<JSON
{"repo": "derio-net/fixture", "last_final": null, "since": null,
 "prs": [{"number": 5, "title": "t", "url": "u", "mergedAt": "2026-11-30T09:00:00Z",
          "headRefName": "feat/x", "labels": ["gate:ops-post@staging-passed", "gate:tester@staging", "gate:ops-post@prod", "gate:tester@prod"]}]}
JSON
run_fr out release status --from-json "$work/facts.json" --json
expect_grep 'tester@staging' "$out" "the release status names the held env instance"
expect_grep '#5|"number": 5' "$out" "the release status lists the PR as waiting"

# --- 4. fr tester gate: tester@staging, a since probe under the standing grant ----------
walk tester y "ran printed it" y
require_exit 0 "$OUT"
expect_grep 'Test Plan step 2 \(tester@staging\)' "$OUT" "the walker names the instance and the step"
expect_grep 'probe printed supports' "$OUT" "the since probe ran and supports"
refuse_grep 'Trust these probes' "$OUT" "a standing grant was asked again"
expect_grep 'gate:tester@staging -> gate:tester@staging-passed' "$OUT" "tester@staging passes"
expect_grep 'next: fr ops gate --run run-p' "$OUT" "the walker hands ops-post@prod back to the ops walker"
refuse_grep 'FAKE-FORGE pr_create' "$OUT" "housekeeping PR opened with instances held"

# --- 4b. the order: tester@prod cannot pass while ops-post@prod is held --------------------
# Step 4 is recorded by hand on the feature branch (a shortcut an operator could take), so the
# evidence is closed and the refusal is the order's alone.
(unset CI; fr closeout outcome --run run-p --step 4 --ran --evidence "by hand" --pr-head "$HEAD_SHA") >/dev/null 2>&1 \
  || fail "could not record step 4 by hand"
walk pass tester@prod
git reset -q --hard "$HEAD_SHA" && git clean -fdq   # the hand-recorded outcome is no evidence of the walk
require_exit 2 "$OUT"
expect_grep 'ops-post@prod' "$OUT" "the order refusal names the earlier instance"
refuse_grep 'gate:tester@prod-passed' "$(forge_labels)" "tester@prod passed out of order"

# --- 5. fr ops gate again: ops-post@prod, handing off to tester@prod -----------------------
walk ops y "ran prod deployed"
require_exit 0 "$OUT"
expect_grep 'stage 4 \(post-merge ops, ops-post@prod\)' "$OUT" "stages 4-6 run for ops-post@prod"
refuse_grep 'ops-post@staging\) …' "$OUT" "the ops walker redid ops-post@staging"
expect_grep 'next: fr tester gate --run run-p' "$OUT" "the stage hands tester@prod to the tester walker"

# --- 6. tester@prod: a changed probe set is asked again; `stop` records nothing ----------
walk tester y y stop
require_exit 1 "$OUT"
expect_grep 'changed since your last grant' "$OUT" "a changed probe set is shown and asked again"
expect_grep 'Test Plan step 4 \(tester@prod\)' "$OUT" "the walker is at step 4"
expect_grep 'snapshot saved' "$OUT" "the snapshot is taken when the step starts"
expect_grep 'stopped' "$OUT" "stop ends the walk"
first_start="$(printf '%s\n' "$OUT" | grep -Eo 'started [0-9T:Z-]+' | head -1)"
[ -n "$first_start" ] || fail "no step start time shown"

# --- 7. the rerun resumes at the stopped step, with its first start time ----------------
walk tester y "ran printed on prod" y
require_exit 0 "$OUT"
expect_grep 'Test Plan step 4 \(tester@prod\)' "$OUT" "the rerun resumes at step 4"
refuse_grep 'Test Plan step 2' "$OUT" "the rerun walked a recorded step"
refuse_grep 'Trust these probes' "$OUT" "the grant given before the stop was asked again"
expect_grep "$first_start" "$OUT" "the step's start time changed across the rerun"
expect_grep 'probe history supports' "$OUT" "the compare probe ran against the saved snapshot"
expect_grep 'gate:tester@prod -> gate:tester@prod-passed' "$OUT" "tester@prod passes"
expect_grep 'FAKE-FORGE pr_create head=chore/ops-p' "$OUT" "the last instance opens the housekeeping PR"

# --- the evidence is on the ops branch, never on main -----------------------------------
git --git-dir "$ORIGIN" log --format=%s chore/ops-p | grep -q 'closeout' || fail "no outcome on the evidence branch"
if git --git-dir "$ORIGIN" log --format=%s main | grep -Eq 'closeout|chore\((tester|ops)\)'; then
  fail "evidence reached main"
fi
# the fake queue's landing is a merge commit of HEAD_SHA's tree; nothing after it reached main
[ "$(git --git-dir "$ORIGIN" rev-parse 'main^{tree}')" = "$(git --git-dir "$ORIGIN" rev-parse "$HEAD_SHA^{tree}")" ] \
  && [ "$(git --git-dir "$ORIGIN" rev-parse 'main^2')" = "$HEAD_SHA" ] || fail "main moved"
[ "$(git rev-parse feat/x)" = "$HEAD_SHA" ] || fail "evidence reached the PR head"

echo "ok: tester-gate-walk"
