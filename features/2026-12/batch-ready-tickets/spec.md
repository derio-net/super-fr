---
fr_schema: 4
---
# Ready tickets of every live run (S4-B)

`fr run status` answers for one run, from the checkout that holds it. Nobody can ask what every
run waits for: which tickets could start on this host, which on another, and why the rest cannot.
This feature adds that listing, read only, from the base clone and from any placement, and the
`Source` that the Local Router (S4-D) will read it through.

It is part B of #1656 (S4), whose operator decisions of 2026-12-22 hold here, with decision D4 of
#1652: a cursor in the space registers its run, and being listed admits nothing. Nothing is
started, claimed or routed by this change. `fr/triage` and `fr/isolation` are not edited.

Every run today is solo, because `staffing: stations` is refused until S4-D. The listing shows
them all with their answers, and offers none.

## Requirements

| ID | Requirement |
|----|-------------|
| R1 | `fr run ready` lists every live run of the repo, from the base clone or any workspace of it: the run, its next ticket (step and phase), the ticket's station, whether it can start on this host, whether it can start elsewhere, and the exact reason for each no. It covers the runs of the repo's own placement (`repo` or quiet) and the stealth runs that have a workspace on this host. `--json` prints the same as data. |
| R2 | The next ticket and the reason it waits come from the one decision `fr run status --json`, pickup and dispatch already use. That decision takes its inputs from a source: a checkout, as today, or one commit of the placement branch with one commit of the product branch. The same published state gives the same unit through both, and no caller of the checkout form sees a different answer than before. |
| R3 | A ticket can start **here** when this host has the run's workspace and the decision does not wait. It can start **elsewhere** when the cursor, every input and the product code are published and the decision does not wait. A stealth run can never start elsewhere. When the published state or code of a run is newer than this host's, the ticket shown is the published one, and it cannot start here until this checkout is brought up to date. When this host holds newer state of the run that is not published, with or without a workspace, it cannot start elsewhere. When both sides have moved it can start nowhere, and the reason says so. |
| R4 | A run is live when a branch claims its feature and that feature has not merged. Quiet plan discovery and this listing share one implementation of that rule, forge check for squash merges included; quiet discovery keeps refusing a whole batch over one uncertain feature. Under `repo` a run is live until the default branch holds its cursor, live or archived, with the same run id and the same branch. |
| R5 | A run that cannot be read or judged is named with the reason, never dropped, and does not hide the others: a cursor this fr cannot parse or a newer fr wrote, a missing or changed input, an unknown workflow, a merge state the forge did not give, a workspace whose placement no longer matches, a workspace record fr cannot read, a cursor that names a branch which does not exist. The command then exits 1. When the placement branch itself or the default history cannot be read, or the placement branch is still in the old layout, it exits 2 and lists nothing as if it were complete. |
| R6 | A run of a schema-1 workflow, a paused run and a solo run are listed, and never offered: the listing says which of the three holds, in words, beside the two answers. |
| R7 | `RunSource` implements the `Source` protocol of `fr_dispatch`: it yields one run-unit `WorkItem` for each offered ticket that can start here or elsewhere, carrying the unit and both answers. It reads again only when a ref, the origin's list of branches, a workspace (its commit, its uncommitted fr files, its record) or the set of workspaces has changed since its last read. A read in which the forge or a remote did not answer, or a local publication was unfinished, is not kept. A failed read raises; it never yields an empty list. An item is an offer, not a permission: whoever starts it goes through the same decision again. |
| R8 | The command fetches first: the origin's branches, and the tracking branch of each stealth run. It moves remote-tracking refs and nothing else, and deletes none; a branch that is gone from the origin counts as not published. `--no-fetch` starts no git network process, reads what was last fetched, a branch deleted since then included, and says so; the forge is still asked which branches merged. A failed fetch of the origin exits 2 and names `--no-fetch`; a failed fetch of a tracking repo names that run's reason. A repo with no origin lists its workspaces, and nothing can start elsewhere. |
| R9 | A run whose last step is done and whose branch has not merged is delivered: it has no next ticket, whatever gate its pull request still waits for, and is not a row. The text output counts and names them in one closing line; `--json` has them in full. |
| R10 | Apart from R8's refs, the command and `RunSource` write nothing that lasts: no cursor, journal, record, branch, worktree, label or comment. No temporary copy, and nothing the process remembers about one, outlives the read. |
| R11 | The operator documentation explains the listing, its two answers, the three reasons a run is not offered and the exit codes, and the generated command tables list the command. |

## Design

### One decision, two sources (R2)

`fr/run/ticket_source.py` (new) holds the source: a frozen value with the product repository
`root` (where git objects are read), the artifact `layout`, the product `head`, the product
branch it stands on, `config_root` (where the workflow shape and the settings that judge a
followup are read), and the origin's branches when they were asked for. Two constructors:

