```diff
  scripts/install.sh                         # omp section
+   omp_build_copy          # ~/.cache/fr/omp/marketplace: version `current`, release in hooks/VERSION
+   omp_register_copy       # add, update, or (registered elsewhere) remove and add; upgrade only from the copy
+   omp_recovery_message    # only when a versioned plugin became `current` in this install
~   --uninstall             # the copy and an interrupted build's directories go too
  packages/fr-omp-extension/src/
+   plugin.ts               # where the plugin is, and every file the extension reads from it
~   release.ts              # hooks/VERSION first
~   index.ts
~     createExtension: the rules, read at load and shared by every session of the process
~     session_shutdown: reason "reload" keeps the workspace binding
~     tool_result, before_agent_start: installed release != loaded release -> notice
~     one place composes the status line: segment then notice, or the not-armed warning alone
  plugins/super-fr/hooks/pre/fr-omp.js       # rebuilt bundle
  packages/fr/src/fr/harness/parity.yaml     # omp notes
  docs/omp.md, docs/reference/install.md
  tests/
+   scenarios/omp-upgrade-live.sh            # real omp and fr, scripted model, throwaway home
+   scenarios/_omp_upgrade_walk.py
~   integration/test_install_omp.py          # stub omp, runs in CI
+   fixtures/omp/events/session_shutdown-main-{reload,shutdown}.json
```

```mermaid
sequenceDiagram
  participant I as install.sh
  participant O as omp plugin directory
  participant S as open omp session
  I->>O: upgrade replaces the content of ___current
  S->>O: next dispatch finds the new agent files
  S->>S: hooks/VERSION differs from the loaded release
  Note over S: status line asks for /reload keep
  S->>O: /reload keep loads the new extension
  Note over S: same conversation, same workspace binding
```
