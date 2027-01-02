# Shared by herdr-core-visible.sh and herdr-visible-live.sh (sourced, never run on its own).
#
# visible_forge <world dir>: make the working directory (a fresh `git init` fixture) a quiet
# clone of a bare remote with batch b1's branch, and start the fake REST forge of
# merge-train-label-gate (one issue, #1074, and b1's PR, #1080) in $FAKE_FORGE, so a real
# `fr triage batch drive` pass runs against it. Sets `repo` and `state`; defines `drive`, which
# runs one `--once --yes` pass into `out` (RC its exit code), and `pass_ok`, which accepts only
# a pass's documented codes (0 acted or done, 3 nothing to do but wait), with no traceback and
# no failed show step: showing never changes a pass's result (R6, R8).
visible_forge() {
  local world="$1" bare origin seed config
  repo=derio-net/super-fr
  export FR_HOST_ID=0123456789abcdef FR_FORGE_API=rest
  export FAKE_GH_LOG="$world/gh.log" FAKE_FORGE="$world/forge.json"
  export GIT_CONFIG_GLOBAL="$world/gitconfig"
  export PATH="$here/fixtures/merge-train-label-gate/bin:$PATH"
  : > "$FAKE_GH_LOG"
  bare="$world/github/$repo.git"
  origin="file://localhost$bare"
  mkdir -p "$(dirname "$bare")"
  git init -q --bare "$bare" || fail "bare remote"
  git config --global init.defaultBranch main
  seed="$world/seed"
  git clone -q "$origin" "$seed" 2>/dev/null || fail "clone the bare remote"
  config='merge_method: merge
'
  mkdir -p "$seed/.github/workflows" "$seed/.fr"
  printf 'on: push\njobs: {}\n' > "$seed/.github/workflows/ci.yml"
  printf '%s' "$config" > "$seed/.fr/triage.yaml"
  printf 'code\n' > "$seed/code.py"
  git -C "$seed" add -A && git -C "$seed" commit -qm "seed" \
    && git -C "$seed" push -q origin HEAD:main || fail "seed main"
  git -C "$seed" checkout -qb feat/batch-b1 && printf 'a\n' > "$seed/a.txt" \
    && git -C "$seed" add -A && git -C "$seed" commit -qm "b1: the change" \
    && git -C "$seed" push -q origin feat/batch-b1 || fail "seed the batch branch"
  git remote add origin "$origin" && git fetch -q origin \
    && git remote set-head origin main && git checkout -q -B main origin/main || fail "the clone"
  quiet_clone
  python3 - "$FAKE_FORGE" "$bare" "$config" <<'EOF'
import json, sys
json.dump({"bare": sys.argv[2], "config": sys.argv[3], "label_defined": True, "queue": True,
           "pr": {"branch": "feat/batch-b1", "draft": False, "labels": ["approved-fr"],
                  "merged": False},
           "issue_labels": [], "comments": [], "pending": [],
           # the other batches' members, served as #1074 is (no PR of their own)
           "members": {str(n): {"labels": [], "comments": []} for n in (1075, 1076, 1077)}},
          open(sys.argv[1], "w"))
EOF
  state="$world/state"
  mkdir -p "$state"
  confirm_writer "$state" --repo "$repo"
}

drive() {
  run_fr out triage batch drive --once --yes --keep-sessions --repo "$repo" --dir "$state" \
    --checkout "$repo=$PWD"
  pass_ok
}

pass_ok() {  # the last pass's RC and out
  case "$RC" in
    0 | 3) ;;
    *) printf '%s\n' "$out" >&2; fail "a driver pass exited $RC (0 or 3 expected)" ;;
  esac
  refuse_grep "Traceback" "$out" "a driver pass printed a traceback"
  refuse_grep "no worker was shown in a tab" "$out" "the show step failed"
}
