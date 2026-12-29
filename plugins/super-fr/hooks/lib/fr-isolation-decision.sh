#!/bin/bash
# Pure fr-isolation edit decision — no stdin/stdout protocol, no tool-name
# gating, no harness-specific deny shape. The caller (a per-harness hook
# entrypoint) parses its own tool payload, extracts the target file path, and
# formats its own deny output. This library answers only one question: given an
# absolute target path, should an edit be BLOCKED in the current fr-isolation
# context?
#
#   fr_isolation_decide_edit <file>
#     returns 0  -> ALLOW (edit may proceed)
#     returns 1  -> BLOCK (edit is outside a valid fr-isolation workspace)
#
# Honors FR_BASE_OK=1 and a `.fr/isolation-allow` globlist in the repo's working tree
# (`.fr-isolation-allow` at the root is its fallback before fr 9.2; spec 2026-11-19 S1 R8,
# R13; spec 2026-11-28-s1-followups R7).
# Shared by the Claude Code PreToolUse hook (plugins/super-fr/hooks/
# fr-isolation-required.sh) and the Hermes pre_tool_call hook
# (plugins/super-fr/hooks/hermes/fr-isolation-required.sh) so the marker /
# allowlist / fr-enabled logic lives in exactly one tested place.
#
# JSON parsing is load-bearing (marker parsing). It goes through fr_json_field /
# fr_json_file_field below, which resolve an interpreter from ABSOLUTE paths so
# a stripped service PATH cannot disarm the guards. Callers run under `set -eu`;
# call the decision functions from inside an `if` so a deny (`return 1`) does
# not trip `set -e`.

# --- dependency-free JSON parsing ------------------------------------------
#
# History: these hooks used to shell out to a bare `jq`. On the Hermes agent pod
# jq lives on the PVC under the user's ~/.local/bin, which the gateway service
# PATH omits — every hook invocation died with `jq: command not found` (exit
# 127). Under `set -eu` that aborted the script BEFORE it printed a decision,
# which the harness treats as "no opinion": the guards were silently disarmed.
# A partial repair that added a fail-closed `command -v jq` check then locked
# the agent out of its own terminal, because the same PATH gap still applied and
# the refusal now fired on every call.
#
# The fix is to stop depending on a PATH lookup at all: prefer python3's stdlib
# (present at an absolute path in every environment that runs these hooks) and
# keep a resolved jq as a second, independent parser. A resolution failure is
# reported to the caller, which MUST turn it into an explicit refusal — never a
# silent pass.
#
# Both candidate lists are overridable (space-separated; bare names go through
# PATH, absolute paths are probed directly) for deployments that put the
# interpreter somewhere unusual — and so the no-parser branch stays testable:
#   FR_PYTHON_CANDIDATES, FR_JQ_CANDIDATES

FR_JSON_KIND=""
FR_JSON_BIN=""

: "${FR_PYTHON_CANDIDATES:=python3 /usr/bin/python3 /usr/local/bin/python3 /bin/python3}"
: "${FR_JQ_CANDIDATES:=jq ${HOME:-/nonexistent}/.local/bin/jq /usr/local/bin/jq /usr/bin/jq /opt/homebrew/bin/jq}"

