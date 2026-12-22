---
title: "Components and requirements"
tldr: |
  The packages super-fr is made of, what each one does, and what has to be installed and logged in before it works.
standalone_style: broadsheet
covers:
  - packages/*/pyproject.toml
  - packages/fr-opencode-plugin/package.json
  - packages/fr-harness-core/package.json
  - plugins/*/.claude-plugin/plugin.json
reviewed: 2026-12-21 `.fr/profiles.yaml` is named in its configuration space, and `fr init scaffold` writes the services under `repo` only (docs-placement-accuracy); 2026-12-16 herdr-core-runner, fr-herdr also registers the herdr-core runner; 2026-12-15 the OpenCode plugin's shared gate code moves to a new package, fr-harness-core (omp-harness phase 2); 2026-11-25 the profile declarations are `.fr/profiles.yaml` (S1 R9); 2026-11-20 Python 3.14 is the floor, and uv downloads it when the host has none (ci-single-python). 2026-11-19 still true; the plugin lock overrides glob and minimatch, no component changes (batch hook-hardening). 2026-11-14 VK support removed; the fr-vk package and its MCP requirement are gone
---

# Components and requirements

## What is in the repository

| Package | What it is |
|---|---|
| `fr` | The CLI: the plan-as-folder engine, tracking on GitHub, GitLab and Gitea, isolation, the run cursor, the acceptance matrix, triage, and `fr hermes` |
| `fr-dispatch` | The runner protocol and tick framework, a library that knows no particular runner |
| `fr-cncd` | The `cncd` runner: a thin HTTP adapter that hands a plan's phases to a cncd daemon's ledger |
| `fr-herdr` | The herdr and herdr-core runners ([herdr control sessions](../herdr-control-sessions.md)): start `fr triage batch dispatch` runs in a herdr tab or an hc terminal |
| `fr-claude-cloud` | The claude-cloud runner: the mailbox the cloud wave driver's agent uses to create, message and archive Claude Code cloud sessions |
| `fr-opencode-plugin` | The OpenCode 2.x plugin: edit and shell gates, push guard, acceptance nag, idle nudge, `fr` pin and a status line |
| `fr-harness-core` | The gate code the TypeScript harness plugins share: the decisions over plain values, with no harness types |

`plugins/super-fr` and `plugins/super-fr-dispatch` are the Claude Code plugins that carry the
skills, rules and hooks. `plugins/super-fr/hooks/hermes/` holds the Hermes ports of the
isolation guards and the merged-PR push guard. Runners register through the `fr.runners`
entry-point group. So to add a runner, you do not edit `fr-dispatch`.

## Requirements

- The [superpowers](https://github.com/obra/superpowers) plugin. super-fr wraps its
  brainstorming, test-first and review skills.
- Your repo's forge CLI, logged in: [`gh`](https://cli.github.com/) (the default),
  [`glab`](https://gitlab.com/gitlab-org/cli) or [`tea`](https://gitea.com/gitea/tea).
  The `forge:` service in `.fr/profiles.yaml`, in the repo's configuration space (on
  `fr-config` under quiet), selects the CLI. When that is absent, the git remote selects it.
- Docker, for the default devcontainer isolation. A host without Docker can isolate with
  a worktree alone (`FR_ISOLATION_TARGET=worktree`).
- [uv](https://docs.astral.sh/uv/), for the `fr` CLI. `fr` needs Python 3.14 or newer. When the
  host has no such Python, uv downloads one.
- `git`, `jq` and `rsync`: the installer checks for them first and names any that is absent.
- The `devcontainer` CLI, for the default isolation. The installer tries to install it with
  `npm` when it is absent.

## Services

`.fr/profiles.yaml` can declare three services: `forge:`, `ci:` and
`tracking:`, each with a `type` and optionally a `host`. `fr services` (add `--json` for
machines) prints what fr resolved and from where. The file is in the repo's configuration
space. Under quiet that is the `fr-config` branch, where you add them by a pull request (see
[fr-init](../explainers/fr-init.md)). Under `repo` it is the product checkout, where
`fr init scaffold --ci ... --tracking ...` writes them.

`auto` detects them, and a detection with no clear result exits 2 and names the
flag to pass. `ci: none` means that the local suite is the gate. `tracking: none` means that
no issues are filed, so `fr apply --yes` and `fr triage batch dispatch --yes` stop with an
error. Jenkins and Jira are not supported yet.

## Self-hosted forges

For a self-hosted GitLab, declare `forge: {type: gitlab}` and nothing else. The host comes
from the repo's own git remote. Add `host:` only when the remote's hostname is not the API
host you want. fr passes the resolved host to `glab` as `GITLAB_HOST`. So
`glab auth login --hostname <host>` must already hold a token for it.

fr passes a declared GitHub Enterprise `host:` to `gh` as `GH_HOST`. It stops with an error
for a host that `gh` is not logged into. `tea` is not pointed at a self-hosted host yet. fr
gives a warning when a Gitea `host:` is declared, and leaves the host to `tea`.

Sometimes no repo exists to read config from. Then fr reads the forge from the path of a bare
URL (`/-/merge_requests/` is GitLab, `/pulls/` Gitea, `/pull/` GitHub). A bare `/issues/N` stays
ambiguous by design.
