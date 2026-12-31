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

omp awaits each `session_start` handler and rebuilds the shell's environment when the main
session's handlers end. `fr --identity` took 1.4 seconds.

## Requirements

| ID | Requirement |
|---|---|
| R1 | When omp passes both pin variables to its shell, the extension leaves the text of an allowed `bash` command exactly as the agent wrote it. The approval card shows that text, and the operator's `bash.patterns` rules judge it. |
| R2 | The shell of each model-issued `bash` call carries `FR_HARNESS_FR` with the identity of the harness's `fr`, and `FR_HARNESS=omp`. Programs that the command starts inherit them, so a different `fr` is refused also when a script, a nested shell or a git hook starts it. |
| R3 | The extension leaves a command unchanged only after it has read, for that call, that omp's shell environment holds both values. When it reads another value, no value, or cannot read, it puts the fixed prefix in front of the command, as today. |
| R4 | After a `bash` command that names `FR_HARNESS` or `FR_HARNESS_FR`, the next `bash` call of the same session carries the prefix, which restores both values in omp's kept shell. The call after that is unchanged again. |
| R5 | When no identity is known (a missing, old or hung `fr`), the shell still carries `FR_HARNESS=omp`, and a pin that omp inherited is left as it is. Session start waits for the identity for a bounded time and never fails because of it. |
| R6 | The pin never makes fr refuse the `fr` that the extension itself starts (nag, idle check, bind, unbind, model lookup). |
| R7 | The write, shell, push, approval and code gates decide as before, on the same command text. fr changes no approval setting and adds no allow rule. |
| R8 | A pin prefix that the model copied into its command is taken off when R1 applies. omp's own `resolve`, `reject` and `propose` commands still reach omp with no prefix. |
| R9 | fr reads omp session files with prefixed commands and with unchanged ones, and detects the harness as omp for both. |
| R10 | `docs/omp.md` and the `fr-binary-pin` and `fr-isolation-guard` notes in `parity.yaml` describe how the pin reaches the shell, when a prefix still appears, that the operator's `!` commands are pinned, and what stays unpinned. |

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
prefix and then asks two questions:

1. Does `pi.pi.settings.getShellConfig().env` hold both values now? The read is defensive: a
   missing member, a throw or another value is "no".
2. Did the last `bash` call of this session name a pin variable?

It sends the command unchanged when the answers are yes and no. Else it sends the prefixed form.
The state of question 2 is one set of session ids. A call without a readable session id uses one
shared entry.

When the command that omp receives equals the input, the handler returns nothing, so omp sees no
rewrite.

### fr's own children

`runFr` and the detached unbind start `fr` without `FR_HARNESS_FR`. That `fr` is the harness's own,
so there is nothing to compare. Without this, an `fr` that moved during a session would refuse
fr's own hooks, because the pin is now in omp's process too.

### Limits

- A file that a command sources can change the pin without naming it in the command. The operator
  chose not to re-pin after every `source`, because that call would show the prefix again.
- An approved direnv file that sets the variables wins over omp's environment.
- `eval` cells carry no pin, as before.

### What does not change

`strip_pin` in `fr/run/omp_store.py` stays: old sessions and R3 and R4 calls hold a prefix.
`detect_harness` and `classify` read `FR_HARNESS` from the environment, which carries it as before.

## Design shape

```diff
  packages/fr-harness-core/src/
    pin.ts                  # identity, prefix, strip
+     pinEnv(identity, harness)      # the two variables, for a harness env
+     namesPin(command)              # the command names one of them
    fr.ts                   # runFr: spawn without FR_HARNESS_FR
  packages/fr-omp-extension/src/
    omp.ts                  # + the shell-config slice of the API, read defensively
    index.ts
+     session_start: await identity, write pinEnv into process.env
~     tool_call bash: unchanged when omp carries the pin, else prefix
  plugins/super-fr/hooks/pre/fr-omp.js        # rebuilt
  packages/fr-opencode-plugin/dist/           # rebuilt (shares the core)
  packages/fr/src/fr/harness/parity.yaml      # scope notes
  docs/omp.md
  tests/scenarios/
+   omp-command-visibility.sh  # real omp acp, mock model, throwaway home
```

```mermaid
flowchart TD
  A[allowed bash call] --> B[take off a copied prefix]
  B --> C{omp's own resolve, reject, propose?}
  C -->|yes| U[send unchanged]
  C -->|no| D{shell env holds both values?}
  D -->|no or unreadable| P[send with prefix]
  D -->|yes| E{last call named a pin variable?}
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
   and through a nested shell; the candidate's `fr` with a pin that names another `fr` is refused;
4. after `unset FR_HARNESS_FR`, the next call carries the prefix and the pin is back;
5. with a project `.env` that names `FR_HARNESS_FR`, each command carries the prefix.

It needs `omp`, `bun` and `python3`; without one it exits 3 (not run), a skip in CI. The bun tests
drive the same rules through the fake host in CI. No live omp, home or setting is touched.

## Test Plan

Nothing to walk: the scenario drives the real omp against the candidate before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-omp-command-visibility--omp-pin-env | `derio-net/super-fr` | `2026-12-batch-omp-command-visibility--omp-pin-env` | — |
