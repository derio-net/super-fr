#!/usr/bin/env bash
# One invocation and one independent operator observation per disposable client.
set -eu
if ! { exec 3<>/dev/tty; } 2>/dev/null || ! [ -t 3 ]; then
  echo 'Operator and real client required. No verdict; walk still owed.' >&2
  exit 3
fi
cat >&3 <<'WALK'
Use the installed candidate on ONE disposable client before merge. Repeat in
separate walks for Claude Code, OpenCode, Hermes and omp. Do not use a product
repo. Keep one separate redacted observation file per client. Record observable
results, not prompts, credentials, transcript contents or host paths.
Which client are you observing now? Type claude-code, opencode, hermes or omp:
WALK
IFS= read -r client <&3
case "$client" in claude-code|opencode|hermes|omp) ;; *) echo 'Unknown client' >&2; exit 2 ;; esac
cat >&3 <<'WALK'
In a disposable repo select a trusted schema-2 goal workflow with a coordinator
(e.g. architect, reason: keep one vocabulary across spec and plan). Use a small
design with an operator decision. Invoke standalone fr-brainstorming for a
reviewed design, not implementation. Observe all of the following live:
1. The driver opens the gate before questions, uses the declared skills in order
   and dispatches the named reviewer as a fresh child in this same workspace.
   Compare branch, workspace and ticket at dispatch and return. No second checkout.
2. The reviewer is not the author. Receive its actual findings and verify the
   review entry, dispositions and reviewer identity; note any unobservable gates.
3. The run deliberately pauses after spec-review, before planning. Ordinary
   advance does not start planning. Record the attempt and next action.
4. End that session. In a fresh session bind this workspace and use pickup --run
   and run status --json. Compare the ticket history, role and reason, result,
   logical references, open decisions and next action. Continue explicitly to
   plan with a stop. Neither the questions nor the review nor any command repeats.
Check the new stop. Save redacted observations for this client alone. Enter the
path to that nonempty file (do not enter its contents):
WALK
IFS= read -r file <&3
[ -f "$file" ] && [ -s "$file" ] || { echo 'No observations; walk still owed.' >&2; exit 2; }
printf 'Observed every check on %s? Type PASS or FAIL: ' "$client" >&3
IFS= read -r verdict <&3
[ "$verdict" = PASS ] || { echo "$client: failed or incomplete" >&2; exit 1; }
printf '%s: operator observed PASS; record this walk separately.\n' "$client"
