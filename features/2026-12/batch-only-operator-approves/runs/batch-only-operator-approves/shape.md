## Who approves a merge

In a repo whose `.fr/triage.yaml` lists `approvers:`, every pass of the driver, the merge queue and the board asks one verdict.

```text
approved(pr):
  approved-fr is on the PR?                 no  → not approved yet; the driver adds it to a preapproved PR
  who added it?                             a read that fails → unknown, nothing ends
  added by a listed login                   → approved at the head it was added on
  else a listed login's preapproved-fr
       and the driver's live record         → approved at the recorded head
  otherwise                                 → not approved, and the board says why
no approvers: list                          → as before: a login with write access
```

## Which pass label passes a gate

```mermaid
sequenceDiagram
  participant S as fr gate pass
  participant F as forge
  participant R as every reader of the gate
  S->>F: hold label back, if a pass on the PR does not count
  S->>F: fr:gate-pass comment
  S->>F: swap the hold for the pass label
  R->>F: labels, label events, comments
  R->>R: counts only with a comment for this gate, else the gate is held
```

## Where it lives

```diff
  packages/fr/src/fr/
    triage/label_trust.py          # who added a label, and does that login count
    triage/approval.py             # the one verdict on a PR's approval
+   triage/approval_labels.py      # makes the operator's labels; drops an ended one from the facts
    triage/collect.py              # reads PRs; says which pass labels count
    triage/ops_pre_pass.py         # does this pass label count
    ops/order.py                   # what still holds an earlier landed PR
  scripts/release_forge.py         # the release checker's own copy of the pass rule
  packages/fr-harness-core/src/
+   approval.ts                    # the shell guard for OpenCode and omp
  plugins/super-fr/hooks/
+   lib/fr-approval-command.sh     # which commands are the operator's, who is on a run
+   fr-approval-guard.sh           # Claude Code
+   hermes/fr-approval-guard.sh    # Hermes
```

## What a session's shell refuses

```text
guard(command, session):
  session works on no run               → run it, so an orchestrator can merge when asked
  merges a PR, or marks one ready       → refuse, and name the way out
  adds approved-fr, preapproved-fr
    or a gate's pass label              → refuse
  removes a gate's hold                 → refuse
  anything else, or not readable        → run it
```
