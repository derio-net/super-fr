#!/usr/bin/env bash
# Row gate-stages-quiet-stealth: `fr ops gate --run <id>` previews a quiet run (spec
# 2026-12-01-gate-blockers-shared R11, R14, R17). A repo set to quiet, a feature whose run
# and plan (one op) live in the feature's directory on the `fr` branch, and the base clone on
# main, which holds no run at all: the preview finds the run there, prints
# the stage list naming it, and changes nothing (no workspace, no branch, no `fr` commit).
#
# Credential free and forge free: the forge is a fake inside a small driver that runs the
# candidate's own python (as fr-ops-gate-stage.sh does); the ops profile is stubbed there.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

work="$(mktemp -d)"
export HOME="$work/home" FR_OPS_GATE_DIR="$work/gate" FR_ISOLATION_TARGET=worktree
mkdir -p "$HOME"
py="$(candidate_python)"
ORIGIN="$work/derio-net/fixture.git"

git init -q --bare -b main "$ORIGIN" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "file://localhost$ORIGIN"
echo seed > README.md
git add -A && git commit -qm seed && git push -q -u origin main || fail "seed main"
git remote set-head origin main >/dev/null || fail "origin/HEAD"
base="$PWD"
repo="$(basename "$(git rev-parse --show-toplevel)")"

run_fr out settings init --quiet
require_exit 0 "$out"

# --- the feature: its plan (one op) and its delivered run, on `fr` ----------------------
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
grep -qx 'branch: feat/x' "$feature/feature.yaml" || fail "the feature records no branch"
cat > "$feature/plans/p/ops.yaml" <<'YAML'
schema_version: 1
ops:
  - {id: post, summary: after merge, phase: post-merge, check: 'true', apply: 'true'}
YAML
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
        "plan": StepRecord(state="done", emitted={"plan": "plans/p"}),
        "deliver": StepRecord(state="done", emitted={"pr": "https://github.com/derio-net/fixture/pull/5"}),
    })))
PY
cd "$base" || fail "cd $base"
[ ! -e "$base/${ART}/runs" ] || fail "the base clone holds a run"

cat > "$work/drive.py" <<'PY'
import sys

from typer.testing import CliRunner

from fr.cli import app
from fr.commands import ops_gate_cmd


class Forge:
    def pr_view(self, repo, n):
        return {"state": "OPEN", "head_oid": "a" * 40, "head_ref": "feat/x", "base_ref": "main",
                "labels": ["gate:ops-post"], "draft": False}

    def default_branch(self, *, cwd, run=None):
        return "main"


ops_gate_cmd._interactive = lambda: True
ops_gate_cmd._forge = lambda url: Forge()
ops_gate_cmd._profile = lambda root, named: "ops"
result = CliRunner().invoke(app, ["ops", "gate", *sys.argv[1:]])
print(result.output)
if result.exception and not isinstance(result.exception, SystemExit):
    raise result.exception
sys.exit(result.exit_code)
PY
fr_before="$(git -C "$frwt" rev-parse HEAD)"
branches_before="$(git for-each-ref --format='%(refname)' | sort)"

out="$(unset CI; "$py" "$work/drive.py" --run "$run" 2>&1)"; RC=$?
require_exit 0 "$out"
refuse_grep 'not available under placement quiet|does not yet publish' "$out" \
  "the preview runs under quiet"
expect_grep "$run" "$out" "the preview names the run"
expect_grep 'PR #5' "$out" "the preview names the run's PR"
expect_grep '8\. archive' "$out" "the preview lists the stages"
expect_grep 'under placement quiet: evidence is committed on the artifact branch' "$out" \
  "the preview says where a quiet run's writes go"
expect_grep 'opens no housekeeping PR' "$out" "the preview says stage 8 opens no PR"
[ "$(git -C "$frwt" rev-parse HEAD)" = "$fr_before" ] || fail "the preview committed on fr"
[ "$(git for-each-ref --format='%(refname)' | sort)" = "$branches_before" ] \
  || fail "the preview made a branch"
[ ! -d "$HOME/.cache/fr/worktrees/$repo/chore__ops-p" ] || fail "the preview brought up a workspace"

# --- a run no feature holds is refused, naming --stealth -------------------------------
out="$(unset CI; "$py" "$work/drive.py" --run nope 2>&1)"; RC=$?
require_exit 2 "$out"
expect_grep -- '--stealth' "$out" "an unknown run names --stealth"

echo "ok: ops-gate-quiet"
