---
title: "fr-init: Teaching a Repo How to Run Isolated"
date: 2026-11-11
draft: false
tldr: |
  An isolated workspace needs to know what to install and which credentials to let in.
  fr-init scans your repo, asks you the few things a scan cannot answer, and writes
  one or more devcontainer profiles, with the secrets themselves kept off the repo.
standalone: true
standalone_style: broadsheet
covers:
  - plugins/super-fr/skills/fr-init/SKILL.md
  - packages/fr/src/fr/commands/init_cmd.py
  - packages/fr/src/fr/commands/services_cmd.py
reviewed: 2026-12-21 `fr settings init --stealth` only writes a stealth target's settings, and stealth is chosen per run (review p4-r1); 2026-12-21 the placement section states the defaults of `fr settings init` (no settings reads as `repo`; quiet only on a fresh origin; product settings with no origin; `--quiet`, `--repo`, `--stealth` explicit; a repo with fr inputs moves with `fr placement move --to quiet`); the worked example and the hand-back lead with quiet, where scaffold commits nothing and the declarations are on `fr-config` (docs-placement-accuracy); 2026-12-19 settings init, not scaffold, sets up quiet on a fresh origin (R39); 2026-12-16 still true; omp-subagent-model says the fr-init interview uses omp's ask in an interactive session, which this page does not describe; 2026-12-15 still true; omp-harness phase 6 adds omp sentences to the harness clauses of the skills this page covers and changes none of the behaviour it describes; 2026-11-28 before fr 9.2 scaffold still adds to the old declarations file and from 9.2 it refuses and names the migration (S1 follow-ups R2); 2026-11-25 profile declarations move to `.fr/profiles.yaml` in the configuration space (S1 R9); 2026-11-19 batch docs-wording changes help text and docstrings only (bracketed help renders, first lines shortened for STE, `fr ops gate` hint names the full scaffold command); still true; 2026-11-13 init's writers refuse in a stealth workspace (placement-resolver p4-r3)
---

<!-- site:illustration crib -->

## Why is the profile the contract?

[fr-isolation](fr-isolation.md) runs every build inside a container, and a container has
to be built from something. A **profile** is that something: a devcontainer definition
committed under `.devcontainer/<profile>/`, plus a record of which secret *names* the
profile expects, in `.fr/profiles.yaml` in the repo's configuration space (on `fr-config`
under quiet). The values never enter the repo. They live in a file on your machine,
`~/.config/fr/secrets/<repo>/<profile>.env`, and fr passes them to the container when it
starts.

You reach for fr-init when a repo has no profile yet, or when you want a second one. The
usual trigger is a hard stop: in devcontainer mode, `fr isolation up` has nothing to
build and the brainstorm will not start without one. (A docker-less host that sets
`FR_ISOLATION_TARGET=worktree` isolates with the worktree alone and does not need a
profile.)

Unlike most fr skills, this one is interactive on purpose. What credentials a run may see
is a decision that belongs to you, so the skill is exempt from the unattended contract.
Inside an [fr-goal](01-fr-goal.md) run, a missing profile pauses the run, you do the
interview, and the run resumes.

## Where should fr put its records?

Scaffolding profiles does not choose a placement; `fr settings init` does. A repository
with no settings reads as `repo`: fr's records and configuration on the product branches.

- **Quiet, on a fresh repository.** Run `fr settings init` with no flag, before adding any
  fr configuration. On a fresh repository (one with an `origin` whose default branch holds
  no fr records, product settings or fr configuration, and that has no `fr` or `fr-config`
  branch yet) it sets up quiet: it pushes the orphan `fr-config` branch holding
  `.fr/settings.yaml` with `placement: quiet`, and the `fr` branch for records, and lists
  any remaining setup, such as the protection rule `fr-config` needs.
- **No `origin`.** The same command writes product settings (`repo`) and says why.
- **Explicitly.** `--quiet` and `--repo` (settings and records on the product branches)
  choose the placement themselves.
