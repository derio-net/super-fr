How a worker gets authority over its own checkout, and what each later check reads.

```mermaid
sequenceDiagram
  participant O as operator
  participant W as Cloud worker
  participant G as github.com fr-config
  participant H as Claude Code guards
  W->>W: fr isolation up --branch b
  W-->>O: refused, prints a request, turn ends blocked
  O->>O: fr isolation grant sign (confirm at the terminal)
  O->>W: paste the grant
  W->>G: up --grant: fetch the signers, check the branch rule and the tip
  W->>W: record the tip in refs/fr/worker-signers, then the marker
  H->>H: each edit and shell command: check the grant offline
```

What decides, offline. Python and the shell each implement it; one case table holds them together.

```text
grant holds:
  signer line is in refs/fr/worker-signers AND in refs/remotes/origin/fr-config
  signature, life, session, repo, checkout path, primary checkout, marker's branch
  the check itself printed its final answer        # a dead step refuses
drift (other branch, HEAD not descending):  edits refused, shell open
```

Where it lives.

```diff
  packages/fr/src/fr/
    isolation/
+     grant.py                # request, grant, signed text, the offline facts
+     grant_signers.py        # the signer list: verified read and offline read
+     granted.py              # GrantedTarget: adopt in place, never own the checkout
      marker.py, routing.py, gc.py, types.py, external.py  # know the mode
    commands/
+     isolation_grant_cmd.py  # grant request, grant sign
      isolation_cmd.py        # up --grant
      cloud_cmd.py            # doctor --repo
    run/workspace.py          # fr run start asks the grant too
+   triage/batch_cloud_brief.py  # the Cloud worker's first step
  plugins/super-fr/hooks/
    lib/fr-isolation-decision.sh  # the grant check, off until a script enables it
    fr-isolation-required.sh, fr-isolation-guard.sh, fr-approval-guard.sh  # enable it
    hermes/                       # keeps it off
```
