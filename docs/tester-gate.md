---
title: "fr tester gate: walk a merged run's tester steps"
tldr: |
  After a run merges, its Tester gate holds the release until someone walks the tester steps.
  fr tester gate asks you each step, records your answer, passes the gate and closes the run out
  (under the repo placement, it archives the run). For a fix with no plan it ends at the gate.
  Probes can show you evidence, but you decide every answer.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/tester/**
  - packages/fr/src/fr/commands/tester_cmd.py
  - packages/fr/src/fr/gates.py
---

# `fr tester gate`: walk a merged run's tester steps

A merged run can still owe work. Its spec may name Test Plan steps that only a tester can
do, after the merge. The merged PR then carries a `gate:tester` label. While that label has
no `gate:tester-passed` beside it, the Tester gate is held, and the final release waits.
[Exit gates](explainers/fr-exit-gates.md) explains why.

A `gate:tester-passed` label counts only with the `fr:gate-pass` comment that `fr tester gate`
or `fr gate pass` writes beside it, by a login with write access. A label swapped in by hand has
no such comment, so the gate still holds, also when `gate:tester` is gone. `fr tester gate` then
walks what is not recorded yet and passes the gate. Its pass puts `gate:tester` back first, then comments and adds
`gate:tester-passed` again, so the pass counts. [What a pass label
needs](explainers/fr-exit-gates.md#what-a-pass-label-needs) has the whole rule.

`fr tester gate --run <id>` is the command that walks those steps. It runs on your
machine, at your terminal, from a checkout that holds the run. It is the counterpart of
`fr ops gate`, which walks the DevOps stage (see [the DevOps gate](explainers/fr-devops-gate.md)).

Most of this page is about a run that has a plan. A fix with no plan (a **planless fix**) has a
shorter walk, before and after its merge. "How do you run it?" and "What are the stages?" say
what is different for it. The sections about probes, trust, hand-offs, records and resets do not
apply to it.

<!-- site:illustration testtrack -->

## How do you run it?

For a planless fix, during the `deliver` attempt and before opening a PR,
run `fr tester gate --run <id> --phase pre-merge` in the fix workspace.
A preview needs no terminal. Use `--yes` at a human terminal to record each
answer and confirm it separately. Give evidence for `ran`, or a reason
for `na` (not applicable), `fail` or `owed`. Only `ran` and a confirmed
`na` count. Delivery checks the latest answers against the committed fix,
reviewed declaration and this host's receipt. Reconfirm on another host.
Pre-merge checks alone do not create a post-merge tester label.
The answers are recorded together at the end. An answer in any other form, `stop` included,
ends the pre-merge walk with exit 2, and none of its answers are recorded.

After a planless fix merges, `fr tester gate --run <id>` walks the post-merge tester steps
its reviewed `followup` declares, one instance (`tester` or `tester@<env>`) at a time. Each
answer is recorded in the `after-merge/` part of the run's debug journal. It is bound to the
run, the instance, the step, the merged head and the digest of the reviewed obligations. After a
human confirms an answer at the terminal, fr also writes a private receipt on this host,
outside the checkout. `fr gate pass` passes a planless tester instance only when each `ran`
or `na` answer has its receipt on this host. A journal entry alone passes nothing, and a step
recorded on another host is walked again here. When a step has no recorded outcome,
`fr gate pass` names `fr tester gate --run <id> --yes`, the walk that records it. When the
run still owes an ops-post instance that comes first in the gate order, the walk stops. It
names `fr ops apply <op> --run <id> --yes` and the `fr gate pass` of that instance, because a
fix with no plan has no DevOps stage. Under `repo` the record is committed in the
checkout, so `--yes` refuses on the default branch: run it in a workspace of its own
(`fr isolation up --branch chore/archive-<id>`).

Start with a preview. It changes nothing:

```bash
fr tester gate --run 2026-11-11-add-webhook-limiter
```

The preview lists the gate instances on the PR, the next tester instance and each of its
steps. It also says what `--yes` would do. For a planless fix it shows only the next tester
instance and its steps. It refuses while an ops-post instance that comes first is owed. When
the preview looks right, act:

```bash
fr tester gate --run 2026-11-11-add-webhook-limiter --yes
```

The command refuses to run without a terminal, so an agent cannot run it for you. It
refuses a PR that is not merged. Under the quiet and stealth placements, it finds the run in
the feature's artifact space. For a stealth run, name the tracking repo with
`--stealth <repo>@<branch>`.

### Under quiet and stealth

This section is about a run that has a plan; for a planless fix, see "What are the stages?".
The walker records its evidence on the artifact branch, not on a product branch. Its
workspace can be a devcontainer or a host worktree under quiet. In both, it reads the `fr`
worktree at its host path, which a devcontainer mounts. Under stealth, it must be a host
worktree (`FR_ISOLATION_TARGET=worktree`) or an external workspace. The fr worktree lock does
not stop a host process across the boundary of a container's virtual machine. The lock files
of git still guard each git operation. It records
the artifact pin before it reads evidence, as DevOps stage 1 does (on the ops branch, stage 1
records it). Evidence that the pin holds counts for nothing in the walk. On the ops branch,
record a missing pin with `fr tester gate --run <id> --artifact-pin <sha>`. A run with no
ops-post gate records its pin when the walk starts with nothing recorded, and it does not take
`--artifact-pin`. If such a walk started before the pin existed, remove the walk's host state
that the refusal names, then run `fr tester gate --run <id> --yes` again. The artifact branch has no author
separation: the pin does not stop a writer of that branch who forges a stage ledger entry.
The walk starts only when the files of the feature have no uncommitted changes. It commits
only the journals of the run and the acceptance fragments of the feature, and pushes the
artifact branch. Once the feature has merged, its own files on the artifact branch do not
change. Each outcome and walk that the walk records goes to the `after-merge/` directory of
the feature, beside them. It is pushed at once. The last walker pushes its evidence
first. Then it closes the feature out as `fr closeout feature` does. That is one commit and
one push to the artifact branch, and no housekeeping PR. The close-out can be held, for
example because a Test Plan step has no outcome. Then the walk exits 1. It names each held
step and the command that records it. Run it again once the hold clears.

### What the exit code says

The exit code tells you what happened, under every placement:

| Exit | Meaning |
|---|---|
| 0 | The walk finished, or it handed off to the next walker |
| 1 | The walk stopped before its end. You stopped it, something is still owed, you did not confirm the pass, or a command failed (`fr gate pass` or a record). Under the `repo` placement it also means the archive held, or `fr archive` or the housekeeping PR failed. Under quiet and stealth it also means the close-out was held. A rerun resumes |
| 2 | A refusal. The walk does nothing more. What it recorded before the refusal stays recorded. For example, a refused push or a refused `fr gate pass` comes after the outcomes are recorded |

A PR label set that the forge does not return is a refusal. fr never reads it as no
labels. A forge error is a refusal that names the error.

The walker uses the forge that the checkout declares. On GitLab and Gitea, `--yes` stops
before the first step and names the operations that fr cannot do there yet. On GitLab the
preview of a run that has a plan works.

## What are the stages?

For a planless fix the walk has fewer. It asks each open step, records the answers, and asks
you to confirm `fr gate pass`. It has no probes, no acceptance rows and no artifact pin. It asks
no `git.push` question, opens no housekeeping PR and does not close the feature out. What comes
after it depends on the placement:

- **`repo`**: its records are commits in your checkout, and you land them. After the last gate,
  `fr pickup --branch <branch>` prints how to close out.
- **quiet**: it pushes each record to the artifact branch at once. After the last gate, close
  out with `fr closeout feature --feature <branch>`.
- **stealth**: no post-merge tester instance of a planless fix can pass. Nothing is published
  on the PR that fr could check it against. The pre-merge steps can pass.

For a run that has a plan, the walker takes the next held tester instance and runs seven stages:

| Stage | What happens |
|---|---|
| 1. merged | Runs `fr isolation verify-merge`. The PR's labels pick the instance |
| 2. workspace | Reuses or brings up the run's one evidence branch. Under quiet and stealth, a branch from before the removal of fr's files first takes the files of the default branch |
| 3. trust | Only when a step names a probe: asks for your trust grant |
| 4. steps | Asks each step that has no recorded outcome, and records your answer |
| 5. rows | Asks about each acceptance row of the instance that is not walked yet |
| 6. pass | Shows `fr gate pass --gate <instance>`, asks you to confirm, and runs it |
| 7. publish | Commits, pushes the evidence branch, and, when this is the last instance, opens the housekeeping PR under `repo` or closes the feature out under quiet and stealth |

Under the `repo` placement, when this is the last instance, `fr archive` runs before the push. `fr archive` exits 0 when
it holds the plan, for example over an unticked manual phase. Then the walker pushes the
evidence but opens no housekeeping PR. It lists each `held:` reason and exits with 1. The
instance stays passed but not published. Clear the hold, then run the walker again. The
rerun archives and opens the PR. Under quiet and stealth the last walker closes the feature
out instead (see "Under quiet and stealth" above).

When the repo sets `git.push: ask` or `git.pr: ask`, the walker asks you once. It asks
before its first write whose setting is `ask`, and names the push and, under `repo`, the housekeeping PR. Under
`git.push: ask` that write is its first push of the evidence branch. Under `git.pr: ask`
alone, under the `repo` placement, it is the housekeeping PR, after the walker pushes the
evidence branch. Under quiet and stealth the walker opens no housekeeping PR, so
`git.pr: ask` alone asks nothing: the last walker closes the feature out instead. A declined
question stops the walk before that write.

The walker records each answer of a run that has a plan with `fr closeout outcome`, and each
row walk with `fr acceptance set-status`. (For a planless fix it writes the debug journal
itself, as described above, and neither command can record its steps.) It never counts an outcome or a walk that the merged PR's head
carries. The PR controls its own head, so those records prove nothing.

The wave driver passes a tester gate by itself, and it counts nothing recorded before the
merge either. An outcome or a walk that was there when the PR merged does not pass the gate,
even one you recorded. Walk the gate after the merge. An outcome recorded `owed` before the
merge counts once you settle it after. The n/a that `deliver` records for a step the merged
spec declares as nothing to walk counts: it belongs before the merge.

A rerun resumes. It skips a step recorded `ran` or `n/a`. It walks a step recorded `owed`
again. fr keeps each step's start time in your own state directory. A rerun keeps the first
one.

## What can you answer?

For each step, the walker shows the step and asks for one answer. The
post-merge walk of a planless fix takes `ran`, `na`, `owed`, `fail` and `stop` only:

| Answer | What it records |
|---|---|
| `ran <evidence>` | The step ran, with your evidence |
| `dev <deviation>` | The step ran, and the evidence is your deviation |
| `fail <what>` | The step is owed, with the reason `FAILED: <what>` |
| `owed <why>` | The step is owed, with your reason |
| `na <reason>` | The step does not apply |
| `retry` | Runs the step's probes again, then asks again |
| `stop` | Records nothing and ends the walk with exit 1 |

An answer that does not match is shown with the grammar, and the walker asks again. The
third miss in a row ends the walk.

A step can name acceptance rows with `(rows: <id>, …)`. When you answer `ran`, fr records a
passing walk on each of those rows, as harness `operator` and model `human`.

The pass happens only when nothing is owed. When a step or row is owed, the walker lists it
and exits with 1. Record the outcome later with `fr closeout outcome`, then run the walker
again. For a planless fix, only run the walker again: it asks for each owed step.

## What are probes?

A probe is a command that shows you evidence for a step. A probe is never the verdict. Exit
code 0 reads "supports". Any other result reads "does not confirm", and the walker shows the
probe's masked, clipped output. You still decide the answer.

You declare probes in `probes.yaml`, in the plan folder, and a Test Plan step names them
after its tag:

```markdown
2. [tester@staging] (probe: deployed, printed) print a 30252 label, landscape
```

```yaml
# probes.yaml in the plan folder: $FR_PLANS_DIR/<slug>/probes.yaml under quiet and stealth
# (fr settings paths prints it); docs/fr/plans/<slug>/probes.yaml under the repo placement
schema_version: 1
probes:
  - id: deployed
    run: curl -fsS http://print-server.example:5000/v2/health
  - id: printed
    since: true
    run: ./scripts/check-printed --since "$FR_STEP_SINCE" --size 30252
  - id: history
    snapshot: curl -fsS http://print-server.example:5000/labels
    compare: ./scripts/check-history --before "$FR_SNAPSHOT"
```

A probe has an `id`, and one of three forms:

- **`run`**: a command that runs after you say the step is done.
- **`since: true`** with `run`: the command gets `FR_STEP_SINCE`, the time the step started, as
  an ISO-8601 UTC timestamp. Use it to look only at what happened since you began.
- **`snapshot` and `compare`**: the `snapshot` command runs when the step starts, before you
  act. Its standard output is saved with mode 0600 in your state directory. The `compare`
  command runs after you say the step is done, and it gets `FR_SNAPSHOT`, the saved file.

A snapshot command that fails shows its masked, clipped standard error. The walker marks a
failed snapshot, and a snapshot that is too large. A later walk does not take a marked
snapshot again, because you can have acted since. Only `--reset-step <n>` takes it again.

For a step with granted probes, the walker takes the snapshots, then asks "Do step N now.
Confirm when it is done (its probes run then)". If you answer no, the walk stops with exit 1
and records nothing.

A probe may also set `timeout`, in seconds. The default is 60. A probe that runs longer is
killed and reads "does not confirm: timed out after <n> s".

`fr plan self-review` refuses a pointer that names a probe the plan does not declare. It
also refuses a probe pointer on an ops-post step. A `probes.yaml` with an unknown key is
refused by name. A `run`, `snapshot` or `compare` command that holds a control character or
a bidirectional override is refused too. Tab and newline are allowed. The trust prompt then
shows each command as it runs, and the walker strips the same characters from each step it
shows you.

### What does the evidence say?

Each probe runs in the evidence workspace. It has the same limits as an op's probes in the
DevOps stage. Bash runs it with `-euo pipefail` and standard input closed. Its environment
holds only `PATH`, `HOME`, `LANG`, `LC_ALL`, `TERM`, `TMPDIR` and `USER`. The output on your screen is
the last 40 lines, clipped to 200 characters each. What the walker records is only the last
three plain status lines, so a JSON body or a token never reaches a commit.

The recorded evidence names each probe and its result. When you answer `ran` or `dev` over a
probe that did not confirm, the evidence ends with "operator judged ran".

### Why must you grant trust?

A probe is a command from the repo. To run it is to run repo code on your machine. So
before the first probe of a walk, the walker shows every probe command and the files they
name, and asks for your trust grant. The grant covers that exact set of probes and the
committed code tree, with the same fingerprint as `fr ops trust` for ops.

- Uncommitted paths in the workspace refuse the grant. Commit them first.
- A probe must not name a workspace path that links to a place outside. fr then refuses
  the grant.
- The file `probes.yaml` must not be a link. fr does not read one.
- fr stores the grant outside the repo, in `~/.local/state/fr/tester-trust/`. The variable
  `FR_TESTER_TRUST_DIR` changes the directory. It is never the ops trust directory, so an
  ops grant never grants a probe.
- A probe set that changed since your grant is shown as the change, and the walker asks again.
- A standing grant over the same probe set and code tree asks nothing.
- fr keys the grant by plan slug. It covers the probes that the instance's unwalked steps
  name, so each instance asks again when its set differs.
- If you decline, no probe runs, and you walk the steps without probes.
- fr checks the grant again before every probe run, `retry` included. If the workspace or the
  probe set changed since the grant, no probe runs for the rest of the walk. The walker says
  why: uncommitted paths, a new commit, a changed probe set, or no grant. Run the walker
  again to be asked.
- A stored grant file that fr cannot read grants nothing. The walker names the file and asks
  again.

## What changes with environments?

A spec can declare environments in order, in its `## Verification` section:
`environments: staging, prod`. Each post-merge gate then exists once per environment, as an
instance such as `ops-post@staging` or `tester@prod`. A Test Plan step names its instance with
a tag: `[ops-post@staging]`, `[tester@prod]`. A post-merge op takes `env: <name>`. A spec with
no environments keeps the plain `ops-post` and `tester` gates. An environment name has at
most 29 characters. fr still reads up to 31, the earlier limit. An older hold with a longer
name passes in its own spelling when its `-passed` label fits the limit of 50 characters
(`gate:tester@<31 characters>-passed` does). When no label fits, fr does not pass it: a person
with write access removes the hold and comments why.

The repo lists its environments in `.fr/settings.yaml`, at `schema: 4`. The file is in the
repo's configuration space: the `fr-config` branch under quiet, the tracking repo's
`<branch>-config` branch under stealth, the product under `repo`. The list maps each
name to whether a gate instance there holds a final release:

```yaml
schema: 4
environments:
  staging: {holds_final: true}
  prod: {holds_final: false}
```

The unscoped instances (`tester`, `ops-post`) always hold a final. An instance at an
environment with `holds_final: false`, such as `tester@prod` walked after the release
reaches production, holds only the feature's close-out. A final release is not held for it,
and the queue does not count it when it keeps the waves' gates apart.

A spec's `environments:` line must name only listed environments. fr has no default list.
When the repo lists none, every environment a spec names is unlisted. The `brainstorm` and
`spec-review` steps do not accept such a spec, and `fr validate artifacts` reports it. The message
names the environments and the setting. With no list, it also says where to add one. Under
quiet, that is `fr-config`. Under the repo placement, it is `fr settings init --repo`, which
asks for the environments at a terminal. Until the list exists, every instance holds a
final, and `fr release status` says that the list is missing, even when nothing waits.
`fr release status` shows each waiting instance as holding the final or the close-out only.
An fr older than the list refuses a `schema: 4` settings file.

The instances pass in one fixed order. The unscoped instances come first. Then each
environment follows in the order the spec declares it. Its ops-post instance comes before its
tester instance.
`fr gate pass --gate <instance>` refuses an instance while an earlier one is still held. It
names the command that walks the earlier one.

Here is the four-gate example:

```markdown
## Verification
strategy: live
environments: staging, prod
gate: tester@prod

## Test Plan
1. [ops-post@staging] (op: deploy-staging) the staging deploy is live
2. [tester@staging] (probe: deployed, printed) print a 30252 label, landscape
3. [ops-post@prod] (op: deploy-prod) the production deploy is live
4. [tester@prod] (probe: printed) print the same label on production
```

You walk it with the two walkers in turn:

1. `fr ops gate --run <id> --yes` runs stages 1, 2 and 3, then 4 to 6 for `ops-post@staging`.
   Then it runs stage 7 for `tester@staging`, which keeps `gate:tester@staging` because step 2
   is not walked. It stops and prints `next: fr tester gate --run <id>`.
2. `fr tester gate --run <id> --yes` walks step 2 and passes `tester@staging`. It prints
   `next: fr ops gate --run <id>`.
3. `fr ops gate --run <id> --yes` walks `ops-post@prod` and runs stage 7 for `tester@prod`. At
   stage 8 it only pushes the ops branch. Then it hands off again.
4. `fr tester gate --run <id> --yes` walks step 4 and passes `tester@prod`. It is the last held
   instance. Under `repo` it archives the run and opens the housekeeping PR. Under quiet and
   stealth it closes the feature out.

A hand-off is not a failure: both commands exit 0 when they hand off.

## Where do the records go?

This section is about a run that has a plan; for a planless fix, see "What are the stages?".

Under the `repo` placement, all evidence goes on one **evidence branch** for the run, never on
the PR head and never on the default branch. (Under quiet and stealth the evidence goes on the
artifact branch, as "Under quiet and stealth" above says.) The evidence branch is:

- When the run has an ops-post instance, the branch is the DevOps stage's ops branch,
  `chore/ops-<slug>`. The tester walker needs that workspace up: run `fr ops gate` first.
- Otherwise, the branch is `chore/archive-<plan-slug>`. The walker brings it up from the
  default branch.

Both walkers push the branch with one shared lease. Under `repo`, the walker that passes the
last held instance runs `fr archive --branch <feature>` and opens the housekeeping PR. Under
quiet and stealth it closes the feature out. A walker that is not last opens no PR and names
the next walker.

The walker keeps its own state in `~/.local/state/fr/tester-gate/`, outside every checkout.
It holds each step's start time, each step's saved snapshots, and the instances the walker
passed and published. The variable `FR_TESTER_GATE_DIR` changes the directory. If a step's saved
snapshot file is gone, the walk refuses. Forget the step with
`fr tester gate --run <id> --reset-step <n> --yes`, then walk it again.
