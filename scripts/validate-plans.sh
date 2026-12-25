#!/usr/bin/env bash
# Canonical plan validator — profile-driven.
# Ships with super-fr plugin. Per-repo thin wrappers call this.
set -euo pipefail

REPO_ROOT="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
ERRORS=()
PROFILE=""

# Artifact directories come from the path resolver (`fr settings paths --shell --no-create`,
# spec 2026-11-04 R1), so they follow the repo's placement; the literals below are the
# `repo` layout's own and that placement's fallback. `--no-create` keeps the read side-effect
# free: under quiet it never creates the `fr` branch or worktree (review pr1431-r7).
#
# `fr` is resolved as the hooks resolve it (fr-isolation-decision.sh `fr_fr_resolve`): an
# absolute FR_HARNESS_FR naming an executable file, else the first ABSOLUTE PATH entry
# holding one. A relative PATH entry would run whatever `fr` sits in the checkout.
#
# Only an explicit placement refusal is fatal: exit 2 with stderr starting
# `fr settings paths: refused: ` (fr.commands.settings_cmd.PATHS_REFUSAL_PREFIX); falling
# back then would validate the wrong directory. Every other failure (no `fr`, a broken or
# too-old one, a binary-identity refusal, a usage error) validates the literals, unless a
# fetched configuration branch says the placement may not be `repo` (gh#2071).
# The answer is read by name and never eval'd. `fr`'s toplevel prefers $FR_REPO_ROOT, so it
# is unset for the call and `fr` runs from $REPO_ROOT, the toplevel this script uses.
FR_BIN=""
case "${FR_HARNESS_FR:-}" in
  /*) if [ -f "$FR_HARNESS_FR" ] && [ -x "$FR_HARNESS_FR" ]; then FR_BIN="$FR_HARNESS_FR"; fi ;;
esac
if [ -z "$FR_BIN" ]; then
  _fr_rest="${PATH:-}:"
  while [ -n "$_fr_rest" ]; do
    _fr_dir="${_fr_rest%%:*}"
    _fr_rest="${_fr_rest#*:}"
    case "$_fr_dir" in /*) ;; *) continue ;; esac
    if [ -f "$_fr_dir/fr" ] && [ -x "$_fr_dir/fr" ]; then
      FR_BIN="$_fr_dir/fr"
      break
    fi
  done
fi
# _fr_answer <KEY>: one key of the `--shell` answer, unquoted; empty unless it is a plain
# absolute path (shlex leaves one bare or wraps it in single quotes, an apostrophe inside
# them written '"'"', nothing else).
_fr_answer() {
  local v apostrophe="'" written="'\"'\"'"
  v="$(printf '%s\n' "$FR_PATHS" | sed -n "s/^$1=//p" | head -n 1)"
  case "$v" in
    \'*\') v="${v#\'}"; v="${v%\'}"; v="${v//"$written"/$apostrophe}" ;;
    *\'*) return 0 ;;
  esac
  case "$v" in /*) ;; *) return 0 ;; esac
  printf '%s' "$v"
}
FR_PATHS=""
if [ -n "$FR_BIN" ]; then
  FR_ERR="$(mktemp)"
  _fr_rc=0
  FR_PATHS="$(cd "$REPO_ROOT" && env -u FR_REPO_ROOT "$FR_BIN" settings paths --shell --no-create 2>"$FR_ERR")" || _fr_rc=$?
  if [ "$_fr_rc" -ne 0 ]; then
    FR_PATHS=""
    if [ "$_fr_rc" -eq 2 ] && head -n 1 "$FR_ERR" | grep -q '^fr settings paths: refused: '; then
      cat "$FR_ERR" >&2
      rm -f "$FR_ERR"
      exit 2
    fi
  fi
  rm -f "$FR_ERR"
fi
# Only fr's answer names a plans directory or the plan format, never a variable the caller
# exported (gh#2071, gh#2164).
unset FR_PLAN_CONFIG_FILE FR_PLANS_DIR FR_ARCHIVED_PLANS_DIR FR_LEGACY_ARCHIVED_PLANS_DIR
for _fr_key in FR_PLAN_CONFIG_FILE FR_PLANS_DIR FR_ARCHIVED_PLANS_DIR FR_LEGACY_ARCHIVED_PLANS_DIR; do
  _fr_val="$(_fr_answer "$_fr_key")"
  if [ -n "$_fr_val" ]; then printf -v "$_fr_key" '%s' "$_fr_val"; fi
done
# The placement, read like the paths above. Empty (no `fr` to ask, or an `fr` that failed
# without a refusal) is the `repo` layout only when nothing here says otherwise: the workspace
# marker records quiet or stealth (stealth leaves no ref in the product, gh#2163), or a
# remote-tracking `fr-config` or `fr` means quiet may hold. Then the old product file must
# not be read (verification v-r2). `none` is fr seeing no git repo: there is
# none, or fr's own git lookup failed where this script's works, so it names nothing either.
FR_PLACEMENT_SEEN="$(printf '%s\n' "$FR_PATHS" | sed -n 's/^FR_PLACEMENT=//p' | head -n 1)"
[ "$FR_PLACEMENT_SEEN" != none ] || FR_PLACEMENT_SEEN=""
_fr_marked=""  # the placement the marker records, asked only when fr named none
if [ -z "$FR_PLACEMENT_SEEN" ] && [ -f "$REPO_ROOT/.fr-isolation" ] && [ -r "$REPO_ROOT/.fr-isolation" ]; then
  _fr_marked="$(sed -n 's/.*"placement"[[:space:]]*:[[:space:]]*"\([a-z]*\)".*/\1/p' "$REPO_ROOT/.fr-isolation" | head -n 1)"
  case "$_fr_marked" in
    quiet|stealth) FR_PLACEMENT_SEEN="unknown (fr could not name it, and the workspace marker .fr-isolation says $_fr_marked)" ;;
  esac
