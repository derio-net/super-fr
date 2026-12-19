#!/usr/bin/env bash
# Set up the environment guard, main and tag protection, and no-bypass ci-ok
# for train releases. The historical filename remains the operator entry point;
# no release app, secret, variable or bypass is needed.
set -euo pipefail

usage() {
  echo "usage: $0 [--repo OWNER/REPO] [--dry-run]" >&2
  exit 2
}
repo="" dry=0
while [ $# -gt 0 ]; do
  case "$1" in
    --repo) [ $# -ge 2 ] || usage; repo="$2"; shift 2 ;;
    --dry-run) dry=1; shift ;;
    *) usage ;;
  esac
done
if [ -z "$repo" ]; then
  repo="$(gh repo view --json nameWithOwner -q .nameWithOwner)"
fi
[[ "$repo" =~ ^[[:alnum:]_.-]+/[[:alnum:]_.-]+$ ]] || usage

err="$(mktemp)"
trap 'rm -f "$err"' EXIT
READ_OUT=""

# A missing resource is different from a failed read.
read_json() {
  if READ_OUT="$(gh api "$@" 2>"$err" </dev/null)"; then
    return 0
  fi
  if grep -q 'HTTP 404' "$err"; then
    return 4
  fi
  echo "error: gh api $* failed: $(head -c 300 "$err")" >&2
  exit 1
}

write() {
  local method="$1" path="$2" body="${3:-}" yes
  if [ "$dry" -eq 1 ]; then
    echo "would: $method $path $body"
    return
  fi
  echo "write: $method $path $body"
  printf 'apply? [y/N] '
  if ! read -r yes || [[ ! "$yes" =~ ^([yY]|[yY][eE][sS])$ ]]; then
    echo "declined: stopping, no later write ran" >&2
    exit 1
  fi
  if [ "$method" = DELETE ]; then
    gh api -X DELETE "$path" >/dev/null
  else
    gh api -X "$method" "$path" --input - <<<"$body" >/dev/null
  fi
}

protect_environment() {
  local path="repos/$repo/environments/release" policy policies ids id
  local branches='{"protected_branches":false,"custom_branch_policies":true}'
  local main='{"name":"main","type":"branch"}'
  if ! read_json "$path"; then
    write PUT "$path" "{\"can_admins_bypass\":false,\"deployment_branch_policy\":$branches,\"reviewers\":[],\"wait_timer\":0}"
    write POST "$path/deployment-branch-policies" "$main"
    return
  fi
  if jq -e --argjson branches "$branches" '
      .can_admins_bypass == false and .deployment_branch_policy == $branches' <<<"$READ_OUT" >/dev/null; then
    echo "ok: release environment uses a custom branch policy with no admin bypass"
  else
    policy="$(jq -c --argjson branches "$branches" '{can_admins_bypass: false,
      deployment_branch_policy: $branches,
      reviewers: [(.protection_rules // [])[] | select(.type == "required_reviewers") |
        (.reviewers // [])[] | {type, id: .reviewer.id}],
      wait_timer: ([(.protection_rules // [])[] | select(.type == "wait_timer") | .wait_timer] | add // 0)}' <<<"$READ_OUT")"
    write PUT "$path" "$policy"
    # With custom policies off there is no policy list to read; in a dry run
    # the proposed PUT has not turned it on yet.
    if [ "$dry" -eq 1 ] && ! jq -e '.deployment_branch_policy.custom_branch_policies' <<<"$READ_OUT" >/dev/null; then
      write POST "$path/deployment-branch-policies" "$main"
      return
    fi
  fi
  if read_json "$path/deployment-branch-policies"; then
    policies="$(jq -ce '.branch_policies | arrays' <<<"$READ_OUT")"
  else
    policies='[]'
  fi
  ids="$(jq -r '[.[] | select(.name != "main" or .type != "branch") | .id] | .[]' <<<"$policies")"
  for id in $ids; do
    write DELETE "$path/deployment-branch-policies/$id"
  done
  if jq -e 'any(.[]; .name == "main" and .type == "branch")' <<<"$policies" >/dev/null; then
    echo "ok: release environment allows the branch main"
  else
    write POST "$path/deployment-branch-policies" "$main"
  fi
}

# Preflight every named scope before offering even the first environment write.
# A ruleset PUT replaces its conditions, including any other refs it protected.
path="repos/$repo/rulesets"
list="$(gh api --paginate "$path" </dev/null | jq -es 'add | arrays')"
methods=() paths=() bodies=()
plan_ruleset() {
  local name="$1" target="$2" ref="$3" rules="$4" id before body
  id="$(jq -r --arg name "$name" '
    [.[] | select(.name == $name and .source_type == "Repository")]
    | if length == 0 then empty
      elif length == 1 and (.[0].id | type == "number") then .[0].id
      else error("ambiguous ruleset: " + $name) end' <<<"$list")"
  if [ -n "$id" ]; then
    before="$(gh api "$path/$id" </dev/null | jq -ceS \
      '{name, target, enforcement, conditions, rules, bypass_actors}')"
    if ! jq -e --arg name "$name" --arg target "$target" --arg ref "$ref" '
        .name == $name and .target == $target and (.rules | type == "array")
        and (.conditions | keys == ["ref_name"])
        and (.conditions.ref_name | keys == ["exclude","include"] and .exclude == []
          and (.include | type == "array" and all(.[]; type == "string")
               and index($ref) != null))' <<<"$before" >/dev/null; then
      echo "error: $name has an incompatible or unreadable scope; review it before setup" >&2
      exit 1
    fi
  else
    before='{}'
  fi
  body="$(jq -cS --arg name "$name" --arg target "$target" --arg ref "$ref" --argjson rules "$rules" '
    .name = $name | .target = $target | .enforcement = "active" | .bypass_actors = []
    | .conditions //= {ref_name: {include: [$ref], exclude: []}}
    | .rules = (reduce $rules[] as $need (.rules // [];
      if any(.[]; .type == $need.type) then
        map(if .type == "required_status_checks" and .type == $need.type then
          .parameters.strict_required_status_checks_policy = true
          | .parameters.do_not_enforce_on_create = false
          | .parameters.required_status_checks |= (
              if any(.[]; .context == "ci-ok") then . else . + [{context: "ci-ok"}] end
            )
        else . end)
      else . + [$need] end))' <<<"$before")"
  if [ "$body" = "$before" ]; then
    echo "ok: $name has no bypass actor"
    return
  fi
  if [ -n "$id" ]; then
    methods+=(PUT)
    paths+=("$path/$id")
  else
    methods+=(POST)
    paths+=("$path")
  fi
  bodies+=("$body")
}

# Install the check before removing any grandfathered bypass on the history rule.
# Retain other required check contexts and other rules on the named rulesets.
plan_ruleset "require ci-ok" branch '~DEFAULT_BRANCH' \
  '[{"type":"required_status_checks","parameters":{"strict_required_status_checks_policy":true,"do_not_enforce_on_create":false,"required_status_checks":[{"context":"ci-ok"}]}}]'
plan_ruleset "protect main" branch '~DEFAULT_BRANCH' \
  '[{"type":"deletion"},{"type":"non_fast_forward"}]'
plan_ruleset "protect release tags" tag 'refs/tags/v*' \
  '[{"type":"deletion"},{"type":"update"}]'

protect_environment
for ((i = 0; i < ${#methods[@]}; i++)); do
  write "${methods[i]}" "${paths[i]}" "${bodies[i]}"
done
