Where each part of the change lives:

```diff
  scripts/
    changes.py                    # load_released reads at frCommit; a file whose content did not change counts for nothing
    release_program.py            # facts with no frCommit read at fr_sha; the `landed:` trailer; `notes`
    release_forge.py              # the pages of fr's push log, then fr, credential-free
    release_check.py              # places the PRs, names the ones left out, refuses notes it did not read
  packages/fr/src/fr/
    placement/
      pushlog.py                  # PushLog.before(when)
+     release_reader.py           # which files the release's reader could pick
+   release_fragments.py          # place(): frCommit and frPrevious for each PR
    ghclient.py, real_gh*.py      # branch_moves takes its page limit
    commands/release_cmd.py
+     fragments                   # fr release fragments --from-json
    triage/
+     approved_fragment.py        # FragmentReader: the digest now, and just before a time
      approval.py                 # judge_label: whose label, which diff, which fragment
      model.py                    # fragment, voided_by; judgements schema 20
      release_facts.py            # places the merged PRs; a slot's digest against its approval
      queue_release.py            # the facts carry both, and the slot's own PRs
      queue_exec.py, queue_release_exec.py   # a landing waits for inputs it cannot read; a slot
                                  # with no release is compared again before it lands
      wave_queue.py               # a train with a held member stays as it is
      wave_driver_reads.py        # one fragment reader per repo and pass; the driver's verdicts for its pages
      operator_entries.py         # a preapproval records the digest
      board_reads.py, views.py, readiness.py # a fragment's void is said as one
```

How a fragment is bound:

```text
label added ─▶ a login that may approve?  digest when labelled == digest now?
                 no → not recorded, say why     yes → approval {head, patch_id, fragment}
each pass   ─▶ digest now == recorded?   no → void, like a changed diff
                                         (digest = path, content and pick order)
                                         unread → held; a train that holds the PR waits
slot build  ─▶ digest at fr_sha == recorded?   no, unread or none → not built
landing     ─▶ a slot with no release: the same, at fr fetched just before
merged PR   ─▶ push log: fr just before the merge
                 at most: the release's fr commit, and the fr-commit of the first
                 release that holds the PR
                 cannot be told → no release, no tag, the PR and the reason named
               the same code in the driver and in the check before the tag
```
