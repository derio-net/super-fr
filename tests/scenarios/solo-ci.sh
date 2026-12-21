#!/usr/bin/env bash
# A successful narrow session is advice, not a local witness. A fix invalidates reuse.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail 'temporary sandbox'
trap 'rm -rf "$root"' EXIT
export HOME="$root/home"
mkdir -p "$HOME"
lens_base "$root"
cat > .fr/workflows/book.yaml <<'YAML'
workflow: book
schema: 2
unit: run
steps:
  - {id: edit, kind: agent, station: writer, skill: revise, evidence: [tests]}
  - {id: bind, kind: agent, station: binder, skill: bind, evidence: [tests]}
YAML
printf 'first\n' > book
printf '#!/bin/sh\ngrep -qxE "(first|fixed)" book\n' > suite
git add book suite .fr && git_ci commit -qm 'test(book): add whole suite' || fail 'commit fixture'
run_fr out run start book --branch feat/walk --run-id chapters
require_exit 0 "$out"
open_unit() {
    run_fr out run advance chapters
    require_exit 0 "$out"
    ticket="$(printf '%s\n' "$out" | "$(candidate_python)" -c 'import json,sys
print(json.loads(next(line for line in sys.stdin if line.startswith("{")))["unit"]["ticket"])')" || fail 'no ticket'
}
resolve() { run_fr out run resolve chapters --step "$1" --state done --ticket "$ticket" --evidence "tests=$2"; }
open_unit
printf 'fr-scope: advisory — not deliver evidence\nexit=0\n' > "$root/advice"
resolve edit "$root/advice"
require_exit 2 "$out"
expect_grep 'not the whole suite' "$out" 'advice not rejected'
(sh suite; echo "exit=$?") > "$root/full"
resolve edit "$root/full"
require_exit 0 "$out"
open_unit
printf 'fixed\n' > book
git add book && git_ci commit -qm 'fix(book): correct the proof' || fail 'commit fix'
resolve bind reuse
require_exit 2 "$out"
expect_grep 'code tree changed' "$out" 'credited pre-fix suite'
(sh suite; echo "exit=$?") > "$root/after"
resolve bind "$root/after"
require_exit 0 "$out"
echo 'ok: solo-ci'
