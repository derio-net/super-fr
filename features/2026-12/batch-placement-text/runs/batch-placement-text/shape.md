What a reader is told, before and after:

```diff
  close-out brief, quiet and stealth
-   file each finding yourself; fr archive --branch <b>
+   fr closeout feature --feature <b>      # checks, files, records, pushes
  gate:ops-post@<env> holds first, fix with no plan
-   fr ops gate --run <id>                 # refuses such a run
+   fr ops apply <op> --run <id> --yes, then fr gate pass … --run <id>
  blocked tester pass, fix with no plan
-   fr closeout outcome, fr acceptance set-status --walk
+   fr tester gate --run <id> --yes
  the quiet switch
-   origin/fr
+   origin/fr-config:.fr/settings.yaml
```

Where fr reads or checks something differently:

```diff
  packages/fr/src/fr/
    artifacts/
      pipeline_text.py
+       install_parts        # what is before the URL, and the command after it
+       split_header         # a `spec:` header is a document of its own
+       _read_gitlab         # the GIT_DEPTH, variables and install a GitLab job gets from elsewhere
      consumer_pipeline.py
+       _checked             # refuses a text that is no YAML, and an edit that changes more than
+                            # the pin and the depth
+       _keeps_variables     # and one that takes a variable from a GitLab job
    acceptance/pin.py        # PIN_RE lets a command follow the URL; repin moves the commits and the tag
    placement/convert_check.py
+     _built_on              # a new branch is expected only from a run that names the spec
+     _files_last_changed    # the date to expect, read from the old branch alone
    debt/engine.py
+     open_plan_branches     # shared by the debt report and the check
    journal/model.py
+     owed_steps             # which Test Plan step an owed entry is for
+     owed_superseded        # the latest owed entry of a step stands for it
+     owed_issues            # every issue the step was filed as, closed with it
    record/apply.py          # refuses to resolve a superseded one
    commands/closeout_cmd.py # an outcome discharges every open owed entry of its step
    ops/prose.py             # an unreadable spec is refused, naming the error
    run/followup.py
+     ops_post_route         # one wording for a planless run's ops-post pass
    isolation/
      scaffold.py
+       declared_profiles    # reads `profiles:` before the first write
      types.py
+       profile_names        # no control characters
```
