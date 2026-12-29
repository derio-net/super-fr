#!/usr/bin/env bash
# Row cloud-grant-live-walk (spec 2026-12-batch-cloud-worker-adoption R6, R12, R14): the
# operator-led walk in a real, disposable Claude Code Cloud session, before merge, from a
# pre-release of this branch. It prints what to observe and records the operator's verdict;
# `fr ops` (phase pre-merge) runs the walk's commands, through `--setup-script` and `--brief`.
# It starts no session, signs nothing, sends nothing and removes nothing itself.
set -euo pipefail
instructions() {
cat <<'WALK'
OWED: operator-led Cloud worker grant walk (Refs #2289), before merge, on a pre-release.
Run it through `fr ops gate --run 2026-12-batch-cloud-worker-adoption --yes --gate ops-pre`:
its ops hold every command (the pre-release, the setup script, the brief, the cleanup).
This list is what to observe and record, part by part. Use a disposable GitHub repository
under the quiet placement and a disposable Cloud environment, never a production repo or
batch. Record versions and REDACTED evidence: no hostname, session id, token or private
repo name beyond what a check needs.

1. Fresh worker: the batch branch was selected before the first message was sent. The
   session's `fr --version` (the pre-release), that `fr isolation grant --help` works
   there, and that the hook library the session loads has `_fr_grant_check`. ONE test edit
   was refused by the hook before the grant. The preflight ran `fr cloud doctor --repo
   <checkout>` and its `fr` line passed; `fr isolation up` refused and the worker ended its
   turn BLOCKED with the grant request as needs_action. Keep that request word.
2. Sign: `fr --version` on your own machine, with `fr isolation grant` present. The session
   and branch you gave came from your launch, not the worker's text; the confirmation
   showed every field and the signer's name; one grant line was printed.
3. Adoption: `.fr-isolation` says `mode: granted`, `git worktree list` shows one checkout
   of the branch, HEAD unchanged, and the same test edit is now allowed. The origin's form (github.com URL, or the loopback
   proxy's shape, host redacted) and the session id a hook sees
   (`CLAUDE_CODE_REMOTE_SESSION_ID`, prefix and length only).
4. Draft PR: the worker delivered a DRAFT PR; the push went to the branch on the
   disposable repo, and no other checkout or branch was edited.
5. Resume: the same session, resumed, continued with no new grant.
6. Rebuild: a resumed session whose container was recreated (marker gone); the same
   grant adopted the new checkout at the same path.
7. Expiry: with a grant of one hour expired and an unpushed commit in the checkout,
   edits were refused. The FIRST request word, signed again and pasted, adopted the
   checkout, and the commit stayed.
8. New session: a new session was refused with the old grant and asked for a new one.
9. Down: after `fr isolation down`, the checkout, its branch and its files stayed.

Save a redacted observation log for EVERY part. Leave the row unverified on any failure
or missing observation. Passing instruction tests are NOT live evidence; only the
operator records a verdict.
WALK
}
setup_script() {
cat <<'SETUP'
#!/usr/bin/env bash
set -euo pipefail
TAG='@TAG@'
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
[ -d "$src/.git" ] || git clone --quiet https://github.com/derio-net/super-fr "$src"
git -C "$src" fetch --quiet origin "refs/tags/$TAG:refs/tags/$TAG"
git -C "$src" checkout --quiet --detach "$TAG"
FR_REQUIRE_PLUGIN=1 FR_INSTALL_SKIP_PREFLIGHT=1 bash "$src/scripts/install.sh"
grep -qs '^api: rest' "$HOME/.config/fr/forge.yaml" || echo 'api: rest' >> "$HOME/.config/fr/forge.yaml"
# >>> marketplace pin
# install.sh registers the marketplace from GitHub, and Claude Code re-fetches it from there
# when a session starts: main's hooks would replace this pre-release's. Registered as this
# checkout (a directory source), its plugins load in place from "$src/plugins".
settings="$HOME/.claude/settings.json"
known="$HOME/.claude/plugins/known_marketplaces.json"
installed="$HOME/.claude/plugins/installed_plugins.json"
now=$(date -u +%Y-%m-%dT%H:%M:%S.000Z)
[ -f "$known" ] || echo '{}' > "$known"
jq --arg src "$src" \
  '.extraKnownMarketplaces["derio-net--super-fr"] = {"source": {"source": "directory", "path": $src}}' \
  "$settings" > "$settings.tmp"
mv "$settings.tmp" "$settings"
jq --arg src "$src" --arg now "$now" \
  '.["derio-net--super-fr"] = {"source": {"source": "directory", "path": $src}, "installLocation": $src, "lastUpdated": $now}' \
  "$known" > "$known.tmp"
mv "$known.tmp" "$known"
# The proof: both registrations name the checkout, and the hook library Claude Code loads,
# the plugin folder and the recorded install alike, has the grant check.
jq -e --arg src "$src" \
  '.extraKnownMarketplaces["derio-net--super-fr"].source == {"source": "directory", "path": $src}' \
  "$settings" > /dev/null
jq -e --arg src "$src" \
  '.["derio-net--super-fr"] | .source == {"source": "directory", "path": $src} and .installLocation == $src' \
  "$known" > /dev/null
grep -q _fr_grant_check "$src/plugins/super-fr/hooks/lib/fr-isolation-decision.sh"
loads=$(jq -er '.plugins["super-fr@derio-net--super-fr"][0].installPath' "$installed")
grep -q _fr_grant_check "$loads/hooks/lib/fr-isolation-decision.sh"
# <<< marketplace pin
SETUP
}
usage() {
  echo 'Usage: cloud-grant-live.sh [--record-verdict]
       cloud-grant-live.sh --setup-script <rc/<branch-slug>/<sha12>>
       cloud-grant-live.sh --brief <owner/repo> <issue number> <batch id>' >&2
  exit 2
}
case "${1:-}" in
  --setup-script)
    # The disposable Cloud environment's setup script for this pre-release: install.sh
    # installs a checkout as it is only with FR_INSTALL_SKIP_PREFLIGHT=1 (its preflight
    # accepts main or a v* tag, never an rc/ tag), and `fr cloud setup-script` installs the
    # newest stable release instead.
    [ "$#" -eq 2 ] || usage
    [[ $2 =~ ^rc/[A-Za-z0-9][A-Za-z0-9._-]*/[0-9a-f]{12}$ ]] || {
      echo "not a pre-release tag (rc/<branch-slug>/<sha12>): $2" >&2
      exit 2
    }
    script=$(setup_script)
    printf '%s\n' "${script/@TAG@/$2}"
    exit 0
    ;;
  --brief)
    # The worker brief fr renders for the claude-cloud runner: a one-issue goal batch.
    [ "$#" -eq 4 ] || usage
    [[ $2 =~ ^[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9._-]{1,100}$ ]] || {
      echo "not an owner/repo: $2" >&2
      exit 2
    }
    [[ $3 =~ ^[1-9][0-9]{0,8}$ ]] || { echo "not an issue number: $3" >&2; exit 2; }
    [[ $4 =~ ^[a-z][a-z0-9-]{0,39}$ ]] || { echo "not a batch id: $4" >&2; exit 2; }
    root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
    cd "$root"
    exec uv run --quiet python - "$2" "$3" "$4" <<'PY'
