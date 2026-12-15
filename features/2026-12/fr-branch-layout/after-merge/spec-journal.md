<!-- fr:journal-schema=5 -->
# Journal: 2026-12-fr-branch-layout

<!-- fr:journal kind=discovery scope=spec id=test-plan-step-1 created=2026-12-15T18:34:36+00:00 -->
### test-plan-step-1 · discovery · Test Plan step 1: ran

Step: After the conversion op: the top level of `fr` holds only `README.md`, `epics`, `features` and `repo`; no name on the branch starts with `moved__`; `fr acceptance status` and `fr debt` report the same as before it; `spec:2026-12-09-quiet-cutover#R43` still resolves; and the operator finds the quiet cut-over's spec on the forge by its month and name, without help.

Evidence: top level README.md/epics/features/repo; 0 moved__ paths; spec:2026-12-09-quiet-cutover#R43 at features/2026-12/quiet-cutover/spec.md (fr spec show resolves it on the forge); acceptance status and debt unchanged per the rehearsal comparison
