---
fr_schema: 4
---
# omp shows and approves the command the agent wrote

## Background

fr pins the `fr` that a harness shell may run (super-fr#746): the shell carries
`FR_HARNESS_FR=<identity>`, and a different `fr` reached through `PATH` refuses to run. On omp the
extension delivers the pin inside the command text. It rewrites every `bash` call to
`export FR_HARNESS_FR='…' FR_HARNESS=omp; <command>`. So an ACP approval card shows the export and
not the command, and a `bash.patterns` allow rule never matches (super-fr#2390).

### Measured (omp 19.9.1, macOS, throwaway home, a mock model)

| Case | Result |
|---|---|
| Today's bundle, rule `git status*: allow`, call `git status --short` | a card, its title is the start of the export |
| No rewrite, same rule and call | no card, the command runs |
| No rewrite, another command | a card, its title is the command |
| `PI_SHELL_PREFIX` set during `session_start` | omp puts it in front of each `bash` command when it runs it, after approval; the card, the rules and the session file have the command alone |
| The same, after `unset` of what the prefix exports, and after a syntax error | the next command has it again |
| The same, for a service (`name`), a leading `cd`, `zsh -c`, a comment line, and `resolve` on a staged preview | works, with the values set |
| `pi.pi.settings.getShellConfig().prefix`, read in `tool_call` | the prefix that omp uses |
| The operator's `!` command | has the prefix |
| A call with `pty: true` in the terminal | no prefix; only a copy of the kept shell's environment, which fails after `umask 777` or when `env` is a function |
| `!cd sub` in the TUI, login shell zsh | without a prefix the session moves to `sub`; with one it stays |
| The run trace that the TUI draws after a command ran | shows the export, as today |

omp awaits each `session_start` handler and builds its shell config again when the main session's
handlers end. `fr --identity` took 1.4 seconds.

## Requirements

| ID | Requirement |
|---|---|
| R1 | The extension leaves the text of an allowed `bash` command exactly as the agent wrote it, unless R3 applies. The approval card shows that text, and the operator's `bash.patterns` rules judge it. |
| R2 | Each model-issued `bash` command runs with `FR_HARNESS_FR` set to the identity of the harness's `fr` and with `FR_HARNESS=omp`, whatever an earlier command did to the shell. Programs that it starts inherit them, so a different `fr` is refused also when a script, a nested shell or a git hook starts it. |
| R3 | The extension leaves a command unchanged only after it has read, for that call, that omp will put the pin in front of it. When it reads anything else or cannot read, it writes the pin into the command, as before. |
| R4 | An operator's own `PI_SHELL_PREFIX` or `CLAUDE_CODE_SHELL_PREFIX` keeps working, behind the pin. A pin that an outer omp left there is replaced, never repeated. |
| R5 | When no identity is known (a missing, old or hung `fr`), commands run with `FR_HARNESS=omp` alone and their text is still unchanged. Session start waits for the identity for a bounded time and never fails because of it. |
| R6 | The operator's `!` commands run with the pin. A lone `!cd <dir>` still moves the session, whatever the login shell. |
| R7 | The write, shell, push, approval and code gates decide as before, on the same command text. fr changes no approval setting and adds no allow rule. |
| R8 | A pin that the model copied into its command is taken off. omp's own `resolve`, `reject` and `propose` commands still reach omp as written. |
| R9 | fr reads omp session files with pinned commands and with plain ones, and detects the harness as omp for both. |
| R10 | `docs/omp.md` and the `fr-binary-pin` note in `parity.yaml` describe how the pin reaches the shell, when it still shows in the command, and what stays unpinned. |

## Design

### Delivery

omp has a documented command prefix, `PI_SHELL_PREFIX`. omp adds it when it runs a command, below
approval. The extension puts the pin there: the same `export …;` that it wrote into the command
before. So each run sets the values afresh, and nothing has to be remembered between commands.

The extension starts `fr --identity` when it loads. Its `session_start` handler awaits the answer
(bounded by the identity's own 10 seconds) and writes the pin, then the operator's own prefix, into
`process.env.PI_SHELL_PREFIX`. omp then builds its shell config from it.

### The decision per call

For an allowed `bash` command the extension takes off a copied pin. omp's own commands go out like
that. For any other command it reads `getShellConfig().prefix`. When that is what the extension
installed, the command goes out as written, and when that equals the input the handler returns
nothing. Else the pin goes into the command. An omp without the prefix, a config that throws, a
value from someone else and a call before `session_start` ended all end there. So does a call with
`pty: true`, because omp runs that one without the prefix.

### A lone `!cd`

With a prefix set, omp hands a `!` command to a login shell that is not bash, and a `cd` in there
does not move the session. A lone `!cd` (plain, escaped or quoted words, nothing that the shell runs
or expands) starts no `fr`. omp reads the prefix once for each command. So in `user_bash` the
extension makes the next read of the prefix answer the operator's own, and every read after it the
pin. A command that waits for its approval meanwhile still runs with the pin. When omp does not read
the prefix (another extension answered the command), the pin is back after one second.

### Limits

- Where omp's config does not hold the pin, the operator's `!` commands and an `eval` cell's `sh()`
  commands run without it, because the extension cannot change them.
- With a fish login shell, `!cd` with a backslash inside single quotes can hide a command that then
  runs without the pin (finding p1-r17, recorded as a known defect).
- The run trace that the TUI draws after a command ran shows the export, as before this change. An
  approval card does not.
- The process of an `eval` cell carries no pin, as before. Its `sh()` commands now do, because omp runs
  them like `bash` commands.

### What does not change

The shared core, the OpenCode plugin, `strip_pin` in `fr/run/omp_store.py` (old sessions and R3
calls hold a pin), `detect_harness` and `classify`.

### Replaced design

The first design put both values into omp's environment and tracked what might have changed them in
omp's kept shell. Two code reviews found ten ways in which that tracking lost the pin or kept the
visible prefix too long. The operator's answer to question 1 (re-pin after a naming command, with
the prefix visible on the next call) is met more strongly now: the pin returns with every command,
and no prefix is visible.

## Design shape

```diff
  packages/fr-omp-extension/src/
+   shell-prefix.ts         # the pin in PI_SHELL_PREFIX, read back per call, off for a lone !cd
    omp.ts                  # + the shell-config slice of the API
    index.ts
+     session_start: await identity, install the prefix
~     tool_call bash: as written when omp holds the prefix, else pinned
~     user_bash: a lone !cd
  plugins/super-fr/hooks/pre/fr-omp.js        # rebuilt
  packages/fr/src/fr/harness/parity.yaml      # scope note
  docs/omp.md
  tests/scenarios/
+   omp-command-visibility.sh  # real omp acp and TUI, mock model, throwaway home
+   omp_acp_walk.py            # its mock model, ACP client and terminal
~   omp-extension.sh           # its pinned-command check
  tests/integration/
~   test_scenarios.py          # runs and registers the scenario
```

```mermaid
flowchart TD
  A[allowed bash call] --> B[take off a copied pin]
  B --> C{omp's own command, or omp holds the prefix?}
  C -->|yes| U[send as written; omp adds the pin when it runs it]
  C -->|no or unreadable| P[send with the pin]
```

## Verification

strategy: candidate
- omp-pin-delivery-docs: none — `fr docs check` (CI `docs-check`) and the review verify the page

`tests/scenarios/omp-command-visibility.sh` installs the candidate's plugin into a throwaway home
with the real `omp`, starts omp against a mock model on localhost, and checks:

1. with the rule `git status*: allow`, `git status --short` runs with no card;
2. another command raises a card whose title and input are the command as the model wrote it;
3. a stand-in `fr` on `PATH` sees the pin and `FR_HARNESS=omp`, called directly, through a script,
   through a nested shell, in a service, in a subagent and in a PTY call; the candidate's `fr`, reached with a pin that names
   another `fr`, is refused;
4. after `unset FR_HARNESS_FR`, a syntax error and a project `.env` that names the variable, the
   next command is as written and has the pin;
5. the operator's own `PI_SHELL_PREFIX` still runs, behind the pin;
6. in the TUI with zsh, `!cd sub` moves the session and the next `!` command has the pin;
7. with an `fr` that gives no identity, the command is as written and has `FR_HARNESS=omp`;
8. a copied pin does not reach omp, and `reject x` reaches it as written;
9. while a pipeline is armed, a base-clone write by `bash` is blocked with fr's reason;
10. the candidate's `fr` reads the session file that omp wrote in this walk, with a plain command,
    and gives it as written.

It needs `omp`, `bun`, `python3` and `zsh`; without one it exits 3 (not run), a skip in CI. The bun
tests drive the same rules through the fake host in CI. No live omp, home or setting is touched.

## Test Plan

Nothing to walk: the scenario drives the real omp against the candidate before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-omp-command-visibility--omp-pin-env | `derio-net/super-fr` | `2026-12-batch-omp-command-visibility--omp-pin-env` | — |
