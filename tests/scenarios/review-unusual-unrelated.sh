#!/usr/bin/env bash
# Rows review-unusual-unrelated-holds and review-slips-stay-curable (spec
# 2026-12-batch-review-unrelated R1 to R6): each block of the spec's table, in which a checker
# calls src/other.py unrelated in a form fr did not hear before, holds the review although a
# second checker gives that file to the finding; a malformed correction of the first checker
# does not release it, its valid one does. A malformed answer that never says the word is
# replaced by a fresh checker. No refusal moves the cursor.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
. "$here/_sessions.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'cd /; rm -rf "$root"' EXIT

# open_round <name>: a fresh review whose fix changed src/fix.py and src/other.py, its round open.
open_round() {
  export HOME="$root/$1/home" && mkdir -p "$HOME"
  fresh_world "$root/$1"
  debug_review "$root/$1"
  reviewed reviewer-1 "$FID | in | the retry is lost"
  fix one
  fix stray src/other.py
  fix_check "$FID"
  require_exit 0 "$out"
}

# wrote <agent> <line>...: what <agent> returns, a fix-check block of the lines as written.
wrote() {
  local agent="$1"; shift
  session answer "$agent" "$(printf 'Checked.\n\n```fix-check\nfrom: %s\nto: %s\n' "$FROM" "$END"
    printf '%s\n' "$@"
    printf '```\n\n```review-findings\nnone\n```\n')"
}
accepts() { wrote "$1" "$FID | fixed | src/fix.py, src/other.py" 'unrelated: none'; }
resolve() { resolve_review reviewer-1 "$FID:fixed"; }

held=0
while IFS='|' read -r -u 3 name says lines; do
  open_round "$name"
  session dispatch checker-1 general-purpose
  lines="${lines//FID/$FID}"
  IFS=';' read -ra block <<< "${lines//@/|}"
  wrote checker-1 "${block[@]}"
  session dispatch checker-2 general-purpose
  accepts checker-2
  refused "$says.*checker-1" "$name: a second checker's answer" resolve
  session resume checker-1 'correct it'
  wrote checker-1 "$FID | still open | src/fix.py" 'unrelated: none'
  refused "$says.*its newer answer does not take that back" "$name: a malformed correction" resolve
  session resume checker-1 'correct it again'
  accepts checker-1
  resolve
  require_exit 0 "$name: the checker's valid answer releases it: $out"
  held=$((held + 1))
done 3<<'TABLE'
list|voids the review|FID @ fixed @ src/fix.py;unrelated:;- src/other.py
indented|voids the review|FID @ fixed @ src/fix.py;unrelated:;  src/other.py
field|cannot be judged|FID @ fixed @ src/fix.py, src/other.py (unrelated);unrelated: none
words|cannot be judged|FID @ fixed @ src/fix.py;unrelated files: src/other.py
dash|cannot be judged|FID @ fixed @ src/fix.py;unrelated - src/other.py
prose|cannot be judged|FID @ fixed @ src/fix.py;unrelated: none;src/other.py is unrelated
TABLE
[ "$held" -eq 6 ] || fail "replayed $held of the 6 blocks"

open_round slip
session dispatch checker-1 general-purpose
wrote checker-1 "$FID | still open | src/fix.py, src/other.py" 'unrelated: none'
refused 'has no usable answer' 'a slip that never says the word' resolve
session dispatch checker-2 general-purpose
accepts checker-2
resolve
require_exit 0 "a fresh checker replaces the slip: $out"
echo 'ok: review-unusual-unrelated'
