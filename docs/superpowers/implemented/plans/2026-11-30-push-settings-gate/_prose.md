# Push settings gate — plan

Spec: `docs/superpowers/specs/2026-11-30-push-settings-gate-design.md` (issues #1770, #1769).

Three agentic phases, one per ask:

1. **The gate, placement move and migrate-branch** (R1–R4, #1770). The walking skeleton: its
   first task proves the new scenario runs green on the candidate install, then the
   `fr.git_policy.writer` gate lands with its unit tests, then the two placement writers call it,
   and the scenario shows a move held under `git.push: ask` with no terminal.
2. **The other run-less writers, help text and docs** (R5–R7, R10, #1769): batch adopt and
   closeout, the debt sweep (skip, exit 0, when unattended), the ops and tester gates (one
   question per invocation), and the words.
3. **The driver and the posture registry** (R8, R9): the unattended driver holds a repo under
   `ask`, `queue` joins the driven keys, and every push site and PR caller declares its posture
   in `fr.git_policy.sites`, checked by the rewritten product-push tripwire. It comes last because
   the registry must name every site the earlier phases touched.

Under `auto` (the default, and super-fr's own setting) nothing asks; every test pins that too.
