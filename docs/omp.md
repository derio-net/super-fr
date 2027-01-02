---
title: "Run super-fr under omp"
tldr: |
  What the installer puts in an omp home, what the omp extension enforces and what it only partly covers, how phases reach a subagent, and what herdr needs.
standalone_style: broadsheet
covers:
  - packages/fr-omp-extension/**
  - packages/fr-harness-core/**
  - packages/fr/src/fr/harness/parity.yaml
  - packages/fr/src/fr/harness/long_commands.py
  - packages/fr/src/fr/run/omp_store.py
  - packages/fr/src/fr/usage/readers/omp.py
  - packages/fr-herdr/src/fr_herdr/omp.py
  - plugins/super-fr/hooks/pre/**
  - scripts/install.sh
---

# Run super-fr under omp

super-fr runs on four agent harnesses: Claude Code, OpenCode, Hermes Agent and omp. The skills
are the same everywhere. This page covers what is different on omp: how it is installed, which
guards work, and where a guard is only partial.

<!-- site:illustration st2-cell -->

## Install

The installer does this by itself when `omp` is on your `PATH`. Run it from a checkout of this
repo:

```bash
scripts/install.sh
```

The installer first copies the plugin into its own marketplace directory. From that copy it builds
a second one for omp, `~/.cache/fr/omp/marketplace`, which holds only `super-fr`. It then
registers that directory with omp and installs `super-fr` from it. Run it again to upgrade. The
upgrade names only `super-fr@derio-net--super-fr`, because `omp plugin upgrade` takes plugin names
as targets. So other omp plugins are left alone. When omp refuses a marketplace add or a plugin
install, it still exits 0. So the installer lists both again afterwards and warns by name when
either is absent. A step that fails warns and never fails the install. The plugin name is
`super-fr@derio-net--super-fr`.

`scripts/install.sh --uninstall` removes that plugin and that marketplace from omp, and deletes
`~/.cache/fr/omp/marketplace`. It does nothing else to omp.

When `herdr` is also on your `PATH`, the installer runs `herdr integration install omp`. That
command needs the directory `~/.omp/agent/extensions`, so start omp once first. Without it,
herdr shows an omp pane as idle all the time. The uninstall removes the herdr integration only
when the installer added it. An integration that you installed yourself stays.

The installer writes no `RULES.md` into omp. omp reads a rule file only when it has
a description or `alwaysApply`. The super-fr rules have neither. So the extension adds
the five rules to the system prompt of each session itself.

## Upgrades and open sessions

omp keeps each plugin version in its own directory, named after the version, and deletes the old
one when it upgrades. An open session keeps the directory it started with. So in the copy for omp
the version is always `current`, in the catalog and in `plugin.json`, and the plugin always sits
in the same directory:
`~/.omp/plugins/cache/plugins/derio-net--super-fr___super-fr___current`. The real release is in
the copy's `hooks/VERSION`, and the extension reads its release from there. omp's own "upgrade
all" compares versions, and `current` always equals `current`, so only the installer upgrades
super-fr. If you add the GitHub marketplace to omp yourself, you get a versioned directory again.

An upgrade under an open session on that directory changes the agents and the skills at once: the
session's next `fr-spec-reviewer` or `fr-phase-executor` dispatch uses the new agent file. The
extension does not change. The guards and the rules in force stay those of the release the
session loaded, and every subagent of the session gets those rules, also while omp replaces the
directory. The session keeps working. By its next tool call or turn, the status line adds a
notice:

```text
fr <installed> installed, guards from <loaded>: /reload keep when convenient
```

Type `/reload keep` when it suits you. omp then runs the new extension in the same session: the
guards, the rules and the status line come from the installed release, and the notice goes. The
session keeps its conversation and its workspace binding. The new guards apply at once, and the
model gets the new rules with its next turn. When the text of a rule changed, that turn rebuilds
the prompt cache once. When none did, `/reload keep` keeps the cache. omp holds back its own
changes to the system prompt and the tool list then, such as an edited `AGENTS.md`, until the
cache refreshes. Plain `/reload` applies those at once too. Until a reload, a guard fixed in the
new release does not apply to that session.

When the status line warns that the pipeline is not armed, it shows no notice. A reload would
lift that refusal without arming the pipeline, so restart omp and load the skill again instead.

### The move to the fixed directory

An install made before this used the versioned directory. The installer moves it by itself: it
removes the marketplace from omp, adds the copy and upgrades the plugin. omp then deletes the
versioned directory. A session that was open during that install started on it. Every dispatch of
an fr agent then fails there with `Unknown agent "fr-spec-reviewer"` (or the agent it named),
until the session recovers. Repeating the dispatch alone does not help. The installer prints how
such a session recovers, on that install only:

- Type `/reload keep` in it. That restores the agents, the skills, the extension and its rules.
  The extension that handles this one reload is still the old one, and it drops the session's
  workspace binding. So have the session run `fr isolation up --branch <its branch>` afterwards.
  That changes nothing in the workspace and binds the session again. Later reloads keep the
  binding.
- With no operator there, the agent reads `skill://fr-goal` and repeats the dispatch that failed.
  omp reads its plugins again when it reads a skill, so the dispatch now runs. Nothing ran the
  first time, so repeating it is safe. But this does not reload the extension: the session still
  runs the old one, whose directory is gone, so its subagents start without fr's rules until the
  session is reloaded with `/reload keep`.

When a part of the move fails, the installer warns by name, leaves the plugin in omp as it was and
prints no steps, because omp still has the versioned directory. The install that finishes the move
prints them.

A dispatch that lands while omp replaces the directory may still fail. Repeat it.

## What omp loads

omp reads four things from the installed plugin:

- the skills, so `/skill:fr-goal` and the other skills work as they do elsewhere;
- the agents, `fr-phase-executor` and `fr-spec-reviewer`;
- the rules, through the extension (see above);
- the extension, one bundle at `hooks/pre/fr-omp.js`.

The extension is the omp counterpart of the Claude Code hooks. Its source is
`packages/fr-omp-extension`. It shares its decisions with the OpenCode plugin through
`packages/fr-harness-core`, so both gates give the same answer to the same command.

## What the extension enforces

`fr harness parity` lists every surface and its state on each harness. The states for omp are
below. A surface that is `partial` works, but one part of it is not proven or not reachable.

| Surface | State on omp |
| --- | --- |
| Edit gate (`write`, `edit`, `ast_edit`) | enforced |
| Shell gate (`bash`, the operator's own shell command) | enforced |
| Merged-PR push guard | enforced |
| Approval guard (merges, readies and approval labels) | enforced |
| Phase-executor isolation guard | enforced |
| Idle guard (blocks a stop on an idle run) | enforced |
| Pipeline sentinel | partial |
| `fr` binary pin | partial |
| Session bind and unbind | partial |
| Operator question gate | partial |
| Reviewer independence, test and visual evidence | partial |
| Status line, acceptance nag, usage capture | partial |
| Model-binding probe | partial |
| Worktree create and remove | absent: omp has no worktree event |

Each row has a scope note in `packages/fr/src/fr/harness/parity.yaml`. The notes that matter
most are these.

- **Edit gate.** The extension blocks a write to a base clone, whether or not a pipeline is live. It
  checks every target path, as written and as omp reads it. omp also takes `@/path`, `:/path`,
  `~name`, `"path"`, `[path#TAG]` and `file://`. One `ast_edit` entry can hold a list of paths.
  The extension fails closed on an input whose targets it cannot read. A `write` to
  `agent://<id>` sends a message to an agent. A `write` to `proc://<id>/kill` or
  `proc://<id>/mode` controls a job. These name no file, so they pass. The extension judges
  every other address as a path, and so refuses it in a base clone. Examples are `local://`,
  `cfg://`, `ssh://`, `mcp://`, `file://` and a bare `proc://<id>`, which sends text to a service. `eval`
  names no path, so the extension refuses it in a base clone while the pipeline is armed.
- **Shell gate.** omp ignores a `block` answer for the operator's own shell command. So the
  extension answers with a failed result, which omp runs in place of the command.
- **Approval guard.** A session that works on an fr run may not merge or approve its own work. The
  extension blocks a `bash` call that runs `gh pr merge` or `gh pr ready` without `--undo`. It also
  blocks one that adds `approved-fr`, `preapproved-fr` or a gate's pass label, or removes a gate's
  hold. A session works on a run while its pipeline is live or its directory is in a workspace. It
  also does while it is bound to a workspace that still exists. A subagent counts as its main
  session. The extension judges the command as the model wrote it, also a call nested in another. It never
  judges the operator's own `!` command: you typed it. To have an orchestrator merge, ask a
  session that works on no run.
  [Merge protection](merge-protection.md#what-a-session-on-a-run-may-not-type) lists every
  refused form and what the guard does not see.
- **Acceptance reads.** omp sets `CI=true` even in a checkout you keep. CI checks still
  apply, but the flag alone does not authorize an in-place migration in an omp shell.
  A provider marker such as `GITHUB_ACTIONS=true` still does. `fr acceptance check`, `status` and `report`
  never migrate artifacts, even in CI. A stale plan does not hide a failing row. If the
  artifact root or acceptance data needs migration, the command refuses and tells you how
  to migrate it. Version 1 fragments can be checked without rewriting them, but a `local`
  status or stamp in a version 1 fragment is invalid. If the fragment is newer than the
  installed fr, upgrade fr instead of migrating. `report` still writes the requested report.
  Commands that change rows still go through the normal migration checks.
- **Where a command runs.** The `bash` tool of omp takes no directory argument. The tool starts
  each call in the session directory, or in the directory that a leading `cd` names. The tool
  keeps one shell for each session, but a `cd` inside a command does not carry over to the next call. So the
  extension judges each call in the session directory, and ignores a `cwd` key in the input. These
  facts come from the bash tool in the omp 19.6.1 binary, not from a live session.
- **Gate failure.** If the shell gate fails while it judges a command, the extension refuses the
  command. On OpenCode the command runs, as it does with the bash hook.
- **Pin.** The pin stops a shell command from running another `fr` than the harness does. An `fr`
  that `PATH` reaches refuses with exit 2 when it is not the pinned one. An `fr` from a venv only
  warns, and `FR_SKIP_IDENTITY=1` skips the check. At session start the extension asks
  `fr --identity` and waits for the answer, for at most 10 seconds. It then puts the pin into
  `PI_SHELL_PREFIX`. omp adds that prefix to each command when it runs it, after approval. So the
  approval card shows the command as the model wrote it, and your `bash.patterns` rules judge that
  text. Each run sets the pin again, also after a command that removed it. A script, a nested shell
  or a git hook that the command starts inherits it. A `PI_SHELL_PREFIX` or
  `CLAUDE_CODE_SHELL_PREFIX` of your own keeps working. It runs after the pin.
- **When the pin still shows.** The extension reads omp's shell config before each `bash` call of the
  model. When the config does not hold the pin, the extension writes it into the command, as earlier
  versions did: `export FR_HARNESS_FR='…' FR_HARNESS=omp; `. This happens on an omp that does not use
  the prefix, and before session start has ended. It also happens for a call with `pty: true`,
  because omp runs that one without its prefix. After a command ran, the trace in omp's terminal view
  shows the export in every case.
- **Your own `!` commands.** They carry the pin too, while omp's config holds it. A lone `!cd <dir>`
  runs without it, because with a login shell such as zsh, omp moves the session only for a `cd` with
  no prefix.
- **omp's own commands.** The extension never writes the pin into a command that is only `resolve`,
  `reject` or `propose`. After a staged preview, omp accepts only `resolve` or `reject`, with
  nothing before it. The command must be one of those names, then plain words or simply quoted
  words. It must not hold `$`, a backtick, a backslash, `;` or any other shell operator.
- **What stays unpinned.** When `fr --identity` gives no answer (`fr` is missing, old or hangs), the
  prefix is `export FR_HARNESS=omp;` alone. Then no `fr` is refused in that session. On an omp whose
  config does not hold the pin, your `!` commands and the `sh()` commands of an `eval` cell are not
  pinned, because the extension cannot change them. The process of an `eval` cell never carries the
  pin. Its `sh()` commands do otherwise, because omp runs them like `bash` commands. The child
  processes of an MCP server carry none.
- **A pin from the model.** A session stores the pin in a command that the extension wrote it into,
  and an older super-fr wrote it into each one. So
  the model can see the pin on its earlier calls, and copy it. The extension takes a copied pin off.
  While a preview is pending, omp refuses a `resolve` or `reject` with a pin in front of it. It does
  this before the extension sees the call, so the extension cannot remove the pin. The preview stays
  pending, and the session can go on. Send
  `resolve …` or `reject …` again, with nothing in front of it.
- **Pipeline sentinel.** The extension arms it when a skill load starts, not when it ends. A
  real omp 19.9.1 with a mock model has shown the arming. No full pipeline has.
- **Operator gate.** omp's `ask` tool works only in an interactive session. Ask the questions
  with it. An `ask` that has an answer and no error, after the gate opened, counts as an answered
  round. Then fr reads each question with its answer. The text of a question comes from its
  `<legend>`. Without a legend, omp takes other text of the form. So put the label in the legend,
  with any note that a second round may follow. Then a request id in a question, such as the one
  for the git ask policy, is found. The answer must be in omp's own sessions directory.
  While `FR_OMP_SESSIONS_DIR` is set, fr refuses to check an answer
  ([What a session can prove](explainers/01-fr-goal.md#what-a-session-can-prove)).
- **What is no answer.** An `ask` with an error, such as a cancel, is no answer. An `ask` that
  timed out is no answer. The `ask.timeout` setting of omp sends the form with the options that the
  model chose in advance, and fr refuses those. A project `.omp/config.yml` can set that timer. An
  `ask` whose `details` hold a key that fr does not know is no answer. A cancel was captured on
  omp 19.7.0: the operator presses Esc, and omp records an error with empty `details`. The form
  has no other way to decline. So a cancel is no answer. A form that times out is sent with
  the options chosen in advance. So do not mark an option as chosen in advance when the answer
  approves something, such as `Approve <request-id>`.
- **Options.** The options that a form offered are not read. So a second round with the reason
  `answer-reopened-scope` is always taken as claimed on omp. fr cannot check which answer was
  free text.
- **No `ask`.** A session that is not interactive cannot use `ask`. Then follow the Hermes rule:
  label each question in the reply, and end the turn. A message that omp attributes to you, sent
  after the gate opened, counts as the answer. It counts only when no `ask` has an answer since
  then. Such a message cannot approve a push or a pull request. It cannot choose `Grow` or
  `Hand off`. Those need an `ask` with the request id in the question.
- **Idle guard.** omp keeps each session in the base clone. On the default branch there, fr finds
  no run. So the extension asks `fr run check --idle` in the workspace that the session is bound
  to, as the Claude Code hook does. The binding is the file `~/.cache/fr/sessions/<session-id>.json`.
  The nudge names that workspace, so the model runs the next command there. A session with no
  binding is not asked, and it stops. A session that starts in a workspace is bound at its start.

### Selective commits from a base session

During a pipeline, the extension refuses `eval` in the base checkout before the cell runs.
Neither `commit.draft(repo=…)` nor a shell `cd` changes the session directory.

Keep the worktree, pending files and journal. An answer to an open operator gate does not
transfer between sessions. Finish that gate in the original session first. If you cannot,
stop and report it.

1. Find the branch's worktree with `fr isolation status --branch <branch>`.
2. On the host, start a **new** session with `omp --cwd <worktree>` and the absolute path.
3. Confirm that the session directory and branch match the workspace.

Do not add `--resume`. On omp 19.8.12 the same session id restored the base directory.

For an epic, read the chart, `fr epic status <slug> --offline` and
`fr journal render --scope epic --slug <slug>`. Keep verified decisions without another
question. Under quiet or stealth, continue with `fr epic save`, not a product commit.

Under `repo`, `d = await commit.draft()` may leave the untracked chart out of the selection.
Review the chart with `await d.show(path)`. Select just the reviewed units with
`await d.take(path, "1a")` (use the actual unit id). Check `await d.diff()` before you commit.

### A nested `ast_edit`

An `ast_edit` call can sit inside a `bash` command. A relative path in it then means the
directory that the command runs in. The extension trusts that directory in one case only. Every
simple command in the parent `bash` call must be on a short allowlist of programs. Its words must
be plain, with no options. In any other case, the extension cannot place the parent.

An absolute path means the same file in every directory. So the extension checks each absolute
path on its own merits, even when it cannot place the parent. A parent that quotes a pattern,
passes an option, or uses `$`, `time` or a pipe is no problem when every path is absolute. The
extension blocks the call when it cannot place the parent and one path is relative or starts
with `~`.

There is a known limit. The extension checks an absolute path before omp writes the file. A
parent shell can start a loop in the background. That loop can change a link inside the path
between the check and the write. The same race exists for a top-level write.

A scope of more than 20,000 entries is refused. Set `FR_BASE_OK=1` to run one such
command on purpose. The plan journal gives the reason for the allowlist, in decision
`omp-nested-allowlist`: seven attempts at a denylist each failed open.

<!-- site:illustration kitting-cart -->

## Phases and subagents

fr-goal hands each phase to the `fr-phase-executor` agent. On omp it does so through the `task`
tool: one item, with the brief as the task. The call names no model. The extension sets the
subagent's model in `before_subagent_spawn`, and omp uses it in place of the agent's own.

The model comes from `fr run dispatch-model`. The extension runs it in the workspace that the
session is bound to, as for the idle guard. In the base clone, on the default branch, no run is
open, so fr names no model there. A subagent that starts its own subagent uses the binding of
the nearest session above it that has one. The extension does not ask for a session with no
binding. Then omp keeps its own model, as it does when fr names none.

At `fr run resolve`, fr reads the subagent's own session file. It records the model that the
last answer of the subagent came from, as `<provider>/<model>`. An answer that was cut off,
failed, or used no tokens does not count. A model that the claim or the
tier named is not kept when the file shows another. When the two models are of a different
family, fr prints both. If fr cannot read the child's file or verify that its `parentSession`
path points to the current session, the attempt keeps the claimed model.

omp offers an `isolated` flag on `task`. Do not pass it for `fr-phase-executor` or
`fr-spec-reviewer`. It cuts a second worktree where the spec and the plan do not exist. The
extension blocks the call and names super-fr#420.

fr reads who ran a phase from omp's own session files. A child is open until the parent session
records it as finished. `task` returns at once, so the holder is named while the executor still
works. Each child of one `task` call is seen, so reviewers that you start together count as
well as reviewers that you start one by one. A child whose session file is gone counts as one
fr cannot read, never as one that returned nothing.

fr also reads a child that was resumed. On omp, as on Claude Code, you may resume a reviewer to
check a fix (`fr run fix-check`). Two conditions apply:

- it did nothing after its last answer;
- since the review opened, it made only calls that fr knows to be read-only.

A reviewer that ran a test or a script no longer counts. Dispatch a fresh checker instead.

An executor on omp starts a parallel suite or a build with `fr hosts run --`
([CPUs for tests and builds](host-capacity.md#cpus-for-tests-and-builds)). It starts work with
workers of its own, such as a browser sweep, with `--cpus MIN-MAX` and `{cpus}`
([Custom parallel work](host-capacity.md#custom-parallel-work)). The time it waits for CPUs counts
toward the limit of the call.

An executor on omp runs a long command with the bash tool's `timeout`, which is in seconds
(300 by default). For a longer run, it detaches the command and waits for a small file that
records the exit status beside the log. A run that ends without that file was killed. The
brief carries this rule.

omp moves a bash command that is not a PTY into the background after 60 seconds. The first
result of the call only says that the command still runs. It has no exit status. The end of
the command is a later `job_result` record in the same session file. That record has the same
call id, tool and job id. It also has the state `completed` and an integer exit status.

fr checks that a walk or a suite log came from a command of yours. For that check, it uses
this record as the end of the command. A missing record, two records or another job id give
the command no end. A failed or cancelled job does too, and so does an exit status that is not
an integer. fr gives such a command no credit. A PTY command records no exit status, so fr
never gives it credit. Run a walk without a PTY.

## herdr

An omp batch under herdr needs the herdr integration for omp. Before fr dispatches, restarts,
replaces or recovers an omp session, it reads `herdr integration status`. It stops unless
the omp line reads `current`. The page [Herdr control sessions](herdr-control-sessions.md) covers the rest:
session ids, `--restore`, and the draft rules.

fr cannot see a draft in omp's input box, and a restart discards it. So a restart of idle
omp panes needs `--discard-drafts` (old name `--omp-discard-drafts`), and `fr triage batch
replace` on an omp batch needs `--discard-drafts` (old name `--discard-omp-draft`).

## What is not proven yet

Two gaps wait for a live walk on omp. The spec names the walks `omp-live-gates` and `omp-live-subagents`.

- **`user_python`.** omp's RPC mode has no Python command, so nobody could trigger this event.
  The extension registers the same refusal as for `user_bash`, but that is untested.
- **A retired model.** omp refuses an unknown model locally. The probe's rule for a model that a
  provider retired rests on wording from providers, not on a capture. So fr never swaps a bound
  model on omp by itself, and `omp models` gives it no catalogue to choose from.

Live omp 19.7.0 sessions ran the write and shell gates, the idle hold, and an `ask` round and
its cancel. They also ran a phase executor through `task` (super-fr#2041). In that walk the executor ran on
the session's model. This page describes the fix, which no live session has run yet. The fake
host and the captured events test it.
