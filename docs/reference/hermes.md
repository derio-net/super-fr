---
title: "Run super-fr under Hermes Agent"
tldr: |
  What the installer puts in a Hermes home, how the isolation guards work there, and how model bindings and phase dispatch differ from Claude Code.
standalone_style: broadsheet
covers:
  - packages/fr/src/fr/commands/hermes_cmd.py
  - packages/fr/src/fr/hermes.py
  - .hermes/config.snippet.yaml
  - plugins/super-fr/hooks/hermes/**
  - HERMES.md
---

# Run super-fr under Hermes Agent

super-fr runs on three agent harnesses: Claude Code, OpenCode and
[Hermes Agent](https://github.com/NousResearch/hermes-agent). The skills are the same
everywhere. What is different is how they are installed and how enforcement is wired.

## Install

The installer does this by itself when `~/.hermes` exists. To force it on a fresh Hermes
setup, run this from a checkout of this repo:

```bash
HERMES_SKILLS_INSTALL=1 bash scripts/install.sh
```

| What | Where | Notes |
|---|---|---|
| Skills | `~/.hermes/skills/fr/<name>/SKILL.md` | invoked as `/fr-goal`, `/fr-plan` and so on |
| Rules | `~/.hermes/SOUL.md` | a delimited `<!-- super-fr:rules START/END -->` block; text outside it is never touched |
| Hooks | `~/.hermes/super-fr-hooks/` | a copied tree; `config.yaml` `hooks:` entries point at it |
| Approvals | `~/.hermes/shell-hooks-allowlist.json` | pre-recorded so runs without a terminal register the hooks without a prompt |

A tested subcommand, not the shell, does the parts that edit your Hermes config. The inverse
subcommand undoes each part:

```bash
fr hermes install   --source <super-fr checkout> [--home ~/.hermes]
fr hermes uninstall --source <super-fr checkout> [--home ~/.hermes]
```

`scripts/install.sh --uninstall` calls the second and removes `~/.hermes/skills/fr`. Only
super-fr's own files are touched. `--home` defaults to `$HERMES_HOME`, then `~/.hermes`.

## Enforcement

Hermes accepts a Claude-Code-style block decision. So super-fr ships Hermes versions of the
isolation guards (`plugins/super-fr/hooks/hermes/`), which share the decision library of the
Claude Code hooks. The Claude Code shell guard acts only while a pipeline is live. The Hermes
shell guard judges by the workspace marker, on every git or gh change.

The guards gate edits (`write_file`, `patch`) and shell commands (`terminal`,
`execute_code`: git and gh changes outside isolation, and pushes to a merged PR's branch). A
first-turn hook shows open acceptance debt. The escapes are unchanged:
`fr isolation up`, `.fr/isolation-allow` (before fr 9.2, the older `.fr-isolation-allow`
while it is absent), and `FR_BASE_OK=1`. The
[fr-isolation](../explainers/fr-isolation.md) explainer explains the rule.
`fr hermes install` also writes a `VERSION` file beside the hook tree. The hooks read it to
learn whether fr 9.2 has ended the old forms (the old allowlist and the old switch).

The approval guard (`hermes/fr-approval-guard.sh`) refuses some `gh` commands to a session on
an fr run. These merge a PR, mark one ready, add `approved-fr`, `preapproved-fr` or a gate's pass
label, or remove a gate's hold. The guard refuses when the session's directory lies in an fr
workspace, or when any line of the command starts with a `cd` into one. A Cloud worker's
checkout adopted with a worker grant is no workspace on Hermes, which refuses that mode. Hermes records no pipeline or binding per session, so where a command runs is how the
guard tells a session on a run. It does not work out which directory each line runs in: with one
workspace among them, it refuses. It reads a `cd` to a plain or quoted path, also with a leading `~`
or `$HOME`. It does not see one with an option (`cd -P`, `cd --`), an escaped space or another
variable, or one relative to an earlier `cd`. These steps are the operator's. To have an orchestrator run one when you ask,
run it from outside any checkout, with no `cd` into a workspace. In a base clone the shell guard refuses the plain forms
`gh pr merge`, `gh pr ready` and `gh pr edit`. It does not know `gh api`, `gh label` or a `gh` with
an option before `pr`.
[Merge protection](../merge-protection.md#what-a-session-on-a-run-may-not-type) lists every
refused form.

## Models and phase dispatch

super-fr ships no Hermes model bindings. `fr models resolve --harness hermes --tier <t>`
prints nothing until you bind one. So on its first run, `fr-goal` asks which model to use for
each tier, and saves the answer with `fr models set`.

`fr-goal` hands each plan phase to a subagent with `delegate_task(goal, context)`. A Hermes
subagent starts with a fresh conversation, so the whole brief travels in `context`.

Do you work on this repo with Hermes? [HERMES.md](../../HERMES.md) is the project context
file. It outranks `AGENTS.md`, so read both.
