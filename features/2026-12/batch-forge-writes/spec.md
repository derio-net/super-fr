---
fr_schema: 4
---
# Claims, locks and debt writes behave

Six places where fr writes to the forge, or decides whom to trust before it writes, follow a
looser or a different rule than the rest of fr. A batch claim can read another policy than the
driver that makes it (super-fr#1862). A lock file is opened with no check of who else can write
beside it (super-fr#1863). `fr triage batch adopt` closes a PR and deletes a branch outside the
question `git.push` and `git.pr` ask (super-fr#1898). The debt issue and the gate backfill do not
know the repo's `pr_authors` (super-fr#1851). A camelCase token parameter is printed unmasked
(super-fr#1852). And the debt bot is trusted by a name a person could hold (super-fr#1853). All six
were confirmed in the code at v11.7.2.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | A claim write (claim, refresh, release, settle, take) obeys the same forge policy as the other writes of the command that makes it. Under the wave driver that is the driver's own answer for the repo: its checkout's settings when it has one, else the settings read through the forge. In `fr triage batch dispatch` it is the settings of the checkout the command works in. A command with no checkout reads the policy through the forge, as today. A policy that cannot be read refuses the write and says why. |
| R2 | A lock file fr takes through its shared lock helper is opened without following a link and without waiting on what it finds, and only when it is a regular file, owned by the user running fr, with no second hard link. Anything else at that path is refused unchanged, and the message names the file and says to remove it. A new lock file is private to that user (mode 0600), and a looser one of the user's own is made private. The helper that checks the lock is enforced opens it the same way. |
| R3 | The directory of such a lock file is created private to the user (mode 0700). When it exists and the user owns it, group and other write permission is removed, unless it has the sticky bit and group or others may write in it: such a directory (`/tmp` for root) is shared on purpose, so the lock is refused and the directory is left as it is. When another user owns it, the lock is refused before anything is created in it, and the message names the directory and says to use one the user owns. For the triage locks it names `FR_TRIAGE_LOCK_DIR`. That setting, when it is empty, means the default directory for every triage lock, never the current directory. A filesystem that cannot lock is a refusal too, for the shared move lock as for the others. A refusal is never taken for a held lock, so nothing waits on it, and no command ends in a traceback. |
| R4 | The holder of the triage state lock is named only from a note that is a regular file owned by the user running fr, read without following a link. Any other note reads as "an unnamed holder". |
| R5 | `fr triage batch adopt` counts the deletion of the old remote branch as a push and the closing of the old PR as a PR write. When `git.push` or `git.pr` is `ask`, the plan names each of them, and the one question the command asks before its first write names them too. A refusal, or no terminal, writes nothing. Under `auto` nothing changes. |
| R6 | `fr debt issue` recognises, and may edit or close, a debt issue written by a login in the repo's `pr_authors`, besides the account it runs as and the workflow's bot. |
| R7 | The gate backfill, and the closing of its trackers at a gate pass, treat the trackers and comments of a login in the repo's `pr_authors` as fr's own, besides those of the account they run as: a second host running as another listed account files no second tracker and posts no second comment. `fr archive` and `fr journal resolve` keep trusting only the account they run as. |
| R8 | For R6 and R7, `pr_authors` is read from the repo's reviewed configuration, by the rule triage uses. When it cannot be read, the command says so in one line and trusts only the accounts it trusts today. Logins compare without regard to case, and a listed bot (`x[bot]` or `app/x`) matches only a bot account. |
| R9 | A parameter whose name ends in `token`, in any case and with or without an underscore (`refreshToken=`, `apiToken:`, `"accessToken": "..."`), has its value masked wherever fr masks forge or subprocess text. A URL path segment that is just `token` stays as it is, and so does a word that only contains `token`, such as `maxTokens:`. |
| R10 | The workflow's bot is recognised by `github-actions[bot]`, `app/github-actions`, or the login `github-actions` on a record that says the account is a bot. An account named `github-actions` that is not known to be a bot is judged like any other author, in `fr debt issue`, `fr acceptance comment`, the triage debt figures and issue intake. |

## Design

### Claims (R1)

`claim_writes.quiet_block`, `_gate` and the five write functions take `policy: RepoPolicy | str |
None = None`: a policy, the reason it could not be read, or none, which reads it through
`client_policy` as today. `ClaimEnv` gains `policy_of: Callable[[str], RepoPolicy | str] | None`,
and `claim_sync.execute` passes its answer for each repo. The driver sets it to
`WaveDriver.policy` where it builds the environment (`wave_driver_snapshot._claim_plan`), so the
answer is the one it caches for the pass. `dispatch_batch` sets it to the policy of the checkout it
opened. The `claim` group, `batch create`, `batch edit` and `clean-labels` have no checkout and set
nothing. `batch cancel` of a dispatched batch sets it to the policy of the checkout its tracking
gate checked. A batch that never dispatched takes no tracking gate and needs no clone, so its cancel
reads the policy through the forge. A checkout's policy is `local_policy`, and an unreadable one is
its reason; `claim_sync` holds the function that builds it, since `triage_batch_cmd.py` has two
lines left in its budget.

### Locks (R2 to R4)

`fr.file_lock` gains `FileLockUnsafe`, a `FileLockError`, and `open_lock_file(path)`, which
prepares the directory, opens the file with `O_NOFOLLOW`, `O_NONBLOCK` (a FIFO planted there would
hang the open) and mode 0600, and judges the open descriptor with `fstat`, so nothing can change
between the check and the use. It judges before it changes the mode. A link, a FIFO, a directory, another
user's file and a file with more than one hard link all come out as `FileLockUnsafe`, whether the
open failed (`ELOOP`, `ENXIO`, `EISDIR`) or the check did. The hard-link rule covers a link planted
while the directory was still open to others: without it fr would change the mode of the file it
points to.

`exclusive_file_lock` and its probe use it, and so does `state_home.hold_shared`, which opens the
same directory itself today. `FileLockUnsafe` is not `FileLockHeld`, so every retry loop already
stops on it. Each caller wraps it, and any other `OSError` of the open, in its own error:
`replacement_scope_lock`, `_take`, `hold_shared` and `state_home._move_lock` name
`FR_TRIAGE_LOCK_DIR`; the capacity ledger names its own file. `state_lock_holder` reads the note
through a descriptor opened and judged the same way. `operation_lock` and `state_home` resolve the
lock directory through one function, with `state_home`'s rule for an empty value.

A directory reached through a link is judged by what it points to. Its parents are not judged: the
default is below the home directory, and a parent another user can write is outside what a lock can
defend.

### Adopt (R5)

`RemoteWrite` gains two kinds, `delete` (setting `git.push`) and `close` (setting `git.pr`), and the
gate looks a write's mode up by its setting. `adopt_batch` adds them to the list it already passes
to `gate.approve`. No real run reaches these two writes today: `_rename_gate` refuses every rename
under quiet and stealth, and `_placement_gate` refuses `repo`. The gate is for the day the rename is
built. The comment on the old PR stays under `forge.comments`, which `_tracking_gate` checks first.
`close_pr` and `delete_branch` join the methods the forge-write tripwire watches.

### Trust (R6 to R8, R10)

`fr.epic.guards._run_config` already reads the triage configuration for a command that has no
collected facts, on a forge that serves it and on one that does not. It moves to
`fr.triage.config_trust` as `reviewed_config`, and `guards` calls it there; the words "epic author
trust" stay with `guards`. A second function there, `trusted_accounts(client, repo, root, viewer)`,
returns the logins (`claim_trusted`) and, when the read failed, the line to print. It catches the
forge's own errors (`FORGE_ERRORS`: a rate limit, a 5xx, no access) as well as an invalid
configuration, because `reviewed_config` lets the first through and the debt command would end on
them. `debt_cmd._trusted` adds the bot's logins and compares with `logins.matches`, giving it the
record's account type.

`archive_followups.is_owned_issue` and `owned_owed_key` take the trusted logins instead of one
login and compare with `matches`. `fr archive` and `fr journal resolve` pass the viewer alone. In
`gatebackfill` the `me: str` of `apply`, `close`, `candidates` and `trackers` becomes that set. An
empty viewer still trusts nothing on its own. The driver passes the `pr_authors` it collected, so a
gate pass there costs no extra read.

`BOT_LOGINS` drops the bare `github-actions`. `acceptance_cmd` stops comparing stripped names and
uses `matches` with the comment's account type. Collected facts keep an issue's author as a string
only, so `collect._issue` writes a bot whose record gives a bare login as `x[bot]`. The string then
carries the type, and `debt.trusted_authors` and `intake` need no change of their own.

### Redaction (R9)

`_TOKEN_PARAM`'s second alternative becomes any word that ends in `token`; the first, the bare
`token` that is not a URL path segment, stays.

### Tests beside the plan's

Where the plan and this spec differ, the spec holds. The plan's test steps also cover:

- **Locks (P1.T3).** `_move_lock` over an unsafe lock and over an `OSError`: a `TriageError` naming
  `FR_TRIAGE_LOCK_DIR`. A second hard link to a file of the user's own: refused, and that file keeps
  its mode and content. The text of each refusal: the file and "remove it", or the directory. An
  empty `FR_TRIAGE_LOCK_DIR`: the default directory, and the current directory keeps its mode and
  gains no file.
- **Claims (P1.T4).** `batch cancel` of a dispatched batch, whose checkout forbids comments while the
  forge allows them, and of a wave batch that never dispatched and has no clone.
- **Trust (P1.T6).** `trusted_accounts` over a forge error as well as over an invalid configuration,
  for `fr debt issue`, `fr gate backfill` and `fr gate pass`: one line, and today's accounts. The
  driver's gate pass closes a tracker by another collected `pr_authors` login, with no configuration
  read of its own. The tests over the moved epic reader are test_epic_publish.py,
  test_migration_run_issue.py, test_real_glabclient.py and test_real_teaclient.py. That `fr archive`
  and `fr journal resolve` keep to the viewer is tested beside their existing owed-issue tests.

### Not in this change

The other checks that trust only the running account, such as the gate-pass retry
(`gate_cmd._require_fr_pass`), `fr archive` and `fr journal resolve`, keep doing so: the operator
chose the debt issue and the gate backfill. `fr_herdr.managed` has its own locks in its own
directory.

## Design shape

```diff
  packages/fr/src/fr/
    file_lock.py                  # the shared OS lock
+     open_lock_file              # private directory, no links, the user's own regular file
+     FileLockUnsafe              # refused, never waited on
    git_policy/writer.py          # RemoteWrite kinds delete and close
    archive_followups.py          # is_owned_issue, owned_owed_key take the trusted logins
    debt/render.py                # BOT_LOGINS without the bare name; *token parameters
    commands/
      debt_cmd.py                 # _trusted: viewer, bot, pr_authors, by account type
      acceptance_cmd.py           # the report comment's author, by account type
      gate_cmd.py                 # passes the trusted logins to the tracker closes
      journal_cmd.py              # passes the viewer alone
      triage_batch_cmd.py         # batch cancel's claim policy
    epic/guards.py                # calls config_trust.reviewed_config
    gatebackfill/                 # trackers and comments of any trusted login
    triage/
      claim_writes.py             # takes the caller's policy
      claim_sync.py               # ClaimEnv.policy_of, and a checkout's policy for it
      wave_driver_ports.py        # DriverState declares policy
      wave_driver_snapshot.py     # policy_of = WaveDriver.policy
      wave_driver_execute.py      # the gate pass passes the collected pr_authors
      batch_dispatch.py           # policy_of = the checkout's policy
      operation_lock.py           # the holder note, only when the user's own
      state_home.py               # the one lock directory; hold_shared, _move_lock
      batch_adopt.py              # delete and close join the one question
      config_trust.py             # reviewed_config, trusted_accounts
      collect.py                  # an issue's bot author keeps its type
```

## Verification

- claims-follow-the-commands-policy: none — fake forge clients and checkouts whose settings differ; the regression tests in CI verify it
- lock-files-are-private: none — tests in CI plant links, loose modes and a foreign owner in a temporary directory
- adopt-asks-before-close-and-delete: none — no real run reaches these writes yet; tests in CI drive the plan and the question
- debt-writes-trust-pr-authors: none — fake forge clients with two accounts; the regression tests in CI verify it
- camel-case-tokens-are-masked: none — a pure function; the tests in CI verify it
- debt-bot-is-known-by-account-type: none — author records in each adapter's spelling; the tests in CI verify it

gate: developer

Nothing here needs a step after the merge, so there is no Test Plan.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-forge-writes--forge-writes | `derio-net/super-fr` | `2026-12-batch-forge-writes--forge-writes` | — |
