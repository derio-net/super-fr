---
title: "Stations and host bindings: who staffs a repo's work on this host"
tldr: |
  Every step of a workflow names a station. A repo says which stations it has and which
  access each needs. A file on your host says which runner, harness and model staff them.
  `fr hosts check` names every binding that cannot work, before any session starts.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/stations/**
  - packages/fr/src/fr/isolation/mode.py
  - packages/fr/src/fr/commands/hosts_cmd.py
  - plugins/super-fr/defaults/stations/**
---

## What a station is

Each step of a shipped workflow names a station: `product-owner`, `architect`, `developer`,
`reviewer` or `engine`. A station is a role. It says what the work needs, not who does it.

Two files describe stations, and one command checks them against each other:

- the repo's stations file says which stations the repo has and which access each needs;
- the host file says who staffs those stations on one machine;
- `fr hosts check` reads both and names every binding that cannot work.

Nothing is dispatched from these files yet. They declare. A later change routes work by them.
Two keys of the host file already act: `isolation:` and `slots:`.

## The repo's stations

fr ships the five stations its workflows use. Their needs are:

| Station | `requires:` |
|---|---|
| `product-owner` | `git` |
| `architect` | `git` |
| `developer` | `git`, `tests`, `scm` |
| `reviewer` | `git`, `tests` |
| `engine` | `git`, `tests` |

A repo changes or adds stations in `stations.yaml` in its configuration space:

```yaml
schema_version: 1
stations:
  developer:
    requires: [git, tests, scm]
    profile: dev
    limit: 2
  ops:
    requires: [network]
    profile: admin
```

Each station takes three keys, all optional:

- `requires:` the capabilities the work needs. They come from a closed set: `git`, `tests`,
  `scm`, `browser`, `network`, `devcontainer`.
- `profile:` the isolation profile its sessions run in, one of the repo's
  `.devcontainer/<profile>/` directories. Without it the station uses the profile
  `fr isolation up` would pick: the `default:` of `.fr/profiles.yaml` when the repo has
  it, else the only one. A repo with no profiles needs none.
- `limit:` the most sessions of this station at once in one space, a whole number of at
  least 1.

A repo entry replaces the shipped station of the same name whole. A new name adds a
station. A shipped station the file does not name stays as shipped. In the example,
`developer` now runs in `dev`, two at a time, `ops` is new, and the other four are unchanged.

An unknown key, a repeated key, an unknown capability or a wrong type is an error. It names
the file and the field.

### Where the file lives

Under the **quiet** placement it is `.fr/stations.yaml` on the `fr-config` branch. Edit it
in the `fr-config` worktree and land it by pull request.

Under the **stealth** placement it is `<target>/.fr/stations.yaml` on the tracking repo's
`<branch>-config` branch.

Under the **repo** placement it is `.fr/stations.yaml` in the checkout. A shallow or
single-branch clone of such a repo looks like one of a quiet repo. So fr refuses both (see
below).

`.fr/profiles.yaml`, the profile declarations, is in the same place under each placement.

### It is guarded

The stations file decides which access a session gets. So under quiet and stealth fr reads
it only from the fetched tip of the configuration branch. The forge must also enforce the
pull-request rule on that branch. Under quiet, an owner's grant for one commit counts too
(`fr settings trust`).

On a branch that is not protected, fr uses the shipped stations. It says once, on stderr,
that it ignored the file and why. When fr cannot tell, it refuses: a tip it cannot fetch and
protection it cannot read are errors, never "no file". A configuration branch that does not
exist yet declares nothing, so the shipped stations apply. Under stealth, a missing local
clone does not count as that: fr asks the tracking repo.

Under quiet and stealth fr never reads a copy in a worktree that is not on the tip. Under
quiet, a checkout with no `fr-config` worktree gets the same answer, if the clone fetched every
branch. Under stealth, a missing configuration clone is an error while its protected branch
exists. The error names the command that makes the clone again. On an unprotected branch fr
says that it cannot tell what the branch holds, and uses the shipped stations. A host file
still makes the check exit 2 there, because fr cannot read the profile declarations.

The rest of this section is about quiet and `repo`. Under stealth the file is in the tracking
repo, so the shape of the product clone does not matter.

A shallow clone, or one set to fetch a single branch (`git clone --single-branch`), may lack
the branch that holds the file. When it lacks that branch, fr exits 2 and prints the commands
that fetch the rest. That holds under the repo placement too, and even when the checkout has a
`.fr/stations.yaml`: if the repo is quiet, nobody reviewed that copy. In CI, check out with
`fetch-depth: 0`.

fr looks for these branches on the remote called `origin`. A clone that has remotes but none
of that name is refused as well. fr prints the `git remote rename` that fixes it.

fr cannot detect a full clone that is set to fetch every branch but has fetched only one
(`git fetch origin main`). It takes a quiet repo for a `repo` one there. So it uses the
checkout's `.fr/stations.yaml` when there is one, reviewed or not, else the shipped stations,
and says nothing. Run `git fetch origin` first.

## The host file

The host file is `hosts.yaml` beside fr's other host files: `$XDG_CONFIG_HOME/fr/hosts.yaml`,
else `~/.config/fr/hosts.yaml`. It is never in a repo.

```yaml
schema_version: 1
spaces: [example-org/demo, example-org/track@main]
profiles: [dev]
isolation: devcontainer
slots: 4
bindings:
  developer:
    - {runner: herdr, harness: claude-code, model: claude-sonnet-5}
    - runner: herdr-core
      harness: opencode
      model: prov/std
      provides: [git, tests, scm]
      spaces: [example-org/demo]
  reviewer:
    - {runner: herdr, harness: opencode, model: prov/std}
```

- `bindings:` maps a station to a list. The first binding is used. The rest are its
  fallbacks, in order.
- `runner:` names an installed `fr.runners` entry point. `harness:` is an fr harness id, so
  `claude-code`. `model:` is for the station's own session.
- `provides:` lists what the binding provides. Without it, the runner's declared
  capabilities count.
- `spaces:` on a binding limits it to some of the host's spaces. In another repo the check
  skips it and says so.
- `profiles:` lists the profiles this host can enter.
- `isolation:` is how a new workspace on this host isolates, `devcontainer` or `worktree`
  ([A host without docker](#a-host-without-docker)). Without it nothing changes.
- `slots:` is the most agent sessions on the host at once
  ([Host capacity](host-capacity.md)).
- `spaces:` lists the spaces the host serves: `<owner>/<repo>`, or `<owner>/<repo>@<branch>`
  for a stealth tracking branch.

`model:` is the model of the station's session. `fr models` still picks the model of each
agent that session starts. Neither file overrides the other.

### A host without docker

A host with no docker says so once:

```yaml
schema_version: 1
isolation: worktree
```

Every new workspace on the host is then a host worktree, also in a session that another
program started. A herdr-core terminal, for example, does not get the environment of the
driver, so a variable you export never reaches the session. This file does.

- `FR_ISOLATION_TARGET` wins over the file, for the one process that has it.
- A host worktree has the host's own environment and no profile's access. So `fr isolation up
  --profile <name>` is refused on such a host. The message names the two values of
  `FR_ISOLATION_TARGET` that settle it. With no profile named, fr uses the host worktree and says on
  stderr which profiles of the repo do not apply.
- A workspace that exists keeps the mode it was made in. When it is a host worktree, a named
  profile is refused, also with `FR_ISOLATION_TARGET=devcontainer`: remove the workspace first.
  With `FR_ISOLATION_TARGET=worktree` you accept a workspace without that profile's access.
- When fr cannot read or use the file, each command that must pick a mode stops and names it.
  Examples are `fr isolation up`, `fr run start` and `fr triage batch adopt` for a new
  workspace, and `fr isolation gc`. With `FR_ISOLATION_TARGET` set, fr
  does not read the file for this.
- An fr older than this key refuses a host file that has it. Upgrade fr on the host first.

## fr hosts check

`fr hosts check` prints one line per binding with its verdict. It checks the first binding
and every fallback the same way. It refuses a binding when:

- the repo has no such station;
- the station is `engine`, whose steps fr runs itself;
- the runner is not installed or cannot be loaded;
- the runner cannot message its sessions (it has no `SessionMessenger`);
- the runner says it cannot start the harness;
- the binding does not provide a capability the station requires;
- the repo does not have the station's profile, or the host does not list it;
- the station names a profile, and the host has `isolation: worktree`;
- the station names no profile, and fr cannot tell the default one;
- the profile's `reach:` is malformed;
- the model's provider no longer serves it.

Each refusal names the station, the binding's place in the list, and what to change. Every
problem of every binding is reported in one run.

Each model is probed through `fr models`' probe and its cache. `--fresh` bypasses the cache.
A model that could not be probed is `unprobed`, with the reason. That happens when the harness
has no probe, as for Claude Code, or when the probe gave no verdict. `unprobed` is never ok,
and it is not by itself a refusal.

The report also says:

- which stations nobody staffs on this host (never `engine`). Another host may staff them.
- whether this repo's space is one the host serves. Under stealth the space is the tracking
  ref.

These two lines are information, not refusals.

Exit 0 when no binding is refused, 1 when one is, 2 when a file is malformed or cannot be
read safely. With no host file it says that nothing is bound, names the path, and exits 0. It
still reads the repo's stations first. So a bad stations file is an error in CI too, when fr
uses that file. On an unprotected configuration branch fr ignores the file, says so, and does
not check it. `--json` prints the same report as data. The check writes no repo file and starts no session.

## reach:

A profile in `.fr/profiles.yaml` may list `reach:`, the network endpoints work in it
needs. Each entry is `<host>:<port>`: a DNS name, an IPv4 address or a bracketed IPv6
address, and a port from 1 to 65535. No scheme, path or wildcard. An empty list says the
profile needs none.

```yaml
profiles:
  dev:
    purpose: day-to-day work
    reach: [api.example.com:443, "[2001:db8::1]:22"]
```

`fr validate artifacts` reports a malformed entry, naming the profile and the entry. Under
quiet and stealth it reads the local configuration worktree. In a clone without one it reads
the configuration branch as last fetched. When it cannot read that branch, it says that the
configuration was not validated.
`fr hosts check` refuses the bindings of a station whose profile has one. Nothing connects to
these endpoints yet.

On an unprotected configuration branch the profile reader drops `reach:` with the other
guarded keys and says so. There only `fr validate artifacts` sees it.
