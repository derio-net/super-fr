---
title: "Install super-fr"
tldr: |
  One command installs the CLI and the plugins. This page has the release channels, what lands on OpenCode and Hermes, and the CLI-only route.
standalone_style: broadsheet
covers:
  - scripts/bootstrap.sh
  - scripts/install.sh
  - packages/fr-opencode-plugin/src/**
  - packages/fr-opencode-plugin/dist/**
  - packages/fr-harness-core/src/**
  - scripts/build-ts.sh
  - scripts/deliver-opencode-plugin.sh
  - .bun-version
reviewed: 2026-12-19 still true; quiet-cleanup-and-default only renamed scripts/release.py to release_forge.py in a code comment; 2026-12-16 still true; omp-idle-and-answers adds the core's session-binding reader for the omp idle guard, the install is unchanged; 2026-12-15 the installer delivers the plugin to omp and runs the herdr omp integration (omp-harness phase 6); 2026-12-15 the OpenCode plugin is delivered as the committed bun build in packages/fr-opencode-plugin/dist (index.js, tui/segment.js, tui/index.tsx), so a consumer install needs no bun (omp-harness phase 2, review finding p2-r1); 2026-12-15 still true; the acceptance nag asks fr whether there are rows under quiet and stealth, no install step changed (fr-branch-layout phase 8); 2026-12-13 still true; the OpenCode plugin no longer unbinds the session after an fr isolation down, and no install step changed (gc-fast-forwarded-branch); 2026-12-09 quiet-cutover phase 2, the installer's plan hook matches docs/fr as well as docs/superpowers and replaces fr's own older hook, and either root makes a repo fr-enabled for the hooks and the OpenCode plugin (R48); no install step changed; 2026-12-01 opencode-child-guard, child sessions gated via ancestors, page updated; 2026-11-28 still true; the OpenCode plugin ships a `VERSION` file and reads the old allowlist and switch only before fr 9.2 (S1 follow-ups R7), with no install step changed; 2026-11-28 the installer repeats its warnings and names the fr version at the end, warns when fr models apply refuses, and bootstrap stops on an unreadable tag (batch silent-failures); 2026-11-25 still true; the installer's rsync carries the one `plugins/super-fr/defaults/` tree, and the OpenCode plugin reads the switch on `fr-config` and `.fr/isolation-allow` first (S1 R5, R8, R15), with no install step changed; 2026-11-24 every install path installs the newest release by default; install.sh takes --version, and a clone on main installs the newest release unless --version main (fix/install-stable-by-default). 2026-11-19 the OpenCode gates and the sentinel judge in the session directory (batch consumer-followups, gh#1552); 2026-11-19 install constrained to uv.lock, devcontainer CLI pinned, plugin spawns resolved bash and gh (batch hook-hardening). 2026-11-18 OpenCode gets the shipped rules; plugin handlers follow the session directory (batch consumer-delivery)
---

# Install super-fr

## The one command

```bash
curl -fsSL https://raw.githubusercontent.com/derio-net/super-fr/main/scripts/bootstrap.sh | bash
```

This installs the `fr` CLI, registers and enables the Claude Code plugins, and installs the
rules. When OpenCode or Hermes Agent is present, it also installs their skills and slash
commands. When omp is present, it installs the plugin there too. It keeps a managed clone of this repo under `~/.cache/fr/src/super-fr`
(`FR_SRC_DIR` moves it). When you run it again, it updates that clone. To read the script
first, download it with `-o bootstrap.sh` and run `bash bootstrap.sh`.

The installer installs `fr` with the dependency versions that the release was tested with.
It exports the repo's `uv.lock` to `~/.local/share/fr/install-constraints.txt` and gives that
file to `uv tool install` as constraints. The file stays as the record of what it asked for.
If `uv` cannot export the lock, or its `tool install` has no `--constraints`, the installer
installs without constraints and prints a warning. When it installs the devcontainer CLI with
npm, it installs a pinned version. `FR_DEVCONTAINER_CLI_VERSION` sets a different one.

The installer records each warning it prints. When the install ends, it prints the `fr`
version on your path, then the warnings again under `Warnings (N):`, or `No warnings.`. If
the install fails, it prints the warnings recorded so far, and the failure line stays last.
When the installer delivers to OpenCode, it runs `fr models apply`. If that command refuses,
the installer carries on. It prints a warning with the exit code, up to 12 lines of what `fr`
said and the command to run again. If `fr` is not on your path at that step, it prints a
warning that the tier models were not applied.

For Claude Code it registers the `derio-net--super-fr` marketplace and enables
`super-fr@derio-net--super-fr` and `super-fr-dispatch@derio-net--super-fr`.

VibeKanban support was removed. An earlier install can have written two files for it, and
the installer removes them when it finds them. It prints one line for each removal:

- the `vibe_kanban` entry in `~/.claude/.mcp.json`. The other servers in that file stay.
- the bridge wrapper at `~/.local/bin/vk-bridge` (or at `VK_BRIDGE_WRAPPER_PATH`). The
  installer removes it only if its `exec` line is the one that fr wrote. It keeps any other
  file at that path.

`scripts/install.sh --install-bridge` now writes nothing and exits 2.

## Release channels

Pass `--version` after `bash -s --`. Every other flag goes to `install.sh`:

```bash
curl -fsSL https://raw.githubusercontent.com/derio-net/super-fr/main/scripts/bootstrap.sh | bash -s -- --version RC
```

| `--version` | Installs |
|---|---|
| none | the newest release `vX.Y.Z`. If no release is installable, it installs nothing |
| `RC` | the newest release candidate `vX.Y.Z-rc.N` |
| `X.Y.Z`, `X.Y.Z-RC`, `X.Y.Z-rc.N` | that release, the newest RC of it, or exactly that RC |
| `main` | `origin/main`, the development channel |

An unknown version, or a tag from before channels existed, installs nothing and lists the
installable ones. A release candidate or `main` is installed only when `--version` names it.
The `main` branch is a release candidate while a release waits for a gate, so the default
never follows it.

### From a clone

`scripts/install.sh` takes the same `--version` values:

```bash
scripts/install.sh                   # the newest release
scripts/install.sh --version RC      # the newest release candidate
scripts/install.sh --version main    # this clone, which must be main and in sync with origin/main
```

Without `--version main`, the script does not install the clone. It gives the choice to
`bootstrap.sh`, which checks the release out in the managed clone under
`~/.cache/fr/src/super-fr`. Your clone stays as it is. A clean clone that is detached exactly
at a release tag installs that tag.

If `bootstrap.sh` cannot list the release tags, it stops with exit 1 and shows the `git`
message. If it cannot read `scripts/install.sh` at a tag, it stops with exit 1 and shows the
tag and the `git` message. It never drops an unreadable tag without a message. It skips a tag
with no `scripts/install.sh`, or with no channel marker, and shows no message. If a tag was
pushed after the fetch, it skips that tag and shows a note: run it again to include the tag.
`--version main` lists no tags, so an unreadable tag does not block it.

A channel switch also removes untracked files from the managed checkout, so the
installer's preflight does not stop on them. Ignored files, such as a virtual environment, stay.

## omp

When `omp` is on your `PATH`, the installer registers its marketplace copy of this plugin with
omp. It then installs `super-fr@derio-net--super-fr`, or upgrades it when it is already
installed. When `herdr` is also on your `PATH`, it runs `herdr integration install omp`.
`--uninstall` removes only those. The plugin carries the omp extension, a committed build at
`plugins/super-fr/hooks/pre/fr-omp.js`, so an install does not need bun. The page
[Run super-fr under omp](../omp.md) covers the rest.

## OpenCode (2.x only)

The installer copies skills and slash commands when `~/.config/opencode` exists. On a fresh
OpenCode setup, set `OPENCODE_SKILLS_INSTALL=1`. The installer also delivers the super-fr
plugin as one directory, `~/.config/opencode/plugins/fr-opencode-plugin/`, and lists it in
`cli.json`'s `plugins`.

The installer copies the plugin from its committed build, `packages/fr-opencode-plugin/dist/`.
It copies three files: `index.js` (the server plugin), `tui/segment.js` (the status-line
module) and `tui/index.tsx` (the status-line entry). Each `.js` file contains the plugin code
and the shared gate code (`packages/fr-harness-core`). An install does not need
[bun](https://bun.sh). Only a change to the plugin needs bun: `scripts/build-ts.sh opencode`
makes the build again with the bun version that `.bun-version` names.

The plugin gates tools that write files outside an isolated workspace. While a pipeline is live,
it stops a base-repo shell command, and it judges the whole command line. A subagent (child
session) is gated through the session that dispatched it, and a pipeline skill a subagent runs
arms that session. It stops a push from
a branch whose PR already merged. It pins the `fr` binary for the shell. It nags once per
session about open acceptance debt. It nudges an idle run forward, and draws an fr status line
in the TUI.

OpenCode does not read `~/.claude/rules/`. So the installer also copies the shipped rules into
a `rules/` folder in the plugin directory. The plugin adds each rule to the system prompt of a
request. It adds a rule only when the prompt does not hold its text yet. It also skips a
rule when a part's `Instructions from:` header names the same rule file. The acceptance
nag, the session binding and the child claim run `fr` in the session's own directory, not in the
directory the plugin loaded from. The shell gate, the push guard, the edit gate and the
pipeline sentinel also judge in the session's own directory. If the plugin cannot read that
directory within 2 seconds, it uses the plugin directory.

OpenCode 1.x is not supported. `fr` reports a 1.x session as one that it cannot read, and
tells you to upgrade.

Both gates find their own `git` from `FR_GIT_CANDIDATES`. They do not trust the `PATH` that
the OpenCode server inherited. If git cannot be found, the edit gate lets the edit through,
because it cannot name a repository to judge. The shell gate stays closed for a live
pipeline, because it cannot confirm the workspace marker. The plugin gives one warning at
load when no git candidate is executable, so that pass-through is never silent.

The plugin runs `bash` (for the status line) and `gh` (for the push guard) only from an absolute `PATH`
entry. A relative entry can point into the repo, so the plugin does not use it.

## Hermes Agent

The installer copies skills and wires hooks and rules when `~/.hermes` exists. On a fresh
setup, set `HERMES_SKILLS_INSTALL=1`. What lands where is on the
[Hermes page](hermes.md).

## Just the CLI

```bash
uv tool install 'git+https://github.com/derio-net/super-fr#subdirectory=packages/fr'
```

This gives you `fr` without the plugins. That is enough to read and edit plans and to run
the acceptance matrix, but not to run `/fr-goal`.

## Uninstall

`scripts/install.sh --uninstall` removes the Claude Code rules, fr's worktree hooks, the
`vibe_kanban` MCP entry and an fr-written bridge wrapper. It also removes the OpenCode
skills, commands, agents and plugin, and the Hermes hooks, rules and skills.

It leaves the Claude Code plugin registration in `~/.claude/settings.json` in place. It also
leaves the marketplace entry in `~/.claude/plugins/known_marketplaces.json` and the
marketplace clone `~/.claude/plugins/marketplaces/derio-net--super-fr/`. The managed clone
`~/.cache/fr/src/super-fr` and the `fr` CLI stay too. Remove those by hand. If you installed with the one-liner and have no checkout,
the script is in the managed clone:

```bash
bash ~/.cache/fr/src/super-fr/scripts/install.sh --uninstall
```

Requirements are listed on [Components and requirements](components.md).
