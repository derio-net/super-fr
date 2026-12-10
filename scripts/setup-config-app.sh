#!/usr/bin/env bash
# Set a repo up so the configuration app opens its configuration pull requests
# (spec 2026-12-09-quiet-cutover R21-R23). Runbook: docs/merge-protection.md.
#
#   setup-config-app.sh <owner>/<repo> [--dry-run] [--yes] [--accept-single-approver]
#                                      [--app-slug SLUG]
#
# This script holds no key. Every check and write runs under YOUR credential (your own
# `gh`); the app's key is an org secret an org owner sets (below), and only the workflow
# `fr-config-change.yml` ever reads it. Steps, each a no-op ("ok: ...") when it is right:
#   1 app       the app's installation: exact permissions (contents write, pull requests
#               write, metadata read), on all repositories or on this one
#   2 workflow  a pull request that adds .github/workflows/fr-config-change.yml (this
#               checkout's scripts/workflows/fr-config-change.yml) to the default branch. REFUSED when the default branch requires an approving
#               review, unless --accept-single-approver: the app is a second identity, so
#               one person with write access could have it open a pull request against any
#               branch and approve it alone (R23)
#   3 variable  FR_CONFIG_APP_ID, the repository variable fr reads to learn the app serves
#   4 ruleset   "protect fr-config": a pull request with one approval that a later push
#               cannot keep, no force-push, no deletion, no bypass actor; only when the
#               branch `fr-config` exists
#
# With no app installed, only step 4 runs, and the script says a second reviewer must approve
# configuration pull requests (fr then opens them under your own credential).
# Every write is shown and confirmed (default no) unless --yes. --dry-run writes nothing.
set -euo pipefail
umask 077

APP_SLUG="super-fr-config"
VAR_NAME="FR_CONFIG_APP_ID"
SECRET_NAME="FR_CONFIG_APP_KEY"
WORKFLOW_REL=".github/workflows/fr-config-change.yml"
WORKFLOW_BRANCH="fr-config-app-workflow"
CONFIG_BRANCH="fr-config"
RS_NAME="protect fr-config"
WANT_PERMS='{"contents":"write","metadata":"read","pull_requests":"write"}'

HERE="$(cd "$(dirname "$0")" && pwd)"
SOURCE="$HERE/workflows/fr-config-change.yml"

repo="" dry=0 yes=0 accept=0
usage() {
  echo "usage: $0 <owner>/<repo> [--dry-run] [--yes] [--accept-single-approver] [--app-slug SLUG]" >&2
  exit 2
}
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1; shift ;;
    --yes) yes=1; shift ;;
    --accept-single-approver) accept=1; shift ;;
    --app-slug)
      [ $# -ge 2 ] || usage
      APP_SLUG="$2"
      shift 2 ;;
    -*) usage ;;
    *)
      [ -z "$repo" ] || usage
      repo="$1"
      shift ;;
  esac
