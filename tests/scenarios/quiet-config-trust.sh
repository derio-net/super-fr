#!/usr/bin/env bash
# Real installed CLI, no inherited credentials or git configuration. The only
# transport permitted is a local upload/receive-pack pair, never a network ssh.
set -eu
if [ "$#" = 0 ]; then
  exec env -i PATH="$PATH" bash "$0" isolated
fi
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
world="$(mktemp -d)"
world="$(cd "$world" && pwd -P)"  # macOS temp roots can be reached through /var.
trap 'rm -rf "$world"' EXIT
export HOME="$world/home" GH_CONFIG_DIR="$world/gh-config" PATH="$world/bin:$PATH"
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL=ssh
export GIT_SSH_VARIANT=ssh GIT_SSH_COMMAND="$world/bin/local-ssh" BARE="$world/demo.git"
mkdir -p "$HOME" "$world/bin" "$GH_CONFIG_DIR"
cat > "$world/bin/local-ssh" <<'SH'
#!/bin/sh
for last do :; done
case "$last" in
  "git-upload-pack 'demo/demo.git'") exec git-upload-pack "$BARE" ;;
  "git-receive-pack 'demo/demo.git'") exec git-receive-pack "$BARE" ;;
  *) exit 128 ;;
esac
SH
cat > "$world/bin/gh" <<'SH'
#!/bin/sh
set -eu
[ "$1 $2 $3" = 'api --hostname github.com' ] && [ "$#" = 4 ] || exit 1
case "$4" in
  user) echo '{"login":"demo","type":"User","id":42}' ;;
  repos/demo/demo) echo '{"full_name":"demo/demo","private":true,"visibility":"private","id":55,"owner":{"login":"demo","type":"User","id":42},"default_branch":"stable","disabled":false,"archived":false}' ;;
  repos/demo/demo/branches/fr-config|repos/demo/demo/branches/stable)
    branch=${4##*/}
    sha=$(git --git-dir="$BARE" rev-parse "refs/heads/$branch")
    printf '{"name":"%s","protected":false,"commit":{"sha":"%s"}}\n' "$branch" "$sha" ;;
  repos/demo/demo/rules/branches/fr-config|repos/demo/demo/rules/branches/stable) echo '[]' ;;
  *) exit 1 ;;
esac
SH
chmod +x "$world/bin/gh" "$world/bin/local-ssh"
. "$here/_common.sh"
scenario_require_fresh_repo
git init --bare -q -b stable "$BARE"
git checkout -qb stable
git commit -q --allow-empty -m product
git remote add origin git@github.com:demo/demo.git
git push -q origin stable
git remote set-head origin stable
git checkout -q --orphan fr-config
mkdir .fr
printf 'schema: 1\nplacement: quiet\n' > .fr/settings.yaml
printf 'gate_checks: [verify]\ntests: ci\n' > .fr/ci.yaml
printf 'timeout_seconds: 31\n' > .fr/ops.yaml
printf 'schema_version: 3\nprofiles:\n  dev:\n    purpose: dev\n    ops: true\ndefault: dev\n' > .fr/profiles.yaml
git add .fr
git commit -qm configuration
git push -q origin fr-config
sha=$(git rev-parse HEAD)
git checkout -q stable
py="$(candidate_python)"
check() {
  "$py" -I - "$1" <<'PY'
import sys
from pathlib import Path
from fr.isolation.types import profiles_config
from fr.run.ci_evidence import load_gate_checks
from fr.ops.load import load_ops_config, OpsLoadError
root = Path.cwd()
trusted = sys.argv[1] == 'yes'
assert profiles_config(root)['profiles']['dev'].get('ops', False) is trusted
assert load_gate_checks(root) == (['verify'] if trusted else None)
try:
    ops = load_ops_config(root)
except OpsLoadError as exc:
    assert not trusted and 'not protected' in str(exc), exc
else:
    assert trusted and ops.timeout_seconds == 31
PY
}
check no
out=$(fr settings trust)
expect_grep "neither.*$sha" "$out" 'inspect does not grant'
if fr settings trust --grant --expect "${sha:0:12}"; then fail 'short SHA accepted'; fi
out=$(fr settings trust --grant --expect "$sha")
expect_grep "owner grant.*$sha" "$out" 'exact commit accepted'
check yes
git checkout -q fr-config
git commit -q --allow-empty -m moved
git push -q origin fr-config
git checkout -q stable
check no
fr settings trust --grant --expect "$(git rev-parse origin/fr-config)"
check yes
fr settings trust --revoke
check no
echo 'ok: quiet-config-trust'
