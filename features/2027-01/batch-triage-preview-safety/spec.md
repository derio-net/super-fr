---
fr_schema: 4
---

# Copied triage directories stay off the live state branch

Issue: derio-net/super-fr#2417.

## Problem

Every triage command reaches its state directory through `resolve_state_dir`
(`packages/fr/src/fr/commands/triage_cmd.py`), which fetches the scope's state branch and, when
the command changed a carried file, pushes it. Nothing records which directory is the scope's
own. A copy made with its `.git`, `.state-ref` and `scope-durable.yaml` carries the base of the
last push, so the compare-and-swap accepts it. `fr triage overview --dir <copy>` stores a
snapshot, evicts the oldest one, and pushes both changes to the live branch. The copy also
carries `scope.yaml`, whose `publish:` command uploads the rendered page.

A lease, a local lock or a matching tip cannot tell a copy from the original, and neither can
any file that is valid wherever it lies.

## Requirements

| ID | Requirement |
|---|---|
| R1 | A state directory is a confirmed writer only when its own file `.state-writer` names that same directory on disk and the scope's id. A copied, moved or unreadable `.state-writer` confirms nothing. |
| R2 | The scope's default directory, `~/.cache/fr/triage/<scope>/`, confirms itself the first time it would sync, publish, alert or act, when it holds no `.state-writer`. This is so however the directory is named, `--dir` and links included, and whichever command comes first. When it holds one that names another directory or scope, or its `.state-ref` records the branch of another scope id, it is not a writer. |
| R3 | `fr triage state writer` prints whether the resolved directory is a confirmed writer and why not. With `--yes` it confirms that directory. It reads and writes no remote, and a second confirmed directory does not undo the first. |
| R4 | In a directory that is not a confirmed writer and records a state repo, no command fetches the state branch or pushes to it on its own. A command that only reads, renders or edits local state does its work on the local files, exits as it otherwise would, and prints one notice on stderr that names the directory, says nothing was fetched or pushed, and gives the `fr triage state writer` command for it. |
| R5 | Every push to the state branch checks the writer itself, the lease's release included, so a caller that skips the command boundary is refused with the same reason and nothing on the remote moves. |
| R6 | In a directory that is not a confirmed writer, with or without a state repo, a command asked to write the forge, a runner session, the queue, a claim or the drive lease exits 2 before any of these, naming the `fr triage state writer` command. A dry run of the same command still prints its plan. A command that by its options writes only the local file runs. |
| R7 | The `publish:` and `alert:` commands of `scope.yaml` run only from a confirmed writer, whether or not the scope has a state repo. A withheld publish is one warning and changes no exit code. |
| R8 | A confirmed writer behaves as before: fetch, push, snapshot retention, privacy guard, lease, and compare-and-swap. A confirmed writer whose branch moved is still refused or brought up to date by the existing rules. |
| R9 | `fr triage drive pass` given an empty directory (no carried file and no recorded base) confirms it, because fr fills it from the branch itself. An explicit `fr triage state fetch` still restores into any directory and never confirms it. |
| R10 | `.state-writer` stays on the host: it is never on the state branch or in an export, and the move of an older clone's state neither carries it nor counts it as state. |
| R11 | The triage page and the `fr-triage` skill say how to render a disposable preview, how to confirm a custom directory, and that an existing custom directory needs this once after the upgrade. |

## Design

### The record

`fr/triage/state_writer.py`, a new module, owns the file and the decision:

- `WRITER_FILE = ".state-writer"`: one JSON object, `{"path": <real path>, "scope": <scope id>}`.
- `refusal(state_dir, scope_id)` returns why the directory is not a confirmed writer, or None. It
  reads the file and compares with `os.path.samefile`, so a link to the directory or a spelling
  that differs in case still matches, and a copy never does, even when the original is gone. An
  unreadable or malformed file is a reason, never an exception.
- `confirm(state_dir, scope_id)` writes the file atomically.
- `writer_refusal(scope, state_dir)` is what every caller with a scope asks: it confirms the
  default directory when R2 allows it, then returns `refusal`. It never creates a directory.
- `StateWriterUnconfirmed(TriageError)` carries the text and the command. The command is printed
  with the scope's `--repo` or `--org` and, for a directory that is not the default, its `--dir`,
  shell-quoted.

The file binds to a place. That is the difference from `.state-ref`, which is valid anywhere. The
scope id is checked too, and before a default directory confirms itself so is the scope id in the
`ref` of its `.state-ref` (the branch or the legacy ref; a base with no `ref` says nothing): a home
copied to another host mints another id, and its push would otherwise create a new branch in the
state repo.

`fr/triage/state_home.py` treats the file as it treats the locks: `_kind`, `_Skip`, `_keep_all`
and the comparison in `_install` do not see it. A cache that holds only `.git` and the file is
still empty, and a cache an older fr wrote is still judged by its other files.

