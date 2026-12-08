#!/usr/bin/env bash
# Row consumer-pipeline-migrates (spec 2026-12-02-consumer-ci-pin R2-R4, R8): a consumer
# repo whose acceptance pipeline was scaffolded before the pin installs fr from `@main` and
# checks out shallow. `fr migrate artifacts` lists it, `fr acceptance check` fails naming
# it and the fix, `fr migrate artifacts --yes` pins the install to the installed fr's
# release and adds full history, and once that is committed the check passes.
# Portable: no GNU-only flags (no `sed -i`; BSD/macOS and GNU userlands alike).
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo

# Hermetic pin, as acceptance-reports-derived-published.sh: a local bare repo holds the
# installed fr's release tag and a scratch HOME's gitconfig rewrites the super-fr URL to it.
world="$(cd "$(mktemp -d)" && pwd -P)"
export HOME="$world/home"; mkdir -p "$HOME"
version="$(fr --version | grep -Eo '[0-9]+\.[0-9]+\.[0-9]+(rc[0-9]+)?' | head -1)"
[ -n "$version" ] || fail "no version from fr --version"
tag="v$(printf '%s' "$version" | sed -E 's/^([0-9]+\.[0-9]+\.[0-9]+)rc([0-9]+)$/\1-rc.\2/')"
git init -q "$world/seed" || fail "seed repo"
git -C "$world/seed" -c user.name=s -c user.email=s@example.invalid commit -q --allow-empty -m release || fail "seed commit"
git -C "$world/seed" -c user.name=s -c user.email=s@example.invalid tag -a "$tag" -m "$tag" || fail "annotated tag"
sha="$(git -C "$world/seed" rev-parse "$tag^{commit}")"
git clone -q --bare "$world/seed" "$world/super-fr.git" || fail "bare repo"
printf '[url "file://%s"]\n\tinsteadOf = https://github.com/derio-net/super-fr\n' "$world/super-fr.git" > "$HOME/.gitconfig"

# No forge is reachable: a token that cannot authenticate, whatever the machine has.
export GH_TOKEN=scenario-no-forge-token GITHUB_TOKEN=scenario-no-forge-token
git symbolic-ref HEAD refs/heads/main || fail "name the default branch main"
git remote add origin https://github.com/example-org/widgets.git || fail "remote"
printf '# widgets\n' > README.md
run_fr out acceptance init
require_exit 0 "$out"

# The pipeline as fr scaffolded it before the pin: `@main`, and a checkout with no history.
wf=".github/workflows/acceptance-report.yml"
mkdir -p .github/workflows
cat > "$wf" <<'YAML'
name: acceptance-report

on:
  pull_request: {}
  push:
    branches: ["**"]

permissions:
  contents: read

jobs:
  matrix:
    runs-on: ubuntu-latest
    timeout-minutes: 10
    steps:
      - uses: actions/checkout@v7
      - uses: astral-sh/setup-uv@v5
      - name: Install fr
        run: uv tool install "git+https://github.com/derio-net/super-fr@main#subdirectory=packages/fr"
      - name: Check matrix (gate — failing rows fail here)
        run: fr acceptance check
YAML
git add -A && git commit -qm seed || fail "seed commit"
git checkout -qb feat/pin || fail "work off the default branch"

unset FR_SKIP_MIGRATION
run_fr out migrate artifacts
require_exit 0 "$out"
expect_grep "consumer-pipeline" "$out" "the dry run names the kind"
expect_grep "acceptance-report.yml" "$out" "the dry run lists the pipeline"

out="$(FR_SKIP_MIGRATION=1 fr acceptance check --no-fetch 2>&1)"; RC=$?
[ "$RC" -ne 0 ] || fail "check passed over an @main pipeline: $out"
expect_grep "$wf: installs fr unpinned" "$out" "check names the file"
expect_grep "checks out shallow" "$out" "check names the shallow checkout"
expect_grep 'fr migrate artifacts --yes' "$out" "check names the fix"

run_fr out migrate artifacts --yes
require_exit 0 "$out"
workflow="$(cat "$wf")"
case "$workflow" in
  *"super-fr@$sha#subdirectory=packages/fr\"  # $tag"*) ;;
  *) printf '%s\n' "$workflow" >&2; fail "the workflow does not pin fr to $tag ($sha)" ;;
esac
expect_grep 'fetch-depth: 0' "$workflow" "the checkout gets full history"
refuse_grep 'super-fr@main' "$workflow" "no @main install is left"

git add -A && git commit -qm "chore: migrate the pipeline" || fail "commit the migration"
out="$(FR_SKIP_MIGRATION=1 fr acceptance check --no-fetch 2>&1)"; RC=$?
require_exit 0 "$out"
refuse_grep 'installs fr unpinned|checks out shallow' "$out" "the migrated pipeline passes"

echo "ok: consumer-ci-pin"
