#!/usr/bin/env bash
# Real installed CLI, no harness claim or remote system.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_lens_fixture.sh"
scenario_require_fresh_repo
root="$(mktemp -d)" || fail "temporary sandbox"
trap 'rm -rf "$root"' EXIT
export HOME="$root/home"
mkdir -p "$HOME"
lens_base "$root"
shape=.fr/workflows/editorial.yaml
cat > "$shape" <<'YAML'
workflow: editorial
schema: 2
unit: run
coordinator: {station: editor, reason: Keep the two chapters consistent}
steps:
  - {id: edit, kind: agent, station: writer, skill: [read, revise]}
  - {id: bind, kind: cli, station: engine, run: 'echo bound >> ../book'}
YAML
git add "$shape" && git_ci commit -qm 'test(book): editorial' || fail "commit fixture"
run_fr out run start editorial --branch feat/walk --run-id chapters
require_exit 0 "$out"
run_fr out run advance chapters --missing-skill read
require_exit 2 "$out"
expect_grep 'missing skill: read' "$out" 'missing capability'
run_fr out run advance chapters --available
require_exit 0 "$out"
unit() { printf '%s\n' "$1" | "$(candidate_python)" -c 'import json,sys
print(json.loads(next(line for line in sys.stdin if line.startswith("{")))["unit"][sys.argv[1]])' "$2"; }
first="$(unit "$out" ticket)" || fail "ticket in brief"
revision="$(unit "$out" revision)" || fail "issued predecessor"
run_fr out run claim chapters --step edit --ticket "$first" --revision "$revision" --abandoned
require_exit 0 "$out"
run_fr out run advance chapters
require_exit 0 "$out"
second="$(unit "$out" ticket)" || fail "second ticket"
[ "$first" != "$second" ] || fail 'ticket reused'
run_fr status run status chapters --json
require_exit 0 "$status"
run_fr pickup pickup --run chapters --json
require_exit 0 "$pickup"
[ "$status" = "$pickup" ] && [ "$(unit "$status" ticket)" = "$second" ] || fail 'decisions disagree'
resolve() { run_fr out run resolve chapters --step edit --state done --ticket "$1"; }
resolve "$first"
require_exit 2 "$out"
cp "$shape" "$root/original"
sed 's/read, revise/revise, read/' "$root/original" > "$shape"
resolve "$second"
require_exit 2 "$out"
expect_grep 'changed contract' "$out" 'issued skills cannot be reordered'
cp "$root/original" "$shape"
resolve "$second"
require_exit 0 "$out"
resolve "$second"
require_exit 0 "$out"
expect_grep 'already recorded' "$out" 'reply replay'
run_fr out run advance chapters
require_exit 0 "$out"
run_fr out run advance chapters
require_exit 0 "$out"
[ "$(cat ../book)" = bound ] || fail 'command did not execute exactly once'
run_fr out run status chapters --json
require_exit 0 "$out"
[ "$(unit "$out" action)" = complete ] || fail "no completion"
echo 'ok: solo-tickets'
