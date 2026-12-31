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

### Measured (omp 19.9.1, macOS, throwaway home, a mock model, `omp acp` over JSON-RPC)

| Case | Result |
|---|---|
| Today's bundle, rule `git status*: allow`, call `git status --short` | a card, its title is the start of the export |
| No rewrite, same rule and call | no card, the command runs |
| No rewrite, another command | a card, its title is the command |
| `process.env.X` set by the extension factory or during `session_start` | every later `bash` call has it, also inside `zsh -c` |
| `process.env.X` set later, for example in `tool_call` | the shell does not get it |
| `pi.pi.settings.getShellConfig().env.X`, read in `tool_call` | the value that the shell gets |
| The project's `.env` also names `X` | omp drops it from the shell; `getShellConfig().env` lacks it too |
| `unset X` or `export X=…` in one `bash` call | the next call keeps the change |
| The RPC `bash` command (the path of the operator's `!`) | has `X` |
| `eval` (Python) | does not have `X` |
| `tool_result` of a call that ran to its end, whatever its exit status | `details.trace.status` is an integer |
| `tool_result` of a call that omp moved to the background | `details.async.state` is `running`, no `trace.status` |
| A call that the approval card denied | `tool_call`, then `tool_execution_end`; no `tool_result` |
| Order of the events of a call that ran | `tool_call`, `tool_result`, `tool_execution_end` |

omp awaits each `session_start` handler and rebuilds the shell's environment when the main
session's handlers end. `fr --identity` took 1.4 seconds.

## Requirements

| ID | Requirement |
|---|---|
| R1 | Unless R3 or R4 asks for the prefix, the extension leaves the text of an allowed `bash` command exactly as the agent wrote it. The approval card shows that text, and the operator's `bash.patterns` rules judge it. |
| R2 | The shell of each model-issued `bash` call carries `FR_HARNESS_FR` with the identity of the harness's `fr`, and `FR_HARNESS=omp`. Programs that the command starts inherit them, so a different `fr` is refused also when a script, a nested shell or a git hook starts it. |
| R3 | The extension leaves a command unchanged only after it has read, for that call, that omp's shell environment holds exactly what the extension wrote (R5 says what that is without an identity). When it reads another value, no value, or cannot read, it puts the fixed prefix in front of the command, as today. It does the same when an `.envrc` or `.env` file that direnv could load for the call names a pin variable, because direnv changes the shell after omp's environment is set. |
| R4 | After a `bash` command of the model or a `!` command of the operator that names `FR_HARNESS` or `FR_HARNESS_FR`, the following `bash` calls of that session carry the prefix until one of them, started after the naming command ended, has run to its end. That call restored both values in omp's kept shell, and later calls are unchanged again. The naming command itself is shown as written, and one that never ran (blocked or denied) has no effect. When a naming command moved to the background, omp reports no end for it, and the prefix stays for the rest of the session. |
| R5 | When no identity is known (a missing, old or hung `fr`), the extension writes `FR_HARNESS=omp` alone, commands are still left unchanged under R3, and a pin that omp inherited is left as it is. Session start waits for the identity for a bounded time and never fails because of it. |
| R6 | The pin never makes fr refuse an `fr` that the extension itself starts: nag, idle check, bind, unbind, model lookup, and `fr settings paths`, on which the gates rely. The extension also keeps starting the same `fr` file as before, also when omp inherited `FR_HARNESS_FR` as the path of one. |
| R7 | The write, shell, push, approval and code gates decide as before, on the same command text. fr changes no approval setting and adds no allow rule. |
| R8 | A pin prefix that the model copied into its command is taken off, and is not read as naming the variables. omp's own `resolve`, `reject` and `propose` commands still reach omp with no prefix. |
| R9 | fr reads omp session files with prefixed commands and with unchanged ones, and detects the harness as omp for both. |
| R10 | `docs/omp.md` and the `fr-binary-pin` and `fr-isolation-guard` notes in `parity.yaml` describe how the pin reaches the shell, when a prefix still appears, that the operator's `!` commands carry the pin only while omp's environment holds it (no prefix can reach them), and what stays unpinned. |

## Design

### Delivery

`fr-harness-core/src/pin.ts` stays the one place that knows the variables. It gains
`pinEnv(identity, harness)`, the two variables as an object, beside `pinPrefix`, and
`namesPin(command)`, true when a command names one of them.

The extension starts `fr --identity` when it loads. Its `session_start` handler awaits the answer
(bounded by the identity's own 10 seconds) and writes `pinEnv` into `process.env`, before it binds
the session. omp then builds the shell's environment from it. The handler does this first, and for
subagents too, where it changes nothing.

### The decision per call

For an allowed `bash` call that is not one of omp's own commands, the extension takes off a copied
prefix and sends the rest unchanged when all of these hold:

1. `pi.pi.settings.getShellConfig().env` holds now what the extension wrote. The read is defensive:
   a missing member, a throw or another value is "no".
2. No `.envrc` or `.env` names a pin variable, in the session's directory or one above it, nor in
   the target of a leading literal `cd <dir> &&` or one above that. Only regular files count (links
   followed); a `.env` directory is skipped. A file over 256 KiB or one that cannot be read is "no".
3. The session is not marked and has no other open naming call (below).

Else it sends the prefixed form. When the command that omp receives equals the input, the handler
returns nothing, so omp sees no rewrite.

### The mark (R4)

One small record per session id, in the extension's memory (one shared record for a call with no
readable id):

- **`tool_call` of a command that names a variable**: the call joins the record's open naming calls
  before the handler's first await, so a call that omp checks beside it is prefixed. Every restoring
  call seen so far counts for nothing. The call itself is judged by the record without its own
  entry. `namesPin` reads the command after a copied prefix is off.
- **`tool_result` of an open naming call**: it ran, so the session is marked. With an integer
  `details.trace.status` it has ended and is no longer open. Without one it stays open.
- **`tool_execution_end` of an open naming call that had no `tool_result`**: it never ran, and is
  forgotten.
- **An allowed prefixed call that names none**, started while no naming call is open, is a restoring
  call. Its `tool_result` with an integer `details.trace.status` removes the mark, if it still counts.
- **An allowed `!` command that names a variable** marks the session, and earlier restoring calls
  count for nothing. omp reports no end for it, so it counts as ended at once.

Every bash result reaches the record: those of subagents, which have their own shell and their own
record, and those of a call with no readable session id. omp's own commands change nothing.

### fr's own children

One core helper gives a child's environment without `FR_HARNESS_FR`. `runFr` uses it, also on an
environment that the caller passes, and so do `frPaths` (`fr settings paths`) and the detached
unbind. That `fr` is the harness's own, so there is nothing to compare. Without this, an `fr` that
moved during a session would refuse fr's own hooks, and `frPaths` would read "no answer" and could
open the gates. The children keep `FR_HARNESS=omp`, which is true for them.

`resolveFr` takes an absolute path in `FR_HARNESS_FR` as the `fr` to start. The function that
writes the pin into `process.env` first remembers an inherited absolute path, and `resolveFr` keeps
using it. A test seam forgets it, as `resetFrPaths` does for its cache.

### Limits

- A file that a command sources can change the pin without naming it in the command. The operator
  chose not to re-pin after every `source`, because that call would show the prefix again.
- A `!` command that names a variable and still runs when a restoring call ends can change the pin
  after it.
- An `.envrc` that sources another file which names a variable is not noticed.
- A `!` command has no fallback: it is unpinned where omp's environment does not hold the pin, or
  after a command took it out of omp's kept shell.
- `eval` cells carry no pin, as before. Whether the child of an MCP server carries it depends on when
  omp started it, and is not established.

### What does not change

`strip_pin` in `fr/run/omp_store.py` stays: old sessions, and calls under R3 or R4, hold a prefix.
`detect_harness` and `classify` read `FR_HARNESS` from the environment, which carries it as before.

## Design shape

```diff
  packages/fr-harness-core/src/
    pin.ts                  # identity, prefix, strip
+     pinEnv(identity, harness)      # the two variables, for a harness env
+     namesPin(command)              # the text names one of them
~   fr.ts                   # runFr: child env without the pin; resolveFr: a remembered path
+     withoutPin(env)
+     writePin(identity, harness)    # into process.env, remembers an inherited path
~   marker.ts               # frPaths: child env without the pin
  packages/fr-omp-extension/src/
+   shell-pin.ts            # the decision per call and the mark
    omp.ts                  # + the shell-config slice of the API, read defensively
    index.ts
~     frDetached                     # child env without the pin
+     session_start: await identity, write the pin
~     tool_call bash: unchanged, or prefixed
~     tool_result, user_bash: tell shell-pin
~   own-commands.ts         # comments
  plugins/super-fr/hooks/pre/fr-omp.js        # rebuilt
  packages/fr-opencode-plugin/dist/           # rebuilt (shares the core)
  packages/fr/src/fr/harness/parity.yaml      # scope notes
  docs/omp.md
  tests/scenarios/
+   omp-command-visibility.sh  # real omp acp, mock model, throwaway home
+   omp_acp_walk.py            # its mock model and ACP client
~   omp-extension.sh           # its pinned-command check
  tests/integration/
~   test_scenarios.py          # runs and registers the scenario
```

```mermaid
flowchart TD
  A[allowed bash call] --> B[take off a copied prefix]
  B --> C{omp's own resolve, reject, propose?}
  C -->|yes| U[send unchanged]
  C -->|no| D{shell env holds what fr wrote, and no direnv file names it?}
  D -->|no or unreadable| P[send with prefix]
  D -->|yes| E{session marked, or another naming call open?}
  E -->|yes| P
  E -->|no| U
```

## Verification

strategy: candidate
- omp-pin-delivery-docs: none — `fr docs check` (CI `docs-check`) and the review verify the page

`tests/scenarios/omp-command-visibility.sh` installs the candidate's plugin into a throwaway home
with the real `omp`, starts `omp acp` against a mock model on localhost, and checks:

1. with the rule `git status*: allow`, `git status --short` runs with no card;
2. another command raises a card whose title and input are the command as the model wrote it;
3. a stand-in `fr` on `PATH` sees the pin and `FR_HARNESS=omp`, called directly, through a script
   and through a nested shell; the candidate's `fr`, reached with a pin that names another `fr`, is
   refused in the same three ways;
4. `unset FR_HARNESS_FR` is shown as written, the next call carries the prefix, and the one after is
   unchanged and has the pin; a denied restoring call keeps the prefix on the next one, and a denied
   naming call leaves the next one unchanged;
5. with a project `.env` that names `FR_HARNESS_FR`, each command carries the prefix;
6. an `fr` that moved after the start does not stop fr's own hooks: the extension's child gets no
   `FR_HARNESS_FR` and is not refused;
7. with an `fr` that gives no identity, the session starts, the shell has `FR_HARNESS=omp`, and the
   command is unchanged;
8. a copied prefix does not reach omp, and `reject x` reaches it as written;
9. while a pipeline is armed, a base-clone write by `bash` is blocked with fr's reason;
10. the candidate's `fr` reads the session file that omp wrote in this walk, with a plain and a
    prefixed command, and gives both without the prefix.

It needs `omp`, `bun` and `python3`; without one it exits 3 (not run), a skip in CI. The bun tests
drive the same rules through the fake host in CI. No live omp, home or setting is touched.

## Test Plan

Nothing to walk: the scenario drives the real omp against the candidate before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-omp-command-visibility--omp-pin-env | `derio-net/super-fr` | `2026-12-batch-omp-command-visibility--omp-pin-env` | — |
