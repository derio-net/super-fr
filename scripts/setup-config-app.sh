#!/usr/bin/env bash
# Set a repo up so the configuration app opens its configuration pull requests
# (spec 2026-12-09-quiet-cutover R21-R23). Runbook: docs/merge-protection.md.
#
#   setup-config-app.sh <owner>/<repo> [--dry-run] [--yes] [--accept-single-approver]
#                                      [--app-slug SLUG] [--key PATH] [--trust-fr-config SHA]
#   setup-config-app.sh <owner>/<repo> --rules-only [--dry-run] [--yes] [--trust-fr-config SHA]
#   setup-config-app.sh <owner>/<repo> --check [--rules-only]
#
# --rules-only runs step 6 alone: it never reads or changes the app's installation, the
# environment, the key, the workflow or the variable, so an installed app stays as it is.
# The tip review of step 6 still applies. With --check it checks the ruleset alone.
#
# --check writes nothing and asks nothing: it exits 0 only when the branch fr-config is
# protected (step 6) and, once any part of the app's setup is there (the workflow, its pull
# request's branch or the environment), every other part is too (steps 2 to 5). Its last line
# says what is missing, or that it could not check. It is the `check:` of an op whose `apply:`
# is this script. It does not compare the variable with the app's id, which only an org owner
# may read.
#
# Every check and write runs under YOUR credential (your own `gh`). The app's key is an
# ENVIRONMENT secret of this repo, in the environment `fr-config-app`, whose deployment
# branch policy allows exactly the default branch with no admin bypass: only a workflow of
# the default branch that names the environment (fr-config-change.yml) can read it. The key
# reaches only openssl (by path, to check it and to sign one short-lived JWT) and
# `gh secret set --env` (on stdin); the JWT reaches only an Authorization header that curl
# reads from a file descriptor, for one read of the app's installation on this repo. Neither
# is ever printed, logged or put in argv. Never run this with `set -x`.
# Steps, each a no-op ("ok: ...") when it is right:
#   1 app       the app's installation: exact permissions (contents write, pull requests
#               write, metadata read), on all repositories or on this one. With --key the
#               app itself is asked, which also proves the key is the app's; GitHub does not
#               show a selected installation's repositories to gh's own token
#   2 env       the environment fr-config-app: a branch policy of exactly the default
#               branch, no admin bypass (reviewers or a wait already there are kept)
#   3 key       the environment secret FR_CONFIG_APP_KEY, stored from --key PATH
#   4 workflow  a pull request that adds .github/workflows/fr-config-change.yml (this
#               checkout's scripts/workflows/fr-config-change.yml) to the default branch
#   5 variable  FR_CONFIG_APP_ID, the repository variable fr reads to learn the app serves;
#               only once the key is stored
#   6 ruleset   "protect fr-config": a pull request with one approval that a later push
#               cannot keep, no force-push, no deletion, no bypass actor; only when the
#               branch `fr-config` exists. An existing ruleset at least that strong is kept;
#               a weaker one is strengthened, never weakened. Before it creates or
#               strengthens one, it prints fr-config's tree and every commit on it that no
#               merged pull request brought, and asks you to trust that tip: the ruleset
#               makes what is there trusted configuration (l-security-r2). With --yes,
#               --trust-fr-config SHA must name the tip you reviewed; a tip that moved, before
#               the question or before the write, refuses
#
# Steps 2-5 are REFUSED when the default branch requires an approving review, unless
# --accept-single-approver: the app is a second identity (R23). Step 6 still runs, and the
# script then exits 1 naming what it skipped.
# With no app installed, only step 6 runs, and the script says a second reviewer must approve
# configuration pull requests (fr then opens them under your own credential).
# Every write is shown and confirmed (default no) unless --yes. --dry-run writes nothing.
set -euo pipefail
umask 077

APP_SLUG="super-fr-config"
VAR_NAME="FR_CONFIG_APP_ID"
SECRET_NAME="FR_CONFIG_APP_KEY"
ENV_NAME="fr-config-app"
WORKFLOW_REL=".github/workflows/fr-config-change.yml"
WORKFLOW_BRANCH="fr-config-app-workflow"
CONFIG_BRANCH="fr-config"
RS_NAME="protect fr-config"
API="https://api.github.com"
WANT_PERMS='{"contents":"write","metadata":"read","pull_requests":"write"}'

HERE="$(cd "$(dirname "$0")" && pwd)"
SOURCE="$HERE/workflows/fr-config-change.yml"

