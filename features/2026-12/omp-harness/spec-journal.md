<!-- fr:journal-schema=5 -->
# Journal: 2026-12-15-omp-harness

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-15T05:52:44+00:00 input=true -->
### brief · discovery · Operator brief, verbatim

"support the omp harness (oh-my-pi) fully"

Invoked as `/super-fr:fr-brainstorming support the omp harness (oh-my-pi) fully`.

<!-- fr:journal kind=decision scope=spec id=d-scope created=2026-12-15T05:55:05+00:00 decided_by=operator -->
### d-scope · decision · omp only, at full parity

Asked whether to take omp alone, omp + Pi, or revive the November three-harness design (Copilot CLI, Pi, omp; branch feat/copilot-plugin, never past brainstorm). Operator chose omp only, at full parity. Pi and Copilot CLI stay later features.

<!-- fr:journal kind=decision scope=spec id=d-delivery created=2026-12-15T06:01:49+00:00 decided_by=operator -->
### d-delivery · decision · omp gets super-fr through the Claude marketplace

Measured 2026-12-15 on omp 19.6.1 (throwaway HOME): omp installs this repo's Claude marketplace and the super-fr plugin natively; its claude-plugins provider loads skills/, rules/, commands/, agents/ and .mcp.json, and loads only .ts/.js modules under hooks/pre|post/ as extension modules (hooks.json is never read; .sh files there are discovered but never run). Operator chose to ride the marketplace: install.sh runs omp plugin marketplace add + install super-fr; skills, rules and agents come from plugins/super-fr unchanged; the gates ship as one bun-bundled extension module generated into the plugin and guarded by a drift tripwire. No .omp/ mirror.

<!-- fr:journal kind=decision scope=spec id=d-core created=2026-12-15T06:02:21+00:00 decided_by=operator -->
### d-core · decision · Extract a shared TypeScript core from fr-opencode-plugin

Operator chose to move fr-opencode-plugin's harness-neutral modules (marker, git, fr, spawn, guard, push, nag, pin, rules, idle, bind, sentinel) into packages/fr-harness-core; OpenCode and omp become thin adapters, OpenCode's bun tests pass unchanged. Rejected importing the OpenCode plugin's modules in place.

<!-- fr:journal kind=decision scope=spec id=d-herdr created=2026-12-15T06:02:43+00:00 decided_by=operator -->
### d-herdr · decision · herdr runs omp sessions with the full lifecycle

Operator chose full herdr parity for omp: dispatch, status, focus, message, adopt, idle restart, model replacement and pane-loss recovery. fr assigns the session id at launch (omp --session-id <uuid>) and resumes by it (--restore). Rejected dispatch-only with a refusing lifecycle, and leaving herdr out.

<!-- fr:journal kind=decision scope=spec id=d-verify created=2026-12-15T06:03:53+00:00 decided_by=operator -->
### d-verify · decision · candidate by default, client-live walks before merge

Operator chose strategy candidate (scenarios install the candidate into a throwaway omp home and drive the bundled extension with captured events; fake-host bun tests per surface), with client-live operator walks before merge for the rows that need a real omp model turn or a live herdr. No post-merge gate is owed.