done
case "$repo" in
  */*/* | /* | */ | "") usage ;;
  */*) ;;
  *) usage ;;
esac
owner="${repo%%/*}"
[ -f "$SOURCE" ] || { echo "error: $SOURCE is missing; run this script from a complete super-fr checkout or marketplace copy" >&2; exit 1; }

TMPD="$(mktemp -d)"
trap 'rm -rf "$TMPD"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

ok() { echo "ok: $*"; }
note() { echo "$*"; }

# read_json <gh api args...>: READ_OUT holds the body. Returns 0 when present, 4 on a 404.
# Any other failure stops the script: an error is never read as "absent".
READ_OUT=""
read_json() {
  local err="$TMPD/err"
  if READ_OUT="$(gh api "$@" 2>"$err" </dev/null)"; then
    return 0
  fi
  if grep -q 'HTTP 404' "$err"; then
    READ_OUT=""
    return 4
  fi
  echo "error: gh api $* failed: $(head -c 300 "$err")" >&2
  exit 1
}

gh_json() { gh api -X "$1" "$2" --input - <<<"$3" >/dev/null; } # METHOD PATH BODY

# act <description> <command...>: a write. Shown and confirmed (default no); a declined
# write stops the script so no later step runs on a half-made state.
act() {
  local desc="$1" ans=""
  shift
  if [ "$dry" -eq 1 ]; then
    echo "would: $desc"
    return 0
  fi
  echo "write: $desc"
  if [ "$yes" -ne 1 ]; then
    printf 'apply? [y/N] '
    if ! read -r ans; then
      echo
      echo "no answer (stdin closed): stopping before this write; no later step ran" >&2
      exit 1
    fi
    case "$ans" in
      y | Y | yes | YES) ;;
      *)
        echo
        echo "declined: stopping, no later step ran" >&2
        exit 1 ;;
    esac
  fi
  if ! "$@"; then
    echo "failed: $desc" >&2
    echo "Writes confirmed before this one stay applied. Fix the cause and rerun: each step reads the state first." >&2
    exit 1
  fi
}

APP_ID="" INST_ID="" HAVE_APP=0 DEFAULT_BRANCH=""

# ---- 1 app ---------------------------------------------------------------------

step_app() {
  echo "== 1 app =="
  local installs inst sel perms err="$TMPD/err"
  if ! installs="$(gh api --paginate "orgs/$owner/installations?per_page=100" </dev/null 2>"$err")"; then
    echo "error: this credential cannot read the app installations of $owner: $(head -c 300 "$err")" >&2
    echo "An org owner sees them at https://github.com/organizations/$owner/settings/installations;" >&2
    echo "run this script as an owner, or ask one to confirm $APP_SLUG is installed on $repo with" >&2
    echo "contents write, pull requests write and metadata read." >&2
    exit 1
  fi
  inst="$(jq -cs --arg s "$APP_SLUG" '[.[].installations[] | select(.app_slug == $s)][0] // empty' <<<"$installs")"
  if [ -z "$inst" ]; then
    note "no app: $APP_SLUG is not installed on $owner. Without it fr opens configuration pull requests"
    note "under your own credential, so a second reviewer must approve them: only the ruleset is created."
    return 0
  fi
  INST_ID="$(jq -r .id <<<"$inst")"
  APP_ID="$(jq -r .app_id <<<"$inst")"
  sel="$(jq -r .repository_selection <<<"$inst")"
  perms="$(jq -cS .permissions <<<"$inst")"
  if [ "$perms" != "$WANT_PERMS" ]; then
    echo "refusing: $APP_SLUG permissions are $perms; they must be exactly $WANT_PERMS." >&2
    echo "Give the app those and no more: it bypasses no rule and needs nothing else." >&2
    exit 1
  fi
  if [ "$sel" = "selected" ]; then
    local repos
    if ! repos="$(gh api --paginate "user/installations/$INST_ID/repositories?per_page=100" </dev/null 2>"$err")"; then
      echo "error: cannot read the repositories of installation $INST_ID: $(head -c 300 "$err")" >&2
      echo "An org owner sees them at https://github.com/organizations/$owner/settings/installations/$INST_ID." >&2
      exit 1
    fi
    if ! jq -es --arg r "$repo" 'any(.[].repositories[]?; .full_name == $r)' <<<"$repos" >/dev/null; then
      echo "refusing: $APP_SLUG is installed on selected repositories, and $repo is not one of them." >&2
      echo "An org owner adds it at https://github.com/organizations/$owner/settings/installations/$INST_ID." >&2
      exit 1
    fi
  fi
  HAVE_APP=1
  ok "$APP_SLUG is installed on $repo with contents write, pull requests write, metadata read"
  note "The app's key is the org secret $SECRET_NAME: an org owner sets it at"
  note "https://github.com/organizations/$owner/settings/secrets/actions with access limited to"
  note "the repositories that adopt quiet. This script never holds it."
}

# ---- 2 workflow -------------------------------------------------------------------

# requires_review: the default branch asks for an approving review, by a ruleset or by classic
# branch protection. It fails CLOSED: a read that is neither an answer nor a 404 counts as
# "requires a review", so an unreadable rule never lets the app in.
review_in() { # review_in <json>: 0 when it names a required review, also when jq cannot tell
  local rc=0
  jq -e "$2" <<<"$1" >/dev/null 2>&1 || rc=$?
  [ "$rc" -ne 1 ]
}
requires_review() {
  local rules prot err="$TMPD/err"
  if ! rules="$(gh api "repos/$repo/rules/branches/$DEFAULT_BRANCH" 2>"$err" </dev/null)"; then
    if grep -q 'HTTP 404' "$err"; then
      rules='[]'
    else
      echo "warning: could not read the rules of $DEFAULT_BRANCH ($(head -c 200 "$err")); treating it as requiring a review" >&2
      return 0
    fi
  fi
  if review_in "$rules" 'any(.[]?; .type == "pull_request" and ((.parameters.required_approving_review_count // 0) >= 1))'; then
    return 0
  fi
  if ! prot="$(gh api "repos/$repo/branches/$DEFAULT_BRANCH/protection" 2>"$err" </dev/null)"; then
    if grep -q 'HTTP 404' "$err"; then
      return 1 # a 404 on the protection is "none"
    fi
    echo "warning: could not read the branch protection of $DEFAULT_BRANCH ($(head -c 200 "$err")); treating it as requiring a review" >&2
    return 0
  fi
  review_in "$prot" '(.required_pull_request_reviews.required_approving_review_count // 0) >= 1'
}

open_workflow_pr() {
  local sha content body file_sha="$1"
  read_json "repos/$repo/git/ref/heads/$DEFAULT_BRANCH" || { echo "error: cannot read $DEFAULT_BRANCH" >&2; return 1; }
  sha="$(jq -r .object.sha <<<"$READ_OUT")"
  if read_json "repos/$repo/git/ref/heads/$WORKFLOW_BRANCH"; then
    note "the branch $WORKFLOW_BRANCH already exists: only the pull request is opened"
  else
    gh_json POST "repos/$repo/git/refs" "$(jq -n --arg r "refs/heads/$WORKFLOW_BRANCH" --arg s "$sha" '{ref: $r, sha: $s}')"
    content="$(openssl base64 -A <"$SOURCE")"
    body="$(jq -n --arg c "$content" --arg b "$WORKFLOW_BRANCH" --arg s "$file_sha" \
      '{message: "chore: add the configuration app workflow fr-config-change.yml", content: $c, branch: $b}
       + (if $s == "" then {} else {sha: $s} end)')"
    gh_json PUT "repos/$repo/contents/$WORKFLOW_REL" "$body"
  fi
  gh_json POST "repos/$repo/pulls" "$(jq -n --arg h "$WORKFLOW_BRANCH" --arg b "$DEFAULT_BRANCH" \
    '{title: "chore: add the configuration app workflow", head: $h, base: $b,
      body: "Adds `fr-config-change.yml`, which the configuration app runs to open fr'"'"'s configuration pull requests (docs/merge-protection.md). It copies a tree and runs nothing from the proposal."}')"
}

step_workflow() {
  echo "== 2 workflow =="
  local want have="" file_sha="" open
  if [ "$HAVE_APP" -eq 0 ]; then
    note "skipped: no app is installed"
    return 0
  fi
  read_json "repos/$repo"
  DEFAULT_BRANCH="$(jq -r .default_branch <<<"$READ_OUT")"
  want="$(openssl base64 -A <"$SOURCE")"
  if read_json "repos/$repo/contents/$WORKFLOW_REL?ref=$DEFAULT_BRANCH"; then
    have="$(jq -r .content <<<"$READ_OUT" | tr -d '\n')"
    file_sha="$(jq -r .sha <<<"$READ_OUT")"
  fi
  if [ "$have" = "$want" ]; then
    ok "$DEFAULT_BRANCH holds $WORKFLOW_REL"
    return 0
  fi
  read_json "repos/$repo/pulls?head=$owner:$WORKFLOW_BRANCH&state=open" || true
  open="$(jq -r 'length' <<<"${READ_OUT:-[]}")"
  if [ "$open" != "0" ]; then
    ok "a pull request from $WORKFLOW_BRANCH is already open; merge it"
    return 0
  fi
  if [ "$accept" -ne 1 ] && requires_review; then
    echo "refusing: $DEFAULT_BRANCH of $repo requires an approving review, and the configuration app is a" >&2
    echo "second identity: one person with write access could have it open a pull request against any" >&2
    echo "branch and approve that pull request alone, which removes the two-person guarantee for product code." >&2
    echo "Nothing was written. To accept that, run again with --accept-single-approver;" >&2
    echo "otherwise leave the app out: fr then opens configuration pull requests under your own credential." >&2
    exit 1
  fi
  act "open a pull request adding $WORKFLOW_REL to $DEFAULT_BRANCH" open_workflow_pr "$file_sha"
}

# ---- 3 variable -------------------------------------------------------------------

step_variable() {
  echo "== 3 variable =="
  local have
  if [ "$HAVE_APP" -eq 0 ]; then
    note "skipped: no app is installed"
    return 0
  fi
  have="$(gh variable list --repo "$repo" --json name,value </dev/null \
    | jq -r --arg n "$VAR_NAME" '[.[] | select(.name == $n)][0].value // empty')"
  if [ "$have" = "$APP_ID" ]; then
    ok "$VAR_NAME is $APP_ID"
    return 0
  fi
  act "gh variable set $VAR_NAME --body $APP_ID --repo $repo" \
    gh variable set "$VAR_NAME" --body "$APP_ID" --repo "$repo"
}

# ---- 4 ruleset --------------------------------------------------------------------

rs_body() {
  jq -n --arg n "$RS_NAME" --arg b "refs/heads/$CONFIG_BRANCH" '{
    name: $n, target: "branch", enforcement: "active",
    conditions: {ref_name: {include: [$b], exclude: []}},
    rules: [
      {type: "deletion"}, {type: "non_fast_forward"},
      {type: "pull_request", parameters: {
        required_approving_review_count: 1, dismiss_stale_reviews_on_push: true,
        require_code_owner_review: false, require_last_push_approval: true,
        required_review_thread_resolution: false}}],
    bypass_actors: []}'
}

step_ruleset() {
  echo "== 4 ruleset =="
  local list id current want
  if ! read_json "repos/$repo/branches/$CONFIG_BRANCH"; then
    note "skipped: $repo has no $CONFIG_BRANCH branch yet; run this script again after \`fr placement move --to quiet\`"
    return 0
  fi
  list="$(gh api "repos/$repo/rulesets" </dev/null)"
  id="$(jq -r --arg n "$RS_NAME" '[.[] | select(.name == $n and (.source_type // "Repository") == "Repository")][0].id // empty' <<<"$list")"
  want="$(rs_body)"
  if [ -z "$id" ]; then
    act "POST repos/$repo/rulesets $(jq -c . <<<"$want")" gh_json POST "repos/$repo/rulesets" "$want"
    return 0
  fi
  current="$(gh api "repos/$repo/rulesets/$id" </dev/null | jq -S '{name, target, enforcement, conditions, rules, bypass_actors}')"
  if [ "$current" = "$(jq -S . <<<"$want")" ]; then
    ok "'$RS_NAME' requires a reviewed pull request on $CONFIG_BRANCH with no bypass actor"
  else
    act "PUT repos/$repo/rulesets/$id $(jq -c . <<<"$want")" gh_json PUT "repos/$repo/rulesets/$id" "$want"
  fi
}

step_app
step_workflow
step_variable
step_ruleset
echo "done."
