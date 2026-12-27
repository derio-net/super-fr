#!/usr/bin/env bash
# Row fr-branch-release-fragments (spec 2026-12-12-fr-branch-layout R25). The release scripts
# find a change fragment in both layouts of the `fr` branch. A quiet repo with a local bare
# origin: `fr change add` files a branch's fragment and a fork's at `features/<month>/<name>/
# change.yaml`; scripts/changes.py reads each by `branch` and `fork`, never the fork's as the
# branch's; and a fragment in the old tree, which a PR merged before the conversion left, is
# still read at the commit where `fr` stood at its own merge (each record's `frCommit`, which the
# push log gives: spec 2026-12-batch-release-fragment-pin). Nothing reaches a forge.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
base="$PWD"
scripts="$(cd "$here/../../scripts" && pwd)"
scen_py() { if command -v uv >/dev/null 2>&1; then uv run --no-project python "$@"; else python3 "$@"; fi; }

HOME="$(mktemp -d)" && export HOME
export FR_ISOLATION_TARGET=worktree
origin="$(mktemp -d)/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
repo="$(basename "$(git rev-parse --show-toplevel)")"
run_fr out settings init --quiet
require_exit 0 "$out"
trees="$HOME/.cache/fr/worktrees/$repo"
run_fr out isolation up --branch feat/widget
require_exit 0 "$out"
cd "$trees/feat__widget" || fail "no workspace"

run_fr out change add --bump minor --summary "adds the widget"
require_exit 0 "$out"
run_fr out change add --bump patch --summary "from a fork" --branch alice:feat/widget
require_exit 0 "$out"
frs="$(git --git-dir="$origin" ls-tree -r --name-only fr | grep -E '/change\.yaml$')"
expect_grep '^features/[0-9]{4}-[0-9]{2}/widget/change\.yaml$' "$frs" "the branch's fragment is in its feature"
expect_grep '^features/[0-9]{4}-[0-9]{2}/alice-widget/change\.yaml$' "$frs" "the fork's is in its own"

git fetch -q origin
cat > "$base/probe.py" <<'PY'
import importlib.util, os, subprocess, sys
from pathlib import Path
scripts, repo, origin = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
spec = importlib.util.spec_from_file_location("changes", scripts / "changes.py")
sys.path.insert(0, str(scripts))
changes = importlib.util.module_from_spec(spec); sys.modules["changes"] = changes
spec.loader.exec_module(changes)
def git(*a, **kw):
    return subprocess.run(["git", "-c", "commit.gpgsign=false", *a], cwd=repo, check=True,
                          capture_output=True, text=True, **kw).stdout.strip()
tip = git("rev-parse", "refs/remotes/origin/fr")
from datetime import UTC, datetime, timedelta
later = (datetime.now(UTC) + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
def pr(n, head, fork=None):
    d = {"number": n, "headRefName": head, "mergedAt": later, "isCrossRepository": fork is not None,
         "frCommit": tip}
    if fork:
        d["headRepositoryOwner"] = {"login": fork}
    return d
found, missing, _ = changes.load_released(repo, [pr(1, "feat/widget"), pr(2, "feat/widget", "alice")], tip)
assert not missing, missing
assert sorted((f.bump, f.summary) for f in found) == [("minor", "adds the widget"), ("patch", "from a fork")], found
# a fork nobody wrote for is not given the branch's fragment
found, missing, _ = changes.load_released(repo, [pr(3, "feat/widget", "bob")], tip)
assert not found and len(missing) == 1, (found, missing)
# an edit pushed after the merge is not read, whatever the release's fr commit
mine = [p for p in git("ls-tree", "-r", "--name-only", tip).split() if p.endswith("/widget/change.yaml")]
git("checkout", "-q", "-b", "edited", tip)
(repo / mine[0]).write_text("schema_version: 1\nbump: major\nsummary: edited after the merge\n")
git("commit", "-qam", "edit")
found, _, _ = changes.load_released(repo, [pr(1, "feat/widget")], git("rev-parse", "HEAD"))
assert [f.summary for f in found] == ["adds the widget"], found
# a PR merged before the conversion: the old tree, read at its own merge
old = changes.fr_fragment_path("feat/old")
env = {**os.environ, "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z"}
git("checkout", "-q", "--orphan", "oldtree"); git("rm", "-rqf", "."); 
Path(repo / old).parent.mkdir(parents=True, exist_ok=True)
(repo / old).write_text("schema_version: 1\nbump: major\nsummary: before the conversion\n")
git("add", "-A"); subprocess.run(["git", "-c", "commit.gpgsign=false", "commit", "-qm", "old"], cwd=repo, env=env, check=True)
oldsha = git("rev-parse", "HEAD")
old_pr = {**pr(4, "feat/old"), "mergedAt": "2026-01-02T00:00:00Z", "frCommit": oldsha}
found, missing, _ = changes.load_released(repo, [old_pr], tip)
assert not missing and [f.bump for f in found] == ["major"], (found, missing)
PY
rel="$(mktemp -d)/clone"
git clone -q "$origin" "$rel" || fail "clone"
(cd "$rel" && git config user.email t@example.com && git config user.name t && scen_py "$base/probe.py" "$scripts" "$rel" "$origin") ||
  fail "the release scripts did not find the fragments in both layouts"
echo "ok: fr-branch-release-fragments"