### The boundary

- `_sync_with_ref` asks `writer_refusal` once the scope has a state repo and a clone. A refusal prints
  the notice and returns with no fetch and no push. `_push_if_changed` asks again, because a first
  `collect` may choose the state repo during the command.
- `push_state` in `fr/triage/state_ref.py` and `fetch_now`, which only drivers call, ask
  `writer_refusal` first and raise `StateWriterUnconfirmed` (R5). So `fr triage state push` and
  `reconcile-closeout --yes`, which skip `_sync_with_ref`, work at once from the default directory.
- `release_lease_ref` has the scope id and no scope: it asks `refusal` and returns `nothing` with
  the reason, as its contract says, and never raises. `release_now` asks `writer_refusal` before it,
  so the default directory is confirmed there too and the reason it returns names the command.
- `fetch_state` itself does not check: the explicit `fr triage state fetch` changes only the
  directory it was given. A test holds that it restores into an unconfirmed directory and leaves it
  unconfirmed.
- `resolve_state_dir` and `_load_state` take `acts`. When it is true, a refusal is exit 2 (R6). The
  acting commands pass it: `batch create`, `edit`, `cancel`, `dispatch`, `replace`, `adopt`, `merge`
  and `drive`, `claim sync`, `take` and `release`, `scope retire`, `clean-labels`, `queue retry` and
  `release`, and `lease take`, each with its `--yes`; `drive failures` with `--file --yes`; and
  `drive pass`, `drive record`, `queue add` and `queue remove` always. `batch cancel --orphaned`
  writes only the local event, so it does not act. The `--yes` of `batch create` and `edit` is the
  request to write claims, so it acts whatever the batch then owes.
- `drive pass` confirms an empty directory first, then fetches, then resolves with `acts` (R9).
- `fr/triage/drive_errors.py` lists `StateWriterUnconfirmed` among the refusals, so a running
  driver stops with a reason instead of retrying, and its resume line names the command. This is
  what an operator sees when a driver on an existing custom directory restarts itself onto this
  release: it stops before it acts, and goes on after the one command.
- `triage_kanban_cmd.publish` and the driver's alert read ask `writer_refusal` before they run a
  command from `scope.yaml`.

The check needs no scan of sessions, processes or other directories, and does not read the lease.

### What a copy still does

It reads, renders, collects and edits its own files. A snapshot it stores or evicts is its own.
A later `fr triage state writer --yes` in it is an explicit act: from then on the compare-and-swap
and the unpushed-changes rule of `fetch_state` protect the branch, as between two hosts.

### Limits

- A directory confirmed once stays confirmed until its `.state-writer` is deleted. Copying live
  state over a confirmed scratch directory leaves it a writer.
- A default directory copied under another `HOME` before this release first used it carries no
  `.state-writer`, so it confirms itself there when the host id was copied with it, or when its
  `.state-ref` names no ref. Once the original has been used, a copy of it is refused.
- An fr older than this release ignores the file.

## Design shape

```diff
  packages/fr/src/fr/triage/
+   state_writer.py     # .state-writer: the record, refusal, writer_refusal, confirm, the error
    state_ref.py        # push_state and release_lease_ref refuse an unconfirmed directory
    state_home.py       # the move of an older copy does not see .state-writer
    drive_errors.py     # the error is a driver refusal, never a retry
  packages/fr/src/fr/commands/
    triage_cmd.py       # _sync_with_ref, _push_if_changed, fetch_now, acts=
    triage_state_cmd.py # fr triage state writer
    triage_kanban_cmd.py, triage_drive_loop.py  # publish and alert only from a writer
    triage_batch_cmd.py, triage_claim_cmd.py, triage_queue_cmd.py  # the acting commands pass acts=
    triage_drive_cmd.py # acts=, and drive pass confirms an empty directory
  docs/explainers/fr-triage.md, plugins/super-fr/skills/fr-triage/SKILL.md  # previews, custom directories
```

```text
fr triage <command> --dir X
  resolve_state_dir(acts)
    not a writer, acts         -> exit 2, names `fr triage state writer`
    no state repo              -> nothing to sync, runs as before
    writer                     -> fetch, run, push if changed
    not a writer, reads/edits  -> notice, run on local files, no fetch, no push
  push_state / release_lease_ref -> check again, whoever calls
  publish / alert              -> only from a writer, state repo or not
```

## Verification

strategy: candidate

The scenario `tests/scenarios/triage-preview-copy.sh` runs the installed CLI with a synthetic home,
a synthetic scope and a bare local remote. It reaches no network, real scope or running driver.

## Test Plan

Nothing to walk: the candidate scenario runs the real CLI against a disposable local remote before the merge.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2027-01-batch-triage-preview-safety--triage-preview-safety | `derio-net/super-fr` | `2027-01-batch-triage-preview-safety--triage-preview-safety` | — |
