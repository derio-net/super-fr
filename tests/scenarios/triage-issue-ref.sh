#!/usr/bin/env bash
# Row issue-reference-refused (spec 2026-12-batch-triage-board-fixes R6, R7). The installed
# `fr triage admit` and `fr triage issue show` read an issue reference through one parser:
# a `..` repo segment, a `..` in an issue URL and a malformed `--host` are refused with exit 2
# before any forge call (the fake gh, fixtures/triage-issue-ref/bin/gh, logs every call). A
# forge error carrying a token and an ESC sequence is printed with the token masked and the
# ESC shown as an escape.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
export FR_FORGE_API=rest
export PATH="$here/fixtures/triage-issue-ref/bin:$PATH"

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export FAKE_GH_LOG="$world/gh.log"
secret="ghp_$(printf 'd%.0s' $(seq 36))"
export FAKE_GH_HOSTILE="token $secret $(printf '\033')[31m$secret"
: > "$FAKE_GH_LOG"

refused() {  # refused <what> <fr args...>: exit 2 and no forge call
  local what="$1"; shift
  run_fr out triage "$@"
  require_exit 2 "$what: $out"
  [ ! -s "$FAKE_GH_LOG" ] || fail "$what reached the forge: $(cat "$FAKE_GH_LOG")"
}
for cmd in "admit" "issue show"; do
  # shellcheck disable=SC2086  # the command is two words
  refused "$cmd ../..#5" $cmd '../..#5'
  # shellcheck disable=SC2086
  refused "$cmd a .. URL" $cmd 'https://github.com/o/../issues/5'
done
refused "admit --host h/x" admit 'o/r#5' --host 'h/x'
refused "admit --host with a space" admit 'o/r#5' --host 'h x'
refused "admit --host .." admit 'o/r#5' --host '..'

for cmd in "admit" "issue show"; do
  # shellcheck disable=SC2086
  run_fr out triage $cmd 'example-org/widgets#5'
  require_exit 2 "$cmd on a failing forge: $out"
  [ -s "$FAKE_GH_LOG" ] || fail "$cmd never read the forge"
  refuse_grep "$secret" "$out" "$cmd prints no token"
  case "$out" in *$'\033'*) fail "$cmd printed a raw ESC: $out" ;; esac
  expect_grep '\\x1b' "$out" "$cmd shows the ESC as an escape"
  expect_grep 'example-org/widgets#5' "$out" "$cmd names the issue as typed"
  : > "$FAKE_GH_LOG"
done
echo "ok: triage-issue-ref"
