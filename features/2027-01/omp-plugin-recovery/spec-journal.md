<!-- fr:journal-schema=8 -->
# Journal: 2027-01-omp-plugin-recovery

<!-- fr:journal kind=discovery scope=spec id=brief created=2027-01-02T09:33:10+00:00 input=true -->
### brief · discovery · Operator brief

hmm, isn't a check of all running sessions in a system during installation a bit too invasive? What does omp do when that happens? In claude code, a `/refresh-plugins` fixes it or a restart of the harness. We need a recovery path I think, that each session can do itself. What are our options here? Start a new omp/Opus 5.6 session to brainstorm it please

Context: super-fr upgraded 11.21.1 to 11.22.0 via bootstrap while wave workers were running. omp removed the old versioned marketplace plugin directory. One existing session's task tool said Unknown agent "fr-spec-reviewer" after fr had issued a spec-review ticket but before any dispatch. Restoring the original pinned plugin files from the exact old release worked; same ticket, same reviewer. This was an emergency workaround, not a desired requirement. The operator challenges my earlier suggestion of scanning sessions to retain versions. Start with omp://marketplace.md on /reload keep vs /reload and restart, task-agent discovery, extension/hook behavior and cache. Check which apply after an EXTERNAL upgrade vs TUI change, what an agent can initiate itself vs an operator, how to preserve worktree, held tickets, answers, and avoid duplicate dispatch or mixing incompatible guards/agents. Separate supported facts from what needs a disposable test. Compare session-local detection + recovery, operator fallback, and whether anything belongs upstream vs in fr. Give the operator a concrete recommendation and discuss in your own tab before settling any decisions. No need to report back to the orchestrator unless blocked on launch.

<!-- fr:journal kind=decision scope=spec id=fixed-path-first created=2027-01-02T12:22:07+00:00 decided_by=operator -->
### fixed-path-first · decision · Give omp one fixed plugin path, if a disposable test passes

Asked: "Are you happy with C first on that condition?" (C: a fixed plugin path; condition: a throwaway-profile test shows a live session keeps finding its agents across an upgrade).
Operator: "yes, C first if the test passes."
The operator had challenged the first recommendation, which skipped C.

<!-- fr:journal kind=decision scope=spec id=old-guards-with-notice created=2027-01-02T12:22:07+00:00 decided_by=operator -->
### old-guards-with-notice · decision · A session keeps working with its loaded guards and shows a notice

Asked: may a session keep working with its old guards until someone reloads it?
Operator: "continue with the old guards, just show a notice".
Rejected: holding dispatches until a reload; a "reload required" release flag.

<!-- fr:journal kind=decision scope=spec id=scope-and-verification created=2027-01-02T12:22:07+00:00 decided_by=operator -->
### scope-and-verification · decision · Five-part scope without an automatic error hint, verified with candidate

Asked: "Are you happy with that scope, including dropping A, and with `candidate` as the check?"
Operator: "yes, happy with the scope, drop A, and candidate is fine".
Scope: fixed path; binding kept on reload; rules kept in memory; stale-guard notice; installer message for the one-time move. The omp fix is proposed upstream separately.

<!-- fr:journal kind=discovery scope=spec id=disposable-upgrade-test created=2027-01-02T12:22:07+00:00 -->
### disposable-upgrade-test · discovery · With version "current", a live omp session survives an external upgrade

omp 19.9.2, real CLI, a copy of this plugin, scripted model, throwaway HOME; the operator's omp plugin registry and cache listing were identical before and after.
Versioned: the dispatch after the upgrade failed preflight with Unknown agent "fr-spec-reviewer"; after reading skill://fr-goal it ran with the new agent file but without fr's rules.
Version "current": both dispatches after the upgrade ran with the new agent file and new rules.
Moving the source: adding over the old marketplace name is refused; remove, add, then upgrade leaves only the "current" directory.
Not tested: /reload and /reload keep, the binding across a reload, a dispatch during the directory swap.