# fr_which <name>: echo the first executable regular file <name> in an ABSOLUTE PATH
# entry, or return 1. Not `command -v`: that honours a RELATIVE entry (`.`, `bin`, an
# empty one), i.e. a file in whatever directory the hook runs from, possibly one an
# agent wrote in the base clone (super-fr#1484). Same walk as fr_git_resolve and
# fr_fr_resolve below, and as the OpenCode plugin's src/tools.ts.
fr_which() {
  _fr_wrest="${PATH:-}:"
  while [ -n "$_fr_wrest" ]; do
    _fr_wdir=${_fr_wrest%%:*}
    _fr_wrest=${_fr_wrest#*:}
    case "$_fr_wdir" in /*) ;; *) continue ;; esac
    if [ -f "$_fr_wdir/$1" ] && [ -x "$_fr_wdir/$1" ]; then
      printf '%s\n' "$_fr_wdir/$1"
      return 0
    fi
  done
  return 1
}

# _fr_first_candidate <list>: echo the first usable entry of a candidate list (bare
# names through fr_which, absolute paths probed directly), or return 1.
_fr_first_candidate() {
  # Word-splitting the candidate list is intentional.
  # shellcheck disable=SC2086
  for _fr_c in $1; do
    case "$_fr_c" in
      /*) if [ -f "$_fr_c" ] && [ -x "$_fr_c" ]; then printf '%s\n' "$_fr_c"; return 0; fi ;;
      *) if fr_which "$_fr_c"; then return 0; fi ;;
    esac
  done
  return 1
}

# Probe one candidate; on success set FR_JSON_BIN and return 0.
_fr_try_parser() {
  _fr_res=$(_fr_first_candidate "$1") || return 1
  FR_JSON_BIN="$_fr_res"
  return 0
}

# --- jq and gh, for the hooks that script them ------------------------------
#
# Several hooks use jq filters no fr_json_field call can express, and the push guard
# asks gh for a PR's state. They run the binaries resolved here, never a bare name
# (super-fr#1481): `fr_jq` / `fr_gh` return 127, as a missing command would, when
# nothing resolves, so each hook keeps its own "tool missing" posture, and
# tests/unit/test_hooks_planted_tools.py fails on a bare `jq`/`gh` in any hook.

FR_JQ_BIN=""
FR_GH_BIN=""
: "${FR_GH_CANDIDATES:=gh /usr/local/bin/gh /usr/bin/gh /opt/homebrew/bin/gh}"

# returns 0 -> FR_JQ_BIN set; 1 -> no jq
fr_jq_resolve() {
  [ -n "$FR_JQ_BIN" ] && return 0
  FR_JQ_BIN=$(_fr_first_candidate "$FR_JQ_CANDIDATES") || { FR_JQ_BIN=""; return 1; }
}

# returns 0 -> FR_GH_BIN set; 1 -> no gh
fr_gh_resolve() {
  [ -n "$FR_GH_BIN" ] && return 0
  FR_GH_BIN=$(_fr_first_candidate "$FR_GH_CANDIDATES") || { FR_GH_BIN=""; return 1; }
}

fr_jq() {
  fr_jq_resolve || return 127
  "$FR_JQ_BIN" "$@"
}

fr_gh() {
  fr_gh_resolve || return 127
  "$FR_GH_BIN" "$@"
}

# Resolve a JSON parser once. Sets FR_JSON_KIND/FR_JSON_BIN.
#   returns 0 -> a parser is available
#   returns 1 -> no parser at all (caller must refuse explicitly)
fr_json_resolve() {
  [ -n "$FR_JSON_KIND" ] && return 0

  # Word-splitting the candidate lists is intentional.
  # shellcheck disable=SC2086
  for _fr_cand in $FR_PYTHON_CANDIDATES; do
    # A python3 that resolves but cannot run (a pyenv shim with no version for this
    # cwd, the Xcode CLT stub) is skipped, so jq still gets its turn: one interpreter
    # start, once per hook run.
    if _fr_try_parser "$_fr_cand" && "$FR_JSON_BIN" -I -c '' >/dev/null 2>&1; then
      FR_JSON_KIND=python3
      return 0
    fi
  done
  # shellcheck disable=SC2086
  for _fr_cand in $FR_JQ_CANDIDATES; do
    if _fr_try_parser "$_fr_cand"; then
      FR_JSON_KIND=jq
      return 0
    fi
  done

  return 1
}

# fr_json_field <dotted.path>
#   JSON document on stdin. Echoes the string value, or "" when the key is
#   absent / null. Echoes the sentinel __HOOK_PARSE_ERROR__ when the document
#   itself is not valid JSON, so a caller can tell "absent" from "malformed".
#   returns 1 only when no parser could be resolved.
fr_json_field() {
  fr_json_resolve || return 1
  if [ "$FR_JSON_KIND" = "python3" ]; then
    # `python3 -c` (NOT a heredoc): stdin must stay free to carry the payload.
    # `-I` (isolated): no cwd on sys.path, no PYTHON* variables, no user site. Without
    # it a `json.py` in the hook's cwd is the `json` this imports (super-fr#1484).
    "$FR_JSON_BIN" -I -c '
import json, sys
try:
    data = json.load(sys.stdin)
except Exception:
    print("__HOOK_PARSE_ERROR__")
    sys.exit(0)
# Every payload this library reads (tool call, marker, `gh --json`) is an
# object. A valid-JSON non-object is still a payload we cannot honor, so it is
# a parse error, not an absent key.
if not isinstance(data, dict):
    print("__HOOK_PARSE_ERROR__")
    sys.exit(0)
for part in sys.argv[1].split("."):
    if not isinstance(data, dict):
        data = ""
        break
    data = data.get(part, "")
print("" if data is None else data)
' "$1"
  else
    if _fr_out=$("$FR_JSON_BIN" -r ".$1 // empty" 2>/dev/null); then
      printf '%s\n' "$_fr_out"
    else
      printf '%s\n' '__HOOK_PARSE_ERROR__'
    fi
  fi
}

# fr_json_file_field <file> <dotted.path> — same, reading a JSON file.
fr_json_file_field() {
  [ -r "$1" ] || { printf '%s\n' '__HOOK_PARSE_ERROR__'; return 0; }
  fr_json_field "$2" < "$1"
}

# --- git resolution --------------------------------------------------------
#
# git is the OTHER load-bearing dependency, and it fails the same silent way:
# `_fr_toplevel_of` cannot distinguish "this is not a git repo" (allow — genuinely
# not our concern) from "git is not runnable here" (every decision degrades to
# allow, i.e. the guard is disarmed). Resolve it from absolute paths for the same
# reason as the JSON parser, and let a hook entrypoint ask explicitly via
# fr_git_resolve so it can refuse instead of silently passing.

FR_GIT_BIN=""
: "${FR_GIT_CANDIDATES:=git /usr/bin/git /usr/local/bin/git /bin/git /opt/homebrew/bin/git}"

# Resolve git once into FR_GIT_BIN.
#   returns 0 -> git is available; 1 -> no usable git
fr_git_resolve() {
  [ -n "$FR_GIT_BIN" ] && return 0
  # Word-splitting the candidate list is intentional.
  # shellcheck disable=SC2086
  for _fr_cand in $FR_GIT_CANDIDATES; do
    case "$_fr_cand" in
      /*)
        [ -x "$_fr_cand" ] || continue
        FR_GIT_BIN="$_fr_cand"
        ;;
      *)
        # Walk PATH like fr_fr_resolve: `command -v` honours a RELATIVE entry (`.`,
        # `bin`, an empty one), i.e. a file in whatever directory the hook runs from.
        # Only an absolute entry's executable regular file is ever git.
        _fr_grest="${PATH:-}:"
        while [ -n "$_fr_grest" ]; do
          _fr_gdir=${_fr_grest%%:*}
          _fr_grest=${_fr_grest#*:}
          case "$_fr_gdir" in /*) ;; *) continue ;; esac
          if [ -f "$_fr_gdir/$_fr_cand" ] && [ -x "$_fr_gdir/$_fr_cand" ]; then
            FR_GIT_BIN="$_fr_gdir/$_fr_cand"
            return 0
          fi
        done
        continue
        ;;
    esac
    return 0
  done
  return 1
}

# fr_git <args...>: run the git fr_git_resolve trusts (absolute PATH entries, or an
# absolute FR_GIT_CANDIDATES entry), never one a relative PATH entry reaches. Returns 127,
# as a missing command would, when there is none, so each hook's own "no git" posture
# holds: the SessionStart and worktree hooks fail open, the Bash guard stays armed
# (super-fr#1429; independent review of #1478, item 1). Every hook runs git through this,
# and tests/unit/test_hooks_planted_git.py fails on a bare `git` command in any of them.
fr_git() {
  fr_git_resolve || return 127
  "$FR_GIT_BIN" "$@"
}

# The variables by which an inherited environment picks another repository than the
# directory asked about: `fr.git._REPO_ENV`, the list Python drops
# (tests/unit/test_isolation_decision_cases.py keeps the two equal).
_FR_GIT_REPO_ENV="GIT_DIR GIT_COMMON_DIR GIT_WORK_TREE GIT_IMPLICIT_WORK_TREE GIT_PREFIX GIT_INDEX_FILE GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES GIT_QUARANTINE_PATH GIT_SHALLOW_FILE GIT_GRAFT_FILE GIT_NO_REPLACE_OBJECTS GIT_REPLACE_REF_BASE GIT_CONFIG"

# _fr_git_repo_env_clear — unset them; call it in a subshell or command substitution.
_fr_git_repo_env_clear() {
  # shellcheck disable=SC2086  # one word per name
  unset $_FR_GIT_REPO_ENV
}

# --- internal helpers (shared by decide_edit and decide_cwd) ---------------

# Echo the resolved git toplevel for a directory, or return non-zero.
# Returning non-zero when git itself is unavailable preserves the historical
# "treat as not-a-repo" behavior for callers that do not check fr_git_resolve;
# the Hermes entrypoints DO check, and refuse.
_fr_toplevel_of() {
  fr_git_resolve || return 1
  _fr_t=$(_fr_git_repo_env_clear; "$FR_GIT_BIN" -C "$1" rev-parse --show-toplevel 2>/dev/null) || return 1
  [ -n "$_fr_t" ] || return 1
  (cd "$_fr_t" 2>/dev/null && pwd -P) || return 1
}

# --- fr resolution ----------------------------------------------------------
#
# `fr` is asked only for an artifact path, never for the fr-enabled answer alone, and
# it is resolved the way the OpenCode plugin's src/fr.ts resolves it (review p6-r2):
# `command -v` honours a RELATIVE PATH entry (`.`, `bin`, an empty one), which names a
# file in whatever directory the hook runs from, possibly one planted in the repo being
# edited. So: an absolute FR_HARNESS_FR naming an executable file (a pin that is a
# path; the identity string fr-binary-pin.sh exports is not one, and falls through),
# else the first ABSOLUTE PATH entry holding an executable regular `fr`. That exact
# path is what runs. No subprocess is spent finding it.

FR_FR_BIN=""

# Resolve fr once into FR_FR_BIN.  returns 0 -> resolved; 1 -> no trusted fr
fr_fr_resolve() {
  [ -n "$FR_FR_BIN" ] && return 0
  case "${FR_HARNESS_FR:-}" in
    /*)
      if [ -f "$FR_HARNESS_FR" ] && [ -x "$FR_HARNESS_FR" ]; then
        FR_FR_BIN=$FR_HARNESS_FR
        return 0
      fi
      ;;
  esac
  _fr_rest="${PATH:-}:"
  while [ -n "$_fr_rest" ]; do
    _fr_dir=${_fr_rest%%:*}
    _fr_rest=${_fr_rest#*:}
    case "$_fr_dir" in /*) ;; *) continue ;; esac
    if [ -f "$_fr_dir/fr" ] && [ -x "$_fr_dir/fr" ]; then
      FR_FR_BIN="$_fr_dir/fr"
      return 0
    fi
  done
  return 1
}

# fr_bounded <seconds> <outfile> <cmd...>
#   Run cmd with its stdout written to <outfile>, SIGKILLed after <seconds>; returns its
#   status (a killed run returns non-zero). No `timeout(1)`: macOS has none. Output goes
#   to a FILE, not a pipe: a grandchild that outlives the kill would hold a pipe open and
#   make a `$(…)` wait for it, which is the unbounded wait this exists to prevent.
fr_bounded() {
  _fr_secs=$1
  _fr_bout=$2
  shift 2
  _fr_bounded_in "$_fr_secs" /dev/null "$_fr_bout" "$@"
}

# _fr_bounded_in <seconds> <infile> <outfile> <cmd...> — fr_bounded with cmd's stdin read
# from <infile> (an async command's stdin is otherwise /dev/null).
_fr_bounded_in() {
  _fr_secs=$1
  _fr_bin=$2
  _fr_bout=$3
  shift 3
  "$@" < "$_fr_bin" > "$_fr_bout" &
  _fr_bpid=$!
  (
    trap 'kill "$_fr_sleep" 2>/dev/null; exit 0' TERM
    sleep "$_fr_secs" &
    _fr_sleep=$!
    wait "$_fr_sleep"
    kill -9 "$_fr_bpid" 2>/dev/null
  ) >/dev/null 2>&1 &
  _fr_wd=$!
  _fr_brc=0
  { wait "$_fr_bpid"; } 2>/dev/null || _fr_brc=$?
  kill "$_fr_wd" 2>/dev/null || true
  { wait "$_fr_wd"; } 2>/dev/null || true
  return "$_fr_brc"
}

# The bound on one `fr settings paths` from a hook, in seconds.
: "${FR_PATHS_TIMEOUT:=5}"

# fr_settings_paths <toplevel>
#   Print `fr settings paths --shell --no-create` for <toplevel>: bounded, run from it
#   with FR_REPO_ROOT set to it, and read-only (it never creates the `fr` branch or the
#   fr worktree, review p6-r4). Non-zero when no trusted fr resolves, or it fails or
#   times out.
fr_settings_paths() {
  fr_fr_resolve || return 1
  _fr_tmp=$(mktemp 2>/dev/null) || return 1
  _fr_prc=0
  (cd "$1" 2>/dev/null && FR_REPO_ROOT="$1" fr_bounded "$FR_PATHS_TIMEOUT" "$_fr_tmp" \
    "$FR_FR_BIN" settings paths --shell --no-create 2>/dev/null) || _fr_prc=$?
  [ "$_fr_prc" -eq 0 ] && cat "$_fr_tmp"
  rm -f "$_fr_tmp"
  return "$_fr_prc"
}

# fr_paths_value <answer> <KEY> — one key of a `--shell` answer, unquoted, never eval'd.
fr_paths_value() {
  printf '%s\n' "$1" | sed -n "s/^$2=//p" | head -n 1 | sed -e "s/^'//" -e "s/'\$//"
}

# _fr_common_dir_of <toplevel> — the repository's common git dir, read from the
# filesystem (no subprocess): `.git` as a dir, or a `gitdir:` file (a linked worktree),
# then its `commondir`. Non-zero when it cannot be read.
_fr_common_dir_of() {
  if [ -d "$1/.git" ]; then
    _fr_gd="$1/.git"
  elif [ -f "$1/.git" ]; then
    _fr_line=""
    IFS= read -r _fr_line < "$1/.git" || [ -n "$_fr_line" ] || return 1
    case "$_fr_line" in "gitdir: "*) _fr_gd=${_fr_line#gitdir: } ;; *) return 1 ;; esac
    case "$_fr_gd" in /*) ;; *) _fr_gd="$1/$_fr_gd" ;; esac
  else
    return 1
  fi
  if [ -f "$_fr_gd/commondir" ]; then
    _fr_cd=""
    IFS= read -r _fr_cd < "$_fr_gd/commondir" || [ -n "$_fr_cd" ] || return 1
    case "$_fr_cd" in /*) _fr_gd=$_fr_cd ;; *) _fr_gd="$_fr_gd/$_fr_cd" ;; esac
  fi
  printf '%s\n' "$_fr_gd"
}

# --- the end of S1's transition (spec 2026-11-28-s1-followups R7-R9) ---------------
#
# From fr 9.2 on (every 9.2 pre-release included) the old forms are no longer read: the
# old allowlist `.fr-isolation-allow`, a placement from the old switch
# `origin/fr:settings.yaml`, the note about two differing switches. The library decides
# the end from ITS OWN release, read from the version source beside it in every delivered
# location: the plugin's `.claude-plugin/plugin.json` (Claude Code, `$lib/../..`), else the
# `VERSION` that `fr hermes install` writes at the hook tree's root (Hermes, `$lib/..`).
# Neither readable counts as ended; `FR_OLD_PATHS=refuse` ends it early, and nothing keeps
# it open. `FR_REFUSE_FROM` is the same line as `fr.config.transition.REFUSE_FROM` and
# marker.ts `REFUSE_FROM` (tests/unit/test_transition_gate.py keeps the three equal).
FR_REFUSE_FROM=9.2 # fr-refuse-from
FR_DECISION_LIB_DIR=$(cd "$(dirname "${BASH_SOURCE[0]:-$0}")" 2>/dev/null && pwd) || FR_DECISION_LIB_DIR=""

# _fr_version_line <file> <key-prefix-regex> — sets _fr_vmajor/_fr_vminor from the first
# line of <file> that matches `<prefix><major>.<minor>`; non-zero when none does. A plain
# read loop: no parser and no subprocess, so a stripped PATH cannot change the answer.
_fr_version_line() {
  [ -f "$1" ] || return 1
  while IFS= read -r _fr_vl || [ -n "$_fr_vl" ]; do
    if [[ "$_fr_vl" =~ $2([0-9]+)\.([0-9]+) ]]; then
      _fr_vmajor=${BASH_REMATCH[1]}
      _fr_vminor=${BASH_REMATCH[2]}
      return 0
    fi
  done <"$1"
  return 1
}

# _fr_transition_ended — 0 when S1's transition has ended for this library's release.
_fr_transition_ended() {
  [ "${FR_OLD_PATHS:-}" = refuse ] && return 0
  [ -n "$FR_DECISION_LIB_DIR" ] || return 0
  _fr_version_line "$FR_DECISION_LIB_DIR/../../.claude-plugin/plugin.json" \
    '^[[:space:]]*"version"[[:space:]]*:[[:space:]]*"' ||
    _fr_version_line "$FR_DECISION_LIB_DIR/../VERSION" '^[[:space:]]*' ||
    return 0
  _fr_rmajor=${FR_REFUSE_FROM%%.*}
  _fr_rminor=${FR_REFUSE_FROM#*.}
  [ $((10#$_fr_vmajor)) -gt "$_fr_rmajor" ] && return 0
  [ $((10#$_fr_vmajor)) -eq "$_fr_rmajor" ] && [ $((10#$_fr_vminor)) -ge "$_fr_rminor" ] && return 0
  return 1
}

# The quiet switch's locations, newest first (spec 2026-11-19-event-driven-a-la-carte
# S1 R5, R13): `.fr/settings.yaml` on `fr-config`, then the old root `settings.yaml` on
# `fr`. The OpenCode plugin's `SWITCH_LOCATIONS` (marker.ts) is the same list, and
# tests/unit/test_isolation_decision_core.py keeps the two from drifting.
FR_SWITCH_NEW='refs/remotes/origin/fr-config:.fr/settings.yaml' # fr-switch-location
FR_SWITCH_OLD='refs/remotes/origin/fr:settings.yaml'             # fr-switch-location

# fr_switch_ref_maybe <toplevel>
#   0 when `refs/remotes/origin/fr-config` or `refs/remotes/origin/fr` may exist: a loose
#   ref, a packed-refs line, a reftable store (not readable without git, so "maybe"), or
#   a git dir that cannot be read at all. 1 only when the filesystem says positively that
#   neither does. NO subprocess (review p6-r8): it is the precondition that keeps a plain
#   repo's nag and gate from spawning `fr` (review p6-r1). It never decides fr-enabled by
#   itself.
fr_switch_ref_maybe() {
  _fr_common=$(_fr_common_dir_of "$1") || return 0
  [ -d "$_fr_common" ] || return 0
  [ -e "$_fr_common/refs/remotes/origin/fr" ] && return 0
  [ -e "$_fr_common/refs/remotes/origin/fr-config" ] && return 0
  [ -d "$_fr_common/reftable" ] && return 0
  if [ -f "$_fr_common/packed-refs" ]; then
    while IFS= read -r _fr_line || [ -n "$_fr_line" ]; do
      case "$_fr_line" in *" refs/remotes/origin/fr" | *" refs/remotes/origin/fr-config") return 0 ;; esac
    done < "$_fr_common/packed-refs"
  fi
  return 1
}

# _fr_read_switch <toplevel> — sets `_fr_switch` to the switch's text: the file at
# `FR_SWITCH_NEW`, else (before fr 9.2 only) the one at `FR_SWITCH_OLD` (R13). Non-zero when neither can be
# read. Two files that are both there and differ (by blob, so byte for byte, as fr
# compares them, R6) set a text `_fr_switch_enabled` reads as fr-enabled and never as
# canonical quiet: the repo is gated and no quiet worktree is a write target (fail
# closed, as for an unreadable spelling). Needs `fr_git_resolve` done.
_fr_read_switch() {
  _fr_snew=$("$FR_GIT_BIN" -C "$1" rev-parse --verify --quiet "$FR_SWITCH_NEW" 2>/dev/null) || _fr_snew=""
  _fr_sold=$("$FR_GIT_BIN" -C "$1" rev-parse --verify --quiet "$FR_SWITCH_OLD" 2>/dev/null) || _fr_sold=""
  if _fr_transition_ended; then
    # Past the end only the new switch decides the placement (R7). An old one alone keeps
    # the repo fr-enabled when it would be (it names quiet, or fails closed), but is never
    # quiet, so its worktrees are no write targets (R8); one naming no quiet is plain.
    if [ -z "$_fr_snew" ]; then
      [ -n "$_fr_sold" ] || return 1
      _fr_switch=$("$FR_GIT_BIN" -C "$1" cat-file -p "$_fr_sold" 2>/dev/null) || return 1
      if _fr_switch_enabled "$_fr_switch"; then _fr_switch='placement: only the old switch'; fi
      return 0
    fi
    _fr_sold=""
  fi
  if [ -n "$_fr_snew" ] && [ -n "$_fr_sold" ] && [ "$_fr_snew" != "$_fr_sold" ]; then
    _fr_switch='placement: two switches that differ'
    return 0
  fi
  _fr_sblob=${_fr_snew:-$_fr_sold}
  [ -n "$_fr_sblob" ] || return 1
  _fr_switch=$("$FR_GIT_BIN" -C "$1" cat-file -p "$_fr_sblob" 2>/dev/null) || return 1
}

# Return 0 if the given resolved toplevel is fr-enabled, else 1 (spec 2026-11-04
# repo-feature-settings R26). fr-enabled is any of the DIRECT checks, none of which
# needs `fr`:
#   - a devcontainer profile, or an fr plan home in the checkout: the live plans dir, the
#     archive, or the legacy archived-plans dir (super-fr#1277; the legacy test; it
#     runs whether or not `fr` resolves, plan-journal decision p6-plans-test-always);
#   - a workspace whose `.fr-isolation` marker records `placement` quiet or stealth;
#   - the QUIET switch: the last fetched `refs/remotes/origin/fr-config:.fr/settings.yaml`
#     (or the old `refs/remotes/origin/fr:settings.yaml`, `_fr_read_switch`), with
#     an origin remote (R23: no origin is `repo`), that cannot be read positively as
#     `repo` (`_fr_switch_enabled`).
# The switch is read only when either ref may exist (`fr_switch_ref_maybe`,
# filesystem only), so a plain repo spawns neither git nor `fr` for placement (review
# p6-r1, pr1431-n6). Only then the resolver is asked, bounded, whether
# it names a quiet/stealth placement or an existing FR_PLANS_DIR. A missing, failing,
# slow or garbled `fr` can only fail to ADD an enabled answer, never remove one.
_fr_is_enabled() {
  for _fr_cfg in "$1"/.devcontainer/*/devcontainer.json; do
    [ -f "$_fr_cfg" ] && return 0
  done
  # Either artifact root, for good (spec 2026-12-09-quiet-cutover R48): a repo not yet renamed
  # to docs/fr stays gated.
  [ -d "$1/docs/fr/plans" ] && return 0  # fr-paths-fallback
  [ -d "$1/docs/fr/implemented/plans" ] && return 0  # fr-paths-fallback
  [ -d "$1/docs/fr/archived-plans" ] && return 0  # fr-paths-fallback
  [ -d "$1/docs/superpowers/plans" ] && return 0  # fr-paths-fallback
  [ -d "$1/docs/superpowers/implemented/plans" ] && return 0  # fr-paths-fallback
  [ -d "$1/docs/superpowers/archived-plans" ] && return 0  # fr-paths-fallback
  _fr_placement_enabled "$1" && return 0
  _fr_paths_enabled "$1" && return 0
  return 1
}

# The marker's `placement` (quiet or stealth) or the quiet switch, read directly. The
# filesystem answers first (review pr1431-n6): the marker, then `fr_switch_ref_maybe`,
# so a repo with no `refs/remotes/origin/fr` spawns no git for the placement question.
_fr_placement_enabled() {
  if [ -f "$1/.fr-isolation" ]; then
    _fr_pl=$(fr_json_file_field "$1/.fr-isolation" placement 2>/dev/null) || _fr_pl=""
    case "$_fr_pl" in quiet | stealth) return 0 ;; esac
  fi
  fr_switch_ref_maybe "$1" || return 1
  fr_git_resolve || return 1
  "$FR_GIT_BIN" -C "$1" config --get remote.origin.url >/dev/null 2>&1 || return 1
  _fr_read_switch "$1" || return 1
  _fr_switch_enabled "$_fr_switch"
}