fi
if [ -z "$FR_PLACEMENT_SEEN" ]; then
  for _fr_ref in refs/remotes/origin/fr-config refs/remotes/origin/fr; do
    if git -C "$REPO_ROOT" rev-parse --verify -q "$_fr_ref" >/dev/null 2>&1; then
      FR_PLACEMENT_SEEN="unknown (fr could not name it, and ${_fr_ref#refs/remotes/} exists)"
      break
    fi
  done
fi
: "${FR_PLAN_CONFIG_FILE:=$REPO_ROOT/.fr/plan-config.yaml}"
# The plan format moved to `.fr/plan-config.yaml` (S1 R9); before fr 9.2 the old path is
# read while only it exists (R13). Under quiet and stealth the format lives in the
# configuration space, and the product worktree's old file is never read
# (`fr.config.space.located`, lens review l-tests-r1): a feature branch must not shadow
# the space. Whether the transition has ended is fr's own answer, `FR_OLD_PATHS_ENDED`
# (spec 2026-11-28-s1-followups R7); with no fr to ask, or an fr too old to say, it has.
FR_OLD_PATHS_ENDED_SEEN="$(printf '%s\n' "$FR_PATHS" | sed -n 's/^FR_OLD_PATHS_ENDED=//p' | head -n 1)"
[ "$FR_OLD_PATHS_ENDED_SEEN" = 0 ] || FR_OLD_PATHS_ENDED_SEEN=1
# The artifact root, repo-relative, for an fr that cannot answer (spec 2026-12-09-quiet-cutover
# R47): `docs/fr`, or the old root while a repo not yet renamed holds only it (R48).
_fr_old_art="docs/superpowers"  # fr-paths-fallback
_fr_art="docs/fr"  # fr-paths-fallback
# A repo whose artifacts sit only below the old root is refused, as every fr reader refuses it
# (R48, for one minor release): validating the empty new root would report nothing. The
# configuration kinds' old files (S1 R9) are no artifacts and do not count.
case "$FR_PLACEMENT_SEEN" in
  ""|repo)
    if [ ! -e "$REPO_ROOT/$_fr_art" ] && [ -d "$REPO_ROOT/$_fr_old_art" ]; then
      for _fr_e in "$REPO_ROOT/$_fr_old_art"/* "$REPO_ROOT/$_fr_old_art"/.[!.]*; do
        [ -e "$_fr_e" ] || [ -L "$_fr_e" ] || continue
        case "${_fr_e##*/}" in
          workflows|verifications|plan-config.yaml|models.yaml|trackers.yaml) ;;
          *)
            echo "fr: the plans are still below $_fr_old_art/, and fr reads them below $_fr_art/ now; rename the root with fr migrate artifacts --yes, commit it, then validate again" >&2
            exit 2
            ;;
        esac
      done
    fi
    ;;
