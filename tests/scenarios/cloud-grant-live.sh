#!/usr/bin/env bash
# Row cloud-grant-live-walk (spec 2026-12-batch-cloud-worker-adoption R6, R12, R14): the
# operator-led walk in a real, disposable Claude Code Cloud session, before merge, from a
# pre-release of this branch. It prints the walk and records the operator's verdict; it starts
# no session, signs nothing, sends nothing and removes nothing itself.
set -euo pipefail
instructions() {
cat <<'WALK'
OWED: operator-led Cloud worker grant walk (Refs #2289), before merge, on a pre-release.
Use a disposable GitHub repository under the quiet placement and a disposable Cloud
environment. Never a production repo or batch. Record versions and REDACTED evidence:
no hostname, session id, token or private repo name beyond what a check needs.

1. List your public key: a reviewed PR to the disposable repo's `fr-config` adding
   `operator namespaces="fr-worker-grant" <your public key>` to `.fr/worker-signers`;
   merge it under the branch's pull-request rule. Record the commit.
2. Install the pre-release of this branch in the disposable environment's setup script
   (`fr cloud setup-script` from that pre-release). Record `fr --version` in the session.
3. Start ONE Cloud session yourself, on the batch branch, with the /fr-goal brief fr
   renders for the claude-cloud runner. Observe: the preflight runs
   `cd /tmp && fr cloud doctor --repo <checkout>`; `fr isolation up` refuses and the
   worker ends its turn BLOCKED with the grant request as needs_action.
4. On your own machine, in a clone of the disposable repo: `fr isolation grant sign
   --request <word> --key <your key> --session <the session you started> --branch
   <its branch>`; confirm at the terminal; paste the printed line into the session.
5. Observe adoption in place: `.fr-isolation` says `mode: granted`, `git worktree list`
   shows one checkout of the branch, HEAD unchanged. Record the origin's form
   (github.com URL, or the loopback proxy's shape, host redacted) and the session id a
   hook sees (`CLAUDE_CODE_REMOTE_SESSION_ID`, prefix and length only).
6. Let the worker deliver a DRAFT PR. Record the push destination (the branch on the
   disposable repo) and that no other checkout or branch was edited.
7. Resume the same session: it continues with no new grant. Then a REBUILT machine (a
   resumed session whose container was recreated, marker gone): the same grant adopts
   the new checkout at the same path. A NEW session needs a new grant: observe the refusal.
8. `fr isolation down --branch <branch>` in the session: the checkout, its branch and its
   files stay. Close only the disposable session and PR you made.

Save a redacted observation log for EVERY step. Leave the row unverified on any failure
or missing observation. Passing instruction tests are NOT live evidence; only the
operator records a verdict.
WALK
}
case "${1:-}" in
  ""|--record-verdict) ;;
  *) echo 'Usage: cloud-grant-live.sh [--record-verdict]' >&2; exit 2 ;;
esac
# A verification walk captures stdout/stderr and supplies no scenario arguments: the
# verdict is read from the controlling terminal only, never from stdin.
if { exec 3<>/dev/tty; } 2>/dev/null && [ -t 3 ]; then
  instructions >&3
  printf 'Observed EVERY step? Type PASS or FAIL: ' >&3
  IFS= read -r verdict <&3 || { echo 'Operator verdict unavailable; walk remains owed.' >&2; exit 2; }
  printf 'Path to the redacted observation log: ' >&3
  IFS= read -r log <&3 || { echo 'Observation log unavailable; walk remains owed.' >&2; exit 2; }
  [ -f "$log" ] && [ -s "$log" ] || { echo 'Nonempty observation log required.' >&2; exit 2; }
  [ "$verdict" = PASS ] || { echo 'Live walk failed or remains owed.' >&2; exit 1; }
  echo "operator verdict: PASS; evidence: $log (record via acceptance CLI)"
else
  instructions
  if [ "${1:-}" = --record-verdict ]; then
    echo 'Operator verdict requires an interactive terminal.' >&2
    exit 2
  fi
  exit 3 # printing instructions is never a passing live walk
fi
