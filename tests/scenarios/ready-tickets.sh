#!/usr/bin/env bash
# Rows ready-tickets-listed, ready-tickets-one-decision, ready-tickets-unreadable-named,
# ready-tickets-source and ready-tickets-read-only (spec 2026-12-batch-ready-tickets).
#
# The installed `fr run ready`, from the base clone of a quiet repo whose origin is named on
# github.com and served from a local bare repo by the fake ssh, with the stateful fake `gh`
# answering which branches merged: a run with a workspace before and after it is published,
# one without a workspace, newer state published from a second clone, a delivered run, a
# merged and a squash-merged run (listed nowhere), a cursor of a newer fr, a missing plan and an
# unknown workflow (named), a forge that fails (named, exit 1). The second clone's listing has the
# unit `fr run status --json` gives in the run's own workspace. `RunSource`, from the
# installed fr_dispatch, offers nothing (every run is solo) and reads again only once a ref
# moves; were the runs staffed by stations, it would offer the ready one and still neither the
# schema-1 nor the paused one. A `repo` repo and a stealth workspace are listed too. Nothing but
# remote-tracking refs moves, no temporary directory is left, and `--no-fetch` reads with the
# origin gone.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
. "$here/_placement_walk.sh"
scenario_require_fresh_repo

root="$(mktemp -d)" || fail "temporary sandbox"
trap 'rm -rf "$root"' EXIT
export HOME="$root/home" FR_ISOLATION_TARGET=worktree TMPDIR="$root/tmp"
mkdir -p "$HOME" "$TMPDIR" "$root/defaults/workflows"
export FR_SHIPPED_DEFAULTS_DIR="$root/defaults"
shapes="$root/defaults/workflows"
cat > "$shapes/solo.yaml" <<'YAML'
workflow: solo
schema: 2
unit: run
steps:
  - {id: edit, kind: agent, station: editor, skill: [read, correct]}
  - {id: publish, kind: cli, station: engine, run: echo ok}
YAML
cat > "$shapes/once.yaml" <<'YAML'
workflow: once
schema: 2
unit: run
steps:
  - {id: publish, kind: cli, station: engine, run: echo ok}
YAML
cat > "$shapes/planned.yaml" <<'YAML'
workflow: planned
schema: 2
unit: run
steps:
  - {id: plan, kind: agent, station: architect, skill: plan, emits: [plan]}
  - {id: edit, kind: agent, station: developer, skill: edit, needs: [plan]}
YAML
cat > "$shapes/old.yaml" <<'YAML'
workflow: old
schema: 1
unit: run
steps:
  - {id: edit, kind: agent}
YAML
cat > "$shapes/paced.yaml" <<'YAML'
workflow: paced
schema: 2
unit: run
steps:
  - {id: check, kind: cli, station: engine, run: echo ok}
  - {id: edit, kind: agent, station: editor, skill: read}
YAML
cp "$shapes/solo.yaml" "$shapes/doomed.yaml" && sed -i.bak 's/workflow: solo/workflow: doomed/' \
  "$shapes/doomed.yaml" && rm "$shapes/doomed.yaml.bak"