# _fr_switch_enabled <settings.yaml text> (review p6-r3)
#   0 when the switch is quiet OR cannot be read positively as `repo`. fr refuses every
#   spelling of `placement` but one (`fr.placement.quiet.switch_spelling_problem`): the
#   line `placement: <value>` at column 0, unquoted, no comment, the only live line
#   naming placement. So: that line saying `quiet` is quiet; it saying `repo`, or no
#   live line naming placement at all (the default), is repo; ANYTHING else (a quoted,
#   commented, flow, indented or doubled spelling) fails closed, as fr-enabled.
_fr_switch_enabled() {
  _fr_live=0
  _fr_canon=""
  while IFS= read -r _fr_line || [ -n "$_fr_line" ]; do
    _fr_line=${_fr_line%$'\r'}
    case "$_fr_line" in *placement*) ;; *) continue ;; esac
    _fr_trim=${_fr_line#"${_fr_line%%[![:space:]]*}"}
    case "$_fr_trim" in '#'*) continue ;; esac
    _fr_live=$((_fr_live + 1))
    case "$_fr_line" in 'placement: quiet' | 'placement: repo') _fr_canon=$_fr_line ;; esac
  done <<FR_SWITCH_EOF
$1
FR_SWITCH_EOF
  [ "$_fr_live" -eq 0 ] && return 1
  [ "$_fr_live" -eq 1 ] && [ "$_fr_canon" = "placement: repo" ] && return 1
  return 0
}

# Ask the resolver, only past the cheap precondition. Never evals its output: two keys
# are read by name and a value that does not look like a plain path is ignored.
_fr_paths_enabled() {
  fr_switch_ref_maybe "$1" || return 1
  _fr_out=$(fr_settings_paths "$1") || return 1
  case "$(fr_paths_value "$_fr_out" FR_PLACEMENT)" in quiet | stealth) return 0 ;; esac
  _fr_plans=$(fr_paths_value "$_fr_out" FR_PLANS_DIR)
  case "$_fr_plans" in /*) [ -d "$_fr_plans" ] && return 0 ;; esac
  return 1
}

# Return 0 if the toplevel carries a VALID isolation marker. Both modes require
# recorded toplevel == current toplevel (defeats a marker copied elsewhere).
# Then the mode branch:
#   worktree — the toplevel must be a LINKED worktree (git-common-dir !=
#     git-dir); this defeats a stale marker copied into the primary tree.
#     Branch drift (gh#553) is deliberately NOT part of validity: the Bash
#     guards read this too, and treating a drifted worktree as a base clone
#     blocks the `git switch` that recovers it. fr_isolation_decide_edit
#     checks drift on its own (see _fr_branch_drift).
#   external — a preparer's claim over its own checkout: require live container
#     evidence (/.dockerenv, /run/.containerenv, or $KUBERNETES_SERVICE_HOST),
#     so a marker forged on a bare host never validates.
# Any other mode — and any unreadable/unparseable marker, or a missing JSON
# parser — fails CLOSED.
# Return 0 (drifted) when the worktree-mode marker at the toplevel records a
# `branch` and HEAD is a DIFFERENT branch; sets _fr_marker_branch and
# _fr_head_branch for the caller's message. fr's state is keyed on the marker's
# branch, so a `git checkout -b` inside the workspace silently decouples the
# two (gh#553). A detached HEAD (mid-rebase, bisect) is not another branch, and
# a marker with no `branch` has nothing to compare: neither is drift.
_fr_branch_drift() {
  _fr_marker_branch=$(fr_json_file_field "$1/.fr-isolation" branch) || return 1
  case "$_fr_marker_branch" in __HOOK_PARSE_ERROR__ | "") return 1 ;; esac
  fr_git_resolve || return 1
  _fr_head_branch=$("$FR_GIT_BIN" -C "$1" symbolic-ref --quiet --short HEAD 2>/dev/null) || return 1
  [ -n "$_fr_head_branch" ] && [ "$_fr_head_branch" != "$_fr_marker_branch" ]
}

# --- worker grants (spec 2026-12-batch-cloud-worker-adoption R7-R9, R11) --------------
#
# A Cloud worker's primary checkout, adopted with a signed grant (`mode: granted`). Only the
# Claude Code hooks that judge a marker accept it (fr-isolation-required.sh,
# fr-isolation-guard.sh, fr-approval-guard.sh): this library resets the switch whenever it
# loads, and every entry script that judges a marker states it AFTER sourcing (1, or 0 for
# Hermes; tests/unit/test_hooks_granted.py holds each to a choice), so no environment
# variable can. The check is offline and is `fr.isolation.granted.held`:
#   - the signers that count are the lines byte-equal in the list fr verified
#     (`refs/fr/worker-signers`) AND in the last fetched one (`refs/remotes/origin/
#     fr-config`; plan-journal p1-two-lists). Both refs are looked up exactly
#     (`show-ref --verify`, never `rev-parse`, which falls back to a tag of that name),
#     read by commit id without replace refs, a regular file of exactly
#     `grant_signers.SHAPE`, read as bytes;
#   - the grant: its canonical text, the marker's branch, the signature over the text as
#     received (`ssh-keygen -Y verify`, namespace fr-worker-grant), its life, the Cloud
#     session, the origin (`trust.origin`, or a loopback proxy in a Cloud session), the
#     checkout's path, a primary checkout.
# Drift (another branch, HEAD not descending from the revision) is a separate answer: it
# refuses edits (`fr_isolation_drift_reason`) and leaves the shell open. Anything that cannot
# be checked refuses, with its reason. git, ssh-keygen and python3 are the resolved ones.
# tests/fixtures/isolation-decision-cases.json (`granted`) holds this, Python and marker.ts
# (which refuses the mode) to one answer.
unset FR_GRANTS_ACCEPTED _FR_GA_KEY _FR_GA_RC _FR_GA_OUT _FR_GP_FOR _FR_GP_STATE _FR_GP_TOP
FR_GRANTS_ACCEPTED=0
_FR_GP_FOR="" _FR_GP_STATE="" _FR_GP_TOP=""
# The one answer this hook process has for a toplevel (`_fr_grant_answer`); reset here so
# no environment can supply it.
_FR_GA_KEY="" _FR_GA_RC="" _FR_GA_OUT=""

# Every helper of the check is bounded (`_fr_bounded_in`): each by FR_GRANT_STEP_TIMEOUT,
# all of them by FR_GRANT_TIMEOUT, in seconds, far below Claude Code's own limit on a
# command hook (600 s), past which a PreToolUse hook lets the call through. A step that
# runs out refuses, named.
: "${FR_GRANT_TIMEOUT:=20}"
: "${FR_GRANT_STEP_TIMEOUT:=10}"

FR_SSH_KEYGEN_BIN=""
: "${FR_SSH_KEYGEN_CANDIDATES:=ssh-keygen /usr/bin/ssh-keygen /usr/local/bin/ssh-keygen /opt/homebrew/bin/ssh-keygen}"

# returns 0 -> FR_SSH_KEYGEN_BIN set; 1 -> no ssh-keygen
fr_ssh_keygen_resolve() {
  [ -n "$FR_SSH_KEYGEN_BIN" ] && return 0
  FR_SSH_KEYGEN_BIN=$(_fr_first_candidate "$FR_SSH_KEYGEN_CANDIDATES") || { FR_SSH_KEYGEN_BIN=""; return 1; }
}

_FR_GRANT_AGAIN='`fr isolation up --branch <branch> --grant <grant>` verifies the list again'

# The checks that need no git, in `fr.isolation.grant` and `grant_signers` order (argv:
# marker, why the lists cannot be read or "", private dir, toplevel, `remote get-url --all
# origin`, `config --get-all remote.origin.url`, HEAD's branch or "", linked 0/1, verified
# sha, fetched sha). Exit 3 with the reason; else writes text, sig and allowed into the dir
# and prints: signer, the reason if the signature fails, the first later reason (life,
# session, repo, checkout, linked) or "", branch drift or "", the revision. No single quote
# may appear in it.
_FR_GRANT_PY='
import base64, binascii, json, os, posixpath, re, shlex, sys, time
from urllib.parse import urlsplit

marker_path, list_why, tmp, top, url, raw, head_branch, linked, own_sha, fetched_sha = sys.argv[1:11]
NS = "fr-worker-grant"
FILE = ".fr/worker-signers"
AGAIN = "`fr isolation up --branch <branch> --grant <grant>` verifies the list again"
PRE = top + " carries a `mode: granted` marker whose grant does not hold: "
SHAPE = ("only printable ASCII (0x20-0x7E) and LF; split on LF, each line is empty, a comment "
         "starting with `#`, or exactly `<name> namespaces=\"" + NS + "\" <key type> <base64 key>` "
         "with single spaces")
TYPES = ("ssh-ed25519", "sk-ssh-ed25519@openssh.com", "ecdsa-sha2-nistp256", "ecdsa-sha2-nistp384",
         "ecdsa-sha2-nistp521", "sk-ecdsa-sha2-nistp256@openssh.com", "ssh-rsa")
LINE = re.compile("(?P<name>\\S+) namespaces=\"" + re.escape(NS) + "\" (?P<type>"
                  + "|".join(map(re.escape, TYPES)) + ") (?P<blob>[A-Za-z0-9+/]+={0,2})")
COMMENTED = re.compile(LINE.pattern + " (?P<comment>.+)")
DROP_COMMENT = ("a signer line carries no key comment: write `<name> namespaces=\"" + NS + "\"` and "
                "then only the key\x27s type and base64 fields, `cut -d\x27 \x27 -f1,2 <your key>.pub`")
NAME = re.compile("[A-Za-z0-9][A-Za-z0-9._@+-]*")
WILDCARD = re.compile("[*?,!]")
SHA = re.compile("[0-9a-f]{40}|[0-9a-f]{64}")
REPO = re.compile("[a-z0-9][a-z0-9._-]*/[a-z0-9._-]+")
CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")
SCP = re.compile("[^@/:]+@[^:/]+:(?P<path>.+)")
ORIGIN = re.compile(r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)([^\s]+?)(?:\.git)?/?",
                    re.ASCII | re.I)
SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+")
FIELDS = ("session", "repo", "checkout", "revision", "branch", "id", "issued", "expires", "v", "role")


class No(Exception):
    pass


def no(why):
    sys.stdout.write(why + "\n")
    sys.exit(3)


def text_field(name, value):
    if not isinstance(value, str) or not value:
        raise No("field %r must be a non-empty string" % name)
    if CONTROL.search(value) or not value.isprintable():
        raise No("field %r holds a control or invisible character" % name)
    if name == "repo" and not REPO.fullmatch(value):
        raise No("field \x27repo\x27 must be a lower-case owner/name, not %r" % value)
    if name == "revision" and not SHA.fullmatch(value):
        raise No("field \x27revision\x27 must be a full commit id, not %r" % value)
    if name == "checkout" and (not value.startswith("/") or value.startswith("//") or "  " in value
                               or posixpath.normpath(value) != value):
        raise No("field \x27checkout\x27 must be a normalized absolute path, not %r" % value)
    if name == "branch" and (value.startswith("-") or " " in value or ".." in value):
        raise No("field \x27branch\x27 is not a branch name: %r" % value)


def parse_grant(text):
    try:
        data = json.loads(text)
    except ValueError:
        raise No("the grant text is not JSON")
    if not isinstance(data, dict):
        raise No("the grant text is not a JSON object")
    missing = sorted(set(FIELDS) - set(data))
    unknown = sorted(set(data) - set(FIELDS))
    if missing:
        raise No("the grant has no field " + ", ".join(map(repr, missing)))
    if unknown:
        raise No("the grant has an unknown field " + ", ".join(map(repr, unknown)))
    for name in ("session", "repo", "checkout", "revision", "branch", "id", "role"):
        text_field(name, data[name])
    for name in ("issued", "expires", "v"):
        if type(data[name]) is not int:
            raise No("field %r must be an integer" % name)
    if data["v"] != 1:
        raise No("field \x27v\x27 is %s, and fr reads version 1" % data["v"])
    if data["role"] != "worker":
        raise No("field \x27role\x27 is %r, not \x27worker\x27" % data["role"])
    if text != json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False):
        raise No("the grant text is not in canonical form (sorted keys, no spaces)")
    return data


def key_holds(kind, blob):
    try:
        raw_key = base64.b64decode(blob, validate=True)
    except (binascii.Error, ValueError):
        return False
    size = int.from_bytes(raw_key[:4], "big")
    return raw_key[4:4 + size] == kind.encode()


def parse_list(path, sha):
    with open(path, "rb") as fh:
        data = fh.read()
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise No("%s at %s is not text of the shape %s" % (FILE, sha, SHAPE))
    for at, char in enumerate(text):
        if char != "\n" and not " " <= char <= "~":
            raise No("%s line %d holds %r, and the file must be %s; fr reads no signer from it"
                     % (FILE, text.count("\n", 0, at) + 1, char, SHAPE))
    found = {}
    for number, line in enumerate(text.split("\n"), 1):
        if not line or line.startswith("#"):
            continue
        m = LINE.fullmatch(line)
        c = COMMENTED.fullmatch(line) if m is None else None
        if c is not None and key_holds(c.group("type"), c.group("blob")):
            raise No("%s line %d ends with the key\x27s comment (%r); %s; fr reads no signer from it"
                     % (FILE, number, c.group("comment"), DROP_COMMENT))
        if m is None or not key_holds(m.group("type"), m.group("blob")):
            raise No("%s line %d is not of the shape %s; fr reads no signer from it" % (FILE, number, SHAPE))
        name = m.group("name")
        if WILDCARD.search(name):
            raise No("%s line %d names a wildcard signer (%r)" % (FILE, number, name))
        if not NAME.fullmatch(name):
            raise No("%s line %d: %r is not a signer name" % (FILE, number, name))
        if name in found:
            raise No("%s names the signer %r twice" % (FILE, name))
        found[name] = line
    if not found:
        raise No("%s lists no signer" % FILE)
    return found


def namespace(signature):
    body = "".join(x.strip() for x in signature.strip().splitlines() if not x.startswith("-----"))
    try:
        blob = base64.b64decode(body, validate=True)
    except (binascii.Error, ValueError):
        return None
    if not blob.startswith(b"SSHSIG"):
        return None
    at = 10
    value = b""
    for _ in range(2):
        size = int.from_bytes(blob[at:at + 4], "big")
        value = blob[at + 4:at + 4 + size]
        if len(value) != size:
            return None
        at += 4 + size
    try:
        return value.decode()
    except UnicodeDecodeError:
        return None


def bare(session):
    for prefix in ("cse_", "session_"):
        if session.startswith(prefix):
            return session[len(prefix):]
    return session


def repo_of(value):
    value = value.strip()
    if "://" in value:
        try:
            path = urlsplit(value).path
        except ValueError:
            return None
        if value.startswith("file:"):
            return None
    else:
        m = SCP.fullmatch(value)
        if m is None:
            return None
        path = m.group("path")
    path = path.strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    return "/".join(parts[-2:]).lower() if len(parts) >= 2 and all(parts[-2:]) else None


def origin_repo(cloud):
    found = ORIGIN.fullmatch(url)
    if found and SLUG.fullmatch(found.group(1)) and found.group(1).split("/")[1] not in (".", ".."):
        if raw == url:
            return found.group(1).lower()
    if not cloud or not url or url != raw or "\n" in url:
        return None
    try:
        parts = urlsplit(url)
        host = parts.hostname
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost", "::1"):
        return None
    return repo_of(url)


try:
    with open(marker_path, encoding="utf-8") as fh:
        marker = json.load(fh)
except (OSError, ValueError):
    no(PRE + "the marker is unreadable")
if not isinstance(marker, dict):
    no(PRE + "the marker is unreadable")
# The raw values, as fr.isolation.marker reads them (the shell strips a final newline).
mode = marker.get("mode")
if mode != "granted":
    no("%s carries an isolation marker with unknown mode %r" % (top, mode))
recorded = marker.get("toplevel")
if not isinstance(recorded, str) or os.path.realpath(recorded) != os.path.realpath(top):
    no("the .fr-isolation marker\x27s recorded toplevel (%r) is not %s, so it is stale or was "
       "copied here" % (recorded, top))
held = marker.get("grant")
if not isinstance(held, dict) or set(held) != {"text", "signer", "signature"}:
    no(PRE + "a signed grant holds exactly text, signer and signature")
if not all(isinstance(held[n], str) and held[n] for n in ("text", "signer", "signature")):
    no(PRE + "a signed grant\x27s text, signer and signature are strings")
text, signer, signature = held["text"], held["signer"], held["signature"]
try:
    grant = parse_grant(text)
    if list_why:
        raise No(list_why)
    try:
        own = parse_list(os.path.join(tmp, "own"), own_sha)
        current = parse_list(os.path.join(tmp, "fetched"), fetched_sha)
    except No as exc:
        raise No("%s; %s" % (exc, AGAIN))
except No as exc:
    no(PRE + str(exc))
if marker.get("branch") != grant["branch"]:
    no("%s\x27s marker names branch %r, but its grant is for %r" % (top, marker.get("branch"), grant["branch"]))
signers = dict((n, x) for n, x in own.items() if current.get(n) == x)
if signer not in signers:
    no("the signer %r is not listed in .fr/worker-signers" % signer)
found = namespace(signature)
if found is None:
    no("the grant\x27s signature is not an SSH signature")
if found != NS:
    no("the grant was signed for the namespace %r, not %r" % (found, NS))
for name, body in (("allowed", signers[signer] + "\n"), ("sig", signature), ("text", text)):
    fd = os.open(os.path.join(tmp, name), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(body.encode("utf-8"))

now = int(time.time())
cloud = os.environ.get("CLAUDE_CODE_REMOTE") == "true"
session = (bare(os.environ.get("CLAUDE_CODE_REMOTE_SESSION_ID") or "") or None) if cloud else None
repo = origin_repo(cloud)
issued, expires = grant["issued"], grant["expires"]
if expires <= issued or expires - issued > 72 * 3600:
    after = "the grant\x27s life is not between 1 second and 72 hours"
elif issued > now + 300:
    after = "the grant was issued in the future (more than 5 minutes ahead of this clock)"
elif now >= expires:
    after = "the grant has expired; ask the operator for a new one"
elif session is None:
    after = "this is not a Claude Code Cloud session with a session id, and a grant names one"
elif bare(grant["session"]) != session:
    after = "the grant is for session %r, not this session %r" % (grant["session"], session)
elif repo is None:
    after = "the origin\x27s repo cannot be read, and a grant names one"
elif grant["repo"] != repo:
    after = "the grant is for repo %r, not the origin\x27s %r" % (grant["repo"], repo)
elif grant["checkout"] != top:
    after = "the grant is for the checkout %s, not %s" % (grant["checkout"], top)
elif linked != "0":
    after = "%s is a linked worktree; a grant adopts only a primary checkout" % top
else:
    after = ""
drift = ""
if head_branch and head_branch != grant["branch"]:
    drift = "branch drift: the grant is for %r but HEAD is %r (`git switch %s` to return)" % (
        grant["branch"], head_branch, shlex.quote(grant["branch"]))
bad = ("the grant\x27s signature does not verify for signer %r (the text was changed, or it was "
       "signed with another key)" % signer)
sys.stdout.write("\n".join((signer, bad, after, drift, grant["revision"], "fr-grant-answer")) + "\n")
'

# The helpers below run inside `_fr_grant_check`'s subshell: they read and set its
# variables (_fr_gt, _fr_gkdir, _fr_gend, _fr_glate, _fr_gwhy).

# _fr_gx <name> <infile> <cmd...> — cmd, bounded by what is left of the check's time, its
# stdout in $_fr_gkdir/<name>. 124 when no time was left, 137 when it was killed; both set
# _fr_glate to <name>.
_fr_gx() {
  _fr_gxn=$1
  _fr_gxi=$2
  shift 2
  _fr_gxs=$((_fr_gend - SECONDS))
  if [ "$_fr_gxs" -le 0 ]; then
    _fr_glate=$_fr_gxn
    return 124
  fi
  [ "$_fr_gxs" -le "$FR_GRANT_STEP_TIMEOUT" ] || _fr_gxs=$FR_GRANT_STEP_TIMEOUT
  _fr_gxr=0
  _fr_bounded_in "$_fr_gxs" "$_fr_gxi" "$_fr_gkdir/$_fr_gxn" "$@" 2>/dev/null || _fr_gxr=$?
  [ "$_fr_gxr" -ne 137 ] || _fr_glate=$_fr_gxn
  return "$_fr_gxr"
}

# _fr_gin_time — ends the check, refusing, once a step ran out of time.
_fr_gin_time() {
  [ -n "$_fr_glate" ] || return 0
  _fr_gno "$_fr_gpre: the check did not finish within ${FR_GRANT_TIMEOUT}s (at $_fr_glate), so it gives no authority"
}

# _fr_ggit <name> <args...> — bounded git in the checkout; its stdout in $_fr_gkdir/<name>.
_fr_ggit() {
  _fr_ggn=$1
  shift
  _fr_gx "$_fr_ggn" /dev/null "$FR_GIT_BIN" -C "$_fr_gt" "$@"
}

# _fr_grant_sha <name> <full ref> — sets _fr_gsha to the commit id the ref names, looked up
# exactly (`show-ref --verify`); non-zero when there is none.
_fr_grant_sha() {
  _fr_gsha=""
  _fr_ggit "$1" show-ref --verify --hash "$2" || return 1
  _fr_gsha=$(<"$_fr_gkdir/$1")
  case "$_fr_gsha" in "" | *[!0-9a-f]*) _fr_gsha="" ; return 1 ;; esac
  case ${#_fr_gsha} in 40 | 64) ;; *) _fr_gsha="" ; return 1 ;; esac
}

# _fr_grant_list <commit> <out> — the signer file at <commit> into $_fr_gkdir/<out>, a regular
# file read without replace refs; sets _fr_gwhy and returns 1 when it cannot.
_fr_grant_list() {
  if ! _fr_ggit "$2.tree" --no-replace-objects ls-tree "$1" -- ':(literal).fr/worker-signers'; then
    _fr_gwhy="cannot read .fr/worker-signers at fr-config $1"
    return 1
  fi
  _fr_ge=$(<"$_fr_gkdir/$2.tree")
  if [ -z "$_fr_ge" ]; then
    _fr_gwhy="fr-config holds no .fr/worker-signers at $1, so nobody may sign a worker grant; list a signer there through a reviewed change"
    return 1
  fi
  case "$_fr_ge" in
    "100644 blob "* | "100755 blob "*) ;;
    *)
      _fr_gwhy=".fr/worker-signers at fr-config $1 is not a regular file"
      return 1
      ;;
  esac
  _fr_gb=${_fr_ge#* blob }
  _fr_gb=${_fr_gb%%[[:space:]]*}
  if ! _fr_ggit "$2" --no-replace-objects cat-file blob "$_fr_gb"; then
    _fr_gwhy="cannot read .fr/worker-signers at fr-config $1"
    return 1
  fi
}

