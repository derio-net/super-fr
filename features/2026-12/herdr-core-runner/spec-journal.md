<!-- fr:journal-schema=5 -->
# Journal: 2026-12-herdr-core-runner

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-16T09:50:50+00:00 input=true -->
### brief · discovery · The operator's brief, verbatim, and issue

Goal as typed (/fr-goal):

Support herdr-core (hc) as a batch session runner: derio-net/super-fr#2049 (read it with fr triage issue show derio-net/super-fr#2049). Part of #1934; put a closing keyword only on #2049.

Context:
- The operator runs herdr-core (hc, $HC_TERMINAL_ID) as the session host. The classic herdr server isn't running, so fr-herdr cannot dispatch, restart, replace or recover a batch here.
- The bridge audit rule applies: read fr_dispatch.*, fr_herdr.*, fr_cncd.* and fr_claude_cloud.* end to end before brainstorming (AGENTS.md).
- Run `hc --skill` to learn hc's model. You are running inside herdr-core, so experiments must use terminals you start yourself, and you close them afterwards. Never send to, kill or relabel a terminal you did not start.

Constraints:
- The wave driver and merge queue stay stopped: no fr triage queue add, no fr triage batch drive, and no fr triage batch merge against super-fr's scope.
- No fr ops gate/attest/prove/trust.
- Search only inside the repo and ~/.cache/fr/worktrees/super-fr/.
- Ask your question round through your question tool, so the operator answers it.

Report to t8 with hc send:
- when the question round is waiting for the operator;
- when the draft PR is open.
Never mark it ready and never merge it.

Issue #2049, "Support herdr-core (hc) as a batch session runner" (Part of #1934):

## Problem
The `herdr` runner (`packages/fr-herdr`, entry point `fr.runners: herdr`) drives the original herdr terminal multiplexer. It goes through one subprocess seam, `fr_herdr/_herdr.py` (`_run_herdr`: `herdr workspace|tab|pane|agent …`, JSON replies), plus the `HERDR_ENV`, `HERDR_PANE_ID`, `HERDR_WORKSPACE_ID` and `HERDR_SOCKET_PATH` environment variables. Batch dispatch, `restart-idle`, `batch replace` and `--recover` all depend on it.
The operator now runs herdr-core (CLI `hc`, `$HC_TERMINAL_ID`) as the session host instead. It has a different model: terminals with addresses (`t8`), a parent/child tree, `hc run --bg --name … --cwd …`, `hc send`, `hc wait`, `hc read`, `hc kill`, and `where` labels that place a terminal in a Herdr space and tab. Under herdr-core: the classic herdr server is not running (`herdr workspace list` gives `server_not_running`); `HERDR_ENV` is unset.
So fr cannot dispatch, restart, replace or recover a batch session on this host. #2041's `herdr-omp-live` walk found this.

## Ask
Support herdr-core as a runner backend for `unit="run"` batch work, alongside classic herdr: dispatch: start the harness in a new terminal on the batch's model, and submit the brief; identity and liveness: which terminal holds which item, and whether its agent is idle, working or blocked; restart and model replacement, including omp's draft handling; recovery after a lost terminal.
It must not break the classic `herdr` runner.

## Constraints
- The bridge audit rule applies. Read `fr_dispatch.*`, `fr_herdr.*`, `fr_cncd.*` and `fr_claude_cloud.*` end to end before designing (see AGENTS.md).
- `fr_dispatch.testing`'s run-unit contract is the bar a new backend passes.
- `fr` never imports a runner package, and a runner never imports `fr.triage` (`tests/unit/test_import_direction.py`).
- Decide whether this is a second runner (`fr.runners: herdr-core`) or a backend switch inside `fr-herdr`. The design decides, not this issue.

## Out of scope
- The two omp extension defects that #2041's walk also found. They have their own fix PR.

<!-- fr:journal kind=decision scope=spec id=d-runner-shape created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-runner-shape · decision · A second runner, herdr-core, in the fr-herdr package

Operator (Round 1, question 1): a second entry point `herdr-core` in fr-herdr with a host seam under the shared harness and descriptor code, over a new package or a backend switch inside `herdr`. Recorded runner names keep each handle's host unambiguous.

<!-- fr:journal kind=decision scope=spec id=d-draft-safety created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-draft-safety · decision · Every hc restart or replacement needs an explicit discard-drafts acknowledgement

Operator (Round 1, question 2): always need the flag. The driver's automatic idle restart never touches an hc session; an operator restart or replace refuses without the acknowledgement. Chosen over proving an empty box from hc's reports, and over trusting idle status.

<!-- fr:journal kind=decision scope=spec id=d-harness-depth created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-harness-depth · decision · Full lifecycle for Claude, OpenCode and omp under hc

Operator (Round 1, question 3): all three harnesses get dispatch, status, message, close, adopt, restart, replace and recover. OpenCode readiness is re-grounded on hc's status reports plus a plain-text screen check measured in phase 1.

<!-- fr:journal kind=decision scope=spec id=d-cross-host created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-cross-host · decision · --recover may move a stranded herdr batch onto herdr-core

Operator (Round 1, question 4): yes, via `--recover --to herdr-core` only; in-place replacement never changes runner.

<!-- fr:journal kind=decision scope=spec id=d-placement created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-placement · decision · where label is the batch's group space and the run segment as tab

Operator (Round 1, question 5): space = the batch's group, else the driver terminal's own space; tab = the batch's run segment. fr keeps its own fr_item label for identity.

<!-- fr:journal kind=decision scope=spec id=d-verification created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-verification · decision · candidate strategy plus a client-live herdr-core-live walk before merge

Operator (Round 1, question 6): candidate scenarios with a stub hc, one client-live row walked by the operator on a real hc before merge; no post-merge gate holds the close-out.

<!-- fr:journal kind=decision scope=spec id=d-shell-hosted created=2026-12-16T09:50:50+00:00 decided_by=operator -->
### d-shell-hosted · decision · Batch terminals host the harness in a login shell (author's call)

Author's call, recorded in the spec's Approaches: the harness runs inside the terminal's login shell so restart and replacement keep the address, and 'back at the shell' is foreground.pid == the terminal's pid. Phase 1 measures that a shell-hosted harness still reports status to hc; if not, the run stops as a spec defect.

<!-- fr:journal kind=lens scope=spec id=lens-errors-1 created=2026-12-16T09:50:50+00:00 lens=errors step=brainstorm -->
### lens-errors-1 · lens · Every hc call can fail mid-sequence; checkpoints and cleanup must leave no labelled terminal or half-written descriptor behind
