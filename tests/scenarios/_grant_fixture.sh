# Shared by cloud-grant-sign.sh and cloud-grant-adopt.sh (sourced, never run on its own).
#
# A local origin with `main`, `fr` and a quiet `fr-config` whose `.fr/worker-signers` lists a
# throwaway key made here, two ways to reach it as a Cloud worker would (an origin spelled
# git@github.com:derio-net/widgets.git and served by a local ssh, or a loopback proxy URL
# http://127.0.0.1:<port>/git/derio-net/widgets served by `git http-backend`), and a `gh`
# that answers github.com's branch rules and tip of `fr-config` from that origin. No network,
# no inherited credentials or git configuration: the script re-executes itself under `env -i`.
#
# Use: `. "$here/_grant_fixture.sh"` first thing in the script, then `grant_world` from the
# fresh fixture repo (its cwd), which becomes the seed that pushes the origin.

if [ "${GRANT_ISOLATED:-}" != 1 ]; then
  exec env -i PATH="$PATH" HOME="${HOME:-/tmp}" GRANT_ISOLATED=1 bash "$0" "$@"
fi
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
world="$(mktemp -d)"
world="$(cd "$world" && pwd -P)"  # macOS temp roots can be reached through /var.
SLUG=derio-net/widgets
SESSION=cse_worker01
export HOME="$world/home" GH_CONFIG_DIR="$world/gh-config" PATH="$world/bin:$PATH"
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_ALLOW_PROTOCOL=ssh:http:file
export GIT_SSH_VARIANT=ssh GIT_SSH_COMMAND="$world/bin/local-ssh"
export BARE="$world/http/git/$SLUG" GRANT_RULES="$world/rules.json"
mkdir -p "$HOME" "$world/bin" "$GH_CONFIG_DIR" "$world/keys" "$(dirname "$BARE")"
cp "$here/../fixtures/github_rest/rules/pull-request-approved-dismiss-stale.json" "$GRANT_RULES"
cat > "$world/bin/local-ssh" <<'SH'
#!/bin/sh
for last do :; done
case "$last" in
  "git-upload-pack 'derio-net/widgets.git'") exec git-upload-pack "$BARE" ;;
  "git-receive-pack 'derio-net/widgets.git'") exec git-receive-pack "$BARE" ;;
  *) echo "local ssh: no such command ($last)" >&2; exit 128 ;;
esac
SH
cat > "$world/bin/gh" <<'SH'
#!/bin/sh
set -eu
[ "$1 $2 $3" = 'api --hostname github.com' ] && [ "$#" = 4 ] || { echo "gh stub: $*" >&2; exit 1; }
case "$4" in
  repos/derio-net/widgets/rules/branches/fr-config) cat "$GRANT_RULES" ;;
  repos/derio-net/widgets/branches/fr-config)
    sha=$(git --git-dir="$BARE" rev-parse refs/heads/fr-config)
    printf '{"name":"fr-config","protected":true,"commit":{"sha":"%s"}}\n' "$sha" ;;
  *) echo "gh stub: no route $4" >&2; exit 1 ;;
esac
SH
chmod +x "$world/bin/gh" "$world/bin/local-ssh"
SERVER_PID=""
trap '[ -n "$SERVER_PID" ] && kill "$SERVER_PID" 2>/dev/null; rm -rf "$world"' EXIT
. "$here/_common.sh"

KEY="$world/keys/operator"
OTHER_KEY="$world/keys/stranger"