# _fr_grant_quiet <toplevel> — prints `quiet` as its last act under the quiet placement, else
# why not. Narrower than Python's `read_switch`: it reads the one `placement:` line and never
# the rest of the settings (plan-journal p2-switch-narrow; the switch is not the authority).
_fr_grant_quiet() {
  _fr_gpl=$(fr_json_file_field "$1/.fr-isolation" placement) || _fr_gpl=__HOOK_PARSE_ERROR__
  case "$_fr_gpl" in
    __HOOK_PARSE_ERROR__)
      printf '%s\n' "cannot read the marker's placement, so no signer list can be read"
      return 0
      ;;
    stealth)
      printf '%s\n' "worker grants work under the quiet placement only, and this repo is under 'stealth': no signer list can be read"
      return 0
      ;;
  esac
  # No origin is `repo` (R23), as `read_switch` answers.
  if "$FR_GIT_BIN" -C "$1" config --get remote.origin.url >/dev/null 2>&1 &&
    _fr_read_switch "$1" && _fr_switch_enabled "$_fr_switch"; then
    if [ "$_fr_live" -eq 1 ] && [ "$_fr_canon" = "placement: quiet" ]; then
      printf '%s\n' quiet
      return 0
    fi
    printf '%s\n' "cannot read this repo's placement: its quiet switch is not the one line \`placement: quiet\`"
    return 0
  fi
  printf '%s\n' "worker grants work under the quiet placement only, and this repo is under 'repo': no signer list can be read"
}

# _fr_gno <reason> — ends the check refusing: the reason, then `refused <nonce>`.
_fr_gno() {
  printf '%s\n%s\n' "$1" "refused $_fr_gnonce"
  exit 1
}

# _fr_grant_check <resolved toplevel> <private directory> <nonce>
#   The answer is its LAST line, printed as its last act: `holds <nonce>` (exit 0), the drift
#   reason then `drift <nonce>` (exit 2), or the reason then `refused <nonce>` (exit 1). Each
#   step counts only on a positive answer; a step that fails, dies or prints nothing refuses
#   (or, past authority, is drift that cannot be ruled out). A subshell with no trap of its
#   own (a trap is inherited for an instant by each background job it starts, which a fast
#   `kill` can run): the repository-selecting GIT_* variables (`fr.git._REPO_ENV`) and lazy
#   fetches stay out of it.
_fr_grant_check() (
  _fr_gt=$1
  _fr_gkdir=$2
  _fr_gnonce=$3
  _fr_gpre="$_fr_gt carries a \`mode: granted\` marker whose grant does not hold"
  [ "$FR_GRANTS_ACCEPTED" = 1 ] ||
    _fr_gno "$_fr_gpre: a granted checkout is used only by the Claude Code hooks that choose it, and this one refuses it"
  _fr_git_repo_env_clear
  # Offline: no promisor fetch for a missing object, also on a git older than
  # GIT_NO_LAZY_FETCH (protocol.allow=never refuses every transport).
  GIT_NO_LAZY_FETCH=1
  # shellcheck disable=SC2089  # the quotes are git's own syntax for this variable
  GIT_CONFIG_PARAMETERS="${GIT_CONFIG_PARAMETERS:+$GIT_CONFIG_PARAMETERS }'protocol.allow=never'"
  # shellcheck disable=SC2090
  export GIT_NO_LAZY_FETCH GIT_CONFIG_PARAMETERS
  fr_git_resolve || _fr_gno "$_fr_gpre: git cannot be resolved, so the grant cannot be checked"
  if ! fr_json_resolve || [ "$FR_JSON_KIND" != python3 ]; then
    _fr_gno "$_fr_gpre: python3 cannot be resolved, so the grant cannot be checked"
  fi
  case "$_fr_gkdir" in /?*) [ -d "$_fr_gkdir" ] ;; *) false ;; esac ||
    _fr_gno "$_fr_gpre: it has no private directory to check it in"
  _fr_gend=$((SECONDS + FR_GRANT_TIMEOUT))
  _fr_glate=""

  # The signer lists: both refs, the placement and both files, each proven or the reason.
  _fr_gwhy="" _fr_gown="" _fr_gfetched=""
  if ! _fr_grant_sha fetched.ref refs/remotes/origin/fr-config; then
    _fr_gin_time
    _fr_gwhy="fr-config was never fetched here, so no signer is known"
  else
    _fr_gfetched=$_fr_gsha
    _fr_grc=0
    _fr_gx quiet /dev/null _fr_grant_quiet "$_fr_gt" || _fr_grc=$?
    _fr_gin_time
    _fr_gwhy=$(<"$_fr_gkdir/quiet")
    if [ "$_fr_grc" -ne 0 ] || [ -z "$_fr_gwhy" ]; then
      _fr_gwhy="cannot tell this repo's placement (its check ended with status $_fr_grc and no answer)"
    elif [ "$_fr_gwhy" != quiet ]; then
      :
    elif ! _fr_grant_sha own.ref refs/fr/worker-signers; then
      _fr_gin_time
      _fr_gwhy="no signer list was verified in this clone; $_FR_GRANT_AGAIN"
    else
      _fr_gwhy=""
      _fr_gown=$_fr_gsha
      if ! _fr_grant_list "$_fr_gown" own || ! _fr_grant_list "$_fr_gfetched" fetched; then
        _fr_gin_time
        _fr_gwhy="$_fr_gwhy; $_FR_GRANT_AGAIN"
      fi
    fi
  fi

  # The origin: a URL (0) or no such remote/key (2, 1); any other status refuses.
  _fr_grc=0
  _fr_ggit url remote get-url --all origin || _fr_grc=$?
  _fr_gin_time
  case "$_fr_grc" in 0) _fr_gurl=$(<"$_fr_gkdir/url") ;; 2) _fr_gurl="" ;; *) _fr_gno "$_fr_gpre: the origin's URL cannot be read (status $_fr_grc)" ;; esac
  _fr_grc=0
  _fr_ggit raw config --get-all remote.origin.url || _fr_grc=$?
  _fr_gin_time
  case "$_fr_grc" in 0) _fr_graw=$(<"$_fr_gkdir/raw") ;; 1) _fr_graw="" ;; *) _fr_gno "$_fr_gpre: the origin's configured URL cannot be read (status $_fr_grc)" ;; esac
  # HEAD's branch: a ref (0) or detached (1); any other status refuses.
  _fr_grc=0
  _fr_ggit head.ref symbolic-ref --quiet HEAD || _fr_grc=$?
  _fr_gin_time
  case "$_fr_grc" in
    0)
      _fr_ghb=$(<"$_fr_gkdir/head.ref")
      case "$_fr_ghb" in refs/heads/?*) _fr_ghb=${_fr_ghb#refs/heads/} ;; ?*) _fr_ghb="" ;; *) _fr_gno "$_fr_gpre: HEAD's branch cannot be read" ;; esac
      ;;
    1) _fr_ghb="" ;;
    *) _fr_gno "$_fr_gpre: HEAD's branch cannot be read (status $_fr_grc)" ;;
  esac
  # A primary checkout: both directories read and the same.
  _fr_grc=0
  _fr_ggit dirs rev-parse --git-dir --git-common-dir || _fr_grc=$?
  _fr_gin_time
  _fr_gg="" _fr_gc=""
  [ "$_fr_grc" -eq 0 ] && { IFS= read -r _fr_gg && IFS= read -r _fr_gc; } <"$_fr_gkdir/dirs" ||
    _fr_gno "$_fr_gpre: cannot tell whether $_fr_gt is a linked worktree (status $_fr_grc)"
  _fr_glinked=1
  if [ -n "$_fr_gg" ] && [ -n "$_fr_gc" ] &&
    _fr_gc=$(cd "$_fr_gt" && cd "$_fr_gc" 2>/dev/null && pwd -P) &&
    _fr_gg=$(cd "$_fr_gt" && cd "$_fr_gg" 2>/dev/null && pwd -P) &&
    [ "$_fr_gc" = "$_fr_gg" ]; then
    _fr_glinked=0
  fi

  # The helper: a refusal (3) with its reason, or six lines ending in its own token.
  _fr_grc=0
  _fr_gx answer /dev/null "$FR_JSON_BIN" -I -c "$_FR_GRANT_PY" "$_fr_gt/.fr-isolation" "$_fr_gwhy" \
    "$_fr_gkdir" "$_fr_gt" "$_fr_gurl" "$_fr_graw" "$_fr_ghb" "$_fr_glinked" "$_fr_gown" \
    "$_fr_gfetched" || _fr_grc=$?
  _fr_gin_time
  _fr_gans=$(<"$_fr_gkdir/answer")
  if [ "$_fr_grc" -eq 3 ] && [ -n "$_fr_gans" ]; then
    _fr_gno "$_fr_gans"
  fi
  _fr_gsigner="" _fr_gbad="" _fr_gafter="" _fr_gdrift="" _fr_grev="" _fr_gtoken=""
  {
    IFS= read -r _fr_gsigner
    IFS= read -r _fr_gbad
    IFS= read -r _fr_gafter
    IFS= read -r _fr_gdrift
    IFS= read -r _fr_grev
    IFS= read -r _fr_gtoken
  } <"$_fr_gkdir/answer"
  if [ "$_fr_grc" -ne 0 ] || [ "$_fr_gtoken" != fr-grant-answer ] || [ -z "$_fr_gsigner" ] ||
    [ -z "$_fr_gbad" ] || [ -z "$_fr_grev" ]; then
    _fr_gno "$_fr_gpre: python3 failed while checking it (status $_fr_grc)"
  fi

  # The signature: ssh-keygen succeeds AND says so for this signer and namespace.
  fr_ssh_keygen_resolve ||
    _fr_gno "ssh-keygen is not installed here, so no grant can be checked (install openssh-client)"
  _fr_grc=0
  _fr_gx verify "$_fr_gkdir/text" "$FR_SSH_KEYGEN_BIN" -Y verify -f "$_fr_gkdir/allowed" \
    -I "$_fr_gsigner" -n fr-worker-grant -s "$_fr_gkdir/sig" || _fr_grc=$?
  _fr_gin_time
  _fr_ggood=""
  IFS= read -r _fr_ggood <"$_fr_gkdir/verify" || true
  case "$_fr_grc:$_fr_ggood" in
    "0:Good \"fr-worker-grant\" signature for $_fr_gsigner with "*) ;;
    *) _fr_gno "$_fr_gbad" ;;
  esac
  [ -z "$_fr_gafter" ] || _fr_gno "$_fr_gafter"

  # Authority holds. Drift: the branch, then HEAD descending from the revision, proven (0)
  # or not (1); a step that cannot answer is drift that cannot be ruled out.
  if [ -n "$_fr_gdrift" ]; then
    printf '%s\n%s\n' "$_fr_gdrift" "drift $_fr_gnonce"
    exit 2
  fi
  _fr_ghead=""
  if _fr_ggit head rev-parse --verify --quiet 'HEAD^{commit}'; then
    _fr_ghead=$(<"$_fr_gkdir/head")
  fi
  _fr_gin_time
  _fr_ganc=2
  case "$_fr_ghead" in *[!0-9a-f]* | "") _fr_ghead="" ;; esac
  if [ -n "$_fr_ghead" ] && _fr_ggit known --no-replace-objects cat-file -e "$_fr_grev^{commit}"; then
    _fr_ganc=0
    _fr_ggit ancestor --no-replace-objects merge-base --is-ancestor "$_fr_grev" "$_fr_ghead" ||
      _fr_ganc=$?
  fi
  _fr_gin_time
  case "$_fr_ganc" in
    0)
      printf '%s\n' "holds $_fr_gnonce"
      exit 0
      ;;
    1) printf '%s\n' "HEAD does not descend from the assigned revision $_fr_grev" ;;
    *) printf '%s\n' "fr cannot tell whether HEAD descends from the assigned revision $_fr_grev" ;;
  esac
  printf '%s\n' "drift $_fr_gnonce"
  exit 2
)