esac
# The configuration kinds lived below the OLD root (S1 R9), whatever the root is now.
_fr_old_plan_config="$REPO_ROOT/$_fr_old_art/plan-config.yaml"
if [ ! -f "$FR_PLAN_CONFIG_FILE" ] && [ -f "$_fr_old_plan_config" ]; then
  if [ "$FR_OLD_PATHS_ENDED_SEEN" = 1 ]; then
    echo "fr: $_fr_old_plan_config is ignored: since fr 9.2 the plan format is read only from $FR_PLAN_CONFIG_FILE; move it with fr migrate artifacts --yes" >&2
  else
    case "$FR_PLACEMENT_SEEN" in
      ""|repo)
        FR_PLAN_CONFIG_FILE="$_fr_old_plan_config"
        echo "fr: $FR_PLAN_CONFIG_FILE is at its old location; run fr migrate artifacts --yes" >&2
        ;;
      *)
        echo "fr: $_fr_old_plan_config is ignored under placement $FR_PLACEMENT_SEEN: the plan format is read from $FR_PLAN_CONFIG_FILE" >&2
        ;;
    esac
  fi
fi
# The product checkout's literal directories hold plans only under `repo`, named or (empty) with
# no marker or configuration branch that says otherwise, which is also how a directory outside
# git reads. Under any other placement a directory fr did not name is not read: quiet and stealth have no plans before the
# branch has a feature, and no archive directories (gh#2056, t8-5); under an unknown one the
# product's files may be stale (gh#2071). An empty value here means "do not read".
case "$FR_PLACEMENT_SEEN" in
  ""|repo)
    : "${FR_PLANS_DIR:=$REPO_ROOT/$_fr_art/plans}"
    : "${FR_ARCHIVED_PLANS_DIR:=$REPO_ROOT/$_fr_art/implemented/plans}"
    : "${FR_LEGACY_ARCHIVED_PLANS_DIR:=$REPO_ROOT/$_fr_art/archived-plans}"
    ;;
esac

FILES=()
while [[ $# -gt 0 ]]; do
  case "$1" in
    --profile) PROFILE="$2"; shift 2 ;;
    *) FILES+=("$1"); shift ;;
  esac
done

