#!/usr/bin/env bash
# A remote that refuses a completed CLI result must not cause another execution.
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
  - {id: edit, kind: cli, station: engine, run: 'echo edit >> ../events'}
  - {id: bind, kind: cli, station: engine, run: 'echo bind >> ../events'}
YAML
printf 'schema: 1\ngit: {history: squash-unpushed}\n' > .fr/settings.yaml
git add .fr && git_ci commit -qm 'test(book): add shape' || fail 'commit fixture'
run_fr out run start book --branch feat/walk --run-id chapters --stop-after edit
require_exit 0 "$out"
hook="$root/origin.git/hooks/pre-receive"
printf '#!/bin/sh\nexit 1\n' > "$hook" && chmod +x "$hook" || fail 'refusing remote'
run_fr out run advance chapters
require_exit 2 "$out"
expect_grep 'publication pending' "$out" 'no publication refusal'
run_fr out pickup --run chapters --json
require_exit 0 "$out"
expect_grep '"wake": "publication"' "$out" 'pending before pause'
rm "$hook"
run_fr out run advance chapters
require_exit 0 "$out"
expect_grep 'paused' "$out" 'recovered stop'
[ "$(cat ../events)" = edit ] || fail 'ran twice or past pause'
run_fr out run advance chapters --continue
require_exit 0 "$out"
[ "$(cat ../events)" = "$(printf 'edit\nbind')" ] || fail 'wrong execution order'
[ "$(git --git-dir="$root/origin.git" log --format=%B main..feat/walk | grep -c '^Fr-Commit: boundary$')" = 2 ] || fail 'missing published boundaries'
echo 'ok: solo-boundaries'