# _fr_grant_answer <resolved toplevel> — sets _FR_GA_RC to 0 (holds), 2 (drift) or 1 (no
# authority) and _FR_GA_OUT to the reason. Only the check's own last line, with this call's
# nonce, and its matching status make an answer; a check that dies, cannot start or prints
# anything else is 1, with a reason. Computed once per toplevel in this hook process: a later
# call, also from a subshell of this one, reuses it. Never kept across processes.
_fr_grant_answer() {
  [ "$_FR_GA_KEY" = "$FR_GRANTS_ACCEPTED|$1" ] && return 0
  _fr_gapre="$1 carries a \`mode: granted\` marker whose grant does not hold"
  _FR_GA_RC=1
  _FR_GA_OUT="$_fr_gapre: no private temporary directory could be made, so the grant cannot be checked"
  # The private directory is made and removed here, in the calling shell; a signal removes
  # it too (this resets HUP, INT and TERM after, which no hook that judges a marker traps).
  if _fr_gadir=$(mktemp -d "${TMPDIR:-/tmp}/fr-grant.XXXXXX" 2>/dev/null); then
    trap 'rm -rf "$_fr_gadir"; exit 1' HUP INT TERM
    _fr_ganonce="$$.$RANDOM$RANDOM$RANDOM"
    _fr_garc=0
    _fr_gaout=$(_fr_grant_check "$1" "$_fr_gadir" "$_fr_ganonce") || _fr_garc=$?
    rm -rf "$_fr_gadir"
    trap - HUP INT TERM
    _fr_galast=${_fr_gaout##*$'\n'}
    _fr_gabody=${_fr_gaout%$'\n'*}
    [ "$_fr_gabody" != "$_fr_gaout" ] || _fr_gabody=""
    _FR_GA_OUT="$_fr_gapre: the check ended without an answer (status $_fr_garc), so it gives no authority"
    case "$_fr_garc:$_fr_galast" in
      "0:holds $_fr_ganonce")
        _FR_GA_RC=0
        _FR_GA_OUT=""
        ;;
      "2:drift $_fr_ganonce")
        if [ -n "$_fr_gabody" ]; then
          _FR_GA_RC=2
          _FR_GA_OUT=$_fr_gabody
        fi
        ;;
      "1:refused $_fr_ganonce")
        [ -z "$_fr_gabody" ] || _FR_GA_OUT=$_fr_gabody
        ;;
    esac
  fi
  _FR_GA_KEY="$FR_GRANTS_ACCEPTED|$1"
}

# _fr_grant_prime <dir> <edited path> — in the calling shell, before an edit is judged: sets
# _FR_GP_FOR to <edited path> and _FR_GP_STATE to `granted` (the answer is then computed,
# `_fr_grant_answer`), `unreadable` (a marker is there but reading its mode failed: it may be
# a granted one, so it is judged as no mode at all) or "" (no marker, or another mode). The
# edit gate and its deny reasons read this one state, never a second read that can die.
_fr_grant_prime() {
  _FR_GP_FOR=$2
  _FR_GP_STATE=""
  _FR_GP_TOP=""
  _fr_gpt=$(_fr_toplevel_of "$1") || return 0
  _FR_GP_TOP=$_fr_gpt
  [ -f "$_fr_gpt/.fr-isolation" ] || return 0
  _fr_gpm=$(fr_json_file_field "$_fr_gpt/.fr-isolation" mode) || _fr_gpm=__FR_UNREAD__
  case "$_fr_gpm" in
    granted)
      _fr_grant_answer "$_fr_gpt"
      _FR_GP_STATE=granted
      ;;
    __FR_UNREAD__) _FR_GP_STATE=unreadable ;;
  esac
}

_fr_marker_valid() {
  _fr_rtop=$1
  _fr_marker="$_fr_rtop/.fr-isolation"
  [ -f "$_fr_marker" ] || return 1
  _fr_recorded=$(fr_json_file_field "$_fr_marker" toplevel) || return 1
  _fr_mode=$(fr_json_file_field "$_fr_marker" mode) || return 1
  case "$_fr_recorded" in __HOOK_PARSE_ERROR__) return 1 ;; esac
  case "$_fr_mode" in __HOOK_PARSE_ERROR__) return 1 ;; esac
  [ -n "$_fr_mode" ] || _fr_mode=worktree
  _fr_rrecorded=""
  [ -n "$_fr_recorded" ] && _fr_rrecorded=$(cd "$_fr_recorded" 2>/dev/null && pwd -P || echo "$_fr_recorded")
  [ "$_fr_rrecorded" = "$_fr_rtop" ] || return 1
  case "$_fr_mode" in
    worktree)
      fr_git_resolve || return 1
      _fr_common=$("$FR_GIT_BIN" -C "$_fr_rtop" rev-parse --git-common-dir 2>/dev/null || true)
      _fr_gitdir=$("$FR_GIT_BIN" -C "$_fr_rtop" rev-parse --git-dir 2>/dev/null || true)
      _fr_rcommon=$(cd "$_fr_rtop" && cd "$_fr_common" 2>/dev/null && pwd -P) || _fr_rcommon="$_fr_common"
      _fr_rgitdir=$(cd "$_fr_rtop" && cd "$_fr_gitdir" 2>/dev/null && pwd -P) || _fr_rgitdir="$_fr_gitdir"
      [ "$_fr_rcommon" != "$_fr_rgitdir" ]
      ;;
    external)
      [ -f /.dockerenv ] || [ -f /run/.containerenv ] || [ -n "${KUBERNETES_SERVICE_HOST:-}" ]
      ;;
    granted)
      # Authority only: drift keeps the shell open (fr_isolation_drift_reason judges it).
      _fr_grant_answer "$_fr_rtop"
      [ "$_FR_GA_RC" = 0 ] || [ "$_FR_GA_RC" = 2 ]
      ;;
    *)
      return 1
      ;;
  esac
}

# --- the placement's own write targets (review pr1431-r6) -----------------
#
# Under quiet fr keeps a feature's artifacts in the repo's `fr` worktree and its
# configuration in the `fr-config` worktree, and under stealth in the tracking clone and
# the configuration clone (spec 2026-11-04 R1, R23, R24; 2026-11-19 S1 R1, R5). None
# carries a marker, and each can be fr-enabled (they share the quiet switch), so without
# this the edit gate refused every edit-tool write where fr's files live. They are
# allowed by STRUCTURE, never by name alone, and only once the context is otherwise
# blocked:
#   - quiet: a LINKED worktree at exactly the path `fr.placement.quiet.worktree_path`
#     computes from its own common dir, `$HOME/.cache/fr/worktrees/<main checkout>/fr`
#     with HEAD `refs/heads/fr`, or its sibling `.../fr-config` with HEAD
#     `refs/heads/fr-config`, and the switch (`_fr_read_switch`) reading canonically
#     `placement: quiet`;
#   - stealth: a CLONE named `stealth--*` beside a workspace whose `.fr-isolation`
#     marker is valid, records `placement: stealth`, and names this clone's origin and
#     HEAD branch as its `tracking.ref` (`fr.placement.stealth.ensure_worktree`'s check),
#     or a clone named `stealth--*-config` whose HEAD is that branch plus `-config` (the
#     configuration clone, `fr.placement.stealth.config_ref`).
# The OpenCode plugin's marker.ts `placementWriteTarget` is the same rule.

# _fr_resolved_dir <dir> — `pwd -P` of an existing directory, or non-zero.
_fr_resolved_dir() { (cd "$1" 2>/dev/null && pwd -P); }

# _fr_quiet_worktree_path <resolved common dir> — the quiet `fr` worktree's path. Only a
# common dir named `.git` names its main checkout; a bare or separate git dir names
# whichever checkout asked (`repo_cache_name`), which the gate cannot know: no answer.
_fr_quiet_worktree_path() {
  case "$1" in */.git) ;; *) return 1 ;; esac
  [ -n "${HOME:-}" ] || return 1
  _fr_qmain=${1%/.git}
  printf '%s\n' "$HOME/.cache/fr/worktrees/${_fr_qmain##*/}/fr"
}

# _fr_config_tree_ok <depth> — 0 when every path on stdin (`git ls-tree -r --name-only
# HEAD` of a configuration checkout) lies below `.fr/` (depth 0: quiet's `fr-config`) or
# below `<one segment>/.fr/` (depth 1: a stealth `<branch>-config`). Spec §B: the
# configuration branch is an orphan whose tree is `.fr/`; a checkout holding anything else
# (a product branch that happens to carry the name) is no write target (review p2-r2).
# A quoted (unusual) name matches neither shape: refused. marker.ts `configTreeOk`.
_fr_config_tree_ok() {
  while IFS= read -r _fr_tline || [ -n "$_fr_tline" ]; do
    [ -n "$_fr_tline" ] || continue
    case "$1" in
      0) case "$_fr_tline" in .fr/?*) ;; *) return 1 ;; esac ;;
      *)
        case "$_fr_tline" in ?*/.fr/?*) ;; *) return 1 ;; esac
        _fr_tpre=${_fr_tline%%/.fr/*}
        case "$_fr_tpre" in */* | "") return 1 ;; esac
        ;;
    esac
  done
  return 0
}

# _fr_config_checkout_ok <toplevel> <depth> — the checkout's HEAD tree passes
# `_fr_config_tree_ok`; an unreadable or empty tree (no HEAD commit, git failing, no
# file at all) does not.
_fr_config_checkout_ok() {
  _fr_ctree=$("$FR_GIT_BIN" -C "$1" ls-tree -r --name-only HEAD 2>/dev/null) || return 1
  [ -n "$_fr_ctree" ] || return 1 # an empty tree holds no configuration: as marker.ts
  printf '%s\n' "$_fr_ctree" | _fr_config_tree_ok "$2"
}

# _fr_is_quiet_fr_worktree <resolved toplevel> — the `fr` or the `fr-config` worktree.
_fr_is_quiet_fr_worktree() {
  [ -f "$1/.git" ] || return 1 # a linked worktree, never a primary checkout
  _fr_qcommon=$(_fr_common_dir_of "$1") || return 1
  _fr_qcommon=$(_fr_resolved_dir "$_fr_qcommon") || return 1
  _fr_qwant=$(_fr_quiet_worktree_path "$_fr_qcommon") || return 1
  _fr_qbranch=""
  for _fr_qname in fr fr-config; do
    _fr_qpath=$(_fr_resolved_dir "${_fr_qwant%/fr}/$_fr_qname") || continue
    if [ "$_fr_qpath" = "$1" ]; then
      _fr_qbranch=$_fr_qname
      break
    fi
  done
  [ -n "$_fr_qbranch" ] || return 1
  fr_git_resolve || return 1
  [ "$("$FR_GIT_BIN" -C "$1" symbolic-ref --quiet HEAD 2>/dev/null)" = "refs/heads/$_fr_qbranch" ] ||
    return 1
  if [ "$_fr_qbranch" = fr-config ]; then _fr_config_checkout_ok "$1" 0 || return 1; fi
  "$FR_GIT_BIN" -C "$1" config --get remote.origin.url >/dev/null 2>&1 || return 1
  _fr_read_switch "$1" || return 1
  _fr_switch_enabled "$_fr_switch" || return 1
  [ "$_fr_live" -eq 1 ] && [ "$_fr_canon" = "placement: quiet" ]
}

