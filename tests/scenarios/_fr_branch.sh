# Shared by tests/scenarios/fr-branch-{convert,convert-refuses,unconverted,convert-real-copy}.sh
# (sourced after _common.sh, never run on its own): placement branches in the old layout that a
# scenario may convert, all below one directory of its own.
FRB_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
FRB_TOP="$(cd "$(mktemp -d)" && pwd -P)"   # everything these scenarios read or write is below it
# alone: on exit, remove $FRB_TOP. beside <pid>: a job runs in the background (review p2-r5):
# on exit, stop it and what it started, wait for it, then remove $FRB_TOP; `alone` again once
# it has been waited for. The job is frozen first, so it starts nothing more while its
# children are stopped, and its TERM is delivered when it is thawed.
alone() { trap 'rm -rf "$FRB_TOP"' EXIT; }
beside() {
  # shellcheck disable=SC2064  # the job's pid is fixed now
  trap "kill -STOP $1 2>/dev/null; pkill -P $1 2>/dev/null; kill $1 2>/dev/null
    kill -CONT $1 2>/dev/null; wait $1 2>/dev/null; rm -rf \"\$FRB_TOP\"" EXIT
}
alone
CANDIDATE="$(candidate_python)"

# only_ours <checkout>...: fail unless every URL it fetches from or pushes to is a directory
# below this scenario's own. Called before every command that could push.
only_ours() {
  local at name url
  for at in "$@"; do
    for name in $(git -C "$at" remote); do
      while IFS= read -r url; do
        case "$url/" in
          *..*) fail "$at: the remote $name is $url: a conversion is tried on a copy only" ;;
          "$FRB_TOP"/*) ;;
          *) fail "$at: the remote $name is $url, not below $FRB_TOP: a conversion is tried on a copy only" ;;
        esac
      done < <(git -C "$at" remote get-url --all "$name"; git -C "$at" remote get-url --push --all "$name")
    done
  done
}

# says <python> <checkout> <file>: what the fr of that interpreter says of the branch. Each fr
# has a HOME of its own, so neither reads the other's `fr` worktree.
says() {
  local home="$HOME"
  [ "$1" = "$CANDIDATE" ] || home="$FRB_TOP/released-home"
  mkdir -p "$home"
  HOME="$home" FR_SKIP_IDENTITY=1 "$1" -P "$here/_fr_branch_says.py" of "$2" > "$3" 2>"$3.err" \
    || { cat "$3.err" >&2; fail "the fr of $1 cannot read the branch of $2"; }
}

# same <a> <b> <what>: the two say the same of every row, debt line and gate.
same() {
  local found
  found="$("$CANDIDATE" -P "$here/_fr_branch_says.py" compare "$1" "$2")" || fail "$3: $found"
  echo "$3: $found"
}

# The real-copy scenario hardlinks the bare copy's packs. Detached maintenance
# started by a fetch can still be writing tmp_pack_* at clone time (CI 49976100485).
init_copy() {
  git init -q --bare -b main "$1" &&
    git -C "$1" config gc.auto 0 &&
    git -C "$1" config maintenance.auto false
}

# old_world: $WORK, a product whose origin is $ORIGIN and whose `fr` there is in the old layout,
# with one of each thing that decides a row, a debt line or a gate (tests/unit/old_answers.py).
old_world() {
  WORK="$FRB_TOP/work" ORIGIN="$FRB_TOP/nowhere.git"
  "$CANDIDATE" -P "$here/_fr_branch_says.py" world "$WORK" || fail "the made-up branch"
  git init -q --bare -b main "$ORIGIN" || fail "the bare origin"
  only_ours "$WORK"
  git -C "$WORK" push -q origin main refs/remotes/origin/fr:refs/heads/fr \
    refs/remotes/origin/fr-config:refs/heads/fr-config || fail "the first push"
}

# elsewhere <path> <text>: someone else adds a file to `fr` and pushes it, as an older fr does.
elsewhere() {
  local at="$FRB_TOP/elsewhere"
  [ -d "$at" ] || git clone -q -b fr "$ORIGIN" "$at" || fail "another clone"
  git -C "$at" pull -q --ff-only || fail "another clone's pull"
  mkdir -p "$(dirname "$at/$1")"
  printf '%s' "$2" > "$at/$1"
  only_ours "$at"
  git -C "$at" add -A && git -C "$at" commit -qm "another's" && git -C "$at" push -q origin fr \
    || fail "another clone's push"
}

tip() { git -C "$ORIGIN" rev-parse refs/heads/fr; }
on_fr() { git -C "$ORIGIN" ls-tree -r --name-only refs/heads/fr; }
refs() { git -C "$ORIGIN" for-each-ref; git -C "$WORK" for-each-ref; }

# released_fr: $RELEASED, the interpreter of the last fr that writes the old layout, installed
# from this checkout's own git objects into a directory of this scenario.
RELEASED_TAG=v9.2.8
released_fr() {
  local src="$FRB_TOP/released-src" venv="$FRB_TOP/released"
  git -C "$FRB_REPO" rev-parse -q --verify "$RELEASED_TAG^{commit}" >/dev/null \
    || fail "this checkout has no tag $RELEASED_TAG: git fetch --tags origin (this scenario compares with that release and never passes without it)"
  mkdir -p "$src"
  git -C "$FRB_REPO" archive "$RELEASED_TAG" packages/fr pyproject.toml README.md LICENSE 2>/dev/null \
    | tar -x -C "$src" || fail "the source of $RELEASED_TAG"
  uv venv -q --python "$CANDIDATE" "$venv" && uv pip install -q --python "$venv/bin/python" "$src/packages/fr" \
    || fail "cannot install fr $RELEASED_TAG"
  RELEASED="$venv/bin/python"
}