if [ -z "$PROFILE" ]; then
  PROFILE="$FR_PLAN_CONFIG_FILE"
  # Under quiet a fresh clone and CI have no `fr-config` worktree: the format is the fetched
  # branch's then, and a file missing from a missing checkout is not "no format" (gh#2197).
  _fr_space="${FR_PLAN_CONFIG_FILE%/.fr/plan-config.yaml}"
  _fr_blob="refs/remotes/origin/fr-config:.fr/plan-config.yaml"
  _fr_fetched=0
  if git -C "$REPO_ROOT" rev-parse --verify -q "${_fr_blob%%:*}^{commit}" >/dev/null 2>&1; then _fr_fetched=1; fi
  _fr_unseen=0  # 1: the format is the fetched branch's, for there is no checkout to read it from
  case "$FR_PLACEMENT_SEEN" in
    quiet) [ -e "$_fr_space/.git" ] || _fr_unseen=1 ;;
    unknown*) _fr_unseen=1 ;;
  esac
  if [ "${FR_PLACEMENT_SEEN#unknown}" != "$FR_PLACEMENT_SEEN" ] && [ "${#FILES[@]}" -eq 0 ]; then
    PROFILE=""  # no plan is read below, so no format is needed
  elif [ "$_fr_marked" = stealth ]; then
    # The format is in the tracking repo, which only fr can name: neither the product's own
    # file nor its `fr-config` judges a stealth plan.
    echo "fr: cannot read the plan format: this is a stealth workspace, and fr could not say where its format is; run fr settings paths --shell --no-create to see why, or name the format with --profile" >&2
    exit 2
  elif [ "$_fr_unseen" = 1 ]; then
    if [ "$_fr_fetched" = 0 ]; then
      echo "fr: cannot read the plan format: origin/fr-config was not fetched; run git fetch origin fr-config:refs/remotes/origin/fr-config, then validate again" >&2
      exit 2
    fi
    PROFILE=""  # no format on that branch is the default one, never the product's own file
    if git -C "$REPO_ROOT" cat-file -e "$_fr_blob" 2>/dev/null; then
      PROFILE="$(mktemp)"
      trap 'rm -f "$PROFILE"' EXIT
      git -C "$REPO_ROOT" cat-file blob "$_fr_blob" > "$PROFILE"
    fi
  elif [ "$FR_PLACEMENT_SEEN" = stealth ] && [ "$_fr_space" != "$REPO_ROOT" ] \
    && [ ! -e "${_fr_space%/*}/.git" ]; then
    # The tracking clone beside it is asked: no `<branch>-config` there means no format.
    _fr_clone="${_fr_space%/*}"
    _fr_track="${_fr_clone%-config}"
    _fr_branch="$(git -C "$_fr_track" symbolic-ref -q --short HEAD 2>/dev/null)" || _fr_branch=""
    _fr_rc=1
    if [ -n "$_fr_branch" ] && [ -e "$_fr_track/.git" ]; then
      _fr_rc=0
      git -C "$_fr_track" ls-remote --exit-code origin "refs/heads/$_fr_branch-config" >/dev/null 2>&1 || _fr_rc=$?
    fi
    if [ "$_fr_rc" -ne 2 ]; then
      echo "fr: cannot read the plan format: the stealth configuration clone $_fr_clone does not exist; fr isolation up makes it" >&2
      exit 2
    fi
  elif [ ! -f "$PROFILE" ] && [ "$_fr_fetched" = 0 ] \
    && { [ -z "$FR_PLACEMENT_SEEN" ] || [ "$FR_PLACEMENT_SEEN" = repo ]; }; then
    # A quiet repo looks like a `repo` one in a clone that lacks fr-config, so say so.
    _fr_every="$(git -C "$REPO_ROOT" config --get-all remote.origin.fetch 2>/dev/null)" || _fr_every=""
    if [ -n "$_fr_every" ] && { ! printf '%s\n' "$_fr_every" | grep -qF 'refs/heads/*:' \
      || [ "$(git -C "$REPO_ROOT" rev-parse --is-shallow-repository 2>/dev/null)" = true ]; }; then
      echo "fr: using the default plan format: this clone may lack the branch that holds .fr/plan-config.yaml (it is shallow or fetches some branches only)" >&2
    fi
  fi
fi

if [ -f "$PROFILE" ]; then
  FILENAME_PATTERN=$(sed -n '/^plan:/,/^[^ ]/{ s/^  filename: *"\(.*\)"/\1/p; }' "$PROFILE" | head -1)
  REQUIRED_HEADERS=$(sed -n '/^header:/,/^[^ ]/{/^  required:/,/^  [^ ]/{/^    - /{ s/^    - //p; };};}' "$PROFILE")
  STATUS_VALUES=$(sed -n '/^header:/,/^[^ ]/{/status_values:/,/^  [^ ]/{/^    - /{ s/^    - //p; };};}' "$PROFILE")
else
  FILENAME_PATTERN="YYYY-MM-DD-{name}.md"
  REQUIRED_HEADERS="Status"
  STATUS_VALUES=""
fi

if ! echo "$REQUIRED_HEADERS" | grep -q "Status"; then
  REQUIRED_HEADERS="$REQUIRED_HEADERS
Status"
fi