# _fr_same_repo <a> <b> — `fr.placement.stealth._same_repo`: two local paths are the same
# directory; anything else compares as a string, trailing slash ignored. A relative path
# cannot be resolved from a hook (no cwd of fr's to resolve it against): not the same.
_fr_local_repo() {
  case "$1" in /* | ./* | ../* | '~'* | file://*) return 0 ;; *:*) return 1 ;; esac
  return 0
}
_fr_repo_dir() {
  _fr_rp=${1#file://}
  case "$_fr_rp" in '~'/*) _fr_rp="$HOME/${_fr_rp#'~'/}" ;; esac
  case "$_fr_rp" in /*) _fr_resolved_dir "$_fr_rp" ;; *) return 1 ;; esac
}
_fr_same_repo() {
  if _fr_local_repo "$1" && _fr_local_repo "$2"; then
    _fr_ra=$(_fr_repo_dir "$1") || return 1
    _fr_rb=$(_fr_repo_dir "$2") || return 1
    [ "$_fr_ra" = "$_fr_rb" ]
  else
    [ "${1%/}" = "${2%/}" ]
  fi
}

# _fr_stealth_head_ok <clone name> <marker branch> <clone HEAD branch> — 0 for the
# tracking clone (`stealth--*` on the marker's branch) or the configuration clone
# (`stealth--*-config` on that branch plus `-config`, S1 R5, `fr.placement.stealth.
# config_ref`). marker.ts `stealthHeadMatches`; tests/fixtures/isolation-decision-cases.json.
_fr_stealth_head_ok() {
  case "$1" in stealth--?*) ;; *) return 1 ;; esac
  [ "$2" = "$3" ] && return 0
  [ "$2-config" = "$3" ] || return 1
  case "$1" in stealth--?*-config) return 0 ;; esac
  return 1
}

# _fr_is_stealth_clone <resolved toplevel>
_fr_is_stealth_clone() {
  [ -d "$1/.git" ] || return 1 # the tracking clone is a clone, never a worktree
  case "${1##*/}" in stealth--?*) ;; *) return 1 ;; esac
  fr_git_resolve || return 1
  _fr_surl=$("$FR_GIT_BIN" -C "$1" config --get remote.origin.url 2>/dev/null) || return 1
  _fr_shead=$("$FR_GIT_BIN" -C "$1" symbolic-ref --quiet --short HEAD 2>/dev/null) || return 1
  for _fr_sws in "${1%/*}"/*/; do
    _fr_sws=${_fr_sws%/}
    [ -f "$_fr_sws/.fr-isolation" ] || continue
    [ "$(fr_json_file_field "$_fr_sws/.fr-isolation" placement)" = stealth ] || continue
    _fr_sref=$(fr_json_file_field "$_fr_sws/.fr-isolation" tracking.ref) || continue
    case "$_fr_sref" in __HOOK_PARSE_ERROR__ | "" | *@ | @*) continue ;; *@*) ;; *) continue ;; esac
    _fr_sbranch=${_fr_sref##*@}
    case "$_fr_sbranch" in *:* | -*) continue ;; esac
    _fr_stealth_head_ok "${1##*/}" "$_fr_sbranch" "$_fr_shead" || continue
    if [ "$_fr_sbranch" != "$_fr_shead" ]; then
      _fr_config_checkout_ok "$1" 1 || continue
    fi
    _fr_same_repo "${_fr_sref%@*}" "$_fr_surl" || continue
    _fr_swtop=$(_fr_resolved_dir "$_fr_sws") || continue
    (_fr_marker_valid "$_fr_swtop") && return 0
  done
  return 1
}

# _fr_placement_write_target <resolved toplevel> — 0 for either target above.
_fr_placement_write_target() {
  _fr_is_quiet_fr_worktree "$1" && return 0
  _fr_is_stealth_clone "$1" && return 0
  return 1
}

# --- public decisions ------------------------------------------------------

# fr_isolation_decide_cwd <dir>
#   0 -> ALLOWED context (dir is a worktree, a non-fr repo, or outside any repo)
#   1 -> BLOCKED context (dir is an fr-enabled base clone with no valid marker)
# Honors FR_BASE_OK=1. Used by both the edit gate and the bash guard.
fr_isolation_decide_cwd() {
  [ "${FR_BASE_OK:-}" = "1" ] && return 0
  [ -d "$1" ] || return 0
  _fr_rtop=$(_fr_toplevel_of "$1") || return 0
  _fr_is_enabled "$_fr_rtop" || return 0
  _fr_marker_valid "$_fr_rtop" && return 0
  return 1
}

# fr_isolation_drift_reason <abs-path>
#   Prints one line naming both branches and the escape when <abs-path> sits
#   in a worktree-mode workspace whose HEAD drifted from the marker's branch
#   (gh#553); prints nothing otherwise. For the edit gates' deny message, so a
#   drift refusal does not read as "not inside an fr-isolation workspace".
fr_isolation_drift_reason() {
  # The edit gate's own state for this path (`_fr_grant_prime`), when it has one.
  if [ -n "$1" ] && [ "$_FR_GP_FOR" = "$1" ]; then
    case "$_FR_GP_STATE" in
      granted)
        if [ "$_FR_GA_RC" = 2 ]; then printf '%s\n' "$_FR_GA_OUT"; fi
        return 0
        ;;
      unreadable)
        printf '%s\n' "the isolation marker's mode could not be read, so whether this checkout drifted cannot be told; edits stay refused until it can"
        return 0
        ;;
    esac
  fi
  _fr_dir=$(dirname "$1")
  while [ ! -d "$_fr_dir" ] && [ "$_fr_dir" != "/" ] && [ "$_fr_dir" != "." ]; do
    _fr_dir=$(dirname "$_fr_dir")
  done
  _fr_rtop=$(_fr_toplevel_of "$_fr_dir") || return 0
  [ -f "$_fr_rtop/.fr-isolation" ] || return 0
  _fr_mode=$(fr_json_file_field "$_fr_rtop/.fr-isolation" mode) || return 0
  case "$_fr_mode" in
    worktree | "") ;;
    granted)
      # Drift of a grant that gives authority (one that gives none is refused elsewhere).
      _fr_grant_answer "$_fr_rtop"
      if [ "$_FR_GA_RC" = 2 ]; then printf '%s\n' "$_FR_GA_OUT"; fi
      return 0
      ;;
    *) return 0 ;;
  esac
  _fr_branch_drift "$_fr_rtop" || return 0
  printf '%s\n' "this workspace was registered for $_fr_marker_branch but has $_fr_head_branch checked out, so fr's state no longer describes it. Switch back with \`git switch $_fr_marker_branch\`; to keep working on $_fr_head_branch, then give it its own workspace with \`fr isolation up --branch $_fr_head_branch\`."
}

# fr_isolation_grant_reason <abs-path>
#   Prints why the `mode: granted` marker of <abs-path>'s checkout gives no authority (a
#   copied marker, a grant that does not hold, or a harness that refuses grants); prints
#   nothing when there is no such marker or it holds. For the guards' deny messages.
fr_isolation_grant_reason() {
  if [ -n "$1" ] && [ "$_FR_GP_FOR" = "$1" ] && [ "$_FR_GP_STATE" = granted ]; then
    if [ "$_FR_GA_RC" != 0 ] && [ "$_FR_GA_RC" != 2 ]; then printf '%s\n' "$_FR_GA_OUT"; fi
    return 0
  fi
  _fr_dir=$(dirname "$1")
  while [ ! -d "$_fr_dir" ] && [ "$_fr_dir" != "/" ] && [ "$_fr_dir" != "." ]; do
    _fr_dir=$(dirname "$_fr_dir")
  done
  _fr_rtop=$(_fr_toplevel_of "$_fr_dir") || return 0
  [ -f "$_fr_rtop/.fr-isolation" ] || return 0
  _fr_mode=$(fr_json_file_field "$_fr_rtop/.fr-isolation" mode) || return 0
  [ "$_fr_mode" = granted ] || return 0
  _fr_recorded=$(fr_json_file_field "$_fr_rtop/.fr-isolation" toplevel) || _fr_recorded=""
  _fr_rrecorded=$(cd "$_fr_recorded" 2>/dev/null && pwd -P) || _fr_rrecorded=$_fr_recorded
  if [ "$_fr_rrecorded" != "$_fr_rtop" ]; then
    printf '%s\n' "$_fr_rtop carries a \`mode: granted\` marker recorded for $_fr_recorded: it was copied here and gives no authority"
    return 0
  fi
  _fr_grant_answer "$_fr_rtop"
  if [ "$_FR_GA_RC" = 1 ]; then printf '%s\n' "$_FR_GA_OUT"; fi
}

# FR_SWITCH_DIFFER_NOTE — the sentence a deny appends when the two quiet switches differ
# (spec 2026-11-19-event-driven-a-la-carte R6): the hooks cannot write, so they name the fr
# command that brings the old copy in step. marker.ts `SWITCH_DIFFER_NOTE` is the same text.
FR_SWITCH_DIFFER_NOTE="The two quiet switches (origin/fr-config:.fr/settings.yaml and origin/fr:settings.yaml) differ, so this repo is gated: preview the move with \`fr settings sync\` (first), then bring the old copy in step with \`fr settings sync --yes --expect <tip>\`, or, if neither matches, make the two identical by hand."

# fr_switch_differ_note <file> — prints FR_SWITCH_DIFFER_NOTE when the file's repo has
# both switches and they differ by blob (as `_fr_read_switch` reads them), else nothing.
fr_switch_differ_note() {
  _fr_dir=$(dirname "$1")
  while [ ! -d "$_fr_dir" ] && [ "$_fr_dir" != "/" ] && [ "$_fr_dir" != "." ]; do
    _fr_dir=$(dirname "$_fr_dir")
  done
  _fr_transition_ended && return 0 # no old copy is kept in step past fr 9.2 (R7)
  _fr_rtop=$(_fr_toplevel_of "$_fr_dir") || return 0
  fr_switch_ref_maybe "$_fr_rtop" || return 0
  fr_git_resolve || return 0
  _fr_read_switch "$_fr_rtop" || return 0
  [ "$_fr_switch" = 'placement: two switches that differ' ] || return 0
  printf '%s\n' "$FR_SWITCH_DIFFER_NOTE"
}

# fr_isolation_marker_valid <dir>
#   0 -> dir's git toplevel IS a genuine fr isolation workspace (valid marker)
#   1 -> it is not (plain repo, base clone, non-repo, stale/forged marker)
#
# A stricter question than fr_isolation_decide_cwd, and a different one.
# decide_cwd asks "is THIS repo's own isolation being violated?" and so answers
# 0 for a non-fr repo — correct for the edit gate, which has no business in a
# repo that never opted into fr. But the bash guard's cross-repo hop asks
# "is this a legitimate DESTINATION while a pipeline is live?", and "any repo
# that never opted into fr" is far too broad an answer: `$HOME` is a git repo on
# any machine with a dotfiles repo, which would put `~/.ssh` one `cd` away.
# Used by the Claude bash guard (super-fr#421).
fr_isolation_marker_valid() {
  [ -d "$1" ] || return 1
  _fr_rtop=$(_fr_toplevel_of "$1") || return 1
  _fr_marker_valid "$_fr_rtop"
}

# fr_strip_command_prefix <command-line>
#   Prints the line with a leading env-assignment prefix (`A=b C=d …`, optionally
#   after `env`) and a leading `uv run` removed, so `FR_ISOLATION_TARGET=worktree
#   fr isolation up` and `uv run fr run start` are recognised as the `fr …`
#   commands they are (rev2-f3). ONE definition for every hook that matches `fr`
#   verbs: the guard had this strip and the session-bind hook did not, so the
#   exact command the guard's deny message prescribes never bound a session, and
#   its sentinel was never stamped (adversarial review H1). Stripping only feeds
#   matchers — a non-`fr` command behind the same prefix still matches nothing.
fr_strip_command_prefix() {
  printf '%s' "$1" | sed -E \
    -e 's/^[[:space:]]*(env[[:space:]]+)?([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+)+//' \
    -e 's/^[[:space:]]*uv[[:space:]]+run[[:space:]]+//'
}