- **Stealth.** Stealth is chosen per run (`fr isolation up --stealth
  <tracking-repo>@<branch>`, or fr-goal's `mode=stealth`), never by a repository setting.
  `fr settings init --stealth <tracking-repo>@<branch>` only writes a stealth target's
  settings file on the tracking repository's `<branch>-config` branch.
- **An existing repository.** On a repository that already holds fr records or
  configuration, the unflagged command refuses. Placements do not change automatically:
  `fr placement move --to quiet` carries its fr settings, configuration and records.

## What does a worked example look like?

A Python repo with a Node front end, where you want a day-to-day profile and a separate
one that can deploy:

```bash
fr init scaffold --repo . --profile dev --purpose "day-to-day development" \
    --tool uv --tool node --default
fr init scaffold --repo . --profile admin --purpose "deploys and forge writes" \
    --secret GH_TOKEN --secret KUBECONFIG_B64
```

Under quiet, scaffold writes nothing and exits 2. The profile's declaration belongs in
`.fr/profiles.yaml` on `fr-config`, where a change is a pull request, and scaffold does not
open one. Instead it prints the two files: the full `.fr/profiles.yaml` to propose on
`fr-config`, with your profile merged into what the branch holds, and the
`devcontainer.json` to commit to the product. Merge the first profile's pull request before
you scaffold the next one, because each call builds on what `fr-config` holds on the forge.
It prints no files when it cannot reach the origin, when the `.fr/profiles.yaml` on
`fr-config` cannot be used, or when `fr-config` has none and the product still holds one. It
says what to fix first.
Under stealth, scaffold refuses and prints neither (see below).

Under the `repo` placement, the first call writes `.devcontainer/dev/devcontainer.json`,
adds the profile to `.fr/profiles.yaml`, marks it the default, and commits both. Before
fr 9.2, a repo that has not migrated yet keeps its declarations in
`.devcontainer/fr-profiles.yaml`, and scaffold adds to that file until
`fr migrate artifacts --yes` moves it. From fr 9.2, scaffold refuses to work with that
old file. It tells you to run `fr migrate artifacts --yes` first. The second adds
a profile that expects two secret names. For each secret, scaffold writes a commented
placeholder into the host-only env file and never overwrites a value you have already
put there.

Then fill the placeholders (under quiet, write that file yourself), and start a workspace:

```bash
$EDITOR ~/.config/fr/secrets/<repo>/admin.env
fr isolation up --branch feat/something --profile admin
```

Leaving `--profile` off uses the default, which is why the default should be the
least-privileged one: that is what unattended runs get.

## What does the skill do, in order?

**1. Scan first.** Before asking anything it reads what the repo already says. It reads
manifests and lockfiles for languages, CI workflows for what gets installed, any existing
`.devcontainer/` and the origin remote for the forge. It reads `.env*` patterns and CI
secret names for the credential surface, and the Makefile or scripts for how people run
things here. The interview confirms and fills gaps; it never asks something the scan answered.

**2. Interview, at most four questions a round.** An unanswered round is a stop, not a
prompt to guess. The topics:

- the **backend**: GitHub, GitLab or Gitea (skipped when the remote makes it obvious;
  for a self-hosted host, the skill confirms it with you and passes it as `--host`);
- the **profiles** you want: one `dev`, or a split such as read-only for review and admin
  with deploy credentials. Profiles differ by credentials first and tools second;
- the **tools** to install, checked against the set `fr init scaffold --help` lists
  (`docker-in-docker`, `go`, `java`, `kubectl`, `maven`, `node`, `python`, `rust`,
  `terraform`, `uv`). For Java, confirm the major version, because scaffold's own
  detection reads only version files and the Project Object Model (POM);
- the **secret names** per profile. Names only, never values. It does not ask for a
  forge token by default: push and pull request creation run on the authenticated host,
  so the container needs none for the standard pipeline;
- the **working patterns**, the test, build and run commands worth recording as the
  profile's purpose.

**3. Scaffold.** One `fr init scaffold` call per profile, as above. A tool is
`<tool>` or `<tool>@<version>`, and scaffold refuses an unknown tool; `--feature <ref>`
takes a raw devcontainer feature for a toolchain the list lacks. Scaffold adds the forge
CLI that matches the backend. For a non-GitHub forge, pass `--backend` (and `--host` for a
self-hosted instance) on every call.

**4. Hand back.** The skill tells you which placeholder files to fill, and what to
commit: `fr isolation up` builds from the committed tree. Under `repo` scaffold has already
committed the profile, except when `.devcontainer` is git-ignored: then it warns and commits
nothing. On the quiet placement scaffold wrote nothing: commit the `devcontainer.json` it
printed, and merge the `fr-config` pull request that declares the profile.

Add `--no-commit` to write the files only, for example when you must open a pull request
to get them onto a protected branch. In a stealth workspace (a run whose records live in a
separate tracking repository) `fr init scaffold`, `fr init agents` and `fr init
validator-wrapper` refuse before writing anything: no fr file
may reach a stealth target.

## Which services does the repo record?

`.fr/profiles.yaml`, in the configuration space, also records three services for the repo: `forge`, `ci`
and `tracking`, each with a type and an optional host. `fr services` prints what resolved
and where each value came from (`--json` for machines). Scaffold takes
`--ci none|github-actions|gitlab-ci|gitea-actions|auto` and
`--tracking none|github|gitlab|gitea|auto`. When `auto` cannot decide, it exits 2 and
names the flag to pass, and you re-run it explicitly instead of accepting a guess.

## What does fr-init not do?

- fr-init sets up *how* fr isolates work, not whether a run is safe. The credentials you
  grant a profile are the credentials its runs can use.
- Adding a profile later is one more `scaffold` call; the per-profile folder layout
  needs no migration.
- It writes no secret values. If the env file is empty, the container simply gets no
  secrets, which is normal for a default profile.

## Where do you go next?

- [fr-isolation](fr-isolation.md) uses the profile you just made.
- [fr-brainstorming-and-plan](fr-brainstorming-and-plan.md) is where most runs start once
  a profile exists.
