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
2. Cut the pre-release: `fr verification prerelease --branch feat/batch-cloud-worker-adoption`
   (it pushes only the tag rc/<branch-slug>/<sha12> and prints it). `fr cloud setup-script`
   is NOT the install: its bootstrap.sh installs the newest stable release, and rc/ tags
   are no channel. Set the disposable environment's setup script to this instead, with
   TAG set to the printed tag (install.sh installs a checkout as it is only with
   FR_INSTALL_SKIP_PREFLIGHT=1; its preflight accepts main or a v* tag, never an rc/ tag):

     #!/usr/bin/env bash
     set -euo pipefail
     TAG='rc/<branch-slug>/<sha12>'
     missing=""
     for cmd in rsync jq; do command -v "$cmd" >/dev/null 2>&1 || missing="$missing $cmd"; done
     command -v ssh-keygen >/dev/null 2>&1 || missing="$missing openssh-client"
     if [ -n "$missing" ]; then apt-get update -qq; apt-get install -y -qq $missing; fi
     command -v uv >/dev/null 2>&1 || curl -LsSf https://astral.sh/uv/install.sh | sh
     export PATH="$HOME/.local/bin:$PATH"
     mkdir -p "$HOME/.claude/plugins" "$HOME/.config/fr"
     [ -f "$HOME/.claude/plugins/installed_plugins.json" ] ||
       echo '{"version":2,"plugins":{}}' > "$HOME/.claude/plugins/installed_plugins.json"
     [ -f "$HOME/.claude/settings.json" ] || echo '{}' > "$HOME/.claude/settings.json"
     src="$HOME/.cache/fr/src/super-fr-rc"
     git clone --quiet https://github.com/derio-net/super-fr "$src"
     git -C "$src" fetch --quiet origin "refs/tags/$TAG:refs/tags/$TAG"
     git -C "$src" checkout --quiet --detach "$TAG"
     FR_REQUIRE_PLUGIN=1 FR_INSTALL_SKIP_PREFLIGHT=1 bash "$src/scripts/install.sh"
     grep -qs '^api: rest' "$HOME/.config/fr/forge.yaml" || echo 'api: rest' >> "$HOME/.config/fr/forge.yaml"
     grep -q _fr_grant_check "$HOME/.claude/plugins/marketplaces/derio-net--super-fr/plugins/super-fr/hooks/lib/fr-isolation-decision.sh"

   In the session, record `fr --version` and that `fr isolation grant --help` works. The
   pre-release's version is the branch's; when a newer release exists, the brief's doctor
   line FAILs and the worker reruns the stable setup script, which replaces the pre-release:
   the walk is then void (rebase the branch on main and cut a new pre-release).
3. Start ONE Cloud session yourself, on the batch branch, with the /fr-goal brief fr
   renders for the claude-cloud runner. Observe: the preflight runs
   `cd /tmp && PATH="$HOME/.local/bin:$PATH" fr cloud doctor --repo <checkout>`; `fr
   isolation up` refuses and the worker ends its turn BLOCKED with the grant request as
   needs_action. Keep that request word: renewal signs it again.
4. On your own machine, in a clone of the disposable repo: `fr isolation grant sign
   --request <word> --key <your key> --session <the session you started> --branch
   <the branch you launched>` (add `--signer <your name in the list>` unless it is
   operator), with the session and branch from YOUR launch, never copied from the worker's
   text; confirm at the terminal; paste the printed line into the session.
5. Observe adoption in place: `.fr-isolation` says `mode: granted`, `git worktree list`
   shows one checkout of the branch, HEAD unchanged. Record the origin's form
   (github.com URL, or the loopback proxy's shape, host redacted) and the session id a
   hook sees (`CLAUDE_CODE_REMOTE_SESSION_ID`, prefix and length only).
6. Let the worker deliver a DRAFT PR. Record the push destination (the branch on the
   disposable repo) and that no other checkout or branch was edited.
7. Resume the same session: it continues with no new grant. Let the grant expire with an
   unpushed commit in the checkout (sign it with `--hours 1`), then sign the FIRST request
   word again and paste it: adoption works and the commit stays. Then a REBUILT machine (a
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
