#!/bin/sh
# Fresh quiet initialization and quiet dispatch from a default-branch checkout.
# Only the forge and runner are doubles.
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

# An existing repo is not implicitly moved, even from a clone off its default branch.
git clone -q --bare "$origin" "$HOME/existing.git"
git clone -q "$HOME/existing.git" "$HOME/existing"
(
    cd "$HOME/existing"
    mkdir -p "$ART/plans"
    printf '# Existing plan\n' > "$ART/plans/previous.md"
    git add "$ART/plans/previous.md"
    git commit -qm 'existing artifact'
    git push -q origin main
    git switch -qc feature HEAD^
    before="$(git --git-dir="$HOME/existing.git" show-ref)"
    if out="$(fr settings init 2>&1)"; then
        fail "init switched a repo with existing artifacts"
    else
        RC=$?
        require_exit 2 "$out"
    fi
    expect_grep 'fr placement move --to quiet' "$out" "init gives move guidance"
    [ ! -e .fr/settings.yaml ] || fail "refused init wrote product settings"
    [ "$(git --git-dir="$HOME/existing.git" show-ref)" = "$before" ] || fail "init changed refs"
    run_fr out settings init --repo
    require_exit 0 "$out"
    [ -f .fr/settings.yaml ] || fail "--repo wrote no product settings"
    [ "$(git --git-dir="$HOME/existing.git" show-ref)" = "$before" ] || fail "--repo changed refs"
)

# Explicit initialization of a fresh clone writes only the two remote branches.
git clone -q "$origin" "$HOME/bootstrap"
(
    cd "$HOME/bootstrap"
    run_fr out settings paths --shell --no-create
    require_exit 0 "$out"
    expect_grep '^FR_PLACEMENT=repo$' "$out" "no switch means repo"
    before="$(git rev-parse HEAD)"
    run_fr out settings init
    require_exit 0 "$out"
    git show origin/fr-config:.fr/settings.yaml | grep -Fxq 'placement: quiet' ||
        fail "fresh init wrote no quiet switch"
    [ "$before" = "$(git rev-parse HEAD)" ] && [ -z "$(git status --porcelain)" ] ||
        fail "fresh init changed the product checkout"
    refs="$(git --git-dir="$origin" show-ref)"
    if out="$(fr settings init 2>&1)"; then
        fail "init replaced an existing quiet switch"
    else
        RC=$?
        require_exit 2 "$out"
    fi
    [ "$(git --git-dir="$origin" show-ref)" = "$refs" ] || fail "init changed the quiet switch"
)
git fetch -q origin fr fr-config
mkdir -p "$FR_REPOS_DIR"
git clone -q --branch fr "$origin" "$HOME/author"
"$(candidate_python)" -I - "$here/../.." <<'PY'
import json
import os
import shutil
import subprocess
import sys
from importlib.metadata import distribution
from pathlib import Path
from urllib.parse import unquote, urlparse
from unittest.mock import patch

import yaml
import fr
import fr_dispatch
from fr.cli import app
from fr.commands import apply_cmd
from fr.config import change, protection
from fr_dispatch import discover_plans, tick
from typer.testing import CliRunner

# Import only the test doubles from the source checkout, never its packages: each package
# is the one the candidate's own environment installed, as a wheel under its prefix or as
# the editable source its direct_url.json records (uv installs workspace members editable).
src = Path(sys.argv[1]).resolve()
prefix = Path(sys.prefix).resolve()
for name, mod in (("fr", fr), ("fr-dispatch", fr_dispatch)):
    dist = distribution(name)
    assert Path(dist.locate_file("")).resolve().is_relative_to(prefix), name
    file = Path(mod.__file__).resolve()
    if not file.is_relative_to(prefix):
        direct = json.loads(dist.read_text("direct_url.json") or "{}")
        assert direct.get("dir_info", {}).get("editable"), name
        assert file.is_relative_to(Path(unquote(urlparse(direct["url"]).path)).resolve()), name
