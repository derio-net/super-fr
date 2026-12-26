# Only the operator can approve a merge

Three asks, three phases, one PR.

1. **Who may approve (super-fr#1798).** The `approvers:` list, the check on every pass, preapproval
   and the pages. It goes first: the other two do not depend on its behaviour, but they touch the
   same trust reader and docs pages.
2. **Which gate passes count (super-fr#2006).** One rule for fr and the release checker, then every
   reader of a pass label.
3. **What a session on a run may type.** The shell guard on four harnesses, the briefs and the
   check over fr's own text.

Each phase writes its own part of the docs and its own scenario. No phase changes a login, a token,
a role or a ruleset, and none adds the list to this repo's configuration.

Rules for every phase: pytest with `-n 4` at most and one run at a time; CI is the suite evidence;
never add `approved-fr` or a pass label to a real PR, never merge and never mark a PR ready.
Batches `landing-evidence` and `session-evidence` work in parallel and also touch
`triage/ledger.py`, `run/` and the docs, so keep edits there small.
