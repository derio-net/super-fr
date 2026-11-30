An epic is a new artifact kind with its own journal scope, and `fr epic` reads and
checks it offline. The files this change adds or touches:

```diff
  packages/fr/src/fr/
+   epic/
+     model.py        # parse_epic: front matter, sections, the three tables
+     speclink.py     # a spec's `epic:` key, and the specs that name an epic
+     check.py        # check_epic: structure, decisions against the journal, cross-file refs
+     ready.py        # which sub-features are delivered, and what a target still waits on
+     status.py       # one row per sub-feature: spec, plans, run, issue
+     close.py        # close_plan / apply_close: the close invariant and the archive moves
+     create.py       # create_epic: the epic file and its journal
+   commands/epic_cmd.py              # fr epic create | check | status | close
    acceptance/logical.py             # `epic:<slug>#D<n>` and `#S<slug>` as logical refs
    artifacts/
      registry.py                     # the epic kind at 1, the journal kind at 5
      structure.py                    # validate_epic
      paths.py                        # the epics and epic-journals directories
+     journal_epic_scope.py           # journal 4 → 5, stamp only
    journal/model.py                  # scope `epic`, the `supersedes=` and `imported=` tokens
    commands/journal_cmd.py           # an epic journal needs its epic file
    record/model.py, record/apply.py  # a step record's journal item carries both tokens
+ tests/scenarios/epics.sh            # the candidate walk of the four verbs
+ docs/epics.md                       # the operator page
```

One path through `fr epic close`:

```text
close_cmd(slug)                       # commands/epic_cmd.py
  _repo_placement_only                # refuse under quiet and stealth
  close_plan(root, slug, issues)      # fr/epic/close.py
    load_epic                         # fr/epic/check.py: an archived epic refuses
    undelivered(...)                  # fr/epic/ready.py: any sub-feature not delivered refuses
    epic.open_questions               # any open question refuses
  without --yes: print the moves
  with --yes:    refuse on the default branch, else apply_close(plan, git mv)
```

Not in this change: publishing an epic to a forge issue, sub-issues, the triage feature
group and the fr-wayfinding skill. They are the spec's later plans.
