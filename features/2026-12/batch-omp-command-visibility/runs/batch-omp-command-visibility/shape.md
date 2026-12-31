```diff
  packages/fr-omp-extension/src/
+   shell-prefix.ts         # the pin in omp's PI_SHELL_PREFIX
+     install(pin)                 # pin first, then the operator's own prefix
+     holds()                      # read back per call: will omp add the pin?
+     beforeUserCommand(command)   # a lone !cd: one read of the prefix (or 1 s) without the pin
    omp.ts                  # + the shell-config slice of the API
    index.ts
+     load: ask `fr --identity`; session_start: await it, install the prefix
~     tool_call bash: as written when holds() and no pty, else the pin goes into the command
~     user_bash: a lone !cd
  plugins/super-fr/hooks/pre/fr-omp.js     # rebuilt bundle
  packages/fr/src/fr/harness/parity.yaml   # scope note
  packages/fr/src/fr/run/omp_store.py      # docstring only: stored commands are plain or pinned
  docs/omp.md
  tests/scenarios/
+   omp-command-visibility.sh   # real omp, ACP and terminal, mock model, throwaway home
+   _omp_acp_walk.py
~   omp-extension.sh            # binds its session, expects the plain command
```

```mermaid
sequenceDiagram
  participant M as model
  participant E as fr extension
  participant O as omp
  participant S as shell
  Note over E,O: session_start: PI_SHELL_PREFIX = export FR_HARNESS_FR=… FR_HARNESS=omp#59;
  M->>E: bash "git status"
  E->>E: gates, then holds()
  E->>O: unchanged
  O->>O: allow rule or card, on "git status"
  O->>S: prefix + "git status"
```
