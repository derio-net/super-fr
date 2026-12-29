#!/usr/bin/env bash
# Row cloud-grant-refuses-unproven (spec 2026-12-batch-cloud-worker-adoption R7-R10): with the
# real Claude Code edit guard and the installed fr, a checkout gets no write authority from an
# ordinary clone, another session, a driver, a marker or grant copied to another checkout or
# repo, an expired grant, an unlisted signer, or a marker without a grant (Cloud variables or
# container evidence beside it or not). Each refusal, of an edit and of `fr run start`, names
# what does not match. An adopted checkout refuses another branch (R10).
set -u
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_grant_fixture.sh"
hooks="$(cd "$here/../../plugins/super-fr/hooks" && pwd)"
grant_world
operator="$world/operator"
grant_clone "$operator" "$GITHUB_URL"
worker="$world/worker/widgets"
grant_clone "$worker" "$GITHUB_URL"
WORKER=(CLAUDE_CODE_REMOTE=true "CLAUDE_CODE_REMOTE_SESSION_ID=$SESSION")

# edit <checkout> [VAR=value...]: EDIT is the edit guard's answer to an edit of work.txt there.
edit() {
  local top="$1"; shift
  EDIT="$(printf '{"tool_name":"Edit","tool_input":{"file_path":"%s/work.txt"}}' "$top" |
    env "$@" bash "$hooks/fr-isolation-required.sh")" || fail "the edit guard failed: $EDIT"
}

# refused <checkout> <edit pattern> <run pattern> <what> [VAR=value...]: an edit and `fr run
# start` there are both refused, each naming the mismatch.
refused() {
  local top="$1" on_edit="$2" on_run="$3" what="$4" out
  shift 4
  edit "$top" "$@"
  expect_grep '"permissionDecision": ?"deny"' "$EDIT" "$what: the edit is refused"
  expect_grep "$on_edit" "$EDIT" "$what: the edit's refusal names it"
  # shellcheck disable=SC2086  # RUN_FLAG: one optional word
  out="$(cd "$top" && env "$@" fr run start fr-goal --branch feat/x ${RUN_FLAG:-} 2>&1)"; RC=$?
  [ "$RC" -ne 0 ] || fail "$what: fr run start went ahead: $out"
  expect_grep "$on_run" "$out" "$what: fr run start names it"
}

# regrant <checkout> <issued> <expires> <key> <signer>: the marker's grant replaced by one for
# the same request, issued and expiring that many seconds from now, signed here.
regrant() {
  "$(candidate_python)" - "$@" <<'PY' || fail "regrant $*"
import json, sys, time
from pathlib import Path
from fr.isolation import grant as g
top, start, end, key, signer = sys.argv[1:6]
path = Path(top) / ".fr-isolation"
marker = json.loads(path.read_text())
held = g.Grant.parse(marker["grant"]["text"])
now = int(time.time())
fields = {**held.__dict__, "id": "00000000000000ff", "issued": now + int(start), "expires": now + int(end)}
marker["grant"] = g.sign_text(g.Grant(**fields).text, Path(key), signer).marker()
path.write_text(json.dumps(marker, indent=2) + "\n")
PY
}

# The worker adopts its checkout with the operator's grant: edits are open.
cd "$worker" || fail "cd $worker"
grant_request "$worker"
grant_sign "$operator" "$REQUEST"
[ "$RC" = 0 ] && [ -n "$SIGNED" ] || fail "the operator's signing: $OUT"
run_cloud out isolation up --branch feat/x --grant "$SIGNED"
require_exit 0 "$out"
edit "$worker" "${WORKER[@]}"
[ -z "$EDIT" ] || fail "a valid grant: the edit was refused: $EDIT"
cp .fr-isolation "$world/marker.json"

# An ordinary base clone: no marker, no grant.
base="$world/base/widgets-base"  # its own name: quiet worktrees are keyed by it
grant_clone "$base" "$GITHUB_URL"
refused "$base" "not inside an fr-isolation workspace" "worker grant" "an ordinary clone" \
  "${WORKER[@]}"

# Another session, and a driver with no Cloud session at all.
refused "$worker" "for session" "for session" "another session" \
  CLAUDE_CODE_REMOTE=true CLAUDE_CODE_REMOTE_SESSION_ID=cse_someone_else
refused "$worker" "not a Claude Code Cloud session" "not a Claude Code Cloud session" "a driver"

# The marker copied to another checkout (with the signer list fr verified there too), as it
# is and with its toplevel rewritten.
copy="$world/copy/widgets-copy"
grant_clone "$copy" "$GITHUB_URL"
git -C "$copy" update-ref refs/fr/worker-signers "$(git -C "$worker" rev-parse refs/fr/worker-signers)" ||
  fail "the verified list in the copy"
cp "$world/marker.json" "$copy/.fr-isolation"
refused "$copy" "copied" "copied" "a copied marker" "${WORKER[@]}"
sed "s|\"toplevel\": \"$worker\"|\"toplevel\": \"$copy\"|" "$world/marker.json" > "$copy/.fr-isolation"
refused "$copy" "for the checkout" "for the checkout" "a grant copied to another checkout" \
  "${WORKER[@]}"

# Another repo behind the same checkout (offline: the fixture serves no such origin).
git -C "$worker" remote set-url origin "git@github.com:derio-net/other.git"
RUN_FLAG=--no-fetch refused "$worker" "for repo" "for repo" "another repo" "${WORKER[@]}"
git -C "$worker" remote set-url origin "$GITHUB_URL"

# An expired grant, and one from a signer the list does not name.
regrant "$worker" -7200 -60 "$KEY" operator
refused "$worker" "expired" "expired" "an expired grant" "${WORKER[@]}"
regrant "$worker" 0 3600 "$OTHER_KEY" stranger
refused "$worker" "not listed" "not listed" "an unlisted signer" "${WORKER[@]}"

# A marker without a grant, whatever Cloud variable or container evidence is beside it.
"$(candidate_python)" -c '
import json, sys
m = json.load(open(sys.argv[1])); m.pop("grant")
json.dump(m, open(sys.argv[2], "w"))' "$world/marker.json" "$worker/.fr-isolation" ||
  fail "drop the grant"
refused "$worker" "text, signer and signature" "text, signer and signature" "no grant" \
  "${WORKER[@]}"
refused "$worker" "text, signer and signature" "text, signer and signature" \
  "no grant beside container evidence" "${WORKER[@]}" KUBERNETES_SERVICE_HOST=10.0.0.1

# R10: an adopted checkout is for its own branch only.
cp "$world/marker.json" "$worker/.fr-isolation"
edit "$worker" "${WORKER[@]}"
[ -z "$EDIT" ] || fail "the restored grant: the edit was refused: $EDIT"
out="$(env "${WORKER[@]}" fr run start fr-goal --branch feat/y 2>&1)"; RC=$?
[ "$RC" -ne 0 ] || fail "fr run start took another branch: $out"
expect_grep "for 'feat/x'" "$out" "fr run start for another branch names the adopted one"
run_cloud out isolation up --branch feat/y
require_exit 2 "$out"
expect_grep "for 'feat/x'" "$out" "up for another branch names the adopted one"
[ "$(git symbolic-ref --short HEAD)" = feat/x ] || fail "the checkout left its branch"
cd "$world" || fail "cd $world"

echo "ok: cloud-grant-refuse"
