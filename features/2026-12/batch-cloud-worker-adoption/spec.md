---
fr_schema: 4
---
# A Cloud worker adopts its own checkout, with a signed grant

A Claude Code Cloud session that starts on its batch branch has that branch checked out in its
only checkout. `fr isolation up --branch <that branch>` then asks git for a second checkout of
the same branch, git refuses, and the worker stops before its run starts (#2289).

The checkout is disposable and belongs to one worker, so a second product worktree adds nothing.
But fr must not take a worker's word for that: a marker, a Cloud variable or a container file
proves neither that the checkout is the worker's alone nor that anybody allowed the edits. This
feature lets the operator say so, with a **grant**: a short signed statement that names one
session and one checkout. fr checks the signature against keys that only a reviewed change can
alter, and then uses the checkout in place.

A grant is authority, not confinement. A process that controls the machine can go around every
fr guard, with or without a grant. What a grant stops is a session that would silently work in a
checkout nobody gave it.

Terms: the **worker** is the Cloud session that does a batch. The **operator** is the person who
started it. A **signer** is a name with a public key that this repo accepts grants from.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A grant states the role `worker`, a grant id, the Cloud session id, the repo (`owner/name`), the absolute path of the checkout, a commit (the assigned revision), the branch, and the times it was issued and expires. It is signed as one text with an SSH key. A grant with a missing, unknown or malformed field, or another role, is refused. |
| R2 | Signers are listed in `.fr/worker-signers` in the repo's configuration space, in OpenSSH's allowed-signers format, one line for each signer, limited to the namespace `fr-worker-grant`. Adopting a checkout reads the list at the freshly fetched tip of `fr-config`, and only while the forge enforces the pull-request rule on that branch. The rule and the branch's tip are read from github.com for the grant's repo, and the fetched tip must be that tip. Grants work for a GitHub repo under the quiet placement only; under `repo`, stealth or another forge they are refused with the reason. |
| R3 | A grant lasts 24 hours unless the operator names another length, and never more than 72 hours. The signing command refuses a longer one and so does every check. An expired grant gives no authority; a new grant for the same checkout restores it and no work is lost. One grant cannot be revoked alone: it ends at its expiry, or when its signer is taken off the list, which ends all grants of that signer. |
| R4 | `fr isolation grant request`, run in the worker, prints what a grant would name: session, repo, checkout, HEAD commit and branch. It gives no authority. It refuses outside a Cloud session, on a detached HEAD and in a linked worktree. |
| R5 | `fr isolation grant sign`, run by the operator on their own machine from a clone of the repo, signs a request. The operator names the session and the branch they launched, and the command refuses a request that differs, a request for another repo than the clone's, and a commit that no branch on the origin contains. It shows every field and signs only after a confirmation typed at the terminal; with no terminal it refuses, so an agent cannot sign. It prints one line to paste into the worker. |
| R6 | `fr isolation up --branch <branch> --grant <grant>` checks the grant and then records the primary checkout, in place, as the workspace of that branch and binds the session. It makes no second product worktree, and it never resets, switches or creates a branch. The quiet placement's `fr` and `fr-config` worktrees stay separate, as today. |
| R7 | A grant holds only while all of these are true: the signature is from a listed signer; the time is inside its life; the current Cloud session, the origin's repo, the checkout path and the checked-out branch are the ones it names; the checkout is the primary one; and HEAD is the assigned revision or descends from it. When one is false, the refusal names it. |
| R8 | `fr isolation up`, `fr run start`, fr's own workspace check, the Claude Code edit guard and the Claude Code shell guard reach the same answer for the same checkout. In a granted workspace, native edits, shell commands, `fr isolation exec` and the phase agents work in the checkout. **Drift** means that the checked-out branch is not the grant's, or that HEAD does not descend from the assigned revision. It is treated as in a worktree workspace: `up`, edits and fr's workspace check refuse, and the shell stays open so that the worker can switch back. Everything else in R7 closes the shell too. |
| R9 | These get no write authority: an ordinary base clone, a driver or any other session without a grant, a marker or grant copied to another checkout, repo or session, an expired grant, a grant from an unlisted signer, and a marker without a valid grant, whatever Cloud variable or container file is present. |
| R10 | While a checkout is adopted, `fr isolation up` for another branch is refused, and the checkout stays on its branch. |
| R11 | OpenCode, omp and Hermes refuse a granted checkout. Tests hold each of the three to that. |
| R12 | A resumed worker continues. The same session in the same machine needs nothing while its grant holds. When the machine was rebuilt and the marker is gone, the same grant adopts the new checkout if it has the same path. A new session needs a new grant. |
| R13 | `fr isolation down` on an adopted checkout removes fr's record and marker and leaves the checkout, its branch and its files. `restart`, `stop`, `rebuild`, `status --stats`, `status --push-check` and `verify-merge` are refused with the reason, `gc` reports the checkout and never removes it, and `status` shows the mode, the signer and the expiry, or why the grant does not hold. |
| R14 | In a Cloud session with no grant, when the branch is checked out in the primary checkout, `fr isolation up` and `fr run start` refuse before they ask git, say that a grant is needed, and print the request. A worker's brief tells it to end its turn blocked with that text. |
| R15 | The worker's brief runs its checks before isolation in a form the shell guard already allows (`cd /tmp && fr cloud doctor --repo <checkout>`, and the setup script from `/tmp`). With `--repo` the doctor checks that repo, so no check is lost. The shell guard allows no new command. |
| R16 | Existing modes keep their behaviour: devcontainer, host worktree, and external adoption with its marker and container evidence. |
| R17 | Another signer, for example the future Router of epic S4, is added by one reviewed line in `.fr/worker-signers`. Nothing in this change signs without a person, starts a session or runs a standing service. |
| R18 | The operator documentation explains how to list a signer, how to authorize a worker, what a grant does not protect against, renewal, how a grant ends, and the operations that are refused. The page is `docs/cloud-setup.md`; `docs/explainers/fr-isolation.md` and the isolation rule name the new mode. |

## Design

### The grant (R1, R3, R7)

`fr/isolation/grant.py` (new) holds the values and the checks. It imports no `typer`, no console
and no command module.

- `Request`: `session`, `repo`, `checkout`, `revision`, `branch`.
- `Grant`: a request plus `v: 1`, `role: worker`, `id`, `issued` and `expires` (epoch seconds).
  Its signed text is one JSON object with sorted keys and no spaces, without a final newline. A
  check always verifies the text as received and never a text it built again.
- `SignedGrant`: the signed text, the signer's name and the armored SSH signature. On the command
  line it is one word, `fr-worker-grant:` plus base64. In the marker the three parts are plain
  JSON strings, so that the shell guard needs no decoder.
- `problem(signed, facts, signers, now) -> str | None`: the one Python answer to R7. `facts` is
  what git and the environment say about the checkout, so the function is pure apart from the
  `ssh-keygen` call. It answers in two parts, authority and drift, because the shell guard needs
  only the first (R8).

`ssh-keygen -Y verify` checks the signature, with the namespace `fr-worker-grant`. A signature
made for anything else, such as a git commit, is therefore no grant. No Python package is added.
A machine without `ssh-keygen` refuses; `fr/data/cloud-setup.sh` installs `openssh-client` when it
is absent.

The session id is `CLAUDE_CODE_REMOTE_SESSION_ID`, read only when `CLAUDE_CODE_REMOTE=true`.
Claude writes the same id with the prefix `cse_` or `session_`, so both prefixes are dropped before
a comparison. The repo is the last two segments of the origin's path, without `.git`, in lower
case, because a Cloud origin may go through a local proxy (`fr.triage.gitseam.repo_of_url` reads
it that way today).

### Who may sign (R2, R17)

`.fr/worker-signers` holds lines of one shape:

```text
operator namespaces="fr-worker-grant" ssh-ed25519 AAAA…
```

`fr/isolation/grant_signers.py` (new) reads it. It finds the repo from the origin: a github.com
URL (`fr.config.trust.origin`), or, in a Cloud session only, a loopback URL whose path ends in
`owner/name`, which is the form a Cloud git proxy may give. No measurement of that form exists
yet, so the walk records it, and the scenarios cover both. `fr.config.protection.fetch_tip` and
`require_protected` take the repo from the whole URL path and would ask about the wrong repo behind
a proxy. The new module therefore fetches `fr-config` itself, asks `branch_protection` with
`trust.GithubRules`, which reads github.com alone, and compares the fetched commit with the commit
github.com reports for the branch. A proxy or an origin that serves something else is thus refused.
An owner snapshot (`trust.snapshot`) does not count, because it is not a rule that the forge
enforces. A line of any other shape, a wildcard name or a second line with the same name refuses
the whole file. The guards read the last fetched
`refs/remotes/origin/fr-config:.fr/worker-signers`, as they read the quiet switch today, so they
make no network call; a signer who is removed stops counting at the next fetch.

### The commands (R4, R5, R14)

`commands/isolation_grant_cmd.py` (new) adds `fr isolation grant request` and
`fr isolation grant sign`. `sign` takes `--request`, `--key`, `--session`, `--branch`, and
optionally `--signer` (default `operator`) and `--hours` (default 24). It reads the confirmation
from the terminal device, as `fr ops apply` does. It fetches the origin before it looks for the
commit.

The session id exists only after the session starts, so the order is: the worker starts, stops
blocked with its request, the operator signs, and pastes the line into the worker's session.

### Adoption (R6, R10, R12, R13)

`fr/isolation/granted.py` (new) holds `GrantedTarget`, a sibling of `ExternalTarget` behind the
same `Target` protocol. The marker is `mode: granted` with the `grant` object beside the existing
keys, and the state record's `target` is `granted`. Its `profile` is `external`: when an older fr
drops `target`, `recorded_mode` then answers `external`, and that route refuses a marker of another
mode, so the checkout never reaches a target that removes worktrees. An fr that does not know the
mode refuses it, which is the safe side.

`up` selects it when `--grant` is given, or when the toplevel's marker says `granted`, whether or
not that marker still holds. An adopted checkout can therefore never fall through to another mode.
Before it writes anything `up` checks R7 against the fetched signers. When the assigned revision
is missing because the clone is shallow, it deepens the clone's history once. `routing.py`,
`marker.marker_mode_holds` and `marker.valid_workspace` learn the mode and all ask
`grant.problem`. `gc.py` skips a `granted` record where it skips an `external` one, and the
refusals of R13 test the mode and not the class `ExternalTarget`. A usage file records a granted checkout as `external`: that file's
vocabulary is closed, and in both cases somebody else owns the checkout.

### The guards (R8, R9, R11)

`_fr_marker_valid` in `hooks/lib/fr-isolation-decision.sh` gets a `granted` case that checks R7
with git, `ssh-keygen` and the JSON reader it already has. Both programs are found through the
library's own resolver, never by bare name. Hermes loads the same library, so the case is off
unless the entry script turned it on after loading: the two Claude Code guards do, Hermes does
not, and an environment variable cannot. The `granted` case leaves drift out, as the `worktree` case
does; `fr_isolation_drift_reason` learns the mode and judges it for the edit guard. The guards run
offline: they check the grant at each edit, and at each shell command while a pipeline is active.

`packages/fr-harness-core` already refuses a mode it does not know. It stays so, and tests in
`marker.test.ts` and `guard-verdicts.test.ts` hold it.

The existing shared table, `tests/fixtures/isolation-decision-cases.json`, gets a `granted` section.
It drives the Python check, the shell library and `marker.ts`, so that the three cannot drift apart.

### The worker's brief (R14, R15)

`_cloud_preflight` in `fr/triage/batch_dispatch.py` changes two steps. The doctor and the setup
script run from `/tmp`, which the shell guard allows during a pipeline. `fr cloud doctor` gets
`--repo` for that; without it the `agents` and `merge_method` checks would pass unread. The isolation step says
what to do when `up` asks for a grant: end the turn blocked, with the request as `needs_action`.
Nothing here depends on how the session was started.

## Design shape

```diff
  packages/fr/src/fr/
    isolation/
+     grant.py               # request, grant, signed text, the R7 check
+     grant_signers.py       # reads .fr/worker-signers from the protected tip
+     granted.py             # GrantedTarget: adopt in place, never own the checkout
      marker.py              # mode_holds and valid_workspace: one more mode
      routing.py             # a recorded granted workspace goes to GrantedTarget
      types.py               # IsolationMode
      gc.py                  # reports a granted checkout, never removes it
    usage/capture.py         # a granted checkout is recorded as external
    commands/
+     isolation_grant_cmd.py # grant request, grant sign
      isolation_cmd.py       # up --grant, the refusal that prints a request, R13
      cloud_cmd.py           # doctor --repo
    triage/batch_dispatch.py # the worker's brief
    data/cloud-setup.sh      # openssh-client
  plugins/super-fr/hooks/
    lib/fr-isolation-decision.sh  # granted case, off unless the entry script allows it
    fr-isolation-required.sh      # allows it
    fr-isolation-guard.sh         # allows it
  plugins/super-fr/rules/fr-isolation-required.md  # the mode; its two copies follow
  docs/cloud-setup.md                              # the operator page
  docs/explainers/fr-isolation.md                  # the mode
```

```mermaid
sequenceDiagram
  participant O as operator
  participant W as Cloud worker
  participant C as fr-config
  O->>W: start the session on the batch branch
  W->>W: fr isolation up --branch b
  W-->>O: blocked, with the request
  O->>O: fr isolation grant sign (confirm at the terminal)
  O->>W: paste the grant
  W->>C: fetch the signers, check the branch rule
  W->>W: fr isolation up --branch b --grant g
```

## Out of scope

- Starting, resuming or stopping Cloud sessions, and signing without a person.
- Grants under `repo` or stealth, and in a harness other than Claude Code.
- Any change to who may merge, release or drive.

## Verification

strategy: candidate
gate: security
- cloud-grant-live-walk: prerelease — only a real disposable Cloud session shows the session id in the hooks, the origin the proxy gives and a rebuilt machine; the operator starts it, before merge, from a pre-release of this branch.

The gate is recorded because this change creates write authority; it does not hold the close-out.
The scenarios for the other rows run on the built candidate with a test key and a local origin,
and with the real guard scripts. The operator's walk goes through draft delivery on a disposable
repository: a fresh worker, a resumed worker, the push destination, and no edit to the base or to
another checkout. It needs the operator's public key in that repository's `.fr/worker-signers`
first.

## Test Plan

Nothing to walk: the supervised Cloud walk runs before the merge, on a pre-release.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption | `derio-net/super-fr` | `2026-12-batch-cloud-worker-adoption--batch-cloud-worker-adoption` | — |
