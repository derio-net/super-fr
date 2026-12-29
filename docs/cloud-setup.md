---
title: "fr in a Claude Code cloud session"
tldr: |
  A Claude Code cloud session runs in a container prepared by its environment's setup script. This page says what fr relies on that script and the repo for, and how to check it.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/cloud.py
  - packages/fr/src/fr/commands/cloud_cmd.py
  - packages/fr/src/fr/commands/isolation_grant_cmd.py
  - packages/fr/src/fr/isolation/grant.py
  - packages/fr/src/fr/isolation/grant_signers.py
  - packages/fr/src/fr/isolation/granted.py
---

# fr in a Claude Code cloud session

A Claude Code cloud session runs in a container that its **environment's setup
script** prepares. Every new session runs that script before its first turn. A session
that already runs does not run it again. A new session can also be a pre-warmed spare
whose script ran before the latest release. Its `fr` can then be older than the release
(the 2026-10-08 live walk measured this, derio-net/super-fr#1098). So check `fr --version` first.

fr relies on the script for four things, and on the repo for two more (spec
`2026-10-07-cloud-triage`, R19-R23, §H).

| Prerequisite | Why | Fixed by |
|---|---|---|
| `forge.api: rest` in `~/.config/fr/forge.yaml` | the cloud proxy does not accept GitHub's GraphQL API (HTTP 403) | the setup script |
| the super-fr plugin registered in `~/.claude/plugins/installed_plugins.json` | the skills and hooks | the setup script |
| a current `fr` | the session's CLI is the one that the script installed | a new session |
| `rsync` | `scripts/install.sh` copies the plugin with it | the setup script |
| the repo's `agents` artifact | the plugin's agents are not dispatchable in a fresh session | `fr init agents` |
| a merge method the driver may use | under `forge.api: rest` the driver sees no default merge method, so in a repo that lets you use several methods, the driver stops every merge. In a repo with a `queue:` block that lands by push (the default), the method must be `merge`: GitHub closes a pushed pull request as unmerged after a squash or a rebase | `merge_method` in `.fr/triage.yaml` (in the repo's configuration space: the `fr-config` branch under quiet), set to `merge` when the queue lands by push (or `queue.land: merge`) |

<!-- site:illustration up-crossplant -->

## The setup script

Print it with `fr cloud setup-script`. Paste the output into the environment: open the
cloud environment menu in a session's title bar, then **Edit**, then **Setup script**.
Or make a new environment with it. fr never runs the script, because it is environment
configuration. This document intentionally has no copy of it, so the two cannot drift.
In this order, the script:

1. installs `rsync` and `jq` (`apt-get`). It installs `openssh-client` when `ssh-keygen` is not
   there, because ssh-keygen checks a worker grant. Then it installs `uv` when it is not there;
2. seeds `~/.claude/plugins/installed_plugins.json` (`{"version":2,"plugins":{}}`) and
   `~/.claude/settings.json` (`{}`) when they are absent. A fresh container has neither file.
   `scripts/install.sh` now **fails** and names the absent file. It does not warn
   and exit 0 without a registered plugin;
3. installs the newest super-fr release with `scripts/bootstrap.sh`, read from `origin/main`.
   It never installs `main` itself, because `main` is a release candidate while a release
   waits for a gate. The managed clone is `~/.cache/fr/src/super-fr`.
   The clone is outside the marketplace directory, because `install.sh` replaces that directory;
4. writes `api: rest` to `~/.config/fr/forge.yaml`.

Then start a new session. The new session runs the script; the session you are in does not.

## Check an environment

`fr cloud doctor` lists every prerequisite above with its state. It prints the fix for each
one that fails, and exits 1 when any fails. In a cloud session it then prints the remedy
block for the failed ones other than the merge method. `--repo <checkout>` checks that
checkout's repo from any directory; it exits 2 when the path is no git repository. Without it,
run outside a repo, the `agents` and `merge_method` checks pass unread.

In a cloud session, `CLAUDE_CODE_REMOTE=true` is set in every shell by the harness. There,
some fr commands fail for one of these reasons: a GraphQL 403 under `forge.api: graphql`, or a run
cursor that a newer fr wrote. Such a command ends with one block that names what is not
there and this fix. A worker that stops on the `agents` artifact quotes the same block in its
`needs_action`. On a host, none of this ever prints.

## The `agents` artifact

A cloud session's CLI is a pre-warmed spare. It loaded its agent types before the setup
script ran. So the plugin's `super-fr:fr-spec-reviewer` and `super-fr:fr-phase-executor`
are not dispatchable in it. The same agents, committed under the repo's `.claude/agents/`,
are dispatchable from the first turn.

`fr init agents` renders both there and commits them.
Each one is the canonical agent with one more front-matter key, `fr_artifact_version`.
Under the `repo` placement, `fr init scaffold` does the same.

They are an artifact kind like the others. `fr
validate artifacts` fails one that is absent, unstamped, misnamed or stale. A release that
changes either agent moves the kind's version. The repo's CI then stays red until
`fr migrate artifacts --yes` renders them again. A host session sees both the plugin's names and the repo's names. That
does no harm, because fr's gates accept either.

A worker session (a batch dispatched through the `claude-cloud` runner) checks this
first. Its skill has already armed fr's shell guard, so every command leads with `cd /tmp`
or is one the guard allows. It runs `fr --version`, then reads the `fr` line of
`cd /tmp && fr cloud doctor --repo <checkout>`. When `fr` is not there, or is older than the
latest release (as on a pre-warmed spare), it runs the setup script. It saves the script to
`/tmp/fr-cloud-setup.sh` and runs it with `cd /tmp && bash fr-cloud-setup.sh`. Then it checks
that it can run the batch's skill (`/fr-goal`, or `/fr-debugging` for a debug batch). It reads
the skill from the plugin's installed copy when the session did not load it. Then it checks
that both agent types are dispatchable (a file under `.claude/agents/` is not proof).

In the `fr` check, a release candidate is older than its final, and a version that `fr` cannot
read is never current.

When one of these checks fails, the worker ends its turn BLOCKED, with a `needs_action` that
names what is not there. It is not re-homed: a new session from the same commit starts the
same way. A worker never does the batch's work without its skill, because a PR with no run is a false
success.

The worker enters isolation through the CLI (`fr isolation up`), so isolation never
depends on the plugin's hooks. In a cloud session (`CLAUDE_CODE_REMOTE=true`), `fr
isolation up` selects the docker-less host-worktree mode by default, as
`FR_ISOLATION_TARGET=worktree` does. An `isolation:` in the host file wins over that default.
When the session started on its batch branch, that branch is its only checkout. Git cannot
make a second one, so `up` (and `fr run start`) refuse.

In a repo under the quiet placement, on GitHub, they print a request for a worker grant. The
worker ends its turn BLOCKED with that text as its `needs_action`. The next section is what the
operator does then.

Under `repo` or stealth, or with an origin that is not GitHub, no grant can adopt the checkout,
and the refusal says why. Start such a session on another branch (the default branch, say), so
that `up` makes the batch branch its own worktree.

## Authorize a worker to use its own checkout

A **grant** is a short statement, signed with your SSH key, that one Cloud session may use one
checkout. It names the session, the repo, the checkout's absolute path, the revision the worker
was assigned and the branch. With it, `fr isolation up` records that checkout, in place, as the
branch's workspace (`mode: granted`). It makes no second worktree and never switches, resets or
creates a branch. Grants work only under the quiet placement, on GitHub; the section above says
what to do otherwise. Only the three Claude Code hooks that judge a marker accept one: the edit
guard, the shell guard and the approval guard.

**You sign.** `grant sign` reads its confirmation from the terminal and refuses without one.
That guards against habit, not against an agent on your machine: a process that opens a
pseudo-terminal can answer it. Your key is the boundary, so sign with a key that has a
passphrase, or a hardware key (`sk-ssh-ed25519@openssh.com`) that needs a touch. Nothing in
fr's grants signs without a person, starts a session or runs a standing service.

### List a signer, once

Who may sign is the file `.fr/worker-signers` on the repo's `fr-config` branch, one line per
signer. Each line is in OpenSSH's allowed-signers form and limited to the grant namespace:

```text
operator namespaces="fr-worker-grant" ssh-ed25519 AAAA…
```

The line ends at the key. A `.pub` file adds a comment after it (`you@laptop`), and fr refuses
a line that keeps it. This prints your line without the comment:

```bash
printf 'operator namespaces="fr-worker-grant" %s\n' "$(cut -d' ' -f1,2 ~/.ssh/id_ed25519.pub)"
```

Add your line through a reviewed pull request to `fr-config`. fr reads the list only while
github.com enforces the pull-request rule on that branch. It reads it only at the tip github.com
reports for it. So a proxy or an owner's local copy cannot add a signer. The rule is the limit,
and fr cannot check all of it:

- fr cannot see who may bypass the ruleset: keep its bypass list empty.
- fr trusts what `fr-config` held before you added the rule: check that content once.
- the rule asks for one approval and not whose: any login with write access can give it,
  the sessions' own login included.

[Who approves a merge](merge-protection.md#who-approves-a-merge) says how to set up the logins.

One bad line refuses the whole list. A bad line has any other shape, or a character outside
printable ASCII (a CR, a CRLF, a tab, U+2028 and the like). A wildcard name, or a name listed
twice, refuses the whole list too. Another signer, a future router say, is one more reviewed
line.

### Request, sign, paste

1. **The request.** The blocked worker's `needs_action` holds a `fr-worker-request:` word and
   what it names (session, repo, checkout, HEAD commit, branch). `fr isolation grant request`
   in the session prints the same; it gives no authority.
2. **Sign it** on your own machine, from a clone of the repo:

        fr isolation grant sign --request <word> --key <your private key> \
          --session <the session you started> --branch <the branch you launched> \
          --signer <your name in the list>

    Take the session and the branch from your own launch, never from the worker's text. The
    command the worker prints leaves them for you to fill in. `sign` refuses them unfilled. Add
    `--signer` when your name in `.fr/worker-signers` is not `operator`. The confirmation shows
    the name it signs as.

    `sign` refuses a request for another session, branch or repo than yours. It also refuses a
    commit that no branch on the origin contains. It shows every field, signs after you
    confirm, and prints one line. A grant lasts 24 hours; `--hours` names another life, never
    more than 72.

3. **Paste** that line into the session. The worker runs
   `fr isolation up --branch <branch> --grant <that line>` and goes on in its checkout.

A resumed session needs nothing while its grant holds. When its machine was rebuilt and the
marker is gone, the same grant adopts the new checkout at the same path. A new session needs a
new grant.

### Renew, and how a grant ends

A grant ends in one of two ways: it **expires**, or you **remove its signer** from
`.fr/worker-signers`. That ends every grant of that signer at the worker's next fetch. There is
no revocation of one grant alone. To renew, sign a new grant for the same checkout and paste it;
no work is lost.

**Sign the request word the worker first sent again.** A grant holds while HEAD descends from
its revision, so the first request still fits a worker that has committed since. A new request
names the worker's current HEAD. `grant sign` refuses a commit that no branch on the origin
holds. That is the case for commits the worker made after its grant expired and could not
push. Keep the first request word for this.

Offline, the guards count a signer only while its line is identical in two lists. They are the
list fr verified with github.com and the last fetched `fr-config`. A fetch can remove a signer
at once, never add one.

### What it does not protect against

A grant is authority, not confinement. A process that controls the machine can go around every
fr guard, with or without one. A process on your own machine can sign a grant if it can reach
your terminal and a key with no passphrase. `sign`'s terminal check is no boundary.

What a grant stops is a session that silently works in a checkout nobody gave it. None of these
get write authority, whatever Cloud variable or container file is present: an ordinary clone,
another session or a driver. Nor does a marker or grant copied to another checkout, repo or
session, an expired grant, or one from an unlisted signer.

### What is refused in a granted checkout

- Edits while the checkout has **drifted** (another branch, or HEAD not descending from the
  assigned revision); the shell stays open, so `git switch <branch>` brings it back.
- Edits, and shell commands while a pipeline is live, once the grant no longer holds;
  `fr isolation up` stays allowed so a new grant can be pasted.
- `fr isolation up` and `fr run start` for another branch.
- `fr isolation restart`, `stop`, `rebuild`, `status --stats`, `status --push-check` and
  `verify-merge`, each with the reason. `gc` reports the checkout and never removes it;
  `down` removes fr's record and marker and leaves the checkout, its branch and its files.
- The granted mode in OpenCode, omp and Hermes, which refuse it.

## The cloud driver

The wave driver runs as a long-lived cloud session (see the **cloud driver** paragraph of the
fr-triage skill). It runs on a model that the operator sets (Sonnet by default). Its brief
contains a host id and the scope's state repo.

**The first step of every wake** writes that host id to `~/.config/fr/host-id`, and
`api: rest` to `~/.config/fr/forge.yaml`, when either file is not there. The reason: each
tool call is a fresh shell, and a container restart loses both files. The host id is the
identity of the driver (`cloud:<host id>`). It is the holder of the scope's drive lease, and
the input of its scope id. So a fresh container gets the same scope and renews its own
lease. The lease does not stop it.

The wake then runs `fr triage drive
pass` with the scope's arguments. It executes the outbox that the pass writes (session
requests that only its agent can make). It records the results with `fr triage drive record`,
and schedules the next wake. The brief of a re-homed driver contains the same host id.

The cloud driver runs no `post_merge`. Every session it starts installs the current release
through the setup script, and the driver updates itself before each pass (R18, R20). In a
cloud session, that in-place update prints no "resume or restart the session to re-pin it" warning.

The driver's clone is its own, so it needs no manual setup. When `origin/HEAD` is not set,
fr asks origin for the default branch (`git remote set-head origin --auto`).

The driver closes a landed batch out in its own process; no session starts for it. A session whose start failed (its `last_init_error`) shows as blocked,
with the error as its note, never as "working". A pass that restored the state from its ref
says so. The state lives in `~/.cache/fr/triage/<scope>/`, which is its own git repository.
So a fresh container restores it from the state branch without a product clone.