repo="" dry=0 check=0 rules=0 slug=0 missing="" concluded=0 leaked=0 yes=0 accept=0 KEYPATH="" TRUST=""
usage() {
  echo "usage: $0 <owner>/<repo> [--dry-run] [--yes] [--accept-single-approver] [--app-slug SLUG] [--key PATH] [--trust-fr-config SHA]" >&2
  echo "       $0 <owner>/<repo> --rules-only [--dry-run] [--yes] [--trust-fr-config SHA]" >&2
  echo "       $0 <owner>/<repo> --check [--rules-only]" >&2
  exit 2
}
while [ $# -gt 0 ]; do
  case "$1" in
    --dry-run) dry=1; shift ;;
    --check) check=1 dry=1; shift ;;
    --rules-only) rules=1; shift ;;
    --yes) yes=1; shift ;;
    --accept-single-approver) accept=1; shift ;;
    --app-slug)
      [ $# -ge 2 ] || usage
      APP_SLUG="$2" slug=1
      shift 2 ;;
    --key)
      [ $# -ge 2 ] || usage
      KEYPATH="${2/#\~/$HOME}"
      shift 2 ;;
    --trust-fr-config)
      [ $# -ge 2 ] || usage
      TRUST="$2"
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
# a key handed to --check would read as one already stored
if [ "$check" -eq 1 ] && [ -n "$KEYPATH" ]; then usage; fi
# the app's own options mean nothing to the ruleset alone
if [ "$rules" -eq 1 ] && { [ -n "$KEYPATH" ] || [ "$slug" -eq 1 ] || [ "$accept" -eq 1 ]; }; then usage; fi
[ -f "$SOURCE" ] || { echo "error: $SOURCE is missing; run this script from a complete super-fr checkout or marketplace copy" >&2; exit 1; }

TMPD="$(mktemp -d)"
on_exit() {
  local rc=$?
  rm -rf "$TMPD"
  if [ "$check" -eq 1 ] && [ "$concluded" -ne 1 ]; then # the last line is an op's reason
    echo "could not check: a read failed; run this command by hand to see its error"
    rc=1
  fi
  exit "$rc"
}
trap on_exit EXIT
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
gh_delete() { gh api -X DELETE "$1" >/dev/null; }

# act <description> <command...>: a write. Shown and confirmed (default no); a declined
# write stops the script so no later step runs on a half-made state.
act() {
  local desc="$1" ans=""
  shift
  if [ "$dry" -eq 1 ]; then
    echo "would: $desc"
    missing=1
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

APP_ID="" INST_ID="" HAVE_APP=0 DEFAULT_BRANCH="" REFUSED=0 ENV_SECRET=0

# ---- 1 app ---------------------------------------------------------------------

b64url() { openssl base64 -A | tr '+/' '-_' | tr -d '='; }

make_jwt() { # called under `||`, where set -e is off: every failure returns explicitly
  local now h p s
  now="$(date +%s)"
  h="$(printf '{"alg":"RS256","typ":"JWT"}' | b64url)" || return 1
  p="$(printf '{"iat":%s,"exp":%s,"iss":%s}' $((now - 60)) $((now + 300)) "$APP_ID" | b64url)" || return 1
  s="$(printf '%s.%s' "$h" "$p" | openssl dgst -sha256 -sign "$KEYPATH" 2>/dev/null | b64url)" || return 1
  [ -n "$h" ] && [ -n "$p" ] && [ -n "$s" ] || return 1
  printf '%s.%s.%s' "$h" "$p" "$s"
}

# prove_app: the key is $APP_SLUG's, and the app reaches $repo. Asked as the app: gh's own
# OAuth token may not list an installation's repositories, whatever its scopes.
prove_app() {
  local jwt http page="https://github.com/organizations/$owner/settings/installations/$INST_ID"
  if [ ! -f "$KEYPATH" ]; then
    echo "refusing: --key names no file; nothing stored" >&2
    exit 1
  fi
  if ! head -n 1 "$KEYPATH" | grep -Eq '^-----BEGIN (RSA )?PRIVATE KEY-----' \
    || ! openssl pkey -in "$KEYPATH" -noout >/dev/null 2>&1 || ! jwt="$(make_jwt)"; then
    echo "refusing: --key is not a PEM private key; nothing stored" >&2
    exit 1
  fi
  http="$(curl -sS -o "$TMPD/body" -w '%{http_code}' -H @<(printf 'Authorization: Bearer %s\n' "$jwt") \
    -H 'Accept: application/vnd.github+json' "$API/repos/$repo/installation")" || http="000"
  case "$http" in
    200) ;;
    404)
      echo "refusing: $APP_SLUG is installed on selected repositories, and $repo is not one of them." >&2
      echo "An org owner adds it at $page." >&2
      exit 1 ;;
    *)
      echo "refusing: reading the app's installation on $repo answered HTTP $http" \
        "($(jq -r '.message // empty' "$TMPD/body" 2>/dev/null | head -n 1 | head -c 200)); nothing stored" >&2
      echo "A 401 means GitHub did not accept the key: a key of another app, a revoked key, or a clock off by minutes." >&2
      exit 1 ;;
  esac
  if ! jq -e --argjson i "$INST_ID" --argjson a "$APP_ID" '.id == $i and .app_id == $a' "$TMPD/body" >/dev/null; then
    echo "refusing: GitHub answered with another installation than $APP_SLUG's ($INST_ID); nothing stored" >&2
    exit 1
  fi
}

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
  HAVE_APP=1
  if [ -n "$KEYPATH" ]; then
    prove_app
  elif [ "$sel" = "selected" ]; then
    ok "$APP_SLUG is installed on selected repositories with contents write, pull requests write, metadata read"
    note "No --key at hand, so whether $repo is one of them is not checked here. Confirm it at"
    note "https://github.com/organizations/$owner/settings/installations/$INST_ID"
    return 0
  fi
  ok "$APP_SLUG is installed on $repo with contents write, pull requests write, metadata read"
}