import sys

from fr.real_ghclient import RealGhClient
from fr.triage.batch_dispatch import render_brief, worker_remedy
from fr.triage.model import Facts, Issue, Judgements, issue_key

repo, number, batch_id = sys.argv[1], int(sys.argv[2]), sys.argv[3]
key = issue_key(repo, number)
title = "Cloud worker grant walk"
judgements = Judgements.model_validate(
    {
        "schema": 2,
        "tiers": [{"n": 1, "title": "Now"}],
        "issues": {key: {"tier": 1}},
        "batches": [{"id": batch_id, "title": title, "ids": [key], "skill": "goal"}],
    }
)
facts = Facts(
    viewer="operator",
    schema=22,
    scope=repo.replace("/", "--"),
    kind="repo",
    collected_at="2026-12-29T00:00:00+00:00",
    repos=[repo],
    issues=[
        Issue(
            repo=repo,
            number=number,
            title=title,
            state="open",
            url=f"https://github.com/{repo}/issues/{number}",
            author_association="OWNER",
        )
    ],
)
print(
    render_brief(
        judgements.batches[0],
        judgements,
        facts,
        repo=repo,
        closing_refs=[RealGhClient().closing_ref(repo, number)],
        reserved_version=None,
        runner="claude-cloud",
        remedy=worker_remedy(),
    )
)
PY
    ;;
  ""|--record-verdict) ;;
  *) usage ;;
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