validate_file() {
  local f="$1"
  local base
  base="$(basename "$f" .md)"

  # Filename validation
  case "$FILENAME_PATTERN" in
    *"{layer}"*)
      if ! [[ "$base" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}--[a-z]+--[a-z0-9].*$ ]]; then
        ERRORS+=("$base: malformed filename (expected YYYY-MM-DD--<layer>--<details>)")
      fi
      ;;
    *)
      if ! [[ "$base" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}-[a-z0-9].*$ ]]; then
        ERRORS+=("$base: malformed filename (expected YYYY-MM-DD-<name>)")
      fi
      ;;
  esac

  # Header validation
  local header
  header=$(head -20 "$f")

  while IFS= read -r field; do
    [ -z "$field" ] && continue
    if ! echo "$header" | grep -q "\*\*${field}:\*\*"; then
      ERRORS+=("$base: missing **${field}:** line in header")
    fi
  done <<< "$REQUIRED_HEADERS"

  # Spec reference validation
  if echo "$REQUIRED_HEADERS" | grep -q "Spec"; then
    if echo "$header" | grep -q '\*\*Spec:\*\*'; then
      local spec_ref
      spec_ref=$(echo "$header" | sed -n 's/.*\*\*Spec:\*\* `\([^`]*\)`.*/\1/p' | head -1)
      if [ -z "$spec_ref" ]; then
        ERRORS+=("$base: **Spec:** line has no backtick-enclosed path")
      elif [ "$spec_ref" != "none" ] && [[ "$spec_ref" != willikins/* ]] && [[ "$spec_ref" != frank/* ]] && [[ "$spec_ref" != content-factory/* ]]; then
        if [ ! -f "$REPO_ROOT/$spec_ref" ]; then
          ERRORS+=("$base: spec ref not found: $spec_ref")
        fi
      fi
    fi
  fi

  # Status value validation
  if [ -n "$STATUS_VALUES" ]; then
    local status_val
    status_val=$(echo "$header" | sed -n 's/.*\*\*Status:\*\* \(.*\)/\1/p' | head -1)
    status_val="${status_val%% (*}"
    status_val="${status_val#semi-}"
    if [ -n "$status_val" ] && ! echo "$STATUS_VALUES" | grep -qx "$status_val"; then
      ERRORS+=("$base: invalid status '$status_val' — allowed: $(echo "$STATUS_VALUES" | tr '\n' ', ')")
    fi
  fi

  # Structure validation
  local has_phases=false
  if grep -q '^## Phase [0-9]' "$f"; then
    has_phases=true
  fi

  if $has_phases; then
    while IFS= read -r line; do
      if ! [[ "$line" =~ \[(manual|agentic)\] ]]; then
        ERRORS+=("$base: untagged phase: $line")
      fi
    done < <(grep '^## Phase [0-9]' "$f")

    if grep -q '^## Task [0-9]' "$f"; then
      ERRORS+=("$base: uses '## Task' — should be '### Task' (h3 inside Phase)")
    fi
  else
    if grep -q '^## Task [0-9]' "$f"; then
      ERRORS+=("$base: uses '## Task' — should be '### Task'")
    fi
  fi
}

if [ ${#FILES[@]} -gt 0 ]; then
  for f in "${FILES[@]}"; do
    [ -f "$f" ] && validate_file "$f"
  done
else
  # Nothing validated must not read as a pass: say so when fr could not name the placement.
  case "$FR_PLACEMENT_SEEN" in
    unknown*)
      echo "fr: the plans below $REPO_ROOT/$_fr_art are ignored under placement $FR_PLACEMENT_SEEN: run fr settings paths --shell --no-create to see why, then validate again" >&2
      ;;
  esac
  # Live plans, the canonical archive (2026-06-05 spec), the legacy one of unmigrated repos.
  for _fr_dir in "${FR_PLANS_DIR:-}" "${FR_ARCHIVED_PLANS_DIR:-}" "${FR_LEGACY_ARCHIVED_PLANS_DIR:-}"; do
    [ -n "$_fr_dir" ] || continue
    for f in "$_fr_dir"/*.md; do
      [ -e "$f" ] && validate_file "$f"
    done
  done
fi

if [ ${#ERRORS[@]} -gt 0 ]; then
  echo "Plan validation failed:" >&2
  for e in "${ERRORS[@]}"; do
    echo "  - $e" >&2
  done
  exit 1
fi
