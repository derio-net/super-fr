#!/usr/bin/env bash
# Rows omp-subagent-dispatch, omp-session-store-evidence and omp-usage-and-bindings (spec
# 2026-12-15-omp-harness R12, R14-R16): the installed candidate, over omp 19.6.1's CAPTURED
# session files (tests/fixtures/omp/sessions/) laid out in a fake HOME's sessions directory:
#
# 1. `fr run dispatch-model` returns the model the run's one open attempt is bound to;
# 2. `fr usage report` shows the captured session's dollars, and a session file fr cannot
#    read is `unavailable` and reads as unverified evidence;
# 3. `fr models set --harness omp` accepts a provider/id binding and refuses `opus` by name.
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
. "$here/_common.sh"
scenario_require_fresh_repo
captures="$here/../fixtures/omp/sessions"
[ -r "$captures/main.jsonl" ] || fail "no captured omp session at $captures"

world="$(mktemp -d)"
trap 'rm -rf "$world"' EXIT
export HOME="$world/home" XDG_CONFIG_HOME="$world/home/.config" FR_USAGE_CACHE="$world/cache" \
  FR_MODELS_CACHE_DIR="$world/models-cache" FR_OMP_SESSIONS_DIR="$world/sessions"
mkdir -p "$HOME"
py="$(candidate_python)"
main_id=01a2787a-7b4f-7057-9ca5-e87b17fd9fe3
sub_id=01a2787a-9303-7721-ae0c-16233cd2f2bf
stem="2026-12-15T06-53-42-607Z_$main_id"

# The capture redacted host paths: re-point the subagent header at the laid-out parent.
lay_out() { # <sessions dir>
  mkdir -p "$1/--fixture--/$stem"
  cp "$captures/main.jsonl" "$1/--fixture--/$stem.jsonl"
  "$py" -I - "$captures/subagent.jsonl" "$1/--fixture--/$stem/NecessaryRattlesnake.jsonl" \
    "$1/--fixture--/$stem.jsonl" <<'PY'
import json, sys
src, dst, parent = sys.argv[1:4]
rows = [json.loads(l) for l in open(src) if l.strip()]
for r in rows:
    if r.get("type") == "session":
        r["parentSession"] = parent
open(dst, "w").write("".join(json.dumps(r) + "\n" for r in rows))
PY
}
lay_out "$FR_OMP_SESSIONS_DIR"

# --- 1. dispatch-model ---------------------------------------------------------------
git checkout -q -b scen && git commit -q --allow-empty -m seed
"$py" -I - <<'PY' || fail "could not write the cursor"
from pathlib import Path
from fr.run.model import RunState, current_run_schema_version, save_run_state
now = "2026-12-15T10:00:00+00:00"
state = RunState.model_validate({
    "schema_version": current_run_schema_version(), "run": "scen-run", "workflow": "fr-goal@1",
    "branch": "scen", "started": now, "cursor": "implement",
    "steps": {"implement": {"state": "running", "units": {"phase/1": {"state": "running",
        "attempts": [{"dispatched": now, "agent_type": "fr-phase-executor-hard",
                      "tier": "hard", "bound": "anthropic/x"}]}}}},
})
save_run_state(Path.cwd(), state)
PY
run_fr out run dispatch-model --agent fr-phase-executor --json
require_exit 0 "$out"
expect_grep '"model": "anthropic/x"' "$out" "the open attempt's bound model"
run_fr out run dispatch-model --agent fr-spec-reviewer --json
require_exit 0 "$out"
expect_grep '"model": null' "$out" "another agent has no dispatch record"

# --- 2. usage and unverified evidence -------------------------------------------------
run_fr out usage collect --harness omp --session "$main_id"
require_exit 0 "$out"
run_fr out usage report --harness omp --session "$main_id" --format table
require_exit 0 "$out"
expect_grep 'claude-haiku-4-5' "$out" "the captured session's model is reported"
expect_grep '\$0\.0[0-9]+' "$out" "the captured session's dollars are reported"

broken="$world/broken"
mkdir -p "$broken/--fixture--"
printf 'not a session\n' > "$broken/--fixture--/2026-12-15T00-00-00-000Z_$main_id.jsonl"
FR_OMP_SESSIONS_DIR="$broken" FR_USAGE_CACHE="$world/cache2" run_fr out usage collect --harness omp --session "$main_id"
require_exit 0 "$out"
grep -Eq '"unavailable": "[^"]' "$world/cache2/omp/$main_id.json" || fail "an unreadable file is unavailable"

verdict="$(FR_HARNESS=omp PI_SESSION_ID="$main_id" FR_OMP_SESSIONS_DIR="$broken" "$py" -I -c '
from os import environ
from pathlib import Path
from fr.run.telemetry import operator_answered_since
# R2: a store other than the harness store is passed as an argument, not by the variable.
print(operator_answered_since(environ, "2026-12-15T06:50:00+00:00",
                              store=Path(environ["FR_OMP_SESSIONS_DIR"])))')"
[ "$verdict" = "None" ] || fail "an unreadable store must read unverified, got $verdict"
verdict="$(FR_HARNESS=omp PI_SESSION_ID="$main_id" "$py" -I -c '
from os import environ
from pathlib import Path
from fr.run.telemetry import operator_answered_since
# R2: a store other than the harness store is passed as an argument, not by the variable.
print(operator_answered_since(environ, "2026-12-15T06:50:00+00:00",
                              store=Path(environ["FR_OMP_SESSIONS_DIR"])))')"
[ "$verdict" = "True" ] || fail "the captured operator message must read as an answer, got $verdict"

# --- 3. bindings ------------------------------------------------------------------------
run_fr out models set --harness omp --tier hard --model anthropic/x --no-probe
require_exit 0 "$out"
expect_grep 'anthropic/x' "$out" "an omp provider/id binding is accepted"
run_fr out models set --harness omp --tier hard --model opus --no-probe
require_exit 2 "$out"
expect_grep "'opus'" "$out" "a bare model name is refused by name"

echo "ok: omp-readers"
