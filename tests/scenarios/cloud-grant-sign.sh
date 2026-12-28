#!/usr/bin/env bash
# Row cloud-grant-operator-signs (spec 2026-12-batch-cloud-worker-adoption R2, R3, R5):
# only a person at a terminal, with a key the repo lists on its protected fr-config, can
# authorize a worker, and only for the session and branch they launched. The installed
# CLI, a local origin and a throwaway key (tests/scenarios/_grant_fixture.sh).
set -u
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_grant_fixture.sh"
grant_world

worker="$world/worker"
operator="$world/operator"
grant_clone "$worker" "$GITHUB_URL"
grant_clone "$operator" "$GITHUB_URL"

# The worker asks; the request gives no authority.
grant_request "$worker"
expect_grep "$ASSIGNED" "$(cd "$worker" && cloud isolation grant request 2>&1)" \
  "the request names the assigned revision"
run_fr out isolation grant request
require_exit 2 "$out"
expect_grep "Cloud session" "$out" "a request is refused outside a Cloud session"

# No terminal: an agent cannot sign.
run_fr out isolation grant sign --request "$REQUEST" --key "$KEY" --session "$SESSION" \
  --branch feat/x --repo "$operator"
require_exit 2 "$out"
expect_grep "terminal" "$out" "signing without a terminal is refused"
refuse_grep "fr-worker-grant:" "$out" "nothing is signed without a terminal"

# Another session or branch than the operator launched, or a life past 72 hours.
grant_sign "$operator" "$REQUEST" --session cse_another
[ "$RC" = 2 ] || fail "another session must be refused: $OUT"
expect_grep "session" "$OUT" "the refusal names the session"
grant_sign "$operator" "$REQUEST" --branch feat/other
[ "$RC" = 2 ] || fail "another branch must be refused: $OUT"
grant_sign "$operator" "$REQUEST" --hours 73
[ "$RC" = 2 ] || fail "a life past 72 hours must be refused: $OUT"
expect_grep "72" "$OUT" "the refusal names the limit"

# An answer other than the confirmation signs nothing.
(cd "$operator" && at_terminal no isolation grant sign --request "$REQUEST" --key "$KEY" \
  --session "$SESSION" --branch feat/x)
[ "$RC" = 2 ] || fail "another answer must sign nothing: $OUT"
refuse_grep "fr-worker-grant:[A-Za-z0-9_-]{20}" "$OUT" "no grant after another answer"

# The confirmation typed at the terminal: every field is shown, one line is printed.
grant_sign "$operator" "$REQUEST"
[ "$RC" = 0 ] || fail "signing at the terminal: $OUT"
for field in "${SESSION#cse_}" "$SLUG" "$worker" "$ASSIGNED" "feat/x"; do
  expect_grep "$field" "$OUT" "the terminal shows $field before signing"
done
[ -n "$SIGNED" ] || fail "no grant line: $OUT"
GOOD="$SIGNED"

# A key the repo does not list signs nothing a worker accepts.
(cd "$operator" && printf 'sign\n' | "$(candidate_python)" -c '
import os, pty, sys
os.environ.pop("CI", None)
sys.exit(os.waitstatus_to_exitcode(pty.spawn(sys.argv[1:])))' fr isolation grant sign \
  --request "$REQUEST" --key "$OTHER_KEY" --session "$SESSION" --branch feat/x \
  > "$world/stranger" 2>&1) || fail "the stranger's signing: $(cat "$world/stranger")"
STRANGER="$(grep -o 'fr-worker-grant:[A-Za-z0-9_-]*' "$world/stranger" | tail -1)"
run_cloud out isolation up --repo "$worker" --branch feat/x --grant "$STRANGER"
require_exit 2 "$out"
expect_grep "not listed|does not verify" "$out" "an unlisted key gives no authority"
[ ! -e "$worker/.fr-isolation" ] || fail "a refused grant wrote a marker"

# The signer list counts only while github.com enforces the rule on fr-config.
printf '[]\n' > "$GRANT_RULES"
run_cloud out isolation up --repo "$worker" --branch feat/x --grant "$GOOD"
require_exit 2 "$out"
expect_grep "not protected" "$out" "an unprotected fr-config lists nobody"
[ ! -e "$worker/.fr-isolation" ] || fail "a refused grant wrote a marker"
cp "$here/../fixtures/github_rest/rules/pull-request-approved-dismiss-stale.json" "$GRANT_RULES"

# The operator's grant, for the session and branch they launched, adopts the checkout.
run_cloud out isolation up --repo "$worker" --branch feat/x --grant "$GOOD"
require_exit 0 "$out"
expect_grep '"mode": "granted"' "$(cat "$worker/.fr-isolation")" "the checkout is adopted"

# The same grant in another session is no authority.
CLAUDE_CODE_REMOTE=true CLAUDE_CODE_REMOTE_SESSION_ID=cse_intruder \
  fr isolation exec --repo "$worker" --branch feat/x -- true > "$world/intruder" 2>&1 \
  && fail "another session ran in the adopted checkout"
expect_grep "session" "$(cat "$world/intruder")" "the refusal names the session"

echo "ok: cloud-grant-sign"
