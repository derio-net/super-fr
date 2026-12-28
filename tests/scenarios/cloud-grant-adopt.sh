#!/usr/bin/env bash
# Rows cloud-grant-adopts-checkout (spec 2026-12-batch-cloud-worker-adoption R6, R12) and
# cloud-grant-teardown-ownership (R13), with R10 and R14 on the way: a Cloud worker whose
# only checkout is on its branch is asked for a grant, then adopts that checkout in place
# with the operator's grant, fresh and resumed (the marker kept, then a rebuilt machine with
# a new clone at the same path), with no second product worktree and no branch change;
# another branch is refused; gc and down leave the checkout, its branch and its files.
# Walked twice: an origin spelled as github.com, and a Cloud proxy's loopback URL.
set -u
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_grant_fixture.sh"
grant_world
grant_loopback
operator="$world/operator"
grant_clone "$operator" "$GITHUB_URL"

# product_worktrees <checkout>: how many checkouts git has of feat/x.
product_worktrees() {
  git -C "$1" worktree list --porcelain | grep -c '^branch refs/heads/feat/x$'
}

walk() {
  local name="$1" url="$2"
  local worker="$world/$name/widgets"
  export HOME="$world/home-$name"
  mkdir -p "$HOME"
  grant_clone "$worker" "$url"
  cd "$worker" || fail "cd $worker"

  # R14: no grant, the branch in the primary checkout: asked for one, before git is.
  run_cloud out isolation up --branch feat/x
  require_exit 2 "$out"
  expect_grep "grant" "$out" "$name: up says a grant is needed"
  expect_grep "fr-worker-request:" "$out" "$name: up prints the request"
  run_cloud out run start fr-goal --branch feat/x
  require_exit 2 "$out"
  expect_grep "fr-worker-request:" "$out" "$name: run start prints the request"
  [ "$(product_worktrees "$worker")" = 1 ] || fail "$name: a product worktree was made"
  [ ! -e "$HOME/.cache/fr/worktrees/widgets/feat__x" ] || fail "$name: a product worktree dir"

  grant_request "$worker"
  grant_sign "$operator" "$REQUEST"
  [ "$RC" = 0 ] && [ -n "$SIGNED" ] || fail "$name: the operator's signing: $OUT"

  # R6: adopted in place.
  run_cloud out isolation up --branch feat/x --grant "$SIGNED"
  require_exit 0 "$out"
  expect_grep '"mode": "granted"' "$(cat .fr-isolation)" "$name: the marker says granted"
  [ "$(product_worktrees "$worker")" = 1 ] || fail "$name: a second product worktree"
  [ "$(git symbolic-ref --short HEAD)" = feat/x ] || fail "$name: the branch moved"
  [ "$(git rev-parse HEAD)" = "$ASSIGNED" ] || fail "$name: HEAD moved"

  # The run starts there, and exec runs there.
  run_cloud out run start fr-goal --branch feat/x
  require_exit 0 "$out"
  run_cloud out isolation exec --branch feat/x -- pwd -P
  require_exit 0 "$out"
  expect_grep "^$worker\$" "$out" "$name: exec runs in the checkout"

  # R12: the same session resumes with the marker, no grant needed.
  run_cloud out isolation up --branch feat/x
  require_exit 0 "$out"

  # R10: another branch is refused and the checkout stays on its own.
  run_cloud out isolation up --branch feat/y
  require_exit 2 "$out"
  expect_grep "feat/x" "$out" "$name: the refusal names the adopted branch"
  [ "$(git symbolic-ref --short HEAD)" = feat/x ] || fail "$name: the branch moved"

  # R12: a rebuilt machine (new home, new clone at the same path) adopts with the same grant.
  cd "$world" || fail "cd $world"
  rm -rf "$worker" "$HOME"
  mkdir -p "$HOME"
  grant_clone "$worker" "$url"
  cd "$worker" || fail "cd $worker"
  run_cloud out isolation up --branch feat/x
  require_exit 2 "$out"
  run_cloud out isolation up --branch feat/x --grant "$SIGNED"
  require_exit 0 "$out"
  [ "$(product_worktrees "$worker")" = 1 ] || fail "$name: a second product worktree after rebuild"

  # R13: gc reports and keeps; the refused operations say why; down leaves the checkout.
  run_cloud out isolation gc
  require_exit 0 "$out"
  expect_grep "granted → skipped" "$out" "$name: gc reports the adopted checkout"
  for op in restart stop rebuild; do
    run_cloud out isolation "$op" --branch feat/x
    require_exit 2 "$out"
    expect_grep "granted" "$out" "$name: $op says why it is refused"
  done
  run_cloud out isolation status
  expect_grep "signer=operator" "$out" "$name: status shows the signer"
  run_cloud out isolation down --branch feat/x
  require_exit 0 "$out"
  [ ! -e .fr-isolation ] || fail "$name: down left the marker"
  [ -f work.txt ] || fail "$name: down removed a file"
  [ "$(git symbolic-ref --short HEAD)" = feat/x ] || fail "$name: down moved the branch"
  run_cloud out isolation status
  expect_grep "no isolation workspaces" "$out" "$name: down removed fr's record"
  cd "$world" || fail "cd $world"
}

walk github "$GITHUB_URL"
walk loopback "$LOOPBACK_URL"

echo "ok: cloud-grant-adopt"
