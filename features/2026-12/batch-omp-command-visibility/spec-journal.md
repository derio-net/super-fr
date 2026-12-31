<!-- fr:journal-schema=8 -->
# Journal: 2026-12-batch-omp-command-visibility

<!-- fr:journal kind=discovery scope=spec id=brief created=2026-12-31T18:19:44+00:00 input=true -->
### brief · discovery · Batch omp-command-visibility: super-fr#2390

Batch `omp-command-visibility` of derio-net/super-fr: 1 issue, delivered as ONE pull request.
Batch title: Show the original bash command in omp approval cards and honor existing allow rules.

super-fr#2390, "omp: the FR_HARNESS_FR prefix on every bash call hides the command in approval
cards and defeats bash.patterns allow rules". The omp extension prefixes ordinary bash commands
with an export. In ACP the prefix displaces the operator's command in approval cards and
prevents whole-command allow rules from matching. Note: Keep the user's command visible and
eligible for its existing approval rule. Preserve the fr identity check, harness detection and
approval guards, including for commands that invoke fr indirectly.

Why together: Independent wave 40 omp integration defect. Keep bash commands readable in ACP
and preserve normal allow-rule matching without relaxing approval policy or the binary pin,
including indirect calls. Keep harness detection and transcript compatibility. Use isolated
verification, no changes to live harnesses or approval settings. Use targeted checks and
configured fast tier, full suite in CI. Keep PR draft; do not approve or merge.

Done when (issue): a card shows the command as the agent wrote it, at least for commands that
do not call fr; with an allow rule for `git status*`, a plain `git status` in an `omp acp`
session runs without a card; a shell fr that differs from the hooks' fr is still refused.
Not in scope: omp's own prompting.

<!-- fr:journal kind=discovery scope=spec id=omp-env-measured created=2026-12-31T18:19:44+00:00 -->
### omp-env-measured · discovery · omp 19.9.1 passes process.env set by the end of session_start to every bash call

Measured with a probe extension under a real `omp acp`, a throwaway HOME and a mock model. The
table is in the spec's Background. omp refreshes its cached shell config after the main
session's session_start handlers, so a later write (in tool_call) does not arrive.
`pi.pi.settings.getShellConfig().env` shows what the shell gets, a dropped value included.

<!-- fr:journal kind=decision scope=spec id=q1-repair created=2026-12-31T18:19:44+00:00 decided_by=operator -->
### q1-repair · decision · Re-pin the next call only after a command that names FR_HARNESS or FR_HARNESS_FR

decider: operator. Not after source, `.` or eval, whose next call would show the prefix; not never. A sourced file that changes the pin silently is a stated limit.

<!-- fr:journal kind=decision scope=spec id=q2-verification created=2026-12-31T18:19:44+00:00 decided_by=operator -->
### q2-verification · decision · Verify with the candidate strategy; no operator check after the release

decider: operator. A scenario drives the real omp acp in a throwaway home with a mock model. CI has no omp, so the bun tests cover it there.

<!-- fr:journal kind=decision scope=spec id=env-with-fallback created=2026-12-31T18:19:44+00:00 decided_by=operator -->
### env-with-fallback · decision · Deliver the pin through omp's environment, checked per call, with the prefix as the fallback

Prefixing only commands that call fr loses the pin for indirect calls. Env delivery alone fails open where omp drops the variable (a project .env, an older omp). The per-call check keeps the pin in both.