- `checkout(root)`: today's reads. The layout is `layout_for(root, read_only=True)`, the head is
  `HEAD`, `config_root` is the root.
- `published(...)`: a context manager over one placement commit and one product commit. It
  copies every part of the run's feature (`own_parts`) and `repo/` into a temporary directory
  (under `repo`, the branch's artifact directories and its `.fr/`), builds the layout over the
  copy with its index read from the commit, and on exit removes the copy and what the process
  remembers of it (`paths._SOURCES`, `model._OBSERVED`, the `clean_index` cache). Files are
  copied as bytes, so a binary attachment is no obstacle; a link or a submodule refuses, naming
  it. An old path that leads into another feature is "unowned" here as in a checkout.
  Under quiet `config_root` is the product root, so the workflow comes from the reviewed tip of
  `fr-config` as for any other command; under `repo` it is the copy.

`tickets.decide`, `next_unit`, `_blockers`, `refresh_gate`, `verify_cursor`, `verify_disk` and
`project`, and `ticket_inputs.collect`, take the source instead of building a layout from a root;
`project` loads the cursor and resolves the manifest through it too, and `followup.obligations`
gets its `config_root`. The helpers they call that read the plan or an emitted artifact
(`steps.group_phases`, `adopt.plan_phase_tags`, `steps.phase_tier`, `brief.dispatch_tier`,
`brief.manual_placement_errors`, `solo.require_inputs`, `solo.require_owned`,
`solo.check_member_stop`) take an optional `layout`, defaulting to today's. Callers that mutate
pass `checkout(root)`; none of them may take a published source.

`Inputs.publication` stays the remote answer of a checkout. For a published source everything
read is published by construction, so its answer checks what remains: the cursor's branch is the
one the feature is claimed for, the product branch exists, and an issued ticket's product head is
in it. Both ask the source's list of the origin's branches first, when it has one, so a leftover
remote-tracking ref does not read as published. `publication.waiting` (an interrupted local write)
applies to a checkout only.

A repo workflow shape under quiet is read only while the forge protects `fr-config`, and
`protection.fetch_tip` would fetch that branch inside the read. The command has fetched it
already, or was told not to, so it records that with `fr.config.protection` before it reads, and
no read fetches.

### Which runs are live (R4, R5)

`fr/placement/live.py` (new) takes the rule out of `fr.placement.dispatch`: `LiveFeatures(view)`,
over a placement view and so over quiet and tracking branches alike, answers `state(feature,
merged_prs)` with `live`, `landed` or `waiting` (pushed with no claim), or raises with the reason.
The forge reader comes with each question, because quiet discovery owes a plan with no forge
origin its own target repo. It holds what `_landed`, `_unclaimed`, `_waits` and `_graph` hold now,
and reads the claims of all features asked about in one go. `QuietPlans` keeps its own checks at
construction (a converted branch, no invalid feature) and lets the first uncertainty refuse the
batch, as today. The listing names one feature's layout problem or uncertainty as that run's, and
refuses as a whole only what R5 says.

Under `repo` there is no claim file. A run belongs to the branch its cursor names. A cursor found
on another branch is a copy, and ignored, when the named branch (on the origin or in a workspace
here) carries it too or it has landed; otherwise it is named: its branch does not exist or lacks
it. A cursor that does not parse is named unless the default ref holds the same bytes. Every
remote-tracking branch is listed in one batched read.

### The listing (R1, R3, R5, R6, R9)

`fr/run/ready.py` (new, pure of the CLI) builds a `Listing` of rows, delivered runs and
unreadable ones:

1. The main checkout names the placement (never the marker of the workspace the command runs in)
   and the workspaces: `list_states`, read only, plus the current checkout. `list_states` skips a
   record it cannot read, so each record file it did not return is named. A workspace that acts
   for a gate stage (`acts_for`) is not a run's workspace.
2. Published runs come from the placement branch (quiet) or the remote branches (`repo`);
   local ones from each workspace's own layout, stealth ones only from there. A feature that sits
   in the quiet `fr` checkout but is neither pushed nor has a workspace is listed too: "not
   published, no workspace on this host".
3. For each live run, with or without a workspace, this host's copy of the feature (its commits
   and uncommitted files in the placement checkout) is compared with the published one, all its
   files and not the cursor alone. It is behind when the last published commit that touched the
   feature is missing here, ahead when it is here and the files differ, and diverged when that
   commit is missing and this host changed the feature as well. A workspace whose product branch lacks
   commits of the origin's is behind too.
4. Each live run gets one decision: the checkout's for a workspace that is not behind, else the
   published one. The unit's `action`, `blockers` and `wake`, and step 3's answer, become the two
   answers. `action: complete` is a delivered run (R9). The withheld reasons (R6) are separate.

A unit that a session already holds waits for its return, so it can start nowhere. The fields come
from `project`, which already strips paths and credentials.