sys.path.append(str(src))
from tests.unit.dispatch_pins import APPROVED, PinForge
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
# fr-config of the fictional product is protected (the captured rules reply); the pin pull
# requests are recorded, never opened.
forge.branch_rule_replies = {(repo, 'fr-config'): APPROVED}
pins = PinForge()
runner = FakeRunner()
runner.name = 'cncd'
cli = CliRunner()
with (
    patch.object(apply_cmd, '_make_gh_client', return_value=forge),
    patch.object(protection, '_origin_slug', lambda _root: repo),
    patch.object(change, 'open_pr', pins.open_pr),
    patch.object(change, 'prs_for_head', pins.prs_for_head),
):
    # The same path at a different version is not a reachable input.
    (root / 'spec.md').write_text('only here')
    wrong = cli.invoke(app, ['apply', str(plan), '--to', 'cncd', '--yes'])
    assert wrong.exit_code and 'origin/fr' in wrong.output and not forge.issues, wrong.output
    git(root, 'checkout', '--', 'spec.md')
    # The first apply only proposes each plan's dispatch pin: nothing is queued.
    proposed = cli.invoke(app, ['apply', '--all', '--to', 'cncd', '--yes'])
    assert proposed.exit_code == 2 and len(pins.opened) == 2, proposed.output
    assert not forge.issues and not forge.attempted_mutations
    # A reviewer approves both pull requests; merging them lands the pins on fr-config.
    heads = [f'origin/{head}' for head, _, _ in pins.opened]
    config = Path.home() / 'config'
    git('.', 'clone', '-q', '--branch', 'fr-config', str(Path.home() / 'origin.git'), str(config))
    git(config, 'merge', '-q', '--no-edit', *heads)
    git(config, 'push', '-q', 'origin', 'fr-config')
    git('.', 'fetch', '-q', 'origin')
    result = cli.invoke(app, ['apply', '--all', '--to', 'cncd', '--yes'])
    assert result.exit_code == 0, (result.output, result.exception)
    assert len(pins.opened) == 2  # merged pins are reused, never proposed again
    assert len(forge.issues) == 2 and not discover_plans(repo, forge, runner='cncd')
    git(bridge, 'fetch', '-q', 'origin')
    plans = discover_plans(repo, forge, runner='cncd')
    assert len(plans) == 2
    for plan in plans:
        report = tick(plan, forge, runner)
        assert report.synced == 1 and not report.errors, report
    assert not discover_plans(repo, forge, runner='cncd')
assert [item.payload['plan'].pinned.spec_text for item in runner.dispatched] == ['# Spec 1\n', '# Spec 2\n']
assert all(
    ref.ref == item.payload['plan'].pinned.commit for item in runner.dispatched for ref in item.inputs
)
assert git(bridge, 'worktree', 'list') == before and not git(bridge, 'status', '--porcelain')
assert git(bridge, 'ls-files') == 'README'
PY
# The operator's python3 drives the marketplace script. Only subprocess effects
# are intercepted; parsing and blocker rules come from the installed candidate.
export XDG_STATE_HOME="$HOME/state"
rollout() {
    python3 "$here/../unit/fixtures/adopt_quiet/offline.py" \
        "$here/../../scripts/fr-adopt-quiet.py" example-one --redacted "$@"
}
printf '%s\n' '{"example-one/a":{},"example-one/b":{},"example-one/c":{"quiet":true}}' > "$HOME/forge.json"
out="$(rollout)" || fail "offline inventory refused"
expect_grep 'listed=3' "$out" "mixed inventory"
expect_grep 'quiet without-app' "$out" "existing quiet installation"
refuse_grep 'example-one|private-|https:' "$out" "private inventory output"
[ ! -e "$XDG_STATE_HOME/fr/adopt-quiet" ] && [ ! -e "$HOME/effects" ] || fail "preview wrote state"
if out="$(rollout --yes --only example-one/a,example-one/c)"; then
    fail "a fresh init was already protected"
fi
expect_grep 'review-tip' "$out" "a fresh init owes rule review"
tip="$(python3 - "$here/../unit/fixtures/adopt_quiet/offline.py" <<'PY'
import json
import runpy
import sys
from pathlib import Path
fixture = runpy.run_path(sys.argv[1])
row = json.loads((Path.home() / "forge.json").read_text())["example-one/a"]
assert row["quiet"] and not row["rules"]
print(fixture["heads"](row)["fr-config"])
PY
)"
out="$(rollout --yes --only example-one/a,example-one/c --trust-fr-config "example-one/a=$tip")" ||
    fail "reviewed rule setup refused"
expect_grep 'completed=2 unchanged=1 pending=0 changed=1' "$out" "rule setup after review"
out="$(rollout --yes --only example-one/a,example-one/c)" || fail "direct retry refused"
expect_grep 'completed=2 unchanged=2 pending=0 changed=0' "$out" "second apply changed nothing"
[ "$(cat "$HOME/effects")" = "$(printf 'example-one/a clone\nexample-one/a init\nexample-one/a rules')" ] ||
    fail "selected adoption repeated a step or touched another repository"
echo 'ok: quiet-default'
