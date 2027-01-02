```diff
  packages/fr/src/fr/triage/
+   issue_list.py      # which group, state, parking reason and filter values an issue has;
+                      # the filters, groupings, sorts and built-in views of each side
    filters.py         # one bar per side, the side switch, grouping, total (matching) counts,
                       # and which side and grouping an address or an anchor opens
    render.py          # the Issues page: every issue once, in its group; the pull requests side
-                      # _parked, _awaiting_live, _section, _issues_dims
+                      # _group, _reason, _debt_list, _sided
    components.py      # fold(counts=), count_span; a fold inside a hidden side is not read
    inspector.py       # `/` and the kept place use the bar that shows
    sets.py, check.py  # is_unranked, one rule for the list and the page's counts
    fragments.py       # renamed_notes words an old section name as a group of the list
    origins.py         # its counts come from the shared script
-                      # GROUP_COUNT_SCRIPT
  packages/fr/src/fr/commands/
    triage_cmd.py      # _page_manifest: `parked` and `awaiting-live` are now the issue list
+ tests/scenarios/issue-filters.sh   # builds the pages and checks the files they leave
```

```text
address -> side that opens (filters.py)        issue -> group (issue_list.issue_group,
  show=prs                   Pull requests       the first that applies; one row per issue)
  only #inspect=<item>       the item's side     Awaiting live
  only pull request filters  Pull requests       Debt
  an anchor                  the side with it    Duplicates
  anything else              Issues              Parked
                                                 its tier
while Pull requests shows, the address           Unranked
says show=prs, however it was chosen             Other
```