# grant_world: the origin, pushed from the fresh fixture repo at $PWD, and the keys.
grant_world() {
  scenario_require_fresh_repo
  ssh-keygen -q -t ed25519 -N '' -C operator -f "$KEY" || fail "the test key"
  ssh-keygen -q -t ed25519 -N '' -C stranger -f "$OTHER_KEY" || fail "the stranger's key"
  git init --bare -q -b main "$BARE"
  git -C "$BARE" config http.receivepack true
  git checkout -qb main
  printf 'widgets\n' > README.md
  git add README.md && git commit -qm product || fail "seed main"
  git remote add origin "$BARE"
  git push -q origin main || fail "push main"
  git checkout -qb feat/x
  printf 'assigned\n' > work.txt
  git add work.txt && git commit -qm "the assigned revision" || fail "seed feat/x"
  git push -q origin feat/x || fail "push feat/x"
  git checkout -q --orphan fr
  git rm -rfq .
  printf 'fr\n' > notes.md
  git add notes.md && git commit -qm fr && git push -q origin fr || fail "push fr"
  git checkout -q --orphan fr-config
  git rm -rfq .
  mkdir .fr
  printf 'schema: 1\nplacement: quiet\nforge:\n  labels: off\n' > .fr/settings.yaml
  printf 'operator namespaces="fr-worker-grant" %s\n' "$(cut -d' ' -f1,2 "$KEY.pub")" \
    > .fr/worker-signers
  git add .fr && git commit -qm "fr-config: the signers" && git push -q origin fr-config \
    || fail "push fr-config"
  git checkout -q main
  ASSIGNED="$(git rev-parse feat/x)"
}

# grant_clone <dir> <origin url>: a worker's (or the operator's) clone on feat/x, its origin
# spelled <origin url>.
grant_clone() {
  git clone -q -b feat/x "$BARE" "$1" || fail "clone into $1"
  git -C "$1" remote set-url origin "$2"
  git -C "$1" fetch -q origin || fail "fetch through $2"
}

GITHUB_URL="git@github.com:$SLUG.git"

# grant_loopback: start the loopback proxy; LOOPBACK_URL is its URL of the origin.
grant_loopback() {
  "$(candidate_python)" "$here/fixtures/cloud-grant/git-http.py" "$world/http" "$world/port" &
  SERVER_PID=$!
  local i
  for i in $(seq 1 50); do [ -s "$world/port" ] && break; sleep 0.1; done
  [ -s "$world/port" ] || fail "the loopback git server did not start"
  LOOPBACK_URL="http://127.0.0.1:$(tr -d '\n' < "$world/port")/git/$SLUG"
}

# cloud <args...>: run fr as the Cloud worker of session $SESSION.
cloud() { CLAUDE_CODE_REMOTE=true CLAUDE_CODE_REMOTE_SESSION_ID="$SESSION" fr "$@"; }

# run_cloud <var> <args...>: `run_fr` for the Cloud worker.
run_cloud() {
  local __var="$1"; shift
  local __out
  __out="$(cloud "$@" 2>&1)"; RC=$?
  printf -v "$__var" '%s' "$__out"
}

# grant_request <worker dir>: REQUEST, the word `fr isolation grant request` prints there.
grant_request() {
  local out
  out="$(cd "$1" && cloud isolation grant request 2>&1)" || fail "grant request: $out"
  REQUEST="$(printf '%s\n' "$out" | grep -o 'fr-worker-request:[A-Za-z0-9_-]*' | head -1)"
  [ -n "$REQUEST" ] || fail "no request word: $out"
}

# at_terminal <answer> <args...>: run fr in a pty (a person at a terminal) with <answer>
# typed; OUT is what the terminal showed, RC the exit code.
at_terminal() {
  local answer="$1"; shift
  OUT="$(printf '%s\n' "$answer" | "$(candidate_python)" -c '
import os, pty, sys
os.environ.pop("CI", None)
sys.exit(os.waitstatus_to_exitcode(pty.spawn(sys.argv[1:])))' fr "$@" 2>&1)"; RC=$?
}

# grant_sign <operator dir> <request word> [<sign args>...]: sign at the terminal with the
# operator's key; SIGNED is the grant line it printed.
grant_sign() {
  local dir="$1" request="$2"; shift 2
  (cd "$dir" && at_terminal sign isolation grant sign --request "$request" --key "$KEY" \
    --session "$SESSION" --branch feat/x "$@"; printf '%s\n%s\n' "$RC" "$OUT") > "$world/signed"
  RC="$(head -1 "$world/signed")"
  OUT="$(tail -n +2 "$world/signed")"
  SIGNED="$(printf '%s\n' "$OUT" | grep -o 'fr-worker-grant:[A-Za-z0-9_-]*' | tail -1)"
}