PY="$(candidate_python)"
# field <json> <python expression over `d`>: print it.
field() { printf '%s\n' "$1" | "$PY" -c 'import json,sys
d = json.loads(sys.stdin.read())
print(eval(sys.argv[1]))' "$2" || fail "read $2 of: $1"; }
row() { field "$1" "next(r for r in d['runs'] if r['run'] == '$2')$3"; }
ready_json() { READY="$(fr run ready --json "$@" 2>"$root/err")"; RC=$?; }

base="$(pwd)"
origin="$root/origin.git"
git init -q --bare -b main "$origin" || fail "bare origin"
git symbolic-ref HEAD refs/heads/main || fail "branch main"
git remote add origin "$origin"
echo seed > README.md
git add -A && git commit -qm seed || fail "seed commit"
git push -q -u origin main || fail "seed push"
git remote set-head origin main >/dev/null
repo="$(basename "$base")"
month="$(date -u +%Y-%m)"
run_fr out settings init --quiet
require_exit 0 "$out"
walk_github_forge "$origin"

# start <branch> <workflow>: a workspace of <branch> with a run of <workflow>; cd into it
start() {
  run_fr out isolation up --branch "$1"
  require_exit 0 "$out"
  cd "$HOME/.cache/fr/worktrees/$repo/${1//\//__}" || fail "no workspace for $1: $out"
  run_fr out run start "$2" --branch "$1"
  require_exit 0 "$out"
}

# --- ready-tickets-listed: here, elsewhere, published or not ------------------------------
start feat/a solo
a="$month-a"
cd "$base" || fail "base"
ready_json
require_exit 0 "$READY"
[ "$(row "$READY" "$a" "['here']['ready']")" = True ] || fail "a workspace here: $READY"
[ "$(row "$READY" "$a" "['elsewhere']['reason']")" = "cursor not published" ] \
  || fail "an unpublished run starts elsewhere: $READY"
[ "$(row "$READY" "$a" "['withheld']")" = "['solo staffing']" ] || fail "solo withheld: $READY"
cd "$HOME/.cache/fr/worktrees/$repo/feat__a" && run_fr out push && cd "$base" || fail "push a"
require_exit 0 "$out"
ready_json
[ "$(row "$READY" "$a" "['elsewhere']['ready']")" = True ] || fail "published, elsewhere: $READY"

start feat/b solo
cd "$base" || fail "base"
git worktree remove --force "$HOME/.cache/fr/worktrees/$repo/feat__b" \
  && rm "$(git rev-parse --git-common-dir)/fr/isolation/feat__b.json" || fail "b's workspace gone"
ready_json
require_exit 0 "$READY"
[ "$(row "$READY" "$month-b" "['here']['ready']") $(row "$READY" "$month-b" "['elsewhere']['ready']")" = "False False" ] \
  || fail "a run of no workspace and no product branch starts somewhere: $READY"
expect_grep 'no workspace on this host' "$(row "$READY" "$month-b" "['here']['reason']")" \
  "a run of no workspace says so"

# --- ready-tickets-one-decision: a second clone holds only the published commits ---------
clone="$root/clone"
git clone -q "$origin" "$clone" || fail "second clone"
git -C "$clone" remote set-url origin "git@github.com:$FAKE_REPO.git"
git -C "$clone" fetch -q origin
status="$(cd "$HOME/.cache/fr/worktrees/$repo/feat__a" && fr run status "$a" --json)" \
  || fail "status in the workspace"
there="$(cd "$clone" && fr run ready --json 2>/dev/null)"
[ "$(row "$there" "$a" "['unit']")" = "$(field "$status" "d['unit']")" ] \
  || fail "the published unit differs from the workspace's: $there / $status"
[ "$(row "$there" "$a" "['here']['reason']")" = "no workspace on this host" ] \
  || fail "the second clone has no workspace: $there"

# newer state published from the second clone: this host is behind
(cd "$clone" && fr_branch_put "features/$month/a/notes.md" "published elsewhere") \
  || fail "publish from the second clone"
ready_json
expect_grep 'behind the published state' "$(row "$READY" "$a" "['here']['reason']")" \
  "a host behind the published state"

# --- a delivered run, a merged and a squash-merged one -----------------------------------
for b in d m s; do
  start "feat/$b" once
  run_fr out run advance "$month-$b"
  require_exit 0 "$out"
  echo "$b" > "$b.txt" && git add -A && git commit -qm "feat($b): code" || fail "code $b"
  run_fr out push
  require_exit 0 "$out"
done
cd "$base" || fail "base"
git fetch -q origin
git merge -q --no-ff -m "Merge feat/m" origin/feat/m || fail "merge m"
git merge -q --squash origin/feat/s && git commit -qm "feat(s): squashed (#9)" || fail "squash s"
git push -q origin main && git fetch -q origin || fail "push main"
"$PY" - "$(git rev-parse HEAD)" <<'PY' || fail "the forge says feat/s merged"
import json, os, sys
world = json.load(open(os.environ["FAKE_FORGE"]))
world["prs"].append({"number": 9, "head": "feat/s", "base": "main", "title": "s", "body": "",
    "draft": False, "state": "closed", "labels": [], "head_at_open": "", "created_at":
    "2026-12-01T00:00:00Z", "merged_at": "2026-12-01T00:00:00Z", "merge_commit": sys.argv[1]})
json.dump(world, open(os.environ["FAKE_FORGE"], "w"))
PY
run_fr out run ready
require_exit 0 "$out"
expect_grep "^1 delivered, waiting for their merge: $month-d\$" "$out" "the delivered run"
refuse_grep "$month-(m|s)" "$out" "a merged run is listed"

# --- ready-tickets-unreadable-named --------------------------------------------------------
start feat/n solo
run_fr out push
require_exit 0 "$out"
cd "$base" || fail "base"
(cd "$clone" && git fetch -q origin && fr_branch_put "features/$month/n/runs/n/run.yaml" \
  "schema_version: 99
run: $month-n
") || fail "a cursor of a newer fr"
start feat/p planned
run_fr paths settings paths --shell
require_exit 0 "$paths"
eval "$paths"
walk_brief "$month-p"
cat > "$root/phases.yaml" <<'YAML'
- number: 1
  title: Write it
  tag: agentic
  tier: mechanical
  skeleton: false
  depends_on: []
  files: [p.txt]
  estimate_lines: 1
  tasks:
    - {number: 1, title: write it, steps: [{id: P1.T1.S1, text: Write p.txt}]}
YAML
run_fr out plan create --slug p --target-repo "$FAKE_REPO" --workflow planned \
  --phases-file "$root/phases.yaml"
require_exit 0 "$out"
walk_resolve "$month-p" plan <<EOF
schema_version: 14
run: $month-p
step: plan
outcome: done
emitted:
  plan: $FR_PLANS_DIR/p
EOF
cd "$base" || fail "base"
ready_json
[ "$(row "$READY" "$month-p" "['unit']['step']")" = edit ] || fail "a run with its plan is a row: $READY"
rm -r "$FR_PLANS_DIR/p" || fail "the plan is gone"
start feat/u doomed
run_fr out push
require_exit 0 "$out"
rm "$shapes/doomed.yaml"
cd "$base" || fail "base"
ready_json
require_exit 1 "$READY"
unreadable="$(field "$READY" "{u['run']: u['reason'] for u in d['unreadable']}")"
expect_grep "'$month-n': '[^']*newer fr" "$unreadable" "the newer cursor is named"
expect_grep "'$month-u': .*doomed" "$unreadable" "the unknown workflow is named"
expect_grep "'$month-p': '[^']*plan" "$unreadable" "the missing plan is named"
refuse_grep "$HOME" "$unreadable" "a reason holds a path of this host"
[ "$(row "$READY" "$a" "['run']")" = "$a" ] || fail "the others are dropped: $READY"
FAKE_FORGE="$root/no-such-world.json" ready_json
require_exit 1 "$READY"
[ "$(field "$READY" "any(u['transient'] for u in d['unreadable'])")" = True ] \
  || fail "a forge failure is named: $READY"

# --- ready-tickets-source: RunSource from the installed fr_dispatch -----------------------
start feat/o old
run_fr out push
require_exit 0 "$out"
start feat/q paced
run_fr out run advance "$month-q" --stop-after check
require_exit 0 "$out"
run_fr out push
require_exit 0 "$out"
cd "$base" || fail "base"
ready_json
[ "$(row "$READY" "$month-o" "['withheld']")" = "['schema-1 workflow', 'solo staffing']" ] \
  || fail "a schema-1 run is withheld: $READY"
[ "$(row "$READY" "$month-q" "['withheld']")" = "['paused', 'solo staffing']" ] \
  || fail "a paused run is withheld: $READY"
"$PY" - "$base" "$a" <<'PY' || fail "RunSource"
import subprocess, sys
from pathlib import Path
from fr.run import ready
from fr.run.ticket_source import TicketSource
from fr_dispatch.run_source import RunSource

reads = []
real = ready.listing
ready.listing = lambda *a, **k: reads.append(1) or real(*a, **k)
source = RunSource(Path(sys.argv[1]))
assert source.name == "runs" and source.discover() == [], "a solo run is offered"
assert source.discover() == [] and len(reads) == 1, f"read again with nothing moved: {reads}"
subprocess.run(["git", "-C", sys.argv[1], "update-ref", "refs/remotes/origin/moved", "HEAD"],
               check=True)
source.discover()
assert len(reads) == 2, f"not read again after a ref moved: {reads}"

# as if every shape had station staffing, which the grammar refuses until a Router exists
manifest = TicketSource.manifest
TicketSource.manifest = lambda *a: manifest(*a).model_copy(update={"staffing": "stations"})
offered = [item.payload["unit"]["run"] for item in RunSource(Path(sys.argv[1])).discover()]
assert offered == [sys.argv[2]], f"offered beside the one ready run: {offered}"
PY

# --- ready-tickets-read-only ---------------------------------------------------------------
snapshot() {
  git -C "$base" for-each-ref --format='%(refname) %(objectname)' | grep -v ' refs/remotes/'
  git -C "$base" worktree list --porcelain
  git -C "$base" status -s
  for w in "$HOME/.cache/fr/worktrees/$repo"/*; do git -C "$w" status -s; done
  ls -A "$TMPDIR"
}
before="$(snapshot)"
fr run ready >/dev/null 2>&1
[ "$(snapshot)" = "$before" ] || fail "fr run ready wrote something: $(diff <(echo "$before") <(snapshot))"
git remote set-url origin "$root/gone.git"
run_fr out run ready
require_exit 2 "$out"
expect_grep -- '--no-fetch' "$out" "a failed fetch names --no-fetch"
run_fr out run ready --no-fetch
[ "$RC" -le 1 ] || fail "--no-fetch with the origin gone: $out"
expect_grep 'reading the last fetch' "$out" "--no-fetch says what it reads"
[ "$(snapshot)" = "$before" ] || fail "--no-fetch wrote something"
git remote set-url origin "git@github.com:$FAKE_REPO.git"

# --- a `repo` repo and a stealth workspace ------------------------------------------------
plain="$root/plain"
git init -q --bare -b main "$root/plain.git" && git init -q -b main "$plain" || fail "plain"
cd "$plain" || fail "plain"
git remote add origin "$root/plain.git"
echo seed > README.md && git add -A && git commit -qm seed && git push -q -u origin main \
  || fail "plain seed"
git remote set-head origin main >/dev/null
run_fr out isolation up --branch feat/r
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/plain/feat__r" || fail "plain workspace: $out"
run_fr out run start solo --branch feat/r --run-id r
require_exit 0 "$out"
run_fr out push
require_exit 0 "$out"
cd "$plain" || fail "plain"
ready_json
[ "$(row "$READY" r "['here']['ready']") $(row "$READY" r "['elsewhere']['ready']")" = "True True" ] \
  || fail "a published repo run with its workspace here: $READY"

track="$root/track.git"
git init -q --bare -b main "$track" && git init -q -b main "$root/track-seed" \
  && echo t > "$root/track-seed/README.md" && git -C "$root/track-seed" add -A \
  && git -C "$root/track-seed" commit -qm seed && git -C "$root/track-seed" push -q "$track" main \
  || fail "tracking repo"
hidden="$root/hidden"
git init -q --bare -b main "$root/hidden.git" && git init -q -b main "$hidden" || fail "hidden"
cd "$hidden" || fail "hidden"
git remote add origin "$root/hidden.git"
echo seed > README.md && git add -A && git commit -qm seed && git push -q -u origin main \
  || fail "hidden seed"
git remote set-head origin main >/dev/null
run_fr out settings init --stealth "$track@main"
require_exit 0 "$out"
run_fr out isolation up --branch feat/h --stealth "$track@main"
require_exit 0 "$out"
cd "$HOME/.cache/fr/worktrees/hidden/feat__h" || fail "stealth workspace: $out"
run_fr out run start solo --branch feat/h
require_exit 0 "$out"
cd "$hidden" || fail "hidden"
ready_json
require_exit 0 "$READY"
[ "$(field "$READY" "d['runs'][0]['placement'] + ' ' + d['runs'][0]['elsewhere']['reason']")" \
  = "stealth a stealth run starts only on the host that has its workspace" ] \
  || fail "a stealth run starts only here: $READY"
echo 'ok: ready-tickets'
