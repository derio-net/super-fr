#!/bin/sh
# Quiet dispatch from a default-branch checkout. Only the forge and runner are doubles.
[ -n "${BASH_VERSION:-}" ] || exec bash "$0" "$@"
here="$(cd "$(dirname "$0")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
set -e
fixture_home="$(mktemp -d)" || fail "cannot create quiet fixture home"
trap 'rm -rf -- "$fixture_home"' EXIT
export HOME="$fixture_home"
export FR_REPOS_DIR="$HOME/bridge"
origin="$HOME/origin.git"
git init -q --bare -b main "$origin"
git symbolic-ref HEAD refs/heads/main
git remote add origin "$origin"
echo seed > README
git add README
git commit -qm seed
git push -qu origin main
git remote set-head origin main >/dev/null
quiet_clone
mkdir -p "$FR_REPOS_DIR"
git clone -q --branch fr "$origin" "$HOME/author"
"$(candidate_python)" -I - "$here/../.." <<'PY'
import os
import shutil
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import yaml
import fr
import fr_dispatch
from fr.cli import app
from fr.commands import apply_cmd
from fr_dispatch import discover_plans, tick
from typer.testing import CliRunner

# Import only the test doubles from the source checkout, never its packages.
src = Path(sys.argv[1]).resolve()
for mod in (fr, fr_dispatch):
    assert Path(mod.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()), mod.__name__
sys.path.append(str(src))
from tests.unit.fakes import FakeGhClient
from tests.unit.test_tick_workitem import FakeRunner


def git(cwd, *args):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True).strip()


repo = 'example/work'
author = Path.home() / 'author'
bridge = Path(os.environ['FR_REPOS_DIR']) / 'work'
base = git('.', 'rev-parse', 'HEAD')
for n in (1, 2):
    fid = f'2026-03-job-{n}'
    root = author / f'features/2026-03/job-{n}'
    plan = root / 'plans/tasks'
    shutil.copytree(src / 'tests/unit/fixtures/v2_plan_minimal', plan)
    (root / 'feature.yaml').write_text(f'fr_schema: 1\nbranch: feat/job-{n}\nbase: {base}\n')
    (root / 'spec.md').write_text(f'# Spec {n}\n')
    (plan / '_meta.yaml').write_text(yaml.safe_dump(dict(schema_version=2, plan=fid+'--tasks',
        target_repo=repo, spec=fid, created='2026-03-01')))
    (plan / '_prose.md').write_text(f'Pushed plan {n}\n')
git(author, 'add', '-A')
git(author, 'commit', '-qm', 'publish both')
git(author, 'push', '-q', 'origin', 'fr')
git('.', 'fetch', '-q', 'origin', 'fr')
git('.', 'clone', '-q', str(Path.home() / 'origin.git'), str(bridge))
before = git(bridge, 'worktree', 'list')
forge = FakeGhClient()
runner = FakeRunner()
runner.name = 'cncd'
cli = CliRunner()
with patch.object(apply_cmd, '_make_gh_client', return_value=forge):
    # The same path at a different version is not a reachable input.
    (root / 'spec.md').write_text('only here')
    wrong = cli.invoke(app, ['apply', str(plan), '--to', 'cncd', '--yes'])
    assert wrong.exit_code and 'origin/fr' in wrong.output and not forge.issues, wrong.output
    result = cli.invoke(app, ['apply', '--all', '--to', 'cncd', '--yes'])
    assert result.exit_code == 0, (result.output, result.exception)
assert len(forge.issues) == 2 and not discover_plans(repo, forge)
git(bridge, 'fetch', '-q', 'origin')
plans = discover_plans(repo, forge)
assert len(plans) == 2
for plan in plans:
    report = tick(plan, forge, runner)
    assert report.synced == 1 and not report.errors, report
assert [item.payload['plan'].snapshot.spec_text for item in runner.dispatched] == ['# Spec 1\n', '# Spec 2\n']
assert all(ref.ref == 'fr' for item in runner.dispatched for ref in item.inputs)
assert not discover_plans(repo, forge)
assert git(bridge, 'worktree', 'list') == before and not git(bridge, 'status', '--porcelain')
assert git(bridge, 'ls-files') == 'README'
PY
echo 'ok: quiet-default'