# fr_sentinel_of <session-id>
#   Prints the path of the session's pipeline sentinel (fr-pipeline-sentinel.sh writes it) when
#   it is a file; non-zero otherwise, and for an id that is no file name. The one place the
#   Claude Code guards find it.
fr_sentinel_of() {
  case "$1" in '' | */* | . | ..) return 1 ;; esac
  _fr_sentinel="${FR_SENTINEL_DIR:-$HOME/.cache/fr/sentinels}/$1.json"
  [ -f "$_fr_sentinel" ] || return 1
  printf '%s\n' "$_fr_sentinel"
}

# fr_bound_worktree <session-id>
#   Prints the worktree the session index (`fr.isolation.sessions`, gh#500) binds the session
#   to, keyed on `worktree` alone, when that is a directory that still exists; non-zero
#   otherwise, also when jq cannot read the index. The core's binding.ts `boundWorktree` is
#   the same read.
fr_bound_worktree() {
  case "$1" in '' | */* | . | ..) return 1 ;; esac
  _fr_index="${FR_SESSIONS_DIR:-${HOME:-}/.cache/fr/sessions}/$1.json"
  [ -f "$_fr_index" ] || return 1
  _fr_bound=$(fr_jq -r 'if type == "object" then (.worktree | strings) else empty end' <"$_fr_index" 2>/dev/null) || return 1
  [ -n "$_fr_bound" ] && [ -d "$_fr_bound" ] || return 1
  printf '%s\n' "$_fr_bound"
}

# fr_sentinel_lock <sentinel-path> [max-attempts]  -> 0 held, 1 not held
# fr_sentinel_owns <sentinel-path>                 -> 0 iff this process holds it
# fr_sentinel_unlock <sentinel-path>               -> releases only its OWN lock
#
#   One lock for every writer of a pipeline sentinel: the skill-load hook, the
#   guard's heal, and (in Python, fr.isolation.types._sentinel_lock — same
#   protocol, same path) `attach` and `down`'s clears. Each read-modify-renames
#   the file; unlocked, one erased the other's update, and a lost workspace entry
#   can fail OPEN (the heal retires a sentinel whose lost workspace is live).
#
#   The lock is the directory `<sentinel>.lock` (`mkdir` is atomic, and is the
#   one primitive bash on macOS — no flock by default — and Python both have),
#   holding an `owner` file with the holder's PID. OWNERSHIP is the whole
#   design, because the first version got it wrong: it let any waiter break any
#   lock after ~5s, so a guard still inside its heal (a slow `git worktree list`)
#   lost the lock to a bind, and then deleted a sentinel the bind had just made
#   live — a fail-open, found by adversarial review. Now:
#     * a lock is broken only when its holder is DEAD (`kill -0` fails), or when
#       it has no owner and is older than 60s (a holder that died between the
#       mkdir and writing its PID);
#     * a live holder is NEVER broken. A waiter that runs out of attempts gets 1
#       and takes its own fail-closed action (the guard skips the heal; `attach`
#       skips its record; the skill-load hook, which must arm the pipeline,
#       writes anyway);
#     * release is owner-checked, so a late release (an EXIT trap, a second
#       call) can never remove a lock someone else has since taken;
#     * `mkdir` failing for any reason but "exists" (read-only or full disk, a
#       vanished dir) returns 1 at once instead of spinning — it used to hang
#       every Bash call.
#   max-attempts is in 0.05s steps; default 1200 (~60s). Hot paths pass less.
fr_sentinel_lock() {
  _fr_lk="$1.lock"
  _fr_max="${2:-1200}"
  _fr_tries=0
  while :; do
    if mkdir "$_fr_lk" 2>/dev/null; then
      printf '%s\n' "$$" > "$_fr_lk/owner" 2>/dev/null || true
      return 0
    fi
    [ -d "$_fr_lk" ] || return 1   # mkdir failed, and not because it exists
    if _fr_lock_abandoned "$_fr_lk"; then
      rm -f "$_fr_lk/owner" 2>/dev/null || true
      rmdir "$_fr_lk" 2>/dev/null || true
      continue
    fi
    _fr_tries=$((_fr_tries + 1))
    [ "$_fr_tries" -lt "$_fr_max" ] || return 1
    sleep 0.05
  done
}

_fr_lock_abandoned() {
  _fr_owner=$(cat "$1/owner" 2>/dev/null || true)
  case "$_fr_owner" in
    ''|*[!0-9]*)   # no (readable) owner: abandoned only once clearly stale
      [ -n "$(find "$1" -maxdepth 0 -mmin +1 2>/dev/null)" ] ;;
    *)
      ! kill -0 "$_fr_owner" 2>/dev/null ;;
  esac
}

fr_sentinel_owns() {
  [ "$(cat "$1.lock/owner" 2>/dev/null || true)" = "$$" ]
}

fr_sentinel_unlock() {
  fr_sentinel_owns "$1" || return 0
  rm -f "$1.lock/owner" 2>/dev/null || true
  rmdir "$1.lock" 2>/dev/null || true
}

# _fr_allowlist_protected <toplevel> <file> <repo-relative path> — 0 when no allowlist may
# exempt the edit (review p2-r5): the isolation marker `.fr-isolation` and either allowlist
# file (`.fr/isolation-allow`, `.fr-isolation-allow`) are never exempted, since a `*` or
# `.fr/**` line would otherwise let an edit tool rewrite the gate's own inputs. Fail closed
# on every way a filesystem can name the same file differently:
#   1. a path holding an empty, `.` or `..` segment (the glob matches it unnormalised);
#   2. the name, ASCII case-folded (a case-insensitive filesystem writes the same file);
#   3. file identity: an existing target that IS (dev+inode, `-ef`, through symlinks) one
#      of the protected files that exist at the toplevel;
#   4. a name holding any non-ASCII byte whose parent is the toplevel or its `.fr`, by
#      name or by identity (Unicode case folding or normalisation could name one of them).
# The OpenCode plugin's marker.ts `allowlistProtected` is the same rule, and
# tests/fixtures/isolation-decision-cases.json drives both.
_fr_allowlist_protected() (
  LC_ALL=C
  _fr_top=$1 _fr_pfile=$2 _fr_lc=$(printf '%s' "$3" | tr '[:upper:]' '[:lower:]')
  case "/$_fr_lc/" in *//* | */./* | */../*) exit 0 ;; esac
  case "$_fr_lc" in .fr/isolation-allow | .fr-isolation-allow | .fr-isolation) exit 0 ;; esac
  if [ -e "$_fr_pfile" ]; then
    for _fr_p in .fr/isolation-allow .fr-isolation-allow .fr-isolation; do
      [ -e "$_fr_top/$_fr_p" ] && [ "$_fr_pfile" -ef "$_fr_top/$_fr_p" ] && exit 0
    done
  fi
  _fr_name=${_fr_lc##*/}
  case "$_fr_name" in *[!\ -~]*) ;; *) exit 1 ;; esac
  case "$_fr_lc" in */*/*) ;; */*) [ "${_fr_lc%%/*}" = .fr ] && exit 0 ;; *) exit 0 ;; esac
  _fr_parent=${_fr_pfile%/*}
  [ -d "$_fr_parent" ] || exit 1
  [ "$_fr_parent" -ef "$_fr_top" ] && exit 0
  [ -d "$_fr_top/.fr" ] && [ "$_fr_parent" -ef "$_fr_top/.fr" ] && exit 0
  exit 1
)

# fr_isolation_decide_edit <file>
#   0 -> ALLOW the edit; 1 -> BLOCK it.
# An fr-enabled base-clone edit is blocked unless `.fr/isolation-allow` (or the old
# `.fr-isolation-allow`) exempts
# the specific repo-relative path.
fr_isolation_decide_edit() {
  _fr_file=$1
  _fr_eorig=$1

  [ "${FR_BASE_OK:-}" = "1" ] && return 0
  [ -n "$_fr_file" ] || return 0   # no parseable target — not a decision
  # An absolute path is required; a relative one would resolve the toplevel
  # against the wrong (session-cwd) repo.
  case "$_fr_file" in /*) ;; *) return 0 ;; esac

  # `-L` detects a dangling symlink, unlike `-e`. Resolve each link against
  # the link's own directory so a marked worktree cannot proxy a base-clone
  # write through a link whose target does not exist yet.
  _fr_hops=0
  while [ -L "$_fr_file" ]; do
    _fr_hops=$((_fr_hops + 1))
    [ "$_fr_hops" -le 40 ] || return 1
    _fr_link=$(readlink "$_fr_file") || return 1
    case "$_fr_link" in
      /*) _fr_next=$_fr_link ;;
      *) _fr_next="$(dirname "$_fr_file")/$_fr_link" ;;
    esac
    _fr_next_dir=$(dirname "$_fr_next")
    _fr_next_dir=$(cd "$_fr_next_dir" 2>/dev/null && pwd -P) || return 1
    _fr_file="$_fr_next_dir/$(basename "$_fr_next")"
  done

  # Nearest existing ancestor dir (a write may target a not-yet-created file).
  _fr_dir=$(dirname "$_fr_file")
  while [ ! -d "$_fr_dir" ] && [ "$_fr_dir" != "/" ] && [ "$_fr_dir" != "." ]; do
    _fr_dir=$(dirname "$_fr_dir")
  done
  [ -d "$_fr_dir" ] || return 0

  # A granted checkout's grant is checked once, here in this shell, and reused below. Drift
  # refuses here, as for a worktree; a grant with no authority is no workspace, so only the
  # not-fr-enabled and allowlist rules below can allow the edit, judged from the toplevel
  # already read (a later lookup that dies refuses).
  _fr_gpnoauth=""
  _fr_grant_prime "$_fr_dir" "$_fr_eorig"
  case "$_FR_GP_STATE" in
    granted)
      case "$_FR_GA_RC" in
        0) ;;
        2) return 1 ;;
        *) _fr_gpnoauth=1 ;;
      esac
      ;;
    unreadable) return 1 ;;
  esac

  # A valid worktree whose HEAD drifted off the marker's branch (gh#553): fr's
  # state describes another branch, so edits stop here. Only the EDIT gate
  # refuses — the shell stays open so `git switch <registered>` can recover.
  # (A command substitution: its subshell keeps drift_reason's globals from
  # clobbering this function's _fr_dir/_fr_rtop.)
  if [ -n "$(fr_isolation_drift_reason "$_fr_file")" ]; then
    return 1
  fi

  # Allowed context (worktree / non-fr / FR_BASE_OK) → allow the edit.
  if [ -n "$_fr_gpnoauth" ]; then
    _fr_is_enabled "$_FR_GP_TOP" || return 0
  elif fr_isolation_decide_cwd "$_fr_dir"; then
    return 0
  fi

  # Blocked context — but the placement's own write targets (the quiet `fr` and
  # `fr-config` worktrees, the stealth tracking and configuration clones) are allowed by
  # structure (review pr1431-r6). A subshell keeps their globals from clobbering this
  # function's.
  _fr_rtop=$(_fr_toplevel_of "$_fr_dir") || return 1
  if (_fr_placement_write_target "$_fr_rtop"); then return 0; fi

  # `.fr/isolation-allow` can exempt specific paths (S1 R8), read from the working tree
  # only, never a ref; `.fr-isolation-allow` is the fallback while it is absent (R13),
  # before fr 9.2 only (spec 2026-11-28-s1-followups R7).
  _fr_allow="$_fr_rtop/.fr/isolation-allow"
  if [ ! -f "$_fr_allow" ] && ! _fr_transition_ended; then
    _fr_allow="$_fr_rtop/.fr-isolation-allow"
  fi
  if [ -f "$_fr_allow" ]; then
    _fr_rdir=$(cd "$_fr_dir" 2>/dev/null && pwd -P) || _fr_rdir="$_fr_dir"
    _fr_rfile="$_fr_rdir${_fr_file#"$_fr_dir"}"
    _fr_rel=""
    case "$_fr_rfile" in "$_fr_rtop"/*) _fr_rel=${_fr_rfile#"$_fr_rtop"/} ;; esac
    if [ -n "$_fr_rel" ] && ! _fr_allowlist_protected "$_fr_rtop" "$_fr_rfile" "$_fr_rel"; then
      while IFS= read -r _fr_pattern || [ -n "$_fr_pattern" ]; do
        [ -n "$_fr_pattern" ] || continue
        case "$_fr_pattern" in \#*) continue ;; esac
        # Glob match is intentional: the allowlist pattern (e.g. projects/**)
        # must expand, so the RHS is deliberately unquoted.
        # shellcheck disable=SC2053,SC2254
        if [[ "$_fr_rel" == $_fr_pattern ]]; then return 0; fi
      done < "$_fr_allow"
    fi
  fi

  return 1   # nothing allowed it → BLOCK
}
