---
title: "fr-isolation: The Sandbox an Agent Can't Walk Out Of"
date: 2026-11-11
draft: false
tldr: |
  super-fr promises a reviewed PR built in a workspace that never touches your
  checkout. fr-isolation is what makes "never" literally true: not a request in a
  prompt, but a boundary enforced at the tool layer, on every single edit.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-isolation/SKILL.md
  - plugins/super-fr/rules/fr-isolation-required.md
  - plugins/super-fr/hooks/fr-isolation-required.sh
  - plugins/super-fr/hooks/fr-isolation-guard.sh
  - plugins/super-fr/hooks/fr-approval-guard.sh
  - packages/fr/src/fr/isolation/**
  - packages/fr/src/fr/config/**
---

<!-- site:illustration up-cage -->

## What are the two boundaries and the bridge?

Hand an autonomous agent write access to your real checkout and two things go wrong
fast: it collides with your in-flight work, and its generated commands inherit your full
credentials. fr-isolation removes both by construction.

fr nests every run inside two independent boundaries. A **git worktree**, a throwaway
copy of the repo physically outside your clone, absorbs all the checkouts, stashes and
commits. A **devcontainer** wraps execution, so generated code only ever sees the
credentials the workspace's profile explicitly grants. File edits land on the host-visible
worktree. One command, the exec-bridge, funnels everything runnable into the container.

You do not ask for isolation. It is the only door in.

Two docker-less modes sit beside the default, for hosts and pods with no container
runtime. The **host-worktree** mode has the worktree and the host's own environment, and no
profile. Set it once per host with `isolation: worktree` in
[`hosts.yaml`](../stations.md#a-host-without-docker), which every session on the host reads,
or for one process with `FR_ISOLATION_TARGET=worktree`. In a host
worktree, `fr isolation up --profile <name>` is refused: fr does not go on without the
profile's access. Two cases accept that loss and go on: `FR_ISOLATION_TARGET=worktree` in the
command's environment, and a cloud session whose host file has no `isolation:`. In the **external** mode, the environment's
preparer writes the marker itself and fr adopts it. The worktree boundary and the edit gate
are the same in all three.

## Where does the work live, and where does it run?

The base checkout is never a participant. Edits happen on the worktree, and the
exec-bridge proxies execution into the sealed container. A small marker file ties the whole
thing to the enforcement layer.

```mermaid
flowchart LR
  subgraph host[Your machine - host]
    base[Base checkout: your clone]
    wt[Private worktree<br/>edits land here]
  end
  subgraph box[Sealed devcontainer]
    run[build, test, lint, run]
  end
  base -. never edited .-> wt
  wt -- fr isolation exec --> run
  wt --- marker[.fr-isolation marker]
```

| Boundary | What it is | What it guarantees |
|---|---|---|
| Workspace isolation | A real linked worktree cut from the committed tree, at `~/.cache/fr/worktrees/<repo>/<branch>`: its own branch, outside the base clone. | Your clone is never touched. |
| Environment isolation | A sealed devcontainer started from a committed profile, with scoped credentials only: no SSH identity and no git-host tokens unless the profile grants them, so a push cannot originate here. Before `up` reports it ready, fr also runs `fr --version` inside it, so a failed tool install stops startup there. | The agent only holds what the workspace was granted. |

The marker closes the loop. On `up`, fr writes `.fr-isolation` into the worktree root and
adds it to the repo's exclude list: gitignored, never committed, backed by a CI tripwire.
A hook checks every edit the agent attempts against it.

The marker also records where fr keeps its own records for this workspace. You choose the
**stealth** placement with `fr isolation up --stealth <tracking-repo>@<branch>`, or with
`--target <path>` from a clone of the tracking repository. The marker then carries
`placement: stealth` and the tracking ref. fr keeps the run's records in a clone of that
separate repository at `~/.cache/fr/worktrees/<repo>/stealth--<tracking-slug>` instead of
on your branch.

`up` refuses before creating anything when it cannot reach the tracking repository, when
that repository lacks the branch, or when it is more visible than the target.
`--resume <run-id>` brings a stealth run up on another host. The
[fr-goal explainer](01-fr-goal.md) tells the whole story.

A Git hook can run fr from a linked worktree without unsetting `GIT_DIR`,
`GIT_WORK_TREE` or `GIT_INDEX_FILE`. Placement reads use the checkout that owns
those files, including the separate `fr` and `fr-config` worktrees under quiet.
`fr placement move` checks sibling worktrees without refreshing their indexes.
It refuses if a workspace has pending changes or Git cannot read its status.

## Who creates worktrees?

Four things can create a worktree. fr owns or routes all of them, and knows which agent
session holds each workspace.

| Creator | Location | State and session link |
|---|---|---|
| `fr isolation up` | `~/.cache/fr/worktrees/<main-checkout>/<branch-slug>`, keyed on the main checkout even when run from inside another worktree | `<common-dir>/fr/isolation/<slug>.json`, plus a per-session index at `~/.cache/fr/sessions/<session-id>.json` |
| Claude Code's own worktree commands (`claude --worktree <name>`, `EnterWorktree`) | the same fr location, on branch `wt/<name>`, because the plugin's `WorktreeCreate` hook calls `fr isolation up` | fr state, with the session bound in the same call |
| A subagent started with `isolation: "worktree"` (`agent-*` names) | `~/.cache/fr/agent-worktrees/<main-checkout>/agent-<id>`, a detached worktree outside the repo | none; `fr isolation gc` removes the finished, clean ones |
| superpowers' `using-git-worktrees` | routed to `fr isolation up` by the shipped rule `fr-worktree-override.md`; `<repo>/.worktrees/` is never created | fr state |

The slug is the branch name with each `/` written as `__`, so two branches can share one:
`feat/a__b` and `feat__a/b` both become `feat__a__b`. `fr isolation up` refuses the second
branch while the first one's workspace exists, rather than put both in one folder.

`fr isolation status` lists the sessions holding each workspace. The shipped script
`plugins/super-fr/scripts/fr-statusline-segment.sh` prints the branch a session works on and
its worktree, green when it is an fr workspace and purple when not.
`fr-statusline-claude.sh` is a ready-made Claude Code status line built on that script.

A binding does not move an omp session out of the base checkout. For a selective commit,
finish open operator gates there first, then [start a new omp session](../omp.md#selective-commits-from-a-base-session)
with `omp --cwd <worktree>` in the existing workspace. `--resume` can restore the base directory.
Keep the journal and review pending edits before selecting them.

In the default devcontainer mode, a repo with no profile is a stop, not a degraded mode (the
two docker-less modes above need none). The `fr-init` skill scans the repo, interviews you
about tools, credentials and working patterns, and scaffolds the profiles with
`fr init scaffold`. You pay that once per repo. And `fr isolation down` refuses
while the branch's PR is still open unless you pass `--force`, so cleanup cannot race your
final pushes.

`fr isolation gc` removes a workspace with no PR only when work committed in that
workspace has landed. If you open one again on a branch that landed earlier, gc keeps it
and prints a warning until new work in it lands or you run `fr isolation down`. When
another sweep is already running, gc prints `sweep-running → skipped`: it looked at
nothing, which is different from `no isolation workspaces`.

If you delete a workspace's folder by hand, gc retires fr's record of it and leaves git's
own registration, which holds the branch. `fr isolation up` on that branch detaches it, says
where the folder was, and makes a new worktree. If you only moved the folder, its files stay
in it, off the branch. If the new worktree cannot be made, the registration is put back.

fr never touches the registration of a folder that still exists, of another branch, or of a
locked worktree. It also leaves one that was in the middle of a rebase or bisect, and every one when it
runs in a container, where a missing folder may be the host's. `up` then stops and prints
the `git worktree remove` command that clears that one registration.

`fr isolation down` also ends the pipeline of the session that held the workspace, from
the base clone or from inside the workspace.

`fr isolation verify-merge` and `down` distinguish missing work from work that
landed and was later **superseded**. If a file was deleted and then re-created
with different content, fr checks the deletion on the default branch's own
history. A merge can identify the branch tip directly. For a squash, the
merged PR must identify the same repository, branch, tip, base and landing
commit. A local file remote cannot establish that forge identity. Restoring
the original file counts as a revert, not a replacement. Inspect unverified
paths before acting: replaying an old deletion can undo newer work.
Before removing a superseded workspace, fr checks the remote's current
default, the surviving tips and the clean checkout again. An explicit
`verify-merge --default-branch` checks the named base instead. Verification
still requires a merged PR; cleanup can use a direct Git landing alone.

## What if a branch must start from other work?

Some work only makes sense on top of other work that merged first. A **landing** is the
commit that such a merged pull request put on the default branch. A branch can carry a
record of the landings its checkout must contain. The record is in the clone's git
configuration, one value per landing: `branch.<branch>.fr-requires = <full commit id> <label>`.
Every worktree of the clone reads it, and `git branch -D` drops it with the branch.

`fr isolation up --branch <b> --requires <commit>` adds a landing to the record, then checks
it. The flag repeats, and it takes only a full commit id and a valid branch name. Anything
else is refused before fr writes anything. A landing that is already recorded keeps its
first label. The record is read from the clone's own configuration: when git cannot read it,
for example in a repository it refuses because of its owner, `up` stops instead of reading
"no record".

While a branch has a record, `fr isolation up` and `fr run start` check every checkout
before they use it:

- a new branch, at the commit it would start from, `--base` included;
- a local branch or `origin/<branch>`, at its tip, before the worktree is made;
- an existing workspace, at its HEAD;
- in external mode, at HEAD or at the local branch, before any `git switch`.

A checkout that lacks a landing is refused with exit 2. fr also refuses to start a new
branch from local HEAD because origin's default branch could not be had, such as with no origin, an
unreachable origin, a failed fetch, or `--no-fetch` with no local tracking ref. The message
names each missing landing, the start it found and the way to recover.

A refusal makes and switches no branch or worktree and changes no file in a checkout. The
record stays, so a later `up` without `--requires` is refused too. The message gives one
way out, as numbered steps of one command each. Run them in order.

The first step fetches origin's default branch by name, with an explicit refspec, so it
works in a `--single-branch` clone of another branch too. In a shallow clone it adds
`--unshallow`. fr asks origin for the name with `git ls-remote --symref origin HEAD`, or
else takes it from the clone's `origin/HEAD`. When neither answers, the message says so in words
and prints no fetch. The next steps depend on where the start was found:

- for a workspace, merge origin's default branch in the workspace;
- for a local branch with no workspace, or a branch only on origin, check the branch out in
  a worktree at the path the message names. For a branch only on origin, that step makes
  the local branch from `origin/<b>`. Merge origin's default branch there, then remove that
  worktree;
- for a new branch, if origin's default branch still lacks a landing, wait until it holds
  every landing, then fetch again with the command the message prints. When the clone does
  not know the branch's current name, a step before that records it, so a `--no-fetch`
  rerun finds the branch too;
- in external mode, merge origin's default branch into the checkout. When the checkout is
  on another branch, first switch to the branch, or make it with `git switch -c` when it
  does not exist yet, so `fr isolation up` and `fr run start` both find it.

Every merge step says what to do when it stops on a conflict: resolve it in that checkout
and commit. The last step is to run the same command again. For `fr isolation up`, add the
`--requires` flags the message prints, which name every recorded landing. That way the
command keeps its other options, such as `--repo` and `--stealth`. If the refused `up` had
a `--base` that lacks a landing, run it without that `--base`, or with one that holds them.
For `fr run start`, the record in this clone does the same, so it is just the same
command. Nothing printed deletes a branch or a workspace or writes to origin. A landing recorded by mistake
comes out alone with the `git config --local --unset-all branch.<b>.fr-requires '^<commit>'`
command the message prints for it.

A branch the driver made keeps its start in `branch.<b>.fr-start` until its first worktree
exists. After that, a `down` and an `up` restore the branch's own preserved records.

A branch with no record behaves exactly as before, warnings included.

<!-- site:illustration badge-gate -->

## Why can't a faked marker get past the gate?

A `PreToolUse` hook runs on every edit tool call, in any session, forever. It accepts an
edit only if the marker survives a series of descending checks, each one written to defeat
a specific way of cheating. (On OpenCode, Hermes and omp the same decision runs from their own
hook points; while a pipeline is live, a sibling guard judges the shell.)

1. **Is there a `.fr-isolation` marker at the file's git root?** If not, and the path is
   not on the allow-list, the hook refuses the edit outright.
2. **Does the marker's recorded root match the actual root?** This defeats a worktree
   copied elsewhere: the recorded path no longer resolves to here.
3. **Is the mode one fr knows?** `worktree` (devcontainer or host-worktree) and `external`
   are valid; anything unknown or mistyped fails closed instead of slipping through.
4. **Does the mode's own check pass?** For `worktree`, the toplevel must be a genuine linked
   worktree (`git-common-dir` differs from `git-dir`), which defeats a marker copied into
   your base clone, where those two paths are identical, so even a byte-perfect forgery
   fails. For `external`, the toplevel match must come with container evidence
   (`/.dockerenv`, `/run/.containerenv` or `$KUBERNETES_SERVICE_HOST`), so a marker forged
   on a bare host never validates.
5. **For `worktree`: is HEAD still on the marker's branch?** This defeats a workspace that
   drifted: a `git checkout -b` inside it leaves fr's state describing one branch while you
   edit another. A detached HEAD, as in the middle of a rebase, still passes, and nothing
   blocks the way back (`git switch <registered branch>`).

Before step 1 the hook asks whether the repo is fr-enabled at all. That answer is not only
"has a devcontainer profile, a plans directory or an archived-plans directory". The archive
directory (`docs/fr/implemented/plans/`, or the older `archived-plans/`, under the `repo`
placement) counts because Git keeps no empty folder: once
the last live plan is archived, a fresh clone may have no plans directory left (`fr archive`
now leaves a `.gitkeep` there too). A repo on the **quiet** placement keeps
neither in its checkout, so the hook also reads the switch directly. It looks for the last
fetched `origin/fr-config` whose `.fr/settings.yaml` carries `placement: quiet` (before
fr 9.2 also the old copy, `settings.yaml` on `origin/fr`), in a repo with an origin
remote, or for a workspace whose marker records `placement: quiet` or `stealth`.

The switch has exactly one spelling, the line `placement: quiet`, which
`fr settings init` writes on a fresh origin and fr itself insists on. The hook skips a commented-out
line, and no live line naming placement means repo. Any other live spelling (quoted, with a
trailing comment, indented, in flow style, written twice) counts as quiet. So an odd
spelling closes the gate rather than opening it. These direct reads need no `fr`.

A plain repo stops after these direct reads and starts no `fr` at all, which keeps every edit fast. Only when
an `origin/fr` or `origin/fr-config` ref may exist does the hook ask `fr settings paths --no-create`. A timeout bounds
that call, and it is read-only: it never creates the `fr` branch or worktree. The hook runs
it only from an `fr` in an absolute PATH entry, never one a relative entry could find inside
the repo. A missing, failing, slow or garbled `fr` can therefore only fail to add a "yes",
never turn one into a "no", so the gate is never weaker for lack of the binary. The OpenCode
plugin, the Hermes hook and the omp extension make the same decision (one shared definition each).

The hook reads the tool call itself with python3 or jq, found the same way, and runs python3
isolated, so a file in the repo cannot stand in for either one. If neither can run, the hook
refuses the edit. It does not let the edit through.

Under quiet and stealth, a workspace's branch name is also its feature's path below the
placement's root. So fr does not rename that branch yet: the rename refuses before it writes
anything. A "rename" to the name the branch already has moves nothing, so it goes through.
`fr triage batch adopt` uses that: it takes a session that is already on the batch's branch, or
one that works in the base clone on the default branch, which it moves to a workspace. It refuses
a real rename before it calls the forge.

Only a marker that clears every step allows the edit, with one structural exception. Under
quiet and stealth, fr keeps a feature's spec, plan and journals outside the workspace: in the
repo's own `fr` worktree, or in the clone of the tracking repo. The repo's configuration is
outside it too: in the `fr-config` worktree, or in a second clone of the tracking repo. None
of these carries a marker, so the gate recognises them by their shape instead.

The `fr` worktree must be a linked worktree of the same repository, at exactly the path fr
gives it (`~/.cache/fr/worktrees/<repo>/fr`), on branch `fr`, while the switch says
`placement: quiet`. A worktree of another repo parked at that path, or a branch named `fr`
anywhere else, does not qualify. The tracking clone must have a `stealth--…` name, sit
beside a workspace whose marker is valid and says `placement: stealth`, and have the origin
and branch that marker names. The `fr-config` worktree sits beside the `fr` worktree, on
branch `fr-config`, and its files must all be below `.fr/`. The stealth configuration clone
has a `stealth--…-config` name, is on the tracking branch plus `-config`, and holds only
`<target-dir>/.fr/`. The skills ask `fr settings paths --shell` for the directories
(`FR_FEATURE_DIR`, `FR_SPEC_FILE`, `FR_PLANS_DIR` and the rest) rather than writing to `docs/fr/` in
the workspace.

Those answers are empty while the branch has no feature yet. `fr run start` makes the
feature, and only then do the answers name a place to write.

Every session on a host shares the one `fr` worktree, so a commit that one session makes there
goes out with the next `fr` push of any session. Before it pushes `fr`, fr fetches `origin/fr`
and checks each commit above it. A commit that fr made passes, because fr kept its id when it
made it. Any other commit must change one feature only, must not be a merge, and must leave a
merged feature as it merged: only its `after-merge/` folder can grow. That feature must also
have a valid `feature.yaml`, and must not claim the branch of a feature that has merged. fr
pushes the exact commit it checked, and it never forces a push, so the remote takes it only
when it adds to what the remote already has. If a commit fails, fr
pushes nothing, and the message names the commit and the command that moves it out of the
way, `fr push --set-aside <sha>`. That command keeps the commit under `refs/fr/quarantine/`
and rebuilds the local `fr` branch without it.

There are three ways around the gate, all deliberate:

- **`FR_BASE_OK=1`**: a one-shot environment override for a deliberate, knowing edit to the
  base clone.
- **`.fr/isolation-allow`**: a glob-list for operator-managed paths (data, caches,
  memory) that legitimately live outside isolation. It sits in the working tree of the
  checkout it governs, under every placement, tracked or not. An older repo has it at the
  root as `.fr-isolation-allow`. Before fr 9.2, fr reads that file while the new one is
  absent. From 9.2 the gate does not read it. The migration renames it at every version.
- **Self-heal**: the Bash guard's sentinel records every workspace your session bound. It
  stays armed while any survives, and retires once they are all gone, so it never
  deadlocks you.

The gate answers one question only: is this fr work happening in an fr-enabled repo's base
clone instead of its workspace? It is not a filesystem sandbox or a credential boundary,
and it says nothing about paths outside an fr-enabled repo.

## Where does the repo's configuration live?

A repo tells fr how to work through a few files: workflow shapes, verification strategies,
model bindings, trackers, the plan format, the devcontainer profile declarations, the CI and
docs settings, and the settings file with the placement switch. All of them live in one
`.fr/` directory. That directory sits in the repo's **configuration space**, which follows
the placement:

| Placement | Where `.fr/` is |
|---|---|
| `quiet` | the orphan branch `fr-config`, checked out at `~/.cache/fr/worktrees/<repo>/fr-config` |
| `stealth` | `<target-dir>/.fr/` on the tracking repo's branch `<branch>-config` |
| `repo` | the product checkout itself |

Without a placement switch fr uses `repo`. Running `fr settings init` with no flag sets up
quiet on a fresh origin (no fr records, settings or configuration on its default branch,
and no `fr` or `fr-config` branch yet); with no origin it writes product settings (`repo`).
`--repo` and `--quiet` choose explicitly. `--stealth <tracking-repo>@<branch>` only writes
a stealth target's settings on the tracking repo's `<branch>-config`; stealth itself is
chosen per run (`fr isolation up --stealth`), never by a repository setting. The command
does not move existing fr inputs: that requires `fr placement move --to quiet`.

A container has its own home directory, so a worktree that fr makes there is at a path your
host does not have. Git allows one worktree for each branch. When the host finds `fr` or
`fr-config` held by such a missing path, it takes the branch off that entry, says so and makes
its own worktree. It does not delete the entry. So a container that still runs keeps its own
files and can no longer commit to the branch, and the two copies never mix. Inside a container
fr never does this: a path that is missing there can be your host's live worktree.

The `.devcontainer/<profile>/` directories stay in the product, and so does
`.fr/isolation-allow`. Under quiet and stealth, fr ignores the product checkout's own `.fr/`
and says so once per command. A feature branch therefore cannot change how fr treats it. A
change to the configuration is a pull request to the configuration branch. The fr commands open that pull
request when they change the settings or move a file there. `fr init scaffold` opens none:
under quiet it writes nothing and prints the files to propose and commit, and under stealth it
refuses.

**When fr cannot see the configuration.** A fresh clone of a quiet repo has no `fr-config`
worktree. fr then reads the files from `origin/fr-config` as last fetched, and makes no
worktree. A clone that is shallow, or that fetches one branch only, may lack that branch. A
quiet repo looks like a `repo` one there. So fr refuses to use a workflow shape, a
verification strategy or a profiles file that it finds in the product checkout. The error
names the `git` commands that fetch the rest. `fr services` also says when the stealth
configuration clone is missing, instead of showing the defaults alone.

**Moving an older repo.** `fr migrate artifacts --yes`, or the migration that runs before an
fr command in a workspace, moves each old file. Under `repo` it is a rename in one
`chore(fr): migrate` commit. Under quiet and stealth the result depends on the
configuration branch. If the branch does not exist yet, fr creates it with every moved file
and pushes it. If the branch exists without a file, fr proposes that file in a pull request.
The product file then stays until the pull request merges and you run the migration again.
If the branch holds the file with other bytes, fr refuses that file and keeps both.

A branch cut before the repo moved to quiet still has the old files. One that the branch did
not change needs nothing: it goes when you merge the default branch. For a changed profiles
file, run `fr placement migrate-branch` in the workspace. It proposes the change to `fr-config`.

The migration moves only the bytes that the default branch has committed. It does not move
a file that git does not track. It removes a file from the product only when the fetched branch holds the same bytes. If the push is refused, nothing leaves
the product. Under stealth the product file stays, and fr prints the `git rm` you can run.

**The transition ends in fr 9.2.** The old forms work now so that you can move a repo at
your own pace. They stop working in fr 9.2, or earlier when you set `FR_OLD_PATHS=refuse`.
From then on, fr refuses a configuration file that exists only at its old path, and it
names the new path and `fr migrate artifacts --yes`. It refuses a per-kind variable such as
`FR_SHIPPED_WORKFLOWS_DIR` and names `FR_SHIPPED_DEFAULTS_DIR`. The edit gate and
`scripts/validate-plans.sh` stop reading the old allowlist, the old switch and the old
plan format. A repo that has only the old switch stays gated, but it is never quiet, so
none of its worktrees is a write target. The migration, `fr repair` and `fr repos sync`
still read the old forms at every version, so a refusal never strands a repo.

**Older fr.** An fr from before this change reads the switch only from the old file, the
root `settings.yaml` on `fr`. So, before fr 9.2, fr keeps that old copy identical to the
new `.fr/settings.yaml`. After a reviewed change merges, the old copy is one step behind, and
fr refuses to act until you bring it in step. `fr settings sync` shows both copies and the
commits between them. `fr settings sync --yes --expect <tip>` then writes the old copy from
the tip you checked. fr writes it without `--expect` only when the forge protects the
configuration branch. A write can also stop half way: fr pushed the new copy, and then
the remote refused the old one. The same sync finishes it. Its preview says the old copy
is absent, and `fr settings init --quiet` names that sync when you run it again. From fr 9.2 fr
writes and reads only the new file. It never changes or deletes the old copy, no message
names the sync, and `fr settings sync` exits 2 and says that it is retired.

**Configuration that runs commands.** Some files run commands or decide what merges: the
candidate install, the command keys of `.fr/triage.yaml`, `.fr/ops.yaml`, and three keys of
`.fr/ci.yaml`. Under quiet and stealth anyone who can push to the configuration branch
could change them. By default fr requires the forge to enforce a rule on that branch. The
rule is a ruleset that requires a pull request with at least one approving review and
blocks force-pushes and deletion. A push after the approval must not keep it. So set the
rule to dismiss stale approvals on push, or to require approval of the most recent push.
fr reads the rules of the branch, but it cannot see who may bypass them. Keep the bypass
list of that ruleset empty. fr also trusts what the branch held before you added the rule,
so check that content once when you add it.

Under quiet only, an eligible private github.com repository's owner can use
[`fr settings trust`](../merge-protection.md#trust-one-quiet-configuration-commit)
to inspect and authorize one exact `fr-config` commit. That is not enforcement.
It also covers profile secrets, ops flags and services, workflow overrides,
verification strategies and the [stations file](../stations.md). The grant belongs to the user on that host. It cannot
replace protection for `settings sync` without `--expect`, even before retirement.

Without enforcement or a valid grant, fr does not trust these files. It refuses to
run the candidate install or the `.fr/ops.yaml` runbook, and it says how to fix that. It
ignores the guarded keys of `.fr/ci.yaml` and `.fr/triage.yaml` as though they were absent,
and it says so once. Then `deliver` asks for a local full-suite log, and the triage driver
runs no command from `.fr/triage.yaml`. GitHub does not enforce rulesets on a private repo
on the free plan, so there this is the default. A rules read that fails refuses. Workflow shapes, verification
strategies, the stations file and profile declarations do not lock you out. fr uses the shipped
shape, strategy or stations instead, and reads the profiles without their secrets and service blocks. When fr
does run a guarded program, it runs it from the fetched tip of the configuration branch,
never from your local checkout.


## What if Git spells the worktree path differently?

In an attached workspace, `fr validate artifacts` and `fr acceptance status` read the
history of merged features. On a case-insensitive volume, a parent folder in Git's
worktree path might differ in case from the one in your home path. You do not need to
recreate the worktree. fr checks that both paths name the same directory. It keeps
distinct directories separate and reports a path that links outside the checkout.

## What does a CI job read when it has no worktree?

A forge's checkout action leaves a detached checkout and an empty home folder. No `fr`
worktree exists there, and fr does not make one. The commands a CI job runs, such as
`fr validate artifacts`, `fr acceptance check` and `fr debt`, read the fetched
`origin/fr` branch through git instead. They copy what they need to a temporary folder
that is removed when the command ends. The check that stale artifacts get migrated runs
first, as in any other command, and finds nothing of this checkout's own to migrate there. If the branch is not fetched, the command stops and
names the fetch to run, `git fetch origin fr`. It never answers as if no artifact existed.

To find a spec by its name under any placement, run `fr spec show <slug>`. It prints the
absolute path of the file and its link on the forge. A spec written in your workspace and not
pushed yet is found too, and has no link until it is pushed.

## Which three shipped bugs shaped the design?

Nobody designed the sharp edges of isolation in the abstract. They are fixes, and the
design docs say so.

- **Committed, not written: the profile has to be on the branch.** A worktree is cut from
  the committed tree. A devcontainer profile that existed only on disk, never
  committed, silently vanished from the worktree, surfacing as a cryptic "config not
  found". Under `repo`, scaffolding now commits the profile by default; a write-only
  escape stays for the rare case. Under quiet scaffold writes nothing: it
  prints the `devcontainer.json`, and you commit it. Under stealth it refuses.
- **Trust reality, not exit codes: teardown re-queries the world.** An early version
  believed docker's return codes and always deleted its state, so a transient hiccup left
  22+ orphaned containers across the operator's machine, invisible to `status`. Teardown
  now re-checks the actual post-condition: gone means gone, regardless of what an exit
  code claimed.
- **No new daemon: garbage collection without a scheduler.** "I don't want another
  scheduler on each host." So there is no cron. Instead every `up` and `down` fires a
  detached, best-effort sweep. Steady-state leakage stays at most one stale
  workspace, host-wide, the accepted price of keeping the system daemon-free.
- **In doubt, the sweep keeps the workspace.** One sweep once removed the workspace of a
  session that was still designing. Its branch had no commits, and a fast-forward to the
  newer `main` made the commits of `main` look like finished work. Without a merged pull request,
  the sweep now asks git whether the last commit was made on the branch. It also looks for a
  spec or a journal that no finished run covers. A workspace also stays, merged or not, while
  the session bound to it was active in the last 48 hours. A crashed session goes silent, so
  it cannot hold the workspace for longer. A session that you exit and resume is protected
  again after its next `fr isolation exec`. `fr isolation down` still removes it at once. The background sweep names each workspace in
  `~/.cache/fr/isolation-gc.log` before it removes it.

## What may a session on a run not type?

A workspace keeps a run's edits away from your checkout. It does not keep the run from
approving itself. So a second guard sits beside the shell gate on every harness: a session that
works on a run is refused the `gh` commands that merge a pull request, mark one ready, add
`approved-fr`, `preapproved-fr` or a gate's pass label, or remove a gate's hold. Those steps are
yours. The session works on a run while its pipeline is live, it is bound to a workspace that
still exists, or its own directory is in a workspace; a subagent counts as the session that started it. Hermes records neither, so there
the guard refuses these commands inside an fr workspace. Any other session may run them, so an
orchestrator merges when you ask it to (on Hermes, from outside any checkout).

The guard reads where a command starts, so a commit message that names `gh pr merge` passes. Like
the shell gate, it catches a habit and is no boundary: a script file or another program can still
call the forge. [Merge protection](../merge-protection.md#what-a-session-on-a-run-may-not-type)
lists every refused form, what binds a session and how to unbind it.

## How do you drive the boundary by hand?

The lifecycle is a plain-shell CLI any agent or human runs identically: edits on the host,
every command through the bridge.

```bash
fr isolation up --branch feat/rate-limit --profile dev   # worktree + container
fr isolation exec --branch feat/rate-limit -- uv run pytest -q
fr isolation status                                      # worktree, container, PR
fr isolation stop --branch feat/rate-limit               # free the container; the next exec resumes it
fr isolation rebuild --branch feat/rate-limit            # profile changed: new container, same worktree
fr isolation down --branch feat/rate-limit               # after the PR merges
```

Ending `fr isolation exec` with Ctrl-C, SIGTERM or a hangup ends its command in the container
too. When the signal goes to fr alone, fr waits for the command's last output. When it goes to
fr's whole process group, that output is lost and fr can return first. Two cases leave the command running in the container:
a SIGKILL, which fr cannot pass on, and a command that runs as another user (`sudo`), which fr
may not signal. In the second case fr says that it could not confirm the end.

The container is disposable; the worktree is the work. So the verbs that touch only the
container (`restart`, `stop`, `rebuild`) never touch your uncommitted files or the run's
cursor, and a changed profile is a rebuild, not a teardown. Under quiet and stealth fr's
own records are not in the worktree at all: they are in the `fr` worktree or the tracking
clone, which `down` leaves alone. Under `repo`, even a forced `down` keeps fr's
own records under `docs/fr/` (unless you pass `--no-preserve`). It preserves them
inside the repository's git directory, and the `up --branch` that re-creates the worktree
puts them back.

The restore only ever adds. When a file changed since the teardown, fr reports it as a
conflict and keeps the preserved copy. The restore reports a recorded deletion but never
re-applies it, and a different branch re-created under the same name gets nothing.

fr no longer supports VibeKanban. A profile that an older fr scaffolded still installs
the removed `fr-vk` package, so its container would fail on every start. `up`, `rebuild` and
the resume inside `exec` stop on such a profile before any container starts, and the
message names the `--with` part to delete from its `postCreateCommand`. Fix the profile
on the default branch too, because every new branch is cut from it.

Or watch the boundary bite with no container at all: in any isolation-enabled repo, have an
agent edit a tracked file from the base clone with no active workspace. The hook refuses it
before the write touches disk. That single denial is the whole thesis: the sandbox is not a
suggestion the agent can drift out of, it is a gate it cannot walk around.

Back to the [fr overview](index.md).
