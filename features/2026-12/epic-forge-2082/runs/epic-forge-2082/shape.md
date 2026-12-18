```text
publish: check the chart, prior index and live links; preview unless --yes
         recover or create each issue → save its ID → reconcile links → update the index
         GitLab/Gitea: new children carry Part of at creation, before their ID is saved
admit:   any native child (even closed) or a trusted epic index → choose a child instead
close:   open child or incomplete GitHub read → refuse before close-related writes
         generated PR text → Refs; deliver rejects a closing keyword for that issue
         last child closed → leave parent open; an explicit close still needs other gates
```