`commands/run_ready_cmd.py` (new) registers `ready` on the `run` group, fetches, prints and sets
the exit code; `run_cmd.py` is held to a line budget and does not grow. `run ready` joins
`placement.modes.READS`. The fetch asks `ls-remote --heads` for the origin's branches, then
fetches them with forced refspecs (a rewritten branch is no failure) and `--no-tags
--no-write-fetch-head`, without `--prune`: another tool may still need a ref whose branch is
gone, so the listing leaves it and does not count it as published.

### The source (R7)

`fr_dispatch/run_source.py` (new) holds `RunSource(root, forge, refresh)` with `name = "runs"`.
`discover()` calls `refresh` (the command's fetch, or nothing), then compares R7's facts in one
digest with the last read's: the refs of the product and tracking clones (`fr-config` among
them), the origin's branches, each workspace's and placement checkout's `HEAD`, the bytes of their
uncommitted artifact and `.fr/` files, and the bytes of the state records. A change of nothing but
the forge's protection of `fr-config` moves no tip; it is seen at the next read, and the decision
made at dispatch sees it in any case. It composes `run_item_id(repo, run)`; a repo with no
`owner/name` cannot be composed and raises. It never touches a runner, and `tick` does not know it.

`staffing` can only be `solo` today, so a test reaches an offered ticket by handing the listing a
shape copied with `staffing: stations`; the manifest grammar is not changed here.

### Not in this feature

Admission, claims by a Router, leases, host bindings and capacity belong to S4-A, C, D and E.
The command shows no host capacity and says nothing about who may start a run.

## Design shape

```diff
  packages/fr/src/fr/
+   run/ticket_source.py          # where a decision reads: a checkout, or published commits
~   run/ticket_inputs.py          # collect(source, ...) instead of collect(root, ...)
~   run/tickets.py                # decide, project and refresh_gate over a source
~   run/{steps,adopt,brief,solo,followup}.py  # plan and artifact helpers take an optional layout
~   run/{returns,plan_table,boundary}.py  # callers pass checkout(root)
~   commands/{run_cmd,push_cmd}.py  # the same, no other change
~   config/protection.py          # a tip the command fetched is not fetched again
+   run/ready.py                  # every live run: ticket, two answers, withheld, unreadable
+   placement/live.py             # live, landed or waiting: one rule for one feature
~   placement/dispatch.py         # QuietPlans asks placement/live.py
~   placement/modes.py            # `run ready` only reads
+   commands/run_ready_cmd.py     # fr run ready: fetch, print, exit code
+ packages/fr-dispatch/src/fr_dispatch/run_source.py   # RunSource, a Source of run items
~ packages/fr-dispatch/src/fr_dispatch/protocols.py    # Source's docstring names it
+ tests/scenarios/ready-tickets.sh
~ docs/reference/{cli,dispatch-lifecycle}.md, README.md, AGENTS.md
```

```text
fr run ready
  fetch origin (and each stealth tracking branch)
  live runs = published (placement branch | remote branches)  +  workspaces here
              judged by placement/live.py; uncertain -> named
  for each: source = checkout | published commits
            unit   = tickets.project(source)
            here?      workspace, not behind or diverged, not waiting
            elsewhere? published, this host not ahead or diverged, not stealth, not waiting
            withheld:  schema 1 | paused | solo
```

## Verification

strategy: candidate
gate: developer
- ready-tickets-listed: candidate — R1, R3, R6, R9: `tests/scenarios/ready-tickets.sh` builds a repo, a quiet and a stealth fixture with local bare remotes and runs the installed `fr run ready` from the base clone, with a workspace, without one, with unpublished state, with newer published state and with a delivered run.
- ready-tickets-one-decision: candidate — R2: the same scenario compares the unit of the listing, read from a second clone that has only the published commits, with `fr run status --json` in the run's own workspace.
- ready-tickets-unreadable-named: candidate — R4, R5: the same scenario with a cursor from a newer fr, a missing plan, a forge stub that fails, and a merged and a squash-merged run.
- ready-tickets-source: candidate — R7: the same scenario drives `RunSource` from the installed `fr_dispatch`: nothing offered for solo, schema-1 and paused runs, and no second read until a ref moves. Its fixture's origin has an `owner/name`, as the other quiet scenarios give theirs.
- ready-tickets-read-only: candidate — R8, R10: the same scenario compares every local ref, worktree, status and the temporary directory before and after, and runs `--no-fetch` with the origin unreachable.

R11 has no row: `fr docs check` in CI and at `deliver`, and the generated-table tripwire, hold it.

## Test Plan

None: every requirement is proven by CI and the candidate walk before merge; no row needs a released build.

## Implementation Plans

| Plan | Repo | File | Depends on |
|------|------|------|------------|
| 2026-12-batch-ready-tickets--batch-ready-tickets | `derio-net/super-fr` | `2026-12-batch-ready-tickets--batch-ready-tickets` | — |