# ---- review check -------------------------------------------------------------------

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
  if ! rules="$(gh api --paginate "repos/$repo/rules/branches/$DEFAULT_BRANCH?per_page=100" 2>"$err" </dev/null)"; then
    if grep -q 'HTTP 404' "$err"; then
      rules='[]'
    else
      echo "warning: could not read the rules of $DEFAULT_BRANCH ($(head -c 200 "$err")); treating it as requiring a review" >&2
      return 0
    fi
  fi
  # every page in one array; anything jq cannot read that way counts as a review
  rules="$(jq -cse 'if all(.[]; type == "array") then add // [] else error("not a list") end' <<<"$rules" 2>/dev/null)" || return 0
  if review_in "$rules" 'any(.[]; .type == "pull_request" and (
      ((.parameters.required_approving_review_count // 0) >= 1)
      or .parameters.require_code_owner_review == true
      or .parameters.require_last_push_approval == true
      or ((.parameters.required_reviewers // []) | length > 0)))'; then
    return 0
  fi
  if ! prot="$(gh api "repos/$repo/branches/$DEFAULT_BRANCH/protection" 2>"$err" </dev/null)"; then
    if grep -q 'HTTP 404' "$err"; then
      # GitHub also answers 404 to a caller that may not read the protection: a 404 is
      # "none" only when the branch itself says it has no classic protection (fail closed).
      # `protected` is also true under a ruleset; `protection.enabled` is the classic
      # protection alone, and answers only when the rules read above named what protects it.
      local branch flag
      if ! branch="$(gh api "repos/$repo/branches/$DEFAULT_BRANCH" 2>"$err" </dev/null)"; then
        echo "warning: could not read $DEFAULT_BRANCH ($(head -c 200 "$err")); treating it as requiring a review" >&2
        return 0
      fi
      flag="$(jq -r --argjson rules "$rules" 'if .protected == false or (.protection.enabled == false and ($rules | length > 0)) then "false" else "unknown" end' <<<"$branch" 2>/dev/null || echo unknown)"
      if [ "$flag" = "false" ]; then
        return 1
      fi
      echo "warning: $DEFAULT_BRANCH is protected but this credential cannot read its protection; treating it as requiring a review" >&2
      return 0
    fi
    echo "warning: could not read the branch protection of $DEFAULT_BRANCH ($(head -c 200 "$err")); treating it as requiring a review" >&2
    return 0
  fi
  review_in "$prot" '(.required_pull_request_reviews // {})
    | (.required_approving_review_count // 0) >= 1 or .require_code_owner_reviews == true
      or .require_last_push_approval == true'
}

create_workflow_branch() { # create_workflow_branch FILE_SHA: the branch, with the file on it
  local sha body file_sha="$1"
  read_json "repos/$repo/git/ref/heads/$DEFAULT_BRANCH" || { echo "error: cannot read $DEFAULT_BRANCH" >&2; return 1; }
  sha="$(jq -r .object.sha <<<"$READ_OUT")"
  gh_json POST "repos/$repo/git/refs" "$(jq -n --arg r "refs/heads/$WORKFLOW_BRANCH" --arg s "$sha" '{ref: $r, sha: $s}')"
  body="$(jq -n --arg c "$(openssl base64 -A <"$SOURCE")" --arg b "$WORKFLOW_BRANCH" --arg s "$file_sha" \
    '{message: "chore: add the configuration app workflow fr-config-change.yml", content: $c, branch: $b}
     + (if $s == "" then {} else {sha: $s} end)')"
  gh_json PUT "repos/$repo/contents/$WORKFLOW_REL" "$body"
}

open_workflow_pr() {
  gh_json POST "repos/$repo/pulls" "$(jq -n --arg h "$WORKFLOW_BRANCH" --arg b "$DEFAULT_BRANCH" \
    '{title: "chore: add the configuration app workflow", head: $h, base: $b,
      body: "Adds `fr-config-change.yml`, which the configuration app runs to open fr'"'"'s configuration pull requests (docs/merge-protection.md). It copies a tree and runs nothing from the proposal."}')"
}

# the_branch_is_ours: an existing $WORKFLOW_BRANCH holds exactly this checkout's workflow and
# changes nothing else against the default branch. Anything else is someone's content that a
# merge of "our" pull request would land (finding p6-r5).
the_branch_is_ours() {
  local have want
  want="$(openssl base64 -A <"$SOURCE")"
  read_json "repos/$repo/contents/$WORKFLOW_REL?ref=$WORKFLOW_BRANCH" || return 1
  have="$(jq -r '.content // empty' <<<"$READ_OUT" | tr -d '\n')"
  [ "$have" = "$want" ] || return 1
  read_json "repos/$repo/compare/$DEFAULT_BRANCH...$WORKFLOW_BRANCH" || return 1
  jq -e --arg p "$WORKFLOW_REL" '[(.files // [])[].filename] == [$p]' <<<"$READ_OUT" >/dev/null
}

step_workflow() {
  echo "== 4 workflow =="
  local want have="" file_sha="" open
  want="$(openssl base64 -A <"$SOURCE")"
  if read_json "repos/$repo/contents/$WORKFLOW_REL?ref=$DEFAULT_BRANCH"; then
    have="$(jq -r .content <<<"$READ_OUT" | tr -d '\n')"
    file_sha="$(jq -r .sha <<<"$READ_OUT")"
  fi
  if [ "$have" = "$want" ]; then
    ok "$DEFAULT_BRANCH holds $WORKFLOW_REL"
    return 0
  fi
  if read_json "repos/$repo/git/ref/heads/$WORKFLOW_BRANCH"; then
    if ! the_branch_is_ours; then
      echo "refusing: the branch $WORKFLOW_BRANCH already exists and is not exactly this checkout's" >&2
      echo "$WORKFLOW_REL on top of $DEFAULT_BRANCH; nothing was opened or recommended. Delete it" >&2
      echo "(gh api -X DELETE repos/$repo/git/refs/heads/$WORKFLOW_BRANCH, which closes its pull request)," >&2
      echo "then run this script again." >&2
      exit 1
    fi
    read_json "repos/$repo/pulls?head=$owner:$WORKFLOW_BRANCH&state=open" || true
    open="$(jq -r 'length' <<<"${READ_OUT:-[]}")"
    if [ "$open" != "0" ]; then
      ok "a pull request from $WORKFLOW_BRANCH is already open and holds only the workflow; merge it"
      return 0
    fi
    act "open a pull request from the existing $WORKFLOW_BRANCH (it holds only $WORKFLOW_REL) to $DEFAULT_BRANCH" open_workflow_pr
    return 0
  fi
  act "open a pull request adding $WORKFLOW_REL to $DEFAULT_BRANCH" add_workflow "$file_sha"
}

add_workflow() { create_workflow_branch "$1" && open_workflow_pr; }

# ---- 2 env --------------------------------------------------------------------------

# The environment's protection a PUT keeps: reviewers and a wait already there stay (they
# only make each run wait for someone); the admin bypass and the branch policy are set.
env_body() { # env_body <env json or empty>
  jq -n --argjson e "${1:-null}" '{
    wait_timer: ([($e.protection_rules // [])[] | select(.type == "wait_timer") | .wait_timer] | add // 0),
    reviewers: [($e.protection_rules // [])[] | select(.type == "required_reviewers")
                | (.reviewers // [])[] | {type, id: .reviewer.id}],
    can_admins_bypass: false,
    deployment_branch_policy: {protected_branches: false, custom_branch_policies: true}}'
}

step_env() {
  echo "== 2 env =="
  local path="repos/$repo/environments/$ENV_NAME" envj pol ids id
  local policy
  policy="$(jq -cn --arg b "$DEFAULT_BRANCH" '{name: $b, type: "branch"}')"
  if ! read_json "$path"; then
    act "PUT $path $(env_body | jq -c .)" gh_json PUT "$path" "$(env_body)"
    act "POST $path/deployment-branch-policies $policy" \
      gh_json POST "$path/deployment-branch-policies" "$policy"
    return 0
  fi
  envj="$READ_OUT"
  if jq -e '.can_admins_bypass == false
        and .deployment_branch_policy.protected_branches == false
        and .deployment_branch_policy.custom_branch_policies == true' <<<"$envj" >/dev/null; then
    ok "environment $ENV_NAME has a custom branch policy and no admin bypass"
  else
    act "PUT $path $(env_body "$envj" | jq -c .)" gh_json PUT "$path" "$(env_body "$envj")"
  fi
  read_json "$path/deployment-branch-policies" || true
  pol="${READ_OUT:-}"
  [ -n "$pol" ] || pol='{"branch_policies":[]}'
  # every policy that is not exactly the default branch goes; it is added when missing
  ids="$(jq -r --arg b "$DEFAULT_BRANCH" '(.branch_policies // [])[] | select(.name != $b or .type != "branch") | .id' <<<"$pol")"
  for id in $ids; do
    act "DELETE $path/deployment-branch-policies/$id" gh_delete "$path/deployment-branch-policies/$id"
  done
  if jq -e --arg b "$DEFAULT_BRANCH" 'any((.branch_policies // [])[]; .name == $b and .type == "branch")' <<<"$pol" >/dev/null; then
    ok "environment $ENV_NAME allows exactly the branch $DEFAULT_BRANCH"
  else
    act "POST $path/deployment-branch-policies $policy" \
      gh_json POST "$path/deployment-branch-policies" "$policy"
  fi
}

# ---- 3 key --------------------------------------------------------------------------

# secret_present [--env NAME]: PRESENT is 1 or 0. A failed read stops the script.
PRESENT=0
secret_present() {
  local out
  if ! out="$(gh secret list "$@" --repo "$repo" --json name </dev/null 2>"$TMPD/err")"; then
    echo "error: gh secret list $* failed: $(head -c 300 "$TMPD/err")" >&2
    exit 1
  fi
  PRESENT="$(jq -r --arg n "$SECRET_NAME" 'if any(.[]; .name == $n) then 1 else 0 end' <<<"$out")"
}

store_key() { gh secret set "$SECRET_NAME" --env "$ENV_NAME" --repo "$repo" <"$KEYPATH"; }

step_key() {
  echo "== 3 key =="
  local org err="$TMPD/err"
  PRESENT=0
  # a dry run may not have made the environment; a secret list of an absent one fails
  if read_json "repos/$repo/environments/$ENV_NAME"; then
    secret_present --env "$ENV_NAME"
  fi
  ENV_SECRET="$PRESENT"
  if [ -n "$KEYPATH" ]; then # step 1 proved it is the app's
    act "gh secret set $SECRET_NAME --env $ENV_NAME --repo $repo (the key read from the file on stdin)" store_key
    ENV_SECRET=1
    note "delete the .pem file once the first workflow run has opened its pull request."
  elif [ "$ENV_SECRET" -eq 1 ]; then
    ok "environment secret $SECRET_NAME exists in $ENV_NAME"
  else
    note "waits: no environment secret $SECRET_NAME in $ENV_NAME; run again with --key <the app's .pem>."
  fi
  # a copy of the key anywhere a branch's workflow can read it undoes the environment
  secret_present
  if [ "$PRESENT" -eq 1 ]; then
    leaked=1
    note "leak path: a repository secret $SECRET_NAME exists, which any branch's workflow can read;"
    note "delete it: gh secret delete $SECRET_NAME --repo $repo"
  fi
  # the org secrets this repo reaches, names only: a repo admin may read it, not only an owner
  if ! org="$(gh api --paginate "repos/$repo/actions/organization-secrets?per_page=100" 2>"$err" </dev/null)"; then
    note "could not check for an org secret $SECRET_NAME ($(head -c 120 "$err")); an org owner can."
    if [ "$check" -eq 1 ]; then exit 1; fi # unknown is not "no leak"
    return 0
  fi
  org="$(jq -rs --arg n "$SECRET_NAME" 'any(.[].secrets[]; .name == $n)' <<<"$org")" # stops if unreadable
  if [ "$org" = "true" ]; then
    leaked=1
    note "leak path: an org secret $SECRET_NAME reaches $repo, which any branch's workflow can read;"
    note "an org owner deletes it."
  fi
}

# ---- 5 variable -------------------------------------------------------------------

step_variable() {
  echo "== 5 variable =="
  local have
  if [ "$ENV_SECRET" -ne 1 ]; then
    note "waits: $VAR_NAME is set only once the environment secret $SECRET_NAME exists (fr would"
    note "otherwise dispatch a workflow that cannot mint the app's token)."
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

# ---- 6 ruleset --------------------------------------------------------------------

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

# at_least: the ruleset JSON on stdin is at least as strong as rs_body asks
# shellcheck disable=SC2016 # jq variables, not shell ones
RS_STRONG='.target == "branch" and .enforcement == "active"
  and any((.conditions.ref_name.include // [])[]; . == $b)
  and (any((.conditions.ref_name.exclude // [])[]; . == $b) | not)
  and ((.bypass_actors // []) | length) == 0
  and any((.rules // [])[]; .type == "deletion")
  and any((.rules // [])[]; .type == "non_fast_forward")
  and any((.rules // [])[]; .type == "pull_request"
      and (.parameters.required_approving_review_count // 0) >= 1
      and .parameters.dismiss_stale_reviews_on_push == true
      and .parameters.require_last_push_approval == true)'
# strengthen: the existing ruleset with what it lacks added; nothing it holds is removed
# (more approvals, code owners, thread resolution, other rules and parameters stay)
# shellcheck disable=SC2016 # jq variables, not shell ones
RS_MERGE='{name, target, enforcement, conditions, rules, bypass_actors}
  | .enforcement = "active" | .bypass_actors = []
  | .conditions.ref_name.include = (((.conditions.ref_name.include // []) - [$b]) + [$b])
  | .conditions.ref_name.exclude = ((.conditions.ref_name.exclude // []) - [$b])
  | (.rules // []) as $r
  | ($want.rules | map(select(.type == "pull_request"))[0]) as $pr
  | .rules = ($r | map(if .type == "pull_request" then .parameters = ((.parameters // {}) + {
        required_approving_review_count: ([(.parameters.required_approving_review_count // 0), 1] | max),
        dismiss_stale_reviews_on_push: true, require_last_push_approval: true}) else . end))
  | .rules += ([("deletion", "non_fast_forward") as $t | select(any($r[]; .type == $t) | not) | {type: $t}])
  | .rules += (if any($r[]; .type == "pull_request") then [] else [$pr] end)'

# shellcheck disable=SC2016 # jq variables, not shell ones
SAFE='(explode | map(if . < 32 or (. >= 127 and . < 160) then 63 else . end) | implode)'
TRUSTED=""

# config_tip: fr-config's tip sha, read now (never cached)
config_tip() {
  read_json "repos/$repo/branches/$CONFIG_BRANCH" || { echo "error: $CONFIG_BRANCH is gone" >&2; exit 1; }
  jq -r '.commit.sha // empty' <<<"$READ_OUT"
}

# trust_config: before a ruleset makes fr-config's content trusted, show its tree and the
# commits no merged pull request brought, and have the operator trust that tip
# (l-security-r2). Sets TRUSTED. Forge text is printed with its control characters replaced.
trust_config() {
  if [ "$check" -eq 1 ]; then return 0; fi # nothing is being protected, so nothing to trust
  local tip tree commits c merged
  tip="$(config_tip)"
  [ -n "$tip" ] || { echo "error: cannot read the tip of $CONFIG_BRANCH" >&2; exit 1; }
  tree="$(gh api "repos/$repo/git/trees/$tip?recursive=1" </dev/null)"
  if [ "$(jq -r '.truncated // false' <<<"$tree")" != "false" ]; then
    echo "error: the forge truncated the tree of $CONFIG_BRANCH at $tip, so it cannot be shown whole; review it by hand and protect it in the forge's settings" >&2
    exit 1
  fi
  echo "$CONFIG_BRANCH is at $tip and holds:"
  jq -r ".tree[] | select(.type == \"blob\") | \"  \(.mode) \(.path | $SAFE)\"" <<<"$tree"
  commits="$(gh api --paginate "repos/$repo/commits?sha=$tip&per_page=100" </dev/null | jq -cs 'add // []')"
  echo "commits on $CONFIG_BRANCH that no merged pull request brought:"
  for c in $(jq -r '.[].sha' <<<"$commits"); do
    merged="$(gh api "repos/$repo/commits/$c/pulls" </dev/null \
      | jq --arg b "$CONFIG_BRANCH" '[.[] | select(.merged_at != null and .base.ref == $b)] | length')"
    if [ "$merged" -eq 0 ]; then
      jq -r --arg c "$c" ".[] | select(.sha == \$c)
        | \"  \(.sha[0:12]) \(.commit.author.name // \"?\" | $SAFE) \(.commit.message | split(\"\\n\")[0] | $SAFE)\"" <<<"$commits"
    fi
  done
  echo "Protecting $CONFIG_BRANCH makes all of this trusted configuration: workflows, verification"
  echo "strategies and an executable candidate-install run as reviewed."
  if [ -n "$TRUST" ] && [ "$TRUST" != "$tip" ]; then
    echo "refused: you reviewed $CONFIG_BRANCH at $TRUST, but it moved to $tip; review it again" >&2
    exit 1
  fi
  if [ "$dry" -eq 1 ]; then
    echo "would: ask you to trust $CONFIG_BRANCH at $tip"
  elif [ "$yes" -eq 1 ]; then
    if [ -z "$TRUST" ]; then
      echo "refused: --yes protects $CONFIG_BRANCH only at the tip you reviewed; review the above, then pass --trust-fr-config $tip" >&2
      exit 1
    fi
  else
    local ans=""
    printf 'trust fr-config at %s as reviewed configuration? [y/N] ' "$tip"
    if ! read -r ans; then
      echo
      echo "no answer (stdin closed): stopping before the ruleset" >&2
      exit 1
    fi
    case "$ans" in
      y | Y | yes | YES) ;;
      *)
        echo
        echo "declined: $CONFIG_BRANCH is not protected" >&2
        exit 1 ;;
    esac
  fi
  TRUSTED="$tip"
}

# rs_write METHOD PATH BODY: the ruleset write, refused when fr-config moved since it was trusted
rs_write() {
  local now
  now="$(config_tip)"
  if [ "$now" != "$TRUSTED" ]; then
    echo "refused: $CONFIG_BRANCH moved from $TRUSTED to $now after you trusted it; review it again" >&2
    return 1
  fi
  gh_json "$@"
}

step_ruleset() {
  echo "== 6 ruleset =="
  local list id current want merged b="refs/heads/$CONFIG_BRANCH"
  if ! read_json "repos/$repo/branches/$CONFIG_BRANCH"; then
    note "skipped: $repo has no $CONFIG_BRANCH branch yet; run this script again after \`fr placement move --to quiet\`"
    if [ "$rules" -eq 1 ] && [ "$check" -eq 0 ]; then return 1; fi
    return 0
  fi
  list="$(gh api "repos/$repo/rulesets" </dev/null)"
  id="$(jq -r --arg n "$RS_NAME" '[.[] | select(.name == $n and (.source_type // "Repository") == "Repository")][0].id // empty' <<<"$list")"
  want="$(rs_body)"
  if [ -z "$id" ]; then
    trust_config
    act "POST repos/$repo/rulesets $(jq -c . <<<"$want")" rs_write POST "repos/$repo/rulesets" "$want"
    return 0
  fi
  current="$(gh api "repos/$repo/rulesets/$id" </dev/null)"
  # the forge leaves the bypass list out for a caller that may not edit the ruleset
  if [ "$check" -eq 1 ] && ! jq -e 'has("bypass_actors")' <<<"$current" >/dev/null; then
    concluded=1
    echo "could not check: this credential does not see who may bypass '$RS_NAME'"
    exit 1
  fi
  if jq -e --arg b "$b" "$RS_STRONG" <<<"$current" >/dev/null; then
    ok "'$RS_NAME' requires a reviewed pull request on $CONFIG_BRANCH with no bypass actor"
    return 0
  fi
  merged="$(jq --arg b "$b" --argjson want "$want" "$RS_MERGE" <<<"$current")"
  trust_config
  act "PUT repos/$repo/rulesets/$id $(jq -c . <<<"$merged")" rs_write PUT "repos/$repo/rulesets/$id" "$merged"
}

# ---- the run ------------------------------------------------------------------------

# the review check: R23 refuses steps 2-5 on a review-required default branch; the ruleset
# (step 6) still runs, and the script exits 1 at the end (finding p6-r7)
review_gate() {
  read_json "repos/$repo"
  DEFAULT_BRANCH="$(jq -r .default_branch <<<"$READ_OUT")"
  if [ "$accept" -ne 1 ] && requires_review; then
    REFUSED=1
    echo "refusing steps 2-5: $DEFAULT_BRANCH of $repo requires an approving review, and the configuration app is a" >&2
    echo "second identity. The environment $ENV_NAME confines its key to the default branch's workflows, but" >&2
    echo "whoever can change one of those, or a repo admin, can reach the key and have the app open and approve" >&2
    echo "a pull request alone, which weakens the two-person guarantee for product code. To accept that, run" >&2
    echo "again with --accept-single-approver. For the two-person guarantee leave the app out: remove $repo from" >&2
    echo "the app's installation (https://github.com/organizations/$owner/settings/installations/$INST_ID)" >&2
    echo "and keep no $SECRET_NAME secret it can read; fr then opens configuration pull requests under your own" >&2
    echo "credential, and a second reviewer approves them." >&2
  fi
}

# run_check: --check. A dry run of the steps that decide it; each `would:` is a gap.
run_check() {
  local gaps="" value workflow=0 app=0
  read_json "repos/$repo"
  DEFAULT_BRANCH="$(jq -r .default_branch <<<"$READ_OUT")"
  read_json "repos/$repo/branches/$CONFIG_BRANCH" || missing=1
  step_ruleset
  if [ -n "$missing" ]; then gaps="$CONFIG_BRANCH is not protected; "; fi
  if read_json "repos/$repo/contents/$WORKFLOW_REL?ref=$DEFAULT_BRANCH"; then
    workflow=1 app=1
    if [ "$(jq -r '.content // empty' <<<"$READ_OUT" | tr -d '\n')" != "$(openssl base64 -A <"$SOURCE")" ]; then
      gaps+="$WORKFLOW_REL on $DEFAULT_BRANCH is not this checkout's; "
    fi
  elif read_json "repos/$repo/git/ref/heads/$WORKFLOW_BRANCH" \
    || read_json "repos/$repo/environments/$ENV_NAME"; then
    app=1 # this script began the app's setup, so it is not one without the app
  fi
  if [ "$app" -eq 1 ]; then
    if [ "$workflow" -ne 1 ]; then gaps+="$DEFAULT_BRANCH does not hold $WORKFLOW_REL (merge its pull request); "; fi
    missing=""
    step_env
    if [ -n "$missing" ]; then gaps+="the environment $ENV_NAME is not set up; "; fi
    step_key
    if [ "$ENV_SECRET" -ne 1 ]; then gaps+="$ENV_NAME has no secret $SECRET_NAME; "; fi
    if [ "$leaked" -eq 1 ]; then gaps+="a copy of $SECRET_NAME outside $ENV_NAME is readable from any branch; "; fi
    echo "== 5 variable =="
    value="$(gh variable list --repo "$repo" --json name,value </dev/null \
      | jq -r --arg n "$VAR_NAME" '[.[] | select(.name == $n)][0].value // empty')"
    case "$value" in
      "" | *[!0-9]*) gaps+="the variable $VAR_NAME holds no app id; " ;;
      *) ok "$VAR_NAME is $value" ;;
    esac
  fi
  concluded=1
  if [ -n "$gaps" ]; then
    echo "not set up: ${gaps%; }"
    exit 1
  fi
  if [ "$app" -eq 1 ]; then echo "set up."; else echo "set up: the ruleset alone, without the configuration app"; fi
}

# run_rules_check: --check --rules-only. Reads the repo, the branch and its ruleset only.
run_rules_check() {
  read_json "repos/$repo"
  DEFAULT_BRANCH="$(jq -r .default_branch <<<"$READ_OUT")"
  read_json "repos/$repo/branches/$CONFIG_BRANCH" || missing=1
  step_ruleset
  concluded=1
  if [ -n "$missing" ]; then
    echo "not set up: $CONFIG_BRANCH is not protected"
    exit 1
  fi
  echo "set up: the ruleset (the configuration app was not checked: --rules-only)"
}

if [ "$check" -eq 1 ]; then
  if [ "$rules" -eq 1 ]; then run_rules_check; else run_check; fi
  exit 0
fi
if [ "$rules" -eq 1 ]; then
  read_json "repos/$repo"
  DEFAULT_BRANCH="$(jq -r .default_branch <<<"$READ_OUT")"
  for step in "1 app" "2 env" "3 key" "4 workflow" "5 variable"; do
    echo "== $step =="
    note "skipped: --rules-only"
  done
  step_ruleset
  echo "done."
  exit 0
fi
step_app
if [ "$HAVE_APP" -eq 1 ]; then
  review_gate
fi
if [ "$HAVE_APP" -eq 1 ] && [ "$REFUSED" -eq 0 ]; then
  step_env
  step_key
  step_workflow
  step_variable
else
  for step in "2 env" "3 key" "4 workflow" "5 variable"; do
    echo "== $step =="
    if [ "$HAVE_APP" -eq 0 ]; then note "skipped: no app is installed"; else note "skipped: refused above"; fi
  done
fi
step_ruleset
if [ "$REFUSED" -eq 1 ]; then
  echo "stopped: steps 2-5 (env, key, workflow, variable) were skipped because $DEFAULT_BRANCH requires an approving review; see above." >&2
  exit 1
fi
echo "done."
